"""Structural audit tests. Set MEDIACLEAN_CODECS to the optional encoder."""
import io
import os
import struct
import subprocess
import unittest
import zlib
from unittest.mock import patch

import engine_checks as fixtures
from engine_checks import APIC, ID3, Image, TIT2, USLT, music
from mutagen.apev2 import APEv2
from mutagen.id3 import PRIV

import audio_audit
import audio_frames


class AudioAuditChecks(unittest.TestCase):
    setUp = fixtures.EngineChecks.setUp

    def encode(self, ext, rate=44100):
        helper = os.environ.get("MEDIACLEAN_CODECS")
        if not helper:
            self.skipTest("MEDIACLEAN_CODECS required")
        path = self.root / f"silence-{rate}.{ext}"
        subprocess.run([helper, "-v", "error", "-nostdin", "-f", "lavfi", "-i",
                        f"anullsrc=r={rate}:d=2.3", "-c:a", ext, "-metadata",
                        "title=Intro", "-metadata", "comment=Sample", path], check=True)
        return path

    def bare(self, ext, rate=44100):
        path = self.encode(ext, rate)
        start, length = music.frame_range(path)
        path.write_bytes(path.read_bytes()[start:start + length])
        return path

    def test_real_audio(self):
        for ext in ("mp2", "tta", "aac", "mp3"):
            with self.subTest(ext=ext):
                path = self.bare(ext)
                audit = audio_audit.inspect(path)
                self.assertEqual(audit["File:FileType"], ext.upper())
                self.assertGreater(audit["File:FrameCount"], 1)
                self.assertEqual(audit["File:AudioBytes"], path.stat().st_size)
                self.assertEqual(audit["Structural:MetadataBytes"], 0)
                self.assertFalse(any(k.startswith("Mutagen:") for k in audit))

    def test_native_and_legacy_tags(self):
        picture = io.BytesIO()
        Image.new("RGB", (4, 4), "blue").save(picture, "PNG")
        for ext in ("mp2", "tta"):
            with self.subTest(ext=ext):
                path = self.bare(ext)
                audio = path.read_bytes()
                tags = ID3()
                tags.add(TIT2(text="Title"))
                tags.add(USLT(lang="eng", text="A\nB"))
                tags.add(PRIV(owner="Opaque", data=b"private"))
                tags.add(APIC(type=3, mime="image/png", data=picture.getvalue()))
                tags.save(path, v2_version=3)
                ape = APEv2()
                ape["Album"] = "Backup"
                ape["Opaque"] = b"unlisted"
                ape.save(path)
                report = audio_audit.inspect(path)
                self.assertEqual(report["Mutagen:title"], ["Title"])
                self.assertEqual(report["Mutagen:album"], ["Backup"])
                self.assertEqual(report["Mutagen:lyrics"], ["A\nB"])
                self.assertIn("Mutagen:PRIV", report)
                self.assertIn("Mutagen:APE:Opaque", report)
                self.assertEqual(len(report["Mutagen:Picture"]), 1)
                self.assertEqual(report["Structural:MetadataBytes"], path.stat().st_size - len(audio))
                lyrics = b"LYRICSBEGINLYR00003abc"
                trailer = lyrics + b"%06dLYRICS200" % len(lyrics) + b"TAGIntro".ljust(128, b"\0")
                path.write_bytes(audio + trailer)
                legacy = audio_audit.inspect(path)
                self.assertEqual(legacy["Mutagen:title"], ["Intro"])
                self.assertEqual(legacy["Mutagen:lyrics"], ["abc"])
                self.assertEqual(legacy["Structural:MetadataBytes"], len(trailer))

    def test_mp2_padding_tail_and_layer_changes(self):
        path = self.bare("mp2")
        audio = path.read_bytes()
        path.write_bytes(bytes(211) + audio + b"trailing text")
        result = audio_audit.inspect(path)
        self.assertEqual(result["Structural:MetadataBytes"], 211 + len(b"trailing text"))
        self.assertEqual(result["File:AudioBytes"], len(audio))
        for data in (audio[:-1], audio + b"\xff", audio + b"\xff\xfb\x90\x64".ljust(417, b"\0"),
                     audio + b"\xff\xfd\x84\x00".ljust(384, b"\0")):
            path.write_bytes(data)
            with self.assertRaises(ValueError):
                audio_audit.inspect(path)

    def test_tta_crcs_and_end(self):
        path = self.encode("tta", 48000)
        tagged = audio_audit.inspect(path)
        self.assertEqual(tagged["Mutagen:title"], ["Intro"])
        self.assertEqual(tagged["File:FrameCount"], 3)
        self.assertEqual(tagged["File:SampleRate"], 48000)
        self.assertEqual(tagged["File:Samples"], 110400)
        audio = path.read_bytes()[:tagged["File:AudioBytes"]]
        for offset in (10, 18, 22, 34, 38, len(audio) - 5, len(audio) - 1):
            with self.subTest(offset=offset):
                bad = bytearray(audio)
                bad[offset] ^= 1
                path.write_bytes(bad)
                with self.assertRaisesRegex(ValueError, "CRC"):
                    audio_audit.inspect(path)
        bad = bytearray(audio)
        struct.pack_into("<I", bad, 22, 0xffffffff)
        struct.pack_into("<I", bad, 34, zlib.crc32(bad[22:34]))
        for data in (bad, audio[:21], audio[:37], audio[:-1], audio + b"junk", audio * 2):
            path.write_bytes(data)
            with self.assertRaises(ValueError):
                audio_audit.inspect(path)
        path.write_bytes(audio + bytes(71))
        self.assertEqual(audio_audit.inspect(path)["Structural:MetadataBytes"], 71)

    def test_probe_mismatch_and_cancel(self):
        path = self.bare("mp2")
        with patch.object(audio_audit, "probe", return_value=([(0, "Audio", "mp3", False)], 1)):
            with self.assertRaisesRegex(ValueError, "stream differ"):
                audio_audit.inspect(path)
        with patch.object(audio_frames.ctl, "check", side_effect=fixtures.common.Cancelled):
            with self.assertRaises(fixtures.common.Cancelled):
                audio_audit.inspect(path)

    def test_unsupported(self):
        self.assertIsNone(audio_audit.inspect(self.root / "unknown.xyz"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
