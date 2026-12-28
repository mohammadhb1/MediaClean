# Component notices

MediaClean application code and adaptations of the supplied 1.3.0 project are distributed under GPL-2.0-or-later, with the license text in src/LICENSE.txt. Third-party components retain their own licenses. The separately launched helper programs have their own respective terms and notices.

| Component | Distribution or source |
|---|---|
| CPython 3.13.12, Windows embeddable x64 | [Python](https://www.python.org/ftp/python/3.13.12/python-3.13.12-embed-amd64.zip) |
| Mutagen 1.48.1 | [PyPI](https://pypi.org/project/mutagen/1.48.1/) |
| Pillow 13.0.0 | [PyPI](https://pypi.org/project/Pillow/13.0.0/) |
| pillow-heif 1.9.0 | [PyPI](https://pypi.org/project/pillow-heif/1.9.0/), including libheif 1.23.7, libde265 1.1.3 and x265 4.3 |
| regex 2026.12.23 | [PyPI](https://pypi.org/project/regex/2026.12.23/) |
| ExifTool 13.69 by Phil Harvey | [ExifTool](https://exiftool.org/) and [Windows distribution](https://www.npmjs.com/package/exiftool-vendored.exe/v/13.69.0). The bundled runtime contains Perl source, its own LICENSE and Strawberry Perl notices. Optional Geolocation.dat and POD help files are omitted. |
| 7-Zip 26.06 by Igor Pavlov | [7-Zip](https://www.7-zip.org/). Includes LGPL code and the unRAR restriction described in licenses/7zip.txt. RAR input only. LZMA SDK decoder sources are in src/sdk. |
| libjpeg-turbo 3.2.2 | [Source](https://github.com/libjpeg-turbo/libjpeg-turbo/releases/tag/3.2.2). This software is based in part on the work of the Independent JPEG Group. |
| FFmpeg 7.1.6 | [Source](https://ffmpeg.org/releases/ffmpeg-7.1.6.tar.xz). Custom GPL build in src/build-media.sh with [x264](https://www.videolan.org/developers/x264.html), [libvpx](https://github.com/webmproject/libvpx/releases/tag/v1.16.0) and zlib. |
| nlohmann/json | [Source](https://github.com/nlohmann/json), header sources and MIT notices included |
| Offline domain tables | [IANA TLD list](https://data.iana.org/TLD/tlds-alpha-by-domain.txt) and [Public Suffix List](https://publicsuffix.org/list/public_suffix_list.dat), the latter under MPL 2.0 |
| Windows build | Zig 0.14.1, LLVM libc++ and related runtime libraries. Build notices are in licenses/zig.txt and the LLVM license files alongside it. |
| Other runtime components | MinGW-w64, GCC runtime libraries with the GCC exception, Python's included Microsoft runtime libraries and [zlib](https://zlib.net/) |

For the packaged media dependency notices in the compiled product open Tools and Licenses while the portable process is running. The source directory also contains a licenses folder. The original terms for individual components are authoritative.

## Source availability for 2.6.0

The **MediaClean-2.6.0-Source.zip** and **MediaClean-2.6.0-ThirdParty-Sources.zip** assets are supplied with the Windows executables on the same GitHub release, tag **v2.6.0**. Download both to obtain the application source, helper source archives, build scripts, and license notices. Both Windows editions ship the same x64 helper files. For the compressed dependency files see PACKS.sha256 and tools/unpack_runtime.py. See BUILD.md for rebuilding with modified dependencies.

The bundled compact FFmpeg 7.1.6 runs as a child process. Its configuration enables GPL features including libx264. See licenses/FFmpeg.txt, licenses/x264.txt, licenses/libvpx.txt, src/build-media.sh and the source supplement. The compact source inputs are ff7.tar.xz, x264.tgz, vp.tgz and zlib-1.3.1.tar.gz. The GPL terms for this build apply independently of the terms of other components.

## Optional external encoder

The Windows applications and public source kit exclude the precompiled FFmpeg 7.1 essentials build by Gyan. If the user chooses F8 and confirms, the application downloads the original Windows x64 wheel of [imageio-ffmpeg 0.6.0](https://pypi.org/project/imageio-ffmpeg/0.6.0/#files) from the publisher's file host. Offline import of the same wheel is also available. Both the archive and the executable are checked before installation. A user can also select a trusted local executable. No optional engine is downloaded at startup.

The notices and configuration in tools/codecs identify the supported external wheel. They do not include that executable or its complete corresponding source. The compact FFmpeg source is for a different build. Do not use it to justify redistribution of the external encoder.

## Additional builds

The Android edition includes jump3r 1.0.5 under LGPL-2.1-or-later. See [Android sources and licenses](android/README.md). The x86 desktop release uses its own runtime, including LAME 3.100 and ExifTool 13.71. See [x86 sources](windows-x86/README.md).
