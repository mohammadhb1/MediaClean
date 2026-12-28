# MediaClean 2.6.0 for Windows

For other platforms, see the [Android build](https://github.com/mohammadhb1/MediaClean/blob/main/android/README.md) and [Windows x86 kit](https://github.com/mohammadhb1/MediaClean/blob/main/windows-x86/README.md).

The x64 and ARM64 offline source kit contains application source, the build scripts, the application icon, data and compressed runtime dependencies. The program is a Unicode Win32 C++17 desktop executable. Its embedded CPython 3.13.12 worker reads newline-delimited JSON over anonymous pipes. The worker and the inspection tools run locally. No HTTP server, web view, audio player, installation step or download is required to use the EXE.

Cleaning and verification run locally. Only the optional HTTPS assistant and confirmed PyPI download use outbound WinHTTP. The separate F10 API listens on loopback only when enabled.

## Windows x64 release build

Use the extracted source tree including the seven unmodified runtime packs in build. The Windows release was compiled with Zig 0.14.1 and a Windows CPython 3.13.4 build host. No third-party Python modules are required to build the application. Start in this directory with no staging subdirectory. Adjust the Zig path locally.

```powershell
python tools/build_windows.py C:\Tools\zig\zig.exe
Get-FileHash -Algorithm SHA256 build/MediaClean.exe
```

The builder verifies PACKS.sha256, creates the Python application pack, compiles the Win32 program and resources, and writes build/MediaClean.exe. The SHA-256 in tests/verification.json identifies the supplied release. Compiler, packer, path and linker differences may affect rebuilt binaries.

## Windows 11 on Arm

```powershell
python tools/build_windows.py C:\Tools\zig\zig.exe arm64
Get-FileHash -Algorithm SHA256 build/arm64/MediaClean.exe
```

The ARM64 build changes the window executable and manifest. The child CPython interpreter, media tools and optional FFmpeg remain separate x64 processes. These use [Windows 11 x64 emulation](https://learn.microsoft.com/en-us/windows/arm/apps-on-arm-x86-emulation). Do not target Windows 10 on Arm or 32-bit Windows with these packs. The build checks both the PE machine and Windows GUI subsystem. Run the two builds sequentially in one checkout.

## Release regression checks on Windows

Use Python 3.13 x64 for host-side fixture I/O. After building, unpack the tools to a scratch directory, then move the staging folder out of the build path. This step only needs to run once in a fresh tree.

```powershell
python tools/unpack_runtime.py
Rename-Item -LiteralPath staging -NewName test-runtime
$env:PYTHONPATH='src;test-runtime'
$env:MEDIACLEAN_TOOLS='test-runtime'
$env:PYTHONUTF8='1'
python -B tests/assistant_checks.py
python -B tests/signature_checks.py
python -B tests/lyrics_checks.py
python -B tests/engine_checks.py
python -B tests/audio_frame_checks.py
python -B tests/publication_checks.py
python -B tests/windows_url_checks.py
python -B tests/metadata_checks.py
python -B tests/packaged_checks.py
python -B tests/ui_smoke.py
python -B tests/ui_id3_padding.py
python -B tests/ui_batch.py
python -B tests/ui_fast_tags.py
python -B tests/ui_defaults.py
python -B tests/ui_clipboard.py --preview-only
python -B tests/ui_lyrics.py
python -B tests/ui_metadata.py
python -B tests/ui_assistant.py
python -B tests/ui_tours.py
python -B tests/ui_scale.py
python -B tests/ui_appearance.py
python -B tests/ui_preset_editor.py
python -B tests/ui_conversion.py
python -B tests/ui_convert_back.py
python -B tests/ui_hints.py
python -B tests/ui_return.py
python -B tests/ui_bridge.py
python -B tests/mcp_checks.py
python -B tests/fetch_checks.py
$env:MEDIACLEAN_CODECS=(Resolve-Path '.\MediaClean.Codecs\ffmpeg.exe').Path
python -B tests/conversion_checks.py
python -B tests/ui_codec_pack.py
python -B tests/ui_mp3_presets.py $env:MEDIACLEAN_CODECS
python -B tests/generated_audio.py build/MediaClean.exe
python -B tests/audio_audit_checks.py
python -B tests/visual_audit_checks.py
python -B tests/ui_inventory.py
python -B tests/limited_audit_checks.py
python -B tests/ui_limited.py
python -B tests/ui_author_url.py
```

Before commands using MEDIACLEAN_CODECS, follow the optional engine section below. Extract the locally generated ZIP into the project root to create MediaClean.Codecs. The compact executable is built independently. The linker output is checked for subsystem 2. Capture redirected output and wait for process termination in CLI automation.

Profiles store three independent signature switches. `urlTag` controls the channel, `authorUrlTag` controls Windows Author's URL for compatible ID3 and WMA files, and `lyricsLink` controls the footer in existing untimed lyrics. For older profiles, initialize a missing `authorUrlTag` from `urlTag`. Test with each destination enabled alone and all three together. Check `urlSet`, `authorUrlSet` and `footerSet` against the output. With signing disabled, an explicit channel replacement should mirror into automatic `woar`. Explicit Keep, Replace and Remove rules for `woar` override that behavior and the author signature checkbox.

The Windows property test reads and writes MP3 `WOAR` through the Windows property handler and checks `WXXX:Channel` after the edit. The structural tests cover MP2 frame boundaries, TTA CRCs, supported image layouts and selected MP4 containers. Set `MEDIACLEAN_CODECS` to an absolute path for generated MP2, TTA and AAC fixtures. The limited-audit tests cover files where structural verification is unavailable.

UI tests launch only a temporary copy on a private Windows desktop with synthetic files and separate settings. They require an interactive Windows session with permission to create a desktop. Run each script separately, without Python optimization flags. The assistant test mocks the service. Packaged checks can also take a path to the renamed release EXE. The report lists the scope and limits of the tests.

## Package the optional engine for local tests only

To create a local test ZIP, put the original Windows amd64 wheel from [imageio-ffmpeg 0.6.0](https://pypi.org/project/imageio-ffmpeg/0.6.0/#files) in the working directory. Choose a fresh target path. The script checks both SHA-256 digests before packaging. The ZIP metadata can differ while the included files are byte-identical.

```powershell
python tools/build_codec_pack.py imageio_ffmpeg-0.6.0-py3-none-win_amd64.whl MediaClean-2.6.0-Codecs.zip
```

For a private portable build extract that archive beside the EXE. Preserve the directory name and all notices. The optional helper is a prebuilt static binary with additional linked libraries. Its complete corresponding source is outside the scope of this kit. Do not redistribute that helper based on an upstream FFmpeg tarball alone.

## Testing raw audio

Use the optional pinned Windows encoder described above for `tests/generated_audio.py`. It generates 80 synthetic inputs, including 15 deliberate negative cases. The mixed batch should exit with code 2. The test itself exits successfully only if all 65 valid inputs produce matching encoded audio bytes and independently decoded PCM, all negative cases stop and all input digests remain the same. The valid MP2 cases must pass verification without a limited audit. The test covers metadata removal and verifies that the application stops on damaged recordings.

## Optional codec and clipboard tests

```powershell
$env:MEDIACLEAN_CODEC_ZIP=(Resolve-Path '.\MediaClean-2.6.0-Codecs.zip').Path
python -B tests/codec_manager_checks.py
python -B tests/ui_extras.py $env:MEDIACLEAN_CODEC_ZIP
python -B tests/gpu_checks.py
python -B tests/preview_save.py C:\Tools\zig\zig.exe
python -B tests/clipboard_buffers.py C:\Tools\zig\zig.exe
```

Keep the settings from the previous block in this PowerShell session. GPU results are hardware and driver specific. The clipboard buffer test uses a memory sink. The optional OS-level test needs permission to create an isolated window station.

Only to regenerate the static QR header after changing the public addresses, run tools/make_qr.py in a separate development environment with the dependencies listed there. QR generation and decoding dependencies are excluded from the app.

The publication test checks concurrent media writes, original artwork, numbered CSV and JSON reports, and ZIP output. The preview test compiles a temporary native harness and checks PNG pixels and concurrent JSON exports. CLI callers should read the final report path from the `exported` event because `--report` can select a numbered filename when the requested name is occupied.

## Alternative Linux cross-build

Start in the extracted directory. Use a Linux host with Bash, Python 3.11 or later with lzma, the POSIX-thread x86_64-w64-mingw32 GCC and G++ toolchain, and binutils including windres. The MinGW alternative was retained from the earlier project and was not used for this release. Set PATH so the unqualified cross-compiler names select POSIX variants. Use a case-sensitive checkout. The reusable resource packs deliberately live in build. Retain them when cleaning object files.

```bash
sha256sum -c PACKS.sha256
bash src/build.sh
sha256sum build/MediaClean.exe
```

The native application and worker are rebuilt from source each time. To see the contents of the dependencies or to replace an embedded library, start from a fresh source directory and run the following.

```bash
python3 tools/unpack_runtime.py
cp src/data/*.txt staging/data/
bash src/build.sh
```

The reader checks size, CRC and paths. The packs are a concatenation of little-endian length, compressed length with an x86 filter flag, CRC32 and raw LZMA1 data. Each uncompressed entry stores name size, data size, a UTF-8 name and its bytes. Packs are not encrypted. The shipped executables of the helper tools can be replaced and repacked. The embedded standard library ZIP is stored without an inner compression layer for better solid compression.

## Layout

| Paths | Responsibility |
|---|---|
| src/app.cpp, src/form.hpp, src/draw.hpp | Window, dialogs, native controls, layout, progress and profiles |
| src/workflow.hpp, src/feedback.hpp | Batch rules, guided help, status explanations, optional assistant dialogs |
| src/metadata.py, src/metadata_ui.hpp | Tag catalog, selection, erase and output policy |
| src/convert.py, src/convert_codecs.py, src/convert.hpp, src/convert_review.hpp | Conversion, presets, codec validation, sample review |
| src/codec_manager.py, src/extras.hpp, src/wallets.hpp | Verified ZIP imports, engine choice and diagnostics, offline donation panel |
| src/viewer.hpp, src/interactions.hpp | Original artwork, clipboard and deferred actions |
| src/tour.hpp, src/form_help.hpp, src/popup.hpp, src/style.hpp | Contextual tours, menus and graphics |
| src/preferences.hpp, src/assistant.hpp | Preferences, suggestions and consent |
| src/ai_assist.py | Explicit text requests to a compatible end point with local validation of proposed rules |
| src/native.hpp, src/sdk | Portable extraction and process management, IPC, public domain LZMA SDK |
| src/worker.py, src/common.py | Queue, CLI, previews, verification, output transactions, reports |
| src/audio_frames.py | Boundary checks for MP3, MP2 and ADTS AAC and temporary views for independent readers |
| src/audio_audit.py, src/visual_audit.py | Structural verification for supported audio, image and MP4 layouts when ExifTool cannot identify a format |
| src/music.py, src/pictures.py, src/video.py | Format-specific metadata stripping and integrity checks |
| src/audit.py, src/rules.py, src/archives.py | ExifTool, Unicode and regex policies, bounded archive I/O |
| src/selftest.py, tests | Offline tests and optional host integration suite |
| src/pack.py, src/prepare.py, src/build-media.sh | Dependency packaging, optional restaging and FFmpeg build |

## Test

In PowerShell, from the output folder, use the following to run the embedded test suite. The production binary has a Windows GUI subsystem. Wait for the exit code before consuming redirected CLI results.

```powershell
$p = Start-Process -FilePath .\MediaClean.exe -ArgumentList '--self-test' -RedirectStandardOutput selftest.log -Wait -PassThru
Get-Content selftest.log
$p.ExitCode
```

The optional host test runs in a clean working copy. It creates synthetic fixtures under samples and requires a full host FFmpeg with lavfi, a local ExifTool, 7z, and compatible Python packages for Mutagen, Pillow, pillow-heif and regex. Only run fixtures.sh in a scratch directory with no pre-existing samples. The Windows executable needs none of these separately.

```bash
export PYTHONPATH="$PWD/src"
bash tests/fixtures.sh
python3 src/worker.py --self-test
python3 tests/integration.py
```

## Replacing upstream resources

Download MediaClean-2.6.0-ThirdParty-Sources.zip alongside MediaClean-2.6.0-Source.zip from release v2.6.0. See the supplement for the source layout and rebuild notes for the compact media helper and bundled libraries. Refer to UPSTREAM.sha256 for the input digests. To rebuild the media helper only, materialize staging, create dep, extract ff7.tar.xz, x264.tgz and vp.tgz there and run bash src/build-media.sh then bash src/build.sh. The additional host tools include make, pkg-config, NASM, the MinGW compiler and its target zlib. Use a clean local/cross for new media build options. Audio encoders and network protocols are intentionally disabled. The compact helper can remux supported streams and encode H.264. MediaClean invokes the optional codec pack for expanded conversion. Normal cleaning does not call this optional binary.

For an entirely new staging area, src/prepare.py expects the Python 3.13.12 embeddable amd64 distribution as dep/py.zip, four matching wheel files in dep, the extracted exiftool-vendored.exe 13.69.0 npm archive under dep/package, extracted 7-Zip 26.06 under dep/seven and extracted libjpeg-turbo 3.2.2 under dep/jpg. Keep the FFmpeg, libvpx and x264 sources in dep for the license files. Build the media helper into staging first. If changes affect grouping, update the dependency pack list in src/pack.py and tools/unpack_runtime.py for the next offline kit. Preserve all upstream notices.

Optional coverage for picture and video formats uses synthetic input. The second command needs x264 and x265 on the test host. The HEVC source is created for testing only.

```bash
python3 tests/image_fixtures.py
python3 tests/video_settings.py
python3 src/worker.py samples --out test-output --signature --report example.json
```

## Queue comparison

See tests/queue_benchmark.json for two observations per combination of size, operation and source tree, recorded during 2.4 development before final UI and policy changes. The comparison uses generated text rows and real JSON serialization with a counting sink. It excludes rendering, encoding and fixture creation. Disk contention and caching affect timings. The 10,000-row preview emitted 20,000 progress events in 2.1 and about 618 in this run. Peak process memory rose by roughly 3 MiB and temporary details by 280,000 bytes. Run tests/queue_benchmark.py with --baseline pointing to a trusted 2.1.0 source ZIP and --repeat 2 to repeat the measurements.
