#pragma once
#include "convert_review.hpp"

namespace conversion {
using Choices=vector<pair<string,w>>;

static bool contains(const J &list, const string &s) {
    return find(list.begin(), list.end(), J(s)) != list.end();
}

static w kindName(const string &s) {
    if(s=="music") return T(L"صوت",L"Audio");
    if(s=="video") return T(L"ویدئو",L"Video");
    if(s=="extract") return T(L"استخراج صدای ویدئو",L"Extract video audio");
    return T(L"تصویر",L"Image");
}
static w upper(string s) {
    auto text=wide(s);
    CharUpperBuffW(text.data(),DWORD(text.size()));
    return text;
}
static string decimal(w s, bool fraction=false) {
    string n;
    int dots=0;
    for(auto c:s) {
        if(c>=0x6f0 && c<=0x6f9)c=wchar_t(L'0'+c-0x6f0);
        if(c>=0x660 && c<=0x669)c=wchar_t(L'0'+c-0x660);
        if(c>=L'0' && c<=L'9') n+=char(c);
        else if(fraction && !dots && (c==L'.'||c==L','||c==0x66b)) {++dots;n+='.';}
        else if(c!=L' ') return "";
    }
    if(n.empty()) return "0";
    return n=="." || n.size()>12 ? "" : n;
}

static J basePreset(const string &kind,const string &preset) {
    const bool small=preset=="small", quality=preset=="quality", copy=preset=="copy";
    J options={{"metadata","transfer"},{"speed",quality?"slow":"medium"},{"target",0.0}};
    if(kind=="image") {
        int edge=small?1280:preset=="web"?1920:0;
        options.update(J{{"format",quality?"png":"webp"},{"width",edge},{"height",edge},
            {"quality",quality?96:small?70:85},{"icc",true},{"flatten",false},{"still",false},{"lossless",quality}});
    } else if(kind=="video") {
        options.update(J{{"format",copy?"mkv":"mp4"},{"codec",copy?"copy":"h264"},{"hardware","cpu"},
            {"width",0},{"height",small ? 720:0},{"fps",0},{"crf",quality?17:small?29:23},
            {"bitrate",0},{"audioK",128},{"sound","copy"},{"subs",true},{"chapters",true},{"hdr",false}});
        if(preset=="share") options["target"]=50.;
    } else {
        // The encoder maps the 1–100 quality control to LAME's 0–9 VBR scale.
        const bool v0=preset=="mp3_v0", v2=preset=="mp3_v2";
        int kbps=preset=="mp3_320" ? 320 : small ? 96 : 192;
        options.update(J{{"format",quality?"flac":"mp3"},{"bitrate",kbps},{"quality",v0?100:v2?80:82},
            {"vbr",v0||v2},{"rate",0},{"channels",0},{"depth",quality?24:16},{"audioCopy",copy}});
    }
    return options;
}

// Import only recognized scalar settings and keep paths/credentials out of presets.
static J sanitize(const J &source,const string &kind) {
    J opt=basePreset(kind,"balanced");
    if(!source.is_object()) return opt;
    for(auto &it:opt.items()) {
        auto key=it.key();
        if(!source.contains(key)) continue;
        const auto &v=source.at(key);
        if(it.value().is_number_integer()) {
            if(v.is_number_integer() && v>=0 && v<=200000) it.value()=v;
        } else if(it.value().is_number()) {
            if(v.is_number() && v>=0 && v<=500000) it.value()=v;
        } else if(it.value().is_boolean() && v.is_boolean()) it.value()=v;
        else if(it.value().is_string() && v.is_string()) {
            static const map<string,set<string>> allowed{
                {"format",{"mp3","m4a","opus","flac","wav","jpg","png","webp","avif","mp4","mkv","webm"}},
                {"codec",{"copy","h264","hevc","av1","vp9"}},{"speed",{"fast","medium","slow"}},
                {"sound",{"copy","aac","opus","off"}},{"hardware",{"auto","cpu","nvenc","amf","qsv"}},
                {"metadata",{"transfer","strip","profile","deep"}}
            };
            auto a=allowed.find(key);
            if(a!=allowed.end() && a->second.count(v.get<string>())) it.value()=v;
        }
    }
    return opt;
}

class Controls {
    map<string,vector<string>> choices;
    map<string,pair<int,int>> ranges;
public:
    Form f;
    Controls(w title,w sub,const J &opts):f(title,sub,opts) {}
    void combo(string key,w label,const Choices &list,w hint) {
        vector<w> labels;
        auto old=val(f.data,key);
        int selected=0;
        for(auto &x:list) {
            if(old==wide(x.first)) selected=int(labels.size());
            choices[key].push_back(x.first);
            labels.push_back(x.second);
        }
        // A preset can come from a PC with other encoders. Keep its actual
        // setting visible until the user chooses a replacement.
        if(!old.empty() && find(choices[key].begin(),choices[key].end(),utf(old))==choices[key].end()) {
            selected=int(labels.size());
            choices[key].push_back(utf(old));
            labels.push_back(old+T(L" • در دسترس نیست",L" • unavailable"));
        }
        f.data[key]=selected;
        f.combo(key,label,labels);
        f.tip(key,hint);
    }
    void number(string key,w label,int lo,int hi,w hint) {
        ranges[key]={lo,hi};
        f.edit(key,label);
        f.tip(key,hint);
    }
    void check(string key,w label,w hint) {
        f.check(key,label);
        f.tip(key,hint);
    }
    // Replace only conversion parameters. The new name and default checkbox
    // belong to the destination preset, never to the selected template.
    void load(const J &values) {
        for(auto &field:f.fields) {
            const auto &key=field.key;
            if(!field.box || !values.contains(key)) continue;
            const auto &v=values.at(key);
            if(field.type==1) {
                SetWindowLongPtrW(field.box,GWLP_USERDATA,v.get<bool>());
            } else if(field.type==2) {
                auto &names=choices.at(key);
                auto raw=utf(val(values,key));
                auto i=find(names.begin(),names.end(),raw)-names.begin();
                if(i==int(names.size())) {
                    names.push_back(raw);
                    field.choices.push_back(wide(raw)+T(L" • در دسترس نیست",L" • unavailable"));
                    SendMessageW(field.box,CB_ADDSTRING,0,(LPARAM)field.choices.back().c_str());
                }
                SendMessageW(field.box,CB_SETCURSEL,i,0);
            } else SetWindowTextW(field.box,val(values,key).c_str());
            InvalidateRect(field.box,nullptr,FALSE);
        }
    }
    bool collect(J &opts, bool showError=true) {
        auto next=opts;
        for(auto &it:next.items()) if(f.data.contains(it.key())) {
            const auto &key=it.key();
            if(choices.count(key)) {
                const auto &s=choices[key].at(f.data.at(key).get<int>());
                it.value()=it.value().is_number_integer()?J(stoi(s)):J(s);
            } else if(ranges.count(key)) {
                auto [lo,hi]=ranges[key];
                string raw=decimal(val(f.data,key),key=="target");
                double number=raw.empty()?-1:stod(raw);
                if(number<lo || number>hi || (key=="target" && number!=0 && number<.001)) {
                    if(showError) errorbox(wide(key)+L"    •    "+to_wstring(lo)+L" – "+to_wstring(hi));
                    return false;
                }
                it.value()=key=="target"?J(number):J(int(number));
            } else if(it.value().is_boolean()) it.value()=f.data.at(key);
        }
        opts=next;
        return true;
    }
};

struct Preset {
    string id;
    string name; // Empty for built-ins and temporary drafts.
    w label, note;
    J options;
};

static string presetName(const J &data) {
    auto text=val(data,"name");
    auto first=text.find_first_not_of(L" \t\r\n");
    if(first==w::npos) return {};
    auto name=utf(text.substr(first,text.find_last_not_of(L" \t\r\n")-first+1));
    if(name.size()>190 || name.find_first_of("\n\r\t")!=string::npos) return {};
    return name;
}

enum class Step { Stop, Source, Presets, Advanced, Plan, Review };
class Workspace {
    J groups,cap,opts,reply,presetValues,unfinished;
    vector<int> ids,sourceIds;
    string kind,suggestion,presetId;
    Step reviewBack=Step::Presets;
    bool zip=false,returnFromCodecs=false;
    int ignored=0;
    w targetFolder,exportNotice;
    string type() const {return kind=="extract"?"music":kind;}
    bool pack() const {return cap.value("pack",false);}
    w countText() const { return kindName(kind)+L"   •   "+to_wstring(ids.size())+T(L" فایل",L" files"); }
    J &library() {
        auto &sets=settings["compressionPresets"];
        if(!sets.is_object()) sets=J::object();
        auto &group=sets[type()];
        if(!group.is_object()) group=J::object();
        return group;
    }
    Step begin(string op) {
        J request={{"op",op},{"ids",ids},{"out",utf(targetFolder)},{"overrides",overrides},
                   {"convert",opts},{"cfg",cfg}};
        request["cfg"]["zip"]=zip;
        J per=J::object();
        for(auto key:{"music","image","video","text"}) per[key]=policy(key);
        request["byType"]=per;
        if(op=="convert" && zip) {
            for(;;) {
                Form pass(T(L"خروجی ZIP",L"ZIP output"),T(L"برای بستهٔ بدون رمز، هر دو کادر را خالی بگذارید.",L"Leave both blank for a ZIP without a password."));
                pass.edit("a",T(L"رمز اختیاری",L"Optional password"),34,3);
                pass.edit("b",T(L"تکرار رمز",L"Confirm password"),34,3);
                pass.backButton=true;
                pass.okText=T(L"شروع تبدیل",L"Convert");
                if(!pass.run()) return Step::Stop;
                if(pass.result==13) return Step::Review;
                if(pass.data["a"]==pass.data["b"]) {
                    request["zipPassword"]=pass.data["a"];
                    break;
                }
                errorbox(T(L"رمزها یکسان نیستند.",L"Passwords differ."));
            }
        }
        progress=shown=part=0;
        working=done=nErrors=0;
        latestPublished=false;
        paused=false;
        phase="scan";
        total=int(ids.size());
        totalBytes=0;
        for(int id:ids) totalBytes+=items.at(id).bytes;
        started=GetTickCount64();
        processing=true;
        nowFile.clear();
        SetTimer(mainWin,1,cfg.value("low",false)?250:65,nullptr);
        call(std::move(request));
        return Step::Stop;
    }
    Step source() {
        Form f(T(L"تبدیل و فشرده‌سازی",L"Convert & compress"),
               T(L"رسانهٔ مورد نظر را انتخاب کنید. فایل اصلی دست‌نخورده می‌ماند.",L"Choose your media. Source files are retained."));
        vector<w> labels;
        vector<string> types;
        int initial=0;
        for(string k:{"music","video","image","extract"}) {
            auto &group=groups.at(k=="extract"?"video":k);
            if(group.empty()) continue;
            if(k==kind || (kind.empty() && ((k=="image" && suggestion=="web") ||
                    (k=="video" && (suggestion=="share"||suggestion=="copy"))))) initial=int(types.size());
            types.push_back(k);
            labels.push_back(kindName(k)+L"     ·     "+to_wstring(group.size()));
        }
        if(types.empty()) {
            errorbox(T(L"ابتدا فایل صوتی، تصویر یا فیلم به صف اضافه و انتخاب کنید.",L"Add and select audio, photos or videos first."));
            return Step::Stop;
        }
        f.data["category"]=initial;
        f.combo("category",T(L"گروه ورودی",L"Input group"),labels);
        f.tip("category",T(L"در یک صف ترکیبی، فقط همین گروه پردازش می‌شود. استخراج صدا، نخستین مسیر صوتی فیلم را می‌گیرد.",L"Process only this group. Extract takes the first audio track of a video."));
        if(ignored) f.help(to_wstring(ignored)+T(L" ورودی جانبی یا غیرقابل خواندن از تبدیل کنار گذاشته شد.",L" sidecars or unreadable items excluded."),45);
        f.data["zip"]=zip;
        f.check("zip",T(L"بسته‌بندی خروجی در ZIP",L"Package outputs in ZIP"));
        f.tip("zip",T(L"پس از موفقیت تمام ردیف‌ها یک بسته ساخته می‌شود. رمز را هنگام شروع می‌توانید تعیین کنید.",L"Publish one ZIP only after all jobs succeed. Enter an optional password at start."));
        f.group(T(L"مقصد و امکانات",L"Destination & capabilities"));
        f.help(targetFolder.empty()?T(L"پوشهٔ Metadata Cleaned کنار اولین ورودی این گروه",L"Metadata Cleaned beside the first input in this group"):targetFolder,55);
        f.help(pack()?T(L"بستهٔ کدک فعال است. تبدیل صدا، ویدئو و تصویر به‌صورت محلی انجام می‌شود.",
                          L"Codec pack active. Audio, video and images are converted locally.")
                     :T(L"نسخهٔ پایه • تصویر، H.264 و کپی جریان. برای تبدیل صدا یا دسترسی به کدک‌های بیشتر، «مدیریت کدک‌ها» را باز کنید.",
                          L"Base edition • images, H.264 and stream copy. Open Codecs to add audio encoding or more video codecs."),65);
        f.extraText=T(L"مدیریت کدک‌ها",L"Codecs");
        f.okText=T(L"انتخاب پریست",L"Choose preset");
        f.second=T(L"تغییر مقصد",L"Output folder");
        if(!f.run(710)) return Step::Stop;
        auto selection=types.at(f.data["category"].get<int>());
        if(selection!=kind) {
            presetId.clear();
            unfinished=nullptr;
            kind=selection;
        }
        ids=groups.at(kind=="extract"?"video":kind).get<vector<int>>();
        zip=f.data.value("zip",false);
        if(f.result==15) {
            returnFromCodecs=true;
            act(CodecManager);
            return Step::Stop;
        }
        if(f.result==11) {
            auto path=pickFiles(mainWin,false,true);
            if(!path.empty())targetFolder=path.front();
            return Step::Source;
        }
        return Step::Presets;
    }

