// Context-sensitive tips, inline guidance and walkthroughs for native forms.
inline w Form::hint(const Field &f) const {
    struct Hint { const char *key; const wchar_t *persian, *english; };
    if (f.key == "scope" && f.type == 2)
        return T(L"آخرین اجرا فقط نتیجهٔ آخرین عملیات را صادر می‌کند. گزارش کامل ممکن است مسیر و متن خصوصی را هم نشان دهد.",
                 L"Last run exports just the latest operation. A full report can include private text and paths.");
    if (f.key == "endpoint" && f.type == 7)
        return T(L"این نشانی برای اتصال روی همین کامپیوتر است. آن را همراه کلید موقت فقط در برنامهٔ مورد اعتماد وارد کنید.",
                 L"Enter this local address and temporary key only in a trusted client on this computer.");
    if (f.key == "path")
        return f.type == 6
            ? T(L"از دکمهٔ کنار کادر برای پیدا کردن فایل کمک بگیرید. مسیر و منبع آن را بررسی کنید.",
                L"Browse for the file matching the selected operation. Check the source and location before confirming.")
            : T(L"مسیر موتور را با محل نصب مورد انتظار خود مقایسه کنید.",
                L"Compare this engine path with the expected installation location.");
    if (f.key == "mwoar")
        return T(L"«خودکار» تنظیم نشانی هنرمند در امضا را دنبال می‌کند. «حفظ»، «حذف» یا «جایگزینی» برای این فیلد اولویت دارد.",
                 L"Auto follows the signature’s artist URL switch. Explicit Keep, Remove or Replace takes precedence.");
    if (f.key == "murl")
        return T(L"نشانی کانال با نشانی هنرمند ویندوز فرق دارد. هنگام امضا، تیک نشانی کانال را هم در فیلترها بررسی کنید.",
                 L"The channel and Windows artist URL are separate. Check the Channel URL switch in Filters when signing.");
    if (f.type == 2 && (f.key == "music" || f.key == "video" || f.key == "image" || f.key == "text"))
        return T(L"این نوع فایل از پروفایل اختصاصی پیروی می‌کند. برای اجرای قواعد مشترک، پروفایل عمومی را انتخاب کنید.",
                 L"This file type uses its own profile. Choose the general profile to follow shared rules.");
    static constexpr Hint list[]{
        {"signature", L"نشانی کانال، نشانی هنرمند و لیریک را جداگانه انتخاب کنید.", L"Choose the channel, artist and lyric destinations separately."},
        {"link", L"نشانی کامل را با https:// وارد کنید. برای امضای فقط متنی، این کادر را خالی بگذارید.", L"Enter a full URL beginning with https://. Leave blank for a text-only signature."},
        {"signatureText", L"متن یک یا چندخطی امضا در پایان لیریک می‌آید. اگر لینک هم دارید، زیر متن می‌آید. برای امضای فقط لینک، این کادر را خالی بگذارید.", L"Write one or more lines for the lyrics footer. The link goes below the text. Leave blank for a link-only signature."},
        {"urlTag", L"فقط لینک را در تگ نشانی آهنگ می‌نویسد. اگر لینک خالی باشد این گزینه اثری ندارد.", L"Only the link goes into the audio URL tag. A blank link skips this step."},
        {"authorUrlTag", L"در مشخصات MP3 ویندوز، در قسمت Author’s URL دیده می‌شود. در F2 گزینهٔ خودکار را انتخاب کنید.", L"Shown in Windows MP3 properties under Author’s URL. Select Auto in F2."},
        {"lyricsLink", L"امضا را فقط به انتهای لیریک معمولی موجود اضافه می‌کند. زمان‌ها حفظ می‌شوند.", L"Append the signature only to existing untimed lyrics. Timing is preserved."},
        {"sites", L"دامنه‌های ساده و لینک‌های کامل را در فیلدهای انتخابی پیدا می‌کند.", L"Find bare domains and full links in the selected text fields."},
        {"obfuscated", L"در کنار حذف لینک‌ها، شکل‌هایی مانند example[.]com را بررسی می‌کند.", L"Also check disguised links such as example[.]com when link filtering is on."},
        {"handles", L"شناسه‌هایی مانند @channel را در فیلدهای انتخابی حذف می‌کند.", L"Remove social handles such as @channel from the selected fields."},
        {"handleToSpace", L"پسوندهای چسبیده به آیدی را نیز تا اولین فاصله حذف می‌کند.", L"Include suffixes attached to the handle up to the next space."},
        {"emails", L"نشانی‌های ایمیل را از متن فیلدهای انتخابی پاک می‌کند.", L"Remove email addresses from the selected text fields."},
        {"wholeLine", L"اگر یک سطر به فیلتر بخورد، متن کل سطر پاک می‌شود. پیش‌نمایش را ببینید.", L"Remove the entire matching line. Check the preview for unintended cuts."},
        {"trimLines", L"بعد از حذف لینک یا آیدی، فاصله‌های اضافه را مرتب می‌کند.", L"Tidy leftover spaces after removing a link or handle."},
        {"removeBlank", L"فاصلهٔ خالی بین بندهای لیریک هم ممکن است حذف شود.", L"This may also remove blank lines between verses."},
        {"trimFirst", L"برای هر آهنگ جداگانه سطرهای غیرخالی ابتدای لیریک را می‌شمارد. صفر یعنی غیرفعال.", L"Count nonblank lines from the beginning of each song. Zero disables trimming."},
        {"trimLast", L"با وارد کردن ۲، دو سطر غیرخالی از پایان لیریک هر آهنگ انتخاب می‌شود. پیش‌نمایش را ببینید.", L"Enter 2 to target the final two nonblank lines of each song. Check the preview."},
        {"smartAds", L"سرآغازهای رایج تبلیغات را جستجو می‌کند. پیش از پردازش گروهی نتیجه را بررسی کنید.", L"Look for common promotional phrases. Preview the results before a batch."},
        {"smartCommon", L"خطوط مشکوک مشترک بین فایل‌ها را بررسی می‌کند. تکرار متن به‌تنهایی برای حذف کافی نیست.", L"Check repeated promotional lines across files. Repetition alone is insufficient."},
        {"scope", L"ستاره همهٔ فیلدها را شامل می‌شود. برای محدود کردن، نام‌هایی مانند title,lyrics بنویسید.", L"Use * for all fields or enter a comma-separated list such as title,lyrics."},
        {"whitelist", L"دامنه یا آیدی کامل را برای حفظ آن بنویسید.", L"Enter a domain or full handle you want to keep."},
        {"regex", L"هر قاعده را در سطری جدا بنویسید و روی متن آزمایشی امتحان کنید.", L"Enter one rule per line. Test your rules on sample text first."},
        {"ignorecase", L"در قواعد Regex بین حروف کوچک و بزرگ تفاوت نمی‌گذارد.", L"Treat upper- and lowercase letters as equal in regular expressions."},
        {"sample", L"برای آزمایش فیلترها، چند خط نمونه اینجا وارد کنید.", L"Enter a few lines here to test your filters."},
        {"level", L"بررسی عمیق اطلاعات جاسازی‌شده را هم می‌خواند. بیشترین سطح زمان بیشتری می‌برد.", L"Deep inspection also reads embedded data. Maximum inspection takes longer."},
        {"strict", L"اگر نتیجه نیازمند بررسی باشد، نسخهٔ خروجی را تحویل نمی‌دهد.", L"Block publication when the output needs review."},
        {"motionMode", L"انتخاب تصویر پایه می‌تواند حرکت و اطلاعات HDR را از خروجی حذف کند.", L"Keeping only the still image may discard motion and HDR information."},
        {"subtitles", L"مسیرهای زیرنویس را در صورت پشتیبانی ظرف نگه می‌دارد.", L"Keep subtitle tracks when the container supports them."},
        {"attachments", L"فونت پیوست ممکن است برای نمایش زیرنویس لازم باشد. پیوست‌ها را هم بررسی کنید.", L"Attached fonts may be needed for subtitles. Review any retained attachments."},
        {"chapters", L"عنوان و زمان فصل‌های ویدئو را نگه می‌دارد.", L"Keep video chapter names and timestamps."},
        {"scrubEncoder", L"اطلاعات مستقل کدگذار را در ویدئوی سازگار بررسی می‌کند.", L"Check compatible video for isolated encoder settings."},
        {"verifyFrames", L"فریم‌های ویدئو را رمزگشایی و مقایسه می‌کند. زمان بیشتری لازم دارد.", L"Decode and compare video frames. This takes additional time."},
        {"videoSEI", L"حذف همهٔ SEI ممکن است به HDR و زیرنویس آسیب بزند.", L"Removing all SEI may affect HDR and embedded captions."},
        {"raster", L"تصویر یا ویدئو دوباره کدگذاری می‌شود. کیفیت یا رنگ خروجی ممکن است عوض شود.", L"Re-encode the picture or video. Quality and color can change."},
        {"keepTree", L"ساختار زیرپوشه‌ها را در مقصد بازسازی می‌کند.", L"Recreate source subfolders in the destination."},
        {"cleanNames", L"فیلترها را روی نام فایل‌ها و پوشه‌های خروجی هم اجرا می‌کند.", L"Apply filters to output filenames and folder names too."},
        {"anonymize", L"نام تصادفی می‌سازد و بر قالب نام‌گذاری اولویت دارد.", L"Random filenames take precedence over the naming template."},
        {"rename", L"برای نمونه از {index} - {artist} - {title} استفاده کنید.", L"Try {index} - {artist} - {title}."},
        {"keepDate", L"زمان آخرین ویرایش ورودی را روی نسخهٔ خروجی می‌گذارد.", L"Use the original modification time for the output copy."},
        {"skipClean", L"اگر فایل دقیقاً یکسان باشد، در صورت امکان از ساخت کپی صرف‌نظر می‌کند.", L"Avoid making a byte-identical copy when possible."},
        {"stripCover", L"متادیتای داخل تصویر کاور را جداگانه بررسی و پاک می‌کند.", L"Inspect and clean metadata inside the cover image separately."},
        {"redact", L"نام، مسیر و مقادیر خصوصی را از گزارش صادرشده کنار می‌گذارد.", L"Exclude filenames, paths and private values from exported reports."},
        {"zip", L"نسخه‌های خروجی را در یک ZIP قرار می‌دهد. رمز را هنگام شروع تعیین کنید.", L"Bundle the results in a ZIP. You can enter a password at the start."},
        {"sideMode", L"برای اجرای قواعد روی فایل‌های LRC و TXT گزینهٔ فیلتر را انتخاب کنید.", L"Choose filtering to apply rules to LRC and TXT sidecars."},
        {"archiveLimit", L"حد مجموع اندازهٔ فایل‌های بازشده از یک آرشیو و زیرمجموعه‌هایش است.", L"Limit the total expanded size of an archive and its nested archives."},
        {"maxEntries", L"مجموع فایل‌های آرشیو و آرشیوهای درون آن را محدود می‌کند.", L"Limit the total number of files, including nested archives."},
        {"depth", L"مقدار ۱ تنها خود آرشیو اصلی را می‌پذیرد.", L"Set 1 to allow only the outer archive."},
        {"forget", L"رمز ورودی را از حافظهٔ این اجرا پاک می‌کند.", L"Forget the input password for this session."},
        {"theme", L"«ویندوز» از تنظیم سیستم پیروی می‌کند. «نئون ملایم» زمینهٔ تیره و رنگ‌های آرام دارد. رنگ‌های دلخواه را از «رنگ‌های پوسته» انتخاب کنید.", L"Windows follows your system. Soft neon uses a dark background and muted highlights. Open the theme colors editor for custom colors."},
        {"baseIndex", L"رنگ زمینهٔ پوسته را از فهرست رنگ‌ها انتخاب کنید. متن و کنترل‌ها باید روی آن خوانا بمانند.", L"Choose a base surface color. Check that text and controls stay easy to read."},
        {"baseHex", L"کد شش‌رقمی رنگ زمینه، مانند #142539 را وارد کنید یا از دکمهٔ کنار کادر کمک بگیرید.", L"Enter a six-digit base color such as #142539 or use the picker beside this field."},
        {"accentHex", L"رنگ دکمه‌ها را با ابزار رنگ یا کدی مثل #64D9CA تعیین کنید.", L"Set the action color with the picker or a code such as #64D9CA."},
        {"presetBase", L"پریست پایه را قبل از ویرایش انتخاب کنید. تغییر پایه تنظیمات آن را دوباره بار می‌کند.", L"Choose a starting preset before editing. Changing the base reloads its settings."},
        {"issues", L"برای رفع ناسازگاری، به تنظیمات قبلی برگردید. فرمت، کدک و مسیرهای صدا را با این فهرست تطبیق دهید.", L"Go back to resolve incompatibilities. Compare the format, codec and audio tracks with these findings."},
        {"default", L"دفعهٔ بعد این پریست برای همین نوع رسانه از قبل انتخاب می‌شود.", L"Start with this preset the next time you convert this kind of media."},
        {"route", L"بخش پیشنهادی را بررسی کنید. باز کردن آن به‌تنهایی فایل‌های شما را تغییر نمی‌دهد.", L"Review the suggested panel. Opening it alone does not modify your files."},
        {"context", L"فقط تعداد فایل‌های هر گروه به درخواست متنی افزوده می‌شود. متن ارسالی را در مرحلهٔ بعد مرور کنید.", L"Add a count by media type. Review the outgoing text at the next step."},
        {"access", L"این کلید موقت برای همین اتصال است. آن را در چت وارد نکنید و پس از پایان کار دسترسی را ببندید.", L"This temporary key is for the local connection. Keep it out of chats and revoke access when done."},
        {"names", L"با فعال کردن این گزینه دستیار محلی نام فایل‌ها را هم می‌خواند. نام‌ها می‌توانند حاوی اطلاعات شخصی باشند.", L"Allow the local client to read file names. Names can reveal private information."},
        {"tags", L"فقط در صورت نیاز تگ‌های آهنگ فعلی را در اختیار دستیار محلی قرار دهید.", L"Share the current track’s basic tags with the local client only when needed."},
        {"targets", L"پیش از پذیرش پیشنهاد، فهرست آهنگ‌های هدف را با انتخاب خود مقایسه کنید.", L"Check the target tracks against your selection before accepting a proposal."},
        {"wallet", L"پس از کپی، هم نام شبکه و هم نشانی کامل را در کیف پول تطبیق دهید.", L"Check the network and full address in your wallet after copying."},
        {"sha256", L"این کد شناسهٔ محتوای فایل است. آن را با مقدار منتشرشده توسط منبع معتبر مقایسه کنید.", L"This identifies the file contents. Compare it with the checksum from a trusted source."},
        {"confirmed", L"این گزینه به برنامه اجازه می‌دهد فایل اجرایی انتخاب‌شده را اجرا کند. اگر از منبع فایل مطمئن نیستید، پنجره را ببندید.", L"This permits running the chosen executable. Close this dialog if you are unsure of its origin."},
        {"accentIndex", L"رنگ دکمهٔ اصلی و وضعیت‌های فعال را انتخاب کنید.", L"Choose a color for primary actions and active controls."},
        {"zoom", L"در کنار مقیاس ویندوز، اندازهٔ اجزای برنامه را تنظیم می‌کند.", L"Scale the interface in addition to Windows display scaling."},
        {"compact", L"تعداد بیشتری فایل در صف نمایش داده می‌شود.", L"Show more files at a time in the queue."},
        {"animation", L"حرکت نوار پیشرفت را نرم‌تر می‌کند.", L"Smooth the progress bar between updates."},
        {"low", L"هر بار یک فایل پردازش می‌شود و رابط کمتر بازترسیم می‌شود.", L"Process one file at a time and reduce screen updates."},
        {"threads", L"با ۱ فایل‌ها به نوبت و با ۳ حداکثر سه فایل هم‌زمان پردازش می‌شوند. عدد بیشتر ممکن است حافظهٔ بیشتری بخواهد. برای سیستم ضعیف ۱ را انتخاب کنید.", L"Use 1 to process one file at a time or 3 for up to three at once. More jobs can use more memory. Choose 1 for modest hardware."},
        {"lowPriority", L"اولویت فرایند پردازش را برای روان‌تر ماندن برنامه‌های دیگر کم می‌کند.", L"Reduce worker priority to keep other applications responsive."},
        {"sound", L"پس از پایان پردازش یک صدای کوتاه پخش می‌شود.", L"Play a short sound when the batch finishes."},
        {"history", L"برای بازیابی صف در اجرای بعدی، مسیرهای ورودی در تنظیمات ذخیره می‌شوند.", L"Save input paths in settings for queue recovery on the next launch."},
        {"rememberDest", L"پوشهٔ انتخاب‌شده برای خروجی را در تنظیمات نگه می‌دارد.", L"Save the selected output folder in settings."},
        {"reverse", L"ترتیب نمایش ردیف‌ها را برعکس می‌کند.", L"Reverse the current sort order."},
        {"filter", L"این گزینه ردیف‌های قابل مشاهده را محدود می‌کند. پیش از اجرا تعداد فایل‌های هدف را ببینید.", L"Show matching entries only. Check the target count before processing."},
        {"sort", L"ردیف‌ها را براساس ستون انتخابی مرتب می‌کند.", L"Sort the queue by the selected column."},
        {"coverAction", L"جایگزینی روی جلد جلو اعمال می‌شود. افزودن، کاورهای فعلی را هم نگه می‌دارد.", L"Replace acts on the front cover. Add retains the existing artwork."},
        {"replaygain_track_gain", L"حذف ReplayGain می‌تواند بلندی پخش را در پخش‌کننده‌های سازگار تغییر دهد.", L"Removing ReplayGain may change playback volume in compatible players."},
        {"replaygain_album_gain", L"این مقدار بر بلندی پخش آلبوم در پخش‌کننده‌های سازگار اثر می‌گذارد.", L"This tag affects album playback volume in compatible players."},
        {"autoOpen", L"پس از ذخیرهٔ موفق، پوشهٔ نتیجه در ویندوز باز می‌شود. در پیش‌نمایش، پوشه‌ای باز نمی‌شود.", L"Open the destination after saving results. Previews never open it."},
        {"coverPath", L"جایگزینی یا افزودن کاور به یک تصویر نیاز دارد. عکس انتخاب‌شده را در پیش‌نمایش بررسی کنید.", L"Choose a picture for adding or replacing artwork. Check the preview first."},
        {"active", L"پروفایل مجموعه‌ای از تنظیمات ذخیره‌شده است. اگر پروفایل ویژهٔ یک نوع فایل را تعیین کرده باشید، همان اولویت دارد.", L"A profile stores reusable settings. A media-specific profile takes priority over the general profile."},
        {"metadataMode", L"حفظ همه برای نگه‌داشتن تگ‌هاست. پیش از حذف همه، تکلیف لیریک و کاور را هم بررسی کنید.", L"Keep all retains metadata. Check lyrics and artwork before choosing Remove all."},
        {"intent", L"این قاعده برای همهٔ تگ‌هایی است که در این صفحه علامت می‌زنید. با لغو قاعدهٔ اختصاصی، رفتار تگ دوباره به سیاست پایه برمی‌گردد.", L"Apply this choice to every tag you check on this page. Reset an exception to return to the base policy."},
        {"page", L"مقصد را انتخاب کنید و «ثبت و ادامهٔ انتخاب» را بزنید. در پایان، همهٔ تغییرات را با هم پیش‌نمایش کنید.", L"Choose a page and press Set & continue. Preview all changes together when you finish."},
        {"view", L"علت هشدار و تغییرات تگ‌ها را در خلاصه بخوانید. برای دیدن جزئیات بیشتری از بررسی، نمای JSON را انتخاب کنید.", L"Check warnings and tag changes in the summary. Switch to JSON for more inspection details."},
        {"raw", L"با «کپی همه» متن کامل به کلیپ‌بورد می‌رود. پیش از اشتراک‌گذاری، اطلاعات خصوصی را مرور کنید.", L"Copy all places the full text on the clipboard. Review private details before sharing it."},
        {"current", L"این کادر فقط برای مشاهده است. تغییرات را در قواعد بنویسید.", L"These values are read-only. Use the rules field to make changes."},
        {"name", L"نامی یکتا و به‌یادماندنی برای استفادهٔ دوباره انتخاب کنید.", L"Choose a unique name that you can recognize later."},
        {"rules", L"هر قانون را در یک خط بنویسید. نام تنها برای حفظ و علامت منفی پیش از نام برای حذف است.", L"Use one rule per line. A bare tag name keeps the tag. A leading minus removes it."},
        {"pw", L"برای آرشیو بدون رمز این کادر را خالی بگذارید.", L"Leave this field empty for an unencrypted archive."},
        {"remember", L"از همین رمز برای آرشیوهای بعدی استفاده می‌شود. با بستن برنامه پاک می‌شود.", L"Reuse this password for later archives until the app closes."},
        {"side", L"فایل‌های همراه، مثل متن ترانه، ممکن است اطلاعات جداگانه‌ای داشته باشند. آن‌ها را هم بررسی کنید.", L"Sidecars may carry additional information such as separate lyrics. Review these as well."},
        {"lyricsFind", L"عبارت را در متن هر آهنگ جستجو می‌کند. زمان‌ها دست‌نخورده می‌مانند.", L"Search each song’s lyrics independently. Timing is protected."},
        {"lyricsReplace", L"متن جایگزین را بنویسید. برای حذف عبارتِ پیدا شده، این کادر را خالی بگذارید.", L"Enter the replacement. Leave it empty to delete the matched text."},
        {"query", L"نام فایل یا بخشی از مسیرش را وارد کنید. تعداد فایل‌های هدف را پیش از اجرا بررسی کنید.", L"Find a filename or part of a path. Check the target count before processing."},
        {"endpoint", L"نشانی کامل سرویس را از ارائه‌دهندهٔ خود بگیرید. کلید را در نشانی وارد نکنید.", L"Use your provider’s full HTTPS address. Do not put an API key in the URL."},
        {"model", L"نام دقیق مدل را طبق تنظیمات سرویس خود وارد کنید.", L"Use the exact model name supported by your provider."},
        {"secret", L"کلید را فقط برای این درخواست وارد کنید. این کلید در تنظیمات برنامه ذخیره نمی‌شود.", L"Enter a key for this request only. MediaClean does not store it in settings."},
        {"message", L"متن و درخواست خود را بنویسید. قبل از ارسال به سرویس بیرونی، اطلاعات قابل اشتراک را مرور کنید.", L"Type your request and review the information you want to share before sending it."},
        {"body", L"این متن برای سرویس بیرونی فرستاده می‌شود. اگر اطلاعات خصوصی دارد، پنجره را ببندید و درخواست تازه‌ای بنویسید.", L"The external service will receive this text. If it contains private details, close this dialog and revise your request."},
        {"answer", L"پاسخ را بخوانید و با فایل‌های انتخابی مقایسه کنید. خواندن پاسخ تغییری در صف ایجاد نمی‌کند.", L"Compare the advice with your selected files. Reading it leaves the queue unchanged."},
        {"proposal", L"ابتدا تغییرات پیشنهادی را بخوانید. پس از اعمال در صف، پیش‌نمایش بگیرید.", L"Review suggested changes. Preview them after applying to the queue."},
    };
    for (const auto &h : list)
        if (f.key == h.key)
            return T(h.persian, h.english);
    if (f.type == 3 && f.key == "a")
        return T(L"برای ZIP خروجی رمز تازه‌ای انتخاب کنید. با خالی گذاشتن هر دو کادر، بسته بدون رمز ساخته می‌شود.",
                 L"Choose a new password for the output ZIP. Leave both fields empty to create an unencrypted archive.");
    if (f.type == 3 && f.key == "b")
        return T(L"برای جلوگیری از اشتباه، رمز انتخابی را دقیقاً تکرار کنید.", L"Enter the same password again to check for typing mistakes.");
    if (f.key == "url" && f.type == 7 && data.contains("body"))
        return T(L"نشانی مقصد را با نشانی ارائه‌دهندهٔ خود تطبیق دهید. کلید تنها پس از تأیید به این مقصد فرستاده می‌شود.",
                 L"Match this address against your provider’s URL. Your key is sent here only after confirmation.");
    if (f.key == "action" && data.contains("active"))
        return T(L"اینجا می‌توانید پروفایل را فعال، کپی یا از یک فایل وارد کنید. انتخاب را با دکمهٔ ادامه تأیید کنید.",
                 L"Activate, copy or import a profile here. Choose Continue to confirm the operation.");
    if (f.key == "find")
        return data.contains("view")
            ? T(L"فقط سطرهای گزارش که عبارت جستجو را دارند نشان داده می‌شوند.", L"Show only report lines containing your search term.")
            : T(L"متن مورد نظر را برای جایگزینی در هر آهنگ وارد کنید.", L"Find the text to replace separately in each song.");
    if (f.key == "replace" && data.contains("find"))
        return T(L"برای پاک کردن عبارت مورد نظر، این قسمت را خالی بگذارید.", L"Leave this blank to remove the matching phrase.");
    if (f.type == 0 && (f.key == "url" || f.key == "woar"))
        return T(L"برای وارد کردن آدرس جدید «جایگزینی» را انتخاب کنید. نشانی نهایی را در پیش‌نمایش ببینید.",
                 L"Choose Replace to enter a new URL. Review the result in Preview before saving.");
    if (f.type == 2 && f.key.size() > 1 && f.key[0] == 'm' &&
        find(f.choices.begin(), f.choices.end(), T(L"جایگزینی", L"Replace")) != f.choices.end())
        return T(L"حفظ برای هر فایل مستقل است. جایگزینی مقدار تازه را به کل انتخاب می‌دهد.",
                 L"Keep is per file. Replace applies the new value to the selection.");
    return {};
}

