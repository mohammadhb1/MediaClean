"""Black-box checks of raw MP3, ADTS and MP2 cleaning. Uses synthetic fixtures only.

python -B tests/generated_audio.py build/MediaClean.exe
"""
import argparse
from collections import Counter
from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile


FF = Path(os.environ.get("MEDIACLEAN_CODECS", "MediaClean.Codecs/ffmpeg.exe")).resolve()
EXPECTED = "2ce797a0f88d7f067180338fb227f7b1928ea727bd9a4d7a1d022f7c52af71a3"
MODES = [
    ("mp3", 44100, 2, "320k"),
    ("mp3", 48000, 1, "q0"),
    ("mp3", 32000, 2, "q2"),
    ("mp3", 22050, 1, "96k"),
    ("mp3", 11025, 2, "48k"),
    ("mp3", 8000, 1, "24k"),
    ("aac", 44100, 2, "192k"),
    ("aac", 48000, 1, "q2"),
    ("aac", 22050, 1, "64k"),
    ("mp2", 48000, 2, "256k"),
    ("mp2", 44100, 1, "128k"),
]


def sha(data):
    return hashlib.sha256(data).hexdigest()


def ff(*args):
    return subprocess.run([FF, "-nostdin", "-v", "error", "-xerror", *args],
                          check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), timeout=30).stdout


def encode(folder, ext, hz, channels, quality):
    codec = {"mp3": "libmp3lame", "aac": "aac", "mp2": "mp2"}[ext]
    container = {"mp3": "mp3", "aac": "adts", "mp2": "mp2"}[ext]
    encoding = ["-q:a", quality[1:]] if quality.startswith("q") else ["-b:a", quality]
    opts = ["-id3v2_version", "0", "-write_id3v1", "0"] if ext == "mp3" else []
    path = folder / f"{ext}_{hz}_{channels}_{quality}.{ext}"
    noise = f"anoisesrc=color=pink:sample_rate={hz}:d=1.75:seed=514:amplitude=0.15"
    ff("-f", "lavfi", "-i", noise, "-map_metadata", "-1", "-ac", str(channels), "-c:a", codec,
       *encoding, *opts, "-f", container, path)
    data = path.read_bytes()
    assert data.startswith(b"\xff"), path.name
    pcm = decode(path)
    assert pcm and any(pcm), path.name
    return path.stem, data, sha(pcm)


def decode(path):
    return ff("-i", path, "-map", "0:a:0", "-c:a", "pcm_s32le", "-f", "s32le", "pipe:1")


def tag():
    title = b"\x00Synthetic Fixture"
    frames = b"TIT2" + len(title).to_bytes(4, "big") + bytes(2) + title + bytes(23)
    assert len(frames) < 128
    return b"ID3\x03\x00\x00" + bytes(3) + bytes([len(frames)]) + frames


@dataclass(frozen=True)
class Fixture:
    file: Path
    case: str
    original: str
    raw: bytes
    pcm: str
    valid: bool


def fixtures(root):
    refs, inputs = root / "refs", root / "inputs"
    refs.mkdir()
    inputs.mkdir()
    tagged = tag()
    exercised = set()
    samples = []
    for spec in MODES:
        ext, hz, channels, quality = spec
        prefix, bare, reference = encode(refs, *spec)

        def add(case, data, valid=True):
            path = inputs / f"{prefix}_{case}.{ext}"
            path.write_bytes(data)
            samples.append(Fixture(path, case, sha(data), bare, reference, valid))

        add("clean", bare)
        add("leading", bytes(19) + bare)
        add("tagged", tagged + bytes(1) + bare + bytes(13))
        add("trailing", bare + bytes(4096))
        if ext not in exercised:
            exercised.add(ext)
            add("id3", tagged + bare)
            add("both", bytes(57) + bare + bytes(16384))
            add("tagged64K", tagged + bytes(65536) + bare)
            add("tagged64Kplus", tagged + bytes(65537) + bare)
            add("raw128K", bytes(131072) + bare)
            add("raw1Mplus", bytes(1048577) + bare)
            add("tagged1Mplus", tagged + bytes(1048577) + bare)
            add("truncated", bare[:-7], False)
            add("bogus_prefix", tagged + bytes(8) + b"NOT AUDIO!" + bare, False)
            add("gap", bare + bytes(32) + bare, False)
            add("bad_sync", bare + b"\xff\xf0\x00", False)
            add("empty_tag", tagged + bytes(1024), False)
    return samples


