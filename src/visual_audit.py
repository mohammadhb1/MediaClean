"""Fallback inspection of visual metadata boundaries, independent of the writer.

Only qualify layouts we can walk to the end. Opaque ancillary blocks are
reported even when Pillow does not expose a corresponding tag. The pixel or
packet comparison performed by the writer remains a separate requirement.
For MP4 this covers a single contiguous media area with ordinary AVC and
optional AAC tracks. It does not detect steganography in coded media.
"""

import re
import struct
import zlib
from pathlib import Path

from common import ctl


class _Unsupported(Exception):
    """A layout outside this reader's coverage. Let the caller use limited inspection."""


def _read(stream, size):
    data = stream.read(size)
    if len(data) != size:
        raise ValueError("Truncated media block")
    return data


def _require(ok, name):
    if not ok:
        raise ValueError(f"Invalid {name} structure")


def _flag(tags, name, size):
    # Aggregate repeated blocks without copying arbitrary binary metadata into the report.
    key = "Pillow:Block:" + name
    if len(tags) >= 128 and key not in tags:
        key = "Pillow:Block:Other"
    tags[key] = tags.get(key, 0) + max(size, 1)


def _png(stream, end, tags):
    from pictures import HDR_PNG

    _require(_read(stream, 8) == b"\x89PNG\r\n\x1a\n", "PNG")
    lengths = {b"IHDR": 13, b"IEND": 0, b"gAMA": 4, b"cHRM": 32, b"sRGB": 1,
               b"acTL": 8, b"fcTL": 26, **HDR_PNG}
    seen = set()
    frames = declared = sequence = 0
    color = palette = None
    previous = None
    while True:
        ctl.check()
        size, chunk = struct.unpack(">I4s", _read(stream, 8))
        _require(size <= 0x7fffffff and stream.tell() + size + 4 <= end
                 and re.fullmatch(rb"[A-Za-z]{2}[A-Z][A-Za-z]", chunk), "PNG chunk")
        _require(seen or chunk == b"IHDR", "PNG header")
        if chunk in lengths:
            _require(size == lengths[chunk] and (chunk == b"fcTL" or chunk not in seen), "PNG chunk")
        # Check CRC including compressed data without allocating a chunk-sized buffer.
        head = _read(stream, min(26, size))
        crc = zlib.crc32(head, zlib.crc32(chunk))
        remaining = size - len(head)
        while remaining:
            ctl.check()
            part = _read(stream, min(1024 * 1024, remaining))
            crc = zlib.crc32(part, crc)
            remaining -= len(part)
        _require(crc == int.from_bytes(_read(stream, 4), "big"), "PNG checksum")
        if chunk == b"IHDR":
            color = head[9]
        elif chunk == b"PLTE":
            _require(palette is None and b"IDAT" not in seen and 0 < size <= 768 and not size % 3, "PNG palette")
            palette = size // 3
        elif chunk == b"tRNS":
            valid = (color == 3 and palette and 0 < size <= palette) or {0: 2, 2: 6}.get(color) == size
            _require(valid and chunk not in seen and b"IDAT" not in seen, "PNG transparency")
        elif chunk == b"IDAT":
            _require(b"IDAT" not in seen or previous == chunk, "PNG data")
        elif chunk == b"acTL":
            declared = int.from_bytes(head[:4], "big")
            _require(declared and b"IDAT" not in seen, "APNG header")
        elif chunk in (b"fcTL", b"fdAT"):
            _require(declared and size >= 4 and int.from_bytes(head[:4], "big") == sequence, "APNG sequence")
            sequence += 1
            if chunk == b"fcTL":
                frames += 1
            else:
                _require(frames and b"IDAT" in seen, "APNG frame")
        elif chunk == b"IEND":
            _require(b"IDAT" in seen and frames == declared, "PNG end")
            return
        elif chunk not in lengths:
            if not chunk[0] & 0x20:
                raise _Unsupported
            _flag(tags, chunk.decode("ascii"), size)
        if chunk in lengths or chunk in (b"PLTE", b"tRNS", b"IDAT"):
            seen.add(chunk)
        previous = chunk