inline void Form::prepareHints() {
    auto note = [&](const char *key, const wchar_t *persian, const wchar_t *english) {
        if (!notes.count(key))
            notes[key] = T(persian, english);
    };
    note("threads", L"عدد ۱ یعنی فایل‌ها یکی‌یکی پردازش شوند. با عدد ۳ می‌توان تا سه فایل را هم‌زمان پردازش کرد. عدد بالاتر حافظهٔ بیشتری می‌خواهد.",
                    L"1 processes files one by one. 3 runs up to three at once. Higher values may use more memory.");
    note("autoOpen", L"پس از ذخیرهٔ نتیجهٔ پاک‌سازی یا تبدیل، پوشه باز می‌شود. پیش‌نمایش پوشه‌ای باز نمی‌کند.",
                     L"Open the folder after saving cleaned or converted files. Previews keep it closed.");
    note("stripCover", L"خود تصویر باقی می‌ماند. اطلاعات همراهش مثل نام دوربین پاک می‌شود.",
                       L"Retained covers keep their picture while details such as the camera name are removed.");
    note("scope", L"برای همهٔ فیلدها ستاره و برای یک فیلد نامش را بنویسید. مثلاً lyrics برای متن آهنگ.",
                  L"Use * for every field, or a field name such as lyrics for song text.");
    note("smartCommon", L"فقط سطرهای مشکوکی بررسی می‌شوند که در چند فایل تکرار شده‌اند.",
                        L"Only suspicious lines repeated across different files are considered.");
    note("strict", L"اگر نکته‌ای نیاز به بررسی داشته باشد، خروجی آن فایل ساخته نمی‌شود.",
                   L"Withhold a file if the final inspection raises a warning.");
    note("videoSEI", L"ممکن است اطلاعات رنگ HDR یا بعضی زیرنویس‌های داخل تصویر را از دست بدهید.",
                     L"This can discard HDR color information or closed captions.");
    note("sideMode", L"فایل همراه مثل LRC می‌تواند متن آهنگ را جدا از خود آهنگ نگه دارد.",
                     L"A sidecar such as LRC can store lyrics separately from the audio file.");
    note("depth", L"عدد ۱ فقط آرشیو اصلی را باز می‌کند. عدد ۲ آرشیو داخل آن را هم می‌خواند.",
                  L"1 opens only the outer archive. 2 also reads an archive inside it.");
    note("replaygain_track_gain", L"پخش‌کننده‌های سازگار با این مقدار، بلندی صدای آهنگ را هنگام پخش تنظیم می‌کنند.",
                                  L"Compatible players use this value to adjust playback volume.");
    tour.stops.clear();
    const bool bulkTags = any_of(fields.begin(), fields.end(), [](const Field &f) { return f.key == "intent"; });
    bool demonstratedSelection = false;
    for (int i = 0; i < int(fields.size()); ++i) {
        auto &f = fields[i];
        if (f.type == 4 || f.type == 5)
            continue;
        auto n = notes.find(f.key);
        if (n != notes.end())
            f.explanation = n->second;
        if (!tips.count(f.key))
            tips[f.key] = hint(f);
        if (tips[f.key].empty())
            tips[f.key] = f.explanation;
        // A page can have dozens of tag switches. Demonstrate selection once per page.
        if (bulkTags && f.type == 1) {
            if (demonstratedSelection)
                continue;
            demonstratedSelection = true;
        }
        if (!tips[f.key].empty()) {
            f.guideIndex = int(tour.stops.size());
            tour.stops.push_back(i);
        }
    }
}

