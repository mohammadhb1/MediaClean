"""Run ui_mp3_presets.py <ffmpeg.exe> after building, on Windows x64.

Use seeded noise in a temporary FLAC and the original companion encoder.
Only the isolated desktop runs the app. No user media or settings are read.
"""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

from mutagen.mp3 import BitrateMode, MP3
import ui_batch
import ui_smoke as ui
from ui_conversion import Conversion
from ui_wheel import ENGINE_SHA, digest


PRESETS = "پریست تبدیل"
SAMPLE_RATE, SECONDS = 44100, 4
MODES = {"320": ("-b:a", "320k"), "V0": ("-q:a", "0"), "V2": ("-q:a", "2")}
DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")


def ffmpeg(engine, *args):
    return subprocess.run(
        [engine, "-nostdin", "-v", "error", "-xerror", *args],
        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, check=True,
        creationflags=subprocess.CREATE_NO_WINDOW, timeout=30,
    ).stdout


def make_noise(engine, source):
    noise = f"anoisesrc=color=pink:duration={SECONDS}:sample_rate={SAMPLE_RATE}:amplitude=0.1:seed=372"
    ffmpeg(engine, "-f", "lavfi", "-i", noise, "-ac", "2", "-c:a", "flac", source)


def check_audio(engine, source, output, mode):
    info = MP3(output).info
    ui.check(info.layer == 3 and info.channels == 2 and info.sample_rate == SAMPLE_RATE,
             f"{mode}: unexpected MPEG stream")
    if mode == "320":
        ui.check(info.bitrate_mode == BitrateMode.CBR and info.bitrate == 320000,
                 f"Expected constant 320 kbps, got {info.bitrate} bps ({info.bitrate_mode})")
    else:
        ui.check(info.bitrate_mode == BitrateMode.VBR, f"{mode}: expected variable bitrate")

    # Average bitrate alone cannot distinguish V0 from V2. Compare decoded samples
    # against an independent encode with the requested LAME switch, ignoring tags.
    reference = source.with_name(f"reference-{mode}.mp3")
    ffmpeg(engine, "-i", source, "-c:a", "libmp3lame", *MODES[mode], reference)
    decode = ("-map", "0:a:0", "-f", "s16le", "pipe:1")
    pcm = ffmpeg(engine, "-i", output, *decode)
    ui.check(len(pcm) == SECONDS * SAMPLE_RATE * 2 * 2 and any(pcm), f"{mode}: truncated or silent")
    ui.check(pcm == ffmpeg(engine, "-i", reference, *decode), f"{mode}: wrong encoder setting")
    print(f"PASS MP3 {mode}: {info.bitrate} bps, {info.bitrate_mode}, decoded PCM matches", flush=True)


class Presets(Conversion):
    def select_mode(self, window, mode):
        combo = self.control(window, 100)
        for index in range(self.send(combo, ui.CB_COUNT)):
            ui.check(self.send(combo, ui.CB_SELECT, index) == index, "Select preset")
            self.send(window, ui.WM_COMMAND, (1 << 16) + 100, combo)
            label = self.label(combo).translate(DIGITS).upper()
            if "MP3" in label and mode in label:
                marker = "CBR" if mode == "320" else "VBR"
                ui.check(marker in label, f"Missing {marker} in {label}")
                ui.check(self.send(self.control(window, 101), 0x147) == 0, "Expected Use preset")
                return index
        raise AssertionError(f"Missing MP3 {mode} preset")

    def convert(self, mode):
        self.finish(self.key_form(0x74, "تبدیل و فشرده‌سازی"), another=True)
        preset = self.form(PRESETS)
        index = self.select_mode(preset, mode)
        self.finish(preset, 11, another=True)
        advanced = self.form("تنظیمات تبدیل")
        ui.check(self.label(self.control(advanced, 100)).upper() == "MP3", f"{mode}: wrong codec")
        ui.check(not ui.user_data(self.control(advanced, 101), -21), "Stream copy enabled")
        vbr = bool(ui.user_data(self.control(advanced, 103), -21))
        ui.check(vbr == (mode != "320"), f"{mode}: wrong VBR toggle")
        if vbr:
            quality = int(self.label(self.control(advanced, 104)))
            ui.check(quality == {"V0": 100, "V2": 80}[mode], f"{mode}: quality {quality}")
        else:
            ui.check(int(self.label(self.control(advanced, 102))) == 320, "Wrong bitrate field")
        self.finish(advanced, 16, another=True)
        preset = self.form(PRESETS)
        ui.check(self.send(self.control(preset, 100), 0x147) == index, "Selection lost on Back")
        self.finish(preset, another=True)
        self.finish(self.form("مرور تبدیل"), another=True)

    def run(self):
        self.start()
        root = self.config.parent
        engine = root / "MediaClean.Codecs" / "ffmpeg.exe"
        source, dest = root / "Input.flac", root / "Metadata Cleaned"
        # A previous conversion may have already created Input.mp3 here.
        # Only a newly published file belongs to this preset.
        previous = {source: digest(source)}
        previous.update((path, digest(path)) for path in dest.glob("*.mp3"))

        def published():
            self.dialog()
            return next((p for p in dest.glob("*.mp3") if p not in previous and p.stat().st_size), None)

        for mode in MODES:
            self.convert(mode)
            output = self.until(published, f"Publish MP3 {mode}", 40)
            # Publishing precedes the final idle notification. Wait for F3 to work.
            self.finish(self.key_form(0x72, "بررسی و مقایسهٔ متادیتا"), 2)
            ui.check(all(digest(p) == value for p, value in previous.items()), "Input or prior output changed")
            check_audio(engine, source, output, mode)
            previous[output] = digest(output)

        self.send(self.main, ui.WM_CLOSE, later=True)
        ui.check(ui.wait_for(self.proc.process, 20000) == 0, "Shutdown timeout")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ffmpeg", type=Path, help="Original companion ffmpeg.exe")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="mc-mp3-", dir=ui.PROJECT.parent) as tmp:
        folder = Path(tmp)
        companion = folder / "MediaClean.Codecs" / "ffmpeg.exe"
        companion.parent.mkdir()
        shutil.copyfile(args.ffmpeg, companion)
        ui.check(digest(companion) == ENGINE_SHA, "Expected the approved FFmpeg build")
        os.environ.pop("MEDIACLEAN_CODECS", None)
        src = folder / "Input.flac"
        make_noise(companion, src)
        ui_batch.exercise(folder, [src], Presets)
