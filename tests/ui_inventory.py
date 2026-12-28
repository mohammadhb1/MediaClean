"""Exercise the F2 inventory and both fast cleanup policies on an isolated desktop."""
import ctypes as C
import os
from pathlib import Path
import subprocess
import tempfile
import time

from ui_batch import Batch, exercise, ui


class Inventory(Batch):
    def contents(self, h):
        body = ui.get_child(h, 30)
        fields = {}
        for n in range(100, 170):
            box = ui.get_child(body, n)
            if box:
                text = C.create_unicode_buffer(65536)
                self.send(box, 0xD, len(text), C.addressof(text))
                fields[n] = text.value
        return fields

    def run(self):
        self.start()
        self.scale = ui.window_dpi(self.main) / 96
        _, _, w, h = ui.bounds(self.main, client=True)
        self.width, self.height = round(w / self.scale), round(h / self.scale)
        self.row(0)
        time.sleep(1)
        h = self.key_form(0x71, "تگ‌های فایل")
        fields = self.contents(h)
        assert any("ItemList:Title" in v and "Demo title" in v and "Private" in v for v in fields.values()), fields.keys()
        self.finish(h, 2)
        self.point(375, self.height - 48)
        h = self.form("پاک‌سازی متعادل")
        fields = self.contents(h)
        title = next(i for i, v in fields.items() if "ItemList:Title" in v and "حذف" in v and "Demo title" not in v)
        self.send(ui.get_child(ui.get_child(h, 30), title), 0xF5)
        self.finish(h)
        report = self.key_form(0x72, "بررسی و مقایسهٔ متادیتا")
        assert "Demo title" in self.contents(report)[101]
        self.finish(report, 2)
        self.point(485, self.height - 48)
        h = self.form("پاک‌سازی عمیق")
        fields = self.contents(h)
        assert any("ItemList:Title" in v and "−" in v and "Demo title" in v for v in fields.values())
        self.finish(h, 2)
        self.send(self.main, ui.WM_CLOSE, later=True)
        ui.check(ui.wait_for(self.proc.process, 20000) == 0, "Shutdown timeout")


if __name__ == "__main__":
    encoder = os.environ["MEDIACLEAN_CODECS"]
    for name in ("MEDIACLEAN_TOOLS", "MEDIACLEAN_HOME", "MEDIACLEAN_CODECS", "PYTHONPATH"):
        os.environ.pop(name, None)
    with tempfile.TemporaryDirectory(dir=ui.PROJECT.parent) as tmp:
        folder = Path(tmp)
        video = folder / "sample.mp4"
        subprocess.run([encoder, "-v", "error", "-f", "lavfi", "-i", "color=blue:s=128x80:d=1",
                        "-c:v", "libx264", "-metadata", "title=Demo title", "-metadata",
                        "comment=Private", str(video)], check=True)
        original = video.read_bytes()
        exercise(folder, [video], Inventory)
        assert video.read_bytes() == original
        assert not (folder / "Metadata Cleaned").exists()
        print("PASS grouped MP4 values, balanced selection, F3, deep plan, unmodified input")