    string defaultId() const {
        auto name=utf(val(settings,"conversionDefault_"+type()));
        if(!name.empty()) return "saved:"+name;
        return utf(val(settings,"conversionBuiltin_"+type()));
    }
    void setDefault(const string &id) {
        settings.erase("conversionDefault_"+type());
        settings.erase("conversionBuiltin_"+type());
        if(id.rfind("saved:",0)==0) settings["conversionDefault_"+type()]=id.substr(6);
        else if(id.rfind("base:",0)==0) settings["conversionBuiltin_"+type()]=id;
    }
    vector<Preset> catalog() {
        vector<Preset> sets;
        auto add=[&](const string &key,w label,w description=L"") {
            sets.push_back({"base:"+key,{},label,description,basePreset(type(),key)});
        };
        const bool audio=type()=="music";
        const bool mp3=audio && pack() && contains(cap.at("audio"),"mp3");
        if(audio) {
            if(mp3) {
                add("balanced",T(L"متعادل",L"Balanced"),
                    T(L"بیت‌ریت ثابت ۱۹۲ کیلوبیت بر ثانیه، حدود ۵٫۸ مگابایت برای ۴ دقیقه. برای شنیدن روزمره با حجم قابل پیش‌بینی.",
                      L"Fixed 192 kbps, about 5.8 MB for 4 minutes. Good everyday quality with a predictable file size."));
                add("small",T(L"سبک و کم‌حجم",L"Small file"),
                    T(L"بیت‌ریت ثابت ۹۶ کیلوبیت بر ثانیه، حدود ۲٫۹ مگابایت برای ۴ دقیقه. مناسب گفتار و ارسال سریع. جزئیات موسیقی کمتر می‌شود.",
                      L"Fixed 96 kbps, about 2.9 MB for 4 minutes. Useful for speech and quick sharing. Music can lose detail."));
            }
            if(pack() && contains(cap.at("audio"),"flac"))
                add("quality",T(L"کیفیت بالا",L"High quality"),
                    T(L"خروجی FLAC با عمق ۲۴ بیت. مناسب نگهداری موسیقی با کیفیت بالا. معمولاً از MP3 حجیم‌تر است.",
                      L"24-bit FLAC. Good for preserving high-quality sources. Usually larger than MP3."));
            add("copy",pack()?T(L"تعویض ظرف بدون بازکدگذاری",L"Remux without encoding"):T(L"کپی صدا بدون بازکدگذاری",L"Audio stream copy"),
                T(L"جریان صوتی بدون افت دوباره کپی می‌شود و حجم صدا ثابت می‌ماند. قالب مقصد باید با کدک ورودی سازگار باشد.",
                  L"Copies the audio stream at its original size and quality. Choose a destination compatible with the source codec."));
            if(mp3) {
                add("mp3_320",L"MP3 320  •  CBR",
                    T(L"کیفیت بسیار بالا با بیت‌ریت ثابت ۳۲۰ کیلوبیت بر ثانیه. حدود ۹٫۶ مگابایت برای ۴ دقیقه، معمولاً حجیم‌ترینِ این سه گزینه. مناسب انتشار با بیت‌ریت مشخص.",
                      L"Very high quality at a fixed 320 kbps. About 9.6 MB for 4 minutes, usually the largest of the three. Use when a release requires 320 kbps."));
                add("mp3_v0",L"MP3 V0  •  VBR",
                    T(L"بالاترین کیفیت متغیر MP3، معمولاً کم‌حجم‌تر از ۳۲۰ ثابت. برای شنیدن دقیق با هدفون و حفظ جزئیات موسیقی در فضای کمتر.",
                      L"Highest MP3 variable quality. Usually smaller than fixed 320 kbps. Good for detailed headphone listening when space matters."));
                add("mp3_v2",L"MP3 V2  •  VBR",
                    T(L"کیفیت بالا با بیت‌ریت متغیر. معمولاً از V0 کم‌حجم‌تر است و ممکن است کمی از جزئیات کم شود. مناسب گوشی، پخش روزمره و مجموعه‌های بزرگ.",
                      L"High variable quality. Usually smaller than V0, with a possible reduction in fine detail. Good for phones, daily listening and large libraries."));
            }
        } else {
            add("balanced",T(L"متعادل",L"Balanced"));
            add("small",T(L"سبک و کم‌حجم",L"Small file"));
            add("quality",T(L"کیفیت بالا",L"High quality"));
            if(type()=="video") {
                add("copy",T(L"تعویض ظرف بدون بازکدگذاری",L"Remux without encoding"));
                add("share",T(L"ارسال • سقف ۵۰ مگابایت",L"Share • 50 MiB ceiling"));
            }
            if(type()=="image") add("web",T(L"تصویر وب با شفافیت",L"Transparent web image"));
        }
        for(const auto &e:library().items()) {
            if(!e.value().is_object() || e.key().empty()) continue;
            sets.push_back({"saved:"+e.key(),e.key(),L"•  "+wide(e.key()),{},sanitize(e.value(),type())});
        }
        return sets;
    }

