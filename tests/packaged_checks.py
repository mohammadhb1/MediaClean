"""Windows executable regression test. Set PYTHONPATH to the unpacked runtime for fixture I/O."""
import hashlib
import io
import json
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

from mutagen.id3 import APIC, ID3, TIT2, TPE1, TALB, TCOM, USLT, TCON, TDRC
from PIL import Image

exe = Path(sys.argv[1] if len(sys.argv) > 1 else "build/MediaClean.exe").resolve()
link = "https://t.me/Pantheon_Of_Melodies"

def run(*args):
    res = subprocess.run([exe, *args], capture_output=True, timeout=200)
    lines = res.stdout.decode("utf-8","replace").splitlines()
    assert not res.returncode, (res.returncode, lines[-5:], res.stderr.decode("utf-8","replace")[-500:])
    return lines

def make(i):
    frame = b"\xff\xfb\x90\x64" + bytes(413)
    header = frame[:36] + b"Info" + bytes(4) + b"LAME3.100\x01?4"
    data = io.BytesIO(header.ljust(417,b"\0")+frame*19)
    t=ID3()
    t.add(TIT2(text=f"عنوان {i} @old"))
    t.add(TPE1(text="هنرمند"))
    t.add(TALB(text="آلبوم"))
    t.add(TCOM(text="آهنگساز"))
    t.add(TCON(text="Pop"))
    if i:
        text=f"بند {i}\n@old_name\nexample[.]com/t\nخط انتهایی ۱\nخط انتهایی ۲"
        if i==1:
            text="[00:10.00] بند 10\n[00:20.00] @old\n[00:25.00] one\n[00:28.00] two"
        t.add(USLT(lang="fas",text=text))
    for k in (3,4):
        cover=io.BytesIO()
        Image.new("RGB",(32,32),(k,i,45)).save(cover,"PNG")
        t.add(APIC(type=k,desc=str(k),mime="image/png",data=cover.getvalue()))
    t.save(data,v2_version=3)
    return data.getvalue()

def audio(data):
    return hashlib.sha256(data[ID3(io.BytesIO(data)).size:]).digest()

