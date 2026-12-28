import hashlib
import re
import tempfile
from pathlib import Path

from common import ctl, ff, run, tool
from music import streamid


def probe(path):
    _, s = run(
        [
            tool("ffmpeg"),
            "-v",
            "info",
            "-hide_banner",
            "-nostdin",
            "-protocol_whitelist",
            "file,pipe",
            "-i",
            path,
        ],
        ok=(0, 1, 183, 255, 4294967274, 234, 4294967295, 4294967219),
    )
    streams = [
        (int(i), kind, codec, "attached pic" in rest)
        for i, kind, codec, rest in re.findall(
            r"Stream #0:(\d+)[^\n]*?: (Video|Audio|Subtitle|Data|Attachment): ([a-zA-Z0-9_]+)(.*)", s
        )
    ]
    if not streams:
        raise ValueError("Could not read media streams. " + s[-180:])
    tm = re.search(r"Duration: (\d+):(\d+):([\d.]+)", s)
    duration = int(tm[1]) * 3600 + int(tm[2]) * 60 + float(tm[3]) if tm else 0
    return streams, duration


def metadata_pairs(raw):
    """Keep FFmetadata escapes, embedded newlines and repeated values intact."""
    pending = []
    section = "Container"
    for line in raw.decode("utf8", "replace").split("\n"):
        if (len(line) - len(line.rstrip("\\"))) % 2:
            pending.append(line[:-1])
            continue
        if pending:
            line = "\n".join([*pending, line])
            pending.clear()
        if line.startswith("[") and line.endswith("]"):
            section = line[1:-1]
            continue
        if not line or line.startswith((";", "#")):
            continue
        # The first unescaped '=' separates a possibly escaped key from its value.
        pair = re.fullmatch(r"((?:\\.|[^=\\])+)=(.*)", line, re.S)
        if pair:
            key, value = (re.sub(r"\\(.)", r"\1", part, flags=re.S) for part in pair.groups())
            if section == "CHAPTER" and key in ("TIMEBASE", "START", "END"):
                continue
            yield "FFmetadata:" + section + ":" + key, value


def inspect_streams(path, kind):
    """Best-effort container, chapter and stream inspection using the local FFmpeg."""
    streams, duration = probe(path)
    media = "Audio" if kind == "music" else "Video"
    names = [codec for _, typ, codec, cover in streams if typ == media and not cover]
    ext = path.suffix.lower()
    if not names or (ext in (".mp2", ".tta") and names[0] != ext[1:]):
        raise ValueError("File extension and media stream differ")
    tags = {"File:FileType": names[0].upper() if kind == "music" else ext[1:].upper(),
            "FFmpeg:Duration": duration, "FFmpeg:Streams": [f"{s[1]} / {s[2]}" for s in streams]}
    try:
        raw = ff(["-i", path, "-map", "0", "-c", "copy", "-fflags", "+bitexact",
                  "-f", "ffmetadata", "-"], seconds=60)
    except ValueError as exc:
        # A readable stream can lack parameters required by the metadata muxer.
        if "sample rate not set" not in str(exc):
            raise
        tags["FFmpeg:Warning"] = "Could not read all stream metadata"
        return tags
    for key, value in metadata_pairs(raw):
        tags.setdefault(key, []).append(value)
    return tags


# Remove only a self-contained encoder SEI from a length-prefixed AVC/HEVC
# stream. The filler payload has the same byte count, so sample offsets remain unchanged.
# Leave combined SEI (captions, HDR etc.) and unsupported layouts untouched.
SEI_NAMES = {
    b"x264 - core": (bytes.fromhex("dc45e9bde6d948b7962cd820d923eeef"), b"\x06"),
    b"x265 (build": (bytes.fromhex("2ca2de09b51747dbbb55a4fe7fc2fc4e"), b"\x4e\x01"),
}


