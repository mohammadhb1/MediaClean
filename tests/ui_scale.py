"""Exercise each app zoom on a private desktop. Never changes the OS display settings."""
from pathlib import Path
import ctypes as C
import tempfile
import time
import ui_smoke as ui


class Memory(C.Structure):
    _fields_ = [("size", ui.D), ("faults", ui.D)] + [
        (k, C.c_size_t) for k in ("peak", "working", "a", "b", "c", "d", "e", "f")]


class Display(ui.Smoke):
    def run(self):
        self.start()
        counters = Memory()
        counters.size = C.sizeof(counters)
        get_memory = ui.api(C.WinDLL("psapi"), "GetProcessMemoryInfo", C.c_int, ui.P, ui.P, ui.D)
        ui.win(get_memory(self.proc.process, ui.REF(counters), counters.size))
        print("UI working set MiB", round(counters.working / 1048576, 1), "Windows DPI", ui.window_dpi(self.main), flush=True)
        for index, zoom in enumerate((100, 110, 125, 150)):
            h = self.settings_shortcut()
            control = ui.get_child(ui.get_child(h, 30), 102)
            assert self.send(control, ui.CB_SELECT, index) == index
            self.finish(h)
            h = self.settings_shortcut()
            body = ui.get_child(h, 30)
            assert self.send(ui.get_child(body, 102), 0x147) == index
            switches = [ui.get_child(body, i) for i in range(100, 135)]
            switches = [q for q in switches if q and ui.name(q).lower() == "button"]
            assert len(switches) >= 9
            def states():
                return [(self.label(q), ui.user_data(q, -21)) for q in switches]
            initial = states()
            start = time.perf_counter()
            for delta in (-120, 120):
                for _ in range(10):
                    self.send(h, ui.WM_WHEEL, (delta & 0xffff) << 16)
                    rectangles = [ui.bounds(q) for q in switches]
                    assert all(a[3] <= b[1] for a,b in zip(rectangles, rectangles[1:]))
                    assert all(ui.visible(q) for q in switches)
            assert initial == states()
            print("PASS", zoom, "percent, 20 wheel messages and geometry checks in", round(time.perf_counter() - start, 3), "s", flush=True)
            self.finish(h, 2)
        self.send(self.main, ui.WM_CLOSE, later=True)
        assert ui.wait_for(self.proc.process, 20000) == 0


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="mc-zoom-",dir=ui.PROJECT.parent) as folder:
        ui.exercise(Path(folder), case=Display)
