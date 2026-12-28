"""Verify the queue hint toggle, F11 in both window types and F8 refresh."""
import ctypes as C
import hashlib
import json
from pathlib import Path
import re
import tempfile

import ui_batch
import ui_smoke as ui


MANAGER = "کدک‌ها و افزونه‌ها"


class Hints(ui_batch.Batch):
    def expect_hints(self, value):
        self.until(lambda: self.saved().get("hoverTips") is value, f"Save hoverTips={value}")
        ui.check(all("hoverTips" not in p for p in self.saved()["profiles"].values()),
                 "A global UI preference leaked into a profile")

    def read_engine(self, window):
        body = ui.get_child(window, 30)
        values = []
        for i in range(100, 125):
            child = ui.get_child(body, i)
            if not child or ui.name(child).lower() != "edit":
                continue
            text = C.create_unicode_buffer(4096)
            self.send(child, 0xD, len(text), C.addressof(text))
            values.append(text.value)
        engine = next(Path(v) for v in values if v.lower().endswith("ffmpeg.exe"))
        digest = next(v for v in values if re.fullmatch("[0-9a-f]{64}", v))
        ui.check(engine.resolve().is_relative_to(self.config.parent.resolve()), "Unexpected engine path")
        with engine.open("rb") as stream:
            ui.check(hashlib.file_digest(stream, "sha256").hexdigest() == digest,
                     "Displayed fingerprint does not match the engine")
        return engine, digest

    def run(self):
        self.start()
        self.scale = ui.window_dpi(self.main) / 96
        _, _, width, height = ui.bounds(self.main, client=True)
        width, height = round(width / self.scale), round(height / self.scale)
        ui.check(width >= 1000 and height >= 580, "Unexpected viewport")
        self.send(self.main, ui.WM_KEYDOWN, 0x7A, 1, later=True)
        self.expect_hints(False)
        # Empty queue, right-to-left layout, visible sidebar, default 100% zoom.
        sidebar = min(355, max(274, width * 28 // 100))
        self.point(25 + sidebar + 16 + 16 + 166 + 65, 86 + 56 + 12 + 17)
        self.expect_hints(True)
        print("PASS F11 and queue button persisted the global hover preference", flush=True)

        h = self.key_form(0x77, MANAGER)
        self.send(h, ui.WM_KEYDOWN, 0x7A, 1, later=True)
        self.expect_hints(False)
        original = self.read_engine(h)
        for button in (11, 17):
            ui.check(ui.visible(ui.get_child(h, button)), "Missing codec setup action")
        combo = ui.get_child(ui.get_child(h, 30), 102)
        refresh = self.send(combo, ui.CB_COUNT) - 1
        ui.check(refresh >= 1 and self.send(combo, ui.CB_SELECT, refresh) == refresh, "Select refresh")
        self.send(h, ui.WM_COMMAND, (1 << 16) + 102, combo)
        ui.check("بازخوانی" in self.label(combo), "Expected refresh as the last action")
        self.finish(h, another=True)
        h = self.form(MANAGER)
        ui.check(original == self.read_engine(h), "Refresh lost the active engine")
        self.finish(h, 2)
        self.expect_hints(False)
        self.send(self.main, ui.WM_CLOSE, later=True)
        ui.check(ui.wait_for(self.proc.process, 20000) == 0, "Shutdown timeout")
        ui.check(json.loads(self.config.read_text(encoding="utf8"))["hoverTips"] is False,
                 "Shutdown reset hover tips")
        print("PASS modal F11, F8 refresh and displayed FFmpeg fingerprint", flush=True)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="mc-hints-", dir=ui.PROJECT.parent) as tmp:
        ui.exercise(Path(tmp), Hints)
