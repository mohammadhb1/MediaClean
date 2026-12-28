"""MediaClean image policy. Structural JPEG/PNG/WebP/GIF readers adapted from 1.3."""

import hashlib
import io
import shutil
import struct
import tempfile
import warnings
import zlib
from pathlib import Path

from PIL import Image, ImageOps

from common import ROOT, ctl, run, tool

Image.MAX_IMAGE_PIXELS = 80000000
warnings.simplefilter("error", Image.DecompressionBombWarning)
try:
    import pillow_heif

    pillow_heif.register_heif_opener()
except ImportError:
    pass


def strip_jpeg(src, dst, *, strip_icc=False):
    # Copy compressed scans unchanged, removing APP and comment segments.
    with Image.open(src) as im:
        if im.getexif().get(274, 1) in range(2, 9):
            raise ValueError("Orientation requires a lossless transform")
    data = Path(src).read_bytes()
    if not data.startswith(b"\xff\xd8"):
        raise ValueError("Invalid JPEG")
    out = bytearray(data[:2])
    pos = 2
    while pos < len(data):
        if data[pos] != 255:
            raise ValueError("Invalid JPEG marker")
        start = pos
        while pos < len(data) and data[pos] == 255:
            pos += 1
        if pos >= len(data):
            raise ValueError("Truncated JPEG")
        marker = data[pos]
        pos += 1
        if marker == 0xD9:
            out.extend(b"\xff\xd9")
            break
        if marker in (0x01, *range(0xD0, 0xD8)):
            out.extend(data[start:pos])
            continue
        if pos + 2 > len(data):
            raise ValueError("Truncated JPEG")
        size = int.from_bytes(data[pos : pos + 2], "big")
        if size < 2 or pos + size > len(data):
            raise ValueError("Invalid JPEG segment")
        # Adobe APP14 controls color interpretation for some CMYK JPEGs.
        payload = data[pos + 2 : pos + size]
        keep = not (0xE0 <= marker <= 0xEF or marker == 0xFE)
        if not strip_icc and marker == 0xE2 and payload.startswith(b"ICC_PROFILE"):
            keep = True
        if marker == 0xEE and payload.startswith(b"Adobe") and len(payload) == 12:
            keep = True
        if keep:
            out.extend(data[start : pos + size])
        pos += size
        if marker == 0xDA:
            scan = pos
            while pos < len(data):
                pos = data.find(b"\xff", pos)
                if pos < 0:
                    raise ValueError("JPEG missing end marker")
                k = pos + 1
                while k < len(data) and data[k] == 255:
                    k += 1
                if k >= len(data):
                    raise ValueError("Truncated JPEG scan")
                if data[k] == 0 or 0xD0 <= data[k] <= 0xD7:
                    pos = k + 1
                    continue
                break
            out.extend(data[scan:pos])
    Path(dst).write_bytes(out)


HDR_PNG = {b"cICP": 4, b"mDCv": 24, b"cLLi": 8}


def png_color(path):
    """Read HDR signaling that a regular decoded RGBA comparison ignores."""
    chunks = {}
    with Path(path).open("rb") as f:
        if f.read(8) != b"\x89PNG\r\n\x1a\n":
            raise ValueError("PNG format changed")
        while True:
            header = f.read(8)
            if len(header) != 8:
                raise ValueError("Incomplete PNG")
            n, typ = struct.unpack(">I4s", header)
            if typ == b"IEND":
                return chunks
            if typ in HDR_PNG:
                if typ in chunks or n != HDR_PNG[typ]:
                    raise ValueError("Invalid PNG HDR chunk")
                payload = f.read(n)
                if f.read(4) != struct.pack(">I", zlib.crc32(typ + payload)):
                    raise ValueError("Invalid PNG HDR checksum")
                chunks[typ] = payload
            else:
                f.seek(n + 4, 1)


