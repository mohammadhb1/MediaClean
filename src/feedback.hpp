// UI strings and concise status details. Keep the original audit data in the JSON inspector.
static string policyName(const string &kind) {
    string key = settings.value(kind, "");
    return !key.empty() && profiles.contains(key) ? key : active;
}
static const J &policy(const string &kind) {
    auto k = policyName(kind);
    return k == active ? cfg : profiles.at(k);
}
static w profileName(const string &k) { return k == "Default" ? T(L"پیش‌فرض", L"Default") : wide(k); }
static w why(w text) {
    if (text.empty()) return {};
    if (text.rfind(L"MPEG:Encoder • LAME",0)==0)
        return T(L"LAME نام کدگذار صدای اصلی است. این شناسه از قبل وجود داشته و صدا تغییر نکرده است. کاری لازم نیست.",
                 L"LAME identifies the original audio encoder. The existing header and sound are unchanged. No action needed.");
    if(text.rfind(L"Copied with all metadata",0)==0)
        return T(L"تمام اطلاعات فایل، از جمله اطلاعات خصوصی احتمالی، طبق انتخاب شما حفظ شد.",L"All metadata retained as requested, including any private fields.");
    if (!fa) return text;
    static const pair<const wchar_t*, const wchar_t*> reasons[] = {
        {L"Author's URL is unavailable", L"این فرمت تگ نشانی هنرمند ویندوز را ندارد. برای ثبت لینک، تیک نشانی کانال را بزنید."},
        {L"Select a signature destination", L"حداقل یکی از نشانی کانال، نشانی هنرمند یا لیریک را برای امضا انتخاب کنید."},
        {L"Password required", L"برای مشاهدهٔ خروجی ZIP، رمز همان بسته را وارد کنید."},
        {L"Deep", L"پاک‌سازی عمیق به‌طور کامل تأیید نشد. جزئیات را ببینید."},
        {L"audio identical", L"مقایسهٔ فریم‌ها یا بسته‌های صدا موفق بود. صدا تغییر نکرده است."},
        {L"pixels identical", L"پیکسل‌ها و زمان‌بندی تصویر یکسان‌اند."},
        {L"audio/video packets identical", L"بسته‌های صدا و تصویر با ورودی یکسان‌اند."},
        {L"encoder SEI removed", L"اطلاعات کدگذار حذف شد و دادهٔ تصویر تأیید شد."},
        {L"Possible link or handle", L"در متن خروجی هنوز یک نشانی یا آیدی مشکوک دیده می‌شود."},
        {L"Possible promotional text", L"بخشی از متن ممکن است تبلیغ باشد. پیش‌نمایش را ببینید."},
        {L"Lyric trim skipped", L"برای جلوگیری از پاک شدن کل متن، کوتاه‌سازی این لیریک انجام نشد."},
        {L"Unrecognized ID3", L"ورودی تگ ناشناخته داشت. تگ‌های خروجی را مقایسه کنید."},
        {L"ID3 / APE conflict", L"دو نسخهٔ متفاوت از یک تگ در ورودی پیدا شد."},
        {L"Embedded cover profile", L"کاور دارای پروفایل رنگ یا اطلاعات قابل بررسی است."},
        {L"Cover metadata preserved", L"پاک‌سازی اطلاعات داخلی کاور خاموش است."},
        {L"Artwork:", L"فرادادهٔ داخل کاور را بررسی کنید."},
        {L"Check tag:", L"مقدار نوشته‌شدهٔ یک تگ تأیید نشد."},
        {L"Additional audio tag:", L"یک تگ اضافه در خروجی صوتی باقی مانده است."},
        {L"Unrecognized audio after ID3 padding", L"پس از فاصلهٔ ابتدای فایل، شروع معتبر صدا پیدا نشد. برای حفظ صدا خروجی ساخته نشد."},
        {L"Invalid ID3", L"اندازه یا ساختار تگ ID3 معتبر نیست. برای جلوگیری از قطع صدا، نسخهٔ سالم فایل را بررسی کنید."},
        {L"Invalid APE", L"ابتدا و انتهای تگ APE سازگار نیست. مرز صدا با اطمینان پیدا نشد."},
        {L"Invalid Lyrics3", L"ساختار تگ لیریک انتهای فایل ناقص است. فایل اصلی تغییر نکرد."},
        {L"Missing audio", L"فریم صوتی کامل در فایل پیدا نشد. کامل بودن فایل را بررسی کنید."},
        {L"Inconsistent audio frames", L"مشخصات فریم‌های آغاز صدا با هم سازگار نیست. برای حفظ صدا خروجی ساخته نشد."},
        {L"Unrecognized audio frame or trailer", L"مرز صدای فایل و اطلاعات اضافی مشخص نشد. فایل اصلی دست‌نخورده ماند."},
        {L"Incomplete audio frame", L"یک فریم صوتی ناقص است. کامل بودن فایل ورودی را بررسی کنید. فایل اصلی تغییر نکرد."},
        {L"Ambiguous data between frames", L"بین فریم‌های صدا دادهٔ ناشناخته وجود دارد. برای جلوگیری از قطع صدا خروجی ساخته نشد."},
        {L"Audio mismatch", L"صدا با ورودی یکسان نیست. خروجی متوقف شد."},
        {L"Original artwork", L"کاور اصلی به‌درستی خوانده نشد. فایل ورودی حفظ شد."},
        {L"Cannot safely preserve all artwork", L"حفظ تمام کاورها تأیید نشد. خروجی متوقف شد."},
        {L"Keep artwork", L"حفظ کاور تأیید نشد. خروجی متوقف شد."},
        {L"Artwork count changed", L"تعداد کاورها تغییر کرده است. خروجی متوقف شد."},
        {L"Metadata round-trip failed", L"مقدار تگ پس از بازخوانی تأیید نشد."},
        {L"Ambiguous metadata copies", L"مقادیر متناقض برای یک تگ یافت شد."},
        {L"PNG HDR/color signaling changed", L"اطلاعات رنگ یا HDR تغییر کرده است. خروجی متوقف شد."},
        {L"Artwork mismatch", L"کاور نوشته‌شده تأیید نشد. خروجی متوقف شد."},
        {L"Original cover not readable", L"کاور ورودی خوانده نشد. خروجی بدون کاور ساخته نشد."},
        {L"Insufficient", L"فضای ذخیره‌سازی کافی نیست. مقصد دیگری انتخاب کنید."},
        {L"Review required", L"حالت سخت‌گیرانه انتشار خروجی مشکوک را متوقف کرد."},
        {L"Tag round-trip failed", L"برچسب پس از بازخوانی با مقدار مورد انتظار یکسان نبود."},
        {L"Residual personal metadata", L"اطلاعات خصوصی در خروجی باقی مانده بود. خروجی رد شد."},
        {L"ZIP not published", L"بستهٔ ناقص منتشر نشد. خطاهای صف را بررسی کنید."},
        {L"Video re-encoded", L"ویدئو بازکدگذاری شد. رنگ، کیفیت و زیرنویس را بررسی کنید."},
        {L"Embedded video encoder", L"اطلاعات کدگذار در ویدئو باقی مانده است."},
        {L"Attachments or chapters", L"حفظ پیوست یا فصل‌بندی فعال است. اطلاعات داخل آن‌ها را بررسی کنید."},
        {L"SEI filter requested", L"فیلتر SEI ممکن است روی HDR یا زیرنویس اثر بگذارد."},
        {L"Image has been re-encoded", L"بازسازی تصویر پیکسل‌ها را تغییر داده است."}
    };
    for (auto &r : reasons)
        if (text.rfind(r.first, 0) == 0) return r.second;
    return text;
}
static w musicResult(const J &r) {
    if (!r.contains("inputCoverCount")) return {};
    auto in = r.value("inputCoverCount",0), out = r.value("outputCoverCount",0);
    w line = T(L"کاور ",L"Cover ") + to_wstring(in) + L" → " + to_wstring(out);
    if (r.value("urlSet",false)) line += T(L"   •   لینک تگ ✓", L"   •   URL ✓");
    if (r.value("authorUrlSet",false)) line += T(L"   •   نشانی هنرمند ✓", L"   •   Artist URL ✓");
    if (!r.value("urlSet",false) && !r.value("authorUrlSet",false) && !r.value("footerSet",false)) line += T(L"   •   بدون امضا", L"   •   No signature");
    if (r.value("footerSet",false)) line += T(L"   •   امضای لیریک ✓",L"   •   Lyrics footer ✓");
    else if (r.value("urlSet",false) || r.value("authorUrlSet",false)) line += T(L"   •   بدون امضای لیریک", L"   •   No footer");
    return line;
}
static w resultSummary(const J &r) {
    auto s = val(r,"status"), note = val(r,"note");
    if (s == L"error" || s == L"cancelled") return why(note);
    if (s == L"review" && r.value("limitedAudit",false))
        return T(L"بررسی محدود با ",L"Limited check by ")+val(r,"auditBackend")+L"  •  F3";
    if (s == L"review") {
        if (!note.empty() && why(note)!=note) return why(note);
        auto keys = r.value("reviewKeys", J::array());
        if (keys.is_array() && !keys.empty()) return T(L"بررسی تگ خروجی  ",L"Check output tag  ") + str(keys[0]);
        if (!note.empty()) return note;
        return T(L"برای علت، روی وضعیت بزنید.",L"Click status for details.");
    }
    w result = musicResult(r);
    if(s==L"preview" && !note.empty()) return why(note);
    if(s==L"verified" && result.empty() && r.contains("technicalNotes") && !r.at("technicalNotes").empty())
        return why(str(r.at("technicalNotes")[0]));
    if (s == L"preview" && !result.empty()) result = T(L"برآورد    ",L"Estimate    ") + result;
    return result.empty() ? why(val(r,"quality",note)) : result;
}
static string rowPolicy(const string &kind,int id) {
    auto mode=policy(kind).value("metadataMode","custom");
    string key=to_string(id);
    return id && overrides.contains(key) ? overrides.at(key).value("metadataMode",mode) : mode;
}
static w modeLabel(const string &mode) {
    if(mode=="keep") return T(L"حفظ همه",L"Keep all");
    if(mode=="remove") return T(L"حذف همه",L"Remove all");
    if(mode=="balanced") return T(L"متعادل",L"Balanced");
    if(mode=="deep") return T(L"پاک‌سازی عمیق",L"Deep clean");
    return T(L"سفارشی",L"Custom");
}
static w signedPolicy(const string &kind, int id=0) {
    auto &p = policy(kind);
    w t = profileName(policyName(kind));
    auto mode=rowPolicy(kind,id);
    if(mode!="custom") return t+L"   ·   "+modeLabel(mode);
    bool enabled=p.value("signature",false);
    if (id && overrides.contains(to_string(id))) enabled=overrides.at(to_string(id)).value("signature",enabled);
    if (kind=="music") t += enabled ? T(L"   ·   امضا روشن", L"   ·   Signature on") :
                                                      T(L"   ·   امضا خاموش", L"   ·   Signature off");
    return t;
}
