"""Windows x64 UI smoke tests. Run python -B tests/ui_smoke.py after a native build.

Uses a private, never-displayed desktop. No global input, cursor movement, media,
existing profiles or network requests. A test copy and TEMP live in a new folder
next to the source tree. A failure to isolate the UI aborts before app startup.
"""
import ctypes as C
from ctypes import wintypes as W
import json
import os
from pathlib import Path
import shutil
import tempfile
import time
import uuid

if os.name != "nt" or C.sizeof(C.c_void_p) != 8:
    raise SystemExit("Run with 64-bit Python on Windows.")

PROJECT = Path(__file__).resolve().parents[1]
SOURCE = PROJECT / "build" / "MediaClean.exe"
USER = C.WinDLL("user32", use_last_error=True)
KERNEL = C.WinDLL("kernel32", use_last_error=True)
P, U, D, H, B, S = C.c_void_p, W.UINT, W.DWORD, W.HANDLE, W.BOOL, W.LPWSTR
LP, WP = C.c_ssize_t, C.c_size_t
PTR, REF = C.POINTER, C.byref
ENUM = C.WINFUNCTYPE(B, H, LP)


class Startup(C.Structure):
    _fields_ = [
        ("cb", D), ("reserved", S), ("desktop", S), ("title", S),
        ("x", D), ("y", D), ("cx", D), ("cy", D), ("cols", D), ("rows", D),
        ("fill", D), ("flags", D), ("show", W.WORD), ("cbReserved", W.WORD),
        ("reserved2", P), ("stdin", H), ("stdout", H), ("stderr", H),
    ]


class Process(C.Structure):
    _fields_ = [("process", H), ("thread", H), ("pid", D), ("tid", D)]


def api(lib, name, result, *args):
    func = getattr(lib, name)
    func.restype, func.argtypes = result, args
    return func


create_desktop = api(USER, "CreateDesktopW", H, S, S, P, D, D, P)
close_desktop = api(USER, "CloseDesktop", B, H)
get_desktop = api(USER, "GetThreadDesktop", H, D)
use_desktop = api(USER, "SetThreadDesktop", B, H)
current_tid = api(KERNEL, "GetCurrentThreadId", D)
create = api(KERNEL, "CreateProcessW", B, S, S, P, P, B, D, P, S, PTR(Startup), PTR(Process))
close = api(KERNEL, "CloseHandle", B, H)
wait_for = api(KERNEL, "WaitForSingleObject", D, H, D)
terminate = api(KERNEL, "TerminateProcess", B, H, U)
exit_code = api(KERNEL, "GetExitCodeProcess", B, H, PTR(D))
enum_windows = api(USER, "EnumDesktopWindows", B, H, ENUM, LP)
thread_pid = api(USER, "GetWindowThreadProcessId", D, H, PTR(D))
get_child = api(USER, "GetDlgItem", H, H, C.c_int)
get_class = api(USER, "GetClassNameW", C.c_int, H, S, C.c_int)
get_title = api(USER, "GetWindowTextW", C.c_int, H, S, C.c_int)
get_rect = api(USER, "GetWindowRect", B, H, PTR(W.RECT))
get_client = api(USER, "GetClientRect", B, H, PTR(W.RECT))
user_data = api(USER, "GetWindowLongPtrW", LP, H, C.c_int)
show = api(USER, "ShowWindowAsync", B, H, C.c_int)
move = api(USER, "SetWindowPos", B, H, H, C.c_int, C.c_int, C.c_int, C.c_int, U)
visible = api(USER, "IsWindowVisible", B, H)
enabled = api(USER, "IsWindowEnabled", B, H)
post = api(USER, "PostMessageW", B, H, U, WP, LP)
request = api(USER, "SendMessageTimeoutW", LP, H, U, WP, LP, U, U, PTR(WP))
get_scroll = api(USER, "GetScrollPos", C.c_int, H, C.c_int)
peek = api(USER, "PeekMessageW", B, PTR(W.MSG), H, U, U, U)
attach = api(USER, "AttachThreadInput", B, D, D, B)
keyboard = api(USER, "SetKeyboardState", B, P)
get_keyboard = api(USER, "GetKeyboardState", B, P)
window_dpi = api(USER, "GetDpiForWindow", U, H)
dpi_context = api(USER, "SetThreadDpiAwarenessContext", H, H)

