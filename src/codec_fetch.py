"""Fetch only the published Windows AMD64 wheel, after per-request approval."""
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit
from time import monotonic

import codec_manager
import common
from win_http import transfer

SOURCE = "https://files.pythonhosted.org/packages/2c/c6/fa760e12a2483469e2bf5058c5faff664acf66cadb4df2ad6205b016a73d/imageio_ffmpeg-0.6.0-py3-none-win_amd64.whl"


def download(req):
    try:
        if req.get("confirmed") is not True:
            raise ValueError("Explicit approval required")
        with TemporaryDirectory(dir=common.ctl.base) as tmp:
            wheel = Path(tmp) / "imageio_ffmpeg.whl"
            deadline = monotonic() + 180
            with wheel.open("xb") as target:
                def write(data):
                    common.ctl.check()
                    if monotonic() > deadline:
                        raise TimeoutError("Codec download timed out")
                    target.write(data)

                size = transfer(urlsplit(SOURCE), "GET", "", None, write, codec_manager.WHEEL_SIZE)
            if size != codec_manager.WHEEL_SIZE:
                raise ValueError("Incomplete download")
            # Same checks, staged installation and rollback as offline import.
            result = codec_manager.handle({"action": "import", "path": str(wheel)})
    except common.Cancelled:
        raise
    except Exception as exc:
        result = codec_manager.handle({"action": "status"})
        result.update(ok=False, message=str(exc))
    result["action"] = "download"
    return result

