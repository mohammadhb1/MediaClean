"""Audio metadata only. No audio encoder, resampler or decoder is used for writing."""

import base64
import hashlib
import io
import re
import struct
from collections import Counter
from pathlib import Path

import mutagen
import mutagen.id3 as id3
from mutagen._util import MutagenError
from mutagen.apev2 import APEBinaryValue, APENoHeaderError, APEv2
from mutagen.asf import ASF, ASFByteArrayAttribute
from mutagen.flac import FLAC, Picture
from mutagen.id3 import APIC, ID3
from mutagen.mp4 import MP4, MP4Cover, MP4FreeForm

from audio_frames import RAW, ape_location, frame_range, tag_offsets
from common import Cancelled, copyrange, ctl, digest, ff
from pictures import Image
from rules import LYRIC_KEYS, LRC_TIME, transform


def verify_cover_count(raw, count):
    """Fail closed if the independent scanner identifies extra cover frames."""
    n = 0
    for tag, value in raw.items():
        group, name = tag.split(":", 1)[0].lower(), tag.rsplit(":", 1)[-1].lower()
        if not (group.startswith("id3") or group in ("ape", "flac", "vorbis", "asf", "itemlist", "quicktime")):
            continue
        if name in ("picture", "coverart", "metadata_block_picture", "metadatablockpicture", "wmpicture") or (
            group == "ape" and name.startswith("coverart") and not name.endswith("desc")
        ):
            n += len(value) if isinstance(value, list) else 1
    if n > count:
        raise ValueError(f"Cannot safely preserve all artwork: found {n}, read {count}")


def read_covers(path, *, strict=False, audit_tags=None):
    """Read all embedded images, including coexisting cover formats.

    Browsing may still preview valid images if another one is malformed, but
    Keep/Add/Replace must not silently discard any unreadable member.
    """
    try:
        pics = _read_all_covers(Path(path), strict)
    except (MutagenError, OSError, ValueError, struct.error) as exc:
        if strict:
            raise ValueError("Original artwork could not be read") from exc
        return []
    if strict:
        if audit_tags:
            verify_cover_count(audit_tags, len(pics))
        for data, mime, _, _ in pics:
            if not data or mime == "-->":
                raise ValueError("Empty or externally linked artwork cannot be preserved")
    return pics


def _id3_blocks(path, *, legacy):
    offsets, has_v1 = tag_offsets(path, legacy)
    if not offsets and not has_v1:
        return []
    blocks = []
    with path.open("rb") as stream:
        for index, offset in enumerate(offsets or [0]):
            stream.seek(offset)
            try:
                blocks.append(ID3(stream, load_v1=has_v1 and index == 0))
            except id3.ID3NoHeaderError:
                if offsets:
                    raise
    return blocks


def _read_all_covers(path, strict):
    if path.suffix.lower() in ID3_APE:
        pics = [(p.data, p.mime, int(p.type), p.desc)
                for tags in _id3_blocks(path, legacy=False) for p in tags.getall("APIC")]
        return pics + read_ape_covers(path, strict)
    f = mutagen.File(path)
    if f is None:
        raise ValueError("Unrecognized media file")
    covers = []
    if isinstance(f, FLAC):
        covers.extend((p.data, p.mime, p.type, p.desc) for p in f.pictures)
    tags = f.tags
    if not tags:
        return covers
    if isinstance(tags, ID3):
        return [(p.data, p.mime, int(p.type), p.desc) for p in tags.getall("APIC")]
    if isinstance(tags, APEv2):
        return read_ape_covers(path, strict)
    if isinstance(f, MP4):
        return [
            (bytes(p), "image/png" if p.imageformat == 14 else "image/jpeg", 3, "")
            for p in tags.get("covr", [])
        ]
    if isinstance(f, ASF):
        for v in tags.get("WM/Picture", []):
            try:
                b = bytes(v.value)
                typ, size = struct.unpack_from("<BI", b)
                pos = 5
                vals = []
                for _ in range(2):
                    end = pos
                    while end + 1 < len(b) and b[end : end + 2] != b"\0\0":
                        end += 2
                    if end + 1 >= len(b):
                        raise ValueError("Unterminated WM/Picture header")
                    vals.append(b[pos:end].decode("utf-16-le"))
                    pos = end + 2
                if size > len(b) - pos:
                    raise ValueError("Truncated WM/Picture payload")
                covers.append((b[pos : pos + size], vals[0], typ, vals[1]))
            except (ValueError, TypeError, struct.error):
                if strict:
                    raise ValueError("Unreadable WM/Picture")
        return covers
    for val in tags.get("metadata_block_picture", []):
        try:
            p = Picture(base64.b64decode("".join(val.split()), validate=True))
            covers.append((p.data, p.mime, p.type, p.desc))
        except (ValueError, MutagenError, TypeError, struct.error):
            if strict:
                raise ValueError("Unreadable METADATA_BLOCK_PICTURE")
    # Both conventions can occur in the same stream, including FLAC files
    # carrying a native picture block alongside older Vorbis comments.
    mimes = tags.get("coverartmime", [])
    for i, val in enumerate(tags.get("coverart", [])):
        try:
            data = base64.b64decode("".join(val.split()), validate=True)
            with Image.open(io.BytesIO(data)) as im:
                mime = Image.MIME.get(im.format, mimes[i] if i < len(mimes) else "image/jpeg")
            covers.append((data, mime, 3, ""))
        except (ValueError, OSError, TypeError):
            if strict:
                raise ValueError("Unreadable legacy Vorbis COVERART")
    return covers


