"""Bounded archive import. Member names never select extraction destinations."""

import re
import shutil
import stat
import subprocess
import tempfile
import threading
import time
import uuid
import zipfile
from pathlib import Path

from common import FLAGS, copyrange, ctl, kind, run, tool
from rules import safe_part


def passwd(s, n=1):
    if "\n" in s or "\r" in s or "\0" in s:
        raise ValueError("Password contains a line break")
    return ((s + "\n") * n).encode("utf8")


def relative(name):
    parts = name.rstrip("/\\").replace("\\", "/").split("/")
    if (
        not parts
        or len(parts) > 75
        or any(
            not p
            or p in {".", ".."}
            or p.rstrip(" .") != p
            or ":" in p
            or any(ord(c) < 32 for c in p)
            or safe_part(p) != p
            for p in parts
        )
    ):
        raise ValueError("Unsafe archive path: " + name[:120])
    return Path(*parts)


def seven_list(p, pw):
    try:
        raw, _ = run(
            [tool("7z"), "l", "-slt", "-ba", "-sccUTF-8", "-bd", "--", p], passwd(pw), seconds=240
        )
    except ValueError:
        raise ValueError("Archive locked or damaged. Check password and parts.")
    items = []
    for r in re.split(r"\n\n+", raw.decode("utf8", "strict").replace("\r", "")):
        d = dict(v.split(" = ", 1) for v in r.splitlines() if " = " in v)
        if "Path" not in d:
            continue
        if d.get("Folder") == "+" or d.get("Attributes", "").startswith("D"):
            continue
        if any(d.get(k) for k in ["Symbolic Link", "Hard Link", "Reparse Point"]):
            raise ValueError("Archive links are blocked")
        items.append((d["Path"], int(d["Size"]), None, d.get("Encrypted") == "+"))
    return items


def seven_out(p, name, size, pw, out):
    with tempfile.TemporaryFile(dir=ctl.base) as err:
        cmd = [tool("7z"), "x", "-y", "-so", "-spd", "-sccUTF-8", "-bd", "--", p, name]
        proc = subprocess.Popen(
            cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=err, creationflags=FLAGS
        )
        timer = threading.Timer(900, proc.kill)
        timer.daemon = True
        timer.start()
        try:
            try:
                proc.stdin.write(passwd(pw))
                proc.stdin.close()
            except OSError:
                pass
            copyrange(proc.stdout, out, size)
            if proc.stdout.read(1) or proc.wait(12) != 0:
                raise ValueError("Archive password or checksum failed")
        finally:
            timer.cancel()
            if proc.poll() is None:
                proc.kill()
                proc.wait()


def unpack(path, pw, cfg, root, prefix=Path(), level=1, budget=None):
    if budget is None:
        budget = [0, 0]
    if level > cfg["depth"]:
        raise ValueError("Nested archive depth limit")
    z = None
    try:
        if path.suffix.lower() == ".zip" and zipfile.is_zipfile(path):
            z = zipfile.ZipFile(path)
            if any(stat.S_ISLNK(i.external_attr >> 16) for i in z.infolist()):
                raise ValueError("Archive symlinks blocked")
            items = [
                (i.filename, i.file_size, i, bool(i.flag_bits & 1))
                for i in z.infolist()
                if not i.is_dir()
            ]
            if any(i.compress_type not in (0, 8, 12, 14) or b for _, n, i, b in items):
                items = seven_list(path, pw)
        else:
            items = seven_list(path, pw)
        seen = set()
        checked = []
        for name, size, info, locked in items:
            if locked and not pw:
                raise ValueError("Password required")
            rel = relative(name)
            if str(rel).casefold() in seen:
                raise ValueError("Duplicate member name: " + str(rel))
            seen.add(str(rel).casefold())
            budget[0] += 1
            budget[1] += size
            if size < 0 or budget[0] > cfg["maxEntries"] or budget[1] > cfg["archiveLimit"] * 1024**3:
                raise ValueError("Archive resource limit")
            checked.append((name, rel, size, info))
        if sum(x[2] for x in checked) > shutil.disk_usage(root).free - 32 * 1024**2:
            raise ValueError("Insufficient temporary disk space")
        # A nested album.zip and a sibling directory album/ are distinct
        # sources. Allocate the nested prefix before flattening their entries.
        reserved = {str(parent).casefold() for _, rel, _, _ in checked for parent in rel.parents}
        reserved.update(str(rel).casefold() for _, rel, _, _ in checked)
        for name, rel, size, info in checked:
            ctl.check()
            if kind(rel) == "other":
                yield None, prefix / rel
                continue
            dest = root / (uuid.uuid4().hex + rel.suffix.lower())
            try:
                with dest.open("xb") as out:
                    if info:
                        with z.open(info) as fd:
                            copyrange(fd, out, size)
                    else:
                        seven_out(path, name, size, pw, out)
                if dest.stat().st_size != size:
                    raise ValueError("Incomplete extraction")
                if kind(rel) == "archive":
                    nested = rel.with_suffix("")
                    n = 1
                    while str(nested).casefold() in reserved:
                        n += 1
                        nested = rel.with_name(f"{rel.stem} ({n})")
                    reserved.add(str(nested).casefold())
                    try:
                        yield from unpack(
                            dest, pw, cfg, root, prefix / nested, level + 1, budget
                        )
                    finally:
                        dest.unlink(missing_ok=True)
                else:
                    yield dest, prefix / rel
            except Exception:
                dest.unlink(missing_ok=True)
                raise
    finally:
        if z:
            z.close()


def build_zip(folder, dest, pw):
    if pw:
        cmd = [
            tool("7z"),
            "a",
            "-tzip",
            "-mx=1",
            "-mem=AES256",
            "-p",
            "-sccUTF-8",
            "-bd",
            "-y",
            "-mtc=off",
            "-mta=off",
            str(dest.absolute()),
            ".",
        ]
        with subprocess.Popen(
            cmd,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            creationflags=FLAGS,
            cwd=folder,
        ) as p:
            try:
                deadline = time.monotonic() + 7200
                secret = passwd(pw, 2)
                while True:
                    ctl.check()
                    try:
                        p.communicate(secret, timeout=0.2)
                        break
                    except subprocess.TimeoutExpired:
                        secret = None
                        if time.monotonic() > deadline:
                            raise TimeoutError("ZIP build timed out")
                if p.returncode:
                    raise ValueError("Cannot write protected ZIP. Check password or free space.")
            finally:
                if p.poll() is None:
                    p.kill()
        with zipfile.ZipFile(dest) as z:
            if not z.infolist() or any(not f.flag_bits & 1 for f in z.infolist() if not f.is_dir()):
                raise ValueError("ZIP encryption verification failed")
        run([tool("7z"), "t", "-bd", "--", dest], passwd(pw), seconds=7200)
    else:
        with zipfile.ZipFile(dest, "w", allowZip64=True) as z:
            for f in folder.rglob("*"):
                ctl.check()
                if not f.is_file():
                    continue
                a = zipfile.ZipInfo(f.relative_to(folder).as_posix())
                a.file_size = f.stat().st_size
                with z.open(a, "w", force_zip64=a.file_size >= 2**31) as out, f.open("rb") as fd:
                    copyrange(fd, out)
        with zipfile.ZipFile(dest) as z:
            for member in z.infolist():
                with z.open(member) as stream:
                    while stream.read(1024 * 1024):
                        ctl.check()
    ctl.check()
