"""Independent audio checks for formats without a reliable ExifTool reader.

Confirm the codec separately from the outer tags. Account for every byte
outside the stream, including padding, unparsed fields and duplicate tags.
This verifies the stream envelope, not arbitrary data encoded inside sound.
"""
from pathlib import Path

from mutagen.apev2 import APEBinaryValue, APENoHeaderError

import music
from audio_frames import frame_range, inspection_path
from video import probe


def _tags(path, result):
    values, _, notes = music.read(path, auxiliary=False)
    for name, entries in values.items():
        result.setdefault("Mutagen:" + name.removeprefix("x:"), []).extend(entries)
    if notes:
        result["Mutagen:Warning"] = notes
    pictures = music.read_covers(path, strict=True)
    if pictures:
        result["Mutagen:Picture"] = [
            f"{mime} ({len(blob)} bytes), type {kind}" + (f", {desc}" if desc else "")
            for blob, mime, kind, desc in pictures
        ]

    # The editor deliberately skips opaque and non-text frames. Include them
    # in the audit without exposing byte strings or retaining picture payloads.
    for block in music._id3_blocks(path, legacy=False):
        for frame in block.values():
            if frame.FrameID == "APIC" or hasattr(frame, "text") or hasattr(frame, "url"):
                continue
            size = len(getattr(frame, "data", b""))
            summary = f"Binary data ({size} bytes)" if size else "Non-text frame"
            result.setdefault("Mutagen:" + frame.FrameID, []).append(summary)
    try:
        ape = music._ape_tags(path)
    except APENoHeaderError:
        return
    for name, value in ape.items():
        if isinstance(value, APEBinaryValue) and not name.lower().startswith("cover art"):
            result["Mutagen:APE:" + name] = f"Binary data ({len(bytes(value))} bytes)"
        elif not isinstance(value, APEBinaryValue):
            fields = str(value).split("\0")
            if fields != values.get(name.lower()):
                result["Mutagen:APE:" + name] = fields


def inspect(path):
    """Return None for other containers. Reject a damaged supported stream."""
    path = Path(path)
    ext = path.suffix.lower()
    if ext not in music.ID3_APE:
        return None

    report = {}
    start, length = frame_range(path, report=report, validate_codec=True)
    with inspection_path(path) as readable:
        streams, duration = probe(readable)
    audio = [codec for _, kind, codec, cover in streams if kind == "Audio" and not cover]
    if audio != [ext[1:]]:
        raise ValueError("File extension and media stream differ")
    result = {
        "File:FileType": ext[1:].upper(),
        "File:FrameCount": report["frameCount"],
        "File:AudioBytes": length,
        "File:AudioStart": start,
        "File:TrailingBytes": report["trailingBytes"],
        "Structural:MetadataBytes": start + report["trailingBytes"],
        "FFmpeg:Duration": duration,
    }
    if ext == ".tta":
        result.update({
            "File:SampleRate": report["sampleRate"], "File:Channels": report["channels"],
            "File:BitsPerSample": report["bitsPerSample"], "File:Samples": report["sampleCount"],
            "File:CRC32": "Header, seek table and all frames verified",
        })
    if result["Structural:MetadataBytes"]:
        _tags(path, result)
    return result