APE_COVERS = {
    3: "Front", 4: "Back", 5: "Leaflet", 6: "Media", 7: "Lead Artist",
    8: "Artist", 9: "Conductor", 10: "Band", 11: "Composer", 12: "Lyricist",
    13: "Recording Location", 14: "During Recording", 15: "During Performance",
    16: "Video Capture", 18: "Illustration", 19: "Band Logo", 20: "Publisher Logo",
    0: "Other",
}


def _ape_tags(path):
    location = ape_location(path) if path.suffix.lower() in ID3_APE else None
    if location is None:
        return APEv2(path)
    offset, length = location
    if not length:
        raise APENoHeaderError("APE marker inside a complete audio frame")
    with path.open("rb") as source:
        source.seek(offset)
        return APEv2(io.BytesIO(source.read(length)))


def read_ape_covers(path, strict=False):
    try:
        tags = _ape_tags(path)
    except APENoHeaderError:
        return []
    pics = []
    roles = {f"cover art ({name.lower()})": t for t, name in APE_COVERS.items()}
    for key in tags:
        if not key.lower().startswith("cover art"):
            continue
        try:
            if not isinstance(tags[key], APEBinaryValue):
                raise ValueError("Invalid APE cover")
            data = bytes(tags[key]).split(b"\0", 1)[-1]
            with Image.open(io.BytesIO(data)) as im:
                mime = Image.MIME.get(im.format, "application/octet-stream")
            pics.append((data, mime, roles.get(key.lower(), 0), ""))
        except (OSError, ValueError, TypeError):
            if strict:
                raise ValueError("An APE artwork image could not be read")
    return pics


def make_picture(c):
    data, mime, typ, desc = c
    p = Picture()
    p.data = data
    p.mime = mime
    p.type = typ
    p.desc = desc
    try:
        with Image.open(io.BytesIO(data)) as im:
            p.width, p.height = im.size
            p.depth = 32 if im.mode == "RGBA" else 24
    except Exception:
        pass
    return p


KEYS = "title artist album albumartist lyricist composer genre year tracknumber discnumber comment copyright publisher encoder lyrics url bpm grouping subtitle isrc".split()
IDS = dict(
    zip(
        KEYS,
        "TIT2 TPE1 TALB TPE2 TEXT TCOM TCON TDRC TRCK TPOS COMM TCOP TPUB TENC USLT WXXX TBPM TIT1 TIT3 TSRC".split(),
    )
)
MP = dict(
    zip(
        KEYS,
        "©nam ©ART ©alb aART lyrw ©wrt ©gen ©day trkn disk ©cmt cprt publ ©too ©lyr purl tmpo ©grp desc isrc".split(),
    )
)
WM = dict(
    zip(
        KEYS,
        "Title Author WM/AlbumTitle WM/AlbumArtist WM/Writer WM/Composer WM/Genre WM/Year WM/TrackNumber WM/PartOfSet Description Copyright WM/Publisher WM/EncodedBy WM/Lyrics WM/PromotionURL WM/BeatsPerMinute WM/ContentGroupDescription WM/SubTitle WM/ISRC".split(),
    )
)
# Keep the original WOAR key used by custom rules. WXXX is a separate URL.
IDS["woar"] = "WOAR"
WM["woar"] = "WM/AuthorURL"
GEN = {"year": "date", "url": "contact"}
ID3_APE = RAW | {".tta"}
REPLAYGAIN = {"replaygain_track_gain", "replaygain_album_gain"}


