"""Exercise live preset templates and persistent defaults on a private desktop."""
from pathlib import Path
import tempfile

from PIL import Image

import ui_batch
import ui_smoke as ui
from ui_convert_back import BACK, PRESETS, SOURCE, Navigation

NEW, EDIT = "پریست تازه", "ویرایش پریست"


class PresetEditor(Navigation):
    def choose_action(self, window, index, caption):
        combo = self.control(window, 101)
        ui.check(self.send(combo, ui.CB_SELECT, index) == index, "Missing action")
        self.send(window, ui.WM_COMMAND, (1 << 16) + 101, combo)
        button = ui.get_child(window, 1)
        ui.check(self.label(button) == caption, f"Wrong main action for {caption}")
        return button

    def verify_template(self, h, fmt, quality, lossless, width):
        assert self.label(self.control(h, 104)).lower() == fmt
        assert self.label(self.control(h, 105)) == str(quality)
        assert bool(ui.user_data(self.control(h, 106), -21)) == lossless
        assert self.label(self.control(h, 111)) == str(width)

    def run(self):
        self.start()
        presets = self.navigate(self.key_form(0x74, SOURCE), 1, PRESETS)
        assert not ui.enabled(self.choose_action(presets, 2, "تغییر نام"))
        assert not ui.enabled(self.choose_action(presets, 6, "حذف پریست شخصی"))
        assert ui.enabled(self.choose_action(presets, 1, "ساخت کپی"))
        self.choose_action(presets, 0, "مرور تبدیل")
        editor = self.navigate(presets, 17, NEW)
        name = "تصویر شخصی"
        self.edit(editor, 101, name)
        self.toggle(editor, 102)
        self.select(editor, 2)
        self.verify_template(editor, "png", 96, True, 0)
        self.select(editor, 1)
        self.verify_template(editor, "webp", 70, False, 1280)
        assert self.label(self.control(editor, 101)) == name
        assert ui.user_data(self.control(editor, 102), -21)
        self.edit(editor, 105, "۷۷")
        self.edit(editor, 111, "۸۸۸")
        presets = self.navigate(editor, 1, PRESETS)
        assert name in self.label(self.control(presets, 100))
        settings = self.saved()
        assert settings["conversionDefault_image"] == name
        original = settings["compressionPresets"]["image"][name]
        assert original["quality"] == 77 and original["width"] == 888
        print("PASS built-in protection, live template replacement, Persian name and numbers", flush=True)

        self.select(presets, 0)
        editor = self.navigate(presets, 17, NEW)
        self.select(editor, 4)  # Four built-in presets, then the first custom preset.
        self.verify_template(editor, "webp", 77, False, 888)
        self.edit(editor, 101, "Derived")
        presets = self.navigate(editor, 1, PRESETS)
        assert self.saved()["compressionPresets"]["image"]["Derived"] == original
        assert ui.enabled(self.choose_action(presets, 1, "ویرایش پریست شخصی"))
        editor = self.navigate(presets, 1, EDIT)
        self.edit(editor, 105, "90")
        presets = self.navigate(editor, 1, PRESETS)
        settings = self.saved()
        saved = settings["compressionPresets"]["image"]
        assert saved[name] == original and saved["Derived"] == dict(original, quality=90)
        assert settings["conversionDefault_image"] == name
        print("PASS saved templates load all settings, independent edits preserve the original", flush=True)

        assert ui.enabled(self.choose_action(presets, 2, "تغییر نام"))
        rename = self.navigate(presets, 1, "تغییر نام پریست")
        self.edit(rename, 100, "Renamed")
        presets = self.navigate(rename, 1, PRESETS)
        assert "Renamed" in self.label(self.control(presets, 100))
        self.select(presets, 2)
        self.choose_action(presets, 3, "تعیین پیش‌فرض")
        presets = self.navigate(presets, 1, PRESETS)
        assert self.saved()["conversionBuiltin_image"] == "base:quality"
        assert len(self.saved()["compressionPresets"]["image"]) == 2
        editor = self.navigate(presets, 17, NEW)
        self.edit(editor, 101, "Discarded")
        self.finish(self.navigate(editor, BACK, PRESETS), 2)
        presets = self.navigate(self.key_form(0x74, SOURCE), 1, PRESETS)
        assert self.send(self.control(presets, 100), 0x147) == 2
        assert "Discarded" not in self.saved()["compressionPresets"]["image"]
        self.finish(presets, 2)
        assert not (self.config.parent / "Metadata Cleaned").exists()
        self.send(self.main, ui.WM_CLOSE, later=True)
        ui.check(ui.wait_for(self.proc.process, 20000) == 0, "Shutdown timeout")
        print("PASS rename, default without extra copies, Back without saving, no file publication")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="mc-presets-", dir=ui.PROJECT.parent) as tmp:
        src = Path(tmp) / "Input.png"
        Image.new("RGB", (160, 100), "navy").save(src)
        ui_batch.exercise(Path(tmp), [src], PresetEditor)
