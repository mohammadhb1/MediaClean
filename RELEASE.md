# MediaClean 2.6.0

Portable metadata editing and conversion for Windows and Android, with Persian and English interfaces.

## Which file should I download?

- **Windows 10 or 11 x64** — `MediaClean-2.6.0-Windows-x64.exe` is the tested build for Intel and AMD PCs.
- **Windows 11 on Arm** — `MediaClean-2.6.0-Windows-ARM64.exe` has an ARM64 interface and x64 tools that use Windows emulation. This is an experimental build.
- **Windows 10, 32-bit** — [Windows x86](https://github.com/mohammadhb1/MediaClean/releases/download/v2.6.0/MediaClean-2.6.0-Windows-x86.exe) includes MP3 encoding. Up to two concurrent jobs. HEIF decoding is unavailable.
- **Android 7 or newer** — [MediaClean Lite • Universal APK](https://github.com/mohammadhb1/MediaClean/releases/download/v2.6.0/MediaClean-2.6.0-Android-Universal.apk) includes MP3 320, V0 and V2. [Mobile features and limits](https://github.com/mohammadhb1/MediaClean/blob/main/android/README.md). Video export depends on the device. The mobile edition uses Android codecs and does not run Windows extensions.
- Save the EXE in a writable folder. Compare its digest with `SHA256SUMS.txt`. Windows executables are unsigned.

## Changes and highlights

- **Balanced** and **Deep** sit beside Preview. Balanced shows detected fields and lets you keep exceptions. Deep lists removal targets, suppresses signatures and rejects incomplete inspections. Neither identifies personal details embedded in pixels, speech or subtitles.
- **F2** includes plain and timed lyrics. Browse detected metadata by family, review source values and change supported text fields. For supported PNG and MP4 files, an alternate reader and writer can handle common text fields when ExifTool cannot identify the format.
- **F3** compares verified audio tags. A matching LAME3.99r header in an unchanged MP3 stream is technical information. Unknown or changed values still need review.
- **New preset** loads a template into a separate editor. Choose a name and change the settings without changing the original. Use **New profile** for reusable metadata policies and signature settings.
- Try **Soft neon dark** or **Warm paper**. Right-click the theme button to save and reuse background and accent colors. **F6** highlights controls in the workspace. Open field help with the question mark or **F1**.

## Other features

- Improved handling of MP3, MP2 and ADTS AAC with extra padding, including files without an ID3 header. The reader now checks the frame boundaries before interpreting an apparent trailer. It supports leading APEv2 and multiple ID3 blocks.
- F3 shows the number of matching audio frames and any leading padding removed. An unmodified Lavc version in a verified AAC stream is listed under technical information. Other encoder text still needs review.
- When ExifTool does not recognize a file, MediaClean can verify MP2 and TTA internally, including the TTA header, seek table and frame CRCs. Selected PNG, GIF, WebP, BMP, JPEG and MP4 variants also have structural checks. Successful checks allow strict and deep cleaning. A limited audit still blocks both modes. Unknown boundaries or incomplete frames can prevent output.
- In **Filters**, set the signature destinations independently for the channel URL, Windows **Author's URL** and existing untimed lyrics. Profiles retain all three settings. Older profiles start with the author checkbox matching the previous channel setting. Author's URL is available on compatible ID3 and WMA files.
- **F2** separates the MP3 channel link (`WXXX:Channel`) from Windows **Author's URL** (`WOAR`). Automatic mode follows the author checkbox when signing is on and copies a new manual channel URL when signing is off. Keep, Replace and Remove override automatic mode. MediaClean flags damaged channel values such as `hannel` after some Windows edits.
- Repeated saves get the next available name, such as `Cover (1).png`. This includes media, ZIPs, artwork, previews, reports, profile exports and presets. CLI reports emit the actual path in the `exported` event.
- Choose **MP3 320**, **V0** or **V2** in F5 with a compatible encoder. Each preset explains the trade-off between size and quality. Use **F8** to download the optional encoder from PyPI after confirmation or import the original compatible wheel.
- Edit the **Signature** URL or text in Filters. Signing starts off. Importing the optional `Signature.json` sample activates its configured settings when used. Check the URL and preview your changes.
- Use **F6** for a tour, **F11** for hover tips and **F10** for optional local AI integration. Keep the original media and review output before sharing.

## Guides and source

- `MediaClean-2.6.0-Guide-FA.html` is the offline illustrated Persian guide. برای آموزش تصویری، این فایل را دانلود و در مرورگر باز کنید.
- `MediaClean-2.6.0-AI-Bridge.zip` contains an optional MCP adapter, instructions and license. The adapter requires Python 3.10 or later.
- `MediaClean-2.6.0-Source.zip` includes the application source, build scripts, notices and runtime packs. Application code is GPL-2.0-or-later.
- `MediaClean-2.6.0-ThirdParty-Sources.zip` contains source materials for bundled dependencies, including the compact GPL FFmpeg 7.1.6 build and its libraries. See NOTICES.md, BUILD.md and the supplement for details. The optional external encoder is downloaded separately and is excluded from this release.

- [Windows x86 source](https://github.com/mohammadhb1/MediaClean/releases/download/v2.6.0/MediaClean-2.6.0-Windows-x86-Source.zip) includes the x86 runtime, build tools, LAME and ExifTool sources. Use the shared ThirdParty-Sources archive for FFmpeg, x264, zlib and other shared components.
- [Android Lite source](https://github.com/mohammadhb1/MediaClean/releases/download/v2.6.0/MediaClean-2.6.0-Android-Source.zip) includes the app and jump3r source. The Android package is signed. Find its certificate fingerprint in the Android guide.

The automatic GitHub source downloads include the desktop, windows-x86 and android source trees. For Windows, also download the shared ThirdParty-Sources archive. See the [license and source map](https://github.com/mohammadhb1/MediaClean/blob/v2.6.0/PLATFORM-LICENSES.md).