def lyric_key(name):
    name = re.sub("[ _-]", "", name.lower())
    if name in ("lyrics", "unsyncedlyrics", "unsynchronisedlyrics", "unsynchronizedlyrics"):
        return "lyrics"
    if name in ("syncedlyrics", "synchronizedlyrics", "synchronisedlyrics"):
        return "syncedlyrics"
    return None


def aslist(v):
    if isinstance(v, (bytes, str)):
        return [v]
    try:
        return list(v)
    except TypeError:
        return [v]


def asstr(s):
    if isinstance(s, bytes):
        return s.decode("utf8", "replace")
    if isinstance(s, tuple):
        return "/".join(map(str, s)).removesuffix("/0")
    return str(s)


def read(p, *, auxiliary=True):
    p = Path(p)
    ext = p.suffix.lower()
    if ext in ID3_APE:
        blocks = _id3_blocks(p, legacy=True)
        t = blocks[0] if blocks else ID3()
        a = None
    else:
        a = mutagen.File(p)
        if a is None:
            raise ValueError("Unsupported audio stream")
        t = a.tags
    d = {}
    special = {"author_url": ext in ID3_APE or isinstance(a, ASF) or
               ext in {".wav", ".wave", ".aiff", ".aif", ".aifc"}}
    notes = []
    if isinstance(t, ID3):
        if ext == ".mp3" and t.version[:2] == (2, 3):
            special["id3v23"] = True
        sources = blocks if ext in ID3_APE else [t]
        has_author = any(tag.getall("WOAR") for tag in sources)
        for frame in (frame for tag in sources for frame in tag.values()):
            fid = frame.FrameID
            if fid == "APIC":
                continue
            key = next((k for k, v in IDS.items() if v == fid), fid.lower())
            if fid == "WXXX":
                # The Windows property handler can replace an existing URL with
                # part of its descriptor when saving WOAR. Do not invent a URL.
                if has_author and (frame.desc, frame.url) in {("Channel", "hannel"), ("", "Channel")}:
                    special["damaged_channel"] = True
                    continue
                special.setdefault("url_descriptions", []).append(frame.desc)
            if fid == "TXXX":
                name = frame.desc.lower()
                # The standard field editor uses canonical names for ReplayGain.
                # Treat custom x: aliases separately from these two known fields.
                key = name if name in REPLAYGAIN else lyric_key(name) or "x:" + name
            if fid == "SYLT":
                key = "syncedlyrics"
                v = ["\n".join(f"[{ms}]" + (" " + text if text else "") for text, ms in frame.text)]
            elif hasattr(frame, "url"):
                v = [frame.url]
            elif hasattr(frame, "text"):
                v = aslist(frame.text)
            else:
                continue
            if key in LYRIC_KEYS:
                # ID3 may contain several languages or multiple values in one
                # TXXX. Carry each value's identity until filtering is complete.
                meta = (fid, getattr(frame, "lang", ""), frame.desc)
                if fid == "SYLT":
                    meta += (frame.format, frame.type, tuple(ms for _, ms in frame.text))
                special.setdefault("id3", {}).setdefault(key, []).extend([meta] * len(v))
            d.setdefault(key, []).extend(asstr(x) for x in v)
        if any(tag.unknown_frames for tag in sources):
            notes.append("Unrecognized ID3 frames in input")
    elif t:
        mapping = MP if isinstance(a, MP4) else WM if isinstance(a, ASF) else GEN
        for raw in t.keys():
            if raw.lower() in (
                "covr",
                "wm/picture",
                "metadata_block_picture",
                "coverart",
                "coverartmime",
            ) or raw.lower().startswith("cover art"):
                continue
            key = next((k for k, v in mapping.items() if v.lower() == raw.lower()), raw.lower())
            if key.startswith("----:com.apple.itunes:"):
                key = key.split(":", 2)[2]
            key = lyric_key(key) or key
            if isinstance(t[raw], APEBinaryValue):
                continue
            v = aslist(t[raw])
            if isinstance(a, ASF) and any(isinstance(x.value, bytes) for x in v):
                continue
            d.setdefault(key, []).extend(asstr(x) for x in v)
    if ext in ID3_APE:
        try:
            ape = _ape_tags(p)
            for k in ape:
                if not isinstance(ape[k], APEBinaryValue):
                    val = str(ape[k]).split("\x00")
                    if d.get(k.lower()) and d[k.lower()] != val:
                        notes.append("ID3 / APE conflict: " + k)
                    d.setdefault(k.lower(), val)
        except APENoHeaderError:
            pass
        if "lyrics" not in d:
            with p.open("rb") as f:
                f.seek(max(0, p.stat().st_size - 1100000))
                tail = f.read()
                if b"LYRICSBEGIN" in tail and b"LYRICS200" in tail:
                    # Ignore tag-like bytes in the compressed audio.
                    audio_end = sum(frame_range(p))
                    trailer = tail[max(0, audio_end - p.stat().st_size + len(tail)):]
                    x = (re.search(rb"LYR(\d{5})", trailer.split(b"LYRICSBEGIN")[-1])
                         if b"LYRICSBEGIN" in trailer else None)
                    if x:
                        b = x.string[x.end() : x.end() + int(x[1])]
                        try:
                            text = b.decode("utf8")
                        except UnicodeDecodeError:
                            text = b.decode("cp1252", "replace")
                        d["lyrics"] = [text]
    if auxiliary and ext in {".wav", ".wave", ".aif", ".aiff", ".aifc"}:
        try:
            from audit import extract

            alt = extract(p, 0)
            for k in ("title", "artist", "album", "lyrics"):
                for tag, v in alt.items():
                    if (
                        tag.split(":")[-1].lower() == k or (k == "album" and tag.endswith(":Product"))
                    ) and isinstance(v, str):
                        d.setdefault(k, [v])
        except Cancelled:
            raise
        except Exception:
            notes.append("Auxiliary text not fully read")
    return d, special, notes


