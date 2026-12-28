"""Independent byte-layout checks, plus readback through the cleanup worker."""
import io
import audit
import unittest
from unittest.mock import patch

from engine_checks import EngineChecks as _Fixture, ID3, TIT2, TPE1, APIC, Image, music, ctl
import audio_frames
from common import Cancelled
from mutagen.apev2 import APEv2


def id3(*frames, footer=False):
    data = io.BytesIO()
    tag = ID3()
    for frame in frames:
        tag.add(frame)
    tag.save(data, v2_version=4, padding=lambda _: 0)
    data = data.getvalue()
    if footer:
        data = data[:5] + b"\x10" + data[6:]
        return data + b"3DI" + data[3:10]
    return data


def ape():
    data = io.BytesIO()
    tag = APEv2()
    tag["Title"] = "Example"
    tag.save(data)
    return data.getvalue()


def mp3(rate=9, padding=0):
    # Independently calculated for Layer III at 44.1 kHz.
    length = {9: 417, 10: 522, 11: 626}[rate] + padding
    return bytes([255, 251, rate * 16 + 2 * padding, 100]) + bytes(length - 4)


class LayoutChecks(unittest.TestCase):
    setUp = _Fixture.setUp
    batch = _Fixture.batch
    frames = (mp3() + mp3(11, 1) + mp3(10)) * 5

    def check_layout(self, prefix, suffix=b"", frames=None, ext=".mp3"):
        path = self.root / ("sample" + ext)
        data = self.frames if frames is None else frames
        path.write_bytes(prefix + data + suffix)
        self.assertEqual(music.frame_range(path), (len(prefix), len(data)))
        return path

    def test_sizes_and_versions(self):
        for size in (1, 7, 255, 131071, 131072, 131073, 2**20 + 1):
            with self.subTest(size=size):
                self.check_layout(bytes(size), bytes(1400))
        for header, length in ((b"\xff\xfb\x90\x64",417), (b"\xff\xf3\x80\x00",208),
                               (b"\xff\xe3\x80\x00",417), (b"\xff\xfd\x80\x00",417)):
            with self.subTest(header=header):
                self.check_layout(bytes(11), frames=header.ljust(length, b"\0") * 7,
                                  ext=".mp2" if header[1] == 253 else ".mp3")

    def test_aac_encoder_requires_identical_known_version(self):
        key = "AAC:Encoder"
        clean = {key: "Lavc61.19.100"}
        self.assertIn(key, audit.classified(clean, {}, verified_aac_input=clean)["technical"])
        self.assertIn(key, audit.classified(clean, {})["review"])
        self.assertIn(key, audit.classified(clean, {}, verified_aac_input={key: "Lavc61.19.99"})["review"])
        for value in ("Lavc61.19.100 @old", "Personal", "Lavc61.19.100 http://example.org"):
            raw = {key: value}
            self.assertIn(key, audit.classified(raw, {}, verified_aac_input=raw)["review"])

    def test_aac_adts(self):
        for crc in (0, 1):
            frame = bytes([255, 240 + crc, 0x50, 0x80, 2, 0x1f, 0xfc]) + bytes(9)
            self.check_layout(bytes(17), frames=frame * 11, ext=".aac")
        self.assertEqual(audio_frames.frame_bytes(bytes.fromhex("ff f0 50 80 01 1f fc"), True), 0)
        self.assertEqual(audio_frames.frame_bytes(bytes.fromhex("ff f1 7c 80 02 1f fc"), True), 0)

    def test_large_tail(self):
        self.check_layout(b"", bytes((1 << 24) + 1))

    def test_no_trimming_inside_frames(self):
        for pos, token in ((128, b"TAG"), (32, b"APETAGEX"), (15, b"000555LYRICS200")):
            data = bytearray(self.frames)
            data[-pos:-pos + len(token) or None] = token
            src = self.check_layout(b"", frames=bytes(data))
            self.assertEqual(music.read(src)[0], {})

    def test_id3_like_bytes_are_preserved_on_write(self):
        data = bytearray(self.frames)
        data[-128:-125] = b"TAG"
        source = self.check_layout(id3(TIT2(text="Test")), frames=bytes(data))
        self.s.add([source], self.p)
        self.batch(fields={"artist": "=Studio"})
        record = self.s.summaries[1]
        self.assertIn("output", record, record)
        output = type(source)(record["output"])
        self.assertEqual(output.read_bytes()[ID3(output).size:], bytes(data))
        self.assertEqual(music.read(output)[0]["artist"], ["Studio"])

    def test_id3_padding_stack_and_artwork(self):
        image = io.BytesIO()
        Image.new("RGB", (10, 10), (6, 8, 24)).save(image, "PNG")
        a = id3(TIT2(text="Test"), footer=True)
        b = id3(TPE1(text="Singer"), APIC(type=3, mime="image/png", data=image.getvalue()))
        src = self.check_layout(bytes(23) + a + bytes(7) + b + bytes(133000))
        original = src.read_bytes()
        self.assertEqual(music.read(src)[0], {"title":["Test"], "artist":["Singer"]})
        self.assertEqual(len(music.read_covers(src, strict=True)), 1)
        self.s.add([src], self.p)
        self.batch(cover="keep")
        record = self.s.summaries[1]
        self.assertIn("output", record, record)
        out = type(src)(record["output"])
        self.assertEqual(music.read(out)[0], music.read(src)[0])
        self.assertEqual(len(music.read_covers(out, strict=True)), 1)
        self.assertEqual(record["audioFrames"]["leadingPaddingBytes"], 133030)
        self.assertEqual(record["audioFrames"]["frameCount"], 15)
        self.assertTrue(out.read_bytes().endswith(self.frames))
        self.assertEqual(src.read_bytes(), original)
        self.batch(metadataMode="keep")
        self.assertEqual(type(src)(self.s.summaries[1]["output"]).read_bytes(), original)

    def test_ape_front_and_back(self):
        tag = ape()
        for front, back in ((tag, b""), (b"", tag)):
            with self.subTest(front=bool(front)):
                src = self.check_layout(front, back)
                self.assertEqual(music.read(src)[0]["title"], ["Example"])

    def test_trailing_tags(self):
        lyrics = b"LYRICSBEGINLYR00003abc"
        footer = lyrics + b"%06dLYRICS200" % len(lyrics)
        self.check_layout(b"", ape() + footer + b"TAG" + bytes(125))
        self.check_layout(b"", b"LYRICSBEGINabcLYRICSEND")
        self.check_layout(b"", b"PRIVATE_TRAILER_DO_NOT_SHIP")
        src = self.check_layout(b"", id3(TIT2(text="Last"), footer=True))
        self.assertEqual(music.read(src)[0]["title"], ["Last"])

    def test_damaged_and_joined_streams(self):
        tag = id3(TIT2(text="wrong"), footer=True)
        bad = [tag[:-1] + b"X" + self.frames, ape()[:-20] + bytes(20) + self.frames,
               self.frames + b"\xff", self.frames + bytes(23) + b"\xff\xfb",
               self.frames + bytes(17) + self.frames, self.frames + b"123456LYRICS200",
               self.frames[:-1], bytes(255), b"ID3", b"ID3\4\0\0\xff\0\0\0" + self.frames]
        for position, blob in enumerate(bad):
            with self.subTest(index=position):
                p = self.root / "bad.mp3"
                p.write_bytes(blob)
                with self.assertRaises(ValueError):
                    music.frame_range(p)

    def test_cancellation_and_temp_view_cleanup(self):
        src = self.check_layout(bytes(700000))
        original = src.read_bytes()
        with audio_frames.inspection_path(src) as view:
            self.assertNotEqual(view, src)
            self.assertEqual(view.read_bytes(), self.frames)
        self.assertFalse(view.exists())
        with patch.object(ctl, "check", side_effect=Cancelled):
            with self.assertRaises(Cancelled):
                music.frame_range(src)
        self.assertEqual(src.read_bytes(), original)


if __name__ == "__main__":
    unittest.main(defaultTest="LayoutChecks", verbosity=2)