def scrub_settings(dst, allow):
    changed = 0
    unhandled = False
    with dst.open("r+b") as f:
        end = dst.stat().st_size
        for offset in range(0, end, 2**20):
            ctl.check()
            base = max(0, offset - 512)
            f.seek(base)
            data = f.read((2**20) + 68000)
            for label, (uid, head) in SEI_NAMES.items():
                at = data.find(label, offset - base)
                while 0 <= at < offset - base + (2**20):
                    pos = at - 16
                    size = 0
                    if allow and pos >= 8 and data[pos:at] == uid:
                        length = data[pos - 1]
                        start = pos - 1
                        while start > 0 and data[start - 1] == 255 and pos - start < 260:
                            start -= 1
                            length += 255
                        prefix = start - 1 - len(head)
                        stop = pos + length + 1
                        payload = data[at : stop - 1]
                        sample = (
                            prefix >= 4
                            and int.from_bytes(data[prefix - 4 : prefix], "big") == stop - prefix
                        )
                        config = (
                            prefix >= 5
                            and head == b"\x4e\x01"
                            and data[prefix - 5 : prefix - 2] in (b"\x27\0\1", b"\xa7\0\1")
                            and int.from_bytes(data[prefix - 2 : prefix], "big") == stop - prefix
                        )
                        if (
                            (sample or config)
                            and data[prefix:start] == head + b"\x05"
                            and data[stop - 1 : stop] == b"\x80"
                            and payload.startswith(label)
                            and all(32 <= c < 127 for c in payload.rstrip(b"\x00"))
                        ):
                            size = stop - prefix
                            # SEI filler_payload (payload type 3). Keep the NAL
                            # header, length encoding and rbsp_trailing_bits.
                            f.seek(base + start - 1)
                            f.write(b"\x03")
                            f.seek(base + pos)
                            f.write(b"\xff" * length)
                            changed += 1
                    if not size:
                        unhandled = True
                    at = data.find(label, at + len(label))
    return changed, unhandled


def content_hash(path, vid):
    args = []
    for i, (_, _, codec, _) in enumerate(vid):
        units = {"h264": "6|12", "hevc": "38|39|40"}.get(codec)
        if units:
            args += ["-bsf:v:" + str(i), "filter_units=remove_types=" + units]
    data = ff(
        ["-i", path, "-map", "0:V", "-c", "copy", *args, "-f", "streamhash", "-hash", "sha256", "-"],
        seconds=86400,
    ).strip()
    if not data or hashlib.sha256().hexdigest().encode() in data:
        raise ValueError("No video data")
    return data


def attachment_args(streams):
    """Matroska requires a MIME type and filename even after tag removal."""
    args = []
    mime_types = {
        "ttf": ("ttf", "application/x-truetype-font"),
        "otf": ("otf", "application/vnd.ms-opentype"),
    }
    files = [s for s in streams if s[1] == "Attachment"]
    for i, (_, _, codec, _) in enumerate(files):
        ext, mime = mime_types.get(codec, ("bin", "application/octet-stream"))
        flag = f"-metadata:s:t:{i}"
        args += [flag, f"filename=attachment-{i + 1}.{ext}", flag, "mimetype=" + mime]
    return args


