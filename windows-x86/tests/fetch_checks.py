"""Network disabled by default. --live fetches the published AMD64 wheel into a temporary directory."""
import os
import shutil
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

import common
import codec_fetch
import codec_manager


def check(tmp):
    os.environ["MEDIACLEAN_HOME"] = str(tmp)
    common.ROOT = tmp / 'runtime'
    common.ROOT.mkdir()
    shutil.copyfile(Path(os.environ["MEDIACLEAN_TOOLS"]) / 'ffmpeg.exe', common.ROOT / 'ffmpeg.exe')
    shutil.copytree(Path(__file__).resolve().parents[1] / 'tools/codecs', common.ROOT / 'licenses/codec-kit')
    with patch.object(codec_fetch, "transfer") as transfer:
        assert not codec_fetch.download({})["ok"]
        transfer.assert_not_called()
        transfer.return_value = 10
        assert not codec_fetch.download({"confirmed":True})["ok"]
        assert not (tmp / 'MediaClean.Plugins').exists()
    print("PASS no unconfirmed download, truncated response rejected")
    if "--live" in sys.argv:
        info = codec_fetch.download({"confirmed":True})
        assert info["ok"] and info["sha256"] == codec_manager.PACK_HASH, info.get("message")
        assert info["enabled"] and info["source"] == "managed"
        print("PASS direct verified HTTPS install",info["version"])


if __name__=="__main__":
    try:
        with tempfile.TemporaryDirectory(prefix="fetch-",dir=Path(__file__).resolve().parents[2]) as d:
            check(Path(d))
    finally:
        common.ctl.clean()

