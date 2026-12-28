"""Verify reusable title/album defaults and a text-only signature in the built application."""
from pathlib import Path
import ctypes as C
import tempfile
import time

import ui_smoke as ui
from ui_batch import Batch
from ui_extras import field


class Defaults(Batch):
    def set_text(self, h, index, value):
        text = C.create_unicode_buffer(value)
        ui.check(self.send(field(h, index), 0xC, 0, C.addressof(text)), "Edit text")

    def profile(self):
        return self.saved()["profiles"]["Default"]

    def run(self):
        self.start()
        self.scale = ui.window_dpi(self.main) / 96
        self.width = round(ui.bounds(self.main, client=True)[2] / self.scale)
        h = self.key_form(0x71, "ویرایش تگ‌ها")
        album = "آلبوم آزمایشی"
        assert self.send(field(h, 5), ui.CB_SELECT, 2) == 2
        self.set_text(h, 6, album)
        self.finish(h)
        self.until(lambda: self.profile()["fields"].get("album") == "=" + album, "Album default saved")
        self.tags({"album": album})
        print("PASS saved F2 default and reopened editor", flush=True)
        self.point(self.width - 25 - 200 - 8 - 130 - 62, 106)
        h = self.form()
        assert self.label(field(h, 2)) == "https://t.me/Pantheon_Of_Melodies"
        self.send(h, ui.WM_COMMAND, 101, field(h, 1))
        self.set_text(h, 2, "")
        footer = "صدای من"
        self.set_text(h, 3, footer)
        self.send(h, ui.WM_COMMAND, 105, field(h, 5))
        self.finish(h)
        self.until(lambda: self.profile().get("signatureText") == footer, "Save custom text")
        for enabled in (False, True):
            self.point(self.width - 25 - 200 - 8 - 65, 106)
            self.until(lambda: self.profile()["signature"] == enabled, "Toggle signature")
            profile = self.profile()
            assert profile["signatureText"] == footer and profile["lyricsLink"]
            assert not profile["urlTag"] and profile["authorUrlTag"] and profile["link"] == ""
            assert profile["fields"]["album"] == "=" + album
        print("PASS text-only signature and toggle preserving destinations", flush=True)
        self.send(self.main, ui.WM_CLOSE, later=True)
        assert ui.wait_for(self.proc.process, 20000) == 0


class Reopened(Defaults):
    def run(self):
        self.start()
        self.scale = ui.window_dpi(self.main) / 96
        self.width = round(ui.bounds(self.main, client=True)[2] / self.scale)
        for buttons, expected in (((5,), (True, True)), ((6,), (True, False)), ((5, 6), (False, True))):
            self.point(self.width - 25 - 200 - 8 - 130 - 62, 106)
            h = self.form()
            self.set_text(h, 2, "https://example.test/artist")
            for button in buttons:
                self.send(h, ui.WM_COMMAND, 100 + button, field(h, button))
            self.finish(h)
            self.until(lambda: tuple(self.profile()[k] for k in ("urlTag", "authorUrlTag")) == expected,
                       "Reopen destination switches and save independently")
            assert self.profile()["lyricsLink"]
        self.send(self.main, ui.WM_CLOSE, later=True)
        assert ui.wait_for(self.proc.process, 20000) == 0
        print("PASS remembered URL selection after restart, both, channel only, author only", flush=True)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="mc-defaults-", dir=ui.PROJECT.parent) as folder:
        ui.exercise(Path(folder), Defaults)
        ui.exercise(Path(folder), Reopened, reopen=True)