def plan(p, cfg):
    d, special, notes = read(p)
    vals = transform(d, cfg, p.stem, special)
    return d, vals, special, notes


def sylt_events(block):
    parts = re.split(r"\n(?=\[\d+\](?: |\n|$))", block)
    events = []
    for part in parts:
        m = re.fullmatch(r"\[(\d+)\](?: (.*))?", part, re.S)
        if not m:
            raise ValueError("SYLT: keep the [timestamp] at each event")
        text, ms = m[2] or "", int(m[1])
        if events and ms < events[-1][1]:
            raise ValueError("SYLT: out-of-order timestamps")
        events.append((text, ms))
    return events


def id3lyrics(t, key, values, special):
    metadata = special.get("planned_id3", special.get("id3", {})).get(key, ())
    expected = special.setdefault("written_id3", {}).setdefault(key, [])
    used = set()
    custom = {}
    for i, item in enumerate(values):
        meta = metadata[i] if i < len(metadata) else None
        if not meta:
            if key == "lyrics":
                meta = ("USLT", "und", "")
            elif LRC_TIME.search(item):
                meta = ("TXXX", "", "SYNCEDLYRICS")
            else:
                meta = ("SYLT", "und", "", 2, 1, ())
        fid, lang, desc = meta[:3]
        if fid == "TXXX":
            custom.setdefault(desc, []).append(item)
        else:
            original = desc
            # Filters may remove the only difference between two descriptions.
            # Make them unique rather than silently replacing the first frame.
            n = 1
            while (lang, desc) in used:
                n += 1
                desc = f"{original} {n}".strip()
            used.add((lang, desc))
            meta = (fid, lang, desc, *meta[3:])
            if fid == "USLT":
                t.add(id3.USLT(encoding=3, lang=lang, desc=desc, text=item))
            else:
                pairs = sylt_events(item)
                times = tuple(ts for _, ts in pairs)
                if meta[5] and times != meta[5]:
                    raise ValueError("SYLT: timestamps changed. Output rejected.")
                meta = (*meta[:5], times)
                t.add(id3.SYLT(encoding=3, lang=lang, format=meta[3], type=meta[4],
                                desc=desc, text=pairs))
        expected.append((meta, item))
    for desc, items in custom.items():
        t.add(id3.TXXX(encoding=3, desc=desc, text=items))


