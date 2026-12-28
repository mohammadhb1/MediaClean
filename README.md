# MediaClean

**Edit audio, photos and video on Windows and Android.** Inspect the tags on a song, keep its artwork, remove old links from a batch of lyrics, or prepare smaller copies of an album. The same queue accepts individual files, folders and supported archives.

[راهنمای فارسی](Guide-FA.md) · [Release notes](RELEASE.md) · [Build and test](BUILD.md) · [Component notices](NOTICES.md)

<details dir="rtl">
<summary><strong>فارسی · معرفی برنامه، دانلود و شروع سریع</strong></summary>

<div dir="rtl">

### مدیاکلین چه کاری انجام می‌دهد؟

با مدیاکلین می‌توانید مشخصات آهنگ، عکس و ویدئو را در ویندوز و اندروید ببینید و ویرایش کنید. مثلاً می‌توانید کاور و نام هنرمند را نگه دارید، لینک‌ها را از متن چند آهنگ پاک کنید یا پیش از اشتراک عکس، اطلاعات موقعیت مکانی را حذف کنید. پاک‌سازی معمولی آفلاین است و فایل اصلی دست‌نخورده می‌ماند.

### کدام فایل را بگیرم؟

برای بیشتر رایانه‌های اینتل و AMD با ویندوز ۱۰ یا ۱۱، [نسخهٔ ۶۴ بیتی](https://github.com/mohammadhb1/MediaClean/releases/download/v2.6.0/MediaClean-2.6.0-Windows-x64.exe) را بگیرید. [نسخهٔ آزمایشی ARM64](https://github.com/mohammadhb1/MediaClean/releases/download/v2.6.0/MediaClean-2.6.0-Windows-ARM64.exe) مخصوص ویندوز ۱۱ روی آرم است و ابزارهای پردازش آن با شبیه‌سازی اجرا می‌شوند.

برای [ویندوز ۱۰ نسخهٔ ۳۲ بیتی](https://github.com/mohammadhb1/MediaClean/releases/download/v2.6.0/MediaClean-2.6.0-Windows-x86.exe) فایل x86 را بگیرید. کدگذار MP3 داخل همین نسخه است.

برای [نسخهٔ Lite برای اندروید ۷ به بالا](https://github.com/mohammadhb1/MediaClean/releases/download/v2.6.0/MediaClean-2.6.0-Android-Universal.apk) یک APK برای دستگاه‌های ۳۲ و ۶۴ بیتی عرضه شده است. برای انتخاب فایل و تنظیمات تبدیل، [راهنمای فارسی اندروید](https://github.com/mohammadhb1/MediaClean/blob/main/android/README.md) را ببینید. تبدیل ویدئو به کدک‌های گوشی بستگی دارد.

### شروع سریع ویندوز

۱. فایل اجرایی را در پوشه‌ای که اجازهٔ ذخیره دارید باز کنید. برای آموزش روی خود برنامه کلید <kbd>F6</kbd> را بزنید.

۲. فایل‌ها، پوشه یا یک آرشیو ZIP را وارد کنید. با <kbd>F2</kbd> تگ‌ها را ببینید. در حالت «متعادل» مواردی را که باید بمانند انتخاب کنید. «عمیق» استثنا نمی‌پذیرد و اگر بررسی ناقص باشد خروجی نمی‌سازد.

۳. پیش‌نمایش را بررسی کنید. پس از پاک‌سازی با <kbd>F3</kbd> نتیجه را با ورودی مقایسه کنید. برای تبدیل و فشرده‌سازی <kbd>F5</kbd> و برای مدیریت کدک‌ها <kbd>F8</kbd> را بزنید.

[راهنمای تصویری آفلاین](https://github.com/mohammadhb1/MediaClean/releases/download/v2.6.0/MediaClean-2.6.0-Guide-FA.html) · [هش فایل‌های دانلودی](https://github.com/mohammadhb1/MediaClean/releases/download/v2.6.0/SHA256SUMS.txt)

</div>
</details>

![MediaClean desktop in Persian](docs/desktop.png)

## Download 2.6.0

Open **Releases → v2.6.0**. Save the EXE in a writable folder and run it. No administrator access or Python installation is needed for the app. Windows executables are unsigned. The Android APK is signed. Compare the SHA-256 digest with `SHA256SUMS.txt`.

| Platform | Download | Notes |
| --- | --- | --- |
| 10 or 11 on Intel or AMD x64 | [Windows x64](https://github.com/mohammadhb1/MediaClean/releases/download/v2.6.0/MediaClean-2.6.0-Windows-x64.exe) | Intel and AMD PCs |
| 11 on Arm | [Windows ARM64](https://github.com/mohammadhb1/MediaClean/releases/download/v2.6.0/MediaClean-2.6.0-Windows-ARM64.exe) | Experimental. Native ARM64 interface with separate x64 tools running under [Windows emulation](https://learn.microsoft.com/en-us/windows/arm/apps-on-arm-x86-emulation). |
| Windows 10, 32-bit | [Windows x86](https://github.com/mohammadhb1/MediaClean/releases/download/v2.6.0/MediaClean-2.6.0-Windows-x86.exe) | Includes MP3 encoding. Up to two concurrent jobs. HEIF input is unavailable. |
| Android 7.0+ | [MediaClean Lite • Universal APK](https://github.com/mohammadhb1/MediaClean/releases/download/v2.6.0/MediaClean-2.6.0-Android-Universal.apk) | One signed APK. [Mobile features, installation and limits](https://github.com/mohammadhb1/MediaClean/blob/main/android/README.md). |

Ordinary metadata cleaning works offline. MP3 encoding is built into x86 and Android. On Windows x64 and Windows 11 on Arm, open **F8** to add an encoder. The desktop instructions below use Windows shortcuts.

**Optional downloads** include the illustrated Persian guide (`MediaClean-2.6.0-Guide-FA.html`), a sample profile (`Signature.json`) and a Python adapter for AI clients (`MediaClean-2.6.0-AI-Bridge.zip`).

### Audio compatibility in 2.6.0

The raw audio reader now handles MP3, MP2 and ADTS AAC with leading or trailing zero padding, including files with no ID3 header and padding larger than 64 KiB. It recognizes leading APEv2, stacked ID3 tags and matched ID3v2.4 footers. Tag-like bytes inside the final frame stay in the audio. F3 reports how many frames matched and how many leading padding bytes were removed.

The reader checks consecutive frames and compares the frame count, byte count and SHA-256 of the entire compressed audio range before publishing a cleaned result. It refuses to jump over broken frames or ambiguous stream boundaries. Keep the original file if you see such a warning. A successful comparison guarantees preservation of the accepted frame bytes, not the quality of the original recording.

If ExifTool cannot identify a supported MP2 or TTA file, MediaClean checks the frame boundaries and surrounding tags, then compares the stream information with FFmpeg. For TTA it also checks the CRC32 of the header, seek table and every audio frame. Structural checks are available for selected PNG, GIF, WebP, BMP, JPEG and MP4 variants. A successful structural audit can qualify a file for strict mode and deep cleaning. Open **F3** to see which reader ran.

## New in 2.6.0

- **Balanced** and **Deep** sit beside Preview. Balanced shows detected fields and lets you keep exceptions. Deep lists removal targets, suppresses signatures and rejects incomplete inspections. Neither identifies personal details embedded in pixels, speech or subtitles.
- **F2** includes plain and timed lyrics. Browse detected metadata by family, review source values and change supported text fields. For supported PNG and MP4 files, an alternate reader and writer can handle common text fields when ExifTool cannot identify the format.
- **F3** compares verified audio tags. A matching LAME3.99r header in an unchanged MP3 stream is technical information. Unknown or changed values still need review.
- **New preset** loads a template into a separate editor. Choose a name and change the settings without changing the original. Use **New profile** for reusable metadata policies and signature settings.
- Try **Soft neon dark** or **Warm paper**. Right-click the theme button to save and reuse background and accent colors. **F6** highlights controls in the workspace. Open field help with the question mark or **F1**.

## First edit

1. Drop a file or archive into the queue. Choose a language in the main window. Use **F6** for a walkthrough.
2. Press **F4** for your metadata policy. **Keep all** takes the exact-copy path. **Custom** supports per-tag exceptions and edits. **Deep clean** applies the strongest available removal policy for the format.
3. Press **F2** for music tags. Pick *Replace*, enter an album or artist and save in the profile to reuse it. A profile assigned to a media type takes precedence over the general profile.
4. Preview with **Ctrl+D**, inspect the changes, then start cleaning with **Ctrl+Enter**. Open the resulting folder or use **Ctrl+F3** for the last saved result. Check any remaining review flags.

**Signature destinations.** In **Filters**, choose any combination of the channel URL, Windows **Author's URL** and a footer in existing untimed lyrics. The two URL fields accept the link only. The footer can contain text, a link or both. Author's URL requires a compatible ID3 or WMA file. Profiles remember the three choices separately. A profile saved before this update starts with the author checkbox matching the old channel URL setting.

**MP3 links in Windows.** Open **F2** under the Custom policy. **URL (Channel)** writes `WXXX:Channel`. Windows **Properties → Details → Author's URL** reads `WOAR`. With signing on, automatic mode writes the signature link to the author field only when its checkbox is selected. With signing off, automatic mode copies a new channel URL entered using **Replace**. Without a new link, automatic mode removes the previous author URL. Choose **Keep**, **Replace** or **Remove** in **F2** to override automatic behavior for the author field.

Some Windows versions damage the channel value when editing the author URL. If only a fragment such as `hannel` remains, MediaClean flags the damage. Read the Windows address from **Author's URL** and restore the channel link from a known good copy.

**Saving another copy.** An existing `song.mp3` stays in place. MediaClean tries `song (1).mp3`, then `song (2).mp3` until a name is available. The same rule covers conversion, ZIP files, original artwork, PNG previews, reports and exported profiles or presets, including concurrent saves. Check the result or save message for the actual name. CLI report exports return the final `path` in the `exported` event.

**Example**

Select a group of songs. In Batch lyrics set the last-line count to 2. Enable link and handle filters. Counts apply to original nonempty lines. **Signature** is optional and starts off. To add a text-only footer, enable it, clear the link in Filters, enter your text and select only the lyrics destination. Preview before processing. Existing untimed lyrics receive a footer once. Missing and timed lyrics receive no footer.

## Conversion and plugins

With the MP3 encoder active, choose **Audio** or **Extract video audio** in F5. Select **MP3 320** for releases requiring 320 kbps CBR, **MP3 V0** for the highest LAME variable quality, or **MP3 V2** for smaller everyday listening copies. The description below the list follows the selection. VBR size depends on the audio. The variable quality presets leave the size ceiling off.

Use **F5** for audio, video and image conversion, saved presets, samples and size targets. The compact engine supports image conversion, H.264 and compatible stream copies. The optional engine adds audio encoding, HEVC, VP9 and AV1. **F8** shows the active version, file size, supported formats and a sample GPU encoding test. Device and driver support vary.

- Download from PyPI or import a compatible WHL or ZIP in a writable portable folder. The managed installation lives in `MediaClean.Plugins`. Disable or uninstall it in F8.
- If you already have a compatible portable engine, keep its `MediaClean.Codecs` directory beside the application.
- To use an external standalone FFmpeg, inspect its path and digest and confirm only a file you trust. It runs with your user permissions. Unlinking leaves your file in place. This manager does not install system-wide codecs or load arbitrary extension DLLs.

**Back** or **Alt+Left** returns to the previous conversion step. Close exits the flow. Use **F11** to turn hover tips on or off. The preview panel can save the current frame or artwork preview as PNG.

## Local AI client

**F10** can grant temporary loopback access to 1–100 music items. Review proposals before applying them to the queue. An assistant cannot run the cleaning operation through this interface. The optional [stdio adapter](tools/mediaclean_mcp.py) needs Python 3.10 or later. See [Persian setup instructions](tools/AI-FA.md).

## Privacy and boundaries

Cleaning and conversion run locally. The optional assistant can use a compatible HTTPS API after confirmation. The offline helper works without credentials. Keep personal settings, full reports, private media and API keys out of commits. The optional **Buy Me a Coffee** panel in the menu renders public addresses and QR codes locally. Verify the selected network and asset in your own wallet. The app does not handle payments or require a wallet.

F3 identifies the reader. A limited fallback scan with Mutagen, FFmpeg or Pillow requires review and cannot pass strict or deep verification. Format headers, playback properties, visible watermarks, the filename and hidden data in samples or pixels can remain. Keep originals and review sensitive outputs before sharing. A technical encoder label such as LAME can describe the audio stream even after ID3 removal.

## Development

Read [BUILD.md](BUILD.md) to build with Zig 0.14.1 and Python. The repository includes test fixtures generated at run time. See [verification.json](tests/verification.json) for tested scope and limitations. Application code is distributed under [GPL-2.0-or-later](LICENSE). Third-party components retain their own licenses.

## Source and redistribution

[Component licenses and source packages by platform](PLATFORM-LICENSES.md) · [مجوزها و سورس هر نسخه](PLATFORM-LICENSES.md)

For [Android](https://github.com/mohammadhb1/MediaClean/blob/main/android/README.md), use the android directory or the Android source ZIP. It includes the Java MP3 encoder source and notices. For [Windows x86](https://github.com/mohammadhb1/MediaClean/blob/main/windows-x86/README.md), use the Windows x86 source ZIP and the shared third-party source archive.

For x64 and ARM64 download **MediaClean-2.6.0-Source.zip** and **MediaClean-2.6.0-ThirdParty-Sources.zip** from the same release. The first includes the app, tests, build scripts and seven runtime packs. The second supplies upstream sources and build information for bundled components. Keep both archives available alongside the executables. See [component notices](NOTICES.md), [licenses](licenses/) and the source supplement for details.

The bundled FFmpeg 7.1.6 executable uses a custom GPL build with x264. See [the build script](src/build-media.sh) and [FFmpeg licensing](https://ffmpeg.org/legal.html). The extended encoder available through F8 comes separately from the [upstream wheel](https://pypi.org/project/imageio-ffmpeg/0.6.0/#files) after user confirmation. Its binary is excluded from all assets. This source supplement does not cover redistribution of that optional binary.
