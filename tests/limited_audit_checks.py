"""Use the engine_checks environment. MEDIACLEAN_CODECS enables real MP2 and True Audio fixtures."""
import json
import os
import subprocess
import unittest
from pathlib import Path
from unittest.mock import patch

import engine_checks as fixtures
from engine_checks import Image, PngImagePlugin, audit, music, silent_mp3


class LimitedAudit(unittest.TestCase):
    setUp = fixtures.EngineChecks.setUp
    batch = fixtures.EngineChecks.batch

    def make_audio(self, ext):
        helper = os.environ.get("MEDIACLEAN_CODECS")
        if not helper:
            self.skipTest("Set MEDIACLEAN_CODECS to an approved extended FFmpeg")
        path = self.root / ("native." + ext)
        subprocess.run([helper, "-v", "error", "-f", "lavfi", "-i", "anullsrc=d=1",
                        "-c:a", ext, "-metadata", "title=Intro", "-metadata", "comment=Test",
                        str(path)], check=True)
        self.s.add([path], self.p)
        return path

    def assert_limited(self, reader):
        row = self.s.summaries[1]
        self.assertEqual(row["status"], "review", row)
        self.assertTrue(row["limitedAudit"])
        self.assertEqual(row["auditBackend"], reader)
        self.assertIn("limited_audit", row["reasonCodes"])
        detail = json.loads(self.s.details[1].read_text(encoding="utf8"))
        self.assertIn(reader, " ".join(detail["warnings"]))
        self.assertTrue(detail["limitedAudit"])
        return Path(row["output"])

    def assert_checked(self, reader="Mutagen + FFmpeg"):
        row = self.s.summaries[1]
        self.assertEqual(row["status"], "verified", row)
        self.assertFalse(row["limitedAudit"])
        self.assertEqual(row["auditBackend"], "MediaClean + " + reader)
        self.assertNotIn("limited_audit", row.get("reasonCodes", []))
        return Path(row["output"])

    def test_mp2(self):
        path = self.make_audio("mp2")
        self.s.request({"op": "detail", "id": 1})
        self.assertEqual(self.events[-1]["data"]["before"]["File:FileType"], "MP2")
        self.batch(fields={"artist": "=Studio"})
        clean = self.assert_checked()
        self.assertEqual(music.audioid(clean), music.audioid(path))
        self.assertEqual(music.read(clean)[0]["artist"], ["Studio"])
        self.s.request({"op": "info", "id": 1, "source": "output"})
        self.assertFalse(self.events[-1]["limitedAudit"])
        self.s.add([clean], self.p)
        for policy in (dict(strict=True), dict(metadataMode="deep")):
            self.batch(**policy)
            self.assertEqual(self.assert_checked().read_bytes(), path.read_bytes())
            second = self.s.summaries[2]
            self.assertEqual(second["status"], "verified", second)
            output = Path(second["output"])
            self.assertEqual(music.audioid(output), music.audioid(path))
            if policy.get("metadataMode") == "deep":
                self.assertEqual(output.read_bytes(), path.read_bytes())
            else:
                self.assertEqual(music.read(output)[0]["artist"], ["Studio"])
            self.assertEqual(music.read(clean)[0]["artist"], ["Studio"])

    def test_block_unaccounted_bytes(self):
        path = self.make_audio("mp2")
        from audio_audit import inspect
        def residual(p):
            tags = inspect(p)
            tags["Structural:MetadataBytes"] = 1
            return tags
        for result in (residual, lambda p: inspect(p) if p == path else None):
            with patch("audio_audit.inspect", side_effect=result):
                self.batch(metadataMode="deep")
                self.assertEqual(self.s.summaries[1]["status"], "error")
                self.assertNotIn("output", self.s.summaries[1])

    def test_true_audio_ape(self):
        path = self.make_audio("tta")
        original = path.read_bytes()
        # This build writes a 131-byte APE block. "APETAGEX"[3:6] looks like ID3v1.
        self.assertEqual(original[-131:-123], b"APETAGEX")
        self.assertEqual(music.raw_bounds(path), (0, len(original) - 131))
        self.assertEqual(music.read(path)[0]["title"], ["Intro"])
        self.batch(metadataMode="keep", tagSelection={"comment": "remove"})
        kept = self.assert_checked()
        self.assertNotIn("comment", music.read(kept)[0])
        self.assertEqual(music.read(kept)[0]["title"], ["Intro"])
        self.batch(metadataMode="deep")
        clean = self.assert_checked()
        self.assertEqual(clean.read_bytes(), original[:-131])
        self.assertEqual(path.read_bytes(), original)
        self.assertEqual(music.read(clean)[0], {})

    def test_partial_image(self):
        path = self.root / "image.png"
        tags = PngImagePlugin.PngInfo()
        tags.add_text("Description", "hidden")
        Image.new("RGB", (37, 51), "green").save(path, pnginfo=tags)
        self.s.add([path], self.p)
        with patch.object(audit, "extract", side_effect=audit.UnsupportedFormat("Unknown file type")):
            self.batch(metadataMode="deep")
            clean = self.assert_checked("Pillow")
            self.assertNotIn(b"hidden", clean.read_bytes())
            self.s.request({"op": "catalog", "ids": [1]})
            self.assertIn("PNG:Description", self.events[-1]["keys"])
            self.batch(mediaFields={"PNG:Description": "=متن تازه"})
            output = Path(self.s.summaries[1]["output"])
            self.assertEqual(audit.scan(output, "image")[0]["PNG:Description"], "متن تازه")
            self.assertNotIn(b"hidden", output.read_bytes())
            self.batch(mediaFields={"XMP:Description": "keep"})
            self.assertEqual(self.s.summaries[1]["status"], "error")

    def test_unsupported_variant(self):
        path = self.root / "image.png"
        Image.new("RGB", (37, 51), "green").save(path)
        self.s.add([path], self.p)
        with patch.object(audit, "extract", side_effect=audit.UnsupportedFormat("Unknown file type")), \
                patch("visual_audit.inspect", return_value=None):
            self.batch()
            self.assert_limited("Pillow")
            self.batch(metadataMode="deep")
            self.assertEqual(self.s.summaries[1]["status"], "error")

    def test_video(self):
        path = self.root / "movie.mp4"
        image = self.root / "frame.png"
        Image.new("RGB", (96, 64), "green").save(image)
        fixtures.ff(["-i", image, "-c:v", "libx264", "-metadata", "title=Sensitive", path])
        self.s.add([path], self.p)
        raw = {"ExifTool:Warning": "Unsupported file type", "File:FileType": "MP4"}
        with patch.object(audit, "extract", return_value=raw):
            self.batch(scrubEncoder=False)  # Keep the original AVC SEI when comparing packets.
            row = self.s.summaries[1]
            self.assertEqual(row["status"], "review")
            self.assertFalse(row["limitedAudit"])
            self.assertEqual(row["auditBackend"], "MediaClean + FFmpeg")
            clean = Path(row["output"])
            self.assertEqual(music.streamid(path, "V"), music.streamid(clean, "V"))
            details = json.loads(self.s.details[1].read_text(encoding="utf8"))
            self.assertIn("Sensitive", str(details["before"]))
            self.assertNotIn("Sensitive", str(details["after"]))
            self.assertIn("FFmetadata:AVC:SEI", details["after"])
            self.s.request({"op": "catalog", "ids": [1]})
            self.assertIn("ItemList:Title", self.events[-1]["keys"])
            self.batch(mediaFields={"ItemList:Title": "=New title"}, scrubEncoder=False)
            output = Path(self.s.summaries[1]["output"])
            self.assertEqual(audit.scan(output, "video")[0]["ItemList:Title"], "New title")
            self.assertEqual(music.streamid(path, "V"), music.streamid(output, "V"))
            self.batch(metadataMode="deep")
            self.assert_checked("FFmpeg")

    def test_errors_not_silently_accepted(self):
        path = self.root / "sample.mp3"
        silent_mp3(path, "A")
        for exc in (ValueError("File format error"), TimeoutError(), fixtures.common.Cancelled()):
            with patch.object(audit, "extract", side_effect=exc), self.assertRaises(type(exc)):
                audit.scan(path, "music")
        path = self.root / "invalid.mp2"
        path.write_bytes(b"not media")
        with self.assertRaises(ValueError):
            audit.scan(path, "music")

    def test_missing_tool(self):
        source = self.root / "source.mp3"
        silent_mp3(source, "Title", "Line one\nLine two")
        self.s.add([source], self.p)
        with patch.object(audit, "extract", side_effect=FileNotFoundError()), patch.object(
                audit, "tool", return_value=self.root / "no-exiftool.exe"):
            self.batch()
            clean = self.assert_limited("Mutagen + FFmpeg")
            self.assertEqual(self.s.summaries[1]["auditReason"], "tool_unavailable")
            self.assertEqual(music.audioid(source), music.audioid(clean))
            self.assertEqual(music.read(clean)[0]["lyrics"], ["Line one\nLine two"])

    def test_ffmetadata_escape(self):
        raw = b";FFMETADATA1\nlyrics=first\\\nnext\\;\\#\\=value\n[STREAM]\ntitle=A\ntitle=B\n"
        self.assertEqual(list(fixtures.video.metadata_pairs(raw)), [
            ("FFmetadata:Container:lyrics", "first\nnext;#=value"),
            ("FFmetadata:STREAM:title", "A"),
            ("FFmetadata:STREAM:title", "B"),
        ])


if __name__ == "__main__":
    try:
        unittest.main(verbosity=2)
    finally:
        fixtures.ctl.clean()