def id3write(t, vals, pics, special):
    t.clear()
    special["written_id3"] = {}
    for k, v in vals.items():
        key = IDS.get(k, k.upper())
        if k in LYRIC_KEYS:
            id3lyrics(t, k, v, special)
        elif k == "url":
            descriptors = special.get("planned_urls", ["Channel"])
            for desc, url in zip(descriptors, v, strict=True):
                t.add(id3.WXXX(encoding=3, desc=desc, url=url))
        elif k == "woar":
            for url in v:
                t.add(id3.WOAR(url=url))
        elif k == "comment":
            t.add(id3.COMM(encoding=3, lang="eng", desc="", text=v))
        elif len(key) == 4 and key in id3.Frames and key.startswith("T") and key != "TXXX":
            t.add(id3.Frames[key](encoding=3, text=v))
        elif key in id3.Frames and key.startswith("W") and key != "WXXX":
            t.add(id3.Frames[key](url=v[0]))
        else:
            t.add(id3.TXXX(encoding=3, desc=k.removeprefix("x:"), text=v))
    for i, (data, mime, typ, desc) in enumerate(pics):
        while t.get("APIC:" + desc):
            desc += " "
        t.add(APIC(encoding=3, type=typ, mime=mime, desc=desc, data=data))


def writetags(p, vals, pics, special):
    if p.suffix.lower() in ID3_APE:
        if not vals and not pics:
            return
        t = ID3()
        id3write(t, vals, pics, special)
        # Keep simple MP3 tags compatible with players that only read v2.3.
        # v2.3 cannot represent arbitrary multivalue fields or v2.4 datetimes.
        v23 = (
            special.get("id3v23", False)
            and set(vals).issubset(IDS)
            and all(len(v) == 1 for v in vals.values())
            and ("year" not in vals or re.fullmatch("[0-9]{4}", vals["year"][0]))
        )
        if v23:
            t.update_to_v23()
        t.save(p, v1=0, v2_version=3 if v23 else 4, padding=lambda info: 16)
        return
    a = mutagen.File(p)
    if a is None:
        raise ValueError("Unrecognized container")
    if a.tags is None:
        a.add_tags()
    t = a.tags
    t.clear()
    if hasattr(t, "vendor"):
        t.vendor = ""
    if isinstance(t, ID3):
        id3write(t, vals, pics, special)
    elif isinstance(a, MP4):
        for k, v in vals.items():
            key = MP.get(k, k)
            if key in ("trkn", "disk"):
                t[key] = [tuple([int(n) for n in v[0].split("/")] + ([0] if "/" not in v[0] else []))]
            elif key == "tmpo":
                t[key] = [int(v[0])]
            elif key in (
                "©nam",
                "©ART",
                "©alb",
                "aART",
                "©wrt",
                "©gen",
                "©day",
                "©cmt",
                "cprt",
                "©too",
                "©lyr",
                "©grp",
                "desc",
                "purl",
            ):
                t[key] = v
            else:
                t["----:com.apple.iTunes:" + k] = [MP4FreeForm(s.encode()) for s in v]
        if pics:
            if any(c[1] not in ("image/png", "image/jpeg") for c in pics):
                raise ValueError("M4A cover requires PNG or JPEG")
            t["covr"] = [MP4Cover(c[0], imageformat=14 if c[1] == "image/png" else 13) for c in pics]
    elif isinstance(a, ASF):
        for k, v in vals.items():
            t[WM.get(k, k)] = v
        images = []
        for data, mime, typ, desc in pics:
            b = (
                struct.pack("<BI", typ, len(data))
                + (mime + "\0" + desc + "\0").encode("utf-16-le")
                + data
            )
            images.append(ASFByteArrayAttribute(b))
        if images:
            t["WM/Picture"] = images
    elif isinstance(t, APEv2):
        for k, v in vals.items():
            t[k] = "\x00".join(v)
        for data, _, role, _ in pics:
            if role not in APE_COVERS:
                raise ValueError("Unsupported APE artwork role")
            key = "Cover Art (" + APE_COVERS[role] + ")"
            if key in t:
                raise ValueError("Cannot store two APE pictures with the same role")
            t[key] = b"cover\0" + data
    else:
        for k, v in vals.items():
            t[GEN.get(k, k)] = v
        if isinstance(a, FLAC):
            a.clear_pictures()
            for c in pics:
                a.add_picture(make_picture(c))
        elif pics:
            t["metadata_block_picture"] = [
                base64.b64encode(make_picture(c).write()).decode("ascii") for c in pics
            ]
    a.save()


