// An opt-in local API shares one snapshot. Every proposed patch needs a desktop decision.
static J pendingBridge;
static map<int,w> sharedPaths;
static void bridgeRequest(const string &action, J args=J::object()) {
    args["op"]="bridge";
    args["action"]=action;
    args["cfg"]=J::object();
    call(std::move(args));
}

static void bridgeStart() {
    vector<int> tracks;
    for (int id:chosen())
        if (items.count(id) && items.at(id).type==L"music") tracks.push_back(id);
    Form f(T(L"اتصال هوش مصنوعی محلی",L"Connect a local AI client"),
           T(L"فقط همین رایانه  •  دسترسی موقت",L"This computer only  •  temporary session"));
    f.help(T(L"این گزینه برای برنامهٔ هوش مصنوعی روی همین رایانه است که API محلی یا MCP را می‌پذیرد. کلید و نشانی را از اینجا می‌گیرید. برای وارد کردن کلید سرویس آنلاین از «دستیار AI» استفاده کنید.",
             L"Connect an AI tool on this computer that supports a local API or MCP. MediaClean issues the key and address. For an online model key, open AI Assistant."),84);
    if(tracks.empty() || tracks.size()>100) {
        f.group(T(L"ابتدا ۱ تا ۱۰۰ آهنگ را انتخاب کنید",L"First select 1 to 100 tracks"));
        f.help(T(L"برای انتخاب چند ردیف از Ctrl یا Shift استفاده کنید و F10 را بزنید.",L"Use Ctrl or Shift to select tracks and press F10."));
        f.okText=T(L"متوجه شدم",L"Got it");
        f.run(680);
        return;
    }
    f.group((selected.empty()?T(L"همهٔ آهنگ‌های قابل مشاهده",L"All visible tracks"):
                               T(L"آهنگ‌های انتخاب‌شده",L"Selected tracks"))+L"   •   "+to_wstring(tracks.size()));
    f.help(T(L"دسترسی اولیه فقط شماره و فرمت ردیف‌هاست. کلید را فقط به ابزار مورد اعتماد بدهید. فایل، مسیر و لیریک به API داده نمی‌شود.",
             L"The snapshot includes row IDs and formats. Share the key only with a trusted tool. No file contents, paths or lyrics are exposed."),64);
    f.check("names",T(L"نام فایل‌ها هم در دسترس باشد",L"Also share file names"));
    bool focused=find(tracks.begin(),tracks.end(),focusId)!=tracks.end() && !viewingOutput &&
                 info.value("id",0)==focusId && info.contains("fields") && info.at("fields").is_object();
    if(focused) f.check("tags",T(L"شش تگ اصلی آهنگ فعلی هم قابل خواندن باشد",L"Also share six basic tags of the focused track"));
    f.help(T(L"پیشنهادها را با F10 بررسی می‌کنید. تأیید شما فقط صف ویرایش را تغییر می‌دهد. برای ساخت فایل خروجی خودتان باید پاک‌سازی را اجرا کنید. با توقف اتصال یا بستن برنامه، کلید باطل می‌شود.",
             L"Review suggestions with F10. Approval changes only queued edits. You start cleaning to write output files. Disconnect or quit to revoke the key."),74);
    f.okText=T(L"ساخت کلید",L"Create key");
    if(!f.run(720)) return;
    J rows=J::array();
    sharedPaths.clear();
    for(int id:tracks) {
        if(!items.count(id)) return;
        const auto &track=items.at(id);
        sharedPaths[id]=track.path;
        J row={{"id",id},{"format",utf(lower(track.ext))}};
        if(f.data.value("names",false)) row["name"]=utf(track.name);
        if(focused && id==focusId && f.data.value("tags",false)){
            const auto &fields=info.at("fields");
            for(auto key:{"artist","album","title","genre","year","composer"})
                if(fields.contains(key) && fields.at(key).is_array() && !fields.at(key).empty())
                    row["tags"][key]=fields.at(key).front();
        }
        rows.push_back(std::move(row));
    }
    bridgeRequest("start",{{"items",std::move(rows)},{"confirmed",true}});
}

static void bridgePanel() {
    if(bridgeActive) bridgeRequest("status");
    else bridgeStart();
}

