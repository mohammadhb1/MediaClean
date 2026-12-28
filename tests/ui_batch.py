"""Windows x64. Run python -B tests/ui_batch.py after building MediaClean.exe.

Exercise the real queue and worker with two generated silent WAVs. See ui_smoke
for process isolation, message ownership and the private-desktop harness.
"""
import ctypes as C
import json
import os
from pathlib import Path
import shutil
import tempfile
import time
import uuid
import wave

import ui_smoke as ui


TITLE_A, TITLE_B = "Track A", "Track B"
ALBUM, ARTIST = "Batch album", "Only A"
URL = "https://t.me/Pantheon_Of_Melodies"


class Batch(ui.Smoke):
    def point(self, x, y, ctrl=False):
        packed = round(y * self.scale) << 16 | round(x * self.scale)
        self.send(self.main, ui.WM_LBUTTONUP, 8 if ctrl else 0, packed, later=True)

    def row(self, index, ctrl=False):
        # Persian layout, normal row height and standard toolbar.
        self.point(self.width - 165, 86 + 56 + 96 + 27 + index * 54, ctrl)
        time.sleep(0.36)  # The app defers inspection of a newly focused file.

    def key_form(self, vk, title):
        previous = 0

        def opened():
            nonlocal previous
            h = self.dialog()
            # A cold F5 can spend several seconds probing the companion codecs.
            # Do not inject a second key into a disabled owner while its form opens.
            retry = 8.0 if vk == 0x74 else 1.5
            if not h and ui.enabled(self.main) and time.monotonic() - previous > retry:
                previous = time.monotonic()
                self.send(self.main, ui.WM_KEYDOWN, vk, 1, later=True)
            return h

        h = self.until(opened, f"Open {title}", 30)
        ui.check(ui.name(h, title=True) == title, f"Unexpected form for {title}")
        return h

    def tags(self, expected, update=None, multiple=False):
        h = self.key_form(0x71, "ویرایش تگ‌ها")
        body = ui.get_child(h, 30)
        modes = {"title": 101, "artist": 103, "album": 105}
        for k, i in modes.items():
            box = ui.get_child(body, i)
            ui.check(self.send(box, ui.CB_COUNT) == (4 if multiple else 3), f"Selection for {k}")
            if multiple:
                ui.check(self.send(box, 0x147) == 3, f"Untouched {k} must default to unchanged")
            if k in expected:
                actual = self.label(ui.get_child(body, i + 1))
                ui.check(actual == expected[k], f"{k}: expected {expected[k]!r}, got {actual!r}")
        if update:
            k, value = update
            i = modes[k]
            ui.check(self.send(ui.get_child(body, i), ui.CB_SELECT, 2) == 2, "Choose Replace")
            text = C.create_unicode_buffer(value)
            ui.check(self.send(ui.get_child(body, i + 1), 0xC, 0, C.addressof(text)), "Set tag")
        self.finish(h, 1 if update else 2)

    def run(self):
        self.start()
        time.sleep(0.5)
        self.scale = ui.window_dpi(self.main) / 96
        _, _, w, h = ui.bounds(self.main, client=True)
        self.width, self.height = round(w / self.scale), round(h / self.scale)
        ui.check(self.width >= 1000 and self.height >= 580, "Unexpected test viewport")
        self.row(0)
        self.tags({}, ("title", TITLE_A))
        self.row(1)
        self.tags({}, ("title", TITLE_B))
        self.row(0)
        self.row(1, ctrl=True)
        self.tags({}, ("album", ALBUM), multiple=True)
        self.row(1, ctrl=True)  # Deselect the focused track. A must be the sole editor target.
        self.tags({"title": TITLE_A, "album": ALBUM}, ("artist", ARTIST))
        self.row(1)
        self.tags({"title": TITLE_B, "album": ALBUM, "artist": ""})
        self.row(0)
        self.tags({"title": TITLE_A, "artist": ARTIST, "album": ALBUM})
        print("PASS two title overrides survived batch album edit / Ctrl-deselect targets A", flush=True)
        self.row(1, ctrl=True)
        self.point(self.width - 25 - 200 - 8 - 65, 106)  # Signature
        self.until(lambda: self.saved()["profiles"]["Default"].get("signature"), "Enable Signature")
        profile = self.saved()["profiles"]["Default"]
        ui.check(profile["urlTag"] and profile["lyricsLink"] and not profile.get("autoOpen"),
                 "URL, lyrics or default output-folder behavior")
        self.point(100, self.height - 48)  # Clean both selected files.
        directory = self.config.parent / "Metadata Cleaned"
        paths = [directory / f"{s}.wav" for s in ("A", "B")]

        def published():
            self.dialog()  # Surface an unexpected alert immediately.
            return all(p.exists() and p.stat().st_size > 0 for p in paths)

        self.until(published, "Publish both WAVs", 60)
        for i, p in enumerate(paths):
            b = p.read_bytes()
            title, other = (TITLE_A, TITLE_B) if not i else (TITLE_B, TITLE_A)
            ui.check(title.encode() in b and other.encode() not in b and ALBUM.encode() in b,
                     f"Distinct title and shared album in {p.name}")
            ui.check((ARTIST.encode() in b) == (i == 0), f"Artist only on A: {p.name}")
            ui.check(b.count(URL.encode()) == 2 and b"WXXX" in b and b"WOAR" in b and b"USLT" not in b,
                     "One URL per destination and no invented lyrics")
            with wave.open(str(self.config.parent / p.name)) as src, wave.open(str(p)) as dst:
                ui.check(src.getparams() == dst.getparams() and
                         src.readframes(src.getnframes()) == dst.readframes(dst.getnframes()), "WAV audio")
        print("PASS cleaned WAV output tags, Signature URL without invented lyrics, unchanged PCM", flush=True)
        self.row(0)
        h = self.key_form(0x72, "بررسی و مقایسهٔ متادیتا")
        text = C.create_unicode_buffer(65536)
        self.send(ui.get_child(ui.get_child(h, 30), 101), 0xD, len(text), C.addressof(text))
        ui.check(all(token in text.value for token in ("A.wav", TITLE_A, ARTIST, ALBUM, URL)), "F3 report")
        self.finish(h, 2)
        print("PASS F3 result for A", flush=True)
        self.send(self.main, ui.WM_CLOSE, later=True)
        ui.check(ui.wait_for(self.proc.process, 20000) == 0, "Shutdown timeout")
        rc = ui.D()
        ui.win(ui.exit_code(self.proc.process, ui.REF(rc)))
        ui.check(rc.value == 0, f"Exit code {rc.value}")


