"""Package the exact Windows helper from the upstream wheel without running it."""
import argparse
import hashlib
from pathlib import Path
import zipfile

WHEEL = "02fa47c83703c37df6bfe4896aab339013f62bf02c5ebf2dce6da56af04ffc0a"
BINARY = "2ce797a0f88d7f067180338fb227f7b1928ea727bd9a4d7a1d022f7c52af71a3"


def build(wheel, target):
    if hashlib.sha256(wheel.read_bytes()).hexdigest() != WHEEL:
        raise ValueError("Use imageio_ffmpeg-0.6.0-py3-none-win_amd64.whl")
    with zipfile.ZipFile(wheel) as z:
        binary = z.read(next(n for n in z.namelist() if n.endswith(".exe")))
    if hashlib.sha256(binary).hexdigest() != BINARY:
        raise ValueError("Unexpected FFmpeg build")
    folder = Path(__file__).resolve().parent / "codecs"
    entries = {"ffmpeg.exe": binary}
    for name in ("imageio-ffmpeg-LICENSE.txt", "COPYING-GPL-3.txt", "build.txt", "README.txt"):
        entries[name] = (folder / name).read_bytes()
    with zipfile.ZipFile(target, "x") as out:
        for name, data in entries.items():
            info = zipfile.ZipInfo("MediaClean.Codecs/" + name)
            out.writestr(info, data, compress_type=zipfile.ZIP_DEFLATED, compresslevel=7)
    print(target, hashlib.sha256(target.read_bytes()).hexdigest())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("wheel", type=Path)
    parser.add_argument("target", type=Path, nargs="?", default=Path("MediaClean-2.6.0-Codecs.zip"))
    args = parser.parse_args()
    build(args.wheel, args.target)

