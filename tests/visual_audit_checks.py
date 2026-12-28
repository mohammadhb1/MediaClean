"""Offline synthetic tests for the independent visual-container inspection path."""

import os
import struct
import subprocess
import tempfile
import unittest
import zlib
from pathlib import Path

import common

if os.environ.get("MEDIACLEAN_TOOLS"):
    common.ROOT = Path(os.environ["MEDIACLEAN_TOOLS"]).resolve()

import pictures
import rules
import video
import visual_audit
from PIL import Image, PngImagePlugin


def read(path):
    return visual_audit.inspect(path, "image")


class ImageAuditChecks(unittest.TestCase):
    def setUp(self):
        common.ctl.reset()
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.base = Image.new("RGB", (37, 21), "green")
        self.animation = dict(save_all=True, append_images=[Image.new("RGB", self.base.size, "red")],
                              loop=0, duration=120)
        self.exif = Image.Exif()
        self.exif[315] = "private artist"

    def cleaned(self, source, block):
        before = read(source)
        self.assertIn("Pillow:Block:" + block, before)
        target = self.root / ("clean" + source.suffix)
        pictures.strip(source, target, rules.profile({"metadataMode": "deep"}))
        after = read(target)
        self.assertEqual(set(after), {"File:FileType", "File:ImageWidth", "File:ImageHeight"})
        self.assertEqual(before["File:FileType"], after["File:FileType"])
        self.assertEqual(pictures.pixels(source), pictures.pixels(target))
        return after

    def test_png_and_apng(self):
        info = PngImagePlugin.PngInfo()
        info.add_text("Description", "private description")
        for params in ({}, self.animation):
            with self.subTest(animated=bool(params)):
                path = self.root / "image.png"
                self.base.save(path, pnginfo=info, **params)
                self.assertIn("private description", str(read(path)))
                self.cleaned(path, "tEXt")

    def test_hidden_png_chunk_and_bad_checksum(self):
        path = self.root / "image.png"
        self.base.save(path)
        raw = path.read_bytes()
        content = b"vpAgsecret"
        chunk = struct.pack(">I", 6) + content + struct.pack(">I", zlib.crc32(content))
        path.write_bytes(raw[:-12] + chunk + raw[-12:])
        self.cleaned(path, "vpAg")
        path.write_bytes(raw[:-12] + chunk[:-4] + bytes(4) + raw[-12:])
        with self.assertRaises(ValueError):
            read(path)

    def test_jpeg(self):
        for progressive in (False, True):
            with self.subTest(progressive=progressive):
                path = self.root / "image.jpg"
                self.base.save(path, progressive=progressive, exif=self.exif)
                self.assertIn("private artist", str(read(path)))
                self.cleaned(path, "APP1")
                raw = path.read_bytes()
                path.write_bytes(raw[:-2] + b"\xff\xfe\x00\x08secret" + raw[-2:])
                self.assertIn("Pillow:Block:Comment", read(path))

    def test_gif_loop_and_comment(self):
        path = self.root / "image.gif"
        self.base.save(path, comment=b"secret", **self.animation)
        self.cleaned(path, "GIF-FE")

    def test_webp(self):
        for params in ({}, self.animation):
            with self.subTest(animated=bool(params)):
                path = self.root / "image.webp"
                self.base.save(path, exif=self.exif, lossless=True, **params)
                self.cleaned(path, "EXIF")

    def test_nested_webp_metadata(self):
        path = self.root / "image.webp"
        self.base.save(path, lossless=True, **self.animation)
        data = bytearray(path.read_bytes())
        frame = data.index(b"ANMF")
        size = struct.unpack_from("<I", data, frame + 4)[0]
        extra = b"TEST\x06\0\0\0secret"
        pos = frame + 8 + size
        data[pos:pos] = extra
        struct.pack_into("<I", data, frame + 4, size + len(extra))
        struct.pack_into("<I", data, 4, len(data) - 8)
        path.write_bytes(data)
        self.assertIn("Pillow:Block:TEST", read(path))

    def test_bmp_header_gap(self):
        path = self.root / "image.bmp"
        self.base.save(path)
        data = bytearray(path.read_bytes())
        data[54:54] = b"secret"
        struct.pack_into("<I", data, 2, len(data))
        struct.pack_into("<I", data, 10, 60)
        path.write_bytes(data)
        self.cleaned(path, "BeforePixels")

    def test_truncation_and_trailing_data(self):
        for ext in ("jpg", "png", "bmp", "gif", "webp"):
            with self.subTest(ext=ext):
                path = self.root / ("image." + ext)
                self.base.save(path)
                raw = path.read_bytes()
                path.write_bytes(raw + b"secret")
                self.assertIn("Pillow:Block:TrailingData", read(path))
                path.write_bytes(raw[:-1])
                with self.assertRaises((ValueError, OSError)):
                    read(path)

    def test_unknown_layout_is_not_qualified(self):
        path = self.root / "image.tiff"
        self.base.save(path)
        self.assertIsNone(read(path))


