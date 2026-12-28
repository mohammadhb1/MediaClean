"""Build deterministic offline assets. Run at repository root after prepare.py."""

import hashlib
import io
import lzma
import struct
import zipfile
import zlib
from pathlib import Path

S = Path("staging")
B = Path("build")
B.mkdir(exist_ok=True)


def data(n, f):
    name = n.replace("\\", "/").encode("utf8")
    return struct.pack("<HI", len(name), len(f)) + name + f


def part(files, key):
    b = b"".join(data(name, content) for name, content in files)
    tag = hashlib.sha256(b).hexdigest()
    cache = B / (key + ".cache")
    use_bcj = key in {"media0", "media1", "media2", "media3", "python0", "exif0"}
    if not (B / (key + ".pack")).exists() or not cache.exists() or cache.read_text() != tag:
        comp = lzma.compress(
            b,
            format=lzma.FORMAT_RAW,
            filters=([dict(id=lzma.FILTER_X86)] if use_bcj else [])
            + [dict(id=lzma.FILTER_LZMA1, preset=9, dict_size=1 << 24)],
        )
        (B / (key + ".pack")).write_bytes(
            struct.pack("<III", len(b), len(comp) | (0x80000000 if use_bcj else 0), zlib.crc32(b))
            + comp
        )
        cache.write_text(tag)
    print(key, len(b), (B / (key + ".pack")).stat().st_size, flush=True)
    return (B / (key + ".pack")).read_bytes()


files = {}
for f in S.rglob("*"):
    if not f.is_file() or "__pycache__" in f.parts:
        continue
    k = f.relative_to(S).as_posix()
    if k.endswith(".pod") or k == "exiftool_files/lib/Image/ExifTool/Geolocation.dat":
        continue
    contents = f.read_bytes()
    if k == "python313.zip":
        # Omit development, interactive shell, process-pool and network service modules.
        src = zipfile.ZipFile(f)
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_STORED) as z:
            for n in src.namelist():
                if not n.startswith(
                    (
                        "idlelib/",
                        "ensurepip/",
                        "tkinter/",
                        "turtledemo/",
                        "test/",
                        "lib2to3/",
                        "unittest/",
                        "pydoc_data/",
                        "asyncio/",
                        "multiprocessing/",
                        "_pyrepl/",
                        "xmlrpc/",
                        "wsgiref/",
                        "pdb.pyc",
                        "doctest.pyc",
                        "pydoc.pyc",
                        "mailbox.pyc",
                        "_pydecimal.pyc",
                        "pickletools.pyc",
                        "imaplib.pyc",
                        "ftplib.pyc",
                        "smtplib.pyc",
                        "poplib.pyc",
                        "http/server.pyc",
                        "cgi.pyc",
                        "webbrowser.pyc",
                        "concurrent/futures/process.pyc",
                        "antigravity.pyc",
                        "turtle.pyc",
                        "zipapp.pyc",
                        "dbm/",
                        "cProfile.pyc",
                        "pstats.pyc",
                        "profiling/",
                        "venv/",
                        "compileall.pyc",
                    )
                ):
                    z.writestr(zipfile.ZipInfo(n), src.read(n))
        contents = buf.getvalue()
    group = (
        "exif"
        if k.startswith("exiftool")
        else "media"
        if k.endswith(("dll", ".pyd", ".exe")) and not k.startswith(("python", "vcruntime"))
        else "python"
    )
    files.setdefault(group, []).append((k, contents))
files["app"] = [
    (f.name, f.read_bytes())
    for f in sorted(Path("src").glob("*.py"))
    if f.stem not in ["prepare", "pack", "icon", "download"]
]
# Previously distributed runtime packs remain byte-identical. Ship current
# notices and the offline codec import instructions alongside the worker.
for folder, prefix in ((Path("licenses"), "licenses"), (Path("tools/codecs"), "licenses/codec-kit")):
    for source in sorted(folder.rglob("*")):
        if source.is_file():
            files["app"].append((prefix + "/" + source.relative_to(folder).as_posix(), source.read_bytes()))
files["app"].append(("licenses/NOTICES.md", Path("NOTICES.md").read_bytes()))
with (B / "payload.bin").open("wb") as out:
    if not (S / "python.exe").exists():
        for n in ("exif0", "exif1", "media0", "media1", "media2", "media3", "python0"):
            out.write((B / (n + ".pack")).read_bytes())
    for k, items in sorted(files.items(), key=lambda kv: "zz" if kv[0] == "app" else kv[0]):
        items.sort(key=lambda t: (Path(t[0]).suffix, t[0]))
        group = []
        sz = 0
        i = 0
        for n, b in items:
            if sz + len(b) > 17000000 and group:
                out.write(part(group, k + str(i)))
                i += 1
                sz = 0
                group = []
            sz += len(b)
            group.append((n, b))
        out.write(part(group, k + str(i)))
print("payload bytes:", (B / "payload.bin").stat().st_size)
