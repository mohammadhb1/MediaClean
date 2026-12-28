"""Offline, portable conversion engines. A profile never chooses an executable.

Only an approved build may be installed from a wheel, ZIP or companion folder.
An external tool instead requires a separate confirmation bound to its path,
file digest and Windows account. Nothing is registered system-wide.
"""

import ctypes
import hashlib
import json
import os
import re
import stat
import struct
import tempfile
import zipfile
from functools import lru_cache
from pathlib import Path

import common
import convert_codecs as codecs


PACK = "MediaClean.Codecs"
EXE = "ffmpeg.exe"
PACK_SIZE = 49592832
PACK_HASH = "67f43fd32c252d35948c5154486145c73c59e95c57e718c54fe650ff7f25fe48"
WHEEL_SIZE = 19652251
WHEEL_HASH = "196faa79366b4a82f95c0f4053191d2013f4714a715780f0ad2a68ff37483cc2"
WHEEL_MEMBER = "imageio_ffmpeg/binaries/ffmpeg-win32-v4.2.2.exe"
LICENSES = {
    "imageio-ffmpeg-LICENSE.txt": "eca73421d0c905a92e952a553d4d58919c5a507c2c2c76e3c0cf9ba408c299e4",
    "COPYING-GPL-3.txt": "0b383d5a63da644f628d99c33976ea6487ed89aaa59f0b3257992deac1171e6b",
}
NOTICES = (*LICENSES, "README.txt", "build.txt")
SCHEMA = "MediaClean.Codecs/x86/1"
BAD_PACK = "Use imageio_ffmpeg-0.6.0-py3-none-win32.whl or a MediaClean x86 codec ZIP."
BAD_ENGINE = "FFmpeg is missing or changed. Reinstall the pack or verify the external file again."
BAD_CONFIG = "Invalid MediaClean.Plugins.x86/codecs.json. The built-in engine is still available."


def plain(path):
    """Never follow junctions/symlinks into someone else's files."""
    try:
        info = path.lstat()
    except FileNotFoundError:
        return False
    if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
        raise ValueError("Linked paths are not supported.")
    return True


@lru_cache(maxsize=8)
def _digest(path, identity):
    return common.digest(path)


def fingerprint(path):
    if not plain(path) or not path.is_file():
        raise ValueError(BAD_ENGINE)
    info = path.stat()
    identity = (info.st_dev, info.st_ino, info.st_ctime_ns, info.st_mtime_ns, info.st_size)
    if os.name == "nt":
        # On Windows st_ctime is creation time. Include NTFS ChangeTime so
        # preserving the length and LastWriteTime cannot reuse a stale digest.
        import msvcrt
        basic = (ctypes.c_int64 * 5)()  # FILE_BASIC_INFO
        with path.open("rb") as f:
            handle = ctypes.c_void_p(msvcrt.get_osfhandle(f.fileno()))
            if ctypes.windll.kernel32.GetFileInformationByHandleEx(handle, 0, basic, ctypes.sizeof(basic)):
                identity += (basic[3],)
            else:
                identity = None
    sha = _digest(path, identity) if identity else common.digest(path)
    return dict(path=str(path), sha256=sha, size=info.st_size)


def verify_pack(path):
    if (not plain(path.parent) or not plain(path) or path.stat().st_size != PACK_SIZE
            or fingerprint(path)["sha256"] != PACK_HASH):
        raise ValueError(BAD_ENGINE)
    # This pack is static. It should never load a DLL supplied beside it.
    if any(p.suffix.lower() == ".dll" or p.name.lower() == EXE + ".local" for p in path.parent.iterdir()):
        raise ValueError("Unexpected DLL in codec directory.")
    return path


class Blob(ctypes.Structure):
    _fields_ = [("size", ctypes.c_uint32), ("data", ctypes.c_void_p)]


