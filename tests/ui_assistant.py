"""Open a synthetic full-size cover and navigate the offline assistant on a private desktop."""
import ctypes as C
from pathlib import Path
import tempfile
import time
import ui_smoke as ui
import ui_batch
import packaged_checks as fixture


class Assistant(ui_batch.Batch):
    def run(self):
        self.start()
        self.scale = ui.window_dpi(self.main) / 96
        _, _, w, h = ui.bounds(self.main, client=True)
        self.width, self.height = round(w/self.scale), round(h/self.scale)
        self.row(0)
        time.sleep(.65)
        self.point(170, 235)
        full = self.until(lambda: next(self.config.parent.rglob("full-cover-*.png"), None), "Full artwork", 15)
        time.sleep(.25)
        with fixture.Image.open(full) as image:
            image.load()
            assert image.size == (32, 32)
            first = image.getpixel((0,0))
        before = full.stat().st_mtime_ns
        self.send(self.main, ui.WM_KEYDOWN, 0x27, 1, later=True)

        def changed():
            self.dialog()
            try:
                if full.stat().st_mtime_ns == before:
                    return False
                with fixture.Image.open(full) as image:
                    return image.getpixel((0, 0)) != first
            except OSError:
                return False

        self.until(changed, "Next full-size cover", 15)
        self.send(self.main, ui.WM_KEYDOWN, 0x1b, 1)
        print("PASS two full-size cover loads, next and close", flush=True)
        time.sleep(.5)
        self.point(self.width-25-39-3*46-58-142-165, 34)
        h = self.form("دستیار متنی اختیاری")
        self.finish(h, 11, another=True)
        h = self.form("دستیار محلی")
        message = C.create_unicode_buffer("دو خط آخر را حذف کن")
        assert self.send(ui.get_child(ui.get_child(h, 30), 100), 0xC, 0, C.addressof(message))
        self.finish(h, another=True)
        h = self.form("پیشنهاد دستیار")
        proposal = self.label(ui.get_child(ui.get_child(h, 30), 101))
        assert "انتها" in proposal and "2" in proposal, proposal
        self.finish(h, 2)
        assert not (self.config.parent/"Metadata Cleaned").exists()
        print("PASS local assistant, Persian request, review without writing", flush=True)
        self.send(self.main, ui.WM_CLOSE, later=True)
        assert ui.wait_for(self.proc.process, 20000) == 0


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="mc-offline-", dir=ui.PROJECT.parent) as folder:
        song = Path(folder) / "artwork.mp3"
        song.write_bytes(fixture.make(3))
        ui_batch.exercise(Path(folder), [song], Assistant)
