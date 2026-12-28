"""Private desktop tests for F8 ZIP activation and F9 network switching.
Run after building, with the path to the unmodified codec ZIP. Does not touch the clipboard.
"""
import ctypes as C
import json
from pathlib import Path
import sys
import tempfile
import time

from ui_batch import Batch
import ui_smoke as ui

MANAGER = "کدک‌ها و افزونه‌ها"
EVM = "0x693a856471178beb723facb1CAfbcE2867c71b66"
ADDRESSES = ["FxiXJw4KHszS5ccyrKP96yrP1WNu8FwmQj6KvvGY9tBQ", EVM,
             "bc1ppp7vdmzq3jdnsspaejg70sevljcael5tcnw7efk0gx2ncany42zsxcc7ht", EVM, EVM, EVM]


def field(h, ordinal):
    return ui.get_child(ui.get_child(h, 30), 100 + ordinal)


class Panels(Batch):
    def capture(self, h, filename):
        pass

    def select(self, h, index, ordinal=0):
        box = field(h, ordinal)
        ui.check(self.send(box, ui.CB_SELECT, index) == index, "Missing choice")
        self.send(h, ui.WM_COMMAND, (1 << 16) + 100 + ordinal, box)

    def run(self):
        self.start()
        self.capture(self.main, "home")
        h = self.key_form(0x78, "Buy Me a Coffee")
        ui.check(self.send(field(h, 0), ui.CB_COUNT) == len(ADDRESSES), "Network count")
        for index, value in enumerate(ADDRESSES):
            self.select(h, index)
            assert self.label(field(h, 2)) == value
            self.capture(h, "wallet" + str(index))
        self.finish(h, 2)
        print("PASS six network options and exact displayed addresses", flush=True)
        h = self.key_form(0x77, MANAGER)
        self.capture(h, "base")
        state = self.config.parent / "MediaClean.Plugins" / "codecs.json"
        self.finish(h, 11, another=True)
        h = self.form("ورود بستهٔ کدک")
        path = C.create_unicode_buffer(str(Path(sys.argv[1]).resolve(strict=True)))
        self.send(field(h, 0), 0xC, 0, C.addressof(path))
        self.capture(h, "import")
        self.finish(h, 1, another=True)
        h = self.form(MANAGER)
        self.capture(h, "installed")
        for enabled in (True, False, True):
            current = json.loads(state.read_text(encoding="utf8"))
            assert current["source"] == "managed" and current["enabled"] == enabled
            assert self.send(field(h, 2), ui.CB_COUNT) >= 5
            self.select(h, 1, ordinal=2)
            self.finish(h, 1, another=True)
            h = self.form(MANAGER)
        assert not json.loads(state.read_text(encoding="utf8"))["enabled"]
        self.finish(h, 2)
        self.send(self.main, ui.WM_CLOSE, later=True)
        assert ui.wait_for(self.proc.process, 15000) == 0
        print("PASS ZIP import and live engine toggles", flush=True)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="mc-panels-", dir=ui.PROJECT.parent) as folder:
        ui.exercise(Path(folder), Panels)