class VideoAuditChecks(unittest.TestCase):
    def setUp(self):
        common.ctl.reset()
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.source = self.root / "source.mp4"
        self.output = self.root / "clean.mp4"

    def make_video(self):
        frame = self.root / "frame.png"
        Image.new("RGB", (96, 64), "red").save(frame)
        common.ff(["-i", frame, "-c:v", "libx264", "-metadata", "title=Sensitive", self.source])

    def test_video_user_data_and_encoder(self):
        self.make_video()
        tags = visual_audit.inspect(self.source, "video")
        self.assertEqual(tags["FFmetadata:Container:title"], ["Sensitive"])
        self.assertIn("FFmetadata:AVC:SEI", tags)
        video.clean(self.source, self.output, rules.profile({"scrubEncoder": False}))
        tags = visual_audit.inspect(self.output, "video")
        self.assertNotIn("Sensitive", str(tags))
        self.assertIn("FFmetadata:AVC:SEI", tags)
        video.clean(self.source, self.output, rules.profile({"metadataMode": "deep"}))
        self.assertEqual(set(visual_audit.inspect(self.output, "video")),
                         {"File:FileType", "FFmpeg:Streams", "FFmpeg:Duration"})

    def test_unknown_boxes_and_corrupt_video(self):
        self.make_video()
        data = self.source.read_bytes()
        self.source.write_bytes(data + b"\0\0\0\x0efreesecret")
        self.assertEqual(visual_audit.inspect(self.source, "video")["FFmetadata:MP4:Free"], 6)
        self.source.write_bytes(data + b"\0\0\0\x0eXXXXsecret")
        self.assertIsNone(visual_audit.inspect(self.source, "video"))
        self.source.write_bytes(data[:-1])
        with self.assertRaises(ValueError):
            visual_audit.inspect(self.source, "video")
        pos = data.index(b"mdat") + 4
        self.source.write_bytes(data[:pos] + bytes(4) + data[pos + 4:])
        with self.assertRaises(ValueError):
            visual_audit.inspect(self.source, "video")

    @unittest.skipUnless(os.environ.get("MEDIACLEAN_CODECS"), "Set MEDIACLEAN_CODECS for AAC fixture")
    def test_interleaved_audio_and_video(self):
        subprocess.run([os.environ["MEDIACLEAN_CODECS"], "-v", "error",
                        "-f", "lavfi", "-i", "color=s=96x64:d=0.2",
                        "-f", "lavfi", "-i", "anullsrc=d=0.2",
                        "-c:v", "libx264", "-c:a", "aac", self.source], check=True)
        self.assertIn("FFmetadata:AVC:SEI", visual_audit.inspect(self.source, "video"))
        video.clean(self.source, self.output, rules.profile({"metadataMode": "deep"}))
        tags = visual_audit.inspect(self.output, "video")
        self.assertEqual(tags["FFmpeg:Streams"], ["Video / h264", "Audio / aac"])
        self.assertFalse(any(key.startswith("FFmetadata:") for key in tags), tags)
        raw = self.output.read_bytes()
        if b"Lavc" in raw:
            self.output.write_bytes(raw.replace(b"Lavc", b"Test", 1))
            self.assertIn("FFmetadata:AAC:Fill", visual_audit.inspect(self.output, "video"))


if __name__ == "__main__":
    try:
        unittest.main(verbosity=2)
    finally:
        common.ctl.clean()