def dpapi(data, protect):
    """A copied/edited portable settings file cannot opt another user into running a tool."""
    buf = ctypes.create_string_buffer(data)
    src = Blob(len(data), ctypes.addressof(buf))
    dst = Blob()
    lib = ctypes.windll.crypt32
    fn = lib.CryptProtectData if protect else lib.CryptUnprotectData
    if not fn(ctypes.byref(src), None, None, None, None, 1, ctypes.byref(dst)):
        raise ValueError("External FFmpeg requires confirmation for this Windows account.")
    try:
        return ctypes.string_at(dst.data, dst.size)
    finally:
        ctypes.windll.kernel32.LocalFree(ctypes.c_void_p(dst.data))


def approval(candidate):
    return (SCHEMA + "\0" + candidate["path"] + "\0" + candidate["sha256"]).encode("utf8")


def inspect(name):
    path = Path(name)
    if (not path.is_absolute() or path.drive.startswith("\\") or ":" in str(path)[len(path.drive):]
            or not path.name.lower().startswith("ffmpeg") or path.suffix.lower() != ".exe"
            or not plain(path) or not path.is_file() or path.stat().st_size > 512 * 1024**2):
        raise ValueError("Select a local FFmpeg executable.")
    path = path.resolve(strict=True)
    if path.drive.startswith("\\"):
        raise ValueError("Select a local FFmpeg executable.")
    with path.open("rb") as f:
        header = f.read(64)
        if len(header) != 64 or header[:2] != b"MZ":
            raise ValueError("Invalid Windows executable.")
        f.seek(int.from_bytes(header[60:], "little"))
        if f.read(6) != b"PE\0\0\x4c\x01":
            raise ValueError("Select a 32-bit Windows FFmpeg executable (x86).")
    return fingerprint(path)


def copy_member(z, key, dest, name):
    info = z.getinfo(key)
    limit = PACK_SIZE if name == EXE else 256 * 1024
    if (info.orig_filename != key or info.flag_bits & 1 or (name == EXE and info.file_size != PACK_SIZE)
            or info.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED)
            or stat.S_IFMT(info.external_attr >> 16) not in (0, stat.S_IFREG)
            or not 0 < info.file_size <= limit):
        raise ValueError(BAD_PACK)
    with z.open(info) as src, (dest / name).open("xb") as out:
        common.copyrange(src, out, info.file_size)
        if src.read(1):
            raise ValueError(BAD_PACK)


def unpack_wheel(archive, dest):
    # Hash and parse the same private snapshot, so a concurrent source change
    # cannot substitute a different archive between verification and extraction.
    with archive.open("rb") as source, tempfile.TemporaryFile(dir=dest.parent) as snapshot:
        if os.fstat(source.fileno()).st_size != WHEEL_SIZE:
            raise ValueError(BAD_PACK)
        common.copyrange(source, snapshot, WHEEL_SIZE)
        snapshot.seek(0)
        if source.read(1) or hashlib.file_digest(snapshot, "sha256").hexdigest() != WHEEL_HASH:
            raise ValueError(BAD_PACK)
        snapshot.seek(0)
        with zipfile.ZipFile(snapshot) as z:
            # Never install or execute Python code from the wheel.
            copy_member(z, WHEEL_MEMBER, dest, EXE)
    notices = common.ROOT / "licenses" / "codec-kit"
    for name in NOTICES:
        with (notices / name).open("rb") as src, (dest / name).open("xb") as out:
            size = os.fstat(src.fileno()).st_size
            if not 0 < size <= 256 * 1024:
                raise ValueError(BAD_PACK)
            common.copyrange(src, out, size)


