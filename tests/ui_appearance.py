"""Check native theme preferences on an isolated desktop, including a full restart."""
import ctypes as C
from pathlib import Path
import tempfile

import ui_smoke as ui

WM_RBUTTONUP = 0x205
CB_GETCURSEL = 0x147
PREFS = "تنظیمات برنامه"
COLORS = "رنگ‌های پوسته"


def control(h, index):
    return ui.get_child(ui.get_child(h, 30), 100 + index)


class Appearance(ui.Smoke):
    def profile(self):
        return self.saved()["profiles"]["Default"]

    def enter(self, h, index, value):
        text = C.create_unicode_buffer(value)
        ui.check(self.send(control(h, index), 0xC, 0, C.addressof(text)), "Set custom RGB")

    def select(self, h, index, value):
        combo = control(h, index)
        ui.check(self.send(combo, ui.CB_SELECT, value) == value, "Select swatch")
        self.send(h, ui.WM_COMMAND, (1 << 16) + 100 + index, combo)

    def quick(self, right):
        scale = ui.window_dpi(self.main) / 96
        width = round(ui.bounds(self.main, client=True)[2] / scale)
        x = width - (25 if width >= 1000 else 16) - 20 - 3 * 46
        self.send(self.main, WM_RBUTTONUP if right else ui.WM_LBUTTONUP, 0,
                  round(34 * scale) << 16 | round(x * scale), later=True)

    def close(self):
        self.send(self.main, ui.WM_CLOSE, later=True)
        ui.check(ui.wait_for(self.proc.process, 20000) == 0, "Shutdown timeout")

    def run(self):
        self.start()
        h = self.settings_shortcut()
        assert self.send(control(h, 0), ui.CB_COUNT) == 6
        self.select(h, 0, 4)
        self.finish(h, 17, another=True)
        h = self.form(COLORS)
        assert self.send(control(h, 0), CB_GETCURSEL) == 4
        assert ui.get_child(ui.get_child(h, 30), 1102)
        assert ui.get_child(ui.get_child(h, 30), 1104)
        self.enter(h, 2, "#18131b")
        self.enter(h, 4, "c093ea")
        self.finish(h, another=True)
        h = self.form(PREFS)
        self.finish(h)
        self.until(lambda: self.profile().get("baseTone") == 0x18131B, "Write colors")
        assert self.profile()["accent"] == 0xC093EA
        assert self.saved()["recentColors"] == [0xC093EA, 0x18131B]
        self.quick(False)
        self.until(lambda: self.profile()["theme"] == 1, "Quick light mode")
        self.quick(False)
        self.until(lambda: self.profile()["theme"] == 4, "Restore soft neon dark")
        self.quick(True)
        h = self.form(COLORS)
        self.enter(h, 4, "000000")
        self.finish(h, 2)
        assert self.profile()["accent"] == 0xC093EA
        self.close()
        print("PASS theme editor, two RGB colors, light/dark toggle and cancel", flush=True)


class Restored(Appearance):
    def run(self):
        self.start()
        self.quick(True)
        h = self.form(COLORS)
        assert self.send(control(h, 0), CB_GETCURSEL) == 4
        assert self.send(control(h, 1), CB_GETCURSEL) == 6
        assert self.send(control(h, 3), CB_GETCURSEL) == 4
        self.select(h, 0, 5)  # Warm paper
        self.enter(h, 2, "010203")
        self.select(h, 1, 5)
        assert self.label(control(h, 2)) == ""
        self.select(h, 3, 5)
        self.finish(h)
        self.until(lambda: self.profile()["theme"] == 5, "Save swapped colors")
        assert self.profile()["baseTone"] == 0xC093EA
        assert self.profile()["accent"] == 0x18131B
        assert self.saved()["recentColors"] == [0x18131B, 0xC093EA]
        self.quick(True)
        h = self.form(COLORS)
        self.enter(h, 2, "#FFFFFF")
        self.enter(h, 4, "#000000")
        self.finish(h)
        self.until(lambda: self.profile()["baseTone"] == 0xFFFFFF, "White base")
        assert self.profile()["accent"] == 0x1000000  # Custom black, not default
        self.close()
        print("PASS remembered swatches after restart, reuse in opposite slot and exact black", flush=True)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="mc-colors-", dir=ui.PROJECT.parent) as tmp:
        ui.exercise(Path(tmp), Appearance)
        ui.exercise(Path(tmp), Restored, reopen=True)
