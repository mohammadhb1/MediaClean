"""Finished media must appear only after verification, with no empty placeholders."""
from concurrent.futures import ThreadPoolExecutor
import io
import json
from pathlib import Path
import sys
import tempfile
from unittest.mock import patch
import zipfile

from common import Cancelled, ctl
from engine_checks import APIC, ID3, Image, rules, silent_mp3, worker


def export_checks(root):
    src = root / "song.mp3"
    silent_mp3(src, "Test")
    image = io.BytesIO()
    Image.new("RGB", (24, 24), "red").save(image, "PNG")
    tags = ID3(src)
    tags.add(APIC(mime="image/png", type=3, data=image.getvalue()))
    tags.save(src)
    original = src.read_bytes()
    for name in ("cover.png", "cover (1).png", "report.csv", "report.json", "MediaClean.zip"):
        (root / name).write_bytes(b"keep")

    session = worker.Session()
    events = []
    with patch.object(worker, "out", lambda **kw: events.append(kw)):
        session.add([src], rules.profile({}))
        session.request(dict(op="getcover", id=1, path=root / "cover.png"))
        artwork = root / "cover (2).png"
        assert events[-1] == dict(event="exported", path=str(artwork))
        assert artwork.read_bytes() == image.getvalue()

        session.request(dict(op="run", out=root, cfg=dict(metadataMode="keep")))
        result = root / "song (1).mp3"
        assert Path(session.summaries[1]["output"]) == result and result.read_bytes() == original
        session.request(dict(op="report", path=root / "report.csv"))
        csv = root / "report (1).csv"
        assert events[-1] == dict(event="exported", path=str(csv))
        assert "status" in csv.read_text(encoding="utf-8-sig")

        args = ["MediaClean", "--out", str(root), "--zip", "--metadata-mode", "keep",
                "--report", str(root / "report.json"), str(src)]
        with patch.object(sys, "argv", args):
            worker.cli()
        report = root / "report (1).json"
        assert events[-1] == dict(event="exported", path=str(report))
        assert json.loads(report.read_text(encoding="utf8"))["count"] == 1
        with zipfile.ZipFile(root / "MediaClean (1).zip") as archive:
            assert archive.read(archive.namelist()[0]) == original
    assert src.read_bytes() == original
    for name in ("cover.png", "cover (1).png", "report.csv", "report.json", "MediaClean.zip"):
        assert (root / name).read_bytes() == b"keep"
    print("PASS numbered outputs, original artwork, GUI/CLI reports and ZIP with actual filenames")


def main():
    with tempfile.TemporaryDirectory() as temp:
        dest = Path(temp).resolve()
        staging = dest / ".mc-stage"
        staging.mkdir()
        original = dest / "آهنگ.mp3"
        original.write_bytes(b"keep")
        parts = [staging / str(i) for i in range(32)]
        for i, part in enumerate(parts):
            part.write_bytes(bytes([i]) * 4096)
        with ThreadPoolExecutor(max_workers=6) as pool:
            outputs = list(pool.map(lambda p: worker.move_unique(p, original), parts))
        assert original.read_bytes() == b"keep"
        assert len(set(outputs)) == len(parts)
        for i, target in enumerate(outputs):
            assert target.read_bytes() == bytes([i]) * 4096
        print("PASS 32 competing writes with distinct payloads, original unchanged")
        tmp, target = staging / "final", dest / "out.mp3"
        tmp.write_bytes(b"complete")
        real = worker.publish_new

        def observe(src, out):
            assert not out.exists()
            real(src, out)
            assert out.read_bytes() == b"complete"

        ctl.local_cancel.set()
        try:
            worker.move_unique(tmp, target)
            raise AssertionError("Cancellation ignored")
        except Cancelled:
            assert not target.exists() and tmp.is_file()
        finally:
            ctl.reset()
        with patch.object(worker, "publish_new", side_effect=observe) as method:
            assert worker.move_unique(tmp, target) == target
            method.assert_called_once()
        other = staging / "other"
        other.write_bytes(b"other")
        try:
            worker.publish_new(other, target)
            raise AssertionError("Overwrite accepted")
        except FileExistsError:
            assert target.read_bytes() == b"complete" and other.read_bytes() == b"other"
        print("PASS cancellation, atomic publication and overwrite refusal")
        export_checks(dest)


if __name__ == "__main__":
    try:
        main()
    finally:
        ctl.clean()