def unpack_zip(archive, dest):
    """Bound the central directory before ZipFile allocates entries. No extractall."""
    expected = {f"{PACK}/{name}": name for name in (EXE, *NOTICES)}
    with archive.open("rb") as f:
        if not 22 <= os.fstat(f.fileno()).st_size <= 100 * 1024**2:
            raise ValueError(BAD_PACK)
        f.seek(-22, 2)
        end = struct.unpack("<4s4H2IH", f.read(22))
        if (end[0] != b"PK\5\6" or end[1:3] != (0, 0) or end[4] > 6
                or end[5] > 8192 or end[7] or end[5] + end[6] != f.tell() - 22):
            raise ValueError(BAD_PACK)
        with zipfile.ZipFile(f) as z:
            names = z.namelist()
            if (len(names) != end[4] or len(set(names)) != len(names)
                    or set(names) - {PACK + "/"} != set(expected)):
                raise ValueError(BAD_PACK)
            for key, name in expected.items():
                copy_member(z, key, dest, name)


def unpack(archive, dest):
    archive = Path(archive)
    if archive.suffix.lower() == ".whl":
        unpack_wheel(archive, dest)
    else:
        unpack_zip(archive, dest)
    if any(common.digest(dest / name) != sha for name, sha in LICENSES.items()):
        raise ValueError(BAD_PACK)
    verify_pack(dest / EXE)


@lru_cache(maxsize=5)
def probe(exe, sha256):
    banner = common.run([exe, "-hide_banner", "-version"], seconds=10)[0]
    match = re.match(rb"ffmpeg version (\S+)", banner)
    caps = codecs.capabilities(exe)
    if not match or not (caps["audio"] or set(caps["video"]) - {"copy"}):
        raise ValueError("No compatible FFmpeg encoders found.")
    return dict(version=match[1].decode("ascii", "replace")[:96],
                **{k: caps[k] for k in ("audio", "video", "image", "hardware")})


def details(path):
    info = fingerprint(path)
    return {**info, **probe(info["path"], info["sha256"])}


def forget_cache():
    _digest.cache_clear()
    codecs.capabilities.cache_clear()
    codecs.acceleration_test.cache_clear()
    probe.cache_clear()