inline Field *Form::currentStep() {
    return tour.active() ? &fields[tour.stops[tour.cursor]] : nullptr;
}

inline int Form::stepIndex(const string &key) const {
    for (int i = 0; i < int(tour.stops.size()); ++i)
        if (fields[tour.stops[i]].key == key)
            return i;
    return 0;
}

inline w Form::tourText() {
    auto target = currentStep();
    if (!target)
        return {};
    if (target->key == "threads" && economy)
        return T(L"حالت کم‌مصرف روشن است. الان هر بار فقط یک فایل پردازش می‌شود. برای تغییر تعداد، ابتدا حالت کم‌مصرف را خاموش کنید.",
                 L"Economy mode is on. Files are processed one by one. Turn economy mode off to change the number.");
    if (target->type == 1 && tips.count("intent"))
        return T(L"این تگ و هر تگ دیگری را که باید همان رفتار را داشته باشد علامت بزنید. عدد داخل پرانتز تعداد فایل‌هایی است که این تگ را دارند.",
                 L"Check this tag and any others that should follow the same rule. The count in parentheses shows how many files have this tag.");
    return tips.at(target->key);
}

inline void Form::showStep(int cursor) {
    if (tour.stops.empty())
        return;
    if (cursor >= int(tour.stops.size())) {
        leaveTour();
        return;
    }
    if (!tour.active()) {
        tour.savedOffset = offset;
        tour.oldFocus = GetFocus();
        if (tipsWindow)
            SendMessageW(tipsWindow, TTM_ACTIVATE, FALSE, 0);
        // Editing and commit buttons stay unavailable throughout the walkthrough.
        EnableWindow(body, FALSE);
        for (HWND h : {ok, other, cancel, backNav, extra, tour.launch})
            if (h) ShowWindow(h, SW_HIDE);
    }
    tour.previousCount = tour.cursor + 1;
    tour.cursor = max(0, cursor);
    if (guideMotionAllowed() && tour.previousCount != tour.cursor + 1 && SetTimer(hw, guideTimer, 20, nullptr))
        tour.started = GetTickCount64();
    else
        tour.started = 0;
    bool last = tour.cursor + 1 == int(tour.stops.size());
    SetWindowTextW(tour.next, (last ? T(L"پایان", L"Finish") : T(L"بعدی", L"Next")).c_str());
    EnableWindow(tour.back, tour.cursor > 0);
    layout();
    for (HWND h : {tour.next, tour.tryField, tour.back, tour.dismiss})
        ShowWindow(h, SW_SHOWNOACTIVATE);
    SetFocus(tour.next);
}

