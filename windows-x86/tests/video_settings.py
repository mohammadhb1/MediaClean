"""Verify recognized single-message encoder SEI removal and fail-safe settings."""

import subprocess
import tempfile
from pathlib import Path

import rules
import video
from common import ctl

with tempfile.TemporaryDirectory(dir=ctl.base) as root:
    for enc, name in [("libx264", "avc.mp4"), ("libx264", "avc.mkv"), ("libx265", "hevc.mp4")]:
        origin = Path(root) / name
        dest = origin.with_name("clean-" + name)
        args = [
            "ffmpeg",
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            "testsrc2=duration=1:size=128x80:rate=12",
            "-f",
            "lavfi",
            "-i",
            "sine=d=1",
            "-c:v",
            enc,
        ]
        if enc == "libx265":
            args.extend(["-x265-params", "log-level=error:pools=1", "-tag:v", "hvc1"])
        subprocess.run([*args, origin], check=True)
        label = b"x265 (build" if enc == "libx265" else b"x264 - core"
        assert label in origin.read_bytes(), "Need an encoder build that writes settings"
        quality, notes = video.clean(origin, dest, rules.profile(dict(verifyFrames=True)))
        assert label not in dest.read_bytes() and "encoder SEI removed" in quality
        print("PASS", name, quality)
ctl.clean()
