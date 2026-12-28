"""Optional codec pack installed next to the isolated executable. WAV to MP3."""
from pathlib import Path
import os
import shutil
import tempfile
import time
import wave

from mutagen.mp3 import MP3
import ui_smoke as ui
import ui_batch


class Audio(ui_batch.Batch):
    def run(self):
        self.start()
        time.sleep(.5)
        self.finish(self.key_form(0x74, "تبدیل و فشرده‌سازی"), another=True)
        self.finish(self.form("پریست تبدیل"), another=True)
        self.finish(self.form("مرور تبدیل"), another=True)
        dest = self.config.parent / "Metadata Cleaned" / "Input.mp3"

        def ready():
            self.dialog()
            return dest.is_file()

        self.until(ready, "Save MP3", 35)
        result = MP3(dest).info
        assert 1.9 < result.length < 2.2 and result.bitrate >= 180000
        print("PASS optional codec directory recognized by EXE, WAV to MP3, duration and bitrate", flush=True)
        # File publication can precede the final progress/idle notification.
        self.finish(self.key_form(0x72, "بررسی و مقایسهٔ متادیتا"), 2)
        self.send(self.main, ui.WM_CLOSE, later=True)
        assert ui.wait_for(self.proc.process, 20000) == 0


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="mc-codecs-", dir=ui.PROJECT.parent) as folder:
        root = Path(folder)
        (root / "MediaClean.Codecs").mkdir()
        shutil.copyfile(os.environ["MEDIACLEAN_CODECS"], root / "MediaClean.Codecs/ffmpeg.exe")
        # Validate discovery beside the executable, independently of the test environment.
        del os.environ["MEDIACLEAN_CODECS"]
        src = root / "Input.wav"
        with wave.open(str(src), "wb") as stream:
            stream.setparams((2, 2, 44100, 0, "NONE", ""))
            stream.writeframes(bytes(2 * 2 * 44100 * 2))
        original = src.read_bytes()
        ui_batch.exercise(root, [src], Audio)
        assert src.read_bytes() == original
