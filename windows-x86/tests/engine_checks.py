"""Offline 2.1 regression checks; use PYTHONPATH=src plus the unpacked runtime.

On Windows pass the unpacked tools directory via MEDIACLEAN_TOOLS.
Only synthetic files under the session's temporary directory are used.
"""
import io
import json
import os
import struct
import tempfile
import unittest
import zipfile
import zlib
from pathlib import Path
from unittest.mock import patch

import common

if os.environ.get("MEDIACLEAN_TOOLS"):
    common.ROOT = Path(os.environ["MEDIACLEAN_TOOLS"]).resolve()

import archives
import audit
import music
import pictures
import rules
import video
import worker
from common import ctl, ff
from mutagen.id3 import APIC, ID3, TALB, TCOM, TCON, TIT2, TPE1, USLT
from PIL import Image, PngImagePlugin


def silent_mp3(path, title, lyrics="", header=b"LAME3.100\x01?4"):
    # MPEG-1 Layer III 128 kb/s silence with a synthetic Info block.
    frame = b"\xff\xfb\x90\x64" + bytes(413)
    first = frame[:36] + b"Info" + bytes(4) + header
    path.write_bytes(first.ljust(417, b"\0") + frame * 19)
    t = ID3()
    t.add(TIT2(text=title))
    if lyrics:
        t.add(USLT(lang="eng", text=lyrics))
    t.save(path, v2_version=3)