    w describe(const J &values) const {
        w info=upper(values.value("format",""));
        if(type()=="video") info+=L"   •   "+upper(values.value("codec",""));
        info+=L"   •   "+summary(values,J::object());
        if(values.value("target",0.)>0)
            info+=L"   •   "+val(values,"target")+L" MiB";
        return info;
    }

    void selectPreset(const Preset &entry) {
        presetId=entry.id;
        opts=presetValues=entry.options;
        unfinished=nullptr;
    }

    Step editPreset(Step back, const Preset &start, bool editing=false) {
        auto sets=catalog();
        auto current=find_if(sets.begin(),sets.end(),[&](const Preset &s){return s.id==start.id;});
        int initial=int(current-sets.begin());
        if(current==sets.end()) sets.push_back(start);
        vector<w> labels;
        for(const auto &entry:sets) labels.push_back(entry.label);
        J draft;
        for(;;) {
            Controls c(editing?T(L"ویرایش پریست",L"Edit preset"):T(L"پریست تازه",L"New preset"),
                       kindName(kind)+T(L"   •   ذخیرهٔ تنظیمات بدون تبدیل فایل",L"   •   Save settings without converting files"),start.options);
            auto &f=c.f;
            f.data["presetBase"]=initial;
            f.combo("presetBase",T(L"شروع از پریست",L"Start from"),labels);
            f.tip("presetBase",T(L"از هر پریست آماده یا شخصی شروع کنید. تغییر الگو، تمام تنظیمات تبدیل این صفحه را جایگزین می‌کند.",
                                 L"Choose a built-in or saved template. Changing it replaces the conversion settings below."));
            f.inlineHelp("presetBase",T(L"با انتخاب الگو، همهٔ تنظیمات پایین دوباره بارگذاری می‌شوند. نام و تیک پیش‌فرض باقی می‌مانند.",
                                        L"Switching templates reloads all settings below. The name and default choice stay yours."));
            f.data["name"]=start.name;
            f.edit("name",T(L"نام پریست",L"Preset name"));
            f.data["default"]=editing && start.id==defaultId();
            f.check("default",T(L"پیش‌فرض برای این نوع رسانه",L"Default for this media type"));
            f.tip("default",T(L"این پریست هنگام تبدیل بعدی همین نوع رسانه انتخاب می‌شود.",
                              L"Start the next conversion of this media type with this preset."));
            f.group(T(L"تنظیمات تبدیل",L"Conversion settings"));
            parameters(c);
            f.okText=editing?T(L"ذخیرهٔ تغییرات",L"Save changes"):T(L"ذخیرهٔ پریست",L"Save preset");
            f.backButton=true;
            if(draft.is_object()) f.data=draft;
            int loaded=f.data.at("presetBase").get<int>();
            f.onChoice=[&](int) {
                int i=int(SendMessageW(f.fields.front().box,CB_GETCURSEL,0,0));
                if(i<0 || i>=int(sets.size()) || i==loaded) return;
                loaded=i;
                c.load(sets[i].options);
            };
            if(!f.run(730)) return Step::Stop;
            if(f.result==13) return back;
            draft=f.data;
            auto key=presetName(draft);
            if(key.empty()) {
                errorbox(T(L"یک نام کوتاه برای پریست وارد کنید.",L"Enter a short preset name."));
                continue;
            }
            auto value=start.options;
            if(!c.collect(value)) continue;
            auto &saved=library();
            if(saved.contains(key) && !(editing && key==start.name) &&
               !ask(T(L"پریست شخصی هم‌نام جایگزین شود؟",L"Replace the existing personal preset?"))) continue;
            string id="saved:"+key;
            saved[key]=value;
            if(draft.value("default",false)) setDefault(id);
            else if(defaultId()==id) setDefault("");
            selectPreset({id,key,{}, {},value});
            if(savePrefs())
                exportNotice=T(L"پریست ذخیره شد   •   ",L"Preset saved   •   ")+wide(key);
            else exportNotice=T(L"پریست فقط برای این اجرا در دسترس است.",L"Preset available only for this session.");
            return Step::Presets;
        }
    }