def main():
    image=exe.read_bytes()
    pe=int.from_bytes(image[60:64],"little")
    assert image[pe:pe+4]==b"PE\0\0" and int.from_bytes(image[pe+92:pe+94],"little")==2
    print("PASS Windows GUI executable",flush=True)
    lines=run("--self-test")
    assert sum(line.startswith("PASS ") for line in lines)==15 and "ALL TESTS PASSED" in lines,lines
    print("PASS 15 built-in checks",flush=True)
    with tempfile.TemporaryDirectory() as temp:
        base=Path(temp)/"آزمون با فاصله"
        base.mkdir()
        samples={f"music/{i}.mp3":make(i) for i in range(100)}
        src=base/"صد آهنگ.zip"
        with zipfile.ZipFile(src,"w") as arch:
            for name,data in samples.items():
                arch.writestr(name,data)
        digest=hashlib.sha256(src.read_bytes()).digest()
        conf=base/"rules.json"
        conf.write_text(json.dumps(dict(trimLast=2,threads=3,cover="keep",fields={"composer":"keep","genre":"keep"},
                                         smartCommon=True,lyricsFind="10",lyricsReplace="20")),encoding="utf8")
        out=base/"نتیجه"
        report=base/"report.json"
        logs=run("--config",conf,"--strict","--signature","--zip","--out",out,"--report",report,"--full-report",src)
        document=json.loads(report.read_text(encoding="utf8"))
        assert document["version"] == "2.6.0"
        rows=document["files"]
        assert len(rows)==100
        for row in rows:
            assert row["status"]=="verified" and row["quality"]=="audio identical",row
            assert row["urlSet"] and row["authorUrlSet"] and row["outputCoverCount"]==row["inputCoverCount"]==2
            assert row["technicalNotes"] and not row["reviewKeys"]
            assert not any("Picture" in x for x in row["detail"]["metadataDiff"]["removed"])
        with zipfile.ZipFile(out/"MediaClean.zip") as z:
            assert len(z.namelist())==100
            for n in z.namelist():
                i=int(Path(n).stem)
                b=z.read(n)
                srcb=samples[f"music/{i}.mp3"]
                assert audio(b)==audio(srcb)
                t=ID3(io.BytesIO(b))
                assert str(t["TIT2"])==f"عنوان {i}"
                assert str(t["TPE1"])=="هنرمند" and str(t["TCOM"])=="آهنگساز"
                assert str(t["TALB"])=="آلبوم" and str(t["TCON"])=="Pop"
                assert [x.url for x in t.getall("WXXX")]==[link], t.keys()
                assert [x.url for x in t.getall("WOAR")]==[link], t.keys()
                assert {int(x.type):x.data for x in t.getall("APIC")}=={int(x.type):x.data for x in ID3(io.BytesIO(srcb)).getall("APIC")}
                lyrics=t.getall("USLT")
                if i==0:
                    assert not lyrics
                elif i==1:
                    assert lyrics[0].text.splitlines()==["[00:10.00] بند 20","[00:20.00]","[00:25.00]","[00:28.00]"],lyrics[0].text
                else:
                    assert lyrics[0].text==f"بند {str(i).replace('10','20')}\n\n{link}",repr(lyrics[0].text)
        assert hashlib.sha256(src.read_bytes()).digest()==digest
        print("PASS ZIP of 100 MP3s, 200 covers, no/regular/timed lyrics, signed URLs, Persian, trims, tag retention and audio identity",flush=True)
        plain=base/"plain.mp3"
        plain.write_bytes(samples["music/0.mp3"])
        rep=base/"private.json"
        run("--out",out,"--report",rep,plain)
        assert not ID3(out/plain.name).getall("WXXX")
        raw=rep.read_text(encoding="utf8")
        assert "plain.mp3" not in raw and "هنرمند" not in raw and str(base) not in raw
        brief=json.loads(raw)["files"][0]
        assert brief["inputCoverCount"]==brief["outputCoverCount"]==2 and not brief["urlSet"] and not brief["footerSet"]
        print("PASS default off and redacted report",flush=True)
        preset=Path(__file__).resolve().parents[1]/"presets"/"Signature.json"
        track=base/"signed.mp3"
        track.write_bytes(samples["music/3.mp3"])
        tags=ID3(track)
        tags.add(TDRC(text="2024"))
        tags.add(TPE1(text="Music @other name@example.com"))
        tags.save(track,v2_version=3)
        run("--config",preset,"--strict","--out",out,track)
        signed=ID3(out/track.name)
        assert str(signed["TDRC"])=="2024" and str(signed["TCOM"])=="آهنگساز" and str(signed["TCON"])=="Pop"
        assert str(signed["TPE1"])=="Music" and len(signed.getall("APIC"))==2
        assert [x.url for x in signed.getall("WXXX")]==[link]
        lyrics=signed.getall("USLT")[0].text
        assert "خط انتهایی ۲" in lyrics and lyrics.count(link)==1 and "@old_name" not in lyrics
        print("PASS optional Signature profile, preserved year/genre/composer, filters, no trimming",flush=True)
        run("--metadata-mode","keep","--out",base/"exact",track)
        assert (base/"exact"/track.name).read_bytes()==track.read_bytes()
        run("--metadata-mode","deep","--zip","--out",base/"private",track)
        with zipfile.ZipFile(next((base/"private").glob("*.zip"))) as z:
            assert len(z.namelist())==1
            result=z.read(z.namelist()[0])
            assert b"APIC" not in result and b"USLT" not in result and b"TIT2" not in result
            assert result.endswith(track.read_bytes()[ID3(track).size:])
        partial=subprocess.run([exe,"--dry-run",track,base/"missing.mp3"],capture_output=True,timeout=120)
        assert partial.returncode==2 and b"notice" in partial.stdout
        print("PASS exact copy, deep ZIP, redirected mixed-input error status",flush=True)

if __name__=="__main__":
    main()