class Manager:
    def __init__(self):
        home = Path(os.environ["MEDIACLEAN_HOME"]).resolve(strict=True)
        self.store = home / "MediaClean.Plugins.x86"
        self.config = self.store / "codecs.json"
        self.sibling = home / PACK / EXE
        self.state = dict(schema=SCHEMA, source="base", enabled=False, managed="")
        if plain(self.store) and plain(self.config):
            if self.config.stat().st_size > 65536:
                raise ValueError(BAD_CONFIG)
            state = json.loads(self.config.read_text("utf8"))
            if (not isinstance(state, dict) or state.get("schema") != SCHEMA
                    or state.get("source") not in ("base", "external", "managed", "bundled")
                    or not isinstance(state.get("enabled"), bool)
                    or not re.fullmatch(r"(?:ffmpeg-[0-9a-f]{32})?", str(state.get("managed")))):
                raise ValueError(BAD_CONFIG)
            self.state = state
        elif self.bundled():
            self.state.update(source="bundled", enabled=True)

    def bundled(self):
        try:
            return bool(verify_pack(self.sibling))
        except (OSError, ValueError):
            return False

    def selected(self):
        source = self.state["source"]
        if source == "bundled":
            return verify_pack(self.sibling)
        if source == "managed" and self.state["managed"]:
            return verify_pack(self.store / self.state["managed"] / EXE)
        if source == "external":
            candidate = self.state["external"]
            proof = dpapi(bytes.fromhex(self.state["proof"]), False)
            if proof != approval(candidate) or inspect(candidate["path"]) != candidate:
                raise ValueError(BAD_ENGINE)
            return Path(candidate["path"])
        raise ValueError("Import a codec pack or select FFmpeg first.")

    def save(self):
        if self.state["source"] != "external":
            self.state.pop("external", None)
            self.state.pop("proof", None)
        self.store.mkdir(exist_ok=True)
        common.writejson(self.config, self.state)

    def delete_install(self, name):
        """Only remove unmodified files owned by this install. No recursive delete."""
        if not name:
            return
        folder = self.store / name
        manifest = folder / "installed.json"
        if not plain(folder) or not plain(manifest) or manifest.stat().st_size > 4096:
            return
        hashes = json.loads(manifest.read_text("utf8"))
        if not isinstance(hashes, dict) or hashes.get(EXE) != PACK_HASH:
            return
        for entry in (EXE, *NOTICES):
            path = folder / entry
            if plain(path) and common.digest(path) == hashes.get(entry):
                path.unlink()
        manifest.unlink()
        if not any(folder.iterdir()):
            folder.rmdir()

    def install(self, archive):
        self.store.mkdir(exist_ok=True)
        name = "ffmpeg-" + os.urandom(16).hex()
        target = self.store / name
        with tempfile.TemporaryDirectory(dir=self.store, prefix=".install-") as tmp:
            folder = Path(tmp) / name
            folder.mkdir()
            unpack(archive, folder)
            hashes = {p.name: fingerprint(p)["sha256"] for p in folder.iterdir()}
            common.writejson(folder / "installed.json", hashes)
            folder.rename(target)
        try:
            details(verify_pack(target / EXE))
            self.state.update(managed=name, source="managed", enabled=True)
            self.save()
        except Exception:
            self.delete_install(name)
            raise

    def change(self, action, req):
        old = self.state["managed"]
        if action == "import":
            self.install(req["path"])
        else:
            if action == "trust":
                candidate = inspect(req["path"])
                if req.get("confirmed") is not True or candidate["sha256"] != req.get("sha256"):
                    raise ValueError("Confirm the exact path and SHA-256 of the selected executable.")
                self.state.update(source="external", external=candidate, proof=dpapi(approval(candidate), True).hex())
            elif action in ("managed", "bundled"):
                self.state["source"] = action
            elif action == "remove":
                source = self.state["source"]
                if source == "managed":
                    self.state["managed"] = ""
                if source != "bundled":
                    self.state["source"] = "managed" if self.state["managed"] else (
                        "bundled" if self.bundled() else "base"
                    )
            elif action not in ("enable", "disable"):
                raise ValueError("Unknown codec action.")
            self.state["enabled"] = action not in ("disable", "remove")
            if self.state["enabled"]:
                details(self.selected())
            self.save()
        if old != self.state["managed"]:
            self.delete_install(old)

    def status(self, check=False):
        result = dict(source=self.state["source"], enabled=self.state["enabled"],
                      bundled=self.bundled(), managed=bool(self.state["managed"]),
                      healthy=True, gpuTested=check, gpuReady=[], message="")
        try:
            path = self.selected() if result["enabled"] else Path(common.tool("ffmpeg"))
            result.update(details(path))
        except (ValueError, OSError, KeyError, TypeError) as exc:
            result.update(enabled=False, healthy=False, message=str(exc) or BAD_ENGINE)
            result.update(details(Path(common.tool("ffmpeg"))))
        if check:
            result["gpuReady"] = [e for e in result["hardware"] if codecs.acceleration_test(result["path"], e)]
        return result


def engine():
    try:
        manager = Manager()
        if manager.state["enabled"]:
            return details(manager.selected())["path"]
    except (ValueError, OSError, KeyError, TypeError):
        pass
    return common.tool("ffmpeg")


def handle(req):
    action = req.get("action", "status")
    if action != "status":
        forget_cache()
    result = dict(action=action, ok=False)
    try:
        manager = Manager()
        if action == "inspect":
            result["candidate"] = inspect(req["path"])
        elif action not in ("check", "status"):
            manager.change(action, req)
        result.update(manager.status(action == "check"))
        result["ok"] = result["healthy"]
    except common.Cancelled:
        raise
    except Exception as exc:
        # Re-read committed state, never report a failed transaction as active.
        try:
            result.update(Manager().status())
        except common.Cancelled:
            raise
        except Exception:
            result.update(enabled=False, source="base", healthy=False, bundled=False, managed=False,
                          path="", sha256="", version="", size=0, audio=[], video=[], hardware=[], image=[])
        result["message"] = str(exc) or type(exc).__name__
    return result