# Entropy data can contain escaped FF bytes and restart markers, including at
# read boundaries. Continue past every scan in progressive JPEGs.
_NEXT_MARKER = re.compile(rb"\xff[^\x00\xd0-\xd7\xff]")


def _skip_scan(stream):
    while True:
        ctl.check()
        data = stream.read(256 * 1024)
        marker = _NEXT_MARKER.search(data)
        if marker:
            stream.seek(marker.start() - len(data), 1)
            return
        _require(len(data) > 1, "JPEG scan")
        if data.endswith(b"\xff"):
            stream.seek(-1, 1)


def _jpeg(stream, end, tags):
    _require(_read(stream, 2) == b"\xff\xd8", "JPEG")
    frame = scan = False
    while True:
        ctl.check()
        _require(_read(stream, 1) == b"\xff", "JPEG marker")
        marker = _read(stream, 1)[0]
        while marker == 255:
            marker = _read(stream, 1)[0]
        if marker == 0xD9:
            _require(frame and scan, "JPEG end")
            return
        _require(marker not in (0, 0xD8) and not 0xD0 <= marker <= 0xD7, "JPEG marker")
        if marker == 1:
            raise _Unsupported
        size = int.from_bytes(_read(stream, 2), "big") - 2
        _require(size >= 0 and stream.tell() + size <= end, "JPEG segment")
        payload = _read(stream, size)
        if marker in (0xC0, 0xC1, 0xC2):
            _require(not frame and size >= 9 and size == 6 + 3 * payload[5], "JPEG frame")
            frame = True
        elif marker == 0xDA:
            _require(frame and size >= 6 and size == 4 + 2 * payload[0], "JPEG scan header")
            _skip_scan(stream)
            scan = True
        elif 0xE0 <= marker <= 0xEF:
            if marker == 0xEE and size == 12 and payload.startswith(b"Adobe"):
                continue
            if marker == 0xE0 and size == 14 and payload.startswith(b"JFIF\0") and payload.endswith(b"\0\0"):
                continue
            _flag(tags, f"APP{marker - 0xE0}", size)
        elif marker == 0xFE:
            _flag(tags, "Comment", size)
        elif marker not in (0xC4, 0xDB, 0xDD):
            raise _Unsupported


def _webp_chunks(stream, end, tags, nested=False):
    images = frames = 0
    animation = False
    while stream.tell() < end:
        ctl.check()
        chunk, size = struct.unpack("<4sI", _read(stream, 8))
        stop = stream.tell() + size
        _require(stop + size % 2 <= end, "WebP chunk")
        if chunk in (b"VP8 ", b"VP8L"):
            _require(size and images == 0, "WebP image")
            images += 1
        elif chunk == b"ALPH":
            _require(size and not images, "WebP alpha")
        elif not nested and chunk == b"VP8X":
            _require(size == 10 and stream.tell() == 20, "WebP extended header")
        elif not nested and chunk == b"ANIM":
            _require(size == 6 and not animation, "WebP animation")
            animation = True
        elif not nested and chunk == b"ANMF":
            _require(animation and size > 16, "WebP frame")
            _read(stream, 16)
            _webp_chunks(stream, stop, tags, nested=True)
            frames += 1
        else:
            label = chunk.decode("ascii") if chunk.isalpha() else "Unknown"
            _flag(tags, label, size)
        stream.seek(stop)
        if size % 2 and _read(stream, 1) != b"\0":
            _flag(tags, "Padding", 1)
    _require((frames > 0 and not images) if animation else images == 1, "WebP frame count")


def _webp(stream, end, tags):
    riff, size, webp = struct.unpack("<4sI4s", _read(stream, 12))
    _require(riff == b"RIFF" and webp == b"WEBP" and 4 <= size <= end - 8, "WebP")
    _webp_chunks(stream, size + 8, tags)


