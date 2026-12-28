// A dialog applies to a snapshot of the queue. No source file is modified here.
static vector<int> catalogIds;
static J pendingCatalog;
static string catalogBase;
static bool resetTagRules=false;
static int queuedAction=0;
static const char* tagNames[][2]={
    {"cover","کاور"},{"title","عنوان"},{"artist","هنرمند"},{"album","آلبوم"},{"composer","آهنگساز"},
    {"year","سال"},{"genre","سبک"},{"lyrics","لیریک معمولی"},{"syncedlyrics","لیریک زمان‌دار"},
    {"albumartist","هنرمند آلبوم"},{"comment","توضیحات"},{"copyright","حق نشر"},{"url","نشانی کانال"},{"woar","نشانی هنرمند در ویندوز"},
    {"publisher","ناشر"},{"lyricist","ترانه‌سرا"},{"tracknumber","شمارهٔ قطعه"},{"discnumber","دیسک"}
};
static w tagCaption(const string &k){
    if(fa) for(auto &item:tagNames) if(k==item[0]) return wide(item[1])+L"  ·  "+wide(k);
    return wide(k);
}
static void previewChanges(const vector<int>&ids) {
    if(ids==chosen() && !ids.empty()) batch("dry");
    else toast(T(L"انتخاب تغییر کرد. برای بازبینی دوباره پیش‌نمایش بگیرید.",L"Selection changed. Preview your selection again."));
}
static void commitTagChoices(const vector<int>&ids,const string &mode,const J &choices,bool reset,bool preview) {
    for(int id:ids) {
        if(!items.count(id)) continue;
        string key=to_string(id);
        const auto &base=policy(utf(items.at(id).type));
        auto old=overrides.value(key,J::object());
        string actual=mode.empty()?rowPolicy(utf(items.at(id).type),id):mode;
        bool switched=!mode.empty() && actual!=rowPolicy(utf(items.at(id).type),id);
        J tags=(reset || switched)?J::object():old.value("tagSelection",base.value("tagSelection",J::object()));
        for(auto it=choices.begin();it!=choices.end();++it) {
            if(it.value()=="inherit") tags.erase(it.key());
            else tags[it.key()]=it.value();
        }
        if(actual=="deep") tags=J::object();
        updateRow(id,{{"metadataMode",actual},{"tagSelection",tags}});
    }
    repaint();
    if(preview) previewChanges(ids);
    else toast(T(L"تنظیم متادیتا در صف اعمال شد. تعداد  ",L"Metadata policy applied to  ")+to_wstring(ids.size()));
}
static void metadataPanel(int draft=-1);
#include "inventory_ui.hpp"
static void chooseTagGroups(const J &catalog){
    if(catalogIds.empty() || catalogIds!=catalogSelection()) {
        toast(T(L"انتخاب تغییر کرده است. دوباره تگ‌ها را بخوانید.",L"Selection changed. Scan tags again."));return;
    }
    if(editingCatalog) {detectedFields(catalog);return;}
    if(catalogBase=="deep") {deepPlan(catalog);return;}
    const bool balanced=catalogBase=="balanced";
    set<string> keys;
    for(const auto &v:catalog.value("keys",J::array())) if(v.is_string()) keys.insert(v.get<string>());
    for(int id:catalogIds){
        const auto &it=items.at(id);
        if(!balanced && it.type==L"music") for(const auto&k:tagNames) keys.insert(k[0]);
        const auto &defaultsForType=policy(utf(it.type));
        J prior=overrides.value(to_string(id),J::object()).value("tagSelection",defaultsForType.value("tagSelection",J::object()));
        if(!balanced) for(auto k=prior.begin();k!=prior.end();++k) keys.insert(k.key());
    }
    if(keys.empty() && !balanced) {detectedFields(catalog);return;}
    const J counts=catalog.value("counts",J::object());
    vector<string> names(keys.begin(),keys.end());
    constexpr int perPage=48;
    int page=0,pages=max(1,(int(names.size())+perPage-1)/perPage);
    J changes=J::object();
    while(true) {
        Form f(balanced?T(L"پاک‌سازی متعادل",L"Balanced clean"):T(L"انتخاب گروهی تگ‌ها",L"Select metadata fields"),
            to_wstring(catalogIds.size())+T(L" ورودی   ·   تگ‌های یافت‌شده و فیلدهای متداول",L" inputs   ·   Detected and common tags"));
        catalogWarnings(f,catalog);
        if(balanced) f.help(T(L"تگ‌های اختیاری، اطلاعات مکان، کاور و لیریک حذف می‌شوند. صدا، تصویر، زیرنویس و رنگ حفظ می‌شوند. برای استثنا، تگ‌های دلخواه را علامت بزنید و «حفظ» را انتخاب کنید.",
                               L"Removes optional tags, location, covers and lyrics. Keeps audio, picture, subtitles and color. Check fields and choose Keep to make exceptions."),79);
        f.help(T(L"چند تگ را علامت بزنید و رفتار مشترک آن‌ها را انتخاب کنید. عدد هر سطر تعداد فایل‌هایی است که آن تگ را دارند. فیلدهای فنی ضروری قابل حذف نیستند.",
                 L"Check several tags and choose one action. Counts show how many files contain the tag. Required media structure is excluded."),68);
        f.combo("intent",T(L"رفتار تگ‌های علامت‌خورده",L"Checked fields"),
                {T(L"حفظ",L"Keep"),T(L"حذف",L"Remove"),T(L"لغو قاعدهٔ اختصاصی",L"Reset exception")});
        vector<w> pagesList;
        for(int i=0;i<pages;i++) pagesList.push_back(to_wstring(i+1)+L" / "+to_wstring(pages));
        if(pages>1) {
            f.data["page"]=page;
            f.combo("page",T(L"صفحهٔ بعد از ثبت انتخاب",L"Next page"),pagesList);
        }
        f.group(T(L"فیلدها",L"Fields")+L"    ·    "+pagesList[page]);
        int start=page*perPage,end=min(start+perPage,int(names.size()));
        for(int i=start;i<end;i++){
            auto &key=names[i];
            w caption=tagCaption(key);
            if(!changes.contains(key) && catalog.at("actions").contains(key))
                caption=plannedLabel(catalog.at("actions").value(key,""))+L"  •  "+caption;
            if(changes.contains(key)) caption=(changes[key]=="keep"?T(L"حفظ",L"Keep"):changes[key]=="remove"?T(L"حذف",L"Remove"):T(L"پیش‌فرض",L"Reset"))+L"  •  "+caption;
            f.check("t"+to_string(i),caption+L"    ("+to_wstring(counts.value(key,0))+L")");
            if(i!=start) f.fields.back().divider=true;
            auto sample=val(catalog.at("values"),key);
            if(!sample.empty()) f.inlineHelp("t"+to_string(i),sample);
            f.tip("t"+to_string(i),tagCaption(key)+L"  "+sample);
        }
        if(names.empty()) f.help(T(L"تگ قابل انتخابی پیدا نشد. ساختار و تگ‌های دیگر هنگام ذخیره بررسی می‌شوند.",
                                  L"No selectable fields found. Other fields and structure will be checked at save time."),50);
        addInventory(f,catalog,balanced);
        f.okText=T(L"اعمال و پیش‌نمایش",L"Apply & preview");
        f.second=T(L"ثبت و ادامهٔ انتخاب",L"Set & continue");
        f.backButton=true;
        if(!f.run(735)) return;
        if(f.result==13) {
            if(!changes.empty() && !ask(T(L"انتخاب‌های ثبت‌نشده کنار گذاشته شوند؟",L"Discard pending tag selections?"))) continue;
            metadataPanel(int(find(metaModes.begin(),metaModes.end(),catalogBase)-metaModes.begin()));
            return;
        }
        string intent=vector<string>{"keep","remove","inherit"}.at(f.data["intent"].get<int>());
        for(int i=start;i<end;i++) if(f.data.value("t"+to_string(i),false)) changes[names[i]]=intent;
        if(f.result==11) {page=clamp(f.data.value("page",page),0,pages-1);continue;}
        if(!balanced && changes.empty() && !resetTagRules && catalogBase.empty()) return;
        commitTagChoices(catalogIds,catalogBase,changes,resetTagRules,true);
        return;
    }
}
static void metadataPanel(int draft){
    auto ids=chosen();
    if(ids.empty() && !items.empty()){toast(T(L"ابتدا فایل‌های هدف را انتخاب کنید.",L"Select target files first."));return;}
    Form f(T(L"مدیریت متادیتا",L"Metadata manager"),
        ids.empty()?T(L"پیش‌فرض پروفایل عمومی",L"General profile default"):to_wstring(ids.size())+T(L" فایل هدف   ·   تغییرات فقط روی خروجی اعمال می‌شوند",L" targets   ·   Applies only to output copies"));
    vector<w> options;
    for(auto &m:metaModes) options.push_back(modeLabel(m));
    string current=cfg.value("metadataMode","custom");
    if(!ids.empty()){
        current=rowPolicy(utf(items.at(ids.front()).type),ids.front());
        for(int i:ids) if(rowPolicy(utf(items.at(i).type),i)!=current) {current="";break;}
        if(current.empty()) options.push_back(T(L"حفظ حالت‌های متفاوت فایل‌ها",L"Retain mixed policies"));
    }
    f.data["metadataMode"]=int(find(metaModes.begin(),metaModes.end(),current)-metaModes.begin());
    if(draft>=0 && draft<int(options.size())) {
        f.data["metadataMode"]=draft;
        f.data["pick"]=true;
    }
    f.combo("metadataMode",T(L"روش پاک‌سازی",L"Cleaning mode"),options,{
        T(L"ویرایش‌های F2، امضا و فیلترهای پروفایل اجرا می‌شوند.",L"Apply F2 edits, signature and filters."),
        T(L"فایل عیناً کپی می‌شود، مگر برای تگ‌هایی که حذفشان را انتخاب می‌کنید.",L"Exact copy unless you select individual fields for removal."),
        T(L"تگ‌ها، کاور و لیریک حذف می‌شوند. استثناها را با انتخاب گروهی مشخص کنید.",L"Remove tags, artwork and lyrics. Use group selection for exceptions."),
        T(L"بدون استثنا، با بررسی نهایی سخت‌گیرانه. برای دیدن فهرست، از دکمهٔ عمیق استفاده کنید.",L"No exceptions. Strict output check. Use the Deep shortcut to inspect the list."),
        T(L"حذف تگ‌های اختیاری و نمایش فهرست برای انتخاب سریع موارد حفظ‌شدنی.",L"Strip optional metadata and open a list of fields you can keep.")
    });
    f.tip("metadataMode",T(L"حالت سفارشی از پروفایل، فیلترها و ویرایش‌ها استفاده می‌کند. حالت‌های دیگر امضای جدید نمی‌نویسند.",L"Custom uses profile rules and edits. Other policies do not add a new signature."));
    f.help(T(L"سفارشی • قواعد پروفایل، امضا و ویرایش‌های موجود اجرا می‌شوند.\nحفظ همه • بدون استثنا، نسخه‌ای یکسان با تمام تگ‌ها و اطلاعات خصوصی ساخته می‌شود.\nحذف همه • تگ‌های اختیاری، کاور، لیریک و امضا حذف و فایل جانبی کنار گذاشته می‌شود.",
             L"Custom runs normal edits, filters and signature.\nKeep all copies all metadata, including private fields, unless exceptions apply.\nRemove all removes optional tags, artwork, lyrics and signature. Sidecars are omitted."),128);
    f.group(T(L"پاک‌سازی عمیق",L"Deep clean"));
    f.help(T(L"بیشترین سطح بررسی، بدون استثنا و بدون امضا. اگر نتیجه تأیید نشود، آن فایل تحویل داده نمی‌شود. حذف پروفایل رنگ می‌تواند ظاهر رنگ را عوض کند. ساختار ضروری پخش، نوشته یا واترمارک داخل تصویر، محتوای صدا و زیرنویس از این راه حذف نمی‌شوند.",
             L"Maximum inspection, no exceptions or signature. Unverified outputs are blocked. Removing a colour profile can affect appearance. Required stream structure, visible watermarks, sound and subtitle content can remain."),116);
    if(!ids.empty()){
        f.check("pick",T(L"انتخاب گروهی تگ‌ها برای حذف یا حفظ",L"Select groups of tags to remove or retain"));
        f.tip("pick",T(L"برای مثال حالت «حذف همه» را بگذارید و سپس عنوان و کاور را برای حفظ انتخاب کنید.",L"Example: remove all, then select title and cover to retain."));
        f.help(T(L"با انتخاب گروهی، فهرست تگ‌های فایل‌ها خوانده می‌شود. انتخاب مستقیم «حذف همه» یا «حفظ همه» استثناهای قبلی را پاک می‌کند.",L"Choosing groups scans the file tags. Applying a base policy directly resets previous tag exceptions."),65);
        f.okText=T(L"ادامه و پیش‌نمایش",L"Continue & preview");
        f.second=T(L"فقط اعمال در صف",L"Apply to queue");
    }
    if(!f.run(725)) return;
    int n=f.data["metadataMode"];
    string target=n==int(metaModes.size())?"":metaModes.at(n);
    if(ids.empty()){
        cfg["metadataMode"]=target;cfg["tagSelection"]=J::object();changed();return;
    }
    if(target=="balanced") {startCatalog(ids,target,false);return;}
    if(f.data.value("pick",false)){
        if(target=="deep") {startCatalog(ids,target,false);return;}
        if((target.empty() && any_of(ids.begin(),ids.end(),[](int i){return rowPolicy(utf(items.at(i).type),i)=="deep";}))) {
            errorbox(T(L"پاک‌سازی عمیق استثنا نمی‌پذیرد. برای نگه داشتن چند فیلد «حذف همه» را انتخاب کنید.",L"Deep mode cannot have exceptions. Use Remove all to retain individual fields."));return;
        }
        startCatalog(ids,target,false,!target.empty() && target!=current);
    } else if(!target.empty()) commitTagChoices(ids,target,J::object(),true,f.result!=11);
}
