"""Offline queue comparison on generated text files. Requires the test runtime.

Example, from the source root:
  python -B tests/queue_benchmark.py --baseline old-Source.zip --repeat 2

Use only trusted local source archives. Each case runs in a fresh interpreter
and includes the real worker JSON serialization, but no GUI or media codecs.
The timer excludes input generation, worker import, stats collection and cleanup.
"""
import argparse
import contextlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from time import perf_counter
import zipfile


def peak_mib():
    if os.name == "nt":
        import ctypes as c
        from ctypes.wintypes import DWORD, HANDLE

        class Memory(c.Structure):
            _fields_ = [("size", DWORD), ("faults", DWORD), ("peak", c.c_size_t),
                        ("other", c.c_size_t * 7)]

        info = Memory()
        info.size = c.sizeof(info)
        handle = c.windll.kernel32.GetCurrentProcess
        handle.restype = HANDLE
        get_memory = c.windll.psapi.GetProcessMemoryInfo
        get_memory.argtypes = HANDLE, c.POINTER(Memory), DWORD
        if not get_memory(handle(), c.byref(info), info.size):
            raise c.WinError()
        return info.peak / 2**20
    import resource
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / (
        2**20 if sys.platform == "darwin" else 1024
    )


class Sink:
    """Count wire bytes and events without retaining the emitted rows."""
    def __init__(self):
        self.buffer = self
        self.events = self.progress = self.rows = self.bytes = 0

    def write(self, data):
        self.events += 1
        self.bytes += len(data)
        self.progress += data.startswith(b'{"event":"progress"')
        self.rows += data.startswith(b'{"event":"row"')
        return len(data)

    def flush(self):
        pass


def measure(source, folder, n, op):
    sys.path.insert(0, source)
    import worker

    count = int(n)
    sink = Sink()
    files = [Path(folder) / f"input{i:05}.txt" for i in range(count)]
    session = worker.Session()
    cfg = worker.rules.profile({"threads": 1, "side": "clean", "handles": True})
    try:
        with contextlib.redirect_stdout(sink):
            start = perf_counter()
            session.add(files, cfg)
            added = perf_counter()
            session.batch(dict(op=op), cfg)
            end = perf_counter()
        peak = peak_mib()
        expected = "preview" if op == "dry" else "unique"
        if (sink.rows != count or len(session.summaries) != count or
                any(v["status"] != expected for v in session.summaries.values())):
            raise AssertionError("Missing or unsuccessful queue rows")
        sizes = [p.stat().st_size for p in worker.ctl.base.rglob("*") if p.is_file()]
        print(json.dumps(dict(n=count, op=op, add_s=round(added-start, 4),
              batch_s=round(end-added, 4), total_s=round(end-start, 4),
              peak_MiB=round(peak, 2), events=sink.events, progress=sink.progress,
              events_per_s=round(sink.events/(end-start), 1), wire_bytes=sink.bytes,
              retained_files=len(sizes), retained_bytes=sum(sizes))))
    finally:
        worker.audit.stop_all()
        worker.ctl.clean()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", type=Path, help="Trusted previous source ZIP")
    parser.add_argument("--sizes", nargs="+", type=int, default=[100, 1000, 10000])
    parser.add_argument("--ops", nargs="+", choices=("dry", "dups"), default=["dry", "dups"])
    parser.add_argument("--repeat", type=int, default=1)
    args = parser.parse_args()
    if min(args.sizes) < 1 or args.repeat < 1:
        parser.error("Sizes and repetitions must be positive")
    with tempfile.TemporaryDirectory(prefix="queue-check-") as tmp:
        folder = Path(tmp)
        engines = [("current", Path(__file__).resolve().parents[1] / "src")]
        if args.baseline:
            old = folder / "baseline"
            (old / "data").mkdir(parents=True)
            with zipfile.ZipFile(args.baseline) as archive:
                for file in ("worker.py", "rules.py", "archives.py", "audit.py", "music.py",
                             "video.py", "pictures.py", "common.py", "data/psl.txt", "data/tld.txt"):
                    (old / file).write_bytes(archive.read("src/" + file))
            engines.insert(0, ("baseline", old))
        for i in range(max(args.sizes)):
            (folder / f"input{i:05}.txt").write_bytes(f"fixture {i:05} @sample\n".encode())
        for n in args.sizes:
            for op in args.ops:
                for trial in range(args.repeat):
                    for name, engine in (reversed(engines) if trial % 2 else engines):
                        command = [sys.executable, "-B", __file__, "--measure", engine,
                                   folder, str(n), op]
                        raw = subprocess.check_output(command, text=True,
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
                        print(json.dumps(dict(engine=name, trial=trial+1, **json.loads(raw))),
                              flush=True)


if __name__ == "__main__":
    if sys.argv[1:2] == ["--measure"]:
        measure(*sys.argv[2:])
    else:
        main()