def _gif_palette(stream, packed):
    if packed & 0x80:
        _read(stream, 6 << (packed & 7))


def _gif(stream, end, tags):
    header = _read(stream, 13)
    _require(header[:6] in (b"GIF87a", b"GIF89a"), "GIF")
    _gif_palette(stream, header[10])
    frames = 0
    while True:
        ctl.check()
        marker = _read(stream, 1)
        if marker == b"\x3b":
            _require(frames, "GIF trailer")
            return
        if marker == b"\x2c":
            _gif_palette(stream, _read(stream, 9)[8])
            _require(2 <= _read(stream, 1)[0] <= 8, "GIF compression")
            label = None
            frames += 1
        elif marker == b"\x21":
            label = _read(stream, 1)[0]
        else:
            raise ValueError("Invalid GIF block")
        start = stream.tell()
        blocks = []
        count = 0
        while (length := _read(stream, 1)[0]):
            block = _read(stream, length)
            if count < 2:
                blocks.append(block)
            count += 1
            if count % 4096 == 0:
                ctl.check()
        if label is None:
            _require(count, "GIF frame")
        elif label == 0xF9:
            _require(count == 1 and len(blocks[0]) == 4, "GIF graphic control")
        elif (label == 0xFF and count == 2 and blocks[0] in (b"NETSCAPE2.0", b"ANIMEXTS1.0")
              and len(blocks[1]) == 3 and blocks[1][0] == 1):
            continue
        else:
            _flag(tags, f"GIF-{label:02X}", stream.tell() - start)