    Step presets() {
        auto sets=catalog();
        const auto def=defaultId();
        vector<w> labels,descriptions;
        int initial=0;
        for(int i=0;i<int(sets.size());++i) {
            auto &entry=sets[i];
            if(!suggestion.empty() ? entry.id=="base:"+suggestion :
               !presetId.empty() ? entry.id==presetId : entry.id==def) initial=i;
            w title=(entry.id==def ? L"★  " : L"")+entry.label;
            w note=entry.note.empty()?describe(entry.options):entry.note;
            if(entry.id==presetId && (unfinished.is_object() || opts!=presetValues)) {
                title+=T(L"  •  ویرایش موقت",L"  •  Draft");
                note=unfinished.is_object()?T(L"در بخش پیشرفته، مقدار ناتمام را اصلاح کنید.",L"Correct the incomplete field in Advanced."):describe(opts);
            }
            labels.push_back(title);
            descriptions.push_back(note);
        }
        Form f(T(L"پریست تبدیل",L"Conversion presets"),exportNotice.empty()?countText():exportNotice);
        exportNotice.clear();
        f.data["preset"]=initial;
        f.combo("preset",T(L"پریست آماده یا شخصی",L"Built-in or saved preset"),labels,std::move(descriptions));
        f.tip("preset",T(L"برای ساخت کپی قابل ویرایش، یک الگو انتخاب کنید و «پریست تازه» را بزنید.",
                         L"Select a template and choose New preset for an editable copy."));
        vector<w> actions{
            T(L"استفاده برای تبدیل",L"Use for conversion"),T(L"ویرایش پریست شخصی",L"Edit custom preset"),
            T(L"تغییر نام",L"Rename"),T(L"تعیین پیش‌فرض",L"Set as default"),T(L"ورود JSON",L"Import JSON"),
            T(L"صدور JSON",L"Export JSON"),T(L"حذف پریست شخصی",L"Delete custom preset"),T(L"بازنشانی پیش‌فرض",L"Reset default")};
        f.combo("action",T(L"کار بعدی",L"Next step"),actions,{
            T(L"«پیشرفته» تنظیمات همین تبدیل را تغییر می‌دهد. «پریست تازه» یک کپی قابل استفادهٔ مجدد می‌سازد.",
              L"Advanced adjusts this conversion. New preset saves a reusable copy."),
            T(L"پریست شخصی را ویرایش کنید. از پریست آماده فقط کپی ساخته می‌شود.",L"Edit a saved preset. Built-ins open as a new copy."),
            T(L"پریست شخصی را از فهرست بالا انتخاب کنید.",L"Choose a custom preset above."),
            T(L"این گزینه برای تبدیل بعدی همین نوع رسانه انتخاب می‌شود.",L"Select this preset next time for this media type."),
            T(L"تنظیمات فایل را پیش از ذخیره مرور کنید.",L"Review the imported settings before saving them."),
            T(L"نسخهٔ ثبت‌شده را بدون تغییرات موقت صادر کنید.",L"Export the saved settings without temporary edits."),
            T(L"فقط پریست شخصی حذف می‌شود. فایل‌ها تغییر نمی‌کنند.",L"Only custom presets can be deleted. Media files stay unchanged."),
            T(L"انتخاب پیش‌فرض این گروه پاک می‌شود. پریست‌ها باقی می‌مانند.",L"Clear the default selection without deleting any presets.")});
        f.tip("action",T(L"دکمهٔ اصلی با انتخاب شما تغییر می‌کند. عملیات مدیریت روی نسخهٔ ذخیره‌شده انجام می‌شود.",
                         L"The main button follows your selection. Management actions use saved settings."));
        if(type()=="music" && (!pack() || !contains(cap.at("audio"),"mp3")))
            f.help(T(L"برای پریست‌های MP3 به مرحلهٔ قبل برگردید و بستهٔ تکمیلی را در «مدیریت کدک‌ها» فعال کنید.",
                     L"To use MP3 presets, go back and enable the extended engine in Codecs."),60);
        auto button=[&](int pos,int action)->w {
            const auto &entry=sets.at(pos);
            if(action==0) {
                const auto &values=entry.id==presetId?opts:entry.options;
                if((entry.id==presetId && unfinished.is_object()) || values.value("audioCopy",false))
                    return T(L"تنظیمات تبدیل",L"Adjust settings");
                return T(L"مرور تبدیل",L"Review conversion");
            }
            if(action==1 && entry.name.empty()) return T(L"ساخت کپی",L"Create copy");
            return actions.at(action);
        };
        f.okText=button(initial,0);
        f.onChoice=[&](int) {
            int index=int(SendMessageW(f.fields[0].box,CB_GETCURSEL,0,0));
            int action=int(SendMessageW(f.fields[1].box,CB_GETCURSEL,0,0));
            if(index<0 || action<0) return;
            SetWindowTextW(f.ok,button(index,action).c_str());
            EnableWindow(f.ok,!sets[index].name.empty() || (action!=2 && action!=6));
            InvalidateRect(f.ok,nullptr,FALSE);
        };
        f.second=T(L"پیشرفته",L"Advanced");
        f.extraText=T(L"پریست تازه",L"New preset");
        f.backButton=true;
        if(!f.run(710))return Step::Stop;
        suggestion.clear();
        const auto &entry=sets.at(f.data.at("preset").get<int>());
        if(presetId!=entry.id) selectPreset(entry);
        if(f.result==13) return Step::Source;
        if(f.result==11) return Step::Advanced;
        const auto &key=entry.name;
        int action=f.data.at("action").get<int>();
        if(f.result==15 || action==1) {
            if(f.result==15 || key.empty()) return createFromCurrent(Step::Presets);
            return editPreset(Step::Presets,entry,true);
        }
        if(action==0) {
            if(unfinished.is_object() || opts.value("audioCopy",false)) return Step::Advanced;
            reviewBack=Step::Presets;
            return Step::Plan;
        }
        auto &saved=library();
        if((action==2||action==6) && key.empty()) {
            errorbox(T(L"ابتدا یک پریست شخصی انتخاب کنید.",L"Choose a custom preset first."));
            return Step::Presets;
        }
        if(action==2) {
            Form rename(T(L"تغییر نام پریست",L"Rename preset"),countText());
            rename.data["name"]=key;
            rename.edit("name",T(L"نام تازه",L"New name"));
            rename.okText=T(L"تغییر نام",L"Rename");
            rename.backButton=true;
            if(!rename.run()) return Step::Stop;
            if(rename.result==13) return Step::Presets;
            auto name=presetName(rename.data);
            if(name.empty() || (name!=key && saved.contains(name))) {
                errorbox(T(L"نام معتبر و تازه وارد کنید.",L"Choose an unused name."));
                return Step::Presets;
            }
            if(name==key) return Step::Presets;
            saved[name]=entry.options;
            saved.erase(key);
            presetId="saved:"+name;
            if(def==entry.id) setDefault(presetId);
            savePrefs();
        } else if(action==3) {
            setDefault(entry.id);
            savePrefs();
        } else if(action==4) {
            auto paths=pickFiles(mainWin);
            if(!paths.empty()) {
                error_code ec;
                J file=fs::file_size(paths[0],ec)<65536 && !ec?readCfg(paths[0]):J::object();
                if(val(file,"kind")!=wide(type()) || !file.contains("options") || !file["options"].is_object())
                    errorbox(T(L"نوع رسانه یا قالب پریست ناسازگار است.",L"Preset type or format does not match."));
                else return editPreset(Step::Presets,{"import",utf(val(file,"name",fs::path(paths[0]).stem().wstring())),
                         T(L"فایل واردشده",L"Imported preset"),{},sanitize(file["options"],type())});
            }
        } else if(action==5) {
            auto paths=pickFiles(mainWin,false,false,L"MediaClean-Convert.json");
            if(!paths.empty()) exportNotice=exportJson(paths[0],J{{"kind",type()},{"name",key},{"options",entry.options},{"version",1}});
        } else if(action==6 && ask(T(L"این پریست حذف شود؟",L"Delete this preset?"))) {
            saved.erase(key);
            if(def==entry.id) setDefault("");
            presetId.clear();
            savePrefs();
        } else if(action==7) {
            setDefault("");
            presetId.clear();
            savePrefs();
        }
        return Step::Presets;
    }
    Step createFromCurrent(Step back) {
        if(unfinished.is_object()) return Step::Advanced;
        if(opts!=presetValues)
            return editPreset(back,{"draft",{},T(L"تنظیمات فعلی",L"Current settings"),{},opts});
        return editPreset(back,{presetId,{}, {}, {},opts});
    }
    void parameters(Controls &c) {
        auto &f=c.f;
        auto addSizes=[&] {
            f.group(T(L"ابعاد با حفظ تناسب",L"Fit within bounds"));
            auto tip=T(L"صفر یعنی بدون محدودیت. تصویر کوچک‌تر بزرگ نمی‌شود.",L"Zero is unrestricted. Smaller sources are never enlarged.");
            c.number("width",T(L"حداکثر عرض • پیکسل",L"Max width • pixels"),0,16384,tip);
            c.number("height",T(L"حداکثر ارتفاع • پیکسل",L"Max height • pixels"),0,16384,tip);
        };
        auto quality=T(L"۱ تا ۱۰۰ • عدد بالاتر کیفیت و معمولاً حجم را افزایش می‌دهد.",L"1–100 • Higher values usually improve quality and increase size.");
        auto targetTip=T(L"صفر یعنی بدون سقف. حجم پس از تولید بررسی می‌شود و فایل بزرگ‌تر تحویل نمی‌شود.",L"0 for no limit. No oversized file is published.");
        if(type()=="image") {
            Choices formats;
            for(auto &v:cap.at("image")) formats.push_back({v.get<string>(),upper(v.get<string>())});
            c.combo("format",T(L"فرمت تصویر",L"Image format"),formats,T(L"برای شفافیت از PNG، AVIF یا WebP استفاده کنید.",L"Choose PNG, AVIF or WebP for transparency."));
            c.number("quality",T(L"کیفیت • ۱ تا ۱۰۰",L"Quality • 1–100"),1,100,quality);
            c.check("lossless",T(L"WebP بدون اتلاف",L"Lossless WebP"),T(L"PNG همیشه بدون اتلاف است.",L"PNG is always lossless."));
            c.check("icc",T(L"حفظ پروفایل رنگ ICC",L"Carry ICC color profile"),T(L"برای نمایش درست رنگ‌ها، این گزینه را روشن بگذارید.",L"Recommended for accurate colors."));
            c.check("flatten",T(L"اجازهٔ پس‌زمینهٔ سفید در JPEG",L"Allow white matte in JPEG"),T(L"JPEG شفافیت را حفظ نمی‌کند.",L"JPEG drops transparency."));
            c.check("still",T(L"اجازهٔ خروجی فقط از فریم اول",L"Allow only the first frame"),T(L"با این انتخاب، حرکت تصویر حذف می‌شود.",L"Animated sources become still images."));
            addSizes();
        } else if(type()=="music") {
            c.combo("format",T(L"فرمت و کدک",L"Format & codec"),{{"mp3",L"MP3"},{"m4a",L"M4A  •  AAC"},{"opus",L"Opus"},{"flac",L"FLAC"},{"wav",L"WAV  •  PCM"}},
                    T(L"FLAC و WAV برای حفظ کیفیت مناسب‌اند. تبدیل فایل فشرده جزئیات از دست رفته را برنمی‌گرداند.",L"FLAC and PCM cannot recover lost detail from a lossy source."));
            c.check("audioCopy",T(L"کپی جریان صوتی",L"Copy source stream"),T(L"فقط برای کدک سازگار با مقصد. تنظیمات کیفیت در این حالت نادیده گرفته می‌شود.",L"Compatible containers only. Quality settings are ignored."));
            c.number("bitrate",T(L"بیت‌ریت • kbps",L"Bitrate • kbps"),16,512,T(L"برای MP3 از ۳۲ تا ۳۲۰. در FLAC و WAV کاربرد ندارد.",L"32–320 for MP3. Ignored for FLAC and WAV."));
            c.check("vbr",T(L"بیت‌ریت متغیر",L"Variable bitrate"),T(L"برای MP3 و AAC از کیفیت متغیر استفاده می‌شود. سقف حجم اولویت دارد.",L"Quality-based MP3 and AAC. A size ceiling takes priority."));
            c.number("quality",T(L"کیفیت متغیر • ۱ تا ۱۰۰",L"VBR quality • 1–100"),1,100,quality);
            f.inlineHelp("quality",T(L"در MP3 متغیر، ۱۰۰ معادل V0 و ۸۰ معادل V2 است. با سقف حجم صفر، کیفیت متغیر جای بیت‌ریت ثابت را می‌گیرد.",
                                     L"For MP3 VBR, 100 selects V0 and 80 selects V2. With no size limit, variable quality overrides the fixed bitrate."));
            Choices rates{{"0",T(L"خودکار",L"Auto")}};
            for(auto hz:{8000,12000,16000,22050,24000,32000,44100,48000,88200,96000,192000})
                rates.push_back({to_string(hz),to_wstring(hz)+L" Hz"});
            c.combo("rate",T(L"نرخ نمونه‌برداری",L"Sample rate"),rates,T(L"نرخ‌های بالاتر از ۴۸ هزار برای MP3 و Opus مناسب نیستند.",L"Use 48 kHz or lower for MP3 and Opus."));
            c.combo("channels",T(L"کانال",L"Channels"),{{"0",T(L"خودکار",L"Auto")},{"1",L"Mono"},{"2",L"Stereo"}},
                    T(L"مونو یک کانال و استریو دو کانال است.",L"Mono uses one channel. Stereo uses two."));
            c.combo("depth",T(L"عمق بیت • WAV و FLAC",L"PCM depth • WAV and FLAC"),{{"16",L"16 bit"},{"24",L"24 bit"},{"32",L"32 bit • WAV"}},
                    T(L"عمق بیشتر به فضای بیشتری نیاز دارد.",L"Higher bit depths need more space."));
        } else {
            c.combo("format",T(L"ظرف ویدئو",L"Container"),{{"mp4",L"MP4"},{"mkv",L"MKV"},{"webm",L"WebM"}},
                    T(L"برای WebM از VP9 یا AV1 و صدای Opus استفاده کنید.",L"WebM works with VP9 or AV1 and Opus."));
            Choices encoders;
            for(auto &v:cap.at("video")) {
                string key=v.get<string>();
                encoders.push_back({key,key=="copy"?T(L"کپی بدون تبدیل",L"Stream copy"):upper(key)});
            }
            c.combo("codec",T(L"کدک تصویر",L"Video codec"),encoders,T(L"کپی بدون تبدیل، تنظیم اندازه و فریم و حجم را نمی‌پذیرد.",L"Copy does not allow resizing, FPS or a size cap."));
            c.number("crf",T(L"کیفیت ثابت • CRF",L"Constant quality • CRF"),0,51,T(L"کمتر یعنی کیفیت بیشتر. مقادیر ۱۸ تا ۲۸ نقطهٔ شروع خوبی برای H.264 هستند.",L"Lower is better. Start with 18–28 for H.264."));
            c.number("bitrate",T(L"بیت‌ریت تصویر • kbps",L"Video bitrate • kbps"),0,200000,T(L"صفر یعنی استفاده از CRF. سقف حجم اولویت دارد.",L"0 uses CRF. The target size takes precedence."));
            c.number("fps",T(L"فریم در ثانیه",L"Frames per second"),0,240,T(L"صفر نرخ منبع را نگه می‌دارد.",L"0 keeps the source rate."));
            Choices accelerators{{"cpu",L"CPU"}};
            if(!cap.at("hardware").empty()) accelerators.push_back({"auto",T(L"آزمون GPU و بازگشت به CPU",L"Try GPU then CPU")});
            for(string key:{"nvenc","qsv","amf"}) for(auto &v:cap.at("hardware"))
                if(v.get<string>().find("_"+key)!=string::npos) {accelerators.push_back({key,upper(key)});break;}
            c.combo("hardware",T(L"شتاب سخت‌افزاری",L"Acceleration"),accelerators,
                    T(L"پیش از تبدیل، توانایی کدگذار با یک فریم آزمایشی سنجیده می‌شود.",L"A synthetic frame tests the encoder before use."));
            Choices sounds{{"copy",T(L"کپی صوت",L"Copy audio")},{"off",T(L"بی‌صدا",L"Mute")}};
            if(pack()){sounds.push_back({"aac",L"AAC"});sounds.push_back({"opus",L"Opus"});}
            c.combo("sound",T(L"مسیرهای صوتی",L"Audio tracks"),sounds,T(L"کپی برای حفظ صدای اصلی، تبدیل برای سازگاری بیشتر یا حجم کمتر.",L"Copy retains source audio. Encode for compatibility or smaller files."));
            c.number("audioK",T(L"بیت‌ریت صوت • kbps",L"Audio bitrate • kbps"),16,512,T(L"برای هر مسیر صوتی که تبدیل می‌شود.",L"Applies to each encoded track."));
            c.check("subs",T(L"حفظ زیرنویس‌های سازگار",L"Keep compatible subtitles"),T(L"اگر زیرنویس سازگار نباشد، تبدیل متوقف می‌شود.",L"Fails on incompatible subtitle types."));
            c.check("chapters",T(L"انتقال فصل‌ها",L"Transfer chapters"),T(L"فصل‌ها ممکن است نام یا توضیح داشته باشند. حذف تگ‌ها و پاک‌سازی عمیق آن‌ها را کنار می‌گذارند. در حالت پروفایل، حفظ فصل‌ها باید آنجا هم روشن باشد.",L"Chapter titles can carry private information. Strip and Deep remove them. Profile must also allow chapters when applied."));
            c.check("hdr",T(L"اجازهٔ تبدیل ۸ بیتی HDR",L"Allow 8-bit HDR conversion"),T(L"رنگ و دامنهٔ روشنایی ممکن است تغییر کند. برای حفظ، کپی را برگزینید.",L"Color or dynamic range can change. Use copy to preserve HDR."));
            addSizes();
        }
        f.group(T(L"حجم و متادیتا",L"Size and metadata"));
        c.number("target",T(L"سقف هر فایل • MiB",L"Maximum per file • MiB"),0,500000,targetTip);
        c.combo("speed",T(L"سرعت کدگذاری",L"Encoding speed"),{{"fast",T(L"سریع",L"Fast")},{"medium",T(L"متعادل",L"Balanced")},{"slow",T(L"آهسته",L"Slow")}},
                T(L"در کدک‌های پشتیبانی‌شده، سرعت کمتر ممکن است حجم را بهبود دهد.",L"Slower encoding can improve compression on supported codecs."));
        c.combo("metadata",T(L"متادیتای خروجی",L"Output metadata"),
                {{"transfer",T(L"انتقال تگ‌های سازگار",L"Transfer compatible tags")},{"strip",T(L"حذف هنگام تبدیل",L"Strip while converting")},
                 {"profile",T(L"اجرای تنظیمات پاک‌سازی",L"Apply cleaning rules")},{"deep",T(L"پاک‌سازی عمیق",L"Deep clean")}},
                T(L"انتقال متادیتا ممکن است اطلاعات خصوصی را حفظ کند. پاک‌سازی عمیق، خروجی مشکوک را متوقف می‌کند.",L"Transfer can retain private data. Deep clean blocks unverified outputs."));
        f.help(T(L"سقف صفر یعنی آزاد. برای حفظ دقیق تگ‌های اختصاصی یا اطلاعات HDR، سازگاری فرمت خروجی را بررسی کنید.",
                 L"Zero removes the ceiling. Check format compatibility for private tags and HDR."),55);
    }
    Step advanced() {
        Controls c(T(L"تنظیمات تبدیل",L"Conversion settings"),countText(),opts);
        parameters(c);
        auto &f=c.f;
        f.okText=T(L"مرور تبدیل",L"Review conversion");
        f.second=T(L"ساخت پریست از این تنظیمات",L"Save these settings as a preset");
        f.backButton=true;
        if(unfinished.is_object()) f.data=unfinished;
        if(!f.run(730)) return Step::Stop;
        const bool back=f.result==13;
        // Back must never block on an unfinished number. Keep the form draft
        // local until the user either corrects it or chooses another preset.
        if(!c.collect(opts,!back)) {
            unfinished=std::move(f.data);
            return back ? Step::Presets : Step::Advanced;
        }
        unfinished=nullptr;
        if(back) return Step::Presets;
        if(f.result==11) return createFromCurrent(Step::Advanced);
        reviewBack=Step::Advanced;
        return Step::Plan;
    }

