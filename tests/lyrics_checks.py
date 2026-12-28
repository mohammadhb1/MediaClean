"""Offline synthetic regressions. Run with PYTHONPATH=src and project dependencies."""

import base64
import io
import os
import struct
import tempfile
import wave
from pathlib import Path

from PIL import Image
from mutagen.apev2 import APEv2
from mutagen.id3 import ID3, SYLT, TXXX, USLT

import audit
import common
import music
import pictures
import rules

if os.environ.get("MEDIACLEAN_TOOLS"):
    common.ROOT = Path(os.environ["MEDIACLEAN_TOOLS"]).resolve()


def covers(root, data, cfg):
    def picture(color, fmt, typ):
        stream = io.BytesIO()
        Image.new("RGB", (32, 32), color).save(stream, fmt)
        return (stream.getvalue(), "image/" + fmt.lower(), typ, "")

    front = picture("red", "PNG", 3)
    back = picture("blue", "JPEG", 4)
    both = [front, back]
    retained = {"title": ["آزمون"], "artist": ["هنرمند"], "album": ["مجموعه"],
                "genre": ["Pop"], "composer": ["Composer"], "year": ["2024"]}
    p = dict(cfg, fields={k: "keep" for k in retained})

    def check(source, count):
        before = source.read_bytes()
        orig = music.read_covers(source, strict=True, audit_tags=audit.extract(source, 1))
        assert len(orig) == count
        clean, _ = pictures.artwork(orig, p)
        old, new, info, _ = music.plan(source, p)
        assert all(old[k] == new[k] == v for k, v in retained.items())
        dst = root / ("clean" + source.suffix)
        assert music.write(source, dst, p, new, info, clean) == "audio identical"
        got = music.read_covers(dst, strict=True, audit_tags=audit.extract(dst, 1))
        assert [c[:3] for c in got] == [c[:3] for c in clean]
        assert before == source.read_bytes()
        return dst

    src = root / "legacy.mp3"
    for images in ([front], [back], both):
        src.write_bytes(data)
        tags = ID3()
        music.id3write(tags, retained, images, {})
        tags.update_to_v23()
        tags.save(src, v2_version=3)
        assert ID3(check(src, len(images))).version[:2] == (2, 3)
    old, new, info, _ = music.plan(src, p)
    try:
        music.write(src, root / "bad.mp3", p, new, info, [front])
    except ValueError as e:
        assert "Keep artwork" in str(e)
    else:
        raise AssertionError("accepted a missing back cover")
    try:
        music.verify_cover_count({"ID3v2_3:Picture": 1, "ID3v2_3:Copy1:Picture": 1}, 1)
    except ValueError:
        pass
    else:
        raise AssertionError("missed an independently identified second cover")
    print("PASS MP3 v2.3 front, back, two covers, retained fields and rejection on loss")

    ape = APEv2()
    ape["Cover Art (Front)"] = b"cover.png\0" + front[0]
    ape.save(src)
    check(src, 3)
    replay = root / "replay.mp3"
    replay.write_bytes(data)
    tag = ID3()
    tag.add(TXXX(encoding=3, desc="REPLAYGAIN_TRACK_GAIN", text=["+2.0 dB"]))
    tag.save(replay)
    for name in ("replaygain_track_gain", "x:replaygain_track_gain"):
        opt = rules.profile({"fields": {name: "keep"}})
        old, new, info, _ = music.plan(replay, opt)
        assert new["replaygain_track_gain"] == ["+2.0 dB"]
        music.write(replay, root / "new.mp3", opt, new, info, [])
    assert "replaygain_track_gain" not in music.plan(replay, rules.profile({}))[1]
    print("PASS mixed MP3 ID3 + APE artwork and explicit ReplayGain retention")

    wav = root / "sample.wav"
    with wave.open(str(wav), "wb") as f:
        f.setparams((1, 2, 44100, 0, "NONE", ""))
        f.writeframes(bytes(88200))
    aiff = root / "sample.aiff"
    comm = struct.pack(">4sIHIH", b"COMM", 18, 1, 44100, 16) + bytes.fromhex("400eac44000000000000")
    sound = struct.pack(">4sI", b"SSND", 88208) + bytes(88208)
    aiff.write_bytes(struct.pack(">4sI4s", b"FORM", 4 + len(comm) + len(sound), b"AIFF") + comm + sound)
    m4a = root / "wrapped.m4a"
    common.ff(["-i", src, "-map", "0:a", "-c:a", "copy", "-f", "mp4", m4a])
    # Metadata-only fixture: exercise native and legacy picture block formats,
    # not FLAC decoding. The bytes after the metadata area are deliberately opaque.
    flac = root / "sample.flac"
    flac.write_bytes(b"fLaC\x80\x00\x00\x22" + bytes(10)
                     + struct.pack(">Q", 44100 << 44 | 15 << 36 | 44100) + bytes(16) + data)
    signed = rules.profile(dict(signature=True, signatureText="گروه\n@ours",
                                link="https://example.org/music", handles=True))
    for file in (wav, aiff, m4a, flac):
        music.writetags(file, dict(retained, lyrics=["verse\n@old"]), both, {})
        check(file, 2)
        _, values, special, _ = music.plan(file, signed)
        target = root / ("signed" + file.suffix)
        artwork = music.read_covers(file, strict=True)
        assert music.write(file, target, signed, values, special, artwork) == "audio identical"
        tags = music.read(target)[0]
        assert tags["url"] == [signed["link"]]
        assert tags["lyrics"] == ["verse\n\nگروه\n@ours\nhttps://example.org/music"]
        assert not rules.residual_warnings(tags, signed)
        assert len(music.read_covers(target)) == 2
    print("PASS custom signatures and two covers in WAV, AIFF, MPEG in MP4 and FLAC metadata")
    f = music.FLAC(flac)
    f["metadata_block_picture"] = [base64.b64encode(music.make_picture(front).write()).decode()]
    f["coverart"] = [base64.b64encode(back[0]).decode()]
    f.save()
    check(flac, 4)
    f["coverart"] = ["bad!"]
    f.save()
    try:
        music.read_covers(flac, strict=True)
    except ValueError:
        pass
    else:
        raise AssertionError("unreadable mixed artwork silently dropped")
    print("PASS native FLAC + Vorbis + legacy coverart, rejection of damaged second format")