def check(exe, root, samples):
    results = root / "results"
    report = root / "report.json"
    env = {k: v for k, v in os.environ.items() if not k.startswith(("MEDIACLEAN_", "PYTHON"))}
    env.update(TEMP=str(root), TMP=str(root))
    command = [exe, "--metadata-mode", "remove", "--report", report, "--full-report",
               "--out", results, *(sample.file for sample in samples)]
    done = subprocess.run(command, cwd=root, env=env, capture_output=True, timeout=360,
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    assert report.is_file(), (done.returncode, done.stdout[-480:], done.stderr[-480:])
    document = json.loads(report.read_text(encoding="utf-8"))
    print("Release", document.get("version"), "exit", done.returncode, "rows", len(document["files"]),
          "import_errors", document.get("importErrors"), "skipped", document.get("importSkipped"), flush=True)
    rows = {Path(r["name"]).name: r for r in document["files"]}
    assert set(rows) == {s.file.name for s in samples}, tuple(rows)[:5]
    assert len(rows) == len(document["files"])
    print("Row statuses", dict(Counter(row.get("status", "missing") for row in rows.values())), flush=True)
    review_reasons = Counter((" ".join(str(row.get("note", "")).split())[:155], Path(name).suffix)
                             for name, row in rows.items() if row.get("status") == "review")
    for (reason, ext), n in sorted(review_reasons.items()):
        print("Review", ext, n, reason, flush=True)
    assert done.returncode == 2, done.returncode  # intentionally mixed batch
    assert not document.get("importErrors") and not document.get("importSkipped")
    unexpected = [dest.relative_to(results) for dest in results.rglob("*")
                  if dest.is_file() and (dest.parent != results or dest.name not in rows)]
    assert not unexpected, unexpected
    counts = Counter()
    for sample in samples:
        path = sample.file
        assert path.is_file() and sha(path.read_bytes()) == sample.original, path.name
        row = rows.get(path.name, {})
        status = row.get("status", "missing")
        dest = results / path.name
        reason = " ".join(str(row.get("note", "")).split())[:155]
        if not sample.valid:
            if not dest.exists() and status == "error":
                counts["rejected"] += 1
            else:
                counts["unsafe"] += 1
                print("UNSAFE", path.name, status, reason, flush=True)
        elif not dest.is_file() or status not in {"verified", "review"}:
            counts["missed"] += 1
            print("MISSED", path.name, status, reason, flush=True)
        else:
            assert status == "verified" and not row.get("limitedAudit"), (path.name, reason)
            exact = dest.read_bytes() == sample.raw
            try:
                pcm = sha(decode(dest)) == sample.pcm
            except subprocess.CalledProcessError:
                pcm = False
            if exact and pcm:
                counts["cleaned"] += 1
            else:
                counts["changed"] += 1
                print("CHANGED", path.name, "byte match", exact, "PCM match", pcm, flush=True)
    print("Counts", dict(counts), "input files intact", len(samples), flush=True)
    assert len(samples) == sum(counts.values())
    return int(bool(counts["unsafe"] or counts["changed"] or counts["missed"]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("exe", type=Path)
    args = parser.parse_args()
    source = args.exe.resolve(strict=True)
    assert sha(FF.read_bytes()) == EXPECTED
    with tempfile.TemporaryDirectory(prefix="mc-audio-") as folder:
        root = Path(folder)
        app = root / "MediaClean.exe"
        shutil.copyfile(source, app)
        print("EXE", sha(app.read_bytes()), flush=True)
        samples = fixtures(root)
        print("Fixtures", Counter(s.valid for s in samples), flush=True)
        return check(app, root, samples)


if __name__ == "__main__":
    raise SystemExit(main())
