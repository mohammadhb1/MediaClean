"""Windows, private desktop. Test actual selection, policy changes and saved outputs."""
import tempfile
import time
from pathlib import Path

import ui_smoke as ui
import ui_batch
import packaged_checks as fixture


class Metadata(ui_batch.Batch):
    def policy(self, index, exceptions=False):
        h = self.key_form(0x73, "مدیریت متادیتا")
        body = ui.get_child(h, 30)
        assert self.send(ui.get_child(body, 100), ui.CB_SELECT, index) == index
        if exceptions:
            self.send(ui.get_child(body, 104), 0xF5)
        self.finish(h, another=exceptions)
        if exceptions:
            h = self.form("انتخاب گروهی تگ‌ها")
            body = ui.get_child(h, 30)
            found = set()
            for n in range(103, 140):
                control = ui.get_child(body, n)
                if control:
                    name = self.label(control)
                    for wanted in ("title", "cover"):
                        if wanted in name:
                            self.send(control, 0xF5)
                            found.add(wanted)
            assert found == {"title", "cover"}, found
            self.finish(h)
        preview = self.key_form(0x72, "بررسی و مقایسهٔ متادیتا")
        self.finish(preview, 2)

    def save(self, count):
        directory = self.config.parent / "Metadata Cleaned"
        before = set(directory.glob("*.mp3"))
        self.point(100, self.height - 48)

        def complete():
            self.dialog()
            paths = set(directory.glob("*.mp3")) - before
            return paths if len(paths) >= count else None

        files = self.until(complete, "Published outputs", 30)
        time.sleep(.6)
        assert len(files) == count and len(set(directory.glob("*.mp3")) - before) == count
        return sorted(files)

    def run(self):
        self.start()
        self.scale = ui.window_dpi(self.main) / 96
        _, _, w, h = ui.bounds(self.main, client=True)
        self.width, self.height = round(w/self.scale), round(h/self.scale)
        time.sleep(.75)
        self.row(0)
        self.row(1, ctrl=True)
        for order in (1, 3, 0):
            self.point(self.width - 170, 86 + 56 + 74)
            f = self.form("مرتب‌سازی و فیلتر")
            assert self.send(ui.get_child(ui.get_child(f, 30), 101), ui.CB_SELECT, order) == order
            self.finish(f)
        self.policy(2, exceptions=True)
        outputs = self.save(2)
        assert {p.name for p in outputs} == {"0.mp3", "1.mp3"}
        for p in outputs:
            fields = fixture.ID3(p)
            assert len(fields.getall("APIC")) == 2 and "TIT2" in fields
            assert "TPE1" not in fields and "USLT" not in fields
        print("PASS sort selection, group policy, two covers retained, other tags removed", flush=True)
        self.row(2)
        self.policy(1)
        retained, = self.save(1)
        assert retained.read_bytes() == (self.config.parent / "2.mp3").read_bytes()
        print("PASS exact Keep all", flush=True)
        self.row(3)
        self.policy(3)
        deep, = self.save(1)
        data = deep.read_bytes()
        assert b"APIC" not in data and b"TPE1" not in data and b"USLT" not in data
        assert not data.startswith(b"ID3") or not list(fixture.ID3(deep))
        print("PASS Deep clean without residual ID3 fields", flush=True)
        self.send(self.main, ui.WM_CLOSE, later=True)
        assert ui.wait_for(self.proc.process, 20000) == 0


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="mc-policy-", dir=ui.PROJECT.parent) as folder:
        root = Path(folder)
        media = {root / f"{i}.mp3": fixture.make(i) for i in range(4)}
        for p, data in media.items():
            p.write_bytes(data)
        ui_batch.exercise(root, list(media), Metadata)
        assert all(p.read_bytes() == data for p, data in media.items())
        print("PASS four intact originals")