def run():
    cfg = rules.profile(dict(signature=True, sites=True, handles=True))
    link = rules.LINK
    cleaned = lambda text, **opts: rules.clean_text(text, "lyrics", dict(cfg, **opts))

    assert cleaned("[00:10.00] بند 10", lyricsFind="10", lyricsReplace="20") == "[00:10.00] بند 20"
    assert cleaned("[00:01.00][00:10.22] @ad") == "[00:01.00][00:10.22]"
    timed = "[10] Intro\n[20] Last"
    assert rules.clean_text(timed, "syncedlyrics", dict(cfg, trimLast=1)) == "[10] Intro\n[20]"
    assert rules.signature("[ar:one]\r[00:10.00] LRC", cfg).count(link) == 0
    assert cleaned("کلام می‌ماند @old") == "کلام می‌ماند"
    print("PASS protected LRC, SYLT and Persian text")

    for token in (
        "Example.ORG", "foo.example.co.uk/news", "www [dot] store.com/old",
        "t . me / old", "t[.]me/old", "https : //foo.com/ad",
        "hxxps://www.example.ir/p", "http://t . me/foo", "t\u200b.me/old",
        "مثال.ایران", "foo dot com", "مثال[.]com", "tg://resolve?domain=old",
        "@old_channel", "＠ old", "@o\u200cld",
    ):
        assert cleaned("یک " + token + " دو") == "یک دو", token
        assert rules.residual_warnings({"lyrics": [token]}, cfg), token
    assert cleaned("song. example.com/ next") == "song. next"
    assert cleaned("a.b+me@mail.org") == "a.b+me@mail.org"
    assert not cleaned("a.b+me@mail.org", emails=True)
    assert not cleaned("@ad/path", handleToSpace=True)
    assert not cleaned("text @ad", wholeLine=True)
    allowed = "https://x.foo.org/@ad @friend"
    assert cleaned(allowed, whitelist="foo.org @friend") == allowed
    assert not rules.residual_warnings({"lyrics": allowed}, dict(cfg, whitelist="foo.org @friend"))
    assert cleaned("@name", scope="title") == "@name"
    assert rules.residual_warnings({"lyrics": "foo"}, dict(cfg, regex="lyrics::foo => @LINE"))
    assert rules.residual_warnings({"lyrics": cleaned("text", regex="lyrics::text => @new")}, cfg)
    print("PASS links, international domains, evasions, email, exceptions and read-back checks")

    trim = dict(cfg, trimFirst=1, trimLast=2, removeBlank=True)
    for n in range(100):
        raw = f"First\n\nمتن {n}\r\nad\n@old\n"
        result = rules.transform({"lyrics": [raw], "title": [str(n)]}, trim, str(n))
        assert result["lyrics"] == [f"متن {n}\n\n" + link]
        assert result["title"] == [str(n)]
        assert result["url"] == [link]
        assert not rules.residual_warnings(result, trim)
    short = {"lyrics": ["one\ntwo"]}
    assert rules.lyric_warnings(short, trim)
    assert rules.clean_text(short["lyrics"][0], "lyrics", trim) == "one\ntwo"
    assert cleaned("متن\nدانلود از کانال", smartAds=True) == "متن"
    assert cleaned("word\nshared\nshared more", smartCommon=True, commonLines=["shared"]) == "word\nshared more"
    assert cleaned("word\nshared", smartCommon=False, commonLines=["shared"]) == "word\nshared"
    assert cleaned("[ar:x]\n[00:01] hello\n[00:02] world", trimFirst=1) == "[ar:x]\n[00:01]\n[00:02] world"
    print("PASS 100 independent lyric edits, short-text warning and exact shared lines")

    assert rules.transform({}, cfg, "") == {"url": [link]}
    assert rules.transform({"lyrics": ["@old"]}, cfg, "") == {"url": [link]}
    assert rules.transform({"lyrics": ["[00:01] time"]}, cfg, "")["lyrics"] == ["[00:01] time"]
    assert rules.transform({"lyrics": ["test"]}, dict(cfg, lyricsLink=False), "")["lyrics"] == ["test"]
    assert not rules.transform({}, dict(cfg, urlTag=False), "")
    repeated = rules.transform({"lyrics": ["word\n" + link, "second\n" + link]}, cfg, "")
    assert sum(x.count(link) for x in repeated["lyrics"]) == 1
    assert repeated == rules.transform(repeated, cfg, "")
    assert rules.residual_warnings({"url": [link, link]}, cfg)
    assert rules.residual_warnings({"lyrics": ["one\n" + link, "two\n" + link]}, cfg)
    print("PASS optional Signature, once per destination, never fabricated or added to timed lyrics")

    with tempfile.TemporaryDirectory(dir=common.ctl.base) as d:
        root = Path(d)
        src, dst = root / "in.mp3", root / "out.mp3"
        # Valid MPEG frame headers and silent payload. No external music or codecs required.
        data = (b"\xff\xfb\x90\x00" + bytes(413)) * 10
        src.write_bytes(data)
        tag = ID3()
        tag.add(USLT(encoding=3, lang="eng", desc="", text="@ad"))
        tag.add(USLT(encoding=3, lang="fas", desc="نسخه", text="متن آزمایشی"))
        tag.add(TXXX(encoding=3, desc="SYNCEDLYRICS", text=["[00:10.00] foo 10", "[01:10.00] bar"]))
        tag.add(SYLT(encoding=3, lang="fas", desc="sync", format=2, type=1,
                     text=[("first", 10), ("@old", 20), ("10", 30)]))
        tag.save(src)
        original = src.read_bytes()
        opt = dict(cfg, lyricsFind="10", lyricsReplace="20")
        _, new, special, _ = music.plan(src, opt)
        assert music.write(src, dst, opt, new, special, []) == "audio identical"
        assert src.read_bytes() == original and dst.read_bytes().endswith(data)
        actual = ID3(dst)
        assert len(actual.getall("USLT")) == 1
        lyric = actual.getall("USLT")[0]
        assert (lyric.lang, lyric.desc, lyric.text) == ("fas", "نسخه", "متن آزمایشی\n\n" + link)
        assert actual["TXXX:SYNCEDLYRICS"].text == ["[00:10.00] foo 20", "[01:10.00] bar"]
        assert actual["SYLT:sync:fas"].text == [("first", 10), ("", 20), ("20", 30)]
        assert [f.url for f in actual.getall("WXXX")] == [link]
        assert not rules.residual_warnings(music.read(dst)[0], opt)
        print("PASS MP3 language, descriptions, TXXX and SYLT identity, URL and audio bytes")

        for has_text in (False, True):
            src.write_bytes(data)
            values = {"title": ["song"]}
            if has_text:
                values["lyrics"] = ["line\n@old"]
            music.writetags(src, values, [], {})
            _, values, special, _ = music.plan(src, cfg)
            music.write(src, dst, cfg, values, special, [])
            out = audit.extract(dst, 1)
            assert [v for k, v in out.items() if k.endswith(":Channel_URL")] == [link]
            assert [v for k, v in out.items() if ":Lyrics-" in k] == (["line\n\n" + link] if has_text else [])
            assert not audit.classified(out, values)["review"]
        print("PASS ExifTool read-back of signed MP3 with and without lyrics")
        covers(root, data, cfg)


if __name__ == "__main__":
    try:
        run()
    finally:
        audit.stop_all()
        common.ctl.clean()