def verify_png_color(src, dst):
    if png_color(src) != png_color(dst):
        raise ValueError("PNG HDR/color signaling changed. Output rejected.")


def strip_png(src, dst, *, strip_icc=False):
    data = Path(src).read_bytes()
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("Invalid PNG")
    out = bytearray(data[:8])
    pos = 8
    ended = False
    while pos + 12 <= len(data):
        size = int.from_bytes(data[pos : pos + 4], "big")
        typ = data[pos + 4 : pos + 8]
        end = pos + 12 + size
        if end > len(data):
            raise ValueError("Invalid PNG chunk")
        if not (typ[0] & 0x20) and typ not in {b"IHDR", b"PLTE", b"IDAT", b"IEND"}:
            raise ValueError("Unsupported critical PNG chunk")
        # Keep image data, transparency, animation and color rendering chunks.
        if typ == b"iCCP" and strip_icc:
            pos = end
            continue
        if typ in HDR_PNG or typ in {
            b"IHDR",
            b"PLTE",
            b"IDAT",
            b"IEND",
            b"tRNS",
            b"acTL",
            b"fcTL",
            b"fdAT",
            b"gAMA",
            b"cHRM",
            b"sRGB",
            b"iCCP",
        }:
            out.extend(data[pos:end])
        pos = end
        if typ == b"IEND":
            ended = True
            break
    if not ended:
        raise ValueError("Incomplete PNG")
    Path(dst).write_bytes(out)


def strip_webp(src, dst, *, strip_icc=False):
    b = Path(src).read_bytes()
    if b[:4] != b"RIFF" or b[8:12] != b"WEBP":
        raise ValueError("Invalid WebP")
    out = bytearray(b"WEBP")
    pos = 12
    while pos + 8 <= len(b):
        typ = b[pos : pos + 4]
        n = int.from_bytes(b[pos + 4 : pos + 8], "little")
        end = pos + 8 + n + (n % 2)
        if end > len(b):
            raise ValueError("Invalid WebP chunk")
        chunk = bytearray(b[pos:end])
        if typ == b"VP8X" and n >= 1:
            chunk[8] &= ~(0x2C if strip_icc else 0x0C)
        if typ == b"ICCP" and strip_icc:
            pos = end
            continue
        if typ in {b"VP8X", b"VP8 ", b"VP8L", b"ALPH", b"ANIM", b"ANMF", b"ICCP"}:
            out.extend(chunk)
        pos = end
    Path(dst).write_bytes(b"RIFF" + struct.pack("<I", len(out)) + out)


def strip_gif(src, dst):
    data = Path(src).read_bytes()
    if data[:6] not in (b"GIF87a", b"GIF89a") or len(data) < 13:
        raise ValueError("Invalid GIF")
    pos = 13
    if data[10] & 0x80:
        pos += 3 * (2 ** ((data[10] & 7) + 1))
    if pos > len(data):
        raise ValueError("Truncated GIF")
    out = bytearray(data[:pos])

    def blocks_end(start):
        p = start
        while p < len(data):
            n = data[p]
            p += 1
            if n == 0:
                return p
            p += n
        raise ValueError("Truncated GIF blocks")

    while pos < len(data):
        start = pos
        marker = data[pos]
        pos += 1
        if marker == 0x3B:
            out.append(marker)
            Path(dst).write_bytes(out)
            return
        if marker == 0x21:
            if pos >= len(data):
                raise ValueError("Truncated GIF extension")
            label = data[pos]
            pos += 1
            end = blocks_end(pos)
            # Preserve rendering controls and animation loop instructions.
            app = data[pos + 1 : pos + 1 + data[pos]] if pos < len(data) else b""
            if label == 0xF9 or (label == 0xFF and app in (b"NETSCAPE2.0", b"ANIMEXTS1.0")):
                out.extend(data[start:end])
            pos = end
        elif marker == 0x2C:
            if pos + 9 > len(data):
                raise ValueError("Truncated GIF image")
            packed = data[pos + 8]
            pos += 9
            if packed & 0x80:
                pos += 3 * (2 ** ((packed & 7) + 1))
            if pos >= len(data):
                raise ValueError("Truncated GIF image data")
            pos = blocks_end(pos + 1)
            out.extend(data[start:pos])
        else:
            raise ValueError("Invalid GIF block")
    raise ValueError("Incomplete GIF")


