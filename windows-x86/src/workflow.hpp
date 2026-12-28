// Explicit, per-selection actions. Nothing writes media until Clean is pressed.
static bool patchRows(const vector<int> &ids, const J &patch) {
    if(ids.empty() || !enableCustom(ids)) return false;
    for(int i:ids) {
        updateRow(i,patch);
        if(items.at(i).type==L"text") overrides[to_string(i)]["side"]="clean";
    }
    repaint();
    return true;
}
static vector<int> textTargets() {
    vector<int> ids;
    for (auto i:chosen()) {
        const auto &it=items.at(i);
        if (it.type==L"music" || it.ext==L"TXT" || it.ext==L"LRC" ||
            it.ext==L"MP4" || it.ext==L"MOV" || it.ext==L"M4V") ids.push_back(i);
    }
    return ids;
}
static void batchText() {
    auto ids=textTargets();
    if (ids.empty()) {
        if(items.empty()) filters();
        else toast(T(L"آهنگ یا فایل LRC یا TXT انتخاب کنید.",L"Select songs, LRC or TXT files."));
        return;
    }
    Form f(T(L"ویرایش گروهی لیریک", L"Batch lyrics"),
           to_wstring(ids.size()) + T(L" ورودی  •  فقط گزینه‌های تغییرکرده اعمال می‌شوند.", L" inputs  •  Only specified rules are applied."));
    f.group(T(L"برش از متن اصلی", L"Trim original lyrics"));
    f.help(T(L"تعداد سطرهای غیرخالی را وارد کنید. خالی یعنی بدون تغییر و صفر یعنی لغو برش. اگر برش کل متن را حذف کند، اجرا نمی‌شود.",
             L"Count nonempty lines. Leave blank to keep a rule, use 0 to reset. Trims that would clear the entire text are skipped."),64);
    f.edit("trimFirst",T(L"حذف از ابتدا",L"Remove first lines"));
    f.edit("trimLast",T(L"حذف از انتها",L"Remove last lines"));
    f.group(T(L"پاک‌سازی پس از برش",L"After trimming"));
    vector<w> modes{T(L"بدون تغییر",L"Unchanged"),T(L"روشن",L"On"),T(L"خاموش",L"Off")};
    f.combo("sites",T(L"حذف نشانی و دامنه",L"Remove links and domains"),modes);
    f.combo("handles",T(L"حذف آیدی",L"Remove handles"),modes);
    f.combo("emails",T(L"حذف ایمیل",L"Remove email"),modes);
    f.combo("smartAds",T(L"سطرهای تبلیغاتی",L"Promotional lines"),modes);
    f.combo("smartCommon",T(L"تبلیغات مشترک",L"Repeated promotions"),modes);
    f.combo("removeBlank",T(L"حذف سطرهای خالی",L"Remove blank lines"),modes);
    f.combo("signature",T(L"امضای دلخواه",L"Custom signature"),modes);
    f.edit("lyricsFind",T(L"جستجو در متن",L"Find in lyrics"));
    f.edit("lyricsReplace",T(L"جایگزین",L"Replace with"));
    f.help(T(L"فایل‌های متنی انتخابی در حالت پاک‌سازی قرار می‌گیرند. ابتدا سطرها، سپس فیلترها و در پایان امضا روی لیریک معمولی موجود اعمال می‌شود. زمان‌ها حفظ می‌شوند.",
             L"Selected sidecars will be filtered. Order is trim, filter, then sign existing plain lyrics only. Timestamps are protected."),72);
    f.okText=T(L"اعمال و پیش‌نمایش",L"Apply & preview");
    f.second=T(L"فقط اعمال در صف",L"Apply to queue");
    if(!f.run(720)) return;
    J patch=J::object();
    for(auto k:{"trimFirst","trimLast"}) {
        w v=val(f.data,k);
        if(v.empty()) continue;
        for(auto &c:v) {
            if(c>=0x6f0 && c<=0x6f9) c=L'0'+(c-0x6f0);
            if(c>=0x660 && c<=0x669) c=L'0'+(c-0x660);
        }
        if(v.find_first_not_of(L"0123456789")!=w::npos || v.size()>5 || stoi(v)>10000) {
            errorbox(T(L"تعداد خط از صفر تا ۱۰۰۰۰ است.",L"Use 0 to 10000 lines.")); return;
        }
        patch[k]=stoi(v);
    }
    for (auto k:{"sites","handles","emails","smartAds","smartCommon","removeBlank","signature"})
        if(f.data[k]!=0) patch[k]=(f.data[k]==1);
    if(patch.value("signature",false)) {
        for(auto k:{"sites","handles"}) if(!patch.contains(k)) patch[k]=true;
    }
    if(!val(f.data,"lyricsFind").empty()) {
        patch["lyricsFind"]=f.data["lyricsFind"];
        patch["lyricsReplace"]=f.data["lyricsReplace"];
    }
    if (patch.empty()) return;
    if(!patchRows(ids,patch)) return;
    if(f.result==11) toast(T(L"قواعد روی ردیف‌های هدف تنظیم شد.", L"Rules applied to target rows."));
    else batch("dry");
}
static void guide() {
    int i=0;
    vector<pair<w,w>> pages={
        {T(L"ورود و انتخاب",L"Import and select"),T(
        L"با دکمهٔ + یا کشیدن فایل، پوشه یا ZIP شروع کنید. برای مجموعهٔ چندقسمتی، قسمت اول را وارد کنید.\n\nCtrl برای انتخاب چند ردیف و Shift برای انتخاب یک بازه است. هیچ انتخابی یعنی همهٔ ردیف‌های قابل مشاهده پردازش می‌شوند. Esc انتخاب و فیلتر صف را پاک می‌کند.",
        L"Use + or drop media, folders and ZIP files onto the queue. For split archives choose the first volume.\n\nCtrl adds rows, Shift selects a range. With no selection all visible rows are processed. Esc resets the selection and filters.")},
        {T(L"پروفایل و امضای دلخواه",L"Profiles and Signature"),T(
        L"پروفایل، مجموعه‌ای از قواعد ذخیره‌شده است. می‌توانید برای هر نوع رسانه پروفایل جدا داشته باشید. نام پروفایل موسیقی زیر نام آهنگ دیده می‌شود.\n\nبرای شخصی‌سازی امضای دلخواه به فیلترها بروید. متن، لینک یا هر دو را وارد کنید. فقط لینک در تگ نشانی ذخیره می‌شود. امضا یک بار پس از یک خط خالی به لیریک معمولی موجود اضافه می‌شود. لیریک زمان‌دار امضا نمی‌شود. برای استفادهٔ دوباره، تنظیمات را در پروفایل ذخیره کنید.",
        L"A profile is a saved group of rules. Per-type profiles take priority. The music profile appears in the queue.\n\nCustomize Signature in Filters. Enter text, a link, or both. Only the link goes into the URL tag. The footer appears once after a blank line in existing untimed lyrics. Save your settings in the profile to reuse them.")},
        {T(L"برش و ویرایش گروهی",L"Bulk edits"),T(
        L"برای حذف دو خط پایانی صد آهنگ، پوشه یا ZIP را اضافه کنید. در «ویرایش گروهی» مقدار «حذف از انتها» را ۲ بگذارید. حذف لینک و آیدی را روشن کنید و «اعمال و پیش‌نمایش» را بزنید.\n\nسطرهای غیرخالی هر آهنگ جداگانه شمرده می‌شوند. پیش‌نمایش را برای متن‌های کوتاه بررسی کنید. در F2 گزینهٔ «بدون تغییر» ویرایش قبلی هر آهنگ را حفظ می‌کند.",
        L"To trim 100 songs, import a folder or ZIP. In Batch lyrics set Remove last lines to 2, enable links and handles, then Apply & preview.\n\nEach song is handled independently. Inspect short lyrics before cleaning. In F2 use Unchanged to preserve earlier per-track edits.")},
        {T(L"کاور و صحت خروجی",L"Artwork and verification"),T(
        L"«حفظ» کاور، تصاویر خواندنی را نگه می‌دارد. پاک‌سازی داخلی کاور ممکن است اندازهٔ عکس را عوض کند. پس از اجرا تعداد کاورها را در F3 ببینید. روی تصویر کلیک کنید تا کاور خروجی مستقل را هم ببینید.\n\nنماد اطلاعات کنار تأیید، جزئیاتی مانند نام رمزگذار LAME را نشان می‌دهد. برای توضیح F3 را بزنید. «نیاز به توجه» یعنی خروجی به بازبینی نیاز دارد. حالت سخت‌گیرانه از تحویل این موارد جلوگیری می‌کند.",
        L"Keep retains readable artwork. Cleaning embedded image metadata may change image size. F3 shows counts. Click the image to inspect a standalone output.\n\nThe info icon next to Verified explains technical details such as LAME in F3. Review means a finding merits inspection. Strict mode blocks reviewed outputs.")},
        {T(L"ذخیره و حریم خصوصی",L"Save and privacy"),T(
        L"Ctrl+D پیش‌نمایش می‌گیرد و Ctrl+Enter خروجی جداگانه می‌سازد. دکمهٔ «پوشهٔ خروجی» نتیجه را در ویندوز نشان می‌دهد. برای باز کردن خودکار آن به تنظیمات بروید.\n\nپردازش روی دستگاه انجام می‌شود. دستیار API فقط متن قابل مشاهده‌ای را که تأیید می‌کنید ارسال می‌کند. کلید ذخیره نمی‌شود. برای مرور دوباره از دکمهٔ آموزش استفاده کنید.",
        L"Ctrl+D previews, Ctrl+Enter writes separate copies. Open output reveals the result. Enable automatic opening in Preferences.\n\nCleaning runs locally. The optional API assistant sends only the visible text you confirm. Its key is not saved. Open Guide to revisit these steps.")}
    };
    while(i>=0 && i<int(pages.size())) {
        Form f(pages[i].first,T(L"آموزش MediaClean    ",L"MediaClean guide    ")+to_wstring(i+1)+L" / 5");
        f.guideStep=i;
        f.help(pages[i].second,255);
        f.okText=i==4 ? T(L"پایان",L"Finish") : T(L"بعدی",L"Next");
        if(i) f.second=T(L"مرحلهٔ قبل",L"Back");
        if(!f.run(680,525)) break;
        i+=f.result==11 ? -1 : 1;
    }
    settings["seenGuide21"]=true;
    settings["seenGuide24"]=true;
    savePrefs();
}
#include "assistant.hpp"
static void aiPanel() {
    assistantTargets=textTargets();
    J draft=J::object();
    for (;;) {
        Form f(T(L"دستیار متنی اختیاری",L"Optional text assistant"),
               T(L"درخواست فقط پس از تأیید شما ارسال می‌شود.",L"A separate confirmation is required before sending."));
        f.help(T(L"سرویس سازگار با Chat Completions را وارد کنید. هزینه به حساب سرویس شما تعلق می‌گیرد. کلید فقط برای همین درخواست استفاده می‌شود. فایل، مسیر و متن آهنگ خودکار ارسال نمی‌شود.",
                 L"Use a compatible Chat Completions provider. Your provider may charge for usage. The key is used once. No automatic attachment of media, paths or lyrics."),72);
        f.data["endpoint"]=serviceUrl; f.data["model"]=modelName;
        f.edit("endpoint",T(L"نشانی کامل HTTPS",L"Full HTTPS URL"));
        f.tip("endpoint",L"https://…/v1/chat/completions");
        f.edit("model",T(L"نام مدل",L"Model"));
        f.edit("secret",T(L"کلید API برای این درخواست",L"One-time API key"),34,3);
        f.help(T(L"مثال  «دو خط آخر لیریک‌ها و آیدی‌ها را حذف کن». برای بررسی تبلیغات، اصلاح تگ یا توضیح هشدار فقط متن مورد نظر را در کادر قرار دهید.",
                 L"Example  “Remove the last two lines and all handles.” To check ads, tags or warnings, paste only the text you want to share."),63);
        f.edit("message",T(L"دستور و متن ارسالی",L"Instruction and text to send"),168);
        f.okText=T(L"مرور درخواست", L"Review request");
        const w stats=selectionStats();
        if(!stats.empty()) f.check("context",T(L"پیوست تعداد فایل‌ها بر حسب نوع",L"Include counts by media type"));
        if (!draft.empty()) f.data=std::move(draft);
        f.extraText=T(L"اتصال AI خودم",L"Connect my AI");
        f.second=T(L"دستیار محلی",L"Offline assistant");
        if(!f.run(720)) return;
        if(f.result==15) {act(Bridge);return;}
        if(f.result==11) {localGuide(val(f.data,"message"));return;}
        serviceUrl=f.data.value("endpoint","");
        modelName=f.data.value("model","");
        if(serviceUrl.rfind("https://",0)!=0 || modelName.empty() || val(f.data,"secret").empty() || val(f.data,"message").empty()){
            errorbox(T(L"نشانی HTTPS، مدل، کلید و متن لازم است.",L"Enter HTTPS URL, model, API key and text.")); return;
        }
        Form check(T(L"تأیید ارسال به سرویس خارجی",L"Confirm external request"),
                   T(L"درخواست فقط شامل دستور برنامه، مدل و متن زیر است.",L"The request includes the app instruction, model and text below."));
        check.data["url"]=serviceUrl;
        check.edit("url",T(L"مقصد",L"Destination"),58,7);
        check.data["model"]=modelName;
        check.edit("model",T(L"مدل",L"Model"),34,7);
        w body=val(f.data,"message");
        if(f.data.value("context",false)) body+=L"\n\n"+stats;
        check.data["body"]=utf(body);
        check.edit("body",T(L"متن قابل ارسال",L"Text to send"),220,7);
        check.okText=T(L"ارسال یک‌باره",L"Send once");
        check.backButton=true;
        if(!check.run(710)) return;
        if(check.result==13) {draft=std::move(f.data);continue;}
        f.data["message"]=utf(body);
        assistantSnapshot=currentRules();
        f.data["op"]="assist";
        f.data["confirmed"]=true;
        f.data["cfg"]=J::object();
        call(std::move(f.data));
        return;
    }
}