class EngineChecks(unittest.TestCase):
    def setUp(self):
        ctl.reset()
        tmp = tempfile.TemporaryDirectory(dir=ctl.base)
        self.addCleanup(tmp.cleanup)
        self.addCleanup(audit.stop_all)
        self.addCleanup(ctl.reset)
        self.root = Path(tmp.name)
        self.events = []
        quiet = patch.object(worker, "out", lambda **kw: self.events.append(kw))
        quiet.start()
        self.addCleanup(quiet.stop)
        self.s = worker.Session()
        self.p = rules.profile({})

    def batch(self, op="run", **cfg):
        self.s.batch(dict(op=op, out=self.root / "out"), rules.profile(cfg))

    def test_lame_and_signature(self):
        source = self.root / "song.mp3"
        silent_mp3(source, "Alpha", "hello @old\nexample.org\nlast\nlast2")
        blank = self.root / "no_lyrics.mp3"
        silent_mp3(blank, "Beta")
        self.s.add([source, blank], self.p)
        self.batch(strict=True, signature=True, sites=True, handles=True, trimLast=2)
        for i in (1, 2):
            row = self.s.summaries[i]
            self.assertEqual(row["status"], "verified", row)
            self.assertEqual(row["quality"], "audio identical")
            self.assertFalse(row["reviewKeys"])
            self.assertTrue(row["urlSet"])
            self.assertEqual(row["footerSet"], i == 1)
            self.assertIn("LAME", row["technicalNotes"][0])
            detail = json.loads(self.s.details[i].read_text(encoding="utf8"))
            self.assertEqual(detail["before"]["MPEG:Encoder"], "LAME3.100\x01?4")
            self.assertIn("MPEG:Encoder", detail["inspection"]["technical"])
            self.assertNotIn("ID3v2_3:Title", detail["metadataDiff"]["removed"])
            self.assertEqual(detail["after"].get("ID3v2_3:Title", detail["after"].get("ID3v2_4:Title")),
                             "Alpha" if i == 1 else "Beta")
            tags = music.read(Path(row["output"]))[0]
            self.assertEqual(tags.get("url"), [rules.LINK])
            self.assertEqual(tags.get("lyrics"), ["hello\n\n" + rules.LINK] if i == 1 else None)

    def test_extra_zeroes_after_declared_id3(self):
        source = self.root / "padded.mp3"
        silent_mp3(source, "Keep this title")
        original = source.read_bytes()
        boundary = ID3(source).size
        tags, frames = original[:boundary], original[boundary:]
        for length in (1, 10, 255, 65536, 65537, 1048577):
            with self.subTest(length=length):
                source.write_bytes(tags + bytes(length) + frames)
                self.assertEqual(music.frame_range(source), (boundary + length, len(frames)))
        padded = tags + bytes(10) + frames
        source.write_bytes(padded)
        self.s.add([source], self.p)
        for mode in ("custom", "remove", "deep"):
            with self.subTest(mode=mode):
                self.batch(strict=True, metadataMode=mode)
                row = self.s.summaries[1]
                self.assertEqual(row["status"], "verified", row)
                output = Path(row["output"])
                offset, size = music.frame_range(output)
                self.assertEqual(output.read_bytes()[offset:offset+size], frames)
                self.assertEqual(source.read_bytes(), padded)

    def test_padding_never_hides_damaged_audio(self):
        source = self.root / "damaged.mp3"
        silent_mp3(source, "Title")
        original = source.read_bytes()
        offset = ID3(source).size
        tags, frames = original[:offset], original[offset:]
        first = frames[:417]
        for bad in (bytes(65537), tags + bytes(65537) + b"\xff",
                    tags + bytes(10) + b"junk" + frames, tags + bytes(10) + first,
                    tags + bytes(10) + first + bytes(10) + frames,
                    tags + bytes(10) + frames[:-1], tags + frames + bytes(10) + frames,
                    tags + bytes(10) + first + b"\xff\xfb\x94\x64" + frames[4:]):
            with self.subTest(size=len(bad)):
                source.write_bytes(bad)
                with self.assertRaises(ValueError):
                    music.frame_range(source)

    def test_keep_cover_and_selected_fields(self):
        source = self.root / "with-cover.mp3"
        silent_mp3(source, "Original title")
        id3 = ID3(source)
        id3.add(TPE1(text="Artist"))
        id3.add(TALB(text="Album"))
        id3.add(TCOM(text="Composer"))
        id3.add(TCON(text="Pop"))
        for typ, desc in ((3, "front"), (4, "back")):
            data = io.BytesIO()
            Image.new("RGB", (64, 64), (12, 34, typ)).save(data, format="PNG")
            id3.add(APIC(mime="image/png", type=typ, desc=desc, data=data.getvalue()))
        id3.save(source, v2_version=3, v1=2)
        self.s.add([source], self.p)
        self.batch(fields={"composer": "keep", "genre": "keep"}, signature=True)
        row = self.s.summaries[1]
        self.assertIn("output", row, row)
        output = Path(row["output"])
        self.assertEqual(row["inputCoverCount"], 2)
        self.assertEqual(row["outputCoverCount"], 2)
        self.assertEqual(len(music.read_covers(output)), 2)
        self.assertEqual(music.read(output)[0], dict(title=["Original title"], artist=["Artist"],
                          album=["Album"], composer=["Composer"], genre=["Pop"], url=[rules.LINK], woar=[rules.LINK]))
        detail = json.loads(self.s.details[1].read_text(encoding="utf8"))
        for field in ("Title", "Artist", "Album", "Picture", "PictureType", "Composer", "Genre"):
            key = "ID3v2_3:" + field
            self.assertTrue(key in detail["after"] or key in detail["metadataDiff"]["migrated"])
            self.assertNotIn(key, detail["metadataDiff"]["removed"])
        self.assertTrue(any(k.endswith(":Title") for k in detail["metadataDiff"]["consolidated"]))
        self.s.request(dict(op="info", id=1, source="output"))
        self.assertEqual(self.events[-1]["source"], "output")
        self.assertEqual(self.events[-1]["count"], 2)
        self.assertTrue(Path(self.events[-1]["picture"]).exists())
        self.assertEqual(self.s.items[1]["path"], source)
        dest = self.root / "cover.png"
        self.s.request(dict(op="getcover", id=1, source="output", index=1, path=dest))
        self.assertEqual(dest.read_bytes(), music.read_covers(output)[1][0])

    def test_migrated_not_deleted(self):
        keys = ["Title", "Artist", "Picture", "PictureType", "Copy1:Picture", "Album"]
        old = {"ID3v2_3:" + key: "value" for key in keys}
        old["ID3v1:Copy1:Title"] = "value"
        new = {"ID3v2_4:" + key: "value" for key in keys}
        result = worker.metadata_diff(old, new)
        self.assertEqual(result["removed"], [])
        self.assertEqual(result["added"], [])
        self.assertEqual(result["consolidated"]["ID3v1:Copy1:Title"], "ID3v2_4:Title")
        self.assertEqual(result["migrated"]["ID3v2_3:Picture"], "ID3v2_4:Picture")

    def test_release_encoder_suffix(self):
        source = self.root / "release.mp3"
        silent_mp3(source, "Test", header=b"LAME3.99r")
        self.s.add([source], self.p)
        for options in (dict(strict=True, signature=True), dict(metadataMode="deep")):
            self.batch(**options)
            row = self.s.summaries[1]
            self.assertEqual(row["status"], "verified", row)
            self.assertEqual(music.audioid(source), music.audioid(Path(row["output"])))
            report = json.loads(self.s.details[1].read_text(encoding="utf8"))
            self.assertEqual(report["verifiedTags"], music.read(Path(row["output"]))[0])
            self.assertIn("MPEG:Encoder", report["inspection"]["technical"])
        for name in ("LAME3.99r@ad", "LAME3.99rr", "LAME3.99r private"):
            self.assertFalse(audit.known_lame_header(name))

    def test_encoder_exemption_is_narrow(self):
        name = "MPEG:Encoder"
        original = {name: "LAME3.100\x01?4"}
        for value in ("my private string", "LAME3.100 @id", "LAME3.100\x01?4SECRET", "LAME3.100\x01?5"):
            g = audit.classified({name: value}, {}, verified_mp3_input=original)
            self.assertIn(name, g["review"])
        self.assertIn(name, audit.classified(original, {})["review"])
        for value in ("Unknown", "LAME3.100 @id"):
            raw = {name: value}
            self.assertIn(name, audit.classified(raw, {}, verified_mp3_input=raw)["review"])

    def test_strict_rejects_unknown_encoder(self):
        path = self.root / "extra.mp3"
        silent_mp3(path, "A", header=b"LAME3.100 CUSTOM")
        self.s.add([path], self.p)
        self.batch(strict=True)
        self.assertEqual(self.s.summaries[1]["status"], "error")
        self.assertIn("MPEG:Encoder", self.s.summaries[1]["note"])
        self.assertFalse((self.root / "out" / path.name).exists())

    def test_distinct_duplicates(self):
        tracks = [self.root / (i + ".mp3") for i in "ABC"]
        silent_mp3(tracks[0], "A")
        silent_mp3(tracks[1], "B")
        tracks[2].write_bytes(tracks[1].read_bytes())
        self.s.add(tracks, self.p)
        self.batch("dups")
        self.assertEqual([self.s.summaries[i]["status"] for i in (1, 2, 3)],
                         ["unique", "sameAudio", "duplicate"])
        self.assertEqual(self.s.summaries[3]["note"], "#2")

    def test_playlist_preview_and_write(self):
        a, b, cue, m3u = (self.root / name for name in ("A.mp3", "B.mp3", "x.cue", "x.m3u"))
        silent_mp3(a, "B")
        silent_mp3(b, "C")
        cue.write_bytes(b'FILE "A.mp3" MP3\r\nFILE "B.mp3" MP3\r\n')
        m3u.write_bytes(b"#EXTM3U\r\na.mp3\r\nB.mp3\r\n")
        self.s.add([a, b, cue, m3u], self.p)
        self.batch("dry", rename="{title}")
        self.assertFalse((self.root / "out").exists())
        expected = [b'FILE "B.mp3" MP3\r\nFILE "C.mp3" MP3\r\n', b"#EXTM3U\r\nB.mp3\r\nC.mp3\r\n"]
        for i, value in enumerate(expected, 3):
            d = json.loads(self.s.details[i].read_text(encoding="utf8"))
            self.assertEqual(d["planned"]["text"], [value.decode()])
        self.batch(rename="{title}")
        for i, value in enumerate(expected, 3):
            self.assertEqual(Path(self.s.summaries[i]["output"]).read_bytes(), value)

    def test_nested_archive_collision(self):
        inner = io.BytesIO()
        with zipfile.ZipFile(inner, "w") as z:
            z.writestr("song.txt", "inner")
        outer = self.root / "outer.zip"
        with zipfile.ZipFile(outer, "w") as z:
            z.writestr("album.zip", inner.getvalue())
            z.writestr("album/song.txt", "original")
        self.s.add([outer], self.p)
        self.assertEqual(len(self.s.items), 2)
        self.batch(zip=True)
        with zipfile.ZipFile(self.root / "out" / "MediaClean.zip") as z:
            self.assertEqual({z.read(f) for f in z.namelist()}, {b"inner", b"original"})

    def test_cancel_before_zip_publication(self):
        source = self.root / "one.txt"
        source.write_bytes(b"untouched")
        self.s.add([source], self.p)
        original = archives.build_zip

        def request_cancel(*args):
            original(*args)
            ctl.local_cancel.set()

        with patch.object(archives, "build_zip", request_cancel):
            with self.assertRaises(common.Cancelled):
                self.batch(zip=True)
        self.assertFalse((self.root / "out" / "MediaClean.zip").exists())
        self.assertEqual(self.s.summaries[1]["status"], "cancelled")

    def test_qualified_metadata(self):
        p = dict(self.p, mediaFields={"XMP:Description": "keep"})
        raw = {"PNG:Description": "private"}
        self.assertEqual(worker.media_edits(p, raw), {})
        raw["XMP-dc:Description"] = "keep"
        self.assertEqual(worker.media_edits(p, raw), {"XMP:Description": "keep"})
        self.assertIn("PNG:Description", audit.classified(raw, p["mediaFields"])["review"])
        raw["XMP-dc:Copy1:Description"] = "conflicting"
        with self.assertRaises(ValueError):
            worker.media_edits(p, raw)

    def test_png_metadata_write_and_keep(self):
        original = self.root / "art.png"
        info = PngImagePlugin.PngInfo()
        info.add_text("Description", "private")
        Image.new("RGB", (8, 8), "red").save(original, pnginfo=info)
        self.s.add([original], self.p)
        self.batch(mediaFields={"XMP:Description": "keep"})
        output = Path(self.s.summaries[1]["output"])
        self.assertNotIn(b"private", output.read_bytes())
        self.batch(mediaFields={"XMP:Description": "=public"})
        self.assertIn("output", self.s.summaries[1], self.s.summaries[1])
        output = Path(self.s.summaries[1]["output"])
        self.assertEqual(audit.qualified_value(audit.extract(output), "XMP:Description"), "public")

    def test_hdr_png(self):
        src = self.root / "hdr.png"
        dest = self.root / "clean.png"
        Image.new("RGB", (8, 8), "red").save(src)
        original = src.read_bytes()
        hdr = {b"cICP": bytes((9, 16, 0, 1)), b"cLLi": bytes(8), b"mDCv": bytes(24)}
        chunks = b"".join(struct.pack(">I", len(v)) + k + v + struct.pack(">I", zlib.crc32(k + v))
                          for k, v in hdr.items())
        src.write_bytes(original[:33] + chunks + original[33:])
        pictures.strip(src, dest, self.p)
        self.assertEqual(pictures.png_color(dest), hdr)
        dest.write_bytes(original)
        with self.assertRaises(ValueError):
            pictures.verify_png_color(src, dest)

    def test_mkv_attachment(self):
        src, dest, image, font = (self.root / x for x in ("v.mkv", "out.mkv", "pixel.png", "private.ttf"))
        Image.new("RGB", (64, 48), "red").save(image)
        font.write_bytes(b"synthetic attachment" * 15)
        ff(["-i", image, "-c:v", "libx264", "-pix_fmt", "yuv420p", "-attach", font,
            "-metadata:s:t:0", "mimetype=application/x-truetype-font", src])
        video.clean(src, dest, dict(self.p, attachments=True))
        self.assertEqual([s[2] for s in video.probe(dest)[0] if s[1] == "Attachment"], ["ttf"])
        self.assertIn(font.read_bytes(), dest.read_bytes())
        self.assertNotIn(b"private.ttf", dest.read_bytes())

    def test_audio_only_mp4_uses_music_profile_on_first_pass(self):
        mp3, mp4 = self.root / "x.mp3", self.root / "x.mp4"
        silent_mp3(mp3, "Source")
        ff(["-i", mp3, "-c", "copy", mp4])
        self.s.add([mp4], self.p)
        self.s.batch(dict(op="dry", byType={"music": {"fields": {"title": "=Good"}},
                                             "video": {"fields": {"title": "=Bad"}}}), self.p)
        self.assertEqual(self.s.summaries[1]["type"], "music")
        detail = json.loads(self.s.details[1].read_text(encoding="utf8"))
        self.assertEqual(detail["planned"]["title"], ["Good"])

    def test_common_promos_and_refresh(self):
        playlist = self.root / "mix.zip"
        with zipfile.ZipFile(playlist, "w") as z:
            for n in range(100):
                z.writestr(f"{n}.txt", f"track {n}\nshared chorus\nFollow us on Telegram\nlast\nend")
        self.s.add([playlist], self.p)
        self.batch(side="clean", smartCommon=True, trimLast=2, threads=3)
        for i, row in self.s.summaries.items():
            self.assertIn("output", row, row)
            text = Path(row["output"]).read_text(encoding="utf8")
            self.assertEqual(text, f"track {i-1}\nshared chorus")
        saved = self.s.details[1].read_bytes()
        self.s.request(dict(op="detail", id=1, refresh=True, cfg=dict(side="clean", trimLast=1)))
        self.assertIn("last", self.events[-1]["data"]["planned"]["text"][0])
        self.assertEqual(self.s.details[1].read_bytes(), saved)

    def test_cli_profiles(self):
        cfg = self.root / "settings.json"
        src = self.root / "song.mp3"
        silent_mp3(src, "Input", "hello")
        cfg.write_text(json.dumps({
            "active": "Default", "music": "Songs",
            "profiles": {
                "Default": {"fields": {"title": "=Main"}},
                "Songs": {"fields": {"title": "=Audio"}, "signature": False},
            },
        }), encoding="utf8")
        args = ["MediaClean", "--config", str(cfg), "--signature", str(src)]
        for flags, title in (([], "Audio"), (["--profile", "Default"], "Main")):
            with patch("sys.argv", [*args, *flags, "--inspect"]):
                worker.cli()
            d = self.events[-1]["data"]
            self.assertEqual(d["planned"]["title"], [title])
            self.assertEqual(d["planned"]["url"], [rules.LINK])
        with patch("sys.argv", [*args, "--dry-run"]):
            worker.cli()
        self.assertTrue(any(ev["event"] == "row" and ev["row"]["status"] == "preview"
                            and ev["row"]["urlSet"] for ev in self.events))
        self.assertFalse((self.root / "Metadata Cleaned").exists())
        with patch("sys.argv", [*args, "--profile", "Missing"]):
            with self.assertRaises(ValueError):
                worker.cli()


if __name__ == "__main__":
    try:
        unittest.main(verbosity=2)
    finally:
        audit.stop_all()
        ctl.clean()