def has_ape_footer(path):
    if path.stat().st_size < 32:
        return False
    with path.open("rb") as f:
        f.seek(-32, 2)
        return f.read(8) == b"APETAGEX"


def raw_bounds(path):
    if path.suffix.lower() == ".tta":
        return frame_range(path)
    n = path.stat().st_size
    start = 0
    with path.open("rb") as f:
        for _ in range(12):
            f.seek(start)
            b = f.read(10)
            if not b.startswith(b"ID3"):
                break
            if any(v > 127 for v in b[6:10]):
                raise ValueError("Invalid ID3 length")
            start += (
                10
                + sum(v << s for v, s in zip(b[6:10], [21, 14, 7, 0]))
                + (10 if b[3] == 4 and b[5] & 16 else 0)
            )
        for _ in range(12):
            if n < 32:
                break
            f.seek(max(0, n - 128))
            z = f.read(min(n, 128))
            if z[-32:-24] == b"APETAGEX":
                length = int.from_bytes(z[-20:-16], "little")
                if not 32 <= length < n - start:
                    raise ValueError("Invalid APE footer length")
                n -= length
                if n >= 32:
                    f.seek(n - 32)
                    if f.read(8) == b"APETAGEX":
                        n -= 32
                continue
            if z.startswith(b"TAG") and len(z) == 128:
                n -= 128
                continue
            if z.endswith(b"LYRICS200") and z[-15:-9].isdigit():
                n -= int(z[-15:-9]) + 15
                continue
            if z.endswith(b"LYRICSEND"):
                f.seek(max(0, n - 5200))
                b = f.read(5200).split(b"LYRICSEND")[0]
                if b"LYRICSBEGIN" in b:
                    n -= len(b) - b.rfind(b"LYRICSBEGIN") + 9
                    continue
            break
    if n <= start:
        raise ValueError("Invalid audio boundaries")
    return start, n - start


def flac_start(src, out=None):
    with src.open("rb") as f:
        start = raw_bounds(src)[0]
        f.seek(start)
        if f.read(4) != b"fLaC":
            raise ValueError("FLAC signature")
        if out:
            out.write(b"fLaC")
        count = 0
        while True:
            hdr = f.read(4)
            size = int.from_bytes(hdr[1:], "big")
            if len(hdr) != 4 or count > 8192:
                raise ValueError("Invalid FLAC block")
            if count == 0:
                if hdr[0] & 127 or size != 34:
                    raise ValueError("FLAC STREAMINFO")
                if out:
                    out.write(bytes([128]) + hdr[1:] + f.read(34))
                else:
                    f.seek(size, 1)
            else:
                f.seek(size, 1)
            count += 1
            if hdr[0] & 128:
                break
        off = f.tell()
        if off >= sum(raw_bounds(src)):
            raise ValueError("Missing FLAC stream")
        if out:
            copyrange(f, out, raw_bounds(src)[1] + start - off)
        return off


def clean_riff(src, dst):
    with src.open("rb") as a, dst.open("wb") as b:
        h = a.read(12)
        wav = h[:4] == b"RIFF"
        endian = "little" if wav else "big"
        if not wav and h[:4] != b"FORM":
            raise ValueError("RF64 or unknown RIFF")
        b.write(h)
        while True:
            z = a.read(8)
            if not z:
                break
            if len(z) < 8:
                raise ValueError("Truncated chunk")
            sz = int.from_bytes(z[4:], endian)
            sz += sz % 2
            if z[:4] in (b"fmt ", b"data", b"fact", b"COMM", b"SSND", b"FVER"):
                b.write(z)
                copyrange(a, b, sz)
            else:
                a.seek(sz, 1)
        size = b.tell() - 8
        b.seek(4)
        b.write(size.to_bytes(4, endian))


def audioid(p, bounds=None):
    if p.suffix.lower() in RAW:
        return digest(p, *(bounds or frame_range(p)))
    if p.suffix.lower() == ".flac":
        off = flac_start(p)
        return digest(p, off, sum(raw_bounds(p)) - off)
    if p.suffix.lower() in (".wv", ".ape", ".tta"):
        return digest(p, *raw_bounds(p))
    return streamid(p, "a")


