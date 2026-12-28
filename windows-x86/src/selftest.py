"""Synthetic, offline integration checks. No original user media is needed."""

import tempfile
import wave
import zipfile
from pathlib import Path

from PIL import Image, PngImagePlugin

import archives
import audit
import music
import pictures
import rules
from common import ctl, digest


def run_tests():
    with tempfile.TemporaryDirectory(dir=ctl.base) as d:

        def ok(cond, what):
            if not cond:
                raise RuntimeError(what)
            print("PASS", what, flush=True)

        root = Path(d)
        src = root / "input"
        src.mkdir()
        a = src / "source.wav"
        with wave.open(str(a), "wb") as f:
            f.setparams((1, 2, 44100, 0, "NONE", ""))
            f.writeframes(b"\0" * 88200)
        im = Image.new("RGB", (55, 34), "#5bcea4")
        png = src / "cover.png"
        meta = PngImagePlugin.PngInfo()
        meta.add_text("Comment", "hidden string")
        im.save(png, pnginfo=meta)
        cfg = rules.profile(
            {
                "signature": True,
                "sites": True,
                "handles": True,
                "emails": True,
                "regex": "lyrics::spam.* => @LINE",
            }
        )
        tv = {
            "title": ["یک @id"],
            "artist": ["آواز"],
            "album": ["مجموعه"],
            "lyrics": ["سلام @spam\nخط دوم example.org/songs?id=7\nspam xx"],
            "genre": ["Rock"],
            "syncedlyrics": ["[10] Intro\n[350] @id\n[1500] Last"],
        }
        imbytes = png.read_bytes()
        music.writetags(a, tv, [(imbytes, "image/png", 3, "test")], {})
        orig, v, s, n = music.plan(a, cfg)
        ok(
            v["title"] == ["یک"]
            and "genre" not in v
            and v["lyrics"][0].count(rules.LINK) == 1
            and "example.org" not in v["lyrics"][0],
            "allowlist, links, signature",
        )
        ok(
            rules.clean_text("a. 3.14 سلام music.example.co.uk/file?q=1، متن", "lyrics", cfg).endswith(
                "سلام ، متن"
            ),
            "bare domains and punctuation",
        )
        ok("spam" not in v["lyrics"][0] and "[350]" in v["syncedlyrics"][0], "Regex and timestamps")
        ok(
            rules.clean_text("[58] @demo", "syncedlyrics", dict(cfg, wholeLine=True)) == "[58]",
            "preserve timing on removed lines",
        )
        ok(
            rules.clean_text("پخش @promo/24 پیگیری", "title", dict(cfg, handleToSpace=True))
            == "پخش پیگیری",
            "extended handles",
        )
        ok(
            rules.clean_text("example.org/x", "lyrics", dict(cfg, whitelist="example.org"))
            == "example.org/x",
            "domain allowlist",
        )
        ok(
            rules.transform(
                {"lyrics": ["a apple"], "artist": ["A"]},
                rules.profile(dict(lyricsFind="apple", lyricsReplace="day")),
                "song",
            )["lyrics"]
            == ["a day"],
            "per-track replacement",
        )
        art, notes = pictures.artwork(music.read_covers(a), cfg)
        ok(art and b"hidden string" not in art[0][0], "embedded cover cleaning")
        dst = root / "out.wav"
        music.write(a, dst, cfg, v, s, art)
        ok(music.audioid(a) == music.audioid(dst), "bit-identical audio")
        ok(music.plan(dst, cfg)[1] == v, "repeat run")
        clean = root / "out.png"
        pictures.strip(png, clean, cfg)
        ok(pictures.pixels(clean) == pictures.pixels(png), "pixel equality")
        ok(
            any("Comment" in k for k in audit.extract(png))
            and not any("Comment" in k for k in audit.extract(clean)),
            "independent ExifTool",
        )
        pw = "mc-test-427"
        for secret in ("", pw):
            arch = root / ("protected.zip" if secret else "open.zip")
            archives.build_zip(src, arch, secret)
            entries = list(archives.unpack(arch, secret, cfg, root))
            ok(
                len(entries) == 2 and all(digest(a) == digest(src / b) for a, b in entries),
                "ZIP round trip" + (" AES" if secret else ""),
            )
        bad = root / "bad.zip"
        with zipfile.ZipFile(bad, "w") as z:
            z.writestr("../hidden.mp3", b"abc")
        try:
            list(archives.unpack(bad, "", cfg, root))
        except ValueError:
            pass
        else:
            raise RuntimeError("Invalid archive accepted")
        ok(not (root.parent / "hidden.mp3").exists(), "reject unsafe archive paths")
    print("ALL TESTS PASSED", flush=True)
