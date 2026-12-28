"""Compile the Win32 artwork and wallet copy routines against in-memory test sinks.

Usage: python tests/clipboard_buffers.py [path-to-zig.exe]. The executable is
checked for clipboard imports before it runs. No window, clipboard or media file
from the user's desktop is required.
"""
from io import BytesIO
from pathlib import Path
import struct
import subprocess
import sys
import tempfile

from PIL import Image

PROJECT = Path(__file__).resolve().parents[1]


def artwork():
    ref = Image.new("RGBA", (815, 641), (34, 51, 136, 255))
    ref.paste((180, 80, 0, 127), (31, 42, 711, 612))
    ref.paste((0, 0, 0, 0), (610, 618, 780, 632))
    return ref


def verify(reference, png, bitmap):
    with Image.open(BytesIO(png)) as pasted:
        assert pasted.size == reference.size and pasted.mode == "RGBA", "PNG dimensions"
        assert pasted.tobytes() == reference.tobytes(), "RGBA image changed"
    header, w, h, planes, bits, encoding = struct.unpack_from("<IiiHHI", bitmap)
    assert (header, w, h, planes, bits, encoding) == (124, *reference.size, 1, 32, 3)
    assert struct.unpack_from("<IIII", bitmap, 40) == (0xff0000, 0xff00, 0xff, 0xff000000)
    expected = reference.transpose(Image.Transpose.FLIP_TOP_BOTTOM).tobytes("raw", "BGRA")
    assert bitmap[header:header+len(expected)] == expected, "Bottom-up DIB pixels changed"


PRELUDE = r"""
#include <windows.h>
#include <gdiplus.h>
#include <cstdint>
#include <fstream>
#include <iterator>
#include <memory>
#include <string>
#include <vector>
using namespace std;
using namespace Gdiplus;
using w=wstring;
static w T(const wchar_t*,const wchar_t *en){return en;}
static w status;
static void toast(const w &s){status=s;}
static HANDLE capture(UINT type,HANDLE mem){
    const char *name=type==CF_DIBV5?"test.dib":"test.png";
    auto *ptr=static_cast<const char*>(GlobalLock(mem));
    if(!ptr) return nullptr;
    ofstream out(name,ios::binary);
    out.write(ptr,GlobalSize(mem));
    GlobalUnlock(mem);
    if(!out) return nullptr;
    GlobalFree(mem);
    return reinterpret_cast<HANDLE>(1);
}
#define OpenClipboard(...) TRUE
#define EmptyClipboard() TRUE
#define SetClipboardData capture
#define CloseClipboard() TRUE
#define RegisterClipboardFormatW(...) 50001
"""

# Simulate a busy station and failures at each subsequent operation. Seed the
# entire buffer with nonzero bytes so a missing UTF-16 terminator cannot pass.
TEXT_SINK = r"""
#undef OpenClipboard
#undef EmptyClipboard
#undef CloseClipboard
#undef SetClipboardData
enum Failure { none, busy, allocation, lockFailed, emptyFailed, transferFailed };
struct Sink {
    Failure failure;
    bool open=false, allocated=false, sent=false;
    vector<BYTE> bytes;
    HGLOBAL allocate(size_t size){
        if(!open || failure==allocation) return nullptr;
        bytes.assign(size,0xa5);
        allocated=true;
        return (HGLOBAL)bytes.data();
    }
    HANDLE transfer(UINT type,HANDLE mem){
        if(failure==transferFailed || type!=CF_UNICODETEXT || !allocated || !open ||
           mem!=(HANDLE)bytes.data()) return nullptr;
        allocated=false;
        sent=true;
        return mem;
    }
};
static Sink sink{};
#define OpenClipboard(...) (sink.open=(sink.failure!=busy))
#define EmptyClipboard() (sink.failure!=emptyFailed)
#define CloseClipboard() (sink.open=false)
#define SetClipboardData(kind,mem) sink.transfer(kind,mem)
#define GlobalAlloc(flags,size) sink.allocate(size)
#define GlobalLock(mem) (sink.failure==lockFailed ? nullptr : (void*)(mem))
#define GlobalUnlock(mem) ((void)0)
#define GlobalFree(mem) (sink.allocated=false)
"""

