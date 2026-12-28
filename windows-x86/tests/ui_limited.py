"""Verify the shipped application on synthetic MP2 and True Audio files."""
import ctypes as C
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time

import ui_batch
from ui_batch import ui


class Limited(ui_batch.Batch):
    def run(self):
        self.start()
        time.sleep(.6)
        self.scale = ui.window_dpi(self.main) / 96
        self.width = round(ui.bounds(self.main, client=True)[2] / self.scale)
        for index, ext in enumerate(("mp2", "tta")):
            self.row(index)
            h = self.key_form(0x72, "بررسی و مقایسهٔ متادیتا")
            value = C.create_unicode_buffer(32768)
            self.send(ui.get_child(ui.get_child(h, 30), 101), 0xD, len(value), C.addressof(value))
            text = value.value
            ui.check("Mutagen + FFmpeg" in text and "بررسی ساختاری" in text, text[:440])
            ui.check("خروجی ساخته شده" not in text, text[:440])
            self.finish(h, 2)
            print("PASS F3 reader and scope for", ext, flush=True)
        self.send(self.main, ui.WM_CLOSE, later=True)
        ui.check(ui.wait_for(self.proc.process, 20000) == 0, "Shutdown timeout")


def main():
    encoder = os.environ.pop("MEDIACLEAN_CODECS")
    for var in ("MEDIACLEAN_TOOLS", "MEDIACLEAN_HOME", "PYTHONPATH"):
        os.environ.pop(var, None)
    with tempfile.TemporaryDirectory(prefix="mc-limited-", dir=ui.SOURCE.parents[2]) as tmp:
        folder = Path(tmp)
        media = [folder / "a.mp2", folder / "b.tta"]
        for file in media:
            subprocess.run([encoder, "-v", "error", "-f", "lavfi", "-i", "anullsrc=d=1",
                            "-c:a", file.suffix[1:], "-metadata", "title=Intro",
                            "-metadata", "comment=Test", str(file)], check=True)
        originals = [file.read_bytes() for file in media]
        ui_batch.exercise(folder, media, Limited)
        report = folder / "report.json"
        output = folder / "results"
        result = subprocess.run([folder / "MediaClean.exe", "--report", report, "--full-report",
                                 "--metadata-mode", "deep", "--out", output, *media], cwd=folder, capture_output=True, timeout=100)
        document = json.loads(report.read_text(encoding="utf-8"))
        assert document["version"] == "2.6.0" and len(document["files"]) == 2, result.returncode
        for row in document["files"]:
            assert row["status"] == "verified" and not row["limitedAudit"], str(row)[:400]
            assert row["auditBackend"] == "MediaClean + Mutagen + FFmpeg"
        assert all((output / file.name).is_file() for file in media)
        assert [file.read_bytes() for file in media] == originals
        print("PASS packaged MP2/TTA processing, report and unchanged inputs", flush=True)


if __name__ == "__main__":
    main()
