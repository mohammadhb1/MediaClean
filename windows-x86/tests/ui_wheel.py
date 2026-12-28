"""Run ui_wheel.py <original imageio-ffmpeg Windows x64 wheel> after building.

Use a temporary profile, a synthetic two-second WAV and a private Windows desktop.
The wheel is read directly. No pip install or network access is required.
"""
import argparse
import ctypes as C
from hashlib import file_digest
import json
import os
from pathlib import Path
import tempfile
import wave

from mutagen.mp3 import MP3
import ui_batch
import ui_smoke as ui


MANAGER = "کدک‌ها و افزونه‌ها"
WHEEL_SHA = "02fa47c83703c37df6bfe4896aab339013f62bf02c5ebf2dce6da56af04ffc0a"
ENGINE_SHA = "2ce797a0f88d7f067180338fb227f7b1928ea727bd9a4d7a1d022f7c52af71a3"


def digest(path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def field(window, control_id):
    return ui.get_child(ui.get_child(window, 30), control_id)


class WheelImport(ui_batch.Batch):
    wheel: Path

    def check_install(self, enabled):
        folder = self.config.parent / "MediaClean.Plugins"
        state = json.loads((folder / "codecs.json").read_text(encoding="utf8"))
        ui.check(state["source"] == "managed", "Managed engine selected")
        ui.check(state["enabled"] is enabled, "Unexpected engine activation")
        engine = folder / state["managed"] / "ffmpeg.exe"
        ui.check(digest(engine) == ENGINE_SHA, "Unexpected installed engine")
        return engine

    def install(self):
        h = self.key_form(0x77, MANAGER)
        self.finish(h, 11, another=True)
        h = self.form("ورود بستهٔ کدک")
        path = C.create_unicode_buffer(str(self.wheel))
        ui.check(self.send(field(h, 100), 0xC, 0, C.addressof(path)), "Set wheel path")
        self.finish(h, 1, another=True)
        h = self.form(MANAGER)
        engine = self.check_install(True)
        for enabled in (False, True):
            box = field(h, 102)
            ui.check(self.send(box, ui.CB_SELECT, 1) == 1, "Choose toggle action")
            self.send(h, ui.WM_COMMAND, (1 << 16) + 102, box)
            self.finish(h, 1, another=True)
            h = self.form(MANAGER)
            ui.check(self.check_install(enabled) == engine, "Toggle replaced the engine")
        self.finish(h, 2)
        print("PASS F8 wheel import, engine digest, disable and re-enable", flush=True)

    def convert(self):
        self.finish(self.key_form(0x74, "تبدیل و فشرده‌سازی"), another=True)
        self.finish(self.form("پریست تبدیل"), another=True)
        self.finish(self.form("مرور تبدیل"), another=True)
        dest = self.config.parent / "Metadata Cleaned" / "Input.mp3"

        def ready():
            self.dialog()  # Surface any unexpected blocking alert.
            return dest.is_file()

        self.until(ready, "Save MP3", 35)
        result = MP3(dest).info
        ui.check(1.9 < result.length < 2.2 and result.bitrate >= 180000, "MP3 duration and bitrate")
        # A published file can precede the final idle event. Wait for the F3 report.
        self.finish(self.key_form(0x72, "بررسی و مقایسهٔ متادیتا"), 2)
        print("PASS F5 WAV to MP3 in the same session", flush=True)

    def run(self):
        self.start()
        self.install()
        self.convert()
        self.send(self.main, ui.WM_CLOSE, later=True)
        ui.check(ui.wait_for(self.proc.process, 20000) == 0, "Shutdown timeout")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("wheel", type=Path)
    WheelImport.wheel = parser.parse_args().wheel.resolve(strict=True)
    ui.check(digest(WheelImport.wheel) == WHEEL_SHA, "Use the original supported wheel")
    os.environ.pop("MEDIACLEAN_HOME", None)
    os.environ.pop("MEDIACLEAN_CODECS", None)
    with tempfile.TemporaryDirectory(prefix="mc-wheel-", dir=ui.PROJECT.parent) as folder:
        root = Path(folder)
        src = root / "Input.wav"
        with wave.open(str(src), "wb") as stream:
            stream.setparams((2, 2, 44100, 0, "NONE", ""))
            stream.writeframes(bytes(2 * 2 * 44100 * 2))
        original = digest(src)
        ui_batch.exercise(root, [src], WheelImport)
        ui.check(digest(src) == original and digest(WheelImport.wheel) == WHEEL_SHA, "Inputs changed")
        print("PASS source WAV and wheel unchanged", flush=True)
