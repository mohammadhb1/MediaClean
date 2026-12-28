// Keep the template intact, including settings that live in the specialized
// editors. Only the new profile becomes active after an explicit Save.
static const vector<string> metaModes={"custom","keep","remove","deep","balanced"};
static int newProfile(const vector<string>&names,int index) {
    vector<w> labels,modes;
    for(auto &name:names) labels.push_back(profileName(name));
    for(auto &key:metaModes) modes.push_back(modeLabel(key));
    auto source=[&](int i) {
        const auto &name=names.at(i);
        J base=name==active?cfg:merged(defaults,profiles.at(name));
        auto pos=find(metaModes.begin(),metaModes.end(),base.value("metadataMode","custom"));
        base["policyIndex"]=int(pos-metaModes.begin());
        base["sourceIndex"]=i;
        return base;
    };
    J draft=source(index);
    for(;;) {
        Form f(T(L"پروفایل جدید",L"New profile"),
               T(L"از یک پروفایل شروع کنید. نسخهٔ اصلی تغییر نمی‌کند.",L"Start from an existing profile. Its settings stay intact."),draft);
        f.edit("name",T(L"نام تازه",L"New name"));
        f.combo("sourceIndex",T(L"کپی تنظیمات از",L"Load settings from"),labels);
        f.inlineHelp("sourceIndex",T(L"با تغییر مبنا، همهٔ تنظیمات از آن بارگیری می‌شوند. نامی که نوشته‌اید باقی می‌ماند.",
                                    L"Changing the source reloads all settings and keeps the new name."));
        f.group(T(L"روش و بررسی خروجی",L"Policy and verification"));
        f.combo("policyIndex",T(L"روش پاک‌سازی",L"Cleaning mode"),modes);
        f.combo("level",T(L"عمق بررسی",L"Inspection level"),{T(L"معمولی",L"Standard"),T(L"عمیق",L"Detailed"),T(L"حداکثری",L"Maximum")});
        f.check("strict",T(L"ذخیره فقط پس از تأیید نتیجه",L"Only publish verified results"));
        f.check("zip",T(L"بسته‌بندی خروجی در ZIP",L"Package results in ZIP"));
        f.group(T(L"فیلترهای حالت سفارشی", L"Custom mode filters"));
        f.help(T(L"فقط حالت سفارشی از فیلترها و امضا استفاده می‌کند. قواعد تگ‌ها، کاور و ظاهر از مبنا کپی می‌شوند و بعداً قابل تغییرند.",
                 L"Only Custom uses filters and signing. Tag, artwork and appearance settings are copied from the source and can be changed later."),70);
        f.check("sites",T(L"حذف لینک‌ها",L"Remove links"));
        f.check("handles",T(L"حذف شناسه‌ها",L"Remove handles"));
        f.check("emails",T(L"حذف ایمیل",L"Remove email addresses"));
        f.group(T(L"امضا و مقصدها",L"Signature and destinations"));
        f.check("signature",T(L"درج امضا",L"Apply signature"));
        f.edit("link",T(L"لینک امضا",L"Signature URL"));
        f.edit("signatureText",T(L"متن امضا",L"Signature text"),65);
        f.check("urlTag",T(L"نشانی کانال",L"Channel URL"));
        f.check("authorUrlTag",T(L"نشانی هنرمند ویندوز",L"Windows Author’s URL"));
        f.check("lyricsLink",T(L"انتهای لیریک معمولی",L"Plain lyrics footer"));
        f.okText=T(L"ذخیره و فعال‌سازی",L"Save and activate");
        f.backButton=true;
        f.onChoice=[&](int) {
            int next=int(SendMessageW(f.fields[1].box,CB_GETCURSEL,0,0));
            if(next<0 || next==index) return;
            index=next;
            const auto data=source(next);
            for(auto &entry:f.fields) {
                if(!entry.box || entry.key=="name" || entry.key=="sourceIndex" || !data.contains(entry.key)) continue;
                auto &v=data.at(entry.key);
                if(entry.type==1) SetWindowLongPtrW(entry.box,GWLP_USERDATA,v.get<bool>());
                else if(entry.type==2) SendMessageW(entry.box,CB_SETCURSEL,v.get<int>(),0);
                else SetWindowTextW(entry.box,str(v).c_str());
                InvalidateRect(entry.box,nullptr,FALSE);
            }
        };
        if(!f.run(720)) return 0;
        if(f.result==13) return 13;
        draft=f.data;
        string name=draft.value("name","");
        if(name.find_first_not_of(" \r\n\t")==string::npos || profiles.contains(name)) {
            errorbox(T(L"برای کپی، یک نام تازه و غیرتکراری بنویسید.",L"Enter a unique name for the new profile."));
            continue;
        }
        J next=source(index);
        for(const auto &entry:f.fields)
            if(!entry.key.empty() && entry.key!="name" && draft.contains(entry.key)) next[entry.key]=draft[entry.key];
        auto policyKey=metaModes.at(next["policyIndex"].get<int>());
        if(next["metadataMode"]!=policyKey) next["tagSelection"]=J::object();
        next["metadataMode"]=policyKey;
        next.erase("sourceIndex");next.erase("policyIndex");
        if(policyKey=="custom" && next.value("signature",false)) {
            const auto link=val(next,"link");
            const bool text=!val(next,"signatureText").empty();
            const bool address=!link.empty() && (next.value("urlTag",true) || next.value("authorUrlTag",true));
            if((!address && !((text || !link.empty()) && next.value("lyricsLink",true))) ||
               (!link.empty() && link.rfind(L"https://",0)!=0 && link.rfind(L"http://",0)!=0)) {
                errorbox(T(L"آدرس کامل و مقصد امضا یا متن امضای لیریک را مشخص کنید.",L"Enter a valid URL and destination or a lyric footer."));
                continue;
            }
        }
        endSessionPatch();
        active=name;
        cfg=std::move(next);
        return 1;
    }
}