def clean_image(src, dst):
    ext = Path(src).suffix.lower()
    if ext in {".jpg", ".jpeg"}:
        return strip_jpeg(src, dst)
    if ext == ".png":
        return strip_png(src, dst)
    if ext == ".webp":
        return strip_webp(src, dst)
    if ext == ".gif":
        return strip_gif(src, dst)
    with Image.open(src) as im:
        frames = []
        durations = []
        for i in range(getattr(im, "n_frames", 1)):
            im.seek(i)
            frame = ImageOps.exif_transpose(im).copy()
            durations.append(im.info.get("duration", 0))
            frame.info.clear()
            frames.append(frame)
        if ext in {".tif", ".tiff"}:
            frames[0].save(
                dst, format="TIFF", compression="tiff_deflate", save_all=True, append_images=frames[1:]
            )
        elif ext == ".avif":
            frames[0].save(
                dst,
                format="AVIF",
                quality=100,
                save_all=len(frames) > 1,
                append_images=frames[1:],
                duration=durations,
            )
        else:
            frames[0].save(dst, format="BMP")


def rasterize_image(src, dst):
    """Rebuild images from decoded pixels, without copying source metadata."""
    ext = Path(src).suffix.lower()
    with Image.open(src) as im:
        frames = []
        durations = []
        loop = im.info.get("loop", 0)
        for i in range(getattr(im, "n_frames", 1)):
            im.seek(i)
            frame = ImageOps.exif_transpose(im)
            if frame.mode in ("P", "PA") or "transparency" in frame.info:
                frame = frame.convert("RGBA")
            if ext in {".jpg", ".jpeg", ".jpe", ".bmp"} and frame.mode not in ("RGB", "L"):
                frame = frame.convert("RGB")
            fresh = Image.new(frame.mode, frame.size)
            fresh.paste(frame)
            frames.append(fresh)
            durations.append(im.info.get("duration", 0))
        first = frames[0]
        extra = {"save_all": len(frames) > 1, "append_images": frames[1:]}
        duration = durations if len(frames) > 1 else durations[0]
        if ext in {".jpg", ".jpeg", ".jpe"}:
            first.save(dst, format="JPEG", quality=95, subsampling=0)
        elif ext in {".png", ".apng"}:
            first.save(dst, format="PNG", duration=duration, loop=loop, **extra)
        elif ext == ".webp":
            first.save(dst, format="WEBP", lossless=True, duration=duration, loop=loop, **extra)
        elif ext == ".gif":
            first.save(dst, format="GIF", duration=duration, loop=loop, **extra)
        elif ext in {".tif", ".tiff"}:
            first.save(dst, format="TIFF", compression="tiff_deflate", **extra)
        elif ext == ".avif":
            first.save(dst, format="AVIF", quality=100, duration=duration, **extra)
        elif ext == ".bmp":
            first.save(dst, format="BMP")
        else:
            raise RuntimeError("Unsupported raster output format.")


def pixels(path):
    with Image.open(path) as im:
        h = hashlib.sha256()
        nf = getattr(im, "n_frames", 1)
        if nf > 25000:
            raise ValueError("Image frame limit")
        for k in range(nf):
            ctl.check()
            im.seek(k)
            frame = ImageOps.exif_transpose(im)
            h.update(str((frame.size, im.info.get("duration", 0))).encode())
            h.update(frame.convert("RGBA").tobytes())
            if frame.mode not in ("P", "RGB", "RGBA", "L"):
                h.update(frame.tobytes())
        return h.hexdigest()


