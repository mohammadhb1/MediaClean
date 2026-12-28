"""Verify the cover clipboard on a disposable noninteractive Windows window station.

A separate desktop alone shares the station's clipboard. Require a private station
AND a private desktop and validate both identities before the copy button is used.
Run as an independent Python process. Does not read or alter the user's clipboard.
Use --preview-only to test the worker's full-size RGBA image without invoking
any clipboard operations, even if creating window stations is prohibited.
"""
import argparse
import ctypes as C
from io import BytesIO
import json
import os
from pathlib import Path
import shutil
import tempfile
import time
import uuid

from mutagen.id3 import APIC, ID3
from PIL import Image

from clipboard_buffers import artwork, verify
import packaged_checks
import ui_batch
import ui_smoke as ui


station = ui.api(ui.USER, "GetProcessWindowStation", ui.H)
create_station = ui.api(ui.USER, "CreateWindowStationW", ui.H, ui.S, ui.D, ui.D, ui.P)
use_station = ui.api(ui.USER, "SetProcessWindowStation", ui.B, ui.H)
close_station = ui.api(ui.USER, "CloseWindowStation", ui.B, ui.H)
object_property = ui.api(ui.USER, "GetUserObjectInformationW", ui.B,
                         ui.H, ui.D, ui.P, ui.D, ui.P)
open_clip = ui.api(ui.USER, "OpenClipboard", ui.B, ui.H)
close_clip = ui.api(ui.USER, "CloseClipboard", ui.B)
owner = ui.api(ui.USER, "GetClipboardOwner", ui.H)
register = ui.api(ui.USER, "RegisterClipboardFormatW", ui.U, ui.S)
read_clip = ui.api(ui.USER, "GetClipboardData", ui.H, ui.U)
size = ui.api(ui.KERNEL, "GlobalSize", C.c_size_t, ui.H)
lock = ui.api(ui.KERNEL, "GlobalLock", ui.P, ui.H)
unlock = ui.api(ui.KERNEL, "GlobalUnlock", ui.B, ui.H)


def object_name(handle):
    name = C.create_unicode_buffer(256)
    ui.win(object_property(handle, 2, name, C.sizeof(name), None))
    return name.value


def assert_private(expected):
    current = ui.win(station())
    ui.check(object_name(current) == expected and expected.startswith("MC_ClipStation_"),
             "Refusing clipboard access outside the dedicated test station")
    flags = (ui.D * 3)()
    ui.win(object_property(current, 1, ui.REF(flags), C.sizeof(flags), None))
    ui.check(not flags[2] & 1, "Refusing clipboard access on a visible station")


def payload(fmt):
    handle = ui.win(read_clip(fmt))
    n = size(handle)
    ui.check(0 < n < 12 * 1024 * 1024, "Unexpected clipboard size")
    data = ui.win(lock(handle))
    try:
        return C.string_at(data, n)
    finally:
        unlock(handle)


class Preview(ui_batch.Batch):
    def load(self, reference):
        self.start()
        self.scale = ui.window_dpi(self.main) / 96
        _, _, w, h = ui.bounds(self.main, client=True)
        self.width, self.height = round(w/self.scale), round(h/self.scale)
        self.row(0)
        time.sleep(.7)
        self.point(170, 235)
        path = self.until(lambda: next(self.config.parent.rglob("full-cover-*.png"), None),
                          "Full-size image", 15)
        time.sleep(.6)
        with Image.open(path) as rendered:
            ui.check(rendered.size == reference.size and rendered.mode == "RGBA",
                     "Unexpected worker output size")
            ui.check(rendered.tobytes() == reference.tobytes(), "Decoded artwork changed")
        print("PASS full-size viewer request and worker RGBA image", flush=True)

    def shutdown(self):
        self.send(self.main, ui.WM_CLOSE, later=True)
        ui.check(ui.wait_for(self.proc.process, 20000) == 0, "Application shutdown")

    def run(self):
        self.load(artwork())
        self.shutdown()