def streamid(p, kind):
    result = (
        ff(
            ["-i", p, "-map", "0:" + kind, "-c", "copy", "-f", "streamhash", "-hash", "sha256", "-"],
            seconds=3600,
        )
        .decode()
        .strip()
    )
    if not result or hashlib.sha256().hexdigest() in result:
        raise ValueError("No comparable stream data")
    return result


def write(src, dst, p, vals, special, pics):
    x = src.suffix.lower()
    if p["cover"] == "keep":
        original_types = special.get("cover_types")
        if original_types is None:
            original_types = [c[2] for c in read_covers(src, strict=True)]
        if Counter(original_types) != Counter(c[2] for c in pics):
            raise ValueError("Keep artwork: picture count or type would change. Output rejected.")
    if x in RAW:
        special["audioFrames"] = {}
        bounds = frame_range(src, report=special["audioFrames"])
    else:
        bounds = raw_bounds(src) if x == ".tta" else None
    before = audioid(src, bounds)
    ctl.tick("copy", 0.34)
    if x in ID3_APE:
        start, n = bounds
        # Write the tag into an empty file first. This avoids shifting the
        # whole audio stream and keeps ID3v1 heuristics away from the last frame.
        dst.write_bytes(b"")
        writetags(dst, vals, pics, special)
        with src.open("rb") as a, dst.open("ab") as b:
            a.seek(start)
            if x == ".tta":
                if a.read(4) != b"TTA1":
                    raise ValueError("Invalid True Audio header")
                a.seek(start)
            copyrange(a, b, n)
    elif x == ".flac":
        with dst.open("wb") as b:
            flac_start(src, b)
    elif x in {".wav", ".wave", ".aiff", ".aif", ".aifc"}:
        clean_riff(src, dst)
    elif x in {".mp4", ".m4a", ".m4b", ".mov", ".wma"}:
        ff(
            [
                "-y",
                "-i",
                src,
                "-map",
                "0:a",
                "-map_metadata",
                "-1",
                "-map_metadata:s",
                "-1",
                "-map_chapters",
                "-1",
                "-fflags",
                "+bitexact",
                "-c:a",
                "copy",
                "-f",
                "asf" if x == ".wma" else "mp4",
                dst,
            ],
            seconds=3600,
        )
    else:
        with src.open("rb") as a, dst.open("wb") as b:
            copyrange(a, b)
    ctl.tick("tags", 0.55)
    # Native raw, FLAC and RIFF writers already output bare audio. Avoid
    # adding a fresh empty ID3/Vorbis packet in an erase-all operation.
    if x not in ID3_APE and (vals or pics or x not in {".flac", ".wav", ".wave", ".aiff", ".aif", ".aifc"}):
        writetags(dst, vals, pics, special)
    ctl.tick("verify", 0.7)
    if x in RAW:
        written = {}
        output_bounds = frame_range(dst, report=written)
        if (written["frameCount"] != special["audioFrames"]["frameCount"]
                or written["audioBytes"] != bounds[1] or written["trailingBytes"] != 0):
            raise ValueError("Audio mismatch. Output rejected.")
        after = audioid(dst, output_bounds)
    else:
        after = audioid(dst)
    if before != after:
        raise ValueError("Audio mismatch. Output rejected.")
    got, info, _ = read(dst)
    for k, v in vals.items():
        key = k if k in got else "x:" + k
        if k in LYRIC_KEYS and k in special.get("written_id3", {}):
            # ID3 writers may reorder frames by size. Compare language, descriptor,
            # frame kind, timing and text together, counting identical entries.
            actual = list(zip(info.get("id3", {}).get(k, []), got.get(k, [])))
            if len(actual) != len(got.get(k, [])) or Counter(actual) != Counter(special["written_id3"][k]):
                raise ValueError("Lyric metadata or timing mismatch: " + k)
            continue
        if k in {"url", "woar"} and Counter(got.get(key, [])) == Counter(v):
            continue
        if got.get(key) != v:
            raise ValueError("Tag round-trip failed: " + k)
    def artwork_identity(pictures):
        # MP4's covr atom carries an encoding but no front/back role.
        mp4 = x in (".mp4", ".m4a", ".m4b", ".mov", ".m4v")
        return Counter((data, mime.lower(), None if mp4 else typ) for data, mime, typ, _ in pictures)

    if artwork_identity(read_covers(dst, strict=True)) != artwork_identity(pics):
        raise ValueError("Artwork mismatch. Output rejected.")
    special["verified_tags"] = got
    return "audio identical"
