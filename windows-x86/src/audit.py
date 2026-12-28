"""Independent ExifTool session and a conservative post-write classification."""

import atexit
import json
import queue
import re
import subprocess
import tempfile
import threading
import time
from pathlib import Path

from audio_frames import adts_sample, inspection_path
from common import FLAGS, ctl, exif_env, run, tool

pool = []
UNSUPPORTED = {"unknown file type", "unsupported file type", "unsupported file format"}


class UnsupportedFormat(ValueError):
    """A completed ExifTool request that did not recognize the container."""


class Inspector:
    def __init__(self):
        self.q = queue.Queue()
        self.p = subprocess.Popen(
            [tool("exiftool"), "-config", "", "-stay_open", "True", "-@", "-"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            creationflags=FLAGS,
            env=exif_env(),
        )
        self.thread = threading.Thread(target=self.reader, daemon=True)
        self.thread.start()
        pool.append(self)

    def reader(self):
        try:
            buf = bytearray()
            for line in self.p.stdout:
                if line.strip() == b"{ready}":
                    self.q.put(bytes(buf))
                    buf.clear()
                elif len(buf) < 30000000:
                    buf.extend(line)
                else:
                    self.p.kill()
                    break
        finally:
            self.q.put(None)

    def get(self, path, level):
        if "\n" in str(path) or "\r" in str(path):
            raise ValueError("Invalid filename")
        args = [
            "-charset",
            "filename=UTF8",
            "-charset",
            "RIFF=UTF8",
            "-api",
            "LargeFileSupport=1",
            "-G1:4",
            "-s",
            "-j",
            "-a",
            "-u",
            "-lang",
            "en",
        ]
        if level:
            args += ["-ee3" if level >= 2 else "-ee", "-api", "RequestAll=2"]
        if level >= 2:
            args += ["-U"]
        self.p.stdin.write(("\n".join([*args, str(path.resolve()), "-execute", ""])).encode())
        self.p.stdin.flush()
        t = time.monotonic()
        while True:
            ctl.check()
            try:
                b = self.q.get(timeout=0.15)
                break
            except queue.Empty:
                if time.monotonic() - t > 1200:
                    raise TimeoutError("ExifTool audit timeout")
        if not b:
            raise ValueError("ExifTool did not complete")
        text = b.decode("utf8", "replace")
        try:
            info = json.loads(text[text.index("[{") : text.rindex("}]") + 2])[0]
        except Exception:
            raise ValueError("ExifTool: " + text[:480])
        errors = [str(v) for k, v in info.items() if k.endswith(":Error")]
        if errors:
            if all(e.casefold() in UNSUPPORTED for e in errors):
                raise UnsupportedFormat(errors[0])
            raise ValueError(errors[0])
        return {k: v for k, v in info.items() if k != "SourceFile"}

    def close(self):
        if self.p.poll() is None:
            try:
                self.p.stdin.write(b"-stay_open\nFalse\n")
                self.p.stdin.flush()
                self.p.wait(0.8)
            except Exception:
                self.p.kill()
                self.p.wait()
        self.thread.join(timeout=1)
        for stream in (self.p.stdin, self.p.stdout):
            try:
                stream.close()
            except OSError:
                pass


@atexit.register
def stop_all():
    for e in pool:
        e.close()
    pool.clear()


def extract(path, level=1):
    e = getattr(ctl.ctx, "exif", None)
    if not e or e.p.poll() is not None:
        e = ctl.ctx.exif = Inspector()
    try:
        return e.get(Path(path), level)
    except UnsupportedFormat:
        # This is a format limitation, not a broken stay-open channel.
        raise
    except Exception:
        e.close()
        ctl.ctx.exif = None
        raise


def scan(path, kind, level=1, *, reason=""):
    """Return descriptive fields plus the actual inspection scope.

    Never substitute a partial scan for corruption, cancellation, I/O errors or
    scanner timeouts. MP2 and True Audio can be misidentified as MP3 based on
    a tag alone. Verify the stream type on those formats before reading tags.
    """
    with inspection_path(Path(path)) as readable:
        tags, scope = _scan(readable, kind, level, reason, Path(path))
        if scope["auditBackend"] != "ExifTool" and kind in ("image", "video"):
            normalize_text(tags)
        return tags, scope


# Keep the same editable names across readers. Never collapse repeated values
# or stream-specific tags into a single container field.
PNG_TEXT = ("Title", "Author", "Description", "Comment", "Copyright", "Software", "Source", "Disclaimer")
MP4_TEXT = ("Title", "Artist", "Album", "Comment", "Copyright", "Description", "Genre", "Lyrics")


def fallback_keys(ext):
    if ext in (".png", ".apng"):
        return {"PNG:" + k for k in PNG_TEXT}
    if ext in (".mp4", ".m4v"):
        return {"ItemList:" + k for k in MP4_TEXT}
    return set()


def normalize_text(tags):
    fmt = tags.get("File:FileType")
    if fmt == "PNG":
        for k in PNG_TEXT:
            if "Pillow:" + k in tags:
                tags["PNG:" + k] = tags.pop("Pillow:" + k)
    elif fmt in ("MP4", "M4V"):
        for k in MP4_TEXT:
            name = "FFmetadata:Container:" + k.lower()
            values = tags.get(name)
            if isinstance(values, list) and len(values) == 1:
                tags["ItemList:" + k] = tags.pop(name)[0]


def _check_aac_type(path, tags):
    # ExifTool can label ADTS as MP3 on the strength of the ID3 tag alone.
    # Preserve the full-file tag scan. Only supplement codec fields, never
    # size, duration, dates, path or warnings from the short sample.
    data = adts_sample(path)
    if not data:
        raise ValueError("File extension and media stream differ")
    with tempfile.TemporaryDirectory(dir=ctl.base, prefix="adts-") as directory:
        sample = Path(directory) / "probe.aac"
        sample.write_bytes(data)
        probe = extract(sample, 0)
    if probe.get("File:FileType") != "AAC":
        raise ValueError("File extension and media stream differ")
    for key, value in probe.items():
        if key in {"File:FileType", "File:FileTypeExtension", "File:MIMEType"}:
            tags[key] = value
        elif key.startswith("AAC:"):
            tags.setdefault(key, value)


def _scan(path, kind, level, reason, original):
    if kind == "music" and path.suffix.lower() in {".mp2", ".tta"}:
        reason = "unsupported_format"
    if not reason:
        try:
            tags = extract(path, level)
        except UnsupportedFormat:
            reason = "unsupported_format"
        except FileNotFoundError:
            if not path.is_file() or Path(tool("exiftool")).exists():
                raise
            reason = "tool_unavailable"
        else:
            if any(k.endswith(":Warning") and str(v).casefold() in UNSUPPORTED for k,v in tags.items()):
                reason = "unsupported_format"
            elif any(k.endswith(":FileType") and v for k, v in tags.items()):
                if path.suffix.lower() == ".aac" and tags.get("File:FileType") == "MP3":
                    _check_aac_type(path, tags)
                return tags, dict(auditBackend="ExifTool", limitedAudit=False, auditReason="")
            else:
                raise ValueError("Unidentified media file")

    if reason == "unsupported_format":
        # A normalized copy used to probe the codec can hide outer padding.
        # Verify the actual source and output, accounting for the whole file.
        if kind == "music":
            import audio_audit
            inventory = audio_audit.inspect(original)
            backend = "MediaClean + Mutagen + FFmpeg"
        else:
            import visual_audit
            inventory = visual_audit.inspect(original, kind)
            backend = "MediaClean + " + ("Pillow" if kind == "image" else "FFmpeg")
        if inventory is not None:
            return inventory, dict(auditBackend=backend, limitedAudit=False, auditReason=reason)

    if kind == "image":
        from pictures import inspect_image
        tags = inspect_image(path)
        backend = "Pillow"
    elif kind in ("music", "video"):
        from video import inspect_streams
        tags = inspect_streams(path, kind)
        backend = "FFmpeg"
        if kind == "music":
            import music
            values, _, _ = music.read(path, auxiliary=False)
            for name, items in values.items():
                tags["Mutagen:" + name.removeprefix("x:")] = items
            covers = music.read_covers(path, strict=True)
            if covers:
                tags["Mutagen:Picture"] = [f"{mime} ({len(blob)} bytes)" for blob, mime, _, _ in covers]
            backend = "Mutagen + FFmpeg"
    else:
        raise UnsupportedFormat("Unsupported media format")
    return tags, dict(auditBackend=backend, limitedAudit=True, auditReason=reason)


def limitation(scope):
    reason = "ExifTool unavailable" if scope["auditReason"] == "tool_unavailable" else "Format not covered by ExifTool"
    return reason + ". Limited metadata inspection with " + scope["auditBackend"] + "."


def edit_image(dst):
    _, msg = run(
        [tool("exiftool"), "-config", "", "-@", "-"],
        (
            "\n".join(
                [
                    "-charset",
                    "filename=UTF8",
                    "-overwrite_original",
                    "-all=",
                    "-tagsfromfile",
                    "@",
                    "-ICC_Profile",
                    "-Orientation",
                    "-ColorSpace",
                    "-Rotation",
                    str(dst.resolve()),
                    "",
                ]
            )
        ).encode(),
    )
    if "Error:" in msg:
        raise ValueError(msg)


def matches_tag(requested, reported):
    """Match family-1 output (-G1:4) to a qualified write request.

    A CopyN instance suffix is never a substitute for the metadata family.
    EXIF and XMP also have family-1 subgroups in ExifTool output.
    """
    want, sep, name = requested.casefold().partition(":")
    parts = reported.casefold().split(":")
    if not sep or len(parts) < 2 or parts[-1] != name:
        return False
    group = parts[0]
    return (
        group == want
        or (want == "xmp" and group.startswith("xmp-"))
        or (want == "exif" and group in {"ifd0", "exififd", "gps", "interopifd"})
    )


def qualified_value(raw, tag):
    found = [v for key, v in raw.items() if matches_tag(tag, key)]
    if len(found) > 1:
        raise ValueError("Ambiguous metadata copies: " + tag)
    return found[0] if found else None


def assign(path, fields):
    args = ["-charset", "filename=UTF8", "-overwrite_original"]
    for k, val in fields.items():
        if not re.fullmatch(
            r"(?i)(EXIF|XMP(?:-[a-z0-9_-]+)?|IPTC|QuickTime|ItemList|PNG|UserData):[a-z0-9_-]+", k
        ):
            raise ValueError("Use a writable EXIF:, XMP:, IPTC:, PNG:, QuickTime: or ItemList: tag")
        if "\n" in val or "\r" in val:
            raise ValueError("Single-line metadata value required")
        args += ["-" + k + "=" + val]
    _, msg = run(
        [tool("exiftool"), "-config", "", "-@", "-"],
        ("\n".join(args + [str(path.resolve()), ""])).encode(),
    )
    if msg:
        raise ValueError(msg)


EXTRA = {
    "unsyncedlyrics": "lyrics",
    "unsynchronizedlyrics": "lyrics",
    "synchronizedlyrics": "syncedlyrics",
    "channelurl": "url",
    "artisturl": "woar",
    "authorurl": "woar",
    "podcasturl": "url",
    "contact": "url",
    "promotionurl": "url",
    "albumtitle": "album",
    "author": "artist",
    "contentdescription": "comment",
    "track": "tracknumber",
    "partofset": "discnumber",
    "date": "year",
}


def known_lame_header(value):
    # Some encoders put three status bytes immediately after the 9-byte
    # encoder ID. Never exempt free-form encoder tags, URLs or descriptions.
    return isinstance(value, str) and bool(
        re.fullmatch(r"LAME3\.(?:[0-9]{2}r?|[0-9]{3})(?:[\x00-\x1f\x7f][\x00-\x7f\ufffd]{0,2})?", value)
    )


def classified(alltags, allow, cover=False, *, verified_mp3_input=None, verified_aac_input=None):
    groups = {k: {} for k in ("review", "kept", "technical", "system", "calculated")}
    qualified = [x for x in allow if ":" in x and not x.startswith("x:")]
    allowed = {x.lower().replace("_", "").removeprefix("x:") for x in allow if x not in qualified}
    for tag, val in alltags.items():
        group = tag.split(":")[0].lower().replace("_", "")
        k = tag.split(":")[-1].lower().replace("_", "")
        key = re.sub(r"-(?:[a-z]{3}|[a-z]{2})$", "", k) if group.startswith("id3") else k
        field = EXTRA.get(key, key)
        which = "technical"
        if k in ("warning", "error"):
            which = "review"
        elif tag == "Structural:MetadataBytes":
            which = "technical"
        elif group in ("system", "exiftool"):
            which = "system"
        elif group == "composite":
            which = "calculated"
        elif k in ("copyrightflag", "samplegroupdescription"):
            which = "technical"
        elif group == "aac" and k == "encoder":
            # ExifTool extracts free text from the first ADTS fill element.
            # Only a plain, unchanged libavcodec version is a technical field.
            if not (tag == "AAC:Encoder" and verified_aac_input is not None
                    and verified_aac_input.get(tag) == val and isinstance(val, str)
                    and re.fullmatch(r"Lavc[0-9]{1,3}\.[0-9]{1,3}\.[0-9]{1,3}", val)):
                which = "review"
        elif group == "mpeg" and k == "encoder":
            if not (
                tag == "MPEG:Encoder"
                and verified_mp3_input is not None
                and verified_mp3_input.get(tag) == val
                and known_lame_header(val)
            ):
                which = "review"
        elif field in allowed or k in allowed or any(matches_tag(x, tag) for x in qualified):
            which = "kept"
        elif cover and (
            k.startswith(("picture", "coverart")) or k in ("metadatablockpicture", "wmpicture")
        ):
            which = "kept"
        elif group in ("mutagen", "ffmetadata", "pillow") or (group == "png" and tag[4:] in PNG_TEXT):
            which = "review"
        elif k.startswith("unknown") and k not in {
            "unknownedts",
            "unknownesds",
            "unknownavcc",
            "unknownhvcc",
            "unknownpasp",
            "unknownbtrt",
            "unknownurl",
            "unknowndref",
            "unknownchan",
            "unknowncolr",
            "unknownvpcC".lower(),
        }:
            which = "review"
        elif group in (
            "iccprofile",
            "iccheader",
            "iccview",
            "iccmeasurement",
            "gps",
            "exififd",
            "interopifd",
            "iptc",
            "photoshop",
            "makernotes",
            "userdata",
            "itemlist",
            "id3v1",
            "ape",
            "ifd1",
        ) or group.startswith(("xmp", "id3v2", "doc")):
            which = "review"
        elif group == "vorbis" and k not in (
            "vendor",
            "vorbisversion",
            "audiochannels",
            "samplerate",
            "nominalbitrate",
            "bitratemaximum",
            "bitrateminimum",
            "channelmode",
            "channels",
            "bitrate",
            "audiobitrate",
            "audiosamplerate",
            "blocksize0",
            "blocksize1",
            "bitratemax",
            "bitratemin",
        ):
            which = "review"
        elif k in (
            "creationdate",
            "createdate",
            "modifydate",
            "trackcreatedate",
            "trackmodifydate",
            "mediacreatedate",
            "mediamodifydate",
        ) and str(val).startswith("0000:"):
            pass
        elif re.search(
            "gps|location|latitude|longitude|serial|software|camera|owner|copyright|author|artist|lyric|description|comment|thumbnail|previewimage|make$|model$|date|title|album|^url|email|producer|director|encoder|creator|history|prompt|workflow|uuid|device|usercomment|keywords|publisher|identifier|rating|gimbal|face|telemetry|custom|xmp|metadata|lens|vendor$",
            k,
        ):
            if (
                not (
                    k == "handlerdescription"
                    and val in ["SoundHandler", "VideoHandler", "SubtitleHandler", "DataHandler", ""]
                )
                and k != "vendorid"
            ):
                which = "review"
        elif group in ("png", "ifd0") and k not in (
            "imagewidth",
            "imageheight",
            "bitdepth",
            "bitspersample",
            "compression",
            "filter",
            "interlace",
            "colortype",
            "photometricinterpretation",
            "stripoffsets",
            "rowsperstrip",
            "stripbytecounts",
            "planarconfiguration",
            "samplesperpixel",
            "extrasamples",
            "tilewidth",
            "tilelength",
            "tileoffsets",
            "tilebytecounts",
            "gamma",
            "palette",
            "transparency",
            "srgbRendering".lower(),
            "pixelsperunitx",
            "pixelsperunity",
            "pixelunits",
            "orientation",
            "animationframes",
            "animationplays",
        ):
            which = "review"
        if which == "review" and not str(val).strip() and not (group == "mpeg" and k == "encoder"):
            which = "technical"
        groups[which][tag] = val
    return groups
