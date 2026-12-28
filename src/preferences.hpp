// Read untrusted or older JSON configurations key by key. Unknown options survive upgrades.
static bool repairedSettings=false;
static bool validateObject(J &j,const J &schema,bool repair) {
    if(!j.is_object()) return false;
    bool valid=true;
    for(auto it=schema.begin();it!=schema.end();++it) {
        if(!j.contains(it.key())) continue;
        auto &v=j[it.key()];
        bool match=it->is_number_integer()?v.is_number_integer():v.type()==it->type();
        if(!match) {valid=false; if(repair) v=*it;}
    }
    return valid;
}
static bool validateProfile(J &obj,bool repair) {
    if(!obj.is_object()) return false;
    bool valid=validateObject(obj,defaults,repair);
    const J extra={{"theme",0},{"zoom",0},{"accent",0},{"baseTone",-1},{"softNeon",false},{"warmPaper",false},{"threads",1},{"level",1},
        {"metadataMode","custom"},{"mediaFields",J::object()},{"tagSelection",J::object()},
        {"lowPriority",false},{"sound",false},{"rememberDest",false},{"coverPath",""}};
    valid=validateObject(obj,extra,repair)&&valid;
    for(auto k:{"fields","mediaFields","tagSelection"}) if(obj.contains(k) && obj[k].is_object()){
        auto &values=obj[k];
        for(auto it=values.begin();it!=values.end();){
            if(it->is_string()) ++it;
            else {valid=false;if(!repair) return false;it=values.erase(it);}
        }
    }
    auto range=[&](string key,int lo,int hi,int value){
        if(!obj.contains(key)) return;
        auto &v=obj[key];
        if(!v.is_number_integer() || v<lo || v>hi) {valid=false;if(repair) v=value;}
    };
    range("level",0,2,1);range("threads",1,6,1);range("zoom",0,3,0);
    range("theme",0,5,0);range("accent",0,0x1000003,0);range("baseTone",-1,0xffffff,-1);
    range("trimFirst",0,10000,0);range("trimLast",0,10000,0);
    if(obj.contains("metadataMode")) {
        const auto &m=obj["metadataMode"];
        if(m!="custom" && m!="keep" && m!="remove" && m!="deep" && m!="balanced"){
            valid=false;if(repair)obj["metadataMode"]="custom";
        }
    }
    return valid;
}
static void loadPreferences(){
    settings=readCfg(preferences);
    error_code ec;
    bool hasFile=fs::is_regular_file(preferences,ec);
    repairedSettings=hasFile && settings.empty();
    J schema={{"width",1140},{"height",780},{"active","Default"},{"fa",true},{"sidebar",true},{"hoverTips",true},
        {"profiles",J::object()},{"pending",J::array()},{"recentColors",J::array()},{"seenGuide24",false},
        {"music",""},{"text",""},{"image",""},{"video",""},{"dest",""}};
    if(!validateObject(settings,schema,true)) repairedSettings=true;
    for(auto k:{"width","height"}) if(settings.contains(k) && (settings[k]<100 || settings[k]>50000)){
        repairedSettings=true; settings.erase(k);
    }
    if (settings.contains("recentColors")) {
        auto &colors = settings["recentColors"];
        if (colors.size() > 16 || any_of(colors.begin(), colors.end(), [](const J &c) {
                return !c.is_number_integer() || c < 0 || c > 0xffffff;
            })) {
            colors = J::array();
            repairedSettings = true;
        }
    }
    fa=settings.value("fa",true);
    sidebar=settings.value("sidebar",true);
    active=settings.value("active","Default");
    profiles=settings.value("profiles",J::object());
    for(auto &profile:profiles) {
        if(!validateProfile(profile,true)) repairedSettings=true;
        if(!profile.is_object()) profile=J::object();
    }
    if(profiles.contains(active)) cfg=profiles[active];
    dest=val(settings,"dest");
    mode=cfg.value("theme",0);
    theme(mode,cfg.value("accent",0),cfg.value("baseTone",-1));
}
static bool backupBeforeRepair(){
    if(!repairedSettings) return true;
    error_code ec;
    if(!fs::copy_file(preferences,preferences.wstring()+L"."+guid()+L".bak",fs::copy_options::none,ec))
        return false;
    repairedSettings=false;
    return true;
}