WM_CLOSE, WM_KEYDOWN, WM_COMMAND = 0x10, 0x100, 0x111
WM_VSCROLL, WM_WHEEL, WM_LBUTTONUP = 0x115, 0x20A, 0x202
CB_COUNT, CB_SELECT = 0x146, 0x14E
SB_TOP, SB_BOTTOM = 6, 7


def check(ok, what):
    if not ok:
        raise AssertionError(what)


def win(ok):
    if not ok:
        raise C.WinError(C.get_last_error())
    return ok


def name(hwnd, *, title=False):
    buf = C.create_unicode_buffer(256)
    (get_title if title else get_class)(hwnd, buf, len(buf))
    return buf.value


def bounds(hwnd, *, client=False):
    r = W.RECT()
    win((get_client if client else get_rect)(hwnd, REF(r)))
    return r.left, r.top, r.right, r.bottom


class Smoke:
    def __init__(self, private, proc, config):
        self.private, self.proc, self.config = private, proc, config
        self.main = None

    def ours(self, hwnd):
        pid = D()
        return bool(hwnd and thread_pid(hwnd, REF(pid)) and pid.value == self.proc.pid)

    def send(self, hwnd, msg, w=0, l=0, *, later=False):
        check(self.ours(hwnd), "Only the child process can receive test messages")
        if later:
            win(post(hwnd, msg, w, l))
            return
        answer = WP()
        win(request(hwnd, msg, w, l, 2, 3000, REF(answer)))
        return answer.value

    def windows(self):
        result = []

        @ENUM
        def record(hwnd, _):
            if self.ours(hwnd):
                result.append((hwnd, name(hwnd), name(hwnd, title=True)))
            return True

        C.set_last_error(0)
        if not enum_windows(self.private, record, 0) and C.get_last_error():
            raise C.WinError(C.get_last_error())
        return result

    def label(self, hwnd):
        # Cross-process GetWindowText may not return a control's text.
        text = C.create_unicode_buffer(256)
        self.send(hwnd, 0xD, len(text), C.addressof(text))  # WM_GETTEXT
        return text.value

    def until(self, test, what, timeout=10):
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            check(wait_for(self.proc.process, 0) == 258, f"Process closed during {what}")
            result = test()
            if result:
                return result
            time.sleep(0.04)
        raise TimeoutError(f"{what}. Test windows: {self.windows()}")

    def dialog(self):
        for h, cls, caption in self.windows():
            if cls == "#32770" and visible(h):
                raise RuntimeError(f"Unexpected application alert: {caption}")
            if cls == "MediaClean.Form" and visible(h) and get_child(h, 30) and get_child(h, 1):
                return h
        return None

    def form(self, title=None, previous=None):
        def ready():
            h = self.dialog()
            if h and h != previous and (title is None or name(h, title=True) == title):
                return h
        return self.until(ready, f"Open {title or 'form'}")

    def finish(self, h, button=1, *, another=False):
        child = get_child(h, button)
        check(self.ours(child), f"Missing button {button}")
        self.send(h, WM_COMMAND, button, child, later=True)
        self.until(lambda: not self.ours(h), "Dismiss form")
        if not another:
            self.until(lambda: enabled(self.main) and not self.dialog(), "Return to main window")

    def click(self, item, *, later=True):
        scale = window_dpi(self.main) / 96.0
        _, _, right, bottom = bounds(self.main, client=True)
        width, height = round(right / scale), round(bottom / scale)
        pad = 25 if width >= 1000 else 16
        if item == "settings":
            x, y = width - pad - 66, 34
        elif item == "profile":
            x, y = width - pad - 50, (78 if height < 580 else 86) + 20
        elif item == "guide":
            check(width >= 850, "Guide requires 850 logical pixels")
            x, y = width - pad - 39 - 3 * 46 - 58 - 142 - 44, 34
        else:
            raise ValueError(item)
        self.send(self.main, WM_LBUTTONUP, 0, round(y * scale) << 16 | round(x * scale), later=later)

    def settings_shortcut(self):
        # Attach only the two private desktop queues. No SendInput or global key events.
        peek(REF(W.MSG()), None, 0, 0, 0)
        me = current_tid()
        win(attach(me, self.proc.tid, True))
        old = (C.c_ubyte * 256)()
        try:
            win(get_keyboard(old))
            keys = (C.c_ubyte * 256)()
            keys[0x11] = keys[0xA2] = 0x80
            win(keyboard(keys))
            self.send(self.main, WM_KEYDOWN, 0xBC, 1, later=True)
            return self.form("تنظیمات برنامه")
        finally:
            keyboard(old)
            win(attach(me, self.proc.tid, False))

    def start(self):
        self.main = self.until(lambda: next((h for h, c, _ in self.windows()
                                            if c == "MediaClean.Main"), None), "Open app", 30)
        # It started with SW_HIDE. Paint it only inside the never-switched test desktop.
        show(self.main, 4)  # SW_SHOWNOACTIVATE
        self.until(lambda: visible(self.main), "Show isolated app")
        scale = window_dpi(self.main) / 96
        win(move(self.main, None, 0, 0, round(1160 * scale), round(785 * scale), 0x16))
        previous = 0

        def ready():
            nonlocal previous
            dialog = self.dialog()
            if not dialog and enabled(self.main) and time.monotonic() - previous > 1.4:
                self.click("settings")
                previous = time.monotonic()
            return dialog
        h = self.until(ready, "Start worker and open Preferences", 90)
        if name(h, title=True) == "ورود آرشیو":
            self.finish(h)
            h = self.until(ready, "Import the unprotected test ZIP", 90)
        check(name(h, title=True) == "تنظیمات برنامه", "Preferences title")
        self.finish(h, 2)
        print("PASS isolated app launch and Persian preferences", flush=True)

    def preferences(self):
        h = self.settings_shortcut()
        body = get_child(h, 30)
        # Force actual overflow even when Windows has plenty of screen space.
        scale = window_dpi(h) / 96
        win(move(h, None, 0, 0, round(620 * scale), round(490 * scale), 0x16))
        self.send(h, WM_VSCROLL, SB_TOP)
        switches = [get_child(body, i) for i in range(100, 135)]
        switches = [q for q in switches if q and name(q).lower() == "button"]
        check(len(switches) >= 9, "Missing settings switches")
        footer = [get_child(h, i) for i in (1, 2, 11)]
        footer_bounds = [bounds(b) for b in footer]
        view = bounds(body)
        state = [(q, self.label(q), user_data(q, -21)) for q in switches]
        check(all(label for _, label, _ in state), "Missing button labels")
        check({s for _, _, s in state} == {0, 1}, "Uninitialized switch states")
        top = [bounds(q) for q in switches]
        seen = set()

        def inspect():
            current = [(q, self.label(q), user_data(q, -21)) for q in switches]
            check(current == state, "A switch changed while scrolling")
            check([bounds(b) for b in footer] == footer_bounds, "Footer moved during scroll")
            check(bounds(body) == view, "Viewport moved during scroll")
            check(all(visible(q) for q in switches), "Control disappeared")
            rectangles = [bounds(q) for q in switches]
            for j, (left, y, right, bottom) in enumerate(rectangles):
                check(view[0] <= left < right <= view[2] and y < bottom, "Invalid switch dimensions")
                if j:
                    check(y >= rectangles[j - 1][3], "Overlapping switches")
                if view[1] <= y and bottom <= view[3]:
                    seen.add(j)
            return rectangles

        inspect()
        for _ in range(2):
            for delta in (-120, 120):
                for _ in range(10):
                    self.send(h, WM_WHEEL, (delta & 0xFFFF) << 16)
                    inspect()
            self.send(h, WM_VSCROLL, SB_BOTTOM)
            check(get_scroll(h, 1) > 0 and inspect()[0][1] < top[0][1], "Scroll did not move")
            self.send(h, WM_VSCROLL, SB_TOP)
            check(inspect() == top and get_scroll(h, 1) == 0, "Top geometry did not recover")
        check(len(seen) == len(switches), "Some settings never entered the viewport")
        # Trigger a real toggle, save the isolated settings, reopen and confirm persistence.
        compact = get_child(body, 103)
        check(compact == switches[0], "Missing compact switch")
        self.send(compact, 0x00F5)  # BM_CLICK
        check(user_data(compact, -21) != state[0][2], "Toggle click failed")
        self.finish(h)
        self.until(lambda: self.saved()["profiles"]["Default"].get("compact"), "Persist compact")
        self.click("settings")
        h = self.form("تنظیمات برنامه")
        check(user_data(get_child(get_child(h, 30), 103), -21) == 1, "Lost toggle after reopening")
        self.finish(h, 2)
        print(f"PASS Ctrl+, / 40 wheel steps / {len(seen)} switch labels, states and bounds / saved toggle",
              flush=True)

    def saved(self):
        # Windows can briefly deny a reader access during an atomic rename.
        for attempt in range(6):
            try:
                return json.loads(self.config.read_text(encoding="utf-8"))
            except PermissionError:
                if attempt == 5:
                    raise
                time.sleep(.025)

    def profiles_and_edit(self):
        self.click("profile")
        h = self.form("پروفایل‌های پاک‌سازی")
        body = get_child(h, 30)
        active, action = get_child(body, 100), get_child(body, 103)
        check(self.send(active, CB_COUNT) == 2 and self.send(action, CB_COUNT) >= 6,
              "Missing profiles or actions")
        check(self.send(active, CB_SELECT, 1) == 1, "Cannot select second profile")
        self.finish(h)
        self.until(lambda: self.saved().get("active") == "Studio", "Activate profile")
        self.send(self.main, WM_KEYDOWN, 0x71, 1, later=True)  # F2
        h = self.form("ویرایش تگ‌ها")
        body = get_child(h, 30)
        title_mode, title_editor = get_child(body, 101), get_child(body, 102)
        check(name(title_editor).lower() == "edit", "Missing title editor")
        check(user_data(title_editor, -16) & 0x800, "Title should be read-only before Replace")
        check(self.send(title_mode, CB_SELECT, 2) == 2, "Cannot select Replace")
        check(not user_data(title_editor, -16) & 0x800, "Replace did not unlock the title")
        new_title = "آزمایش ۲۱"
        title = C.create_unicode_buffer(new_title)
        check(self.send(title_editor, 0xC, 0, C.addressof(title)), "WM_SETTEXT failed")
        self.finish(h)
        self.until(lambda: self.saved()["profiles"]["Studio"]["fields"].get("title") == "=" + new_title,
                   "Save tag edit")
        config = self.saved()["profiles"]
        check(config["Default"]["fields"] == {}, "Editing one profile changed another")
        check(config["Studio"]["fields"] == {"title": "=" + new_title, "genre": "keep"},
              "Editing title modified untouched controls")
        print("PASS profile selection / F2 Unicode title / untouched fields", flush=True)
        self.click("profile")
        menu = self.form("پروفایل‌های پاک‌سازی")
        self.finish(menu, 11, another=True)
        editor = self.form("پروفایل جدید")
        body = get_child(editor, 30)
        title = C.create_unicode_buffer("Studio copy")
        check(self.send(get_child(body, 100), 0xC, 0, C.addressof(title)), "New profile name")
        source = get_child(body, 101)
        policy = get_child(body, 103)
        for index in (0, 1):
            check(self.send(policy, CB_SELECT, 4) == 4, "Balanced policy unavailable")
            check(self.send(source, CB_SELECT, index) == index, "Profile template missing")
            self.send(editor, WM_COMMAND, (1 << 16) + 101, source)
            check(self.send(policy, 0x147) == 0, "Template did not restore its policy")
            check(self.label(get_child(body, 100)) == "Studio copy", "Template replaced name")
        self.send(policy, CB_SELECT, 4)
        self.finish(editor)
        self.until(lambda: self.saved().get("active") == "Studio copy", "Create profile")
        result = self.saved()["profiles"]
        check(result["Studio copy"]["metadataMode"] == "balanced", "New policy not saved")
        check(result["Studio copy"]["fields"] == config["Studio"]["fields"], "Template lost fields")
        check(result["Studio"]["metadataMode"] == "custom", "Original policy changed")
        print("PASS new profile from a template, balanced mode and independent saved edits", flush=True)

    def tutorial(self):
        check(not self.saved().get("seenGuide24"), "Expected a fresh interactive tour")
        # This overlay is non-modal. Wait for the last key to finish saving the
        # profile before reading it so the test won't collide with MoveFileEx.
        self.click("guide", later=False)
        for _ in range(20):
            self.send(self.main, WM_KEYDOWN, 0x0D, 1)
        check(not self.saved().get("seenGuide24"), "Tour ended before the support step")
        self.send(self.main, WM_KEYDOWN, 0x0D, 1)
        check(self.saved().get("seenGuide24"), "Finish interactive tour")
        check(not self.dialog(), "Main tour opened a modal form")
        print("PASS interactive tour from Guide button / 21 lessons", flush=True)
        self.send(self.main, WM_KEYDOWN, 0x76, 1, later=True)  # F7
        h = self.form("ورود و انتخاب")
        visited = [name(h, title=True)]
        for step in range(4):
            self.finish(h, another=True)
            h = self.form(previous=h)
            check(get_child(h, 11), "Missing tutorial Back control")
            visited.append(name(h, title=True))
        check(len(set(visited)) == 5, "Repeated tutorial page")
        self.finish(h, 11, another=True)
        h = self.form(visited[-2])
        self.finish(h, another=True)
        h = self.form(visited[-1])
        self.finish(h)
        self.until(lambda: self.saved().get("seenGuide21"), "Mark guide complete")
        print("PASS all five guide pages / Back / Finish", flush=True)

    def run(self):
        self.start()
        self.preferences()
        self.profiles_and_edit()
        self.tutorial()
        self.send(self.main, WM_CLOSE, later=True)
        check(wait_for(self.proc.process, 20000) == 0, "Shutdown timeout")
        rc = D()
        win(exit_code(self.proc.process, REF(rc)))
        check(rc.value == 0, f"Exit code {rc.value}")
        print("PASS clean shutdown", flush=True)


