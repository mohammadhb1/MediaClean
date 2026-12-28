# MediaClean Lite for Android

One APK for Android 7.0 and later. The app contains DEX bytecode and Android resources without processor-specific native libraries. Media support depends on the phone's decoders and encoders. No Windows codec pack is required.

[Download MediaClean Lite](https://github.com/mohammadhb1/MediaClean/releases/download/v2.6.0/MediaClean-2.6.0-Android-Universal.apk) · [SHA-256 checksums](https://github.com/mohammadhb1/MediaClean/releases/download/v2.6.0/SHA256SUMS.txt)

<div dir="rtl">

## شروع سریع MediaClean Lite

۱. فایل APK را نصب کنید. اگر گوشی برای نصب مستقیم درخواست تأیید کرد، نشانی دانلود و امضای برنامه را بررسی کنید. در منوی بالای برنامه زبان، پوسته، راهنما و فهرست کدک‌های گوشی را پیدا می‌کنید.

۲. با «فایل یا ZIP» یک یا چند فایل را انتخاب کنید. برای زیرپوشه‌ها از «پوشه» استفاده کنید. در هر ردیف، «تگ‌ها و تصویر» تگ‌ها و پیش‌نمایش را نشان می‌دهد. برای ذخیره یا کپی عکس، روی تصویر بزنید.

۳. در «متعادل» فیلدهایی را که باید بمانند انتخاب کنید. از «تنظیمات» برای حذف لینک و چند خط آخر متن ترانه، امضا یا مقدار پیش‌فرض تگ‌ها استفاده کنید. «حفظ همه» کپی می‌سازد. «حذف همه» تگ‌های قابل حذف را برمی‌دارد. «عمیق» اگر نتواند نتیجه را بررسی کند، متوقف می‌شود.

۴. در «تبدیل و فشرده‌سازی» از پریست‌ها یک الگو انتخاب کنید یا نسخهٔ خودتان را با نام تازه ذخیره کنید. تبدیل ممکن است تگ‌ها و کاور اصلی را نگه ندارد. «پیش‌نمایش» تمام عملیات را روی فایل موقت انجام می‌دهد.

۵. برای ذخیره، در اندروید ۱۰ و بالاتر پوشهٔ پیش‌فرض `Download/MediaClean` است. می‌توانید پوشهٔ دیگری انتخاب کنید. تا پایان کار برنامه را باز نگه دارید. خروجی‌های هم‌نام شماره می‌گیرند. گزارش هر فایل در «نتیجه» دیده می‌شود.

### محدودیت‌های نسخهٔ موبایل

ابزارهای اجرایی ویندوز، افزونه‌های F8، رابط خط فرمان و پل محلی هوش مصنوعی در اندروید اجرا نمی‌شوند. دستیار متنی اختیاری از نشانی HTTPS دلخواه استفاده می‌کند. آرشیوهای رمزدار، چندلایه، RAR و 7z و همهٔ انواع فرمت‌های ویدئویی پوشش داده نمی‌شوند. برای ویدئوهای HEVC، پاک‌سازی عمیق مانند H.264 در دسترس نیست. برنامه اطلاعاتی را که در تصویر، خود صدا یا محتوای قابل مشاهده ثبت شده‌اند، محو نمی‌کند.

</div>

## What works on Android

| Task | Support |
| --- | --- |
| Music tags | MP3, MP2, ADTS AAC, FLAC, TTA, Ogg Vorbis, Opus, WAV, AIFF and compatible single-track M4A/M4B. Artwork, supported lyric fields, per-file overrides and batch defaults. |
| Pictures | JPEG, PNG, WebP and GIF metadata. Preserve compressed image data where the layout can be verified. Image export to JPEG, WebP or PNG. HEIF and BMP input for conversion depend on system support. |
| Video | Supported nonfragmented MP4, M4V and MOV layouts. Deep verification for supported H.264 tracks. Container cleanup for supported HEVC files. H.264 export with compatible AAC passthrough depends on hardware. |
| Audio export | Extract the first supported audio track to WAV or MP3 at 320 kbps, V0 or V2. Accepts mono or stereo input. |
| Batches | Select files, folders and ordinary ZIPs. An unsupported or unsafe entry stops that ZIP. A ZIP is limited to 5,000 entries and 4 GiB expanded. |
| Storage | Android's system picker, with a separate output copy. Android 10+ can save directly to Download/MediaClean. Keep the app open during a job. |
| Privacy | Files stay local. The optional assistant sends your written question and a short guide to the HTTPS endpoint you choose, with your API credential. It has no automatic file access. |

The desktop CLI, local AI bridge, third-party Windows plugins, encrypted archives, RAR, 7z, hardware-specific desktop controls and some formats are desktop features. Do not rely on metadata removal to hide visible or audible content. Some media structures must remain playable and cannot be removed.

## Signing and builds

Package name `io.github.mohammadhb1.mediaclean`. Release signing certificate SHA-256 fingerprint

```text
89d4057422df507af2596362c188fdcbb93510e3062561c5a641035634c2f9c6
```

This identifies the signing certificate across updates. Compare the SHA-256 of the downloaded APK separately with the release manifest. Verify the certificate with `apksigner verify --verbose --print-certs MediaClean-2.6.0-Android-Universal.apk`.

Install JDK 17, Python 3.10+, Android platform 35 and Android Build Tools 35.0.0. Set JAVA_HOME and ANDROID_HOME. Run from the folder containing this README.

```sh
python build.py
```

This creates an unsigned APK for local signing. For a signed build, supply a single-key PKCS12 file located outside this tree. Set MC_SIGN_STORE in the build environment without recording the password in scripts or history.

```sh
python build.py --keystore /path/to/your-own-key.p12
```

The compiler reads the included jump3r source archive. It builds the MP3 and MPEG packages directly. To use a different compatible version, replace the source archive and update JUMP and CHECK in build.py. A self-built app uses your own certificate and will not update the official app signed with a different key.

## Source and licenses

MediaClean application code is GPL-2.0-or-later. The unmodified [jump3r 1.0.5 source archive](https://repo.maven.apache.org/maven2/de/sciss/jump3r/1.0.5/jump3r-1.0.5-sources.jar) is included under third_party. It is licensed under LGPL-2.1-or-later. The executable contains the encoder, its notices and the full license texts in app/src/main/assets/licenses. The Android build does not include desktop FFmpeg, ExifTool or Python binaries.
