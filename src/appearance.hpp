// RGB swatches are shared by both color menus. A profile stores the selected
// colors, not indices into a mutable list of recent choices.
namespace appearance {
static w hexName(int color) {
    wchar_t text[8];
    swprintf(text, 8, L"#%06X", unsigned(color) & 0xffffff);
    return text;
}
static int parseHex(const w &s) {
    size_t i = !s.empty() && s.front() == L'#';
    if (s.size() != i + 6) return -1;
    int value = 0;
    for (; i < s.size(); ++i) {
        wchar_t ch = s[i];
        int digit = ch >= L'0' && ch <= L'9' ? ch-L'0' :
                    ch >= L'A' && ch <= L'F' ? ch-L'A'+10 :
                    ch >= L'a' && ch <= L'f' ? ch-L'a'+10 : -1;
        if (digit < 0) return -1;
        value = value*16 + digit;
    }
    return value;
}
static void remember(const J &profile) {
    auto &recent = settings["recentColors"];
    if (!recent.is_array()) recent = J::array();
    auto add = [&](int rgb) {
        if (rgb < 0) return;
        auto it = find(recent.begin(),recent.end(),rgb);
        if (it != recent.end()) recent.erase(it);
        recent.insert(recent.begin(), J(rgb));
        if (recent.size() > 16) recent.erase(recent.end()-1);
    };
    add(profile.value("baseTone", -1));
    int accent = profile.value("accent", 0);
    if (accent > 3) add(accent & 0xffffff);
}
static void themeMenu(Form &f) {
    f.combo("theme", T(L"پوسته", L"Appearance"), {
        T(L"تاریک", L"Dark"), T(L"روشن", L"Light"), T(L"ویندوز", L"Windows"),
        T(L"کنتراست بالا", L"High contrast"), T(L"تاریک نئونی ملایم", L"Soft neon dark"),
        T(L"کاغذی گرم", L"Warm paper")});
    auto &swatches = f.swatches["theme"];
    for (int i=0; i<6; ++i) swatches.push_back(palette(i,darkPalette(i),0,-1).panel);
}
struct ColorMenu {
    vector<int> values;
    bool secondary;
    string key;
    int selected = 0;

