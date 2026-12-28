"""F3 and fail-safe behavior on valid and malformed post-ID3 padding."""
import ctypes
import os
from pathlib import Path
import tempfile
import time

from mutagen.id3 import ID3
from packaged_checks import make
from ui_batch import Batch, exercise, ui


class Padding(Batch):
    def run(self):
        self.start()
        self.scale = ui.window_dpi(self.main) / 96
        width, height = ui.bounds(self.main, client=True)[2:]
        self.width = round(width / self.scale)
        time.sleep(1)
        self.point(100, round(height / self.scale) - 48)
        folder = self.config.parent / "Metadata Cleaned"
        self.until(lambda: (folder / "C.mp3").is_file(), "Padded C.mp3 output", 45)
        for index, (fa, raw) in enumerate((
            ("مرز صدای فایل", "Unrecognized audio frame or trailer"),
            ("شروع معتبر صدا", "Unrecognized audio after ID3 padding"),
        )):
            self.row(index)
            dialog = self.key_form(0x72, "علت توقف فایل")
            text = ctypes.create_unicode_buffer(8192)
            edit = ui.get_child(ui.get_child(dialog, 30), 100)
            self.send(edit, 0xD, len(text), ctypes.addressof(text))
            ui.check(text.value.count(fa) == 1 and text.value.count(raw) == 1, text.value)
            self.finish(dialog, 2)
        self.row(2)
        dialog = self.key_form(0x72, "بررسی و مقایسهٔ متادیتا")
        text = ctypes.create_unicode_buffer(65536)
        edit = ui.get_child(ui.get_child(dialog, 30), 101)
        self.send(edit, 0xD, len(text), ctypes.addressof(text))
        ui.check("فریم‌های صوتی یکسان   20" in text.value and "10 بایت" in text.value,
                 "Missing frame count or padding amount in F3")
        self.finish(dialog, 2)
        self.send(self.main, ui.WM_CLOSE, later=True)
        ui.check(ui.wait_for(self.proc.process, 20000) == 0, "Application shutdown")
        print("PASS both F3 errors localized, each diagnostic displayed once")


def main():
    for key in ("MEDIACLEAN_HOME", "MEDIACLEAN_CODECS", "MEDIACLEAN_TOOLS", "PYTHONPATH"):
        os.environ.pop(key, None)
    with tempfile.TemporaryDirectory(prefix="mc-padding-") as tmp:
        folder = Path(tmp)
        media = [folder / name for name in ("A.mp3", "B.mp3", "C.mp3")]
        source = make(2)
        media[0].write_bytes(source)
        offset = ID3(media[0]).size
        originals = [source[:offset] + gap + source[offset:]
                     for gap in (b"X" * 10, bytes(9) + b"X", bytes(10))]
        for path, data in zip(media, originals):
            path.write_bytes(data)
        exercise(folder, media, Padding)
        assert [p.read_bytes() for p in media] == originals
        dest = folder / "Metadata Cleaned"
        assert sorted(p.name for p in dest.glob("*.mp3")) == ["C.mp3"]
        cleaned = dest / "C.mp3"
        assert cleaned.read_bytes()[ID3(cleaned).size:] == source[offset:]
        print("PASS one successful output with identical audio, two stops, original files untouched")


if __name__ == "__main__":
    main()
