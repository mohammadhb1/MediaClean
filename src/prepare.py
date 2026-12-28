"""Assemble the offline Windows runtime, leaving out unused development tools."""

import shutil
import zipfile
from pathlib import Path

D = Path("dep")
S = Path("staging")
S.mkdir(exist_ok=True)
N = S / "licenses"
N.mkdir(exist_ok=True)


def copy(a, b):
    shutil.copyfile(a, b)


with zipfile.ZipFile(D / "py.zip") as z:
    for n in z.namelist():
        if n.startswith(
            (
                "python313.",
                "python3.",
                "python.exe",
                "vcruntime",
                "unicodedata.",
                "_socket.",
                "_uuid.",
                "_queue.",
                "_decimal.",
                "_elementtree.",
                "_ctypes.",
                "libffi",
                "select.",
                "_bz2.",
                "_lzma.",
                "pyexpat.",
                "winsound.",
            )
        ):
            z.extract(n, S)
    (N / "python.txt").write_bytes(z.read("LICENSE.txt"))
(S / "python313._pth").write_text("python313.zip\n.\n", encoding="ascii")
for w in D.glob("*.whl"):
    with zipfile.ZipFile(w) as z:
        for n in z.namelist():
            if ".data/platlib/" in n and n.endswith(".dll"):
                (S / Path(n).name).write_bytes(z.read(n))
            if ".dist-info/" in n:
                if "license" in n.lower() or "copying" in n.lower():
                    (N / (w.name.split("-")[0] + "-" + Path(n).name + ".txt")).write_bytes(z.read(n))
            elif not any(
                s in n
                for s in [
                    ".data/",
                    "/tests/",
                    ".pyi",
                    "_imagingtk.",
                    "_imagingft.",
                    "_imagingmath.",
                    "_imagingmorph.",
                ]
            ):
                z.extract(n, S)
shutil.copytree(D / "package/bin", S, dirs_exist_ok=True)
copy(D / "package/LICENSE", N / "exiftool-package.txt")
for name in ["7z.dll", "7z.exe"]:
    copy(D / "seven" / name, S / name)
copy(D / "seven/License.txt", N / "7zip.txt")
copy(D / "ffmpeg-7.1.6/COPYING.GPLv2", N / "FFmpeg.txt")
copy(D / "x264-master/COPYING", N / "x264.txt")
copy(D / "libvpx-1.16.0/LICENSE", N / "libvpx.txt")
copy("src/LICENSE.txt", N / "MediaClean.txt")
shutil.copytree("src/data", S / "data", dirs_exist_ok=True)
for name in ("jpegtran.exe", "libjpeg-62.dll"):
    copy(D / "jpg/bin" / name, S / name)
for name in ("LICENSE.md", "README.ijg"):
    copy(D / "jpg/doc" / name, N / name)
copy("src/nlohmann.LICENSE", N / "nlohmann.txt")