def clean(src, dst, cfg, *, container_text=None):
    streams, seconds = probe(src)
    vid = [s for s in streams if s[1] == "Video" and not s[3]]
    audio = [s for s in streams if s[1] == "Audio"]
    if not vid:
        raise ValueError("No video track")
    x = src.suffix.lower()
    args = ["-y", "-i", src, "-map", "0:V", "-map", "0:a?"]
    if cfg["subtitles"]:
        args += ["-map", "0:s?"]
    if cfg["attachments"]:
        args += ["-map", "0:t?"]
    args += [
        "-map_metadata",
        "-1",
        "-map_metadata:s",
        "-1",
        "-map_chapters",
        "0" if cfg["chapters"] else "-1",
        "-fflags",
        "+bitexact",
        "-c",
        "copy",
    ]
    if container_text:
        for field, value in container_text.items():
            args += ["-metadata", field.split(":")[1].lower() + "=" + value]
    if x in (".mp4", ".mov", ".m4v", ".3gp"):
        args += ["-write_tmcd", "0"]
    if x == ".m4v":
        args += ["-f", "mp4"]
    if cfg["attachments"] and x in (".mkv", ".webm"):
        args += attachment_args(streams)
    eligible = x in (".mkv", ".mp4", ".mov", ".m4v", ".3gp") and any(
        s[2] in ("h264", "hevc") for s in vid
    )
    allow = eligible and cfg.get("scrubEncoder", True) and not (cfg["videoSEI"] or cfg.get("raster"))
    if allow and x == ".mkv":
        args += ["-write_crc32", "0"]
    notes = []
    if cfg.get("raster"):
        enc = "libvpx-vp9" if x == ".webm" else "mpeg4" if x == ".avi" else "libx264"
        args += ["-c:v", enc, "-pix_fmt", "yuv420p", "-threads:v", "2", "-vf", "sidedata=mode=delete"]
        args += (
            ["-q:v", "2"]
            if enc == "mpeg4"
            else (
                ["-crf", "20", "-b:v", "0"]
                if enc == "libvpx-vp9"
                else ["-crf", "16", "-preset", "fast", "-bsf:v", "filter_units=remove_types=6"]
            )
        )
        notes.append("Video re-encoded by request. Check HDR, color and captions.")
    elif cfg["videoSEI"]:
        for i, (_, _, codec, _) in enumerate(vid):
            units = {"h264": "6", "hevc": "39|40"}.get(codec)
            if units:
                args += ["-bsf:v:" + str(i), "filter_units=remove_types=" + units]
        notes.append("SEI filter requested. Check HDR and embedded captions.")
    if cfg["attachments"] or cfg["chapters"]:
        notes.append("Attachments or chapters allowed")
    ctl.tick("copy", 0.25)
    with tempfile.TemporaryDirectory(dir=ctl.base) as d:
        cp = Path(d) / "state"

        def step():
            if cp.exists() and seconds:
                try:
                    v = re.findall(r"out_time_us=(\d+)", cp.read_text()[-2048:])
                except OSError:
                    return
                if v:
                    ctl.tick("copy", 0.25 + min(0.41, 0.41 * int(v[-1]) / 1e6 / seconds))

        ff([*args, "-progress", cp, dst], seconds=86400, progress=step)
    ctl.tick("verify", 0.69)
    changed = 0
    if eligible:
        changed, remains = scrub_settings(dst, allow)
        if remains:
            notes.append("Embedded video encoder information. Check SEI options.")
    after, dur = probe(dst)
    count = lambda ss, k: sum(1 for s in ss if s[1] == k and not s[3])
    if any(
        count(streams, k) != count(after, k)
        for k in (["Audio", "Video", "Subtitle"] if cfg["subtitles"] else ["Video", "Audio"])
    ):
        raise ValueError("Stream count mismatch")
    if cfg["attachments"] and count(streams, "Attachment") != count(after, "Attachment"):
        raise ValueError("Attachment count mismatch")
    if seconds and abs(seconds - dur) > max(0.25, seconds * 0.002):
        raise ValueError("Duration mismatch")
    if audio and streamid(src, "a") != streamid(dst, "a"):
        raise ValueError("Audio stream mismatch")
    if not cfg.get("raster"):
        if changed or cfg["videoSEI"]:
            if content_hash(src, vid) != content_hash(dst, vid):
                raise ValueError("Coded video mismatch")
        elif streamid(src, "V") != streamid(dst, "V"):
            raise ValueError("Video packet mismatch")
    if cfg.get("verifyFrames"):

        def frames(p):
            return ff(
                [
                    "-i",
                    p,
                    "-map",
                    "0:V",
                    "-c:v",
                    "rawvideo",
                    "-f",
                    "streamhash",
                    "-hash",
                    "sha256",
                    "-",
                ],
                seconds=86400,
            )

        if frames(src) != frames(dst):
            raise ValueError("Video pixel mismatch")
    return (
        "video re-encoded"
        if cfg.get("raster")
        else "video SEI edited"
        if cfg["videoSEI"]
        else "encoder SEI removed, coded picture data identical"
        if changed
        else "audio/video packets identical"
    ), notes