def _bmp(stream, end, tags):
    magic, size, reserved, offset = struct.unpack("<2sIII", _read(stream, 14))
    _require(magic == b"BM" and offset <= size <= end, "BMP")
    if int.from_bytes(_read(stream, 4), "little") != 40:
        raise _Unsupported
    width, height, planes, bits, compression, length, _, _, colors, _ = struct.unpack(
        "<iiHHIIiiII", _read(stream, 36))
    if compression or bits not in (1, 4, 8, 16, 24, 32):
        raise _Unsupported
    _require(planes == 1 and width > 0 and height, "BMP dimensions")
    palette = (colors or 1 << bits) if bits <= 8 else 0
    _require(palette <= 256 and offset >= 54 + palette * 4, "BMP palette")
    pixels = ((width * bits + 31) // 32) * 4 * abs(height)
    _require(length in (0, pixels) and offset + pixels <= size, "BMP pixels")
    if reserved:
        _flag(tags, "Reserved", 4)
    if offset > 54 + palette * 4:
        _flag(tags, "BeforePixels", offset - 54 - palette * 4)
    stream.seek(offset + pixels)


_READERS = {"JPEG": _jpeg, "PNG": _png, "GIF": _gif, "WEBP": _webp, "BMP": _bmp}


def _boxes(data):
    """Walk one level of a bounded moov buffer without copying nested payloads."""
    pos = 0
    while pos < len(data):
        _require(len(data) - pos >= 8, "MP4 box header")
        size, name = struct.unpack_from(">I4s", data, pos)
        if size in (0, 1):
            raise _Unsupported
        _require(8 <= size <= len(data) - pos, "MP4 box length")
        yield name, data[pos + 8:pos + size]
        pos += size


def _children(data, required, optional=b""):
    boxes = {}
    required = set(required.split())
    allowed = required | set(optional.split())
    for name, body in _boxes(data):
        if name not in allowed or name in boxes:
            raise _Unsupported
        boxes[name] = body
    _require(required <= boxes.keys(), "MP4 child boxes")
    return boxes


def _table(body, fmt):
    _require(len(body) >= 8, "MP4 table")
    count = int.from_bytes(body[4:8], "big")
    _require(8 + count * struct.calcsize(fmt) == len(body), "MP4 table length")
    return struct.iter_unpack(fmt, body[8:])


def _samples(table, video):
    """Yield media ranges in chunk order. Never trust offsets supplied by a track."""
    dimensions = table[b"stsz"]
    _require(len(dimensions) >= 12, "MP4 sample sizes")
    size, count = struct.unpack_from(">II", dimensions, 4)
    _require(count and len(dimensions) == (12 if size else 12 + count * 4), "MP4 sample count")
    if (b"co64" in table) == (b"stco" in table):
        raise _Unsupported
    chunks = _table(table[b"co64"], ">Q") if b"co64" in table else _table(table[b"stco"], ">I")
    groups = _table(table[b"stsc"], ">III")
    group = next(groups, None)
    _require(group and group[0] == 1, "MP4 first chunk")
    index = per_chunk = 0
    for number, (offset,) in enumerate(chunks, 1):
        if group and group[0] == number:
            _, per_chunk, description = group
            _require(per_chunk and description == 1, "MP4 chunk description")
            group = next(groups, None)
        _require(index + per_chunk <= count, "MP4 sample range")
        for _ in range(per_chunk):
            length = size or struct.unpack_from(">I", dimensions, 12 + index * 4)[0]
            _require(length, "MP4 sample length")
            yield offset, length, video
            offset += length
            index += 1
    _require(index == count and group is None, "MP4 sample map")


def _times(body, size, tags):
    if not body or body[0] not in (0, 1):
        raise _Unsupported
    _require(len(body) == size + 12 * body[0], "MP4 time header")
    if any(body[4:12 + 8 * body[0]]):
        tags["FFmetadata:MP4:Timestamps"] = "Creation or modification date"


def _track(body, tags):
    track = _children(body, b"tkhd mdia", b"edts")
    _times(track[b"tkhd"], 84, tags)
    if b"edts" in track:
        edits = _children(track[b"edts"], b"elst")[b"elst"]
        _table(edits, ">Qqi" if edits and edits[0] == 1 else ">Iii")
    media = _children(track[b"mdia"], b"mdhd hdlr minf")
    _times(media[b"mdhd"], 24, tags)
    handler = media[b"hdlr"]
    if handler[8:12] not in (b"vide", b"soun"):
        raise _Unsupported
    video = handler[8:12] == b"vide"
    if handler[24:] != (b"VideoHandler\0" if video else b"SoundHandler\0"):
        tags["FFmetadata:MP4:Handler"] = "Custom handler"
    header = b"vmhd" if video else b"smhd"
    info = _children(media[b"minf"], b"dinf stbl " + header)
    _require(len(info[header]) == (12 if video else 8), "MP4 media header")
    # Only a self-contained data reference is in scope.
    dref = _children(info[b"dinf"], b"dref")[b"dref"]
    if dref != bytes.fromhex("00000000000000010000000c75726c2000000001"):
        raise _Unsupported
    table = _children(info[b"stbl"], b"stsd stts stsc stsz", b"ctts stss stco co64 sgpd sbgp")
    _table(table[b"stts"], ">II")
    if b"ctts" in table:
        _table(table[b"ctts"], ">II")
    if b"stss" in table:
        _table(table[b"stss"], ">I")
    # Accept the fixed roll recovery group emitted by the AAC muxer.
    if b"sgpd" in table or b"sbgp" in table:
        roll = table.get(b"sbgp", b"")
        if (video or table.get(b"sgpd") != bytes.fromhex("01000000726f6c6c0000000200000001ffff")
                or len(roll) != 20 or roll[:12] != bytes.fromhex("00000000726f6c6c00000001")):
            raise _Unsupported
    desc = table[b"stsd"]
    if desc[:8] != bytes.fromhex("0000000000000001"):
        raise _Unsupported
    codec = b"avc1" if video else b"mp4a"
    sample = _children(desc[8:], codec)[codec]
    if video:
        if any(sample[42:74]):
            tags["FFmetadata:MP4:CompressorName"] = "Video compressor"
        config = _children(sample[78:], b"avcC", b"btrt pasp")
        avc = config[b"avcC"]
        if len(avc) < 7 or avc[0] != 1 or avc[4] & 3 != 3:
            raise _Unsupported
        pos = 6
        for nal_type, count in ((7, avc[5] & 31), (8, None)):
            if count is None:
                _require(pos < len(avc), "AVC parameter sets")
                count = avc[pos]
                pos += 1
            _require(count, "AVC parameter count")
            for _ in range(count):
                length = int.from_bytes(avc[pos:pos + 2], "big")
                pos += 2
                _require(length and pos + length <= len(avc) and avc[pos] & 31 == nal_type, "AVC parameters")
                pos += length
        if pos != len(avc) and not (pos + 4 == len(avc) and avc[-1] == 0):
            raise _Unsupported
    else:
        config = _children(sample[28:], b"esds", b"btrt")
        esds = config[b"esds"]
        config_size = len(esds) - 41
        if (config_size not in (2, 5)
                or esds[:9] != bytes.fromhex("0000000003808080") + bytes([len(esds) - 9])
                or esds[11:19] != bytes.fromhex("0004808080") + bytes([18 + config_size, 0x40, 0x15])
                or esds[30:35] != bytes.fromhex("05808080") + bytes([config_size])
                or esds[-6:] != bytes.fromhex("068080800102")):
            raise _Unsupported
    for name, size in ((b"btrt", 12), (b"pasp", 8)):
        if name in config:
            _require(len(config[name]) == size, "MP4 codec parameter")
    return _samples(table, video)


def _avc_sample(stream, remaining, tags):
    while remaining:
        _require(remaining >= 5, "AVC sample")
        size, header = struct.unpack(">IB", _read(stream, 5))
        _require(0 < size <= remaining - 4 and not header & 128, "AVC unit")
        unit = header & 31
        if unit in (6, 12):
            if size > 1024 * 1024:
                raise _Unsupported
            data = _read(stream, size - 1)
            # Only certify actual filler, including the writer's SEI filler_payload.
            if unit == 6:
                length = len(data[1:]) - len(data[1:].lstrip(b"\xff"))
                pos = length + 1
                if (data[:1] != b"\x03" or pos + 2 > len(data) or data[-1:] != b"\x80"
                        or len(data) - pos - 2 != length * 255 + data[pos] or data[pos + 1:-1].strip(b"\xff")):
                    tags["FFmetadata:AVC:SEI"] = "Supplemental video data"
            elif data[:-1].strip(b"\xff") or not data.endswith(b"\x80"):
                tags["FFmetadata:AVC:Filler"] = "Unexpected filler"
        elif unit in (1, 5, 7, 8, 9):
            stream.seek(size - 1, 1)
        else:
            raise _Unsupported
        remaining -= size + 4


def _aac_sample(stream, size, tags):
    # AAC can carry a leading fill element with encoder text. Only the
    # standard short libavcodec version string qualifies as technical here.
    head = _read(stream, min(40, size))
    stream.seek(size - len(head), 1)
    element = head[0] >> 5
    if element in (4, 5):
        tags["FFmetadata:AAC:Data"] = "AAC data or program configuration"
    elif element == 6:
        if len(head) < 4 or head[0] != 0xDE or head[1] & 1:
            tags["FFmetadata:AAC:Fill"] = "AAC fill element"
            return
        length = 14 + (head[1] >> 1)
        if len(head) < length + 3 or not re.fullmatch(
                rb"\x00Lavc[0-9]{1,3}\.[0-9]{1,3}\.[0-9]{1,3}\x00", head[2:2 + length]):
            tags["FFmetadata:AAC:Fill"] = "Unrecognized AAC fill element"


def _mp4(path):
    from heapq import merge
    from video import inspect_streams

    tags = {"File:FileType": "MP4"}
    end = path.stat().st_size
    movie = media = brand = None
    with path.open("rb") as stream:
        while stream.tell() < end:
            ctl.check()
            size, name = struct.unpack(">I4s", _read(stream, 8))
            length = int.from_bytes(_read(stream, 8), "big") - 16 if size == 1 else size - 8
            if size == 0:
                raise _Unsupported
            _require(0 <= length <= end - stream.tell(), "MP4 contents")
            if name == b"moov" and movie is None and length <= 32 * 1024 * 1024:
                movie = memoryview(_read(stream, length))
            elif name == b"mdat" and media is None:
                media = stream.tell(), stream.tell() + length
                stream.seek(length, 1)
            elif name == b"ftyp" and brand is None and length <= 128:
                brand = _read(stream, length)
                if not re.fullmatch(rb"isom\x00\x00\x02\x00(?:isom|iso2|avc1|mp41|mp42)+", brand):
                    raise _Unsupported
            elif name == b"free":
                if length:
                    tags["FFmetadata:MP4:Free"] = length
                stream.seek(length, 1)
            else:
                raise _Unsupported
        _require(movie and media and brand, "MP4 file")
        tracks = []
        header = False
        for name, body in _boxes(movie):
            if name == b"trak" and len(tracks) < 8:
                tracks.append(_track(body, tags))
            elif name == b"mvhd" and not header:
                _times(body, 100, tags)
                header = True
            elif name == b"udta":
                meta = _children(body, b"meta")[b"meta"]
                user = _children(meta[4:], b"hdlr ilst")
                if user[b"ilst"] or user[b"hdlr"] != bytes.fromhex("00000000000000006d6469726170706c000000000000000000"):
                    tags["FFmetadata:MP4:UserData"] = len(body)
            else:
                raise _Unsupported
        _require(header and tracks, "MP4 movie")
        stream.seek(media[0])
        for index, (offset, length, video) in enumerate(merge(*tracks)):
            if not index % 1024:
                ctl.check()
            if offset > stream.tell():
                raise _Unsupported
            _require(offset == stream.tell() and offset + length <= media[1], "MP4 packet positions")
            if video:
                _avc_sample(stream, length, tags)
            else:
                _aac_sample(stream, length, tags)
        if stream.tell() != media[1]:
            raise _Unsupported
    info = inspect_streams(path, "video")
    if "FFmpeg:Warning" in info:
        raise _Unsupported
    technical = {"language": {"und"}, "handler_name": {"VideoHandler", "SoundHandler"},
                 "vendor_id": {"[0][0][0][0]"}}
    for key, value in info.items():
        if key in ("FFmetadata:Container:major_brand", "FFmetadata:Container:minor_version",
                   "FFmetadata:Container:compatible_brands"):
            continue
        if key.startswith("FFmetadata:STREAM:") and set(value) <= technical.get(key.rsplit(":", 1)[1], set()):
            continue
        tags[key] = value
    return tags


def inspect(path, kind):
    """Return a structural inventory, or None when only a partial audit is possible."""
    path = Path(path)
    if kind == "video" and path.suffix.lower() == ".mp4":
        try:
            return _mp4(path)
        except _Unsupported:
            return None
    if kind != "image":
        return None
    from pictures import Image, inspect_image

    with Image.open(path) as image:
        reader = _READERS.get(image.format)
        if reader is None:
            return None
        _require(Image.registered_extensions().get(path.suffix.lower()) == image.format, "image extension")
        blocks = {}
        with path.open("rb") as stream:
            end = path.stat().st_size
            try:
                reader(stream, end, blocks)
            except _Unsupported:
                return None
            if stream.tell() < end:
                _flag(blocks, "TrailingData", end - stream.tell())
        tags = {"File:FileType": image.format, "File:ImageWidth": image.width, "File:ImageHeight": image.height}
        count = getattr(image, "n_frames", 1)
        _require(1 <= count <= 25000, "image frame count")
        for index in range(count):
            ctl.check()
            image.seek(index)
            image.load()
    if blocks:
        tags.update(inspect_image(path))
        tags.update(blocks)
    return tags