    ColorMenu(Form &f, const J &profile, bool accent) : secondary(accent), key(accent?"accentIndex":"baseIndex") {
        int current = secondary ? profile.value("accent",0) : profile.value("baseTone",-1);
        int theme = profile.value("theme",0);
        bool dark = darkPalette(theme);
        vector<w> names;
        auto &chips = f.swatches[key];
        auto option = [&](w name, int value) {
            if (find(values.begin(),values.end(),value)!=values.end()) return;
            if (current==value) selected = int(values.size());
            names.push_back(std::move(name));
            values.push_back(value);
            Theme p = palette(theme,dark,secondary?value:0,secondary?-1:value);
            chips.push_back((secondary ? value>3 : value>=0) ? RGB24(value & 0xffffff)
                            : secondary ? p.accent : p.bg);
        };
        option(T(L"پیش‌فرض پوسته",L"Theme default"),secondary?0:-1);
        if (secondary) {
            option(T(L"آبی",L"Blue"),1);
            option(T(L"بنفش",L"Violet"),2);
            option(T(L"کهربایی",L"Amber"),3);
        } else {
            option(T(L"سرمه‌ای",L"Navy"),0x09152b);
            option(T(L"جنگلی",L"Forest"),0x0E211C);
            option(T(L"آلویی",L"Plum"),0x23142B);
            option(T(L"زغالی",L"Graphite"),0x171819);
        }
        if (settings.contains("recentColors"))
            for (const auto &v:settings["recentColors"]) {
                int rgb = v.get<int>();
                option(hexName(rgb),secondary?customAccent(rgb):rgb);
            }
        option(hexName(current),current);
        f.data[key] = selected;
        f.combo(key,secondary ? T(L"رنگ دوم • دکمه‌ها",L"Accent • actions")
                             : T(L"رنگ اول • زمینه",L"Base • background"),std::move(names));
    }
    int read(const J &data) const { return values.at(data.at(key).get<size_t>()); }
};
static void choose(HWND parent, HWND edit, int initial) {
    COLORREF colors[16]{};
    int i = 0;
    if (settings.contains("recentColors"))
        for (const auto &v:settings["recentColors"]) colors[i++]=cr(v.get<int>());
    int typed = parseHex(editorValue(edit));
    CHOOSECOLORW cc{sizeof(cc)};
    cc.hwndOwner = parent;
    cc.Flags = CC_RGBINIT | CC_FULLOPEN;
    cc.rgbResult = cr(typed < 0 ? initial : typed);
    cc.lpCustColors = colors;
    if (ChooseColorW(&cc)) SetWindowTextW(edit,hexName(cr(cc.rgbResult)).c_str());
}
// Work on a draft. A cancelled subdialog does not change preferences or the
// main window. The preview uses the same contrast correction as the app.
static bool editor(J &profile, bool fromSettings) {
    J next = profile;
    for (;;) {
        Form f(T(L"رنگ‌های پوسته",L"Theme colors"),
               T(L"رنگ را از فهرست یا دکمهٔ … انتخاب کنید یا کد شش‌رقمی وارد کنید.",
                 L"Pick a swatch, use … for the color picker or enter a six-digit hex code."),next);
        f.backButton = fromSettings;
        if (fromSettings) f.okText=T(L"اعمال در تنظیمات",L"Use in Preferences");
        themeMenu(f);
        ColorMenu base(f,next,false);
        f.choose("baseHex",T(L"رنگ دلخواه زمینه  •  #RRGGBB",L"Custom background  •  #RRGGBB"));
        ColorMenu accent(f,next,true);
        f.choose("accentHex",T(L"رنگ دلخواه دکمه‌ها  •  #RRGGBB",L"Custom accent  •  #RRGGBB"));
        f.help({},100);
        f.fields.back().key = "illustration";
        f.help(T(L"رنگ دلخواه جای انتخاب فهرست را می‌گیرد. پس از ذخیره، ۱۶ رنگ آخر در هر دو فهرست می‌مانند. روشنایی برای خوانایی تنظیم می‌شود. پوستهٔ کنتراست بالا رنگ ثابت دارد.",
                 L"Custom codes override swatches. The 16 last saved colors appear in both lists. Brightness adapts for contrast. High contrast uses fixed colors."),70);

        auto box = [&](const string &key) {
            for (const auto &field : f.fields) if (field.key == key) return field.box;
            return HWND(nullptr);
        };
        auto selection = [&](const string &key) {
            return max(0,int(SendMessageW(box(key),CB_GETCURSEL,0,0)));
        };
        auto preview = [&] {
            int t = selection("theme"), b = parseHex(editorValue(box("baseHex"))),
                a = parseHex(editorValue(box("accentHex")));
            return palette(t,darkPalette(t),
                           a<0 ? accent.values.at(selection(accent.key)) : customAccent(a),
                           b<0 ? base.values.at(selection(base.key)) : b);
        };
        f.illustration = [&](Canvas &c,Box area) {
            auto p = preview();
            c.box(area.pad(0,4),12,p.bg,p.border);
            Box panel = area.pad(10,14);
            c.box(panel,9,p.panel,p.border);
            int button = min(140,panel.d/3);
            Box action{fa ? panel.x+14 : panel.x+panel.d-button-14,panel.y+15,button,panel.h-30};
            c.box(action,9,p.accent);
            c.txt(action,T(L"ذخیره",L"Save"),p.btn,14,700);
            Box sample{panel.x+(fa?button+28:14),panel.y+7,panel.d-button-42,28};
            c.label(sample,T(L"پیش‌نمایش پوسته",L"Theme preview"),p.ink,15,600);
            sample.y+=28;
            c.label(sample,hexName(p.bg)+L"  ·  "+hexName(p.accent),p.accent,13,500);
        };
        f.onInput = [&](Field &field) {
            if (field.key==base.key) SetWindowTextW(box("baseHex"),L"");
            if (field.key==accent.key) SetWindowTextW(box("accentHex"),L"");
            InvalidateRect(f.body,nullptr,FALSE);
        };
        f.onBrowse = [&](Field &field) {
            auto p=preview();
            choose(f.hw,field.box,field.key=="baseHex" ? p.bg : p.accent);
        };
        if (!f.run(640) || f.result==13) return false;
        w background=val(f.data,"baseHex"), action=val(f.data,"accentHex");
        int b=parseHex(background), a=parseHex(action);
        if ((!background.empty() && b<0) || (!action.empty() && a<0)) {
            errorbox(T(L"رنگ را با شش رقم مانند ‎#48CFA2 وارد کنید یا کادر را خالی بگذارید.",
                       L"Use six hex digits such as #48CFA2 or leave the custom field empty."));
            next=f.data;
            next["baseTone"]=base.read(f.data);
            next["accent"]=accent.read(f.data);
            continue;
        }
        profile["theme"]=f.data["theme"];
        profile["baseTone"]=b<0 ? base.read(f.data) : b;
        profile["accent"]=a<0 ? accent.read(f.data) : customAccent(a);
        return true;
    }
}
} // namespace appearance