def motion(path):
    with path.open("rb") as f:
        b = f.read(2000000)
        return any(
            k in b
            for k in (
                b"GCamera:MicroVideo",
                b"Camera:MotionPhoto",
                b"MotionPhoto_Data",
                b"hdrgm:Version",
                b"MPF\x00",
            )
        )


def strip(src, dst, p, cover=False):
    ext = src.suffix.lower()
    if ext in (".jpeg", ".jpg", ".jpe", ".heic", ".heif", ".avif") and motion(src):
        if p["motion"] == "review":
            raise ValueError("Motion Photo / multi-image or HDR. Choose a motion policy first.")
        if p["motion"] == "keep":
            raise ValueError("Compound original retained. Its extra media has not been cleared.")
    strip_icc = p.get("metadataMode") == "deep"
    before = pixels(src)
    with Image.open(src) as im:
        fmt = im.format
        rot = im.getexif().get(274, 1)
        icc = im.info.get("icc_profile")
    if p.get("raster") and not cover:
        if fmt == "HEIF":
            with Image.open(src) as im:
                frame = ImageOps.exif_transpose(im)
                frame.info.clear()
                frame.save(dst, "HEIF", quality=-1)
        else:
            rasterize_image(src, dst)
    elif fmt == "JPEG" and rot not in range(2, 9):
        strip_jpeg(src, dst, strip_icc=strip_icc)
    elif fmt == "JPEG":
        # libjpeg-turbo perfect rotations only, never crop edge blocks.
        if not (ROOT / "jpegtran.exe").exists() and not shutil.which("jpegtran"):
            raise ValueError("JPEG rotation needs a perfect lossless transform")
        args = {
            2: ["-flip", "horizontal"],
            3: ["-rotate", "180"],
            4: ["-flip", "vertical"],
            5: ["-transpose"],
            6: ["-rotate", "90"],
            7: ["-transverse"],
            8: ["-rotate", "270"],
        }
        run([tool("jpegtran"), "-perfect", "-copy", "none", *args[rot], "-outfile", dst, src])
        if icc and not strip_icc:
            raise ValueError("Rotated image with ICC. Original preserved.")
        with Image.open(src) as a, Image.open(dst) as b:
            if ImageOps.exif_transpose(a).size != b.size:
                raise ValueError("JPEG rotation mismatch")
        return "lossless DCT"
    elif fmt == "PNG":
        strip_png(src, dst, strip_icc=strip_icc)
    elif fmt == "GIF":
        strip_gif(src, dst)
    elif fmt == "WEBP":
        strip_webp(src, dst, strip_icc=strip_icc)
    elif fmt == "TIFF":
        rasterize_image(src, dst)
    elif fmt in ("AVIF", "HEIF"):
        shutil.copyfile(src, dst)
        from audit import edit_image

        edit_image(dst)
    else:
        clean_image(src, dst)
    after = pixels(dst)
    if fmt == "PNG":
        verify_png_color(src, dst)
    with Image.open(dst) as im:
        if icc and not strip_icc and (im.info.get("icc_profile") != icc) and not p.get("raster"):
            raise ValueError("ICC profile would change")
    if before != after:
        if p.get("raster") and not cover:
            return "re-encoded / changed"
        raise ValueError("Pixel or timing mismatch. No output published.")
    return "pixels identical"


