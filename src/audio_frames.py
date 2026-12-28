"""Lossless boundaries for MPEG audio, ADTS and True Audio."""
import re
import struct
import tempfile
import zlib
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from common import copyrange, ctl

RAW = {".mp3", ".mp2", ".aac"}
_BLOCK = 128 * 1024

# Tables from the MPEG audio frame header. Skip data only beyond a complete
# stream. A truncated or non-standard frame is never silently dropped.
_BITRATES = {
    (True, 3): [0, 32, 64, 96, 128, 160, 192, 224, 256, 288, 320, 352, 384, 416, 448],
    (True, 2): [0, 32, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320, 384],
    (True, 1): [0, 32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320],
    (False, 3): [0, 32, 48, 56, 64, 80, 96, 112, 128, 144, 160, 176, 192, 224, 256],
    (False, 2): [0, 8, 16, 24, 32, 40, 48, 56, 64, 80, 96, 112, 128, 144, 160],
}


def frame_bytes(h, aac):
    if len(h) < 4 or h[0] != 255 or h[1] & 224 != 224:
        return 0
    if aac:
        if len(h) < 7 or h[1] & 246 != 240:
            return 0
        if ((h[2] >> 2) & 15) >= 13:
            return 0
        length = ((h[3] & 3) << 11) | (h[4] << 3) | (h[5] >> 5)
        header = 7 if h[1] & 1 else 9
        return length if length > header else 0
    ver = (h[1] >> 3) & 3
    layer = (h[1] >> 1) & 3
    rate = h[2] >> 4
    freq = (h[2] >> 2) & 3
    pad = (h[2] >> 1) & 1
    if ver == 1 or layer == 0 or rate in (0, 15) or freq == 3:
        return 0
    hz = [44100, 48000, 32000][freq] // {3: 1, 2: 2, 0: 4}[ver]
    kbps = _BITRATES[(ver == 3, layer if ver == 3 or layer == 3 else 2)][rate]
    if layer == 3:
        return (12000 * kbps // hz + pad) * 4
    return (72000 if layer == 1 and ver != 3 else 144000) * kbps // hz + pad


def _read(stream, offset, length):
    stream.seek(offset)
    return stream.read(length)


def _skip_zeros(stream, pos, end):
    """Bound allocation by the buffer size, not the length of the padding."""
    if pos >= end or _read(stream, pos, 1) != b"\0":
        return pos
    while pos < end:
        ctl.check()
        data = _read(stream, pos, min(end - pos, _BLOCK))
        if not data:
            raise ValueError("Incomplete audio frame")
        length = len(data) - len(data.lstrip(b"\0"))
        pos += length
        if length < len(data):
            break
    return pos


def _id3_end(stream, pos, end):
    header = _read(stream, pos, 10)
    if (len(header) != 10 or header[3] not in (2, 3, 4)
            or any(v & 128 for v in header[6:])):
        raise ValueError("Invalid ID3 length or version")
    stop = pos + 10 + sum(v << n for v, n in zip(header[6:], (21, 14, 7, 0)))
    if stop > end:
        raise ValueError("Invalid ID3 length")
    if header[3] == 4:
        # Some writers count the footer in the tag size or forget its flag.
        # The flag alone does not justify skipping ten bytes of actual audio.
        footer = b"3DI" + header[3:]
        if _read(stream, stop, 10) == footer:
            return stop + 10
        if header[5] & 16 and (stop < pos + 20 or _read(stream, stop - 10, 10) != footer):
            raise ValueError("Invalid ID3 footer")
    return stop


def _ape_end(stream, pos, end):
    header = _read(stream, pos, 32)
    if len(header) != 32:
        raise ValueError("Invalid APE header")
    version, size, items, flags = struct.unpack_from("<4I", header, 8)
    stop = pos + 32 + size
    if (version != 2000 or size < 32 or stop > end or items > (size - 32) // 11
            or flags != 0xA0000000):
        raise ValueError("Invalid APE header")
    footer = _read(stream, stop - 32, 32)
    if footer[:20] != header[:20] or footer[20:24] != b"\0\0\0\x80":
        raise ValueError("Invalid APE footer")
    return stop


@dataclass(frozen=True)
class Prefix:
    start: int
    padding: int
    id3: tuple
    ape: tuple


def _prefix(stream, end):
    pos = padding = 0
    tags = []
    ape = ()
    while pos < end:
        start = _skip_zeros(stream, pos, end)
        padding += start - pos
        pos = start
        marker = _read(stream, pos, 8)
        if marker.startswith(b"ID3"):
            if len(tags) >= 64:
                raise ValueError("Too many ID3 tags")
            pos = _id3_end(stream, start, end)
            tags.append((start, pos - start))
        elif marker == b"APETAGEX":
            if ape:
                raise ValueError("Multiple leading APE headers")
            pos = _ape_end(stream, start, end)
            ape = (start, pos - start)
        else:
            break
    return Prefix(pos, padding, tuple(tags), ape)


def _check_start(stream, prefix, end, aac):
    # Require two complete, compatible frames following unusual prefixes.
    # Bitrate, CRC presence and the MPEG padding bit can change on each frame.
    pos = prefix.start
    signature = None
    for _ in range(2):
        header = _read(stream, pos, 7)
        size = frame_bytes(header, aac)
        if size < 7 or pos + size > end:
            if prefix.padding:
                raise ValueError("Unrecognized audio after ID3 padding. Original retained.")
            raise ValueError("Unrecognized audio frame or trailer. Original retained.")
        key = (header[1] & 0xFE, header[2] & (0xFC if aac else 0x0C))
        if signature is not None and key != signature:
            raise ValueError("Inconsistent audio frames after padding. Original retained.")
        signature = key
        pos += size


def adts_sample(path):
    """Provide complete ADTS frames for a format probe independent of ID3."""
    end = path.stat().st_size
    with path.open("rb") as stream:
        prefix = _prefix(stream, end)
        if not prefix.id3:
            return b""
        _check_start(stream, prefix, end, True)
        pos = prefix.start
        # A 13-bit ADTS size bounds this sample to less than 32 KiB.
        for _ in range(4):
            size = frame_bytes(_read(stream, pos, 7), True)
            if not size or pos + size > end:
                break
            pos += size
        return _read(stream, prefix.start, pos - prefix.start)


@contextmanager
def inspection_path(path):
    """Give external readers a contiguous view only for unusual prefixes.

    Preserve tags and the entire suffix, including any unknown trailer. Never
    substitute this temporary view for the source when copying or hashing audio.
    """
    ext = path.suffix.lower()
    if ext not in RAW and ext != ".tta":
        yield path
        return
    end = path.stat().st_size
    with path.open("rb") as stream:
        prefix = _prefix(stream, end)
        if not prefix.padding and not prefix.ape:
            yield path
            return
        if ext == ".tta":
            frame_range(path)
        else:
            _check_start(stream, prefix, end, ext == ".aac")
        with tempfile.TemporaryDirectory(dir=ctl.base, prefix="inspect-") as directory:
            view = Path(directory) / ("input" + path.suffix)
            with view.open("xb") as target:
                for pos, length in prefix.id3:
                    stream.seek(pos)
                    copyrange(stream, target, length)
                stream.seek(prefix.start)
                copyrange(stream, target, end - prefix.start)
                if prefix.ape:
                    stream.seek(prefix.ape[0])
                    copyrange(stream, target, prefix.ape[1])
            yield view


def _trailer_start(stream, minimum, end):
    """Walk known metadata back from EOF without entering any complete frame."""
    while end - minimum >= 9:
        ctl.check()
        tail = _read(stream, max(minimum, end - 128), min(128, end - minimum))
        if tail[-32:-24] == b"APETAGEX":
            length = int.from_bytes(tail[-20:-16], "little")
            if not 32 <= length <= end - minimum:
                raise ValueError("Invalid APE footer length")
            start = end - length
            if start - minimum >= 32 and _read(stream, start - 32, 8) == b"APETAGEX":
                if _ape_end(stream, start - 32, end) != end:
                    raise ValueError("Invalid APE footer")
                start -= 32
            end = start
        elif len(tail) == 128 and tail.startswith(b"TAG"):
            end -= 128
            if end - minimum >= 227 and _read(stream, end - 227, 4) == b"TAG+":
                end -= 227
        elif tail[-10:-6] == b"3DI\x04":
            start = _appended_id3(stream, end)
            if start is None or start < minimum:
                raise ValueError("Invalid ID3 footer")
            end = start
        elif tail.endswith(b"LYRICS200") and tail[-15:-9].isdigit():
            start = end - int(tail[-15:-9]) - 15
            if start < minimum or _read(stream, start, 11) != b"LYRICSBEGIN":
                raise ValueError("Invalid Lyrics3 trailer")
            end = start
        elif tail.endswith(b"LYRICSEND"):
            start = max(minimum, end - 5200)
            index = _read(stream, start, end - start).rfind(b"LYRICSBEGIN")
            if index < 0:
                raise ValueError("Invalid Lyrics3 trailer")
            end = start + index
        else:
            break
    return end


def _check_tail(stream, pos, end, count):
    end = _trailer_start(stream, pos, end)
    pos = _skip_zeros(stream, pos, end)
    if pos == end:
        return
    # A textual trailer may be private metadata. Never silently truncate a
    # second stream, an incomplete sync word, or opaque binary data.
    if count < 2 or _read(stream, pos, 1) == b"\xff":
        raise ValueError(f"Unrecognized audio frame or trailer at byte {pos}. Original retained.")
    while pos < end:
        ctl.check()
        chunk = _read(stream, pos, min(_BLOCK, end - pos))
        if not chunk or re.search(rb"[\x01-\x08\x0b\x0c\x0e-\x1f\xff]", chunk):
            raise ValueError(f"Ambiguous data between frames at byte {pos}. Original retained.")
        pos += len(chunk)


def _check_crc(stream, length, label):
    """Read a TTA payload and its little-endian CRC without buffering the frame."""
    crc = 0
    while length:
        ctl.check()
        block = stream.read(min(length, _BLOCK))
        if not block:
            raise ValueError("Truncated True Audio " + label)
        crc = zlib.crc32(block, crc)
        length -= len(block)
    if stream.read(4) != struct.pack("<I", crc):
        raise ValueError("Invalid True Audio CRC in " + label)


def _tta_range(path, report):
    """Use the TTA1 seek table as the boundary, never a tag-like match in sound.

    An audit also checks every frame CRC. Range-only callers (copying, hashing
    and locating tags) validate the header and seek table without re-reading
    the entire payload.
    """
    end = path.stat().st_size
    with path.open("rb") as stream, path.open("rb") as table:
        prefix = _prefix(stream, end)
        start = prefix.start
        header = _read(stream, start, 22)
        if len(header) != 22 or not header.startswith(b"TTA1"):
            raise ValueError("Invalid True Audio header")
        fmt, channels, bits, rate, samples, crc = struct.unpack_from("<HHHIII", header, 4)
        if crc != zlib.crc32(header[:18]):
            raise ValueError("Invalid True Audio CRC in header")
        if fmt != 1 or not channels or not 1 <= bits <= 24 or not rate or not samples:
            raise ValueError("Unsupported or invalid True Audio parameters")
        frame_samples = rate * 256 // 245
        count = (samples + frame_samples - 1) // frame_samples
        pos = start + 22 + 4 * count + 4
        if pos + 5 * count > end:
            raise ValueError("Truncated True Audio seek table or frames")
        _check_crc(stream, 4 * count, "seek table")
        table.seek(start + 22)
        for i in range(count):
            if i % 1024 == 0:
                ctl.check()
            size = int.from_bytes(table.read(4), "little")
            if size <= 4 or pos + size > end:
                raise ValueError(f"Invalid True Audio frame length at byte {pos}")
            if report is not None:
                _check_crc(stream, size - 4, f"frame {i + 1}")
            pos += size
        tail = _trailer_start(stream, pos, end)
        if _skip_zeros(stream, pos, tail) != tail:
            raise ValueError(f"Unrecognized True Audio trailer at byte {pos}. Original retained.")
    if report is not None:
        report.update(frameCount=count, audioBytes=pos - start, sampleRate=rate,
                      channels=channels, bitsPerSample=bits, sampleCount=samples,
                      leadingPaddingBytes=prefix.padding, trailingBytes=end - pos,
                      leadingID3Count=len(prefix.id3), leadingAPE=bool(prefix.ape))
    return start, pos - start


def frame_range(path, *, report=None, validate_codec=False):
    """Identify a single continuous stream by stepping every frame to its end."""
    ext = path.suffix.lower()
    if ext == ".tta":
        return _tta_range(path, report)
    end = path.stat().st_size
    aac = ext == ".aac"
    signature = None
    with path.open("rb", buffering=_BLOCK) as stream:
        prefix = _prefix(stream, end)
        if prefix.padding or prefix.ape:
            _check_start(stream, prefix, end, aac)
        pos = prefix.start
        count = 0
        while pos < end:
            if not count % 1024:
                ctl.check()
            header = _read(stream, pos, 7)
            size = frame_bytes(header, aac)
            if size < 7:
                if not count:
                    raise ValueError(f"Unrecognized audio frame or trailer at byte {pos}. Original retained.")
                _check_tail(stream, pos, end, count)
                break
            if pos + size > end:
                raise ValueError(f"Incomplete audio frame at byte {pos}. Original retained.")
            if validate_codec or ext == ".mp2":
                # Bitrate, padding and protection may change independently.
                key = (header[1] & 0xFE, header[2] & (0xFC if aac else 0x0C))
                if not aac and header[1] & 6 != (4 if ext == ".mp2" else 2):
                    raise ValueError(f"Unexpected MPEG layer at byte {pos}. Original retained.")
                if signature is not None and key != signature:
                    raise ValueError(f"Audio format changed at byte {pos}. Original retained.")
                signature = key
            pos += size
            count += 1
        if not count:
            raise ValueError("Missing audio")
    if report is not None:
        report.update(frameCount=count, audioBytes=pos - prefix.start,
                      leadingPaddingBytes=prefix.padding, trailingBytes=end - pos,
                      leadingID3Count=len(prefix.id3), leadingAPE=bool(prefix.ape))
    return prefix.start, pos - prefix.start



def _appended_id3(stream, end):
    footer = _read(stream, end - 10, 10) if end >= 20 else b""
    if not footer.startswith(b"3DI\x04") or not footer[5] & 16:
        return None
    size = sum(v << n for v, n in zip(footer[6:], (21, 14, 7, 0)))
    pos = end - 20 - size
    if pos >= 0 and _read(stream, pos, 10) == b"ID3" + footer[3:]:
        if _id3_end(stream, pos, end) == end:
            return pos
    return None


def ape_location(path):
    """Return a leading APE span, (0, 0) for in-frame magic, or None for normal lookup."""
    end = path.stat().st_size
    with path.open("rb") as stream:
        marker = stream.read(8)
        front = _prefix(stream, end).ape if marker.startswith((b"ID3", b"\0", b"APETAGEX")) else ()
        if end < 32:
            return None
        if _read(stream, end - 32, 8) == b"APETAGEX":
            if sum(frame_range(path)) > end - 32:
                return front or (0, 0)
            if front:
                raise ValueError("Multiple APE tags. Original retained.")
    return front or None


def tag_offsets(path, legacy=True):
    """Locate tag blocks. An apparent TAG inside a complete frame is payload."""
    end = path.stat().st_size
    with path.open("rb") as stream:
        prefix = _prefix(stream, end)
        offsets = [pos for pos, _ in prefix.id3]
        tail = _read(stream, max(0, end - 128), 128)
        has_v1 = legacy and len(tail) == 128 and tail[:3] == b"TAG" and tail[-32:-24] != b"APETAGEX"
        appended = _appended_id3(stream, end - (128 if has_v1 else 0))
        if has_v1 or appended is not None:
            try:
                audio_end = sum(frame_range(path))
            except ValueError:
                # The editor may still inspect leading tags on a broken stream.
                return offsets, False
            has_v1 = has_v1 and end - 128 >= audio_end
            if appended is not None and appended >= audio_end:
                offsets.append(appended)
    return offsets, has_v1

