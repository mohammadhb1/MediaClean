"""Run with PYTHONPATH=src on a test host with the dependencies in BUILD.md."""

import shutil
import tempfile
import zipfile
from pathlib import Path

from PIL import Image, PngImagePlugin

import archives
import audit
import music
import pictures
import rules
import video
import worker
from common import ctl, digest


def check():
    src = Path("samples")
    with tempfile.TemporaryDirectory(dir=ctl.base) as dir:
        root = Path(dir)
        im = Image.new("RGB", (64, 64), "#f18334")
        meta = PngImagePlugin.PngInfo()
        meta.add_text("Comment", "PRIVATE_TEST")
        cover = root / "c.png"
        im.save(cover, pnginfo=meta)
        im2 = Image.new("RGB", (101, 64), "#c97532")
        back = root / "b.jpg"
        im2.save(back)
        pics = [
            (cover.read_bytes(), "image/png", 3, "front"),
            (back.read_bytes(), "image/jpeg", 4, "back"),
        ]
        many = root / "many"
        many.mkdir()
        orig = {}
        for i, e in enumerate(("mp3", "flac", "m4a", "wav", "aiff", "wma", "ogg", "opus", "aac")):
            source = src / ("a." + e)
            path = many / ("artist " + str(i) + "." + e)
            shutil.copyfile(source, path)
            v = {
                "title": ["title " + str(i) + " @old"],
                "artist": ["آواز " + str(i)],
                "album": ["آلبوم"],
                "lyrics": ["verse " + str(i) + "\nold.ir/music?t=2\n@other_99\nline 2"],
                "composer": ["extra"],
                "genre": ["Folk"],
                "url": ["https://example.org"],
            }
            music.writetags(path, v, pics, {})
            orig[path] = digest(path)
            default = rules.profile({})
            a, b, c, d = music.plan(path, default)
            assert b == {k: val for k, val in v.items() if k in rules.KEEP}, (e, a, b)
            stripped, w = pictures.artwork(music.read_covers(path), default)
            assert len(stripped) == 2 and all(b"PRIVATE_TEST" not in x[0] for x in stripped), e
            out = root / path.name
            music.write(path, out, default, b, c, stripped)
            assert music.audioid(path) == music.audioid(out)
            assert music.read(out)[0] == b
            print("PASS default + two covers", e, flush=True)
        tailed = root / "tail.mp3"
        base = next(iter(orig))
        tailed.write_bytes(base.read_bytes() + b"PRIVATE_TRAILER_DO_NOT_SHIP")
        o = root / "clean.mp3"
        a, b, c, d = music.plan(tailed, default)
        music.write(tailed, o, default, b, c, stripped)
        assert b"PRIVATE_TRAILER" not in o.read_bytes()
        z1 = root / "inner.zip"
        archives.build_zip(many, z1, "")
        z = root / "outer.zip"
        with zipfile.ZipFile(z, "w") as f:
            f.write(z1, "Album/inner.zip")
            f.writestr("skip.exe", b"MZ")
        p = rules.profile(
            dict(
                zip=True,
                sites=True,
                handles=True,
                lyricsFind="verse",
                lyricsReplace="بند",
                signature=True,
                threads=2,
            )
        )
        s = worker.Session()
        s.add([z], p)
        assert len(s.items) == 9
        s.batch(dict(op="dry", out=root / "preview"), p)
        assert not (root / "preview").exists()
        assert all(x["status"] == "preview" for x in s.summaries.values())
        s.batch(dict(op="run", out=root / "completed", zipPassword="Test-Secret-7"), p)
        out = root / "completed/MediaClean.zip"
        assert out.is_file()
        assert all(x["status"] in ("verified", "review") for x in s.summaries.values())
        for dst, name in archives.unpack(out, "Test-Secret-7", p, root):
            i = name.stem.split()[-1]
            data = music.read(dst)[0]
            assert data["title"] == ["title " + i] and data["url"] == [rules.LINK], data
            assert data["lyrics"] == ["بند " + i + "\nline 2\n\n" + rules.LINK], data
            assert data == music.plan(dst, p)[1]
        s.report(root / "report.json", True)
        redacted = (root / "report.json").read_text()
        assert "Album" not in redacted and "بند" not in redacted
        for path, original in orig.items():
            assert digest(path) == original
        print(
            "PASS nested archive, distinct lyrics and fields, idempotency, protected ZIP, no source changes",
            flush=True,
        )
        for cfg in [dict(videoSEI=True), dict(verifyFrames=True), dict(raster=True)]:
            v = root / (str(len(list(root.glob("*.mp4")))) + ".mp4")
            video.clean(src / "v.mp4", v, rules.profile(cfg))
            assert music.streamid(src / "v.mp4", "a") == music.streamid(v, "a")
        print("PASS video modes and bit-identical audio", flush=True)
        with zipfile.ZipFile(root / "bad.zip", "w") as f:
            f.writestr("corrupt.mp3", b"broken")
            f.write(base, "a.mp3")
        s = worker.Session()
        s.add([root / "bad.zip"], p)
        try:
            s.batch(dict(op="run", out=root / "failed"), p)
        except ValueError:
            pass
        else:
            raise AssertionError("Bad archive output was accepted")
        assert not list((root / "failed").rglob("*.zip"))
        assert all(not x.get("output") for x in s.summaries.values())
        print("PASS ZIP rollback", flush=True)


if __name__ == "__main__":
    try:
        check()
    finally:
        audit.stop_all()
        ctl.clean()
