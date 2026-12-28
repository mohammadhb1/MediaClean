"""Materialize the dependency packs to audit or rebuild an offline release.
Run only on the original, checksum-verified build inputs."""

import lzma
import struct
import zlib
from pathlib import Path

out = Path("staging")
out.mkdir(exist_ok=False)
for key in ("exif0", "exif1", "media0", "media1", "python0"):
    pack = (Path("build") / (key + ".pack")).read_bytes()
    size, length, crc = struct.unpack_from("<III", pack)
    if size > 60_000_000 or len(pack) - 12 != length & 0x7FFFFFFF:
        raise ValueError("size")
    filters = ([{"id": lzma.FILTER_X86}] if length >> 31 else []) + [
        {"id": lzma.FILTER_LZMA1, "dict_size": 1 << 24}
    ]
    raw = lzma.decompress(pack[12:], format=lzma.FORMAT_RAW, filters=filters)
    if len(raw) != size or zlib.crc32(raw) != crc:
        raise ValueError("integrity failure")
    start = 0
    while start < len(raw):
        n, m = struct.unpack_from("<HI", raw, start)
        start += 6
        name = raw[start : start + n].decode("utf8")
        start += n
        f = out / name
        if (
            not f.resolve().is_relative_to(out.resolve())
            or ":" in name
            or start + m > size
        ):
            raise ValueError(name)
        f.parent.mkdir(parents=True, exist_ok=True)
        with f.open("xb") as stream:
            stream.write(raw[start : start + m])
        start += m
    print(key, "OK")
