"""Packaged Windows F2 regression for independent WOAR and WXXX edits."""
import ctypes as C
import os
from pathlib import Path
import tempfile
import time

from mutagen.id3 import ID3, WXXX
from ui_batch import Batch, exercise, ui
from windows_url_checks import author_url, check, silent_mp3

WINDOWS = "https://windows.test/track"
ARTIST = "https://artist.test/page"
CHANNEL = "https://channel.test/news"


class AuthorEditor(Batch):
    def run(self):
        self.start()
        self.scale = ui.window_dpi(self.main) / 96
        width, height = ui.bounds(self.main, client=True)[2:]
        self.width = round(width / self.scale)
        self.row(0)
        time.sleep(1)
        h = self.key_form(0x71, "ویرایش تگ‌ها")
        body = ui.get_child(h, 30)
        author, channel = 127, 130
        # The Windows property handler may add a damaged-channel notice before ReplayGain.
        entries = {n:self.label(ui.get_child(body, n)) for n in range(136, 141) if ui.get_child(body, n)}
        lyric = next((n for n, value in entries.items() if value == "First verse"), None)
        assert lyric is not None, entries
        assert self.send(ui.get_child(body, lyric+1), ui.CB_COUNT) == 3
        assert self.label(ui.get_child(body, author + 1)) == WINDOWS
        assert self.label(ui.get_child(body, channel + 1)) not in {"Channel", "hannel"}
        assert self.send(ui.get_child(body, author), 0x147) == 3  # auto
        for control, value in ((author, ARTIST), (channel, CHANNEL)):
            assert self.send(ui.get_child(body, control), ui.CB_SELECT, 2) == 2
            buffer = C.create_unicode_buffer(value)
            assert self.send(ui.get_child(body, control + 1), 0xC, 0, C.addressof(buffer))
        self.finish(h)
        self.point(100, round(height / self.scale) - 48)
        result = self.config.parent / "Metadata Cleaned" / "track.mp3"
        self.until(result.is_file, "Save MP3 with separate URL tags", 60)
        tags = ID3(result)
        assert tags["WXXX:Channel"].url == CHANNEL
        assert [f.url for f in tags.getall("WOAR")] == [ARTIST]
        # Publication precedes the queue completion event. Wait until F3
        # can inspect the completed result before asking the app to close.
        self.row(0)
        h = self.key_form(0x72, "بررسی و مقایسهٔ متادیتا")
        text = C.create_unicode_buffer(65536)
        self.send(ui.get_child(ui.get_child(h, 30), 101), 0xD, len(text), C.addressof(text))
        report = text.value
        assert ARTIST in report and CHANNEL in report
        self.finish(h, 2)
        self.send(self.main, ui.WM_CLOSE, later=True)
        ui.check(ui.wait_for(self.proc.process, 20000) == 0, "Shutdown timeout")


def main():
    for name in ("MEDIACLEAN_TOOLS", "MEDIACLEAN_HOME", "MEDIACLEAN_CODECS", "PYTHONPATH"):
        os.environ.pop(name, None)
    with tempfile.TemporaryDirectory(dir=ui.PROJECT.parent) as tmp:
        folder = Path(tmp)
        source = folder / "track.mp3"
        silent_mp3(source, "Synthetic track", "First verse")
        tags = ID3(source)
        tags.add(WXXX(encoding=3, desc="Channel", url=CHANNEL))
        tags.save(source, v2_version=3)
        check(C.windll.ole32.CoInitializeEx(None, 2))
        try:
            assert author_url(source, WINDOWS) == WINDOWS
        finally:
            C.windll.ole32.CoUninitialize()
        original = source.read_bytes()
        exercise(folder, [source], AuthorEditor)
        check(C.windll.ole32.CoInitializeEx(None, 2))
        try:
            assert author_url(folder / "Metadata Cleaned" / source.name) == ARTIST
        finally:
            C.windll.ole32.CoUninitialize()
        assert source.read_bytes() == original
        print("PASS Windows Details to F2 and back, separate author and channel, original unchanged")


if __name__ == "__main__":
    main()
