// The catalog comes from the same read-only plan as F3. Only a committed
// selection changes row overrides; this window never publishes an output.
static bool editingCatalog=false;
static vector<int> catalogSelection() {
    if(editingCatalog && selected.empty() && focusId) return {focusId};
    return chosen();
}
static void startCatalog(const vector<int> &ids,const string &policyId,bool editor,bool reset=false) {
    if(ids.empty()) {toast(T(L"ابتدا یک فایل را انتخاب کنید.",L"Select a file first."));return;}
    editingCatalog=editor;
    catalogIds=ids;
    catalogBase=policyId;
    resetTagRules=reset;
    J types=J::object();
    for(auto k:{"music","image","video","text"}) types[k]=policy(k);
    J changes=overrides;
    if(!policyId.empty()) for(int i:ids) {
        if(reset || rowPolicy(utf(items.at(i).type),i)!=policyId)
            changes[to_string(i)]["tagSelection"]=J::object();
    }
    call({{"op","catalog"},{"ids",ids},{"byType",types},{"catalogMode",policyId},{"supplement",editor},
          {"overrides",changes},{"resetTags",reset},{"out",utf(dest)}});
}
static w plannedLabel(const string &action) {
    if(action=="keep") return T(L"✓ حفظ",L"✓ Keep");
    if(action=="remove") return T(L"− حذف",L"− Remove");
    if(action=="edit") return T(L"↻ تغییر",L"↻ Change");
    return T(L"متفاوت",L"Mixed");
}
static w fieldSummary(const J &fields,bool group=false) {
    w list,previous;
    for(auto it=fields.begin();it!=fields.end();++it) {
        auto key=wide(it.key()), value=str(it.value());
        w family=key.substr(0,key.find(L':'));
        if(group && family!=previous) {
            if(!list.empty()) list+=L"\n";
            list+=L"──  "+family+L"  ──\n";
            previous=family;
        }
        list+=key+(value.empty()?L"":L"    "+value)+L"\n";
    }
    return list;
}
static void catalogWarnings(Form &f,const J &catalog) {
    if(catalog.value("failed",0))
        f.help(T(L"بررسی برخی فایل‌ها کامل نشد. جزئیات هر مورد را در F3 ببینید. تعداد  ",L"Some scans failed. Check individual files in F3. Count  ")+str(catalog.at("failed")),55);
    if(catalog.value("limited",0))
        f.help(T(L"بررسی محدود است. پاک‌سازی عمیق برای این فایل‌ها خروجی نمی‌سازد.",L"Incomplete inspection. Deep clean will block these files."),52);
    if(catalog.value("partialList",false))
        f.help(T(L"فهرست تکمیلی ناقص است. برای بررسی هر فایل گزارش F3 را ببینید.",
                 L"Some additional fields could not be listed. Check the individual F3 report."),52);
    if(catalog.value("skipped",0))
        f.help(T(L"فایل‌های متن جانبی تگ رسانه ندارند و جداگانه مدیریت می‌شوند.",L"Text sidecars are handled separately."),44);
}
static void addInventory(Form &f,const J &catalog,bool full) {
    for(auto key:{"other","technical","raw"}) {
        if((!full && string(key)=="raw") || !catalog.contains(key) || catalog.at(key).empty()) continue;
        bool raw=string(key)=="raw";
        w name=raw ? T(L"تگ‌های خوانده‌شده به ترتیب گروه • خلاصهٔ مقادیر",L"Detected fields by group • abbreviated values")
             : string(key)=="other" ? T(L"نیازمند بررسی خروجی • بدون ویرایش مستقیم",L"Verify in output • no direct editor")
             : T(L"مشخصات فنی • ممکن است باقی بمانند",L"Technical fields • may remain");
        f.group(name);
        f.data[key]=utf(fieldSummary(catalog.at(key),raw));
        f.edit(key,T(L"فقط خواندنی",L"Read only"),raw?250:112,7);
        f.tip(key,T(L"مقادیر بلند خلاصه شده‌اند. برای مشاهدهٔ گزارش کامل همین فایل F3 را بزنید.",
                    L"Long values are shortened. F3 opens the full report for an individual file."));
    }
}
static void deepPlan(const J &catalog) {
    Form f(T(L"پاک‌سازی عمیق",L"Deep clean"),to_wstring(catalogIds.size())+
           T(L" ورودی • هیچ فایلی هنوز ذخیره نشده است.",L" inputs • no files written yet"));
    f.help(T(L"تگ‌های اختیاری، نام‌ها، موقعیت، نشانی‌ها، کاور، لیریک، پیوست‌ها، فصل‌ها و پروفایل رنگ حذف می‌شوند. هیچ امضا یا استثنایی اعمال نمی‌شود. حذف پروفایل رنگ ممکن است نمایش رنگ را تغییر دهد.",
             L"Removes optional tags, names, location, URLs, cover art, lyrics, attachments, chapters and color profiles. No signature or exceptions. Color appearance may change."),92);
    catalogWarnings(f,catalog);
    w planned;
    for(const auto &key:catalog.at("keys")) {
        auto name=key.get<string>();
        planned+=L"−  "+tagCaption(name)+L"    "+val(catalog.at("values"),name)+L"\n";
    }
    if(!planned.empty()) {
        f.group(T(L"موارد شناسایی‌شده برای حذف",L"Detected removal targets"));
        f.data["targets"]=utf(planned);
        f.edit("targets",T(L"تگ‌های ورودی",L"Input tags"),166,7);
    } else f.help(T(L"تگ قابل ویرایش جداگانه پیدا نشد. بررسی ساختار فایل همچنان انجام می‌شود.",
                    L"No individual editable tags detected. File structure will still be checked."),52);
    f.help(T(L"اگر بررسی ناقص باشد یا تگ مشکوکی باقی بماند، خروجی آن فایل متوقف می‌شود. مشخصات ضروری، نام فایل و محتوای خود صدا، تصویر یا زیرنویس می‌توانند باقی بمانند.",
             L"An incomplete audit or unresolved tag blocks output. Required properties, filenames and content in sound, pixels or subtitles may remain."),80);
    addInventory(f,catalog,true);
    f.backButton=true;
    f.second=T(L"فقط تنظیم در صف",L"Set in queue");
    f.okText=T(L"اعمال و پیش‌نمایش",L"Apply & preview");
    if(!f.run(760)) return;
    if(f.result==13) {metadataPanel(3);return;}
    commitTagChoices(catalogIds,"deep",J::object(),true,f.result!=11);
}
static void detectedFields(const J &catalog) {
    const auto &names=catalog.at("keys"), &values=catalog.at("values");
    bool visual=all_of(catalogIds.begin(),catalogIds.end(),[](int i){
        auto &t=items.at(i).type;return t==L"video" || t==L"image";
    });
    const int pageSize=18, count=int(names.size()), pages=max(1,(count+pageSize-1)/pageSize);
    J draft=J::object();
    int page=0;
    for(;;) {
        auto &first=items.at(catalogIds.front());
        w sub=catalogIds.size()==1?first.name:to_wstring(catalogIds.size())+T(L" فایل • مقادیر مستقل هر فایل",L" files • individual values");
        Form f(T(L"تگ‌های فایل", L"File metadata"),sub,draft);
        catalogWarnings(f,catalog);
        f.help(visual ? T(L"حالت فعلی کنار هر تگ آمده است. برای تغییر، «حفظ» یا «حذف» را انتخاب کنید. برای نوشتن مقدار تازه، «جایگزینی» را بزنید و کادر زیر آن را پر کنید.",
                 L"Each field shows its planned action. Choose Keep or Remove. To write a new value, select Replace and enter the new text below.")
                      : T(L"کنار هر تگ، تصمیم فعلی را می‌بینید. برای تغییر متن یا لیریک، «بازگشت» را بزنید و در ویرایش تگ‌ها «جایگزینی» را انتخاب کنید.",
                          L"Each field shows its planned action. For text or lyric changes, use Back, then choose Replace in the tag editor."),66);
        if(!count) f.help(T(L"تگ متنیِ قابل ویرایش پیدا نشد. گروه‌های پایین را ببینید. با «قواعد پیشرفته» می‌توانید تگ تازه اضافه کنید.",
                           L"No editable text tags detected. Inspect the groups below. Advanced rules can add a new tag."),58);
        int begin=page*pageSize,end=min(count,begin+pageSize);
        if(pages>1) {
            vector<w> choices;
            for(int p=0;p<pages;p++) choices.push_back(to_wstring(p+1)+L" / "+to_wstring(pages));
            f.data["page"]=page;
            f.combo("page",T(L"انتخاب صفحه و سپس «رفتن»",L"Choose page then Go"),choices);
            f.second=T(L"رفتن به صفحه",L"Go to page");
        }
        w previous;
        for(int i=begin;i<end;i++) {
            auto key=names[i].get<string>(), token=to_string(i);
            auto caption=wide(key);
            auto family=visual?caption.substr(0,caption.find(L':')):T(L"تگ‌های صوتی",L"Audio fields");
            if(family!=previous){f.group(family);previous=family;}
            auto action=plannedLabel(catalog.at("actions").value(key,""));
            vector<w> choices={T(L"برنامهٔ فعلی • ",L"Current • ")+action,T(L"حفظ",L"Keep"),T(L"حذف",L"Remove")};
            if(visual) choices.push_back(T(L"جایگزینی",L"Replace"));
            f.combo("action"+token,tagCaption(key),choices);
            if(f.fields.size()>1 && f.fields[f.fields.size()-2].type!=4) f.fields.back().divider=true;
            auto sample=val(values,key);
            w value=catalogIds.size()==1?sample:T(L"تعداد فایل‌های دارای این تگ  ",L"Files with this tag  ")+str(catalog.at("counts").at(key));
            f.inlineHelp("action"+token,T(L"ورودی   ",L"Source   ")+value);
            f.tip("action"+token,tagCaption(key)+L"   ·   "+value);
            if(visual) f.edit("new"+token,T(L"مقدار جایگزین",L"Replacement"));
        }
        addInventory(f,catalog,true);
        f.extraText=T(L"قواعد پیشرفته",L"Advanced rules");
        f.okText=T(L"اعمال و پیش‌نمایش",L"Apply & preview");
        f.backButton=true;
        if(!f.run(778)) return;
        if(f.result==13) {if(visual) metadataPanel();else act(Fields);return;}
        if(f.result==15) {act(CustomFields);return;}
        draft=std::move(f.data);
        if(f.result==11) {page=draft.value("page",0); continue;}
        J changes=J::object(),edits=J::object();
        bool invalid=false;
        for(int i=0;i<count;i++) {
            auto key=names[i].get<string>(),token=to_string(i);
            int choice=draft.value("action"+token,0);
            auto text=draft.value("new"+token,"");
            if(choice==3 && text.empty()) {
                errorbox(tagCaption(key)+T(L" • برای ویرایش، هم «جایگزینی» و هم مقدار جدید لازم است.",
                                          L" • Select Replace and supply the replacement value."));
                page=i/pageSize;invalid=true;break;
            }
            if(choice==1 || choice==2) changes[key]=choice==1?"keep":"remove";
            if(choice==3) {edits[key]="="+text;changes[key]="inherit";}
        }
        if(invalid) continue;
        if(!edits.empty() || (!changes.empty() && any_of(catalogIds.begin(),catalogIds.end(),[](int id){
            return rowPolicy(utf(items.at(id).type),id)=="deep";
        }))) {
            if(!enableCustom(catalogIds)) continue;
            if(!edits.empty()) for(int id:catalogIds) updateRow(id,{{"mediaFields",edits}});
        }
        if(!changes.empty()) commitTagChoices(catalogIds,"",changes,false,false);
        batch("dry",catalogIds);
        return;
    }
}