    void advance(Step step, const J &plan=J()) {
        while(step!=Step::Stop) {
            if(step==Step::Source) step=source();
            else if(step==Step::Presets) step=presets();
            else if(step==Step::Advanced) step=advanced();
            else if(step==Step::Review) step=review(plan);
            else step=begin("convertPlan");
        }
    }
    w summary(const J &opts,const J &report) const {
        auto format=opts.value("format","");
        w text;
        if(type()=="image"){
            if(format=="png" || (format=="webp" && opts.value("lossless",false)))
                text=T(L"بدون اتلاف",L"Lossless");
            else text=T(L"کیفیت ",L"Quality ")+val(opts,"quality")+L" / 100";
        } else if(type()=="video"){
            if(opts.value("codec","")=="copy")text=T(L"کپی تصویر",L"Copy video");
            else if(opts.value("target",0.)>0)text=T(L"بیت‌ریت خودکار",L"Auto bitrate");
            else if(opts.value("bitrate",0)>0)text=val(opts,"bitrate")+L" kbps";
            else text=L"CRF "+val(opts,"crf");
            if(opts.value("fps",0))text+=L"   •   "+val(opts,"fps")+L" fps";
            auto sound=opts.value("sound","");
            text+=L"   •   "+(sound=="off"?T(L"بی‌صدا",L"Mute"):sound=="copy"?T(L"کپی صدا",L"Copy audio"):upper(sound));
        } else {
            if(opts.value("audioCopy",false))return T(L"کپی جریان صوتی",L"Audio stream copy");
            if(format=="flac" || format=="wav")text=val(opts,"depth")+L" bit";
            else if(opts.value("target",0.)>0)text=T(L"بیت‌ریت خودکار",L"Auto bitrate");
            else if(format=="mp3" && !val(report,"mp3Mode").empty()) text=val(report,"mp3Mode");
            else if(opts.value("vbr",false) && format!="opus")text=L"VBR "+val(opts,"quality")+L" / 100";
            else text=val(opts,"bitrate")+L" kbps";
            if(opts.value("rate",0)>0)text+=L"   •   "+val(opts,"rate")+L" Hz";
        }
        if(opts.value("width",0)>0)text+=L"   •   W ≤ "+val(opts,"width");
        if(opts.value("height",0)>0)text+=L"   •   H ≤ "+val(opts,"height");
        return text;
    }
    Step review(const J &report) {
        Form f(T(L"مرور تبدیل",L"Conversion review"),countText()+L"   •   "+
               upper(opts.at("format").get<string>())+L"   •   "+val(report,"encoder"));
        f.backButton=true;
        if(presetValues!=opts)
            f.help(T(L"تغییرات فقط برای این تبدیل است. برای استفادهٔ مجدد، در «پیشرفته» دکمهٔ ساخت پریست را بزنید.",L"Unsaved preset changes apply to this conversion only. Save as preset in Advanced to reuse them."),58);
        int errors=report.value("errors",0);
        if(errors) {
            w message;
            for(auto &entry:report.at("issues"))message+=str(entry)+L"\n";
            f.data["issues"]=utf(message);
            f.edit("issues",T(L"موارد ناسازگار",L"Incompatible items"),170,7);
            f.okText=T(L"اصلاح تنظیمات",L"Adjust settings");
            if(!f.run(720)) return Step::Stop;
            return f.result==13 ? Step::Presets : Step::Advanced;
        }
        w text=T(L"حجم ورودی   ",L"Input size   ")+sizeStr(report.value("sourceBytes",0.));
        if(report.value("known",0)==int(ids.size())) text+=T(L"     •     برآورد خروجی   ",L"     •     Estimated   ")+sizeStr(report.value("estimate",0.));
        else text+=T(L"    •    برای برآورد بهتر، نمونه بگیرید.",L"    •    Compare a sample to estimate size.");
        if(opts.value("target",0.)>0.) text+=L"\n"+T(L"سقف هر فایل   ",L"Per-file ceiling   ")+fmt(opts.value("target",0.),3)+L" MiB";
        f.help(summary(opts,report)+L"\n"+text,86);
        if(type()=="video" && opts.value("codec","")!="copy" && report.value("remux",0))
            f.help(T(L"کدک بعضی ورودی‌ها با ظرف مقصد سازگار است. اگر تغییر اندازه نمی‌خواهید کپی بدون تبدیل را هم بررسی کنید.",
                     L"Some video tracks may fit without encoding. Consider stream copy when resizing is unnecessary."),64);
        auto metadata=opts.value("metadata","transfer");
        w policyName=metadata=="transfer"?T(L"انتقال تگ‌های سازگار",L"Transfer compatible tags"):
                     metadata=="strip"?T(L"حذف هنگام تبدیل",L"Strip during conversion"):
                     metadata=="profile"?T(L"اجرای پروفایل پاک‌سازی",L"Apply cleaning rules"):T(L"پاک‌سازی عمیق",L"Deep clean");
        f.group(T(L"متادیتا     •     ",L"Metadata     •     ")+policyName);
        f.help(T(L"تبدیل ممکن است کیفیت، رنگ و سازگاری تگ‌ها را تغییر دهد. برای فایل‌های حساس، انتقال تگ‌ها را غیرفعال و پاک‌سازی عمیق را انتخاب کنید.",
                 L"Encoding may affect quality, color and tags. For sensitive media, choose Deep clean instead of transferring tags."),67);
        f.help((zip?L"ZIP     •     ":L"")+(targetFolder.empty()?T(L"پوشهٔ Metadata Cleaned کنار ورودی",L"Metadata Cleaned beside input"):targetFolder),52);
        f.combo("action",T(L"مرحلهٔ بعد",L"Next step"),{T(L"تبدیل این گروه",L"Convert this group"),T(L"مقایسهٔ نمونه از اولین فایل",L"Compare first-file sample"),
                    T(L"انتخاب پریست دیگر",L"Choose another preset"),T(L"بازگشت به انتخاب گروه",L"Back to input group")});
        f.tip("action",T(L"مقایسه از تصویر کامل یا شش ثانیهٔ اول استفاده می‌کند. در پوشهٔ مقصد چیزی نمی‌نویسد.",L"Compare a still image or the first six seconds without writing to the output folder."));
        f.okText=T(L"ادامه",L"Continue")+L"  ·  "+to_wstring(ids.size());
        if(reviewBack!=Step::Advanced) f.second=T(L"پیشرفته",L"Advanced");
        if(!f.run(720)) return Step::Stop;
        if(f.result==13) return reviewBack;
        if(f.result==11) return Step::Advanced;
        int action=f.data["action"].get<int>();
        if(action==0) return begin("convert");
        if(action==1) return begin("convertSample");
        return action==2?Step::Presets:Step::Source;
    }
public:
    bool fromConversion() const { return returnFromCodecs; }
    void closeFromCodecs() { returnFromCodecs=false; }
    void start(const string &intent) {
        reply=nullptr;
        kind.clear();
        returnFromCodecs=false;
        presetId.clear();
        unfinished=nullptr;
        sourceIds=chosen();suggestion=intent;zip=cfg.value("zip",false);targetFolder=dest;
        if(sourceIds.empty()) {
            toast(T(L"ابتدا فایل، پوشه یا ZIP را به صف اضافه کنید.",L"Add files, a folder or ZIP first."));return;
        }
        call({{"op","convertInfo"},{"ids",sourceIds}});
    }
    void resumeAfterCodecs() {
        if(!returnFromCodecs) return;
        returnFromCodecs=false;
        // Fetch capabilities again even after disabling or unlinking.
        call({{"op","convertInfo"},{"ids",sourceIds}});
    }
    void receive(const J &message){reply=message;}
    void idle(){
        if(!reply.is_object())return;
        J data=std::move(reply);
        reply=nullptr;
        auto event=data.value("event","");
        if(event=="convertInfo"){
            if(cap!=data.at("capabilities")) unfinished=nullptr;
            groups=data.at("groups");cap=data.at("capabilities");ignored=data.value("ignored",0);
            advance(Step::Source);
        } else if(event=="convertPlan")advance(Step::Review,data);
        else if(event=="convertSample"){SampleViewer(data).show();advance(Step::Plan);}
    }
};
static Workspace workspace;
} // namespace conversion

static void conversionPanel(){conversion::workspace.start("");}
static void conversionSuggest(const string &preset){conversion::workspace.start(preset);}
static void conversionReply(const J &data){conversion::workspace.receive(data);}
static void conversionIdle(){conversion::workspace.idle();}
static void resumeConversionAfterCodecs(){conversion::workspace.resumeAfterCodecs();}
