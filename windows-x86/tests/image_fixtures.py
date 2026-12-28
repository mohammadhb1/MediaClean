"""Create synthetic pictures and metadata for the test host."""

from pathlib import Path
from PIL import Image, PngImagePlugin
import pillow_heif

pillow_heif.register_heif_opener()
root = Path("samples")
root.mkdir(exist_ok=True)
im = Image.new("RGB", (96, 64), (32, 211, 179))
for kind in ("png", "webp", "jpg", "tif", "gif", "bmp", "avif", "heic"):
    path = root / f"x.{kind}"
    assert not path.exists(), f"{path} already exists"
    meta = Image.Exif()
    meta[271] = "UnitTest"
    meta[315] = "PRIVATE TEST"
    meta[270] = "Original description"
    kw = {}
    if kind == "png":
        info = PngImagePlugin.PngInfo()
        info.add_text("Comment", "PRIVATE TEST")
        kw["pnginfo"] = info
    elif kind == "gif":
        kw["comment"] = b"PRIVATE TEST"
    elif kind == "tif":
        kw["tiffinfo"] = meta
    elif kind != "bmp":
        kw["exif"] = meta.tobytes()
    im.save(path, **kw)
