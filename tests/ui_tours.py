"""Exercise help on a private Windows desktop. No files are processed or folders opened."""
import ctypes as C
from pathlib import Path
import tempfile

import ui_smoke as ui


BM_CLICK, WM_SETTEXT = 0xF5, 0x0C
VK_F1, VK_END, VK_ESCAPE = 0x70, 0x23, 0x1B
GWL_STYLE, ES_READONLY, GWLP_USERDATA = -16, 0x800, -21


def inside(view, child):
    left, top, right, bottom = ui.bounds(view)
    x1, y1, x2, y2 = ui.bounds(child)
    return left <= x1 < x2 <= right and top <= y1 < y2 <= bottom


class Tours(ui.Smoke):
    def run(self):
        self.start()
        h = self.settings_shortcut()
        # Use a short window so the tour must scroll to each target, even at 100% DPI.
        scale = ui.window_dpi(h) / 96
        ui.win(ui.move(h, None, 0, 0, round(620 * scale), round(490 * scale), 0x16))
        self.send(h, ui.WM_VSCROLL, ui.SB_TOP)
        body = ui.get_child(h, 30)
        launch, back, advance, attempt = (ui.get_child(h, i) for i in range(12, 16))
        ok, cancel, reset = (ui.get_child(h, i) for i in (1, 2, 11))
        low, jobs, priority = (ui.get_child(body, i) for i in (105, 106, 107))
        history, auto = (ui.get_child(body, i) for i in (109, 110))
        normal = (ok, cancel, reset, launch)
        guide = (back, advance, attempt)

        def layout(guided):
            shown, hidden = (guide, normal) if guided else (normal, guide)
            return (all(ui.visible(q) for q in shown) and not any(ui.visible(q) for q in hidden)
                    and bool(ui.enabled(body)) != guided)

        def click(button):
            self.send(button, BM_CLICK)

        def key(vk):
            self.send(h, ui.WM_KEYDOWN, vk, 1, later=True)

        def verify_jobs(value, locked):
            ui.check(self.label(jobs) == value, f"Expected {value} concurrent jobs")
            ui.check(bool(ui.user_data(jobs, GWL_STYLE) & ES_READONLY) == locked,
                     f"Expected read-only={locked} for concurrent jobs")

        ui.check(layout(False), "Missing regular buttons before starting the guide")
        ui.check(ui.bounds(priority)[1] - ui.bounds(jobs)[3] > 24 * scale,
                 "No space reserved for the concurrency note")
        auto_height = ui.bounds(auto)[3] - ui.bounds(auto)[1]
        history_height = ui.bounds(history)[3] - ui.bounds(history)[1]
        ui.check(auto_height - history_height >= 12 * scale, "Missing output folder explanation")
        ui.check(not ui.user_data(auto, GWLP_USERDATA), "Output folder must be opt in")
        click(launch)
        ui.check(layout(True) and not ui.enabled(back), "Guide should start on the first setting")
        click(advance)
        ui.check(ui.enabled(back), "Next did not advance")
        click(back)
        ui.check(not ui.enabled(back), "Back did not return to the first step")
        for _ in range(6):
            click(advance)
        ui.check(inside(body, jobs), "Guide did not bring concurrent jobs into view")
        guide_pos = ui.bounds(jobs)
        self.send(h, ui.WM_VSCROLL, ui.SB_BOTTOM)
        ui.check(ui.bounds(jobs) == guide_pos, "Scrolling dislodged the current guide target")
        click(attempt)
        ui.check(layout(False) and inside(body, jobs), "Try did not return to the actual field")
        before = ui.get_scroll(h, 1)
        ui.check(before > 0, "Try did not scroll to the target")
        key(VK_F1)
        self.until(lambda: layout(True) and inside(body, jobs), "F1 on concurrent jobs")
        key(VK_END)
        self.until(lambda: self.label(advance) == "پایان", "Jump to last guide step")
        key(VK_ESCAPE)
        self.until(lambda: layout(False) and ui.get_scroll(h, 1) == before, "Escape to previous position")
        ui.check(ui.visible(h) and not ui.enabled(self.main), "Escape closed the preferences dialog")
        print("PASS contextual guide / Back / Next / Try / F1 / End / Escape / inline hints", flush=True)

        new_count = C.create_unicode_buffer("3")
        ui.check(self.send(jobs, WM_SETTEXT, 0, C.addressof(new_count)), "Set concurrency")
        verify_jobs("3", False)
        click(low)
        verify_jobs("1", True)
        click(low)
        verify_jobs("3", False)
        click(low)
        self.send(h, ui.WM_VSCROLL, ui.SB_BOTTOM)
        ui.check(inside(body, auto), "Output folder switch is unreachable")
        click(auto)
        ui.check(ui.user_data(auto, GWLP_USERDATA), "Output folder switch did not toggle")
        self.finish(h)
        self.until(lambda: self.saved()["profiles"]["Default"].get("autoOpen"), "Save output setting")
        profile = self.saved()["profiles"]["Default"]
        ui.check(profile["threads"] == 3 and profile["low"], "Economy erased the preferred count")
        self.click("settings")
        h = self.form("تنظیمات برنامه")
        body = ui.get_child(h, 30)
        low, jobs, auto = (ui.get_child(body, i) for i in (105, 106, 110))
        verify_jobs("1", True)
        ui.check(ui.user_data(auto, GWLP_USERDATA), "Lost output folder preference on reopen")
        click(low)
        verify_jobs("3", False)
        self.finish(h, 2)
        self.send(self.main, ui.WM_CLOSE, later=True)
        ui.check(ui.wait_for(self.proc.process, 20000) == 0, "Shutdown timeout")
        result = ui.D()
        ui.win(ui.exit_code(self.proc.process, ui.REF(result)))
        ui.check(result.value == 0, f"Exit code {result.value}")
        print("PASS economy mode / normal jobs restored / auto-open opt-in persistence", flush=True)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="mc-tours-", dir=ui.PROJECT.parent) as scratch:
        ui.exercise(Path(scratch), case=Tours)