def exercise(folder, paths=None, scenario=Batch):
    if paths is None:
        paths = [folder / f"{s}.wav" for s in ("A", "B")]
        for i, p in enumerate(paths):
            with wave.open(str(p), "wb") as stream:
                stream.setparams((1, 2, 44100, 0, "NONE", ""))
                stream.writeframes(bytes(88200 + i * 2048))
    exe = folder / "MediaClean.exe"
    config = folder / "MediaClean.settings.json"
    shutil.copyfile(ui.SOURCE, exe)
    config.write_text(json.dumps({"fa": True, "active": "Default", "profiles": {
        "Default": {"fields": {}, "compact": False, "autoOpen": False}}}), encoding="utf-8")
    label = "MediaClean_Batch_" + uuid.uuid4().hex
    previous = ui.win(ui.get_desktop(ui.current_tid()))
    private = ui.win(ui.create_desktop(label, None, None, 0, 0xC3, None))
    proc = ui.Process()
    try:
        ui.win(ui.use_desktop(private))
        ui.dpi_context(ui.H(-4))
        info = ui.Startup()
        info.cb, info.desktop, info.flags, info.show = C.sizeof(info), label, 1, 0
        command = C.create_unicode_buffer(" ".join(f'"{p}"' for p in [exe, *paths]))
        env = {**os.environ, "TMP": str(folder), "TEMP": str(folder)}
        block = C.create_unicode_buffer("\0".join(f"{k}={v}" for k, v in
                                                  sorted(env.items(), key=lambda e: e[0].upper())) + "\0")
        ui.win(ui.create(str(exe), command, None, None, False, 0x400, block, str(folder),
                         ui.REF(info), ui.REF(proc)))
        scenario(private, proc, config).run()
    finally:
        if proc.process:
            if ui.wait_for(proc.process, 500) == 258:
                ui.terminate(proc.process, 1)
                ui.wait_for(proc.process, 5000)
            ui.close(proc.thread)
            ui.close(proc.process)
        ui.use_desktop(previous)
        ui.close_desktop(private)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="mc-batch-", dir=ui.PROJECT.parent) as folder:
        exercise(Path(folder))
