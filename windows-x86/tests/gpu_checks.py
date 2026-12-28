"""Try local encoders on two seconds of synthetic video. No user files or playback."""
import os
import subprocess
import tempfile
from pathlib import Path
from unittest.mock import patch

import common

if "MEDIACLEAN_TOOLS" in os.environ:
    common.ROOT = Path(os.environ["MEDIACLEAN_TOOLS"]).resolve()

import convert_codecs as codecs


def check(folder):
    binary = Path(os.environ["MEDIACLEAN_CODECS"]).resolve()
    if not binary.is_file() or not binary.samefile(codecs.engine()):
        raise ValueError("Set MEDIACLEAN_CODECS to your trusted full codec pack")
    source = folder / "synthetic.mp4"
    subprocess.run([binary, "-v", "error", "-nostdin", "-f", "lavfi", "-i",
                    "testsrc2=size=640x360:rate=15:duration=2",
                    "-c:v", "libx264", "-preset", "ultrafast", source],
                   check=True, timeout=30, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    info = codecs.probe(source)
    available = codecs.caps()
    assert info["width"] == 640 and info["height"] == 360
    for codec in ("h264", "hevc", "av1"):
        supported = []
        for encoder in available["hardware"]:
            if not encoder.startswith(codec+"_"):
                continue
            hw = encoder.split("_", 1)[1]
            opts = codecs.options({"format":"mp4", "codec":codec, "hardware":hw})
            if codecs.acceleration_test(str(binary), encoder):
                supported.append(encoder)
                result = codecs.encode(source, folder / f"{encoder}.mp4", opts, info)
                assert result["encoder"] == encoder and result["video"] == [codec]
                print("PASS hardware", encoder)
            else:
                try:
                    codecs.video_encoder(opts)
                except ValueError as exc:
                    assert "GPU" in str(exc)
                    print("UNAVAILABLE", encoder, "explicit selection blocked")
                else:
                    raise AssertionError("Requested GPU did not pass preflight")
        auto = codecs.options({"format":"mp4","codec":codec,"hardware":"auto","speed":"fast"})
        result = codecs.encode(source, folder / f"auto-{codec}.mp4", auto, info)
        assert result["video"] == [codec]
        assert result["encoder"] == (supported[0] if supported else available["enc"][codec])
        print("PASS automatic", codec, result["encoder"], flush=True)

    # Exercise CPU fallback on machines that have functional hardware, too.
    with patch.object(codecs, "acceleration_test", return_value=False):
        opts = codecs.options({"format": "mp4", "codec": "h264", "hardware": "auto"})
        result = codecs.encode(source, folder / "cpu.mp4", opts, info)
        assert result["video"] == ["h264"] and result["encoder"] == available["enc"]["h264"]
        print("PASS automatic CPU fallback with simulated GPU unavailability", flush=True)


if __name__ == "__main__":
    try:
        with tempfile.TemporaryDirectory(dir=common.ctl.base) as tmp:
            check(Path(tmp))
    finally:
        common.ctl.clean()