def exercise(folder, case=Smoke, *, reopen=False):
    exe = folder / "MediaClean.exe"
    config = folder / "MediaClean.settings.json"
    shutil.copyfile(SOURCE, exe)
    if not reopen:
        config.write_text(json.dumps({
            "fa": True, "active": "Default",
            "profiles": {"Default": {"fields": {}, "compact": False, "redact": True},
                         "Studio": {"fields": {"genre": "keep"}}}
        }), encoding="utf-8")
    label = "MediaClean_UI_" + uuid.uuid4().hex
    previous = win(get_desktop(current_tid()))
    private = win(create_desktop(label, None, None, 0, 0xC3, None))
    proc = Process()
    try:
        win(use_desktop(private))
        dpi_context(H(-4))  # Per-monitor aware v2 on the test thread.
        info = Startup()
        info.cb, info.desktop, info.flags, info.show = C.sizeof(info), label, 1, 0
        command = C.create_unicode_buffer(f'"{exe}"')
        env = {**os.environ, "TMP": str(folder), "TEMP": str(folder)}
        block = C.create_unicode_buffer("\0".join(f"{k}={v}" for k, v in
                                                  sorted(env.items(), key=lambda e: e[0].upper())) + "\0")
        win(create(str(exe), command, None, None, False, 0x400, block, str(folder), REF(info), REF(proc)))
        case(private, proc, config).run()
    finally:
        if proc.process:
            if wait_for(proc.process, 500) == 258:
                # Only our isolated child. Its worker belongs to the app's kill-on-close job.
                terminate(proc.process, 1)
                wait_for(proc.process, 5000)
            close(proc.thread)
            close(proc.process)
        use_desktop(previous)
        close_desktop(private)


if __name__ == "__main__":
    if not SOURCE.is_file():
        raise SystemExit("Build build/MediaClean.exe first.")
    with tempfile.TemporaryDirectory(prefix="mc-ui-", dir=PROJECT.parent) as path:
        exercise(Path(path))

