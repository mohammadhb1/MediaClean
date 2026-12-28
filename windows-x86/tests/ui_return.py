"""Back navigation in F4, profiles and the assistant, on a private Windows desktop.

The assistant test only previews a synthetic message and chooses Back. It never
confirms a request, starts a local bridge or connects to an external provider.
"""
from pathlib import Path
import tempfile

import ui_batch
import ui_smoke as ui
from ui_conversion import Conversion


BACK = 16
CONNECT = 17
METADATA = "مدیریت متادیتا"
PROFILES = "پروفایل‌های پاک‌سازی"
ASSISTANT = "دستیار متنی اختیاری"
FAKE_SECRET = "test-marker-never-send"
PROMPT = "درخواست آزمایشی بدون ارسال"


class Return(Conversion):
    def navigate(self, window, button, title):
        target = ui.get_child(window, button)
        ui.check(self.ours(target) and ui.visible(target) and ui.enabled(target),
                 f"Action {button} unavailable before {title}")
        self.finish(window, button, another=True)
        return self.form(title)

    def select(self, window, control, index):
        box = self.control(window, control)
        ui.check(self.send(box, ui.CB_SELECT, index) == index, "Missing combo item")
        self.send(window, ui.WM_COMMAND, (1 << 16) + control, box)

    def selected(self, window, control):
        return self.send(self.control(window, control), 0x147)

    def metadata(self):
        window = self.key_form(0x73, METADATA)
        initial = self.selected(window, 100)
        ui.check(initial == 0, "Expected the fixture's Custom policy")
        self.select(window, 100, 2)
        self.toggle(window, 104)
        tags = self.navigate(window, 1, "انتخاب گروهی تگ‌ها")
        window = self.navigate(tags, BACK, METADATA)
        ui.check(self.selected(window, 100) == 2, "Back reset the Remove all draft")
        ui.check(ui.user_data(self.control(window, 104), -21), "Lost the tag picker setting")
        self.finish(window, 2)
        window = self.key_form(0x73, METADATA)
        ui.check(self.selected(window, 100) == initial, "Closing committed a draft")
        self.finish(window, 2)
        print("PASS F4 tag selection Back preserves draft policy, cancel discards it", flush=True)

    def profiles(self):
        self.click("profile")
        window = self.form(PROFILES)
        self.select(window, 103, 1)
        new = self.navigate(window, 1, "پروفایل جدید")
        self.edit(new, 100, "Do not create")
        window = self.navigate(new, BACK, PROFILES)
        ui.check(self.selected(window, 103) == 1, "Lost the Create action")
        self.select(window, 103, 5)
        per_type = self.navigate(window, 1, "پروفایل پیش‌فرض هر نوع")
        self.select(per_type, 100, 1)
        window = self.navigate(per_type, BACK, PROFILES)
        ui.check(self.selected(window, 103) == 5, "Lost the Per-type action")
        per_type = self.navigate(window, 1, "پروفایل پیش‌فرض هر نوع")
        ui.check(self.selected(per_type, 100) == 0, "Back assigned a music profile")
        self.finish(per_type, 2)
        print("PASS new and per-type profile Back without committing", flush=True)

    def review_only(self):
        self.point(self.width - 25 - 39 - 3 * 46 - 58 - 142 - 165, 34)
        window = self.form(ASSISTANT)
        ui.check(ui.visible(ui.get_child(window, CONNECT)), "Local connection button missing")
        url, model = "https://provider.invalid/v1/chat/completions", "fixture-model"
        for field, value in [(101, url), (102, model), (103, FAKE_SECRET), (105, PROMPT)]:
            self.edit(window, field, value)
        review = self.navigate(window, 1, "تأیید ارسال به سرویس خارجی")
        for field, value in [(100, url), (101, model), (102, PROMPT)]:
            ui.check(self.label(self.control(review, field)) == value, "Incorrect request preview")
        # Never choose IDOK on the external confirmation screen.
        window = self.navigate(review, BACK, ASSISTANT)
        for field, value in [(101, url), (102, model), (105, PROMPT)]:
            ui.check(self.label(self.control(window, field)) == value, "Lost request draft")
        self.finish(window, 2)
        print("PASS request preview and Back to editable draft, no send", flush=True)

    def run(self):
        self.start()
        self.scale = ui.window_dpi(self.main) / 96
        self.width = round(ui.bounds(self.main, client=True)[2] / self.scale)
        ui.check(self.width >= 1030, "Assistant button requires wide layout")
        self.metadata()
        self.profiles()
        self.review_only()
        self.send(self.main, ui.WM_CLOSE, later=True)
        ui.check(ui.wait_for(self.proc.process, 20000) == 0, "Shutdown timeout")
        settings = self.saved()
        ui.check("Do not create" not in settings["profiles"], "Back created a profile")
        ui.check(not settings.get("music"), "Music override persisted")
        ui.check(FAKE_SECRET not in str(settings) and PROMPT not in str(settings), "Stored request")
        ui.check(not (self.config.parent / "Metadata Cleaned").exists(), "Unexpected output")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="mc-return-", dir=ui.PROJECT.parent) as tmp:
        ui_batch.exercise(Path(tmp), scenario=Return)
