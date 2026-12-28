"""Exercise conversion in ui_batch's isolated desktop, settings and TEMP."""
import ctypes as C
from pathlib import Path
import tempfile
import time

from PIL import Image
import ui_batch
import ui_smoke as ui


class Conversion(ui_batch.Batch):
    def control(self, dialog, pos):
        child = ui.get_child(ui.get_child(dialog, 30), pos)
        ui.check(self.ours(child), f"Missing field {pos}")
        return child

    def edit(self, dialog, pos, value):
        text = C.create_unicode_buffer(value)
        ui.check(self.send(self.control(dialog, pos), 0xC, 0, C.addressof(text)), f"Set {pos}")

    def toggle(self, dialog, pos):
        button = self.control(dialog, pos)
        self.send(dialog, ui.WM_COMMAND, pos, button)
        ui.check(ui.user_data(button, -21), f"Toggle {pos}")

    def run(self):
        self.start()
        time.sleep(.5)
        source = self.config.parent / "Input.png"
        dest = source.parent / "Metadata Cleaned" / "Input.webp"
        original = source.read_bytes()

        dialog = self.key_form(0x74, "تبدیل و فشرده‌سازی")
        self.finish(dialog, another=True)
        self.finish(self.form("پریست تبدیل"), 11, another=True)
        dialog = self.form("تنظیمات تبدیل")
        self.edit(dialog, 101, "۸۷")
        self.edit(dialog, 107, "۸۰")
        self.finish(dialog, 11, another=True)
        dialog = self.form("پریست تازه")
        self.edit(dialog, 101, "Web test")
        self.toggle(dialog, 102)
        self.finish(dialog, another=True)
        self.finish(self.form("پریست تبدیل"), another=True)
        dialog = self.form("مرور تبدیل")
        saved = self.saved()
        preset = saved["compressionPresets"]["image"]["Web test"]
        ui.check(preset["quality"] == 87 and preset["width"] == 80 and preset["format"] == "webp", preset)
        ui.check(saved["conversionDefault_image"] == "Web test", "Default preset")
        print("PASS advanced image settings, Persian digits, named default preset", flush=True)

        combos = [h for i in range(100, 119) if (h := ui.get_child(ui.get_child(dialog, 30), i))
                  and ui.name(h).casefold() == "combobox"]
        ui.check(len(combos) == 1 and self.send(combos[0], ui.CB_SELECT, 1) == 1, "Choose sample")
        self.finish(dialog, another=True)
        viewer = self.until(lambda: next((h for h, cls, _ in self.windows() if cls == "MediaClean.Sample"
                                          and ui.visible(h)), None), "A/B preview", 20)
        ui.check(not dest.exists(), "Preview must not publish")
        self.send(viewer, ui.WM_CLOSE, later=True)
        self.finish(self.form("مرور تبدیل"), another=True)
        self.until(lambda: dest.is_file() and dest.stat().st_size > 0, "Publish WebP", 30)
        with Image.open(dest) as im:
            im.load()
            ui.check(im.size == (80, 50) and im.format == "WEBP", "Resized WebP")
        ui.check(source.read_bytes() == original, "Original changed")
        print("PASS sample comparison, re-open review, resized conversion, source retained", flush=True)

        self.finish(self.key_form(0x74, "تبدیل و فشرده‌سازی"), another=True)
        dialog = self.form("پریست تبدیل")
        ui.check("Web test" in self.label(self.control(dialog, 100)), "Restore saved default")
        self.finish(dialog, 2)
        self.send(self.main, ui.WM_CLOSE, later=True)
        ui.check(ui.wait_for(self.proc.process, 20000) == 0, "Shutdown timeout")
        rc = ui.D()
        ui.win(ui.exit_code(self.proc.process, ui.REF(rc)))
        ui.check(rc.value == 0, f"Exit code {rc.value}")
        print("PASS default preset restored, clean shutdown", flush=True)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="mc-conversion-", dir=ui.PROJECT.parent) as folder:
        src = Path(folder) / "Input.png"
        Image.new("RGB", (160, 100), "navy").save(src)
        ui_batch.exercise(Path(folder), [src], Conversion)

