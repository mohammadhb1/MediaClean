"""Private Windows desktop. Exercise conversion navigation without publishing media."""
from pathlib import Path
import tempfile
import wave

from PIL import Image
import ui_batch
import ui_smoke as ui
from ui_conversion import Conversion

SOURCE = "تبدیل و فشرده‌سازی"
PRESETS = "پریست تبدیل"
ADVANCED = "تنظیمات تبدیل"
REVIEW = "مرور تبدیل"
MANAGER = "کدک‌ها و افزونه‌ها"
BACK, CODECS = 16, 17


class Navigation(Conversion):
    def navigate(self, window, button, title):
        target = ui.get_child(window, button)
        ui.check(self.ours(target) and ui.visible(target) and ui.enabled(target),
                 f"Action {button} unavailable before {title}")
        self.finish(window, button, another=True)
        return self.form(title)

    def select(self, window, index):
        box = self.control(window, 100)
        ui.check(self.send(box, ui.CB_SELECT, index) == index, "Missing combo item")
        self.send(window, ui.WM_COMMAND, (1 << 16) + 100, box)

    def check_source(self, window):
        box = self.control(window, 100)
        ui.check(self.send(box, ui.CB_COUNT) == 2, "Lost a media group")
        ui.check(self.send(box, 0x147) == 1, "Image group was reset")
        ui.check(ui.user_data(self.control(window, 101), -21), "ZIP setting was reset")

    def run(self):
        self.start()
        window = self.key_form(0x74, SOURCE)
        self.select(window, 1)
        self.toggle(window, 101)
        manager = self.navigate(window, CODECS, MANAGER)
        manager = self.navigate(manager, 11, "ورود بستهٔ کدک")
        manager = self.navigate(manager, BACK, MANAGER)
        window = self.navigate(manager, BACK, SOURCE)
        self.check_source(window)
        print("PASS codec manager returns to the selected group and ZIP setting", flush=True)

        preset = self.navigate(window, 1, PRESETS)
        self.select(preset, 1)
        review = self.navigate(preset, 1, REVIEW)
        preset = self.navigate(review, BACK, PRESETS)
        window = self.navigate(preset, BACK, SOURCE)
        self.check_source(window)
        preset = self.navigate(window, 1, PRESETS)
        ui.check(self.send(self.control(preset, 100), 0x147) == 1, "Lost preset")
        print("PASS review to presets to source and forward with stable selection", flush=True)

        advanced = self.navigate(preset, 11, ADVANCED)
        self.edit(advanced, 101, "bad")
        preset = self.navigate(advanced, BACK, PRESETS)
        advanced = self.navigate(preset, 11, ADVANCED)
        ui.check(self.label(self.control(advanced, 101)) == "bad", "Lost uncommitted input")
        self.edit(advanced, 101, "۷۷")
        self.edit(advanced, 107, "80")
        name = self.navigate(advanced, 11, "پریست تازه")
        self.edit(name, 101, "Never saved")
        self.edit(name, 111, "123")
        advanced = self.navigate(name, BACK, ADVANCED)
        ui.check(self.label(self.control(advanced, 107)) == "80", "Lost edits after save Back")
        review = self.navigate(advanced, 1, REVIEW)
        password = self.navigate(review, 1, "خروجی ZIP")
        self.edit(password, 100, "synthetic")
        review = self.navigate(password, BACK, REVIEW)
        advanced = self.navigate(review, BACK, ADVANCED)
        ui.check(self.label(self.control(advanced, 101)) == "77", "Lost quality")
        ui.check(self.label(self.control(advanced, 107)) == "80", "Lost width")
        preset = self.navigate(advanced, BACK, PRESETS)
        advanced = self.navigate(preset, 11, ADVANCED)
        ui.check(self.label(self.control(advanced, 107)) == "80", "Lost prior advanced edits")
        self.finish(advanced, 2)
        ui.check(not (self.config.parent / "Metadata Cleaned").exists(), "Back published media")
        ui.check("synthetic" not in self.config.read_text(encoding="utf8"), "Password persisted")
        print("PASS advanced drafts, ZIP password Back and cancel without output", flush=True)

        # Close exits the flow, while Back returns to the previous level.
        for nested in (False, True):
            window = self.key_form(0x74, SOURCE)
            manager = self.navigate(window, CODECS, MANAGER)
            if nested:
                manager = self.navigate(manager, 11, "ورود بستهٔ کدک")
            self.finish(manager, 2)
        print("PASS Close exits manager and import even when reached from conversion", flush=True)

        # A standalone F8 session must not reopen an old conversion.
        self.finish(self.key_form(0x77, MANAGER), 2)
        self.send(self.main, ui.WM_CLOSE, later=True)
        ui.check(ui.wait_for(self.proc.process, 20000) == 0, "Shutdown timeout")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="mc-convert-back-", dir=ui.PROJECT.parent) as tmp:
        root = Path(tmp)
        sound, image = root / "Input.wav", root / "Photo.png"
        with wave.open(str(sound), "wb") as stream:
            stream.setparams((1, 2, 44100, 0, "NONE", ""))
            stream.writeframes(bytes(88200))
        Image.new("RGB", (160, 100), "navy").save(image)
        ui_batch.exercise(root, [sound, image], Navigation)
