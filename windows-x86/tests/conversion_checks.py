"""Synthetic conversion and preset checks on the local codec engine.

From the source directory, set PYTHONPATH=src;..\runtime and MEDIACLEAN_TOOLS
to the unpacked runtime directory, optionally MEDIACLEAN_CODECS to the full
FFmpeg executable. No user media, network or playback is involved.
"""

import os
import subprocess
import tempfile
import wave
import zipfile
from pathlib import Path

import common

if os.environ.get("MEDIACLEAN_TOOLS"):
    common.ROOT = Path(os.environ["MEDIACLEAN_TOOLS"]).resolve()

from PIL import Image
import convert_codecs as c
import convert
import music
import rules
import worker


def exercise(folder):
    p = rules.profile({})
    config = {"metadata": "transfer", "speed": "fast"}
    # Build a local image with synthetic data, no personal metadata.
    picture = folder / "ورودی.png"
    rgb = Image.new("RGB", (160, 100), "navy")
    rgb.paste((65,220,198), (20,15,90,75))
    rgb.save(picture)
    original = folder / "source.wav"
    with wave.open(str(original),"wb") as f:
        f.setparams((1, 2, 44100, 0, "NONE", ""))
        f.writeframes(bytes(2*44100*2))
    songs = {"title": ["نمونه"], "lyrics": ["first line\nlast line"]}
    music.writetags(original, songs, [(picture.read_bytes(), "image/png", 3, "")], {})
    session = worker.Session()
    worker.out = lambda **event: None
    session.add([picture, original], p)
    original_image = picture.read_bytes()
    original_song = original.read_bytes()
    output = folder / "نتیجه"

    def run(i, fmt, **kw):
        options = {**config, "format":fmt, **kw}
        req = {"op":"convert","ids":[i],"out":str(output),"convert":options}
        events = []
        convert.handle(session, {**req,"op":"convertPlan"}, p, lambda **v: events.append(v))
        assert events[0]["errors"] == 0,events
        session.batch(req,p)
        row = session.summaries[i]
        assert row["status"] in ("verified","review"),row
        target = Path(row["output"])
        assert target.is_file() and target.stat().st_size == row["outputSize"]
        return target

    for fmt in ("jpg","png","webp","avif"):
        dest=run(1, fmt, width=80, height=80, quality=80)
        with Image.open(dest) as im:
            assert im.size==(80,50) and im.format==c.STILL[fmt]
    assert run(1, "webp",target=.005).stat().st_size<=.005*c.SIZE
    run(1,"webp",lossless=True)
    run(1,"jpg",metadata="profile")
    run(1,"png",metadata="deep")
    prior = session.published[1]["output"]
    session.batch(dict(op="convert",ids=[1],out=str(output),convert={"format":"mp4"}),p)
    assert session.summaries[1]["status"]=="error" and session.published[1]["output"]==prior
    print("PASS JPEG PNG WebP AVIF, aspect ratio, lossless, size cap, metadata profile, prior result on failure")

    events=[]
    convert.handle(session,dict(op="convertSample",ids=[1],convert={"format":"webp"}),p,
                   lambda **v:events.append(v))
    assert all(Path(v).is_file() for v in events[0]["files"].values())
    session.render_sample.cleanup()
    session.batch(dict(op="convert",ids=[1],out=str(output),convert={"format":"png"}),dict(p,zip=True))
    zipped=Path(session.published[1]["output"])
    with zipfile.ZipFile(zipped) as z:
        assert len(z.namelist())==1 and z.testzip() is None

    for bad in ({"format":"exe"},{"format":"mp4","codec":"invalid"},{"format":"jpg","target":float('nan')},
                {"format":"mp4","bitrate":"123 -i x"},{"format":"jpg","width":-4},
                {"format":"mkv","codec":"copy","target":1}):
        try:
            c.options(bad)
        except ValueError:
            continue
        raise AssertionError(bad)
    print("PASS sample images, ZIP publication and invalid settings rejected")

    if c.caps()["pack"]:
        for fmt in ("wav","flac","opus","mp3","m4a"):
            dest=run(2,fmt,bitrate=128,channels=1)
            assert music.read(dest)[0]["title"] == songs["title"]
            assert music.read_covers(dest)[0][0]==original_image
        dest=run(2,"mp3",metadata="strip",target=.04)
        assert not music.read_covers(dest) and "title" not in music.read(dest)[0] and dest.stat().st_size<=.04*c.SIZE
        assert session.summaries[2]["inputCoverCount"] == 1 and session.summaries[2]["outputCoverCount"] == 0
        dest=run(2,"mp3",metadata="profile")
        assert session.summaries[2]["inputCoverCount"] == 1 and session.summaries[2]["outputCoverCount"] == 1
        dest=run(2,"mp3",metadata="deep")
        assert not music.read_covers(dest) and "title" not in music.read(dest)[0]
        assert session.summaries[2]["inputCoverCount"] == 1 and session.summaries[2]["outputCoverCount"] == 0
        events=[]
        convert.handle(session,dict(op="convertSample",ids=[2],convert={"format":"mp3"}),p,
                       lambda **v:events.append(v))
        for wav in events[0]["files"].values():
            with wave.open(str(wav)) as f:
                assert f.getnframes()>0
        session.render_sample.cleanup()
        print("PASS WAV FLAC Opus MP3 AAC, title and artwork transfer, strip, ceiling, PCM sample")

        movie=folder / "film.mp4"
        subprocess.run([c.engine(), "-nostdin","-y","-v","error","-f","lavfi","-i",
                        "testsrc2=size=128x80:rate=10:duration=2","-f","lavfi","-i",
                        "anullsrc=r=44100:cl=stereo","-t","2","-c:v","libx264","-c:a","aac",movie], check=True)
        session.add([movie],p)
        for fmt,codec in [("mp4","h264"),("mkv","hevc"),("webm","vp9"),("webm","av1")]:
            dest=run(3,fmt,codec=codec,width=96,fps=8,sound="opus" if fmt=="webm" else "copy")
            info=c.probe(dest)
            assert info["video"]==[codec] and info["audio"] and info["width"]==96 and info["fps"]==8,info
        run(3,"mp4",codec="copy")
        run(3,"m4a",audioCopy=True)
        assert run(3,"mp4",codec="h264",target=.10).stat().st_size<=.10*c.SIZE
        print("PASS H.264 HEVC VP9 AV1, resize, FPS, tracks, copy, extract, video target")

        subtitle = folder / "caption.srt"
        subtitle.write_text("1\n00:00:00,020 --> 00:00:01,000\nSample\n", encoding="ascii")
        clip = folder / "captions.mp4"
        c.ff(["-i",movie,"-i",subtitle,"-map","0","-map","1:s","-c","copy","-c:s","mov_text",clip])
        session.add([clip], p)
        assert c.probe(run(4,"mkv",codec="copy"))["subtitles"] == ["subrip"]
        chapters = folder / "chapters.ffmeta"
        chapters.write_text(";FFMETADATA1\n[CHAPTER]\nTIMEBASE=1/1000\nSTART=0\nEND=2000\ntitle=First\n",encoding="ascii")
        with_chapters = folder / "chapters.mkv"
        c.ff(["-i",movie,"-f","ffmetadata","-i",chapters,"-map","0","-map_chapters","1","-c","copy",with_chapters])
        session.add([with_chapters],p)
        assert c.probe(with_chapters)["chapters"] == 1
        assert c.probe(run(5,"mkv",codec="copy"))["chapters"] == 1
        assert c.probe(run(5,"mkv",codec="copy",chapters=False))["chapters"] == 0
        assert c.probe(run(5,"mkv",codec="copy",metadata="strip"))["chapters"] == 0
        print("PASS chapter retention and removal")
        path = os.environ.pop("MEDIACLEAN_CODECS")
        try:
            assert c.probe(run(4,"mp4",codec="copy"))["subtitles"] == ["mov_text"]
            assert not c.probe(run(4,"mp4",codec="h264",subs=False))["subtitles"]
            events = []
            convert.handle(session,dict(op="convertSample",ids=[3],convert={"format":"mp4"}),p,
                           lambda **v:events.append(v))
            assert len(events[0]["files"]) == 4
            session.render_sample.cleanup()
        finally:
            os.environ["MEDIACLEAN_CODECS"] = path
        print("PASS caption conversion, compact engine H.264, copy, subtitles and preview")

    assert original.read_bytes()==original_song and picture.read_bytes()==original_image
    print("PASS originals unchanged")


if __name__=="__main__":
    try:
        with tempfile.TemporaryDirectory(dir=common.ctl.base) as temp:
            exercise(Path(temp))
    finally:
        common.ctl.clean()

