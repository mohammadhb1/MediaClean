"""Immediately opening F2 after a selection must show the new file's own values."""
from pathlib import Path
import sys
import tempfile
import time

import packaged_checks
import ui_batch
import ui_smoke as ui


class ImmediateEditor(ui_batch.Batch):
    def run(self):
        self.start()
        time.sleep(0.65)
        self.scale = ui.window_dpi(self.main) / 96
        _, _, w, h = ui.bounds(self.main, client=True)
        self.width, self.height = round(w / self.scale), round(h / self.scale)
        ui.check(self.width >= 1000 and self.height >= 580, "Test viewport")
        # Confirm startup, media loading and the conventional slow path are done first.
        self.row(0)
        self.tags({"title": "عنوان 2 @old", "artist": "هنرمند"})
        for index in (1, 0, 1):
            # Post both events together. No wait for the 170ms inspection timer.
            self.point(self.width - 165, 265 + index * 54)
            self.send(self.main, ui.WM_KEYDOWN, 0x71, 1, later=True)
            dialog = self.form("ویرایش تگ‌ها")
            body = ui.get_child(dialog, 30)
            title = self.label(ui.get_child(body, 102))
            artist = self.label(ui.get_child(body, 104))
            expected = f"عنوان {index+2} @old"
            ui.check(title == expected, f"F2 showed {title!r} instead of {expected!r}")
            ui.check(artist == "هنرمند", "Expected the original artist")
            self.finish(dialog, 2)
            print("PASS F2 for row", index+1, flush=True)
        print("PASS immediately opened F2 populated title and artist for B, A, B", flush=True)
        self.send(self.main, ui.WM_CLOSE, later=True)
        ui.check(ui.wait_for(self.proc.process, 20000) == 0, "Shutdown timeout")


if __name__ == "__main__":
    if len(sys.argv)>1:
        ui.SOURCE = Path(sys.argv[1]).resolve()
    with tempfile.TemporaryDirectory(prefix="mc-f2-", dir=ui.PROJECT.parent) as tmp:
        paths = [Path(tmp) / name for name in ("A.mp3", "B.mp3")]
        for i, path in enumerate(paths):
            path.write_bytes(packaged_checks.make(i+2))
        ui_batch.exercise(Path(tmp), paths, ImmediateEditor)