def artwork(covers, p):
    if p["cover"] == "remove":
        return [], []
    warnings = []
    if p["cover"] == "replace" or p["cover"] == "add":
        path = Path(p.get("coverPath", ""))
        if not path.is_file() or path.stat().st_size > 64 * 1024**2:
            raise ValueError("Select a cover under 64 MB")
        with Image.open(path) as im:
            mime = Image.MIME.get(im.format)
            if im.format not in ("PNG", "JPEG", "WEBP", "BMP", "GIF"):
                raise ValueError("Use a JPEG, PNG, WebP, GIF or BMP cover")
            im.verify()
        covers = [(path.read_bytes(), mime, 3, "")] + [
            c for c in covers if p["cover"] == "add" or c[2] != 3
        ]
    if not p["stripCover"]:
        return covers, (["Cover metadata preserved"] if covers else [])
    result = []
    with tempfile.TemporaryDirectory(dir=ctl.base) as temp:
        for data, mime, t, d in covers:
            with Image.open(io.BytesIO(data)) as im:
                ext = {
                    "JPEG": "jpg",
                    "PNG": "png",
                    "WEBP": "webp",
                    "GIF": "gif",
                    "BMP": "bmp",
                    "TIFF": "tif",
                }.get(im.format)
                if not ext:
                    raise ValueError("Unknown cover image. Original preserved.")
            src = Path(temp) / ("i." + ext)
            dst = Path(temp) / ("o." + ext)
            src.write_bytes(data)
            strip(src, dst, p, True)
            with Image.open(dst) as im:
                if im.getexif() or any(k in im.info for k in ["xmp", "comment", "exif", "icc_profile"]):
                    warnings.append("Embedded cover profile or metadata needs review")
            if p.get("level", 1):
                import audit

                scanned, scope = audit.scan(dst, "image", p["level"])
                if scope["limitedAudit"]:
                    warning = "Artwork: " + audit.limitation(scope)
                    if warning not in warnings:
                        warnings.append(warning)
                residual = audit.classified(scanned, {})["review"]
                if any("gps" in name.lower() or "serialnumber" in name.lower() for name in residual):
                    raise ValueError("Personal metadata in artwork. Output rejected.")
                if residual:
                    warnings.append("Artwork: " + ", ".join(list(residual)[:6]))
            result.append((dst.read_bytes(), mime, t, ""))
    return result, warnings


def write_png_text(path, fields):
    """Insert UTF-8 iTXt chunks into a freshly stripped PNG, without re-encoding frames."""
    import zlib
    with path.open("r+b") as stream:
        stream.seek(-12, 2)
        end = stream.tell()
        trailer = stream.read()
        if trailer != b"\0\0\0\0IEND\xaeB\x60\x82":
            raise ValueError("Unexpected PNG trailer")
        stream.seek(end)
        for field, value in fields.items():
            if value:
                key = field.split(":")[1].encode("ascii")
                chunk = b"iTXt" + key + bytes(5) + value.encode("utf8")
                stream.write((len(chunk)-4).to_bytes(4, "big"))
                stream.write(chunk)
                stream.write(zlib.crc32(chunk).to_bytes(4, "big"))
        stream.write(trailer)


def inspect_image(path):
    """Extract available text and identify private binary blocks without dumping pixels."""
    from PIL.ExifTags import TAGS
    with Image.open(path) as im:
        tags = {"File:FileType": im.format, "File:ImageWidth": im.width, "File:ImageHeight": im.height}
        im.load()
        for key, value in im.getexif().items():
            label = TAGS.get(key, str(key))
            if key == 34853:
                # GPSInfo points at a directory. Treat its presence as sensitive.
                tags["GPS:LocationInformation"] = "GPS directory present"
            else:
                tags["Pillow:EXIF:" + label] = f"{len(value)} bytes" if isinstance(value, bytes) else str(value)
        for key, value in im.info.items():
            if key in {"duration", "loop", "transparency", "dpi", "gamma", "background"}:
                continue
            tags["Pillow:" + str(key)] = f"{len(value)} bytes" if isinstance(value, bytes) else str(value)
    return tags


def preview(path, blob=None):
    with Image.open(io.BytesIO(blob) if blob is not None else path) as im:
        im.thumbnail((600, 600))
        im = ImageOps.exif_transpose(im).convert("RGB")
        f = ctl.base / (hashlib.sha256(str(path).encode()).hexdigest() + ".bmp")
        im.save(f, "BMP")
        return str(f)
