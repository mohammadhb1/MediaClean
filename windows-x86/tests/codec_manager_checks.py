"""Exercise the worker protocol with a real offline pack and synthetic inputs.

Use the conversion_checks.py environment plus MEDIACLEAN_CODEC_ZIP for
the locally packaged ZIP and MEDIACLEAN_CODEC_WHEEL for the PyPI wheel.
No user settings or media are read.
"""
import json
import os
import shutil
import tempfile
import wave
import zipfile
from pathlib import Path
from unittest.mock import patch

import common

common.ROOT = Path(os.environ["MEDIACLEAN_TOOLS"]).resolve()

import codec_manager as cm
import convert_codecs as codecs
import worker


def exercise(home, archive, wheel):
    session = worker.Session()
    os.environ["MEDIACLEAN_HOME"] = str(home)
    plugin_dir = home / "MediaClean.Plugins"
    config = plugin_dir / "codecs.json"
    internal = common.tool("ffmpeg")

    def request(action="status", success=True, **args):
        events = []
        with patch.object(worker, "out", lambda **event: events.append(event)):
            session.request(dict(op="codecs", action=action, **args))
        result, = events
        assert result["event"] == "codecs" and result["action"] == action
        assert result["ok"] == success and bool(result["message"]) != success, result
        return result

    base = request()
    assert base["healthy"] and base["source"] == "base" and not base["enabled"]
    assert codecs.engine() == internal and not plugin_dir.exists()
    # Stage the same notices as the portable build, without touching the host runtime.
    runtime = home / "runtime"
    notices = runtime / "licenses" / "codec-kit"
    shutil.copytree(Path(__file__).resolve().parents[1] / "tools" / "codecs", notices)
    shutil.copyfile(internal, runtime / "ffmpeg.exe")
    with patch.object(common, "ROOT", runtime):
        installed = request("import", path=str(wheel))
        exe = Path(installed["path"])
        assert installed["sha256"] == cm.PACK_HASH and codecs.engine() == str(exe)
        assert installed["enabled"] and installed["source"] == "managed" and "mp3" in installed["audio"]
        assert {p.name for p in exe.parent.iterdir()} == {cm.EXE, *cm.NOTICES, "installed.json"}
        for name in cm.NOTICES:
            assert (exe.parent / name).read_bytes() == (notices / name).read_bytes()
        saved = config.read_bytes()
        invalid = home / "changed.WHL"
        shutil.copyfile(wheel, invalid)
        with invalid.open("r+b") as f:
            # Change an otherwise valid wheel without changing its size.
            f.seek(12)
            byte = f.read(1)[0]
            f.seek(12)
            f.write(bytes([byte ^ 1]))
        with patch.object(zipfile, "ZipFile") as parser:
            request("import", False, path=str(invalid))
            invalid.write_bytes(b"wrong wheel")
            request("import", False, path=str(invalid))
            parser.assert_not_called()
        (notices / "COPYING-GPL-3.txt").write_bytes(b"wrong notice")
        request("import", False, path=str(wheel))
        assert config.read_bytes() == saved and codecs.engine() == str(exe)
        assert not list(plugin_dir.glob(".install-*"))
        assert not request("remove")["enabled"] and not exe.exists()
        config.unlink()  # Restore the fresh portable setup for the legacy tests.
    print("PASS wheel import, exact notices, bad license, invalid and modified wheels, no extra files")
    # Emulate the 2.4 portable directory and verify migration without modifying it.
    sibling = home / cm.PACK / cm.EXE
    sibling.parent.mkdir()
    sibling.write_bytes(b"not an approved build")
    assert not request()["bundled"] and codecs.engine() == internal
    sibling.unlink()
    with zipfile.ZipFile(archive) as z, z.open(cm.PACK + "/" + cm.EXE) as src, sibling.open("xb") as out:
        shutil.copyfileobj(src, out)
    assert request()["source"] == "bundled" and codecs.engine() == str(sibling)
    assert request("disable")["source"] == "bundled" and codecs.engine() == internal
    assert request()["enabled"] is False and request("enable")["enabled"]
    print("PASS base, 2.4 discovery and persisted toggle")

    installed = request("import", path=str(archive))
    exe = Path(installed["path"])
    assert installed["source"] == "managed" and installed["sha256"] == cm.PACK_HASH
    assert installed["managed"] and installed["bundled"] and installed["size"] == cm.PACK_SIZE
    assert installed["version"] and all((exe.parent / name).is_file() for name in cm.NOTICES)
    assert "mp3" in installed["audio"] and "hevc" in installed["video"]
    assert "png" in installed["image"] and codecs.engine() == str(exe)
    gpu = request("check")
    assert gpu["gpuTested"] and set(gpu["gpuReady"]) <= set(gpu["hardware"])
    print("PASS ZIP import, retained notices, live encoder probe, GPU ready", gpu["gpuReady"])

    wav = home / "سیگنال.wav"
    with wave.open(str(wav), "wb") as f:
        f.setparams((1, 2, 44100, 0, "NONE", ""))
        f.writeframes(bytes(44100 * 2))
    mp3 = home / "output.mp3"
    codecs.ff(["-i", str(wav), "-c:a", "libmp3lame", str(mp3)])
    assert mp3.stat().st_size > 500 and mp3.read_bytes().startswith(b"ID3")
    print("PASS immediate WAV to MP3 conversion")

    saved = config.read_bytes()
    invalid = home / "invalid.zip"
    for entry in ("../outside.txt", cm.PACK + "/payload.dll", None):
        with zipfile.ZipFile(invalid, "w") as z:
            for name in (cm.EXE, *cm.NOTICES):
                z.writestr(cm.PACK + "/" + name, b"untrusted")
            if entry:
                z.writestr(entry, b"escape")
        request("import", False, path=str(invalid))
        assert codecs.engine() == str(exe) and config.read_bytes() == saved
        assert not (home / "outside.txt").exists() and not list(plugin_dir.glob(".install-*"))
    # Exact expected layout, licenses and size with a different executable.
    with zipfile.ZipFile(archive) as source, zipfile.ZipFile(invalid, "w", zipfile.ZIP_DEFLATED) as z:
        for name in cm.NOTICES:
            name = cm.PACK + "/" + name
            z.writestr(name, source.read(name))
        with z.open(cm.PACK + "/" + cm.EXE, "w") as f:
            for offset in range(0, cm.PACK_SIZE, 1048576):
                f.write(bytes(min(1048576, cm.PACK_SIZE - offset)))
    request("import", False, path=str(invalid))
    assert config.read_bytes() == saved and not list(plugin_dir.glob(".install-*"))
    save = common.writejson

    def fail_commit(path, data):
        if path == config:
            raise PermissionError("Simulated disk error")
        save(path, data)

    with patch.object(common, "writejson", fail_commit):
        request("import", False, path=str(archive))
    assert saved == config.read_bytes() and list(plugin_dir.glob("ffmpeg-*")) == [exe.parent]
    print("PASS rejected malformed packs and failed commit rollback")

    external = home / "FFmpeg-external.exe"
    shutil.copyfile(sibling, external)
    executed = []
    run = common.run

    def trace(cmd, **kwargs):
        executed.append(cmd[0])
        return run(cmd, **kwargs)

    with patch.object(common, "run", trace), patch.object(codecs, "run", trace):
        candidate = request("inspect", path=str(external))["candidate"]
        request("trust", False, path=str(external), sha256=candidate["sha256"])
        request("trust", False, path=str(external), sha256="0"*64, confirmed=True)
        assert str(external) not in executed and saved == config.read_bytes()
    args = dict(path=str(external), sha256=candidate["sha256"], confirmed=True)
    assert request("trust", **args)["source"] == "external" and codecs.engine() == str(external)
    assert request("disable")["enabled"] is False and request("enable")["enabled"]
    assert request("bundled")["source"] == "bundled"
    assert request("trust", **args)["source"] == "external"
    changed = home / "changed.exe"
    shutil.copyfile(internal, changed)
    changed.replace(external)
    assert codecs.engine() == internal and request("check", False)["healthy"] is False
    assert not request("remove")["enabled"] and external.exists()
    assert request("managed")["source"] == "managed"
    print("PASS external confirmation, persisted trust, fallback, tamper detection and unlink")

    extra = exe.parent / "personal.txt"
    extra.write_bytes(b"preserve")
    replacement = Path(request("import", path=str(archive))["path"])
    assert replacement != exe and not exe.exists() and extra.read_bytes() == b"preserve"
    assert not request("remove")["managed"] and not replacement.exists()
    assert not request("remove")["enabled"] and common.digest(sibling) == cm.PACK_HASH
    config.write_text(json.dumps({"other": True}))
    request("import", False, path=str(archive))
    assert json.loads(config.read_text()) == {"other": True} and codecs.engine() == internal
    print("PASS atomic update, managed removal, unrelated files and legacy directory preserved")


if __name__ == "__main__":
    try:
        with tempfile.TemporaryDirectory(prefix="MC-کدک-") as tmp:
            exercise(Path(tmp).resolve(), Path(os.environ["MEDIACLEAN_CODEC_ZIP"]).resolve(strict=True),
                     Path(os.environ["MEDIACLEAN_CODEC_WHEEL"]).resolve(strict=True))
    finally:
        common.ctl.clean()