class Copy(Preview):
    def run(self, label, reference):
        self.load(reference)
        assert_private(label)
        child_desktop = object_name(ui.win(ui.get_desktop(self.proc.tid)))
        ui.check(child_desktop == object_name(self.private), "Unexpected child desktop")
        ui.check(any(hwnd == self.main for hwnd, _, _ in self.windows()),
                 "Test window is not on our private desktop")
        ui.check(not owner(), "Clipboard already has an owner on the new station")
        self.point(self.width - 75, self.height - 37)
        self.until(lambda: owner() == self.main, "Clipboard owned by isolated app")
        assert_private(label)
        ui.win(open_clip(None))
        try:
            ui.check(owner() == self.main, "Unexpected clipboard owner")
            png = payload(register("PNG"))
            bitmap = payload(17)  # CF_DIBV5
        finally:
            ui.win(close_clip())
        verify(reference, png, bitmap)
        print("PASS isolated PNG and DIBV5 clipboard, full resolution, RGB, alpha and orientation")
        self.shutdown()


def exercise(folder, preview_only):
    ref = artwork()
    png = BytesIO()
    ref.save(png, "PNG")
    src = folder / "cover.mp3"
    src.write_bytes(packaged_checks.make(3))
    tags = ID3(src)
    tags.delall("APIC")
    tags.add(APIC(type=3, mime="image/png", data=png.getvalue()))
    tags.save(src)
    if preview_only:
        ui_batch.exercise(folder, [src], Preview)
        return
    exe = folder / "MediaClean.exe"
    cfg = folder / "MediaClean.settings.json"
    shutil.copyfile(ui.SOURCE, exe)
    cfg.write_text(json.dumps(dict(fa=True, profiles={"Default": {"autoOpen": False}})),
                   encoding="utf-8")
    old_station = ui.win(station())
    old_desktop = ui.win(ui.get_desktop(ui.current_tid()))
    label = "MC_ClipStation_" + uuid.uuid4().hex
    desk = "MC_Desktop_" + uuid.uuid4().hex
    try:
        private = ui.win(create_station(label, 1, 0x0000012F, None))
    except PermissionError:
        print("SKIP private window station creation denied. No clipboard access attempted.")
        return
    desktop = None
    proc = ui.Process()
    try:
        ui.win(use_station(private))
        assert_private(label)
        desktop = ui.win(ui.create_desktop(desk, None, None, 0, 0xC3, None))
        ui.win(ui.use_desktop(desktop))
        ui.dpi_context(ui.H(-4))
        startup = ui.Startup()
        startup.cb = C.sizeof(startup)
        startup.flags = 1  # STARTF_USESHOWWINDOW
        startup.desktop = label + "\\" + desk
        env = {**os.environ, "TMP": str(folder), "TEMP": str(folder)}
        block = C.create_unicode_buffer("\0".join(f"{k}={v}" for k, v in
                                                 sorted(env.items(),key=lambda e:e[0].upper()))+"\0")
        command = C.create_unicode_buffer(f'"{exe}" "{src}"')
        ui.win(ui.create(str(exe), command, None, None, False, 0x400, block, str(folder),
                         ui.REF(startup), ui.REF(proc)))
        Copy(desktop, proc, cfg).run(label, ref)
    finally:
        if proc.process:
            if ui.wait_for(proc.process, 500) == 258:
                ui.terminate(proc.process, 1)
                ui.wait_for(proc.process, 5000)
            ui.close(proc.thread)
            ui.close(proc.process)
        ui.win(use_station(old_station))
        ui.win(ui.use_desktop(old_desktop))
        if desktop:
            ui.close_desktop(desktop)
        close_station(private)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preview-only", action="store_true")
    parser.add_argument("--exe", type=Path)
    args = parser.parse_args()
    if args.exe:
        ui.SOURCE = args.exe.resolve()
    with tempfile.TemporaryDirectory(prefix="mc-clipboard-", dir=ui.PROJECT.parent) as tmp:
        exercise(Path(tmp), args.preview_only)
