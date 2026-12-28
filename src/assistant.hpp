// Navigation is limited to panels. No model choice can save, run or launch a command.
struct SuggestedPanel { string key; int id; w label; };
static vector<SuggestedPanel> assistantGuide(){
    return {
        {"metadata",Metadata,T(L"حذف عمیق یا انتخاب تگ‌ها",L"Deep clean or select tags")},
        {"tags",Fields,T(L"ویرایش تگ‌ها",L"Edit tags")},
        {"artwork",Cover,T(L"مدیریت کاور",L"Manage artwork")},
        {"batch",BatchText,T(L"برش گروهی لیریک",L"Trim lyrics")},
        {"filters",Filters,T(L"حذف لینک و تنظیم امضا",L"Links & signature")},
        {"report",Inspector,T(L"بررسی نتیجه و پیام‌ها",L"Inspect results")},
        {"conversion",ConvertMedia,T(L"تبدیل و فشرده‌سازی",L"Convert or compress")},
        {"codecs",CodecManager,T(L"مدیریت کدک‌ها و افزونه‌ها",L"Codecs and extensions")},
        {"archives",Archives,T(L"تنظیمات ZIP",L"ZIP options")},
        {"settings",OpenSettings,T(L"تنظیمات عمومی",L"Preferences")},
        {"tour",Tutorial,T(L"آموزش گام‌به‌گام",L"Interactive tour")}
    };
}
static J assistantSnapshot;
static J currentRules(){
    return J::array({cfg,profiles,overrides,chosen()});
}
static void dispatchDeferred();
static w proposedEdits(const J &patch){
    w summary;
    auto add=[&](w name,w value){summary+=name+L"   ←   "+value+L"\r\n";};
    if(patch.contains("fields")) {
        for(const auto &field:patch.at("fields").items()) add(tagCaption(field.key()),str(field.value()).substr(1));
    }
    for(const auto &field:patch.items()){
        if(field.key()=="fields") continue;
        w name=wide(field.key());
        if(fa) {
            static const map<string,w> captions{
                {"trimFirst",L"تعداد خط از ابتدا"},{"trimLast",L"تعداد خط از انتها"},
                {"sites",L"حذف لینک‌ها"},{"handles",L"حذف آیدی‌ها"},{"emails",L"حذف ایمیل‌ها"},
                {"smartAds",L"حذف تبلیغات"},{"smartCommon",L"تبلیغات تکراری"},
                {"lyricsFind",L"جستجو در متن"},{"lyricsReplace",L"جایگزین"}
            };
            if(captions.count(field.key())) name=captions.at(field.key());
        }
        const auto &v=field.value();
        add(name,v.is_boolean() ? (v.get<bool>()?T(L"روشن",L"On"):T(L"خاموش",L"Off")) : str(v));
    }
    return summary;
}
static void aiReply(const J &message) {
    const auto patch=message.value("patch",J::object());
    const string route=message.value("action",""),preset=message.value("preset","");
    int next=0;
    w caption;
    for(auto &r:assistantGuide()) if(r.key==route) {next=r.id;caption=r.label;}
    const bool unchanged=assistantTargets==textTargets() && assistantSnapshot==currentRules();
    assistantSnapshot=nullptr;
    const bool canApply=!patch.empty() && !assistantTargets.empty() && unchanged;
    Form f(T(L"پیشنهاد دستیار",L"Assistant suggestion"),
           T(L"تعداد ورودی‌های متنی و صوتی فعلی  ",L"Eligible inputs now  ")+to_wstring(textTargets().size()));
    f.data["answer"]=message.value("advice","");
    f.edit("answer",T(L"توضیحات",L"Advice"),172,7);
    if(!patch.empty()) {
        f.data["proposal"]=utf(proposedEdits(patch));
        f.edit("proposal",T(L"تغییرات پیشنهادی",L"Proposed rules"),157,7);
        if(!canApply) f.help(T(L"ورودی مناسب ندارید یا تنظیمات و انتخاب تغییر کرده‌اند. پیشنهاد فقط برای مطالعه است.",L"No eligible files or selection/settings changed. Read-only suggestion."),58);
    }
    f.okText=T(L"بستن",L"Close");
    if(canApply) f.second=T(L"اعمال و پیش‌نمایش",L"Apply and preview");
    else if(next && unchanged) {
        if(!preset.empty()) caption+=L"   ·   "+wide(preset);
        f.help(T(L"مسیر پیشنهادی   ",L"Suggested panel   ")+caption,52);
        f.second=T(L"باز کردن بخش",L"Open panel");
    }
    if(f.run(735) && f.result==11){
        if(canApply && assistantTargets==textTargets()){
            bool repeated=patch.contains("fields") && assistantTargets.size()>1;
            w message=repeated?T(L"مقادیر پیشنهادی تگ‌ها برای همهٔ فایل‌های هدف یکسان می‌شود. ادامه می‌دهید؟  ",L"These tag values will be shared by every target. Continue?  "):
                T(L"قواعد برای این تعداد ورودی تنظیم و پیش‌نمایش گرفته شود؟  ",L"Apply and preview rules on this many inputs?  ");
            if(ask(message+to_wstring(assistantTargets.size())) && patchRows(assistantTargets,patch)) queuedAction=Preview;
        } else if(next==ConvertMedia && !preset.empty()) deferredPreset=preset;
        else if(next) queuedAction=next;
        dispatchDeferred();
    }
    assistantTargets.clear();
}
static void localGuide(const w &text){
    auto routes=assistantGuide();
    vector<w> labels;
    for(auto &r:routes) labels.push_back(r.label);
    Form f(T(L"دستیار محلی",L"Offline assistant"),
           T(L"این بخش بدون اینترنت و بدون کلید کار می‌کند.",L"Works without a network or key."));
    f.data["message"]=utf(text);
    f.edit("message",T(L"درخواست کوتاه",L"Short request"),90);
    f.help(T(L"مثال  «دو خط آخر را حذف کن» یا «حذف لینک و آیدی». برای درخواست‌های دیگر از فهرست زیر استفاده کنید. اینجا هیچ فایلی ذخیره نمی‌شود.",L"Try “remove last 2 lines” or “remove links and handles”. You can also choose a panel. No files are saved here."),78);
    f.combo("route",T(L"بخش پیشنهادی شما",L"Choose a panel"),labels);
    f.okText=T(L"پیشنهاد محلی",L"Local suggestion");
    f.second=T(L"باز کردن بخش",L"Open panel");
    if(!f.run(690)) return;
    if(f.result==11) {act(routes.at(f.data.value("route",0)).id);return;}
    assistantSnapshot=currentRules();
    call({{"op","assist"},{"local",true},{"message",f.data["message"]},{"fa",fa},{"cfg",J::object()}});
}
static w selectionStats(){
    map<w,int> types;
    for(int i:chosen()) ++types[items.at(i).type];
    w detail;
    for(auto &entry:types)
        if(entry.first==L"text"||entry.first==L"image"||entry.first==L"video"||entry.first==L"music")
            detail+=entry.first+L"="+to_wstring(entry.second)+L"  ";
    return detail;
}
