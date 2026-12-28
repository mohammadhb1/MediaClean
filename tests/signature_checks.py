"""Offline regressions for signature profiles, including ID3 round trips."""

from pathlib import Path
import tempfile
import unittest

from mutagen.id3 import ID3, USLT

import ai_assist
import common
import music
import rules
import worker


def profile(**options):
    return rules.profile(dict(signature=True, handles=True, sites=True, **options))


def transform(cfg, *lyrics):
    return rules.transform({"lyrics": list(lyrics)}, cfg, "example")


class SignatureTests(unittest.TestCase):
    def test_legacy_and_per_destination(self):
        cfg = profile()
        expected = {"lyrics": ["verse\n\n" + rules.LINK], "url": [rules.LINK]}
        self.assertEqual(transform(cfg, "verse"), expected)
        self.assertEqual(transform(profile(lyricsLink=False), "verse"),
                         {"lyrics": ["verse"], "url": [rules.LINK]})
        self.assertEqual(transform(profile(urlTag=False), "verse"), {"lyrics": expected["lyrics"]})

    def test_text_only(self):
        cfg = profile(link="", signatureText="نام شخصی\r\n@ourchannel")
        result = transform(cfg, "بند اول\r\n@old\r\nبند دوم")
        self.assertEqual(result, {"lyrics": ["بند اول\r\nبند دوم\r\n\r\nنام شخصی\r\n@ourchannel"]})
        self.assertFalse(rules.residual_warnings(result, cfg))
        self.assertEqual(transform(cfg, *result["lyrics"]), result)
        self.assertEqual(transform(cfg, "@old"), {})
        self.assertEqual(transform(cfg), {})
        self.assertEqual(transform(cfg, "[00:02.13]timed")["lyrics"], ["[00:02.13]timed"])
        summary = worker.audio_summary(result, cfg, 0, 0)
        self.assertTrue(summary["footerSet"])
        self.assertFalse(summary["urlSet"])

    def test_trim_counts_only_body_lines(self):
        cfg = profile(link="", signatureText="custom", trimLast=1)
        self.assertEqual(transform(cfg, "keep\ncut\n\ncustom")["lyrics"], ["keep\n\ncustom"])
        self.assertTrue(rules.lyric_warnings({"lyrics": ["keep\n\ncustom"]}, cfg))
        self.assertEqual(transform(cfg, "keep\n\ncustom")["lyrics"], ["keep\n\ncustom"])

    def test_exact_match_once_across_translations(self):
        cfg = profile(signatureText="@ourchannel", link="https://example.org/art")
        signed = "body\n\n@ourchannel\nhttps://example.org/art"
        result = transform(cfg, "another", signed)
        self.assertEqual(result["lyrics"], ["another", signed])
        self.assertEqual(transform(cfg, *result["lyrics"]), result)
        self.assertTrue(rules.residual_warnings({"lyrics": [signed, signed]}, cfg))
        self.assertTrue(rules.residual_warnings({"lyrics": ["@old\n" + signed]}, cfg))
        self.assertFalse(rules.residual_warnings(result, cfg))
        cfg = profile(signatureText="credits\n" + rules.LINK)
        self.assertEqual(transform(cfg, "verse")["lyrics"][0].count(rules.LINK), 1)

    def test_saved_values_and_overrides(self):
        cfg = profile(signatureText="general")
        req = {"byType": {"music": {"signatureText": "موسیقی", "link": "",
                                     "fields": {"artist": "=Artist", "title": "={stem}"}}},
               "overrides": {"2": {"signatureText": "ویژه"}}}
        for key, footer in ((1, "موسیقی"), (2, "ویژه")):
            row = worker.config_for(req, cfg, {"id": key}, "music")
            self.assertEqual(transform(row, "verse"), {
                "artist": ["Artist"], "title": ["example"], "lyrics": ["verse\n\n" + footer]
            })
        self.assertEqual(cfg["signatureText"], "general")
        for mode in ("keep", "remove", "deep"):
            self.assertFalse(rules.profile(dict(cfg, metadataMode=mode))["signature"])

    def test_invalid_config(self):
        for options in (dict(link=""), dict(link="not a URL"), dict(link="ftp://example.org"),
                        dict(link="https://user:pass@example.org"), dict(link="https://x:99999"),
                        dict(signatureText="line\n[00:01]timing"), dict(signatureText="a\0b"),
                        dict(lyricsLink=False, urlTag=False), dict(lyricsLink=False, link="", signatureText="a")):
            with self.subTest(options=options), self.assertRaises(ValueError):
                profile(**options)

    def test_real_mp3(self):
        payload = (b"\xff\xfb\x90\x00" + bytes(413)) * 10
        with tempfile.TemporaryDirectory(dir=common.ctl.base) as tmp:
            src = Path(tmp) / "input.mp3"
            src.write_bytes(payload)
            tags = ID3()
            tags.add(USLT(encoding=3, lang="fas", desc="", text="متن آزمایشی\n@old"))
            tags.save(src)
            for i, link in enumerate(("", "https://example.org/آهنگ")):
                cfg = profile(link=link, signatureText="نام\n@ours")
                current = src
                for j in range(2):
                    dst = Path(tmp) / f"output-{i}-{j}.mp3"
                    _, values, special, _ = music.plan(current, cfg)
                    self.assertEqual(music.write(current, dst, cfg, values, special, []), "audio identical")
                    result = music.read(dst)[0]
                    summary = worker.audio_summary(result, cfg, 0, 0)
                    self.assertEqual(summary["urlSet"], bool(link))
                    self.assertTrue(summary["footerSet"])
                    self.assertEqual(result["lyrics"][0].count("@ours"), 1)
                    self.assertFalse(rules.residual_warnings(result, cfg))
                    self.assertTrue(dst.read_bytes().endswith(payload))
                    current = dst

    def test_codec_help_only_opens_panel(self):
        self.assertEqual(ai_assist.route({"action": "codecs", "preset": "quality", "path": "local"}),
                         {"action": "codecs"})
        self.assertEqual(ai_assist.route({"action": "install"}), {})


if __name__ == "__main__":
    unittest.main()