inline void Form::leaveTour(bool focusTarget) {
    if (!tour.active())
        return;
    auto step = currentStep();
    tour.cursor = -1;
    KillTimer(hw, guideTimer);
    tour.started = 0;
    for (HWND h : {tour.next, tour.tryField, tour.back, tour.dismiss})
        ShowWindow(h, SW_HIDE);
    EnableWindow(body, TRUE);
    if (tipsWindow)
        SendMessageW(tipsWindow, TTM_ACTIVATE, hintsEnabled, 0);
    offset = focusTarget ? step->y : tour.savedOffset;
    layout();
    for (HWND h : {ok, other, cancel, backNav, extra, tour.launch})
        if (h) ShowWindow(h, SW_SHOWNOACTIVATE);
    HWND nextFocus = focusTarget ? step->box : tour.oldFocus;
    SetFocus(nextFocus && IsWindowVisible(nextFocus) ? nextFocus : tour.launch);
}

inline bool Form::guideCommand(int id) {
    if (!tour.active()) {
        if (id != 12 || tour.stops.empty())
            return false;
        showStep(0);
    } else if (id == 15)
        leaveTour(true);
    else if (id == 13)
        showStep(tour.cursor - 1);
    else if (id == 14)
        showStep(tour.cursor + 1);
    else if (id == IDCANCEL || id == 12 || id == 18)
        leaveTour();
    return true;
}

