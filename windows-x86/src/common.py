"""Private paths and bounded, cancellable local processes. No shell or network API."""

import hashlib
import json
import os
import shutil
import subprocess
import tempfile
import threading
import time
from pathlib import Path

VERSION = "2.6.0"
ROOT = Path(__file__).resolve().parent
WIN = os.name == "nt"
if WIN:
    import ctypes

    ctypes.windll.kernel32.SetErrorMode(3)


def tool(name):
    return str(ROOT / (name + ".exe")) if WIN else shutil.which(name) or name


FLAGS = subprocess.CREATE_NO_WINDOW if WIN else 0


def exif_env():
    # Perl for Windows cannot use a POSIX C.UTF-8 locale inherited from
    # some shells. UTF-8 file paths are specified separately with -charset.
    if WIN:
        return dict(os.environ, LC_ALL="C", LC_CTYPE="C", LANG="C")
    return None


AUDIO = set(
    ".mp3 .flac .wav .wave .m4a .m4b .aac .aif .aiff .aifc .ogg .oga .opus .wma .ape .wv .tta .mp2".split()
)
IMAGE = set(".jpg .jpeg .jpe .png .apng .webp .gif .tif .tiff .bmp .avif .heic .heif".split())
VIDEO = set(".mp4 .m4v .mov .mkv .webm .avi .ts .mts .m2ts .flv .wmv .3gp".split())
SIDE = set(".lrc .txt .cue .m3u .m3u8 .nfo".split())
ARC = set(".zip .rar .7z .001".split())


def kind(f):
    e = Path(f).suffix.lower()
    return next(
        (
            name
            for name, group in [
                ("music", AUDIO),
                ("image", IMAGE),
                ("video", VIDEO),
                ("text", SIDE),
                ("archive", ARC),
            ]
            if e in group
        ),
        "other",
    )


def check_signature(p):
    e = p.suffix.lower()
    with p.open("rb") as f:
        b = f.read(64)
    if b.startswith((b"MZ", b"\x7fELF")):
        raise ValueError("Unexpected executable, skipped")
    if not b:
        raise ValueError("Empty file")
    for magic, valid in [
        (b"\xff\xd8\xff", {".jpg", ".jpeg", ".jpe"}),
        (b"\x89PNG", {".png", ".apng"}),
        (b"GIF8", {".gif"}),
        (b"OggS", {".ogg", ".oga", ".opus"}),
        (b"fLaC", {".flac"}),
        (b"PK\x03\x04", {".zip", ".001"}),
        (b"Rar!", {".rar", ".001"}),
        (b"7z\xbc\xaf", {".7z", ".001"}),
    ]:
        if b.startswith(magic) and e not in valid:
            raise ValueError("File signature and extension differ")
    if (
        b[:4] == b"RIFF"
        and b[8:12] in [b"WEBP", b"WAVE", b"AVI "]
        and e not in {b"WEBP": {".webp"}, b"WAVE": {".wave", ".wav"}, b"AVI ": {".avi"}}[b[8:12]]
    ):
        raise ValueError("RIFF extension mismatch")


class Cancelled(Exception):
    pass


class Control:
    def __init__(self):
        self.base = Path(tempfile.mkdtemp(prefix="MC-work-"))
        self.ctx = threading.local()
        self.local_cancel = threading.Event()
        self.limit = 1

    def check(self):
        while True:
            if self.local_cancel.is_set() or (self.base / "stop").exists():
                raise Cancelled("Cancelled")
            if not (self.base / "pause").exists():
                break
            time.sleep(0.13)

    def tick(self, stage, fraction):
        self.check()
        fn = getattr(self.ctx, "progress", None)
        if fn:
            fn(stage, min(1, max(0, fraction)))

    def reset(self):
        self.local_cancel.clear()
        for n in ("pause", "stop"):
            (self.base / n).unlink(missing_ok=True)

    def clean(self):
        shutil.rmtree(self.base, ignore_errors=True)


ctl = Control()


def run(cmd, data=None, seconds=300, ok=(0,), progress=None):
    ctl.check()
    cmd = [str(s) for s in cmd]
    with tempfile.TemporaryFile(dir=ctl.base) as out, tempfile.TemporaryFile(dir=ctl.base) as err:
        p = subprocess.Popen(
            cmd,
            stdin=subprocess.PIPE if data is not None else subprocess.DEVNULL,
            stdout=out,
            stderr=err,
            creationflags=FLAGS,
            env=exif_env() if cmd[0] == tool("exiftool") else None,
        )
        try:
            if data is not None:
                try:
                    p.stdin.write(data)
                    p.stdin.close()
                except (BrokenPipeError, OSError):
                    pass
            t = time.monotonic()
            while p.poll() is None:
                ctl.check()
                if progress:
                    progress()
                if time.monotonic() - t > seconds:
                    raise TimeoutError(Path(cmd[0]).name + " timed out")
                if os.fstat(out.fileno()).st_size > 64 * 1024 * 1024:
                    raise ValueError("Tool output limit")
                try:
                    p.wait(0.09)
                except subprocess.TimeoutExpired:
                    pass
            err.seek(0)
            out.seek(0)
            msg = err.read(65536).decode("utf8", "replace").strip()
            if p.returncode not in ok:
                raise ValueError(
                    Path(cmd[0]).name
                    + " "
                    + str(p.returncode)
                    + ": "
                    + (msg or out.read(2048).decode("utf8", "replace"))[-1300:]
                )
            return out.read(64 * 1024 * 1024), msg
        finally:
            if p.poll() is None:
                p.kill()
                p.wait()


def ff(args, **kw):
    return run(
        [
            tool("ffmpeg"),
            "-nostdin",
            "-hide_banner",
            "-v",
            "error",
            "-protocol_whitelist",
            "file,pipe",
            *args,
        ],
        **kw,
    )[0]


def digest(path, skip=0, n=None):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        f.seek(skip)
        while n is None or n > 0:
            ctl.check()
            block = f.read(1048576 if n is None else min(n, 1048576))
            if not block:
                break
            h.update(block)
            if n is not None:
                n -= len(block)
    return h.hexdigest()


def writejson(path, data):
    path = Path(path)
    with tempfile.NamedTemporaryFile(dir=path.parent, prefix=".mc-", delete=False) as f:
        tmp = Path(f.name)
        f.write(json.dumps(data, ensure_ascii=False, indent=2, default=str).encode("utf8"))
    try:
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def copyrange(fd, out, n=None):
    while n is None or n > 0:
        ctl.check()
        b = fd.read(min(1024 * 1024, n) if n is not None else 1024 * 1024)
        if not b:
            if n:
                raise ValueError("Truncated data")
            return
        out.write(b)
        if n is not None:
            n -= len(b)
