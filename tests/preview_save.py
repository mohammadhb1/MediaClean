"""Exercise the production PNG export routines with a scripted file chooser.

Run on Windows with Pillow and Zig. The test only uses synthetic images in
a temporary folder. No windows are opened and no desktop input is sent.
"""
from pathlib import Path
import subprocess
import sys
import tempfile

from PIL import Image

PROJECT = Path(__file__).resolve().parents[1]

PRELUDE = r"""
#define NOMINMAX
#include <windows.h>
#include <gdiplus.h>
#include <algorithm>
#include <filesystem>
#include <memory>
#include <string>
#include <thread>
#include <vector>
using namespace std;
using namespace Gdiplus;
using w = wstring;
namespace fs = std::filesystem;
static HWND mainWin = nullptr;
static w status, target, suggestion;
static w T(const wchar_t *, const wchar_t *en) { return en; }
static void toast(const w &text) { status=text; }
static unique_ptr<Bitmap> thumb;
static bool busy=false, needsInfo=false, viewingOutput=false, enlarged=false;
static int focusId=3;
struct Info {
    string kind="image";
    int covers=0;
    int value(const string &k, int fallback) const {
        if (k=="id") return 3;
        if (k=="index") return covers-1;
        if (k=="count") return covers;
        return fallback;
    }
    string value(const string &, const char *) const { return kind; }
} info;
static vector<w> pickFiles(HWND, bool, bool, w name, const wchar_t *) {
    suggestion=name;
    return target.empty() ? vector<w>() : vector<w>{target};
}
"""

MAIN = r"""
int main() {
    GdiplusStartupInput input;
    ULONG_PTR token;
    if(GdiplusStartup(&token,&input,nullptr)!=Ok) return 1;
    thumb=loadPixels(L"image.bmp");
    if(!thumb) return 2;
    target=L"تصویر";
    saveVisiblePreview();
    if(status!=L"Saved  •  تصویر.png" || suggestion!=L"Preview-347x211.png") return 3;
    info.kind="video";
    thumb=loadPixels(L"video.bmp");
    target=L"frame.PNG";
    saveVisiblePreview();
    if(status!=L"Saved  •  frame.PNG" || suggestion!=L"Frame-400x225.png") return 4;
    info.kind="music";
    info.covers=2;
    thumb=loadPixels(L"cover.bmp");
    target=L"art.png";
    saveVisiblePreview();
    if(status!=L"Saved  •  art.png" || suggestion!=L"Cover-2-194x141.png") return 5;
    enlarged=true;
    fullCover=loadPixels(L"full.png");
    target=L"big.png";
    saveVisiblePreview();
    if(status!=L"Saved  •  big.png" || suggestion!=L"Cover-2-810x630.png") return 6;
    enlarged=false;
    saveVisiblePreview();
    if(status!=L"Saved  •  big (1).png") return 7;
    target=L"unchanged.jpg";
    saveVisiblePreview();
    target=L"wrong.png";
    focusId=7;
    saveVisiblePreview();
    focusId=3;
    needsInfo=true;
    saveVisiblePreview();
    needsInfo=false;
    target.clear();
    saveVisiblePreview();
    if(!savePreviewPng(*thumb,L"missing/fail.png").empty()) return 8;
    vector<thread> writers;
    for(int i=0;i<12;++i)
        writers.emplace_back([i]{saveTextExport(L"preset.json",to_string(i));});
    for(auto &writer:writers) writer.join();
    if(!saveTextExport(L"missing/fail.json","invalid").empty()) return 9;
    fullCover.reset();
    thumb.reset();
    GdiplusShutdown(token);
}
"""


def check(folder, zig):
    viewer = (PROJECT / "src/viewer.hpp").read_text(encoding="utf-8")
    native = (PROJECT / "src/native.hpp").read_text(encoding="utf-8")
    app = (PROJECT / "src/app.cpp").read_text(encoding="utf-8")
    exports = native[native.index("static w guid()"):native.index("static J readCfg")]
    message = app[app.index("static w savedName"):app.index("static void clearHint")]
    load = viewer[viewer.index("static unique_ptr<Bitmap> loadPixels"):viewer.index("static bool copyOnLoad")]
    save = viewer[viewer.index("static fs::path savePreviewPng"):viewer.index("static void drawLarge")]
    source = folder / "test.cpp"
    exe = folder / "test.exe"
    source.write_text("\n".join((PRELUDE, exports, message, load, save, MAIN)), encoding="utf-8")
    subprocess.run([zig, "c++", "-target", "x86_64-windows-gnu", "-Oz", "-g0",
                    "-std=c++17", source, "-lgdiplus", "-lgdi32", "-lole32", "-o", exe],
                   cwd=folder, check=True, timeout=300)
    samples = [("image.bmp", "تصویر.png", (347, 211)), ("video.bmp", "frame.PNG", (400, 225)),
               ("cover.bmp", "art.png", (194, 141)), ("full.png", "big.png", (810, 630))]
    for name, _, size in samples:
        image = Image.new("RGBA" if name.endswith(".png") else "RGB", size, (11, 72, 131))
        value = (155, 44, 99, 127) if image.mode=="RGBA" else (110, 23, 171)
        image.paste(value, (19, 13, 105, 121))
        image.save(folder / name)
    (folder / "preset.json").write_bytes(b"keep")
    subprocess.run([exe], cwd=folder, check=True, timeout=30)
    assert (folder / "preset.json").read_bytes()==b"keep"
    assert {int((folder / f"preset ({i}).json").read_bytes()) for i in range(1,13)}==set(range(12))
    samples.append(("cover.bmp", "big (1).png", (194, 141)))
    for name, result, _ in samples:
        with Image.open(folder / name) as original, Image.open(folder / result) as exported:
            assert exported.format=="PNG" and original.size==exported.size
            assert exported.convert("RGBA").tobytes()==original.convert("RGBA").tobytes()
    assert not (folder / "unchanged.jpg").exists()
    assert not (folder / "wrong.png").exists()
    assert not list(folder.glob(".mediaclean-*.tmp"))
    print("PASS exact image, frame and cover pixels, numbered PNG and 12 concurrent JSON exports")


if __name__ == "__main__":
    zig = Path(sys.argv[1]).resolve() if len(sys.argv)>1 else PROJECT.parent / "compiler/zig.exe"
    with tempfile.TemporaryDirectory(prefix="mc-preview-", dir=PROJECT.parent) as tmp:
        check(Path(tmp), zig)