MAIN = r"""
int main(){
    static_assert(sizeof(wchar_t)==2);
    ofstream copied("addresses.bin",ios::binary);
    for(int idx:mapToWallet){
        if(idx<0 || idx>=int(size(wallets))) return 3;
        for(auto fail:{none,busy,allocation,lockFailed,emptyFailed,transferFailed}){
            sink=Sink{fail};
            const bool ok=clipText(wallets[idx].address);
            if(ok!=(fail==none) || ok!=sink.sent || sink.open || sink.allocated)
                return 10+fail;
            if(ok) copied.write((const char*)sink.bytes.data(),sink.bytes.size());
        }
    }
    if(!copied) return 4;
    GdiplusStartupInput input;
    ULONG_PTR token;
    if(GdiplusStartup(&token,&input,nullptr)!=Ok) return 1;
    ifstream stream("original.png",ios::binary);
    pngBytes.assign(istreambuf_iterator<char>(stream),istreambuf_iterator<char>());
    stream.close();
    fullCover=loadPixels(L"original.png");
    copyArtwork();
    fullCover.reset();
    GdiplusShutdown(token);
    return status==L"Full-size image copied." ? 0 : 2;
}
"""


def check(folder, zig):
    from ui_extras import ADDRESSES

    viewer = (PROJECT / "src/viewer.hpp").read_text("utf-8")
    load = viewer[viewer.index("static unique_ptr<Bitmap> loadPixels"):viewer.index("static bool copyOnLoad")]
    copy = viewer[viewer.index("static bool putClipboard"):viewer.index("static void receiveCover")]
    draw = (PROJECT / "src/draw.hpp").read_text("utf-8")
    clip_text = draw[draw.index("static bool clipText"):draw.index("struct Canvas")]
    wallets = (PROJECT / "src/wallets.hpp").read_text("utf-8")
    extras = (PROJECT / "src/extras.hpp").read_text("utf-8")
    start = extras.index("static constexpr int mapToWallet[]")
    mapping = extras[start:extras.index(";", start)+1]
    source = folder / "copy.cpp"
    units = (PRELUDE, load, copy, wallets, mapping, TEXT_SINK, clip_text, MAIN)
    source.write_text("\n".join(units), encoding="utf-8")
    exe = folder / "copy.exe"
    subprocess.run([zig, "c++", "-target", "x86_64-windows-gnu", "-Oz", "-g0",
                    "-std=c++17", source, "-lgdiplus", "-lgdi32", "-o", exe],
                   check=True, timeout=300, cwd=folder)
    if b"clipboard" in exe.read_bytes().lower():
        raise RuntimeError("Unexpected clipboard symbol in test binary")
    ref = artwork()
    ref.save(folder / "original.png")
    subprocess.run([exe], check=True, timeout=20, cwd=folder)
    expected = b"".join((address+"\0").encode("utf-16-le") for address in ADDRESSES)
    if (folder / "addresses.bin").read_bytes() != expected:
        raise AssertionError("Unexpected wallet address, order, UTF-16 bytes or terminator")
    print(f"PASS {len(ADDRESSES)} address copies and five failure cases per network. Memory sink only.")
    verify(ref, (folder / "test.png").read_bytes(), (folder / "test.dib").read_bytes())
    print("PASS full-resolution PNG and DIBV5, RGBA, masks, scanlines. Memory sink only.")


if __name__ == "__main__":
    compiler = Path(sys.argv[1]).resolve() if len(sys.argv)>1 else PROJECT.parent / "compiler/zig.exe"
    with tempfile.TemporaryDirectory(prefix="mc-cover-", dir=PROJECT.parent) as tmp:
        check(Path(tmp), compiler)