static void bridgeResult(const J &data) {
    bridgeActive=data.value("active",false);
    bridgePending=data.contains("pending") && data.at("pending").is_object();
    repaint();
    if(!bridgeActive) {
        sharedPaths.clear();
        toast(T(L"اتصال قطع و کلید باطل شد.",L"Disconnected and key revoked."));
        return;
    }
    if(data.value("action","")=="decide") return;
    if(bridgePending) {
        const auto &p=data.at("pending");
        auto ids=p.at("targets").get<vector<int>>();
        J patch=p.at("edits");
        if(patch.contains("fields")) for(auto &value:patch.at("fields"))
            value="="+value.get<string>();
        w names;
        bool current=true;
        for(int id:ids) {
            if(!items.count(id) || !sharedPaths.count(id) || sharedPaths.at(id)!=items.at(id).path ||
               items.at(id).type!=L"music") { current=false; continue; }
            names+=L"#"+to_wstring(id)+L"   "+items.at(id).name+L"\n";
        }
        Form f(T(L"بازبینی پیشنهاد محلی",L"Review local suggestion"),
               T(L"هیچ فایلی نوشته نمی‌شود.",L"No files will be written."),
               {{"proposal",utf(proposedEdits(patch))},{"targets",utf(names)}});
        f.edit("proposal",T(L"تغییرات پیشنهادی",L"Suggested edits"),125,7);
        f.edit("targets",T(L"آهنگ‌ها",L"Tracks"),95,7);
        if(!current) f.help(T(L"صف تغییر کرده است. پیشنهاد قبلی قابل اعمال نیست.",L"The queue changed. This suggestion has expired."));
        f.okText=current?T(L"اعمال در صف",L"Apply to queue"):T(L"رد پیشنهاد",L"Reject");
        if(current) f.second=T(L"رد پیشنهاد",L"Reject");
        f.extraText=T(L"قطع اتصال",L"Disconnect");
        if(!f.run(710)) return;
        if(f.result==15) return bridgeRequest("stop");
        bool accept=current && f.result==IDOK;
        if(accept && !enableCustom(ids)) return;
        if(accept) for (int id:ids) updateRow(id,patch);
        bridgeRequest("decide",{{"id",p.at("id")},{"accept",accept}});
        toast(accept?T(L"در صف اعمال شد • پیش‌نمایش با Ctrl+D",L"Queued • Ctrl+D to preview"):
                     T(L"پیشنهاد رد شد.",L"Suggestion rejected."));
        return;
    }
    Form f(T(L"اتصال محلی فعال است",L"Local API active"),
           to_wstring(data.value("count",0))+T(L" آهنگ   •   کلید فقط برای همین نشست است",L" tracks   •   session key"),
           {{"endpoint",data.at("url")},{"access",data.at("key")}});
    f.edit("endpoint",T(L"نشانی محلی",L"Local URL"),48,7);
    f.edit("access",T(L"کلید خصوصی اتصال • در چت عمومی نفرستید",L"Private access key • do not paste into chats"),48,7);
    f.help(T(L"در برنامهٔ محلی خود، نشانی بالا و کلید Bearer را تنظیم کنید. اگر از MCP استفاده می‌کنید، راهنمای AI-FA.md همراه برنامه را ببینید.",
             L"Configure the URL and Bearer key in your local client. For MCP see the bundled AI-FA.md."),60);
    f.help(L"GET /v1/context      •      POST /v1/proposals",35);
    f.help(T(L"با بستن این پنجره اتصال فعال می‌ماند. برای بررسی پیشنهاد یا قطع اتصال F10 را بزنید. برای انتخاب‌های تازه اتصال را قطع کنید و کلید جدید بسازید.",
             L"Closing this panel keeps the session open. F10 reviews suggestions or disconnects. Reconnect for a new selection."),66);
    f.okText=T(L"کپی کلید",L"Copy key");
    f.second=T(L"قطع اتصال",L"Disconnect");
    f.extraText=T(L"کپی نشانی",L"Copy URL");
    if(!f.run(700)) return;
    if(f.result==11) return bridgeRequest("stop");
    bool copied=clipText(val(data,f.result==15?"url":"key"));
    toast(copied?T(L"کپی شد • F10 برای بازگشت",L"Copied • F10 to reopen"):
                 T(L"دسترسی به کلیپ‌بورد ممکن نشد.",L"Clipboard unavailable."));
}