// Tag editors pair m<key> mode controls with <key> text fields immediately below.
// Sync on both user input and programmatic selection. Keep a read-only value selectable.
inline void Form::syncDependencies() {
    auto setLock = [&](Field &f, bool locked) {
        if (f.locked == locked)
            return;
        f.locked = locked;
        SendMessageW(f.box, EM_SETREADONLY, locked, 0);
        InvalidateRect(f.box, nullptr, FALSE);
        InvalidateRect(body, nullptr, FALSE);
    };
    Field *low = nullptr, *threads = nullptr;
    for (size_t i = 0; i < fields.size(); ++i) {
        auto &f = fields[i];
        if (f.key == "low" && f.type == 1)
            low = &f;
        if (f.key == "threads" && f.type == 0)
            threads = &f;
        if (i == 0 || f.type != 0 || !f.box)
            continue;
        auto &control = fields[i - 1];
        if (control.type == 2 && f.key.rfind("new", 0) == 0 && control.key == "action" + f.key.substr(3))
            setLock(f, SendMessageW(control.box, CB_GETCURSEL, 0, 0) != 3);
        if (control.type == 2 && control.key == "m" + f.key && control.choices.size() >= 3 &&
            control.choices[2] == T(L"جایگزینی", L"Replace"))
            setLock(f, SendMessageW(control.box, CB_GETCURSEL, 0, 0) != 2);
    }
    if (low && threads) {
        bool on = GetWindowLongPtrW(low->box, GWLP_USERDATA) != 0;
        if (economy == on)
            return;
        economy = on;
        if (on)
            normalThreads = editorValue(threads->box);
        SetWindowTextW(threads->box, on ? L"1" : normalThreads.c_str());
        setLock(*threads, on);
    }
}
