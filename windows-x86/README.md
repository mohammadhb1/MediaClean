# Windows x86

[Download the portable application](https://github.com/mohammadhb1/MediaClean/releases/download/v2.6.0/MediaClean-2.6.0-Windows-x86.exe) · [Source and build inputs](https://github.com/mohammadhb1/MediaClean/releases/download/v2.6.0/MediaClean-2.6.0-Windows-x86-Source.zip) · [Shared component sources](https://github.com/mohammadhb1/MediaClean/releases/download/v2.6.0/MediaClean-2.6.0-ThirdParty-Sources.zip)

For an offline rebuild, use the x86 source archive. It includes its own five runtime packs, application files, notices and the extra upstream LAME and ExifTool sources. The changes to the desktop source are in [x86.patch](x86.patch).

For Windows 10 x86, open `MediaClean-2.6.0-Windows-x86.exe` from a writable folder. Use a separate folder for each edition to keep preferences and optional tools separate. The built-in engine supports MP3, AAC, FLAC, WAV and H.264 encoding. HEIF decoding is unavailable in this edition. The input image limit is 48 megapixels, with up to two jobs running at once. Use one job for large media.

<div dir="rtl">

برای ویندوز ۱۰ نسخهٔ ۳۲ بیتی، فایل اجرایی x86 را در پوشه‌ای جدا باز کنید. برای MP3 به بستهٔ کدک اضافی نیاز ندارید. این نسخه عکس HEIF را باز نمی‌کند. سقف اندازهٔ تصویر ۴۸ مگاپیکسل است و هم‌زمان تا دو فایل پردازش می‌شود. برای فایل‌های بزرگ، پردازش تک‌به‌تک مناسب‌تر است.

</div>

## Build the desktop executable

Extract this source archive into a clean folder. Use Python 3.13 and Zig 0.14.1 on a Windows build host.

```powershell
python -B tools/build_x86.py C:\Tools\zig\zig.exe
```

The script verifies the five architecture-specific runtime packs listed in PACKS.sha256, regenerates the app payload from the Python source and notices, and compiles the x86 desktop program. It checks both the PE machine and Windows GUI subsystem. The build output is in `build`. The Windows resources show version 2.6.0.

## Rebuild the media tool

Use the release's `MediaClean-2.6.0-ThirdParty-Sources.zip` for the shared source archives. This x86 source kit includes the additional exact LAME 3.100 and ExifTool 13.71 source archives in `upstream`. The complete source for the custom FFmpeg build can be assembled as follows.

1. In a clean `dep` directory, extract `dep/ff7.tar.xz`, `dep/x264.tgz`, `dep/zlib-1.3.1.tar.gz` from the shared archive and `upstream/lame-3.100.tar.gz` from this kit. The expected subdirectories are ffmpeg-7.1.6, x264-master, zlib-1.3.1 and lame-3.100.
2. Use MSYS2 bash and GNU make, pkg-config and the i686 cross tools in llvm-mingw-20261215-ucrt-x86_64. Put their bin directory on PATH. Run the following scripts in order from the root of this kit.
3. The build uses the upstream configMS.h for LAME and does not patch the upstream sources. The FFmpeg configuration and version are recorded in tools/ffmpeg-x86.txt.

```sh
bash tools/cross.sh
bash tools/lame.sh
bash tools/media.sh
```

The resulting standalone tool is `dep/ffmpeg-7.1.6/ffmpeg.exe`. To replace a bundled dependency, run `python tools/unpack_runtime.py` in an empty staging area, replace the appropriate file under staging and run `python src/pack.py` before rebuilding. The source for archive handling, libjpeg-turbo, Python and its extensions is in the shared source package. See NOTICES.md and licenses for component terms. The optional win32 wheel is external.

## Checks

Run `tests/packaged_checks.py` with the executable path and Pillow and Mutagen on the host. The raw audio regression harness uses a separate x64 reference FFmpeg to produce and decode its fixtures. Older codec UI tests targeting the AMD64 wheel are specific to the x64 distribution.
