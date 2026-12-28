# MediaClean 2.6.0 · Source and license map

Application source is GPL-2.0-or-later. Each dependency retains its own terms. Keep the component notices, licenses, source archives and build instructions available alongside downloads.

| Download | Application and build inputs | Additional sources |
| --- | --- | --- |
| Windows x64 | Source.zip at the release, desktop root in the GitHub source tree | ThirdParty-Sources.zip |
| Windows ARM64 | Same desktop kit, native Arm launcher with the x64 worker | ThirdParty-Sources.zip |
| Windows x86 | Windows-x86-Source.zip or windows-x86 in the GitHub tree | ThirdParty-Sources.zip plus the two upstream archives included in the x86 kit |
| Android Lite | Android-Source.zip or android in the GitHub tree | jump3r source included in android/third_party |
| AI bridge | AI-Bridge.zip includes the Python adapter and LICENSE | Install user-side dependencies separately |

All download names in the table start with MediaClean-2.6.0-. Get the [release files and checksums](https://github.com/mohammadhb1/MediaClean/releases/tag/v2.6.0). The GitHub-generated archives contain the application trees. Download the shared third-party archive separately for the upstream Windows sources.

## Windows x64 and ARM64

The historical NOTICES.md in the desktop root describes the two builds sharing seven x64 packs. Keep this file unchanged when reproducing the embedded license payload. The standalone GPL-enabled FFmpeg 7.1.6 uses x264, libvpx and zlib. In the shared archive see dep/ff7.tar.xz, dep/x264.tgz, dep/vp.tgz and dep/zlib-1.3.1.tar.gz, BUILD-SUPPLEMENT.md and the build script. ExifTool 13.69 includes the overlay in exiftool-overlay. The HEIF sources and recipes are in the shared archive.

## Windows x86

The x86 kit uses five different packs. Its GPL-enabled FFmpeg 7.1.6 uses x264, zlib and LAME 3.100. Use the same FFmpeg, x264 and zlib sources listed above with upstream/lame-3.100.tar.gz from the x86 kit. See tools/cross.sh, tools/lame.sh and tools/media.sh inside that kit. LAME license texts are in licenses/LAME-COPYING and licenses/LAME-LICENSE. The x86 ExifTool source is upstream/Image-ExifTool-13.71.tar.gz. The x64 ExifTool overlay and HEIF components do not apply to x86.

## Shared Windows terms

The kits include CPython, Mutagen, Pillow, regex, Perl runtime components, 7-Zip, libjpeg-turbo and their notices. Keep the 7-Zip unRAR restriction and the Independent JPEG Group acknowledgment. Refer to the relevant licenses directory and the shared archive for upstream materials. The optional F8 encoders are separate downloads and their binaries are excluded from this release. The x64 and ARM64 editions use the AMD64 wheel and x86 uses the legacy win32 wheel. The compact FFmpeg sources do not cover redistribution of those optional executables.

## Android Lite

The universal APK uses Android platform media APIs and jump3r 1.0.5 under LGPL-2.1-or-later. The Android project includes the unmodified source JAR, notices, license texts and instructions to rebuild with the encoder. It contains no desktop FFmpeg, Python or ExifTool binaries. Private signing keys are excluded.

## راهنمای فارسی

برای ویندوز ۶۴ بیتی و ARM64، سورس اصلی و بستهٔ مشترک ThirdParty-Sources را بگیرید. برای ویندوز ۳۲ بیتی، سورس x86 و همان بستهٔ مشترک لازم است. سورس LAME و ExifTool مخصوص این نسخه در پوشهٔ upstream قرار دارد. سورس اندروید لایت کد کدگذار MP3 و مجوز آن را همراه دارد. بسته‌های اختیاری کدک ویندوز جداگانه دریافت می‌شوند.
