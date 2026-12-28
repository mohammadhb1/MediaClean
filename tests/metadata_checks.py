"""Synthetic checks for the 2.4 metadata, queue and history policies."""
import io
import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

import engine_checks as fixtures
from engine_checks import (audit, ctl, music, rules, worker, silent_mp3,
                           ID3, APIC, TPE1, TALB, Image, PngImagePlugin)
from mutagen.id3 import PRIV, TXXX


class Policies(unittest.TestCase):
    setUp = fixtures.EngineChecks.setUp
    batch = fixtures.EngineChecks.batch

    def song(self, name="song.mp3"):
        src = self.root / name
        silent_mp3(src, "Song @old", "hello @old\nexample.com")
        tags = ID3(src)
        tags.add(TPE1(text="Artist"))
        tags.add(TALB(text="Album"))
        tags.add(TXXX(desc="Code", text="old"))
        tags.add(PRIV(owner="extra", data=b"private"))
        b = io.BytesIO()
        Image.new("RGBA", (1000, 100), (12, 34, 56, 55)).save(b, "PNG")
        tags.add(APIC(desc="front", mime="image/png", type=3, data=b.getvalue()))
        tags.save(src, v2_version=3)
        self.s.add([src], self.p)
        return src

    def output(self, i=1):
        row = self.s.summaries[i]
        self.assertIn("output", row, row)
        return Path(row["output"])

    def test_bare_or_exact(self):
        src = self.song()
        original = src.read_bytes()
        self.batch(metadataMode="keep", fields={"title": "remove"}, handles=True,
                   signature=True, cover="remove")
        self.assertEqual(self.output().read_bytes(), original)
        self.batch(metadataMode="remove", signature=True)
        self.assertEqual(music.read(self.output())[0], {})
        self.assertEqual(music.read_covers(self.output()), [])
        self.assertNotIn(b"private", self.output().read_bytes())
        self.assertEqual(music.audioid(self.output()), music.audioid(src))
        self.batch(metadataMode="deep", signature=True, tagSelection={"title": "keep", "cover": "keep"})
        self.assertEqual(music.read(self.output())[0], {})
        self.assertEqual(music.read_covers(self.output()), [])
        self.assertEqual(src.read_bytes(), original)
        self.assertIn("deep_verified", self.s.summaries[1]["reasonCodes"])

    def test_keep_conflicting_legacy_fields(self):
        src = self.song()
        trailer = bytearray(b"TAG" + bytes(125))
        trailer[3:9] = b"legacy"
        trailer[33:40] = b"private"
        trailer[126:128] = bytes([7, 13])
        with src.open("ab") as f:
            f.write(trailer)
        self.batch(metadataMode="keep", tagSelection={"artist": "remove"})
        updated = self.output().read_bytes()[-128:]
        trailer[33:63] = bytes(30)
        self.assertEqual(updated, trailer)
        self.assertNotIn("artist", music.read(self.output())[0])

    def test_balanced_lyrics_and_cover_exceptions(self):
        src = self.song()
        self.s.request({"op":"catalog", "ids":[1], "catalogMode":"balanced"})
        catalog = self.events[-1]
        for key in ("cover", "lyrics", "title", "artist"):
            self.assertEqual(catalog["actions"][key], "remove")
        self.batch(metadataMode="balanced", signature=True, tagSelection={"cover":"keep", "lyrics":"keep"})
        self.assertEqual(music.read(self.output())[0], {"lyrics":music.read(src)[0]["lyrics"]})
        self.assertEqual(music.read_covers(self.output()), music.read_covers(src))
        self.assertEqual(music.audioid(src), music.audioid(self.output()))

    def test_video_inventory_and_edit(self):
        image = self.root/"sample.png"
        src = self.root/"movie.mp4"
        Image.new("RGB", (96,64), "green").save(image)
        fixtures.ff(["-i", image, "-c:v", "libx264", "-metadata", "title=First",
                     "-metadata", "comment=Original", src])
        self.s.add([src], self.p)
        self.s.request({"op":"catalog", "ids":[1], "supplement":True})
        fields = self.events[-1]
        self.assertEqual(fields["values"]["ItemList:Title"], "First")
        self.assertEqual(fields["raw"]["FFmetadata:Container:title"], "First")
        self.batch(mediaFields={"ItemList:Title":"=Second","ItemList:Comment":"remove"},scrubEncoder=False)
        raw = audit.extract(self.output())
        self.assertEqual(raw["ItemList:Title"], "Second")
        self.assertNotIn("ItemList:Comment", raw)
        self.assertEqual(music.streamid(src, "V"), music.streamid(self.output(), "V"))

    def test_selection(self):
        src = self.song()
        self.s.request({"op":"catalog", "ids":[1]})
        self.assertTrue({"artist","title","x:code","lyrics","cover"} <= set(self.events[-1]["keys"]))
        self.batch(metadataMode="keep", tagSelection={"artist":"remove", "cover":"remove", "x:code":"remove"})
        self.assertEqual(music.read(self.output())[0], {k:v for k,v in music.read(src)[0].items()
                                                         if k not in {"artist","x:code"}})
        self.assertEqual(music.read_covers(self.output()), [])
        self.assertIn(b"private", self.output().read_bytes())
        self.batch(metadataMode="remove", tagSelection={"artist":"keep","cover":"keep"})
        self.assertEqual(music.read(self.output())[0], {"artist":["Artist"]})
        self.assertEqual(music.read_covers(self.output()), music.read_covers(src))
        self.batch(tagSelection={"artist":"remove","x:code":"keep"})
        out = music.read(self.output())[0]
        self.assertEqual(out["x:code"],["old"])
        self.assertNotIn("artist", out)
        self.assertIn("album", out)

    def test_keep_image_and_independent_tags(self):
        art = self.root/"private.png"
        tags = PngImagePlugin.PngInfo()
        tags.add_text("Description","hide")
        tags.add_text("Title","keep")
        Image.new("RGB", (28,37), "blue").save(art, pnginfo=tags)
        self.s.add([art], self.p)
        self.s.request({"op":"catalog","ids":[1]})
        self.assertIn("PNG:Description", self.events[-1]["keys"])
        self.batch(metadataMode="keep")
        self.assertEqual(art.read_bytes(),self.output().read_bytes())
        self.batch(metadataMode="keep", tagSelection={"PNG:Description":"remove"})
        raw = audit.extract(self.output())
        self.assertNotIn("PNG:Description",raw)
        self.assertEqual(raw["PNG:Title"],"keep")
        self.batch(metadataMode="remove", tagSelection={"PNG:Title":"keep"})
        raw = audit.extract(self.output())
        self.assertNotIn("PNG:Description",raw)
        self.assertEqual(raw["PNG:Title"],"keep")
        self.batch(metadataMode="deep")
        self.assertNotIn(b"hide",self.output().read_bytes())
        self.assertNotIn(b"keep",self.output().read_bytes())

    def test_deep_video_and_wave(self):
        import wave
        art = self.root / "frame.jpg"
        im = Image.new("RGB", (64,48), "red")
        exif = Image.Exif()
        exif[315] = "private"
        im.save(art, exif=exif)
        frame = self.root / "frame.png"
        im.save(frame)
        video = self.root / "v.mp4"
        fixtures.ff(["-i", frame, "-c:v", "libx264", "-pix_fmt", "yuv420p",
                     "-metadata", "title=private", video])
        wav = self.root / "s.wav"
        with wave.open(str(wav), "wb") as o:
            o.setparams((1,2,44100,0,"NONE",""))
            o.writeframes(bytes(88200))
        music.writetags(wav, {"title":["private"]}, [], {})
        self.s.add([art, wav, video], self.p)
        self.batch(metadataMode="deep")
        for idx in (1,2,3):
            with self.subTest(idx=idx):
                self.assertNotIn(b"private", self.output(idx).read_bytes())
                self.assertIn("deep_verified", self.s.summaries[idx]["reasonCodes"])

    def test_separate_results(self):
        src = self.song()
        self.batch(zip=True)
        target = self.output()
        self.batch("dry")
        self.batch("dups")
        self.s.request({"op":"detail","id":1,"source":"preview"})
        self.assertIn("planned", self.events[-1]["data"])
        self.s.request({"op":"detail","id":1,"source":"output"})
        self.assertEqual(self.events[-1]["data"]["destination"],str(target))
        self.s.request({"op":"getcover","id":1,"source":"output"})
        pic = self.events[-1]
        self.assertEqual((pic["event"],pic["width"]),("cover",1000))
        with Image.open(pic["path"]) as im:
            self.assertEqual(im.getpixel((10,10)), (12,34,56,55))
        with self.assertRaises(ValueError):
            self.s.request({"op":"getcover","id":1,"path":self.root/"wrong.jpg"})
        self.assertFalse((self.root/"wrong.jpg").exists())
        dest = self.root / "original.png"
        self.s.request({"op":"getcover","id":1,"path":dest})
        self.assertEqual(dest.read_bytes(),music.read_covers(src)[0][0])

    def test_report_scopes(self):
        self.song("a.mp3")
        self.song("b.mp3")
        for i in [1,2]:
            self.s.batch({"op":"run","ids":[i]},self.p)
        for scope,expected in [("last",[2]), ("all",[1,2]), ("selected",[1]), ("published",[1,2])]:
            dest = self.root/(scope+".json")
            self.s.request(dict(op="report", path=dest, scope=scope, ids=[1]))
            raw = dest.read_text(encoding="utf8")
            self.assertNotIn("Artist", raw)
            self.assertNotIn(".mp3", raw)
            report = json.loads(raw)
            self.assertEqual([r["id"] for r in report["files"]], expected)
            self.assertEqual(report["files"][0]["reasonCodes"], ["audio_encoder_preserved"])

    def test_queue_archive(self):
        src = self.root/"album.zip"
        with zipfile.ZipFile(src,"w") as z:
            z.writestr("a.txt","alpha")
            z.writestr("b.txt","beta")
        self.s.add([src], self.p)
        with patch.object(worker.archives, "unpack", side_effect=AssertionError):
            self.s.add([src],self.p)
        self.assertEqual(self.s.import_failures, 0)
        self.assertEqual(len(self.s.items), 2)
        self.s.drop([1])
        self.s.add([src],self.p)
        self.assertEqual(len(self.s.items),2)
        temps = list(self.s.extractions)
        self.s.drop([2,3])
        self.assertTrue(all(not folder.exists() for folder in temps))
        self.assertFalse(self.s.archive_entries)

    def test_custom_override_restores_inactive_rules(self):
        raw = dict(self.p, metadataMode="deep", signature=True, trimLast=2, cover="keep")
        p = rules.profile(raw)
        req = {"cfg":raw, "overrides":{"1":{"metadataMode":"custom", "tagSelection":{}}}}
        row = worker.config_for(req, p, {"id":1}, "music")
        self.assertTrue(row["signature"])
        self.assertEqual(row["trimLast"], 2)
        self.assertEqual(row["cover"], "keep")
        self.assertFalse(worker.config_for(req, p, {"id":2}, "music")["signature"])

    def test_override_and_read_failures(self):
        p = dict(self.p,mediaFields={"EXIF:Artist":"keep"})
        out = worker.config_for({"overrides":{"1":{"mediaFields":{"XMP:Description":"=new"}}}},
                                p, {"id":1}, "image")
        self.assertEqual(out["mediaFields"],{"EXIF:Artist":"keep","XMP:Description":"=new"})
        src = self.root/"good.txt"
        src.write_text("text")
        with patch("sys.argv", ["MediaClean", "--dry-run", str(src), str(self.root/"missing.txt")]):
            with self.assertRaises(SystemExit) as failure:
                worker.cli()
            self.assertEqual(failure.exception.code, 2)


if __name__=="__main__":
    try:
        unittest.main(verbosity=2)
    finally:
        audit.stop_all()
        ctl.clean()

