#include "pre.hpp"
#include "native.hpp"
#include "draw.hpp"
#include "form.hpp"
static J settings = J::object(), cfg = J::object(), defaults = J::object(), profiles = J::object(),
         overrides = J::object(), info = J::object(), summary = J::object();
static J filterDraft;
static set<string> transientKeys;
static bool sendingExternal = false, downloadingCodecs = false;
static bool bridgeActive = false, bridgePending = false;
static w hoverHint;
static bool viewingOutput = false;
static string deferredPreset;
static w artPassword;
static void forgetArtPassword(){
    SecureZeroMemory(artPassword.data(),artPassword.size()*sizeof(wchar_t));
    artPassword.clear();
}
static set<int> staleDetails;
static bool openAfterRun = false, latestPublished = false;
static string filterProfile;
static map<int,int> statusHits;
static vector<int> assistantTargets;
static string serviceUrl, modelName;
static string active = "Default", job, phase;
static bool enlarged = false, available = false, busy = false, processing = false, paused = false,
            hovering = false, sidebar = true, reverseOrder = false, temporary = false, needsInfo = false;
static int hover = 0, focusId = 0, anchor = 0, pos = 0, filter = 0, sortCol = 0, visible = 1, working = 0,
           done = 0, total = 0, nErrors = 0;
static int width = 1140, height = 760;
static double progress = 0, part = 0, shown = 0, totalBytes = 0;
static ULONGLONG started = 0, toastEnd = 0;
static w dest, query, toasty, nowFile, lastOut, requestPW;
static vector<w> startFiles;
static ITaskbarList3 *taskbar = nullptr;
static thread core;
static unique_ptr<Bitmap> thumb;
struct Item {
    int id = 0;
    w rel, name, type, original, path, ext, status, detail, output, spec;
    double bytes = 0;
    int tags = -1;
    bool gps = false, hasNote = false;
    w reason, explanation;
    bool hasPreview = false;
};
static map<int, Item> items;
static vector<int> view;
static set<int> selected;
static size_t visibleSelected = 0;
static size_t targetCount() { return selected.empty() ? view.size() : visibleSelected; }
static void countSelection() {
    visibleSelected = selected.empty() ? 0 : count_if(view.begin(),view.end(),[](int id){return selected.count(id);});
}
enum Action {
    Add = 1,
    AddFolder,
    OpenSettings,
    Languages,
    ChangeTheme,
    Profile,
    More,
    ChooseDest,
    ClearDest,
    Start,
    Preview,
    Inspector,
    Remove,
    SelectAll,
    Filters,
    Fields,
    Lyrics,
    Cover,
    Search,
    Invert,
    Duplicate,
    Compare,
    Export,
    OpenOut,
    OpenSrc,
    Cancel,
    Pause,
    ToggleSide,
    Retry,
    LastStatus,
    Help,
    Advanced,
    Clear,
    Archives,
    Signature,
    FilterFiles,
    Sort,
    PrevCover,
    NextCover,
    SaveCover,
    ShowCover,
    ReportCsv,
    ReportJson,
    CustomFields,
    ViewLicense,
    ResetItem,
    MenuQueue,
    ResetFilter,
    SendTo,
    FoldPreview,
    Tutorial, Assistant, BatchText, OutputCover, OpenFolder, Metadata, ConvertMedia,
    QuickBalanced, QuickDeep,
    CopyCover, ZoomIn, ZoomOut, FitCover, Published, Planned, GuidedTour, CoverMenu, CodecManager, Support,
    SavePreview, Hints, Bridge, TourBack, TourNext, TourDone, TourShow
};
#include "feedback.hpp"
struct Hit {
    Box b;
    int id;
    w tip;
};
static vector<Hit> hits;
static Box tableBox;
static int rowH = 54;
static w Tip(int id) {
    switch (id) {
    case ConvertMedia: return T(L"تغییر قالب، کیفیت و حجم با پیش‌نمایش و پریست",L"Convert, compress or remux with presets and samples");
    case QuickBalanced: return T(L"متعادل • دیدن تگ‌ها و انتخاب مواردی که باید بمانند",L"Balanced • review removable tags and choose exceptions");
    case QuickDeep: return T(L"عمیق • بررسی حداکثری بدون استثنا و بدون بازنویسی فایل اصلی",L"Deep • maximum inspection, no exceptions, original retained");
    case Metadata: return T(L"حفظ همه، حذف همه، پاک‌سازی عمیق یا انتخاب گروهی تگ‌ها", L"Keep all, remove all, deep clean or choose tags");
    case Hints: return T(L"توضیح‌های زیر نشانگر را با F11 خاموش یا روشن کنید.", L"Toggle hover tips with F11");
    case SavePreview: return T(L"ذخیرهٔ تصویری که می‌بینید با فرمت PNG",L"Save the visible preview as PNG");
    case CopyCover: return T(L"کپی عکس اصلی در کلیپ‌بورد   Ctrl+C",L"Copy full-size artwork   Ctrl+C");
    case SaveCover: return T(L"ذخیرهٔ اصل تصویر با پسوند واقعی   Ctrl+S",L"Export original image   Ctrl+S");
    case Published: return T(L"مشاهدهٔ آخرین خروجی ذخیره‌شده",L"Inspect the last saved output");
    case Tutorial: return T(L"آموزش مرحله‌به‌مرحله و مثال‌ها", L"Step-by-step guide");
    case Profile: return T(L"قواعد ذخیره‌شده و پروفایل مؤثر هر نوع فایل",L"Saved rules and defaults by file type");
    case Signature: return T(L"پاک کردن آیدی و لینک قبلی و درج امضای دلخواه در موسیقی",L"Remove old handles and links, then sign music");
    case OpenFolder: return T(L"نمایش فایل یا بستهٔ نهایی در پوشه",L"Reveal the finished file or ZIP");
    case Assistant: return T(L"دستیار متنی اختیاری با API شخصی", L"Optional text assistant using your own API");
    case BatchText: return T(L"قواعد مستقل لیریک برای آهنگ‌ها و فایل‌های LRC",L"Per-track rules for lyrics and LRC files");
    case Remove: return T(L"حذف از صف، فایل اصلی حفظ می‌شود",L"Remove from queue; keep original");
    case Inspector: return T(L"نتیجه، علت هشدار و داده‌های قبل و بعد",L"Result, warnings and before/after metadata");
    case FilterFiles: return T(L"مرتب‌سازی و فیلتر صف",L"Sort and filter queue");
    case MenuQueue: return T(L"انتخاب، ویرایش و مقایسه",L"Select, edit and compare");
    case More:
        return T(L"ابزارها و راهنما", L"Tools and help");
    case ChangeTheme:
        return T(L"تغییر روشنایی • راست‌کلیک برای رنگ‌های پوسته", L"Switch light/dark • Right-click for theme colors");
    case AddFolder:
        return T(L"افزودن پوشه و زیرپوشه‌ها", L"Add folder recursively");
    case OpenSettings:
        return T(L"تنظیمات برنامه", L"Preferences");
    case ToggleSide:
        return T(L"نمایش یا پنهان کردن جزئیات", L"Toggle inspector");
    case Filters:
        return T(L"فیلتر، دامنه و امضای دلخواه", L"Filters, domains and signature");
    case Search:
        return T(L"جستجو در صف", L"Search the queue");
    case Add:
        return T(L"رسانه یا آرشیو ZIP، RAR و 7Z", L"Media, ZIP, RAR or 7Z");
    case Preview:
        return T(L"شبیه‌سازی تغییرات بدون نوشتن فایل",
                 L"Simulate changes without writing output");
    case Start:
        return T(L"ساخت نسخهٔ پاک‌سازی‌شده", L"Write separate cleaned copies");
    default:
        return L"";
    }
}
static w statusText(w s) {
    if (s == L"verified")
        return T(L"تأیید شد", L"Verified");
    if (s == L"error")
        return T(L"خطا", L"Failed");
    if (s == L"review")
        return T(L"نیاز به توجه", L"Review");
    if (s == L"preview")
        return T(L"پیش‌نمایش", L"Preview");
    if (s == L"unchanged")
        return T(L"بدون تغییر", L"Unchanged");
    if (s == L"cancelled")
        return T(L"لغو شد", L"Cancelled");
    if (s == L"duplicate")
        return T(L"تکراری", L"Duplicate");
    if (s == L"sameAudio")
        return T(L"صدای یکسان", L"Same audio");
    if (s == L"sidecar")
        return T(L"جانبی", L"Sidecar");
    if (s == L"unique")
        return T(L"یکتا", L"Unique");
    if (s == L"skipped")
        return T(L"رد شد", L"Skipped");
    return T(L"آماده", L"Ready");
}
static w stepName() {
    if (!available)
        return T(L"آماده‌سازی موتورهای آفلاین…", L"Preparing offline tools…");
    if (paused)
        return T(L"توقف موقت", L"Paused");
    if (job == "add")
        return T(L"خواندن فایل‌ها و آرشیوها", L"Reading files and archives");
    if (job=="assist") return T(L"در انتظار پاسخ دستیار",L"Waiting for assistant");
    if (job=="codecs" && downloadingCodecs) return T(L"دریافت از PyPI و بررسی کدک‌ها",L"Downloading and verifying codecs from PyPI");
    if (job=="codecs") return T(L"بررسی بسته و امکانات تبدیل",L"Checking codecs and capabilities");
    if (job=="catalog") return T(L"خواندن تگ‌های انتخاب",L"Reading selected tags");
    if (phase=="convert") return T(L"تبدیل و فشرده‌سازی",L"Converting media");
    if (phase == "scan")
        return T(L"بررسی اولیه", L"Inspecting");
    if (phase == "verify")
        return T(L"تطبیق داده‌ها", L"Checking integrity");
    if (phase == "copy")
        return T(L"پردازش رسانه", L"Processing media");
    if (phase == "audit")
        return T(L"بررسی متادیتا و ساختار فایل", L"Checking metadata and file structure");
    if (phase == "tags")
        return T(L"نوشتن تگ‌ها", L"Writing tags");
    if (phase == "zip")
        return T(L"ساخت آرشیو", L"Packaging");
    if (phase == "finish")
        return T(L"تکمیل", L"Completing");
    if (job == "dups")
        return T(L"شناسایی تکراری‌ها", L"Comparing");
    return T(L"پاک‌سازی", L"Cleaning");
}
static int glyphFor(w s) {
    return s == L"music" ? 1 : s == L"image" ? 2 : s == L"video" ? 3 : 9;
}
static RGB24 typeColor(w s) {
    return s == L"music"   ? cm.accent
           : s == L"image" ? cm.blue
           : s == L"video" ? (night ? 0xC4A9FA : 0x744BB0)
                           : cm.amber;
}
static void repaint() {
    if (mainWin)
        InvalidateRect(mainWin, NULL, FALSE);
}
static void toast(w s) {
    toasty = single(s);
    toastEnd = GetTickCount64() + 4600;
    SetTimer(mainWin, 3, 4600, 0);
    repaint();
}
static w savedName(const fs::path &file) {
    return T(L"ذخیره شد  •  ",L"Saved  •  ")+file.filename().wstring();
}
static void clearHint() {
    KillTimer(mainWin,7);
    hoverHint.clear();
}
static void tooltip(int id) {
    if (!hintsEnabled || !IsWindowEnabled(mainWin)) return;
    for (auto &v : hits)
        if (v.id == id) {
            auto tip = v.tip.empty() ? Tip(id) : v.tip;
            hoverHint=single(tip);
            repaint();
            break;
        }
}
static void refresh() {
    view.clear();
    const w queryLower=lower(query);
    for (auto &[i, x] : items) {
        bool ok = !filter || (filter == 1 && x.type == L"music") || (filter == 2 && x.type == L"image") ||
                  (filter == 3 && x.type == L"video") || (filter == 4 && x.type == L"text") ||
                  (filter == 5 && x.status == L"error") || (filter == 6 && x.status == L"review") ||
                  (filter == 7 && x.path != x.original) || (filter == 8 && selected.count(i));
        if (ok && (query.empty() || lower(x.rel).find(queryLower) != w::npos))
            view.push_back(i);
    }
    if (sortCol)
        stable_sort(view.begin(), view.end(), [](int a, int b) {
            auto &x = items.at(a), &y = items.at(b);
            return sortCol == 1   ? x.name < y.name
                   : sortCol == 2 ? x.ext < y.ext
                   : sortCol == 3 ? x.bytes < y.bytes
                                  : x.status < y.status;
        });
    if (reverseOrder)
        reverse(view.begin(), view.end());
    countSelection();
    pos = clamp(pos, 0, max(0, int(view.size()) - visible));
    repaint();
}
static void hit(int id, Box b, w tip = L"") {
    hits.push_back({b, id, std::move(tip)});
}
static int findHit(int x, int y) {
    for (auto it = hits.rbegin(); it != hits.rend(); ++it)
        if (it->b.hit(x, y))
            return it->id;
    return 0;
}
static void button(Canvas &c, int id, Box b, w title, int style = 0, int glyph = 0, bool enabled = true,
                   int sz = 14) {
    bool hot = hover == id && enabled;
    auto fg = style == 1 ? cm.btn : style == 2 ? cm.accent : style == 3 ? cm.red : cm.ink;
    auto bg = style == 1   ? cm.accent
              : style == 2 ? mix(cm.panel, cm.accent, 12)
              : style == 3 ? mix(cm.panel, cm.red, 12)
                           : cm.surface;
    if (!enabled) {
        fg = cm.muted;
        bg = cm.surface;
    }
    if (hot)
        bg = mix(bg, style == 1 ? 0xffffff : fg, style == 1 ? 14 : 9);
    c.box(b, min(10, b.h / 3), bg, style == 0 || !enabled ? cm.border : 0,
          style == 1 && enabled && mode != 3 ? mix(bg, cm.blue, 26) : 0);
    if (enabled)
        hit(id, b);
    if (glyph) {
        int x = title.empty() ? b.x + b.d / 2 : fa ? b.x + b.d - 21 : b.x + 21;
        c.glyph(x, b.y + b.h / 2, glyph, fg);
        if (!title.empty()) {
            int margin = b.d>=100?34:28;
            b.d -= margin;
            if (!fa) b.x += margin;
        }
    }
    if (title.size())
        c.txt(b.pad(4, 0), title, fg, sz, style == 1 ? 700 : 500);
}
static void hero(Canvas &c, Box b) {
    const int x = b.x + b.d / 2, y = b.y + b.h / 2 - 18;
    if (b.h >= 275) {
        int yy = y - 54;
        for (int q : {-1, 1, 0}) {
            auto saved = c.g->Save();
            c.g->TranslateTransform(REAL(x + q * 58), REAL(yy + (q ? 12 : 0)));
            c.g->RotateTransform(REAL(q * 17));
            RGB24 col = q < 0 ? cm.blue : q > 0 ? (night ? 0xC6A8F6 : 0x8753C9) : cm.accent;
            c.box({-37, -43, 74, 90}, 13, mix(cm.panel, col, q ? 9 : 16), mix(cm.panel, col, q ? 40 : 64),
                  mix(cm.panel, col, 4));
            c.box({-19, -30, 38, 38}, 12, mix(cm.panel, col, 18));
            c.glyph(0, -11, q < 0 ? 2 : q > 0 ? 3 : 1, col);
            for (int j = -4; j <= 4; j++) {
                int v = (j * j * 7 + 5) % 9 + 1;
                c.line(j * 6, 25 - v, j * 6, 25 + v, mix(cm.panel, col, 72), 2.7f);
            }
            c.g->Restore(saved);
        }
        c.sparkle(x + 120, yy - 22, 10, cm.accent);
        c.sparkle(x - 121, yy + 20, 7, cm.blue);
        c.sparkle(x - 89, yy - 44, 4, cm.accent);
        c.dot(x + 110, yy + 53, 3, cm.blue);
    }
    int ty = y + (b.h >= 275 ? 25 : -46);
    c.txt({b.x + 8, ty, b.d - 16, 40}, T(L"فایل‌ها رو اینجا رها کن", L"Drop your files here"),
          cm.ink, b.d > 460 ? 23 : 19, 700);
    c.txt({b.x + 4, ty + 44, b.d - 8, 24},
          T(L"موسیقی، عکس، ویدئو یا آرشیو فشرده", L"Music, photos, video or an archive"), cm.muted, 14);
    if (b.h >= 170) {
        button(c, Add, {x + (fa ? 0 : -144), ty + 82, 144, 42}, T(L"انتخاب فایل", L"Add files"), 1, 5);
        button(c, AddFolder, {x + (fa ? -136 : 12), ty + 82, 124, 42}, T(L"پوشه", L"Folder"), 0, 7);
    }
    if (b.h > 335)
        c.txt({b.x, ty + 140, b.d, 24}, L"ZIP    /    RAR    /    7Z", cm.muted, 12, 600);
}
static void panel(Canvas &c, Box b) {
    c.box(b, 15, cm.panel, cm.border);
    int a = b.x + 17, d = b.d - 34, y = b.y + 13, bot = b.y + b.h - 14;
    bool filled = items.count(focusId);
    const int saveWidth = filled && thumb ? (d>234 ? 94 : 38) : 0;
    if(saveWidth)
        button(c,SavePreview,{fa?a:a+d-saveWidth,y,saveWidth,32},saveWidth>45?T(L"ذخیره",L"Save"):L"",2,32,true,13);
    c.label({a+(fa?0:saveWidth), y, d-saveWidth, 30},
            filled ? (viewingOutput ? T(L"فایل خروجی",L"Output file") : T(L"ورودی و نتیجه", L"Input & result")) : T(L"قواعد پاک‌سازی", L"Cleaning rules"),
            cm.ink, 16, 700);
    y += 43;
    if (filled) {
        auto &r = items[focusId];
        bool brief = b.h < 452;
        int th = brief ? 48 : clamp(b.h - 411, 64, 154);
        if (thumb) {
            float ratio = min((float)d / float(thumb->GetWidth()), float(th) / float(thumb->GetHeight()));
            int iw = round(thumb->GetWidth() * ratio), ih = round(thumb->GetHeight() * ratio);
            c.box({a, y, d, th}, 10, cm.bg);
            c.g->DrawImage(thumb.get(), a + (d - iw) / 2, y + (th - ih) / 2, iw, ih);
            hit(ShowCover, {a, y, d, th});
            if(info.value("count",0)>0 && th>=75) button(c,CoverMenu,{a+5,y+4,34,32},L"",0,9);
            if (info.value("count", 0) > 1) {
                button(c, PrevCover, {a + 3, y + th / 2 - 15, 30, 30}, L"‹");
                button(c, NextCover, {a + d - 33, y + th / 2 - 15, 30, 30}, L"›");
            }
        } else {
            c.box({a, y, d, th}, 9, mix(cm.panel, typeColor(r.type), 7));
            c.glyph(a + d / 2, y + th / 2, glyphFor(r.type), typeColor(r.type));
            if(!r.output.empty() && !viewingOutput && r.type==L"music")
                hit(OutputCover,{a,y,d,th},T(L"بررسی کاور خروجی",L"View output cover"));
        }
        y += th + 8;
        c.txt({a, y, d, 25}, r.name, cm.ink, 14, 600);
        y += 25;
        w spec=val(info, "spec", r.ext + L" • " + sizeStr(r.bytes));
        bool limited=info.value("limitedAudit",false);
        if(limited) spec=T(L"بررسی محدود • ",L"Limited inspection • ")+val(info,"auditBackend")+L"   /   F3";
        c.txt({a, y, d, 21}, spec, limited ? cm.amber : cm.muted, 12);
        y += 28;
        if (b.h > 405 && r.type == L"music" && info.contains("fields")) {
            for (auto entry : vector<pair<string, w>>{{"title", T(L"عنوان", L"Title")},
                                                      {"artist", T(L"هنرمند", L"Artist")},
                                                      {"album", T(L"آلبوم", L"Album")}}) {
                if (y + 28 >= bot - (r.status.empty() ? 139 : 193))
                    break;
                c.label({fa ? a + d - 71 : a, y, 71, 24}, entry.second, cm.muted, 12);
                w v;
                auto &f = info["fields"];
                if (f.contains(entry.first))
                    for (auto &m : f[entry.first]) {
                        if (!v.empty())
                            v += L" · ";
                        v += str(m);
                    }
                c.txt({a + (fa ? 0 : 75), y, d - 75, 24}, v.empty() ? L"—" : single(v), cm.ink, 13, 500,
                      fa ? -1 : 1);
                y += 29;
            }
        }
        if (bot - y >= 166) {
            Box infoBox{a, y + 2, d, min(57, bot - y - 135)};
            bool warn = r.status == L"review" || r.status == L"error";
            RGB24 col = r.status == L"error" ? cm.red : warn ? cm.amber : r.hasNote ? cm.blue : cm.accent;
            w body = r.reason.empty() ? signedPolicy(utf(r.type),r.id) : r.reason;
            c.box(infoBox, 9, mix(cm.panel,col,10),mix(cm.panel,col,24));
            c.label(infoBox.pad(9,3), body,col,12,500,true);
            hit(Inspector,infoBox,body);
        }
        if (r.type == L"music" && bot - y > 124) {
            button(c, Lyrics, {a, bot - 128, d / 2 - 4, 36}, T(L"لیریک", L"Lyrics"), 0, 1);
            button(c, Cover, {a + d / 2 + 4, bot - 128, d / 2 - 4, 36}, T(L"کاور", L"Covers"), 0, 2);
        }
        if (bot - y >= 79)
            button(c, Fields, {a, bot - 83, d, 37},
                   visibleSelected > 1 ? T(L"ویرایش گروهی", L"Batch edit")
                                       : T(L"ویرایش تگ‌ها", L"Edit tags"),
                   2, 4);
        bool saved = !r.output.empty() && d >= 235;
        button(c, Inspector, {a, bot - 38, saved ? d-50 : d, 38}, T(L"نتیجه و مقایسه", L"Result & details"), 0, 6);
        if(saved) button(c, OpenFolder, {a+d-44, bot-38, 44, 38}, L"", 2, 7);
    } else {
        auto rows = vector<pair<w, w>>{
            {T(L"متادیتا",L"Metadata"),modeLabel(cfg.value("metadataMode","custom"))},
            {T(L"دادهٔ صدا", L"Audio"), T(L"بدون تغییر", L"Bit-perfect")},
            {T(L"بررسی مستقل", L"Independent audit"), L"ExifTool + MediaClean"},
            {T(L"فایل اصلی", L"Originals"), T(L"محافظت‌شده", L"Protected")},
            {T(L"خروجی", L"Output"), cfg.value("zip", false) ? L"ZIP" : T(L"پوشه", L"Folder")}};
        for (auto &it : rows) {
            if (y + 40 > bot - 93)
                break;
            c.label({fa ? a + d / 2 : a, y, d / 2, 34}, it.first, cm.muted, 13);
            c.txt({fa ? a : a + d / 2, y, d / 2, 34}, it.second, cm.ink, 13, 600, fa ? -1 : 1);
            c.fill({a, y + 36, d, 1}, cm.border);
            y += 42;
        }
        if (bot - y >= 169) {
            c.box({a, y + 9, d, 63}, 10, mix(cm.panel, cm.accent, 8));
            c.glyph(fa ? a + d - 22 : a + 22, y + 40, 8, cm.accent);
            c.label({a + (fa ? 10 : 43), y + 22, d - 55, 42},
                    T(L"تمام پردازش‌ها روی همین دستگاه انجام می‌شه.",
                      L"Processing stays on this device."),
                    cm.accent, 13, 500, true);
        }
        button(c, Fields, {a, bot - 83, d, 37}, T(L"تگ‌های مجاز موسیقی", L"Music tag rules"), 0,
               4);
        button(c, Advanced, {a, bot - 38, d, 38}, T(L"تنظیمات پاک‌سازی", L"Cleaning settings"), 2,
               9);
    }
}
static void drawTable(Canvas &c, Box b) {
    c.box(b, 15, cm.panel, cm.border);
    int x = b.x + 16, y = b.y + 12, d = b.d - 32;
    w cap = T(L"صف فایل‌ها", L"File queue");
    c.label({fa ? x + d - 120 : x, y, 120, 35}, cap, cm.ink, 16, 700);
    w count = to_wstring(view.size());
    c.box({fa ? x + d - 159 : x + 112, y + 4, 43, 27}, 9, cm.surface);
    c.txt({fa ? x + d - 159 : x + 112, y + 4, 43, 27}, count, cm.accent, 13, 700);
    int l = fa ? x : x + d - 36;
    auto mini = [&](int id, int glyph) {
        button(c, id, {l, y, 36, 35}, L"", 0, glyph);
        l += fa ? 43 : -43;
    };
    if (!items.empty()) {
        mini(Add, 5);
        mini(AddFolder, 7);
        mini(Search, 6);
        if (d > 410)
            mini(FilterFiles, 4);
        if (d > 470)
            mini(Remove, 28);
        if (d > 520)
            mini(MenuQueue, 22);
    } else {
        c.txt({fa ? x : x + d - 150, y, 150, 35}, L"DRAG  &  DROP", cm.muted, 11, 600, fa ? -1 : 1);
    }
    if (d>=600 || (items.empty() && d>=480)) {
        int start=items.empty() ? (fa ? x+166 : x+d-166-130) : (fa ? l : l+36-130);
        button(c,Hints,{start,y,130,35},hintsEnabled?T(L"نکته‌ها ✓",L"Tips on"):T(L"نکته‌ها",L"Tips off"),hintsEnabled?2:0,20,true,13);
    }
    y += 46;
    c.fill({x, y, d, 1}, cm.border);
    y += 4;
    if (items.empty()) {
        hero(c, {b.x + 14, y + 5, b.d - 28, b.y + b.h - y - 22});
        return;
    }
    if (view.empty()) {
        button(c, ResetFilter, {b.x + b.d / 2 - 90, y + 50, 180, 40},
               T(L"نمایش همهٔ فایل‌ها", L"Clear search & filters"), 2);
        return;
    }
    int statusW = d < 435 ? 91 : 126, sizeW = d > 430 ? 83 : 0, formatW = d > 600 ? 66 : 0;
    auto column = [&](int dx, int cw, int yy, int hh) { return Box{fa ? x + d - dx - cw : x + dx, yy, cw, hh}; };
    int nw = d - 36 - sizeW - formatW - statusW;
    c.label(column(36, nw, y, 30), T(L"نام فایل", L"Filename"), cm.muted, 12, 600);
    c.txt(column(36 + nw, formatW, y, 30), T(L"فرمت", L"Format"), cm.muted, 12);
    c.txt(column(36 + nw + formatW, sizeW, y, 30), T(L"حجم", L"Size"), cm.muted, 12);
    c.txt(column(d - statusW, statusW, y, 30), T(L"وضعیت", L"Status"), cm.muted, 12);
    hit(Sort, {x, y, d, 30});
    auto cb = column(4, 18, y + 6, 18);
    c.box(cb, 5, cm.surface, cm.muted);
    if (selected.size() >= view.size() &&
        all_of(view.begin(), view.end(), [](int i) { return selected.count(i); }))
        c.glyph(cb.x + 9, cb.y + 9, 8, cm.accent);
    hit(SelectAll, column(0, 32, y, 30));
    y += 34;
    rowH = cfg.value("compact", false) ? 40 : 54;
    visible = max(1, (b.y + b.h - 12 - y) / rowH);
    pos = clamp(pos, 0, max(0, int(view.size()) - visible));
    tableBox = {x, y, d, visible * rowH};
    for (int q = pos; q < min(int(view.size()), pos + visible); q++, y += rowH) {
        int id = view[q];
        auto &r = items[id];
        bool sel = selected.count(id);
        if (id == focusId || hover == -id || sel)
            c.box({x - 5, y, d + 10, rowH - 2}, 9, sel ? mix(cm.panel, cm.accent, 10) : cm.surface,
                  id == focusId ? mix(cm.border, cm.accent, 40) : 0);
        auto k = column(4, 18, y + rowH / 2 - 9, 18);
        c.box(k, 5, sel ? cm.accent : cm.surface, sel ? cm.accent : cm.border);
        if (sel)
            c.glyph(k.x + 9, k.y + 9, 8, cm.btn);
        auto ic = column(35, 32, y + rowH / 2 - 16, 32);
        auto col = typeColor(r.type);
        c.box(ic, 8, mix(cm.panel, col, 12));
        c.glyph(ic.x + 16, ic.y + 16, glyphFor(r.type), col);
        bool sub = rowH >= 50;
        c.txt(column(77, nw - 44, y + (sub ? 3 : 0), sub ? 25 : rowH), r.name, cm.ink, 14, 600, fa ? 1 : -1);
        if (sub) {
            w note = fs::path(r.rel).parent_path().wstring();
            if (r.tags >= 0)
                note = T(L"ورودی  ", L"Input  ") + to_wstring(r.tags) + T(L" تگ", L" tags") +
                       (r.gps ? L"   ·   GPS" : L"");
            if (!r.reason.empty()) note = r.reason;
            else if (note.empty()) note = r.ext;
            if (r.reason.empty() || r.status==L"preview")
                note += L"    ·    " + signedPolicy(utf(r.type),r.id);
            if (overrides.contains(to_string(id)))
                note = T(L"ویرایش‌شده", L"Edited") + L"   ·   " + note;
            c.txt(column(77, nw - 44, y + 26, 21), single(note), r.status==L"review" ? cm.amber : r.status==L"error" ? cm.red : cm.muted, 12, 400, fa ? 1 : -1);
        }
        c.txt(column(36 + nw, formatW, y, rowH), r.ext, cm.muted, 12, 600);
        c.txt(column(36 + nw + formatW, sizeW, y, rowH), sizeStr(r.bytes), cm.muted, 12);
        RGB24 color = r.status == L"error"      ? cm.red
                      : r.status == L"review"   ? cm.amber
                      : r.status == L"verified" ? (r.hasNote ? cm.blue : cm.accent)
                      : r.status.empty()        ? cm.muted
                                                : cm.blue;
        bool current = processing && working == id;
        auto st = column(d - statusW + 3, statusW - 6, y + rowH / 2 - 13, 26);
        c.box(st, 8, mix(cm.panel, color, 11));
        if(r.hasNote && !current && r.status==L"verified" && st.d>97) c.glyph(st.x+15,st.y+13,27,cm.blue);
        c.txt(st, current ? fmt(part * 100, 0) + L" %" : statusText(r.status), current ? cm.blue : color, 12,
              500);
        hit(-id, {x - 4, y, d + 8, rowH}, r.rel);
        if (!r.status.empty() && !processing) {
            int token = 100000 + q - pos;
            statusHits[token] = id;
            hit(token, st, !r.explanation.empty()?r.explanation:r.reason.empty() ? T(L"نمایش جزئیات",L"Show details") : r.reason);
        }
    }
    if (int(view.size()) > visible) {
        int sz = max(24, visible * tableBox.h / (int)view.size());
        c.box({fa ? b.x + 4 : b.x + b.d - 9,
               tableBox.y + pos * (tableBox.h - sz) / max(1, (int)view.size() - visible), 5, sz},
              2, cm.border);
    }
}
static w duration(double t) {
    if (t <= 0 || t > 60 * 60 * 1000)
        return L"--:--";
    int n = int(t);
    wchar_t s[32];
    swprintf(s, 32, L"%02d:%02d:%02d", n / 3600, n / 60 % 60, n % 60);
    return s;
}
static bool savePrefs();
#include "viewer.hpp"
#include "tour.hpp"
static void paint(HWND h) {
    Canvas c(h);
    width = lround(c.r.right / scale);
    height = lround(c.r.bottom / scale);
    hits.clear();
    statusHits.clear();
    if (enlarged && (thumb || fullCover)) { drawLarge(c); return; }
    int d = width, pad = d >= 1000 ? 25 : 16;
    bool narrow = d < 835, small = height < 580;
    c.fill({0, 0, d, 69}, cm.panel);
    c.fill({0, 68, d, 1}, cm.border);
    c.logo(pad, 13);
    c.txt({pad + 55, 9, 160, 31}, L"MediaClean", cm.ink, 22, 700, -1);
    c.txt({pad + 56, 37, 172, 20}, L"MEDIA STUDIO     /     2.6.0", cm.muted, 10, 600, -1);
    int x = d - pad - 39;
    button(c, More, {x, 15, 39, 38}, L"", 0, 9);
    x -= 46;
    button(c, OpenSettings, {x, 15, 39, 38}, L"", 0, 13);
    x -= 46;
    button(c, Languages, {x, 15, 39, 38}, fa ? L"EN" : L"فا");
    x -= 46;
    if (d > 610) {
        button(c, ChangeTheme, {x, 15, 39, 38}, L"", 0, night?29:30);
        x -= 58;
    }
    if (d >= 930) {
        bool sending = busy && (sendingExternal || downloadingCodecs);
        auto col = sending ? cm.blue : available ? cm.accent : cm.amber;
        c.dot(x - 122, 35, 4, col);
        c.txt({x - 114, 18, 128, 34}, downloadingCodecs && busy ? L"PyPI" :
                 sending ? T(L"درخواست API", L"API request") :
                 bridgePending ? T(L"پیشنهاد • F10",L"Review • F10") :
                 bridgeActive ? T(L"اتصال محلی",L"Local API") :
                 available ? T(L"پردازش محلی", L"Local processing") : T(L"آماده‌سازی",L"Starting"), col, 13, 600);
        hit(Bridge, {x-130,15,144,38}, T(L"اتصال هوش مصنوعی محلی • F10",L"Local AI connection • F10"));
        x -= 142;
    }
    if (d>=710) button(c, Tutorial, {x-95,15,103,38},T(L"آموزش",L"Guide"),settings.value("seenGuide24",false)?0:2,20);
    if (d>=1030) button(c, Assistant, {x-228,15,124,38},T(L"دستیار AI",L"AI assistant"),2,14);
    int room=x-(d>=1030?228:d>=710?95:0)-pad-200;
    if(room>=53) button(c,ConvertMedia,{pad+191,14,min(190,room-6),41},
        room>=180?T(L"تبدیل و فشرده‌سازی",L"Conversion studio"):room>=104?T(L"تبدیل",L"Convert"):L"",1,16,true,13);
    int y = small ? 78 : 86;
    int pw = clamp(d / 5, 128, 200);
    int a = fa ? d - pad - pw : pad;
    button(c, Profile, {a, y, pw, 40}, (pw>=180 ? T(L"پروفایل · ",L"Profile · ") : w()) + profileName(active), 0,
           23);
    int p2 = fa ? a - 8 - 130 : a + pw + 8;
    if (d >= 610) {
        bool signing=policy("music").value("signature",false) && rowPolicy("music",0)=="custom";
        button(c, Signature, {p2, y, 130, 40}, signing ? T(L"امضای دلخواه ✓",L"Signature ✓") : T(L"امضای دلخواه",L"Signature"), signing ? 2 : 0, 15);
    }
    if (d >= 800)
        button(c, Filters, {fa ? p2 - 126 : p2 + 138, y, 118, 40}, T(L"فیلترها", L"Filters"), 0, 4);
    int a2 = fa ? pad : d - pad - 40;
    button(c, ToggleSide, {a2, y, 40, 40}, L"", 0, 19);
    if (d > 480)
        button(c, Export, {fa ? a2 + 48 : a2 - 115, y, 107, 40}, T(L"گزارش", L"Report"), 0, 21, !items.empty());
    if (d > 750)
        button(c, MenuQueue, {fa ? a2 + 163 : a2 - 232, y, 109, 40}, T(L"ابزارها", L"Tools"), 0,22);
    if (d >= 960) button(c,BatchText,{fa ? p2-283 : p2+264,y,149,40},T(L"ویرایش گروهی", L"Batch lyrics"), 2,1);
    int gap= d - pad*2 - pw - (d>=610?138:0) - (d>=800?126:0) - (d>=960?157:0) - (d>750?272:155) - 16;
    int mw=min(152,gap);
    if(mw>=39) {
        int mx=fa?a2+(d>750?280:163):a2-(d>750?240:123)-mw;
        button(c,Metadata,{mx,y,mw,40},mw>109?T(L"متادیتا",L"Metadata"):L"",2,18);
    }
    y += small ? 48 : 56;
    int bh = processing ? 119
             : small    ? 75
                        : 97,
        aside = (sidebar && d >= 870 && height > 500) ? clamp(d * 28 / 100, 274, 355) : 0;
    int hAvail = height - bh - y - (small ? 11 : 19);
    if (aside)
        panel(c, {fa ? pad : d - pad - aside, y, aside, hAvail});
    drawTable(c, {pad + (fa && aside ? aside + 16 : 0), y, d - 2 * pad - (aside ? aside + 16 : 0), hAvail});
    y = height - bh;
    c.fill({0, y, d, bh}, cm.panel);
    c.fill({0, y, d, 1}, cm.border);
    bool can=available && targetCount()>0 && !busy;
    if (processing) {
        c.txt({pad, y + 10, 77, 28}, fmt(shown * 100, 1) + L"%", cm.accent, 18, 700, -1);
        int right = d - pad;
        button(c, Cancel, {right - 78, y + 12, 78, 34}, T(L"لغو", L"Cancel"), 3);
        button(c, Pause, {right - 175, y + 12, 90, 34}, paused ? T(L"ادامه", L"Resume") : T(L"مکث", L"Pause"), 0);
        c.txt({pad + 86, y + 10, d - 2 * pad - 280, 28}, stepName() + L"   •   " + nowFile, cm.ink, 14, 600,
              fa ? 1 : -1);
        Box bar{pad, y + 55, d - 2 * pad, 10};
        c.box(bar, 5, cm.surface);
        bar.d = max(3, int(shown * bar.d));
        c.box(bar, 5, paused ? cm.amber : cm.accent, 0, paused ? cm.amber : cm.blue);
        if (!cfg.value("low", false) && !paused && bar.d > 30 && cfg.value("animation", true)) {
            int q = bar.x + int(GetTickCount64() / 8 % bar.d);
            c.dot(q, y + 60, 2, 0xFFFFFF);
        }
        Box stageBar{pad, y + 72, d - 2 * pad, 4};
        c.box(stageBar, 2, cm.surface);
        stageBar.d = int(part * stageBar.d);
        c.box(stageBar, 2, cm.blue);
        double sec = (GetTickCount64() - started) / 1000.;
        w text = to_wstring(done) + L" / " + to_wstring(total) + L"     ·     " + duration(sec) +
                 L"     ·     ~ " + sizeStr(progress * totalBytes / max(sec, .1)) + L"/s";
        c.txt({pad, y + 81, d - 2 * pad - 170, 28}, text, cm.muted, 13, 500, -1);
        c.txt({d - pad - 170, y + 81, 170, 28},
              T(L"باقی‌مانده  ", L"Left  ") +
                  duration(progress > .005 ? sec * (1 - progress) / progress : 0),
              cm.muted, 13, 500, 1);
    } else {
        int ww = narrow ? 123 : 161;
        int yy = y + (bh - 46) / 2;
        button(c, Start, {fa ? pad : d - pad - ww, yy, ww, 46}, T(L"پاک‌سازی", L"Clean")+(targetCount()?L"  ·  "+to_wstring(targetCount()):w()), 1, 17,
               can, 15);
        button(c, Preview, {fa ? pad + ww + 10 : d - pad - ww - 128, yy, 118, 46},
               T(L"پیش‌نمایش", L"Preview"), 0, 31, can,13);
        int dx = fa ? pad + ww + 146 : pad, dd = d - 2 * pad - ww - 146;
        // Keep the two frequent policies adjacent to Preview. The entire
        // remaining output-folder hit area starts after the buttons.
        if (dd >= 444) {
            int quick = fa ? dx : dx+dd-219;
            auto activeMode=visibleSelected==1 && items.count(focusId) ?
                rowPolicy(utf(items.at(focusId).type),focusId) : string();
            button(c, QuickBalanced,{quick+(fa?0:102), yy+3,117,40},T(L"متعادل", L"Balanced"),
                   activeMode=="balanced"?2:0,18,can,13);
            button(c, QuickDeep,{quick+(fa?125:0), yy+3,94,40},T(L"عمیق", L"Deep"),
                   activeMode=="deep"?2:0,0,can,13);
            if(fa) dx+=229;
            dd-=229;
        }
        int xx = fa ? dx + dd - 43 : dx;
        button(c, ChooseDest, {xx, yy + 1, 43, 44}, L"", 0, 7);
        bool hasOutput = (items.count(focusId) && !items.at(focusId).output.empty()) || !lastOut.empty();
        int space = hasOutput && dd > 286 ? 147 : 0;
        Box b{fa ? dx+space : dx + 53, yy, dd - 54 - space, 22};
        w txt = !available              ? stepName()
                : busy && job != "info" ? stepName()
                : items.empty()
                    ? T(L"مسیر خروجی", L"Output folder")
                    : (selected.empty() ? to_wstring(view.size()) + T(L" فایل", L" files")
                                        : to_wstring(visibleSelected) + T(L" انتخاب در نما", L" selected in view"));
        if (cfg.value("zip", false))
            txt += L"   ·   ZIP";
        c.label(b, txt, cm.ink, 14, 600);
        b.y += 24;
        c.label(b, dest.empty() ? T(L"پوشهٔ Metadata Cleaned کنار ورودی", L"Metadata Cleaned beside input") : dest,
                cm.muted, 13);
        hit(ChooseDest, {dx, yy, dd, 46});
        if (space) button(c,OpenFolder,{fa ? dx : dx+dd-space+4,yy+1,space-4,44},T(L"پوشهٔ خروجی",L"Open output"),2,7,true,13);
    }
    if (tourStep>=0) {paintTour(c); return;}
    const bool notify=!toasty.empty() && toastEnd > GetTickCount64();
    const w &message=hoverHint.empty() ? toasty : hoverHint;
    if (notify || !hoverHint.empty()) {
        int listWidth = d - pad * 2 - (aside ? aside + 16 : 0);
        int wid = min(listWidth - 24, min(650,max(210,int(message.size())*8+48)));
        int left = pad + (fa && aside ? aside+16 : 0);
        Box b{left + (listWidth-wid)/2, height - bh - (small ? 56 : 69), wid, 40};
        c.box(b, 10, mix(cm.panel, cm.accent, 9), mix(cm.accent, cm.panel, 43));
        c.txt(b.pad(10, 1), message, cm.ink, 13, 500);
    }
}
#include "preferences.hpp"
static bool savePrefs() {
    settings["fa"] = fa;
    settings["profile"] = active;
    settings["active"] = active;
    settings["sidebar"] = sidebar;
    settings["hoverTips"] = hintsEnabled;
    if (available) {
        J store = cfg;
        if (temporary && profiles.contains(active))
            for (auto &k : transientKeys) {
                if (profiles.at(active).contains(k)) store[k]=profiles.at(active).at(k);
                else store.erase(k);
            }
        profiles[active] = store;
    }
    settings["profiles"] = profiles;
    if (available) {
        settings.erase("pending");
        if(cfg.value("history",false)) {
            set<w> saved;
            for(const auto &[id,r]:items) if(saved.insert(r.original).second)
                settings["pending"].push_back(utf(r.original));
        }
    }
    if (!backupBeforeRepair() || !writeCfg(preferences, settings)) {
        toast(T(
            L"پوشه قابل نوشتن نیست. تنظیمات فقط برای این اجرا حفظ می‌شن.",
            L"Read-only folder. Settings are temporary."));
        return false;
    }
    return true;
}
static void toggleHints() {
    hintsEnabled = !hintsEnabled;
    clearHint();
    savePrefs();
    toast(hintsEnabled ? T(L"توضیح‌ها روشن شد • F11", L"Hover tips on • F11") :
                         T(L"توضیح‌ها خاموش شد • F11", L"Hover tips off • F11"));
}
static void invalidatePlans() {
    for (auto &[id,row] : items) if (row.status==L"preview") {
        staleDetails.insert(id);
        row.status.clear(); row.reason.clear();
    }
}
static void endSessionPatch() { temporary=false; transientKeys.clear(); }
static void changed() {
    invalidatePlans();
    savePrefs();
    repaint();
}
static void errorbox(w s) {
    if (s.size() > 2600)
        s = s.substr(0, 2580) + L"…";
    MessageBoxW(mainWin, s.c_str(), L"MediaClean", MB_OK | MB_ICONWARNING | (fa ? MB_RTLREADING : 0));
}
static w exportJson(const fs::path &file, const J &data) {
    if(lower(file.extension().wstring())!=L".json" || lower(file.wstring())==lower(preferences.wstring())) {
        errorbox(T(L"یک فایل JSON مجزا انتخاب کنید.", L"Choose a separate JSON file."));
        return {};
    }
    const auto saved=saveTextExport(file,data.dump(2,' ',false,J::error_handler_t::replace));
    if(!saved.empty()) return savedName(saved);
    errorbox(T(L"ذخیرهٔ فایل انجام نشد. نام فایل و دسترسی پوشه را بررسی کنید.",L"Cannot save file. Check filename and folder permissions."));
    return {};
}
static bool ask(w s) {
    return MessageBoxW(mainWin, s.c_str(), L"MediaClean",
                       MB_ICONQUESTION | MB_YESNO | (fa ? MB_RTLREADING : 0)) == IDYES;
}
static w summarizeInspection(const J &j) {
    w text;
    auto heading = [&](w s) { text += L"\n" + s + L"\n──────────────────────────────────────────\n"; };
    auto flat = [&](J row) {
        w a;
        if (row.is_array()) {
            for (auto &v : row) {
                if (!a.empty())
                    a += L"  /  ";
                a += str(v);
            }
        } else
            a = str(row);
        return a.empty() ? w(L"—") : a;
    };
    if (j.contains("name"))
        text = val(j, "name") + L"\n";
    if (j.contains("status")) {
        w st=val(j,"status");
        text+=statusText(st) + L"\n";
        if(st==L"review") text+=T(L"خروجی ساخته شده است. علت هشدار و تگ‌های زیر را پیش از اشتراک بررسی کنید.\n",
                                   L"Output written. Check the findings below before sharing.\n");
    } else if (j.contains("planned") && !j.contains("after")) text+=T(L"پیش‌نمایش • فایل جدید ساخته نشده است.\n",L"Preview • no new file was created.\n");
    if(j.contains("auditBackend")) {
        text+=T(L"ابزار بررسی   ",L"Inspection tool   ")+val(j,"auditBackend")+L"\n";
        if(j.value("limitedAudit",false)) {
            text+=j.value("auditReason","")=="tool_unavailable" ?
                T(L"ExifTool در دسترس نبود. ",L"ExifTool was unavailable. ") :
                T(L"ExifTool این قالب را کامل نمی‌خواند. ",L"ExifTool cannot fully read this format. ");
            text+=T(L"ابزار جایگزین فقط بخش‌های قابل خواندن را بررسی کرد. نبود همهٔ تگ‌های دیگر تأیید نشده است.\n",
                    L"The alternative reader checked the fields it understands. Other tags may remain.\n");
        } else if(j.value("auditReason","")=="unsupported_format") {
            text+=T(L"بررسی ساختاری فایل و تگ‌ها با ابزار داخلی انجام شد.\n",
                    L"The built-in reader checked the file structure and metadata.\n");
        }
    }
    if(j.contains("metadataMode")) text+=T(L"سیاست متادیتا   ",L"Metadata policy   ")+modeLabel(j.value("metadataMode","custom"))+L"\n";
    if(j.value("metadataMode","")=="deep")
        text+=T(L"بررسی عمیق • تگ‌های اختیاری، کاور، پیوند، مکان و امضا حذف می‌شوند. ساختار ضروری پخش و محتوای تصویر، صدا و زیرنویس ممکن است باقی بمانند.\n",
                L"Deep • removes optional tags, artwork, URLs, location and signature. Required structure and visible or audible content can remain.\n");
    if(j.contains("conversion") && j.at("conversion").is_object()){
        const auto &conv=j.at("conversion");
        heading(T(L"تبدیل رسانه",L"Converted media"));
        text+=val(conv,"format")+L"    ·    "+val(conv,"codec")+L"\n";
        if(conv.contains("sourceBytes") && conv.contains("outputBytes"))
            text+=sizeStr(conv.at("sourceBytes").get<double>())+L"  →  "+sizeStr(conv.at("outputBytes").get<double>())+L"\n";
        if(conv.contains("metadata")) text+=T(L"متادیتا   ",L"Metadata   ")+val(conv,"metadata")+L"\n";
    }
    if (j.contains("quality")) text+=why(val(j,"quality"))+L"\n";
    if (j.contains("audioFrames") && j.at("audioFrames").is_object()) {
        const auto &frames=j.at("audioFrames");
        text += T(L"فریم‌های صوتی یکسان   ", L"Identical audio frames   ") +
                to_wstring(frames.value("frameCount",0LL)) + L"\n";
        auto padding=frames.value("leadingPaddingBytes",0LL);
        if (padding)
            text += T(L"فاصلهٔ خالی پیش از صدا به‌طور خودکار حذف شد   ", L"Removed empty space before audio   ") +
                    to_wstring(padding) + T(L" بایت\n", L" bytes\n");
        if (frames.value("leadingAPE",false))
            text += T(L"تگ APE پیش از فریم‌های صدا شناسایی شد.\n", L"Detected a leading APE tag.\n");
    }
    if (j.contains("inputCoverCount")) {
        text+=musicResult(j)+L"\n";
        if (j.value("authorUrlSet",false))
            text+=T(L"پیوند امضا در نشانی هنرمند (Author’s URL) ثبت شد.\n",
                    L"Signature link verified in Author’s URL.\n");
        if ((j.value("urlSet",false) || j.value("authorUrlSet",false)) && !j.value("footerSet",false))
            text+=T(L"نشانی در تگ ثبت شده است. لیریک معمولی موجود نیست یا امضای لیریک غیرفعال است.\n",
                    L"URL tag present. No eligible plain lyrics or the footer is disabled.\n");
    }
    if(j.contains("technicalNotes") && !j.at("technicalNotes").empty()){
        heading(T(L"اطلاعات فنی • نیازی به اقدام نیست",L"Technical information • No action needed"));
        for(const auto &n:j.at("technicalNotes")) text+=why(str(n))+L"\n";
    }
    if (j.contains("destination"))
        text += val(j, "destination") + L"\n";
    if (j.contains("warnings") && !j.at("warnings").empty()) {
        heading(T(L"علت هشدار",L"Why this needs review"));
        for(const auto &n : j.at("warnings")) {
            w raw=str(n),ex=why(raw);
            text+=ex + (raw==ex ? w() : L"   ·   "+raw) + L"\n";
        }
    }
    if (j.contains("planned")) {
        auto a = j.value("tags", j.value("fields", J::object())), b = j.value("verifiedTags",j.at("planned"));
        if (!a.empty() || !b.empty()) {
            heading(j.contains("verifiedTags") ? T(L"تگ‌های ورودی و خروجی بازخوانی‌شده", L"Input and verified output tags")
                                               : T(L"تغییرات پیشنهادی تگ‌ها", L"Planned tag changes"));
            set<string> names;
            for (auto it = a.begin(); it != a.end(); ++it)
                names.insert(it.key());
            for (auto it = b.begin(); it != b.end(); ++it)
                names.insert(it.key());
            for (auto &k : names) {
                auto before = a.contains(k) ? flat(a[k]) : w(L"—");
                auto after = b.contains(k) ? flat(b[k]) : w(L"—");
                w mark = !b.contains(k) ? L"−  " : !a.contains(k) ? L"+  " : before == after ? L"=  " : L"~  ";
                text += mark + wide(k) + L"    " + before + (after != before ? L"   →   " + after : w()) + L"\n";
            }
        }
    }
    auto g = j.value("inspection", j.value("groups", J::object()));
    if (!g.empty()) {
        for (string k : {"review", "kept", "technical", "calculated", "system"}) {
            if (!g.contains(k))
                continue;
            auto &a = g[k];
            bool done = j.contains("after");
            w title = k == "review" ? (done ? T(L"نیازمند بررسی در خروجی", L"Review in output")
                                            : T(L"هدف حذف یا بررسی در خروجی", L"Planned removal or verification"))
                      : k == "technical"  ? T(L"مشخصات فنی • ممکن است برای پخش باقی بمانند", L"Technical fields • may remain for playback")
                      : k == "calculated" ? T(L"مقادیر محاسبه‌شده", L"Calculated")
                      : k == "system"     ? T(L"سیستم و ابزار بررسی", L"System & inspector")
                                          : T(L"تگ‌های مجاز", L"Allowed");
            if(!a.empty()) heading(title + L"   ·   " + to_wstring(a.size()));
            if (k=="review" && done && !a.empty())
                text+=T(L"این تگ‌ها خارج از قواعد تأییدشده‌اند. مقدارها را بررسی یا در «قواعد پاک‌سازی» حالت سخت‌گیرانه را روشن کنید.\n",
                        L"These tags require verification. Inspect their values or enable strict mode under Cleaning options.\n");
            for (auto it = a.begin(); it != a.end(); ++it)
                text += wide(it.key()) + L"    " +
                    (k=="technical" && it.key()=="MPEG:Encoder" && !j.value("technicalNotes",J::array()).empty() ?
                        flat(it.value()).substr(0,9) : flat(it.value())) + L"\n";
            if (k == "review" && done && j.contains("metadataDiff")) {
                auto &m = j.at("metadataDiff");
                for(auto key:{"migrated","consolidated"}) {
                    if (!m.contains(key) || m.at(key).empty()) continue;
                    heading(string(key)=="migrated" ? T(L"انتقال به نسخهٔ جدید تگ‌ها",L"Retained under a new ID3 version") :
                                                      T(L"تگ‌های تکراری ادغام‌شده",L"Consolidated duplicates"));
                    for(auto x=m.at(key).begin();x!=m.at(key).end();++x)
                        text+=wide(x.key())+L"   →   "+str(x.value())+L"\n";
                }
                if (m.contains("removed") && !m.at("removed").empty()) {
                    heading(T(L"فیلدهای حذف‌شده", L"Removed fields"));
                    for (auto &x : m.at("removed"))
                        text += str(x) + L"\n";
                }
            }
        }
    } else if (text.empty())
        return str(j);
    return text;
}
static void inspector(const J &j) {
    w summary = summarizeInspection(j), needle;
    bool raw = false;
    for (;;) {
        w body = raw ? str(j) : summary;
        if (!needle.empty()) {
            wistringstream lines(body);
            w part, s;
            auto term = lower(needle);
            while (getline(lines, part))
                if (lower(part).find(term) != w::npos)
                    s += part + L"\n";
            body = s.empty() ? T(L"موردی پیدا نشد", L"No matches") : s;
        }
        Form f(T(L"بررسی و مقایسهٔ متادیتا", L"Metadata inspector"),
               T(L"برای جستجو اینتر بزن. برای کپی همه، داخل متن Ctrl+A و Ctrl+C بزن.",
                 L"Enter to search. Use Ctrl+A and Ctrl+C in the text to copy."),
               {{"find", utf(needle)}, {"view", utf(body)}});
        f.edit("find", T(L"فیلتر سطرها", L"Filter lines"));
        f.edit("view", raw ? L"JSON" : T(L"خلاصه و نتیجهٔ بررسی", L"Changes and inspection"), 505, 7);
        f.okText = T(L"جستجو", L"Search");
        f.second = raw ? T(L"نمایش خلاصه", L"Summary") : L"JSON";
        if (!f.run(920, 860))
            return;
        needle = val(f.data, "find");
        if (f.result == 11)
            raw = !raw;
    }
}
static void displayText(w title, w text, bool json = true) {
    Form f(title, T(L"برای جستجو یا کپی، متن را انتخاب کن.", L"Select text or copy the full report."),
           {{"raw", utf(text)}});
    f.edit("raw", json ? L"JSON" : L"MediaClean", 550, 7);
    f.okText = T(L"کپی همه", L"Copy all");
    if (f.run(890, 850))
        clipText(text);
}
static void call(J j) {
    if (!available || busy) {
        toast(T(L"لطفاً صبر کن…", L"Please wait…"));
        return;
    }
    job = j["op"].get<string>();
    downloadingCodecs=job=="codecs" && j.value("action","")=="download";
    sendingExternal=job=="assist" && !j.value("local",false);
    busy = true;
    if (!j.contains("cfg"))
        j["cfg"] = cfg;
    sendJob(std::move(j));
    repaint();
}
static vector<int> chosen() {
    vector<int> v;
    for (int i : view)
        if (selected.empty() || selected.count(i))
            v.push_back(i);
    return v;
}
static void inspectLater() {
    if (!items.count(focusId))
        return;
    needsInfo = true;
    SetTimer(mainWin, 6, 170, NULL);
}
static void selectItem(int i, bool ctrl = false, bool shift = false) {
    if (!items.count(i))
        return;
    if (!ctrl && !shift)
        selected.clear();
    if (shift && anchor) {
        auto a = find(view.begin(), view.end(), anchor), b = find(view.begin(), view.end(), i);
        if (a != view.end() && b != view.end()) {
            if (a > b)
                swap(a, b);
            for (; a <= b; a++)
                selected.insert(*a);
        }
    } else {
        if (ctrl && selected.count(i))
            selected.erase(i);
        else
            selected.insert(i);
        anchor = i;
    }
    if (filter==8) refresh(); else countSelection();
    if (!selected.empty() && !selected.count(i)) {
        auto first=find_if(view.begin(),view.end(),[](int id){return selected.count(id);});
        i=first==view.end() ? 0 : *first;
    }
    if (focusId != i) {
        focusId = i;
        viewingOutput=false; forgetArtPassword();
        thumb.reset();
        info = J::object();
        inspectLater();
    }
    repaint();
}
static void syncFocus() {
    int id=0;
    for(int i:view) if(selected.empty() || selected.count(i)) {
        if (!id) id=i;
        if (i==focusId) {id=i; break;}
    }
    if(id!=focusId) {
        focusId=id; thumb.reset(); info=J::object(); viewingOutput=false; forgetArtPassword();
        inspectLater();
    }
}
static void addPaths(vector<w> paths) {
    if (paths.empty())
        return;
    if (busy && available) { toast(T(L"لطفاً بعد از پایان عملیات فایل را اضافه کنید.",L"Add files after the current task completes.")); return; }
    if (!available) {
        startFiles.insert(startFiles.end(), paths.begin(), paths.end());
        return;
    }
    J names = J::array();
    bool archives = false;
    for (auto &n : paths) {
        error_code ec;
        auto full = fs::absolute(fs::path(n), ec);
        names.push_back(utf(ec ? n : full.wstring()));
        auto ext = lower(fs::path(n).extension().wstring());
        if (ext == L".7z" || ext == L".rar" || ext == L".zip" || ext == L".001")
            archives = true;
    }
    w pw = requestPW;
    if (archives && pw.empty()) {
        Form f(T(L"ورود آرشیو", L"Import archive"),
               T(L"برای آرشیو بدون رمز، کادر را خالی بگذار.", L"Leave blank for an unprotected archive."));
        f.edit("pw", T(L"رمز آرشیو", L"Password"), 34, 3);
        f.check("remember", T(L"استفاده برای بقیهٔ آرشیوهای همین اجرا", L"Reuse during this session only"));
        f.okText = T(L"افزودن", L"Import");
        if (!f.run())
            return;
        pw = val(f.data, "pw");
        if (f.data.value("remember", false))
            requestPW = pw;
    }
    call({{"op", "add"}, {"paths", names}, {"password", utf(pw)}});
}
static void batch(string op, vector<int> ids = {}) {
    if(ids.empty()) ids = chosen();
    if (ids.empty()) {
        toast(T(L"فایلی برای پردازش انتخاب نشده.", L"No files in the current selection."));
        return;
    }
    J request = {{"op", op}, {"ids", ids}, {"out", utf(dest)}, {"overrides", overrides}};
    J per = J::object();
    for (auto k : {"music", "image", "video", "text"}) {
        auto name = settings.value(k, "");
        if (!name.empty() && profiles.contains(name))
            per[k] = policy(k);
    }
    request["byType"] = per;
    bool risky = cfg.value("raster", false) || cfg.value("videoSEI", false);
    for (auto &q : per)
        risky = risky || q.value("raster", false) || q.value("videoSEI", false);
    if (op == "run" && risky) {
        if (!ask(T(
                L"بازسازی تصویر یا فیلتر SEI ممکنه رنگ، کیفیت ویدئو، HDR یا زیرنویس را تغییر بده. صدا بازکدگذاری نمی‌شه. ادامه؟",
                L"Rebuilding or SEI filtering may change image quality, HDR or captions. Audio is copied. Continue?")))
            return;
    }
    if (op == "run" && cfg.value("zip", false)) {
        Form f(T(L"خروجی ZIP", L"ZIP output"),
               T(L"رمز جدید برای این خروجی است و ذخیره نمی‌شود.",
                 L"Choose a password for this output only."));
        f.edit("a", T(L"رمز اختیاری", L"Optional password"), 34, 3);
        f.edit("b", T(L"تکرار رمز", L"Repeat password"), 34, 3);
        f.okText = T(L"شروع", L"Start");
        if (!f.run())
            return;
        if (f.data["a"] != f.data["b"]) {
            errorbox(T(L"رمزها متفاوتند.", L"Passwords do not match."));
            return;
        }
        if (val(f.data, "a").empty() && !ask(T(L"خروجی ZIP بدون رمز ساخته شود؟", L"Create an unencrypted ZIP?")))
            return;
        request["zipPassword"] = f.data["a"];
    }
    progress = shown = part = 0;
    working = done = nErrors = 0;
    latestPublished=false;
    paused = false;
    phase = "scan";
    total = ids.size();
    totalBytes = 0;
    started = GetTickCount64();
    summary = J::object();
    if (viewingOutput && find(ids.begin(),ids.end(),focusId)!=ids.end()) {
        viewingOutput=false; forgetArtPassword(); thumb.reset(); info=J::object(); inspectLater();
    }
    for (int id : ids) {
        items[id].status.clear();
        items[id].reason.clear();
        // Preview, duplicate checks and failed runs must leave the last published output accessible.
        items[id].detail.clear();
        totalBytes += items[id].bytes;
    }
    processing = true;
    nowFile.clear();
    SetTimer(mainWin, 1, cfg.value("low", false) ? 250 : 65, 0);
    call(std::move(request));
}
static int num(w s, int def, int lo, int hi) {
    for (auto &c : s) {
        if (c >= 0x6f0 && c <= 0x6f9) c = L'0' + (c - 0x6f0);
        if (c >= 0x660 && c <= 0x669) c = L'0' + (c - 0x660);
    }
    try {
        return clamp(stoi(s), lo, hi);
    } catch (...) {
        return def;
    }
}
static J merged(J a, const J &b) {
    for (auto it = b.begin(); it != b.end(); ++it)
        a[it.key()] = it.value();
    return a;
}
#include "popup.hpp"
static J loadProfile(const J &profile) {
    auto result = merged(defaults, profile);
    if (!profile.contains("authorUrlTag"))
        result["authorUrlTag"] = result.value("urlTag", true);
    return result;
}
static void filters() {
    if(!filterDraft.is_object()) filterProfile=policyName("music");
    Form f(T(L"فیلتر متن و امضای دلخواه", L"Text filters & Signature")
           + L"  ·  " + profileName(filterProfile),
           T(L"ابتدا حذف و جایگزینی، سپس درج امضا", L"Filter first, then sign the result"),
           filterDraft.is_object() ? filterDraft : policy("music"));
    filterDraft = nullptr;
    f.group(T(L"امضای دلخواه", L"Custom signature"));
    f.check("signature", T(L"امضا را خودکار درج کن", L"Apply signature automatically"));
    f.edit("link", T(L"لینک اختیاری", L"Signature URL (optional)"));
    f.edit("signatureText", T(L"متن امضا برای لیریک", L"Signature text for lyrics"), 68);
    f.help(T(L"برای امضای متنی لینک را خالی کنید. تگ آدرس فقط لینک می‌گیرد. متن و لینک به لیریک معمولی موجود اضافه می‌شوند. زمان‌بندی تغییر نمی‌کند.",
             L"Leave URL empty for text only. Only a link goes into the URL tag. Text and link go into existing plain lyrics. Timed lyrics stay unsigned."), 65);
    f.check("urlTag", T(L"نشانی کانال • URL", L"Channel URL"));
    f.check("authorUrlTag", T(L"نشانی هنرمند • Author’s URL ویندوز", L"Author’s URL (Windows)"));
    f.check("lyricsLink", T(L"یک بار در انتهای لیریک معمولی", L"Append once to unsynchronized lyrics"));
    f.help(T(L"یک یا هر دو نشانی را انتخاب کنید. انتخاب‌ها در همین پروفایل می‌مانند. نشانی هنرمند در فایل‌های ID3 و WMA با حالت «خودکار» در F2 ثبت می‌شود.",
             L"Choose either URL or both. This profile remembers your choices. Author’s URL applies to ID3 and WMA when F2 is set to Auto."), 68);
    f.group(T(L"حذف خودکار", L"Remove automatically"));
    f.check("sites", T(L"لینک و دامنه، حتی بدون www یا https", L"Links and bare domains including subdomains"));
    f.check("obfuscated", T(L"دامنه‌های فاصله‌دار یا دارای [.] و [dot]",
                            L"Recognize spaced and obfuscated domains"));
    f.check("handles", T(L"آیدی‌های دارای @", L"Social @handles"));
    f.check("handleToSpace", T(L"حذف از @ تا اولین فاصله", L"Remove @handles through the next space"));
    f.check("emails", T(L"آدرس ایمیل", L"Email addresses"));
    f.check("wholeLine", T(L"حذف تمام خط شامل موارد بالا", L"Remove the matching line"));
    f.check("trimLines", T(L"مرتب کردن فاصله در خط تغییر کرده", L"Tidy spaces on modified lines"));
    f.check("removeBlank", T(L"حذف خطوط خالی", L"Delete blank lines"));
    f.edit("scope", T(L"فیلدهای مشمول", L"Target fields"));
    f.help(
        T(L"ستاره یعنی همهٔ فیلدها. نام‌ها رو با کاما جدا کن. نمونه‌اش title,artist,lyrics است.",
          L"Use * for every field, or a comma-separated selection such as title,artist,lyrics."),
        45);
    f.edit("whitelist", T(L"استثناها، دامنه یا آیدی", L"Allowed domains and handles"), 68);
    f.group(T(L"ویرایش هوشمند لیریک", L"Smart lyrics"));
    f.edit("trimFirst", T(L"حذف چند خط از ابتدا",L"First lines to remove"));
    f.edit("trimLast", T(L"حذف چند خط از انتها",L"Last lines to remove"));
    f.check("smartAds",T(L"شناسایی سطرهای تبلیغاتی فارسی و انگلیسی", L"Flag and remove promotional lines"));
    f.check("smartCommon",T(L"حذف تبلیغات مشترک میان چند فایل",L"Remove recurring promotions"));
    f.help(T(L"شمارش روی سطرهای غیرخالی متن اصلی، پیش از فیلترها انجام می‌شود. زمان‌ها ثابت می‌مانند.",L"Counts use nonempty original lines, before filters. Timestamps are preserved."),55);
    f.group(T(L"قواعد Regex به ترتیب اجرا", L"Ordered regex rules"));
    f.check("ignorecase", T(L"نادیده گرفتن بزرگی و کوچکی حروف", L"Case-insensitive"));
    f.edit(
        "regex",
        T(L"هر قانون یک خط، برای غیرفعال کردن از # استفاده کن", L"One rule per line. Start with # to disable."),
        136);
    f.help(L"lyrics::Download.* => @LINE\r\ntitle,artist::\\s*Promo\\s* =>\r\n*::old word => new word", 72);
    f.edit("sample", T(L"متن آزمایشی برای لیریک", L"Test lyric text"), 85);
    f.second = T(L"آزمایش فیلترها", L"Test filters");
    if (f.run()) {
        for (auto k:{"trimFirst","trimLast"}) f.data[k]=num(val(f.data,k),0,0,10000);
        if(f.data.value("signature",false) && f.data.value("metadataMode","custom")!="custom"){
            if(!ask(T(L"برای درج امضا، سیاست موسیقی به سفارشی تغییر کند و استثناهای انتخاب تگ بازنشانی شوند؟",
                      L"Switch music to Custom and reset tag selection exceptions to apply this signature?"))) return;
            f.data["metadataMode"]="custom";
            f.data["tagSelection"]=J::object();
        }
        filterDraft = f.data;
        if (f.result == 11)
            call({{"op", "filter"}, {"cfg", f.data}, {"value", f.data["sample"]}});
        else
            call({{"op", "validate"}, {"cfg", f.data}});
    }
}
static void advanced() {
    Form f(T(L"قواعد پاک‌سازی", L"Cleaning preferences"),
           T(L"سلامت صدا همیشه بررسی می‌شه.", L"Audio integrity checks are always on."),
           cfg);
    f.combo("level", T(L"سطح بررسی", L"Inspection depth"),
            {T(L"استاندارد", L"Standard"), T(L"عمیق", L"Deep"), T(L"حداکثری", L"Maximum")});
    f.help(
        T(L"در حالت عمیق داده‌های جاسازی‌شده هم بررسی می‌شن. سطح حداکثری تحلیل بیشتری انجام می‌ده و کندتره.",
          L"Deep scans embedded information. Maximum adds binary and deeper stream inspection."),
        54);
    f.check("strict", T(L"توقف خروجی در صورت نیاز به بررسی", L"Block outputs with review flags"));
    f.group(T(L"تصویر و ویدئو", L"Photos and video"));
    f.data["motionMode"] = cfg.value("motion", "review") == "strip" ? 1 : 0;
    f.combo("motionMode", T(L"عکس متحرک و چندتصویری", L"Motion and multi-image"),
            {T(L"توقف و اعلام", L"Skip for review"), T(L"فقط تصویر پایه", L"Still only")});
    f.check("subtitles", T(L"حفظ مسیرهای زیرنویس", L"Keep subtitle tracks"));
    f.check("chapters", T(L"حفظ فصل‌ها", L"Keep chapters"));
    f.check("attachments", T(L"حفظ پیوست‌ها در ظرف‌های سازگار",
                             L"Keep attachments where supported"));
    f.check("scrubEncoder",
            T(L"حذف مشخصات کدگذار از SEI مستقل x264 و x265", L"Strip isolated x264 and x265 encoder settings"));
    f.check("verifyFrames", T(L"بررسی تکمیلی پیکسل‌های ویدئو، زمان‌بر",
                              L"Compare decoded video frames (slow)"));
    f.check("videoSEI", T(L"حذف SEI از H.264 و HEVC", L"Strip SEI in H.264 and HEVC"));
    f.check("raster", T(L"بازسازی تصویر و ویدئو با رمزگذاری مجدد", L"Rebuild images and transcode video"));
    f.help(
        T(L"دو گزینهٔ آخر ممکنه کیفیت تصویر، HDR یا زیرنویس رو تغییر بدن. صدا در همهٔ حالت‌ها مستقیم کپی می‌شه.",
          L"The last two options may change image quality, HDR or captions. Audio streams always use copy."),
        58);
    f.group(T(L"نام و مسیر خروجی", L"Naming and folders"));
    f.check("keepTree", T(L"حفظ پوشه‌بندی", L"Preserve directory structure"));
    f.check("cleanNames", T(L"اجرای فیلترها روی نام‌ها", L"Apply filters to filenames"));
    f.check("anonymize", T(L"نام تصادفی برای رسانه", L"Random output filenames"));
    f.edit("rename", T(L"الگوی نام", L"Name template"));
    f.help(L"{index}    {stem}    {artist}    {title}    {album}    {tracknumber}", 36);
    f.check("keepDate", T(L"حفظ زمان تغییر فایل", L"Preserve source modification time"));
    f.check("skipClean", T(L"صرف نظر از خروجی کاملاً یکسان", L"Skip a byte-identical output"));
    f.check("stripCover",
            T(L"پاک‌سازی فرادادهٔ داخلی کاور", L"Remove metadata from artwork"));
    f.check("redact", T(L"حذف نام و مسیر و مقادیر خصوصی از گزارش",
                        L"Redact filenames, paths and private tag values in reports"));
    f.second = T(L"فقط همین اجرا", L"This session only");
    if (f.run()) {
        cfg = f.data;
        cfg["motion"] = cfg["motionMode"] == 1 ? "strip" : "review";
        temporary = f.result == 11;
        if (temporary) {
            for(auto &entry : f.fields) if(f.dirty(entry.key)) transientKeys.insert(entry.key);
            if(f.dirty("motionMode")) transientKeys.insert("motion");
        } else {
            endSessionPatch();
            savePrefs();
        }
        invalidatePlans();
        repaint();
    }
}
static void archiveSettings() {
    Form f(T(L"آرشیوها و فایل‌های جانبی", L"Archives & sidecars"),
           L"ZIP   •   RAR   •   7Z   •   LRC   •   TXT   •   CUE   •   M3U   •   NFO", cfg);
    f.check("zip", T(L"خروجی ZIP با انتخاب رمز هنگام شروع", L"Produce a ZIP with optional password at run time"));
    f.check("keepTree", T(L"نگه داشتن مسیرهای نسبی", L"Keep relative folders"));
    f.data["sideMode"] = cfg["side"] == "clean" ? 1 : cfg["side"] == "skip" ? 2 : 0;
    f.combo("sideMode", T(L"فایل‌های جانبی", L"Sidecars"),
            {T(L"حفظ", L"Keep"), T(L"اعمال فیلتر", L"Filter"), T(L"کنار گذاشتن", L"Skip")});
    f.edit("archiveLimit", T(L"سقف استخراج به گیگابایت", L"Extraction limit in GB"));
    f.edit("maxEntries", T(L"حداکثر تعداد فایل", L"Entry limit"));
    f.edit("depth", T(L"حداکثر عمق آرشیو تودرتو", L"Max nesting depth"));
    f.help(
        T(L"برای آرشیو چندقسمتی، بخش اول را انتخاب کن. برای ورودی رمزدار، رمز در حافظهٔ همین اجرا می‌مونه.",
          L"Select the first volume of a split archive. Input passwords are never saved in preferences."),
        54);
    f.check("forget", T(L"فراموش کردن رمز این اجرا", L"Forget current password"));
    if (f.run()) {
        if (f.data.value("forget", false)) {
            SecureZeroMemory(requestPW.data(), requestPW.size() * sizeof(wchar_t));
            requestPW.clear();
        }
        f.data.erase("forget");
        cfg = f.data;
        cfg["side"] = cfg["sideMode"] == 1 ? "clean" : cfg["sideMode"] == 2 ? "skip" : "keep";
        cfg["archiveLimit"] = num(val(cfg, "archiveLimit"), 32, 1, 4096);
        cfg["maxEntries"] = num(val(cfg, "maxEntries"), 20000, 1, 200000);
        cfg["depth"] = num(val(cfg, "depth"), 3, 1, 9);
        changed();
    }
}
static void applyAppearance(){
    mode=cfg.value("theme",0);
    theme(mode,cfg.value("accent",0),cfg.value("baseTone",-1));
    dark(mainWin);
    workerPriority(cfg.value("lowPriority",false));
    changed();
    PostMessageW(mainWin,WM_APP+23,0,0);
}
#include "appearance.hpp"
static void prefs() {
    J draft = cfg;
    for (;;) {
        Form f(T(L"تنظیمات برنامه", L"Preferences"),
               T(L"رفتار و ظاهر این پروفایل", L"Behavior and appearance for this profile"), draft);
        appearance::themeMenu(f);
        appearance::ColorMenu accent(f,draft,true);
        f.combo("zoom", T(L"مقیاس نمایش", L"Display scale"), {L"100%", L"110%", L"125%", L"150%"});
        f.check("compact", T(L"ردیف‌های فشرده", L"Compact list"));
        f.check("animation", T(L"حرکت نرم نوار پیشرفت", L"Smooth progress animation"));
        f.check("low", T(L"حالت کم‌مصرف", L"Economy mode"));
        f.edit("threads", T(L"تعداد کارهای موازی، ۱ تا ۶", L"Concurrent jobs (1–6)"));
        f.check("lowPriority", T(L"اولویت کمتر در پس‌زمینه", L"Lower worker priority"));
        f.check("sound", T(L"صدای کوتاه هنگام پایان", L"Completion sound"));
        f.check("history", T(L"بازیابی مسیرهای صف در اجرای بعدی", L"Restore queued paths next time"));
        f.check("autoOpen", T(L"باز کردن پوشهٔ خروجی پس از ذخیره", L"Open output folder after saving"));
        f.check("rememberDest", T(L"به خاطر سپردن مقصد", L"Remember destination"));
        f.check("redact", T(L"گزارش با حذف اطلاعات خصوصی", L"Privacy-friendly reports"));
        f.help(
            T(L"کنترل پردازش موازی روی مصرف حافظه اثر داره. حالت کم‌مصرف همزمان فقط یک فایل رو پردازش می‌کنه.",
              L"Use one job on small machines. Economy mode forces one job and reduces refresh frequency."),
            54);
        f.second = T(L"بازگشت به پیش‌فرض", L"Reset to defaults");
        f.extraText = T(L"رنگ‌های پوسته",L"Theme colors");
        if (!f.run()) return;
        if (f.result == 11) {
            if (!ask(T(L"تنظیمات این پروفایل بازنشانی بشه؟", L"Reset this profile?"))) continue;
            endSessionPatch();
            cfg = defaults;
            break;
        }
        draft = std::move(f.data);
        draft["accent"] = accent.read(draft);
        draft.erase("accentIndex");
        draft["threads"] = num(val(draft, "threads"), 1, 1, 6);
        if (f.result == 15) {
            appearance::editor(draft, true);
            continue;
        }
        cfg = std::move(draft);
        appearance::remember(cfg);
        break;
    }
    if (!cfg.value("history", false))
        settings.erase("pending");
    if (!cfg.value("rememberDest", false))
        settings.erase("dest");
    else
        settings["dest"] = utf(dest);
    applyAppearance();
}
#include "profile_editor.hpp"
static void chooseProfiles() {
    vector<string> names;
    for(auto it=profiles.begin();it!=profiles.end();++it) names.push_back(it.key());
    int lastAction=0;
    auto lastProfile=active;
    for(;;) {
        Form fMenu(T(L"پروفایل‌های پاک‌سازی", L"Cleaning profiles"),
            T(L"هر پروفایل یک مجموعهٔ ذخیره‌شده از قواعد و تنظیمات است.", L"A profile stores your rules and preferences."));
        int selectedProfile=0;
        vector<w> profileLabels;
        for(auto &k:names) {
            if(k==lastProfile) selectedProfile=int(profileLabels.size());
            profileLabels.push_back(profileName(k));
        }
        fMenu.data["active"]=selectedProfile;
        fMenu.data["action"]=lastAction;
        fMenu.combo("active",T(L"پروفایل عمومی",L"Active profile"),profileLabels);
        fMenu.help(T(L"اولویت فعلی موسیقی     ",L"Current music policy     ")+signedPolicy("music")+
                   T(L"\nعکس     ",L"\nPhotos     ")+profileName(policyName("image"))+
                   T(L"      فیلم     ",L"      Video     ")+profileName(policyName("video")),64);
        fMenu.group(T(L"مدیریت پروفایل فعلی",L"Manage current profile"));
        vector<w> actions{T(L"فعال کردن پروفایل بالا",L"Use selected profile"),
            T(L"ذخیره با نام تازه…", L"Save a new profile…"),T(L"ورود پروفایل…", L"Import profile…"),
            T(L"صدور پروفایل…", L"Export profile…"),T(L"حذف پروفایل", L"Delete profile"),
            T(L"پیش‌فرض برای هر نوع فایل", L"Defaults by media type")};
        fMenu.combo("action",T(L"عملیات",L"Action"),actions);
        fMenu.help(T(L"ذخیره با نام تازه از تنظیمات فعلی کپی می‌گیرد. پیش‌فرض هر نوع فایل بر پروفایل عمومی تقدم دارد. ورود و صدور برای فایل JSON است.", L"Save a copy, import or export JSON, or set per-type overrides. Type defaults take priority over the general profile."),65);
        vector<w> buttons={T(L"فعال‌سازی",L"Activate"),T(L"ساخت پروفایل",L"Create profile"),
            T(L"انتخاب فایل",L"Choose file"),T(L"صدور پروفایل",L"Export profile"),
            T(L"حذف پروفایل",L"Delete profile"),T(L"تنظیم پیش‌فرض",L"Set defaults")};
        fMenu.okText=buttons.at(lastAction);
        fMenu.second=T(L"پروفایل تازه",L"New profile");
        fMenu.onChoice=[&](int) {
            int a=int(SendMessageW(fMenu.fields.at(3).box,CB_GETCURSEL,0,0));
            if(a<0 || a>=int(buttons.size())) return;
            SetWindowTextW(fMenu.ok,buttons[a].c_str());
            InvalidateRect(fMenu.ok,nullptr,FALSE);
        };
        if(!fMenu.run(690)) return;
        int action=fMenu.result==11?1:fMenu.data["action"].get<int>();
        int selectedIndex=int(fMenu.data["active"]);
        if (selectedIndex<0 || selectedIndex>=int(names.size())) return;
        const string picked=names[selectedIndex];
        lastAction=action;
        lastProfile=picked;
        enum ProfileAction { SelectProfile, SaveNew, ImportProfile, ExportProfile, DeleteProfileEntry, PerType };
        if(action==SelectProfile) {
            endSessionPatch();
            active = picked;
            cfg = merged(defaults, profiles[active]);
        }
        if (action == SaveNew) {
            int result=newProfile(names,selectedIndex);
            if(!result) return;
            if(result==13) continue;
        }
        if (action == ImportProfile) {
            auto path = pickFiles(mainWin);
            if (path.empty())
                return;
            auto obj = readCfg(path[0]);
            if (!obj.contains("fields") || !obj["fields"].is_object()) {
                errorbox(T(L"پروفایل معتبر نیست.", L"Invalid profile."));
                return;
            }
            if(!validateProfile(obj,false)){
                errorbox(T(L"نوع یا مقدار بعضی گزینه‌ها معتبر نیست. پروفایل فعلی تغییر نکرد.",L"Invalid profile values. The existing profile is unchanged."));
                return;
            }
            auto key = utf(fs::path(path[0]).stem().wstring());
            if (profiles.contains(key) && !ask(T(L"پروفایل هم‌نام جایگزین شود؟",L"Replace the profile of the same name?"))) return;
            endSessionPatch();
            active = key;
            cfg = loadProfile(obj);
            cfg.erase("coverPath");
            if(cfg.value("cover","keep")!="remove" && cfg.value("cover","keep")!="keep") {
                cfg["cover"]="keep";
                toast(T(L"برای افزودن یا جایگزینی، دوباره تصویر کاور را انتخاب کنید.", L"Select a cover file again to add or replace."));
            }
        }
        if (action == ExportProfile) {
            auto file = pickFiles(mainWin, false, false, L"MediaClean-Profile.json");
            if (file.size()) {
                J safe = picked==active ? cfg : profiles.at(picked);
                safe.erase("coverPath");
                const auto notice=exportJson(file[0],safe);
                if(!notice.empty()) toast(notice);
            }
            return;
        }
        if (action == DeleteProfileEntry) {
            if (picked == "Default") {
                toast(T(L"پروفایل اصلی قابل حذف نیست.", L"Default cannot be removed."));
                return;
            }
            if (!ask(T(L"این پروفایل حذف شود؟  ", L"Delete this profile?  ")+wide(picked))) return;
            for(auto k:{"music","image","video","text"})
                if(settings.value(k,"")==picked) settings.erase(k);
            profiles.erase(picked);
            if(active==picked) {
                endSessionPatch();
                active = "Default";
                cfg = profiles.at(active);
            }
        }
        if (action == PerType) {
            Form f(T(L"پروفایل پیش‌فرض هر نوع", L"Per-type profile"),
                   T(L"پروفایل‌های جداگانه برای صف‌های ترکیبی",
                     L"Use different policies in a mixed queue."));
            vector<w> choices{T(L"پروفایل فعال", L"Use active profile")};
            for (auto &s : names)
                choices.push_back(wide(s));
            for (auto t : {"music", "image", "video", "text"}) {
                auto k = val(settings, t);
                auto it = find(choices.begin(), choices.end(), k);
                f.data[t] = it == choices.end() ? 0 : int(it - choices.begin());
                f.combo(t,string(t)=="music" ? T(L"موسیقی",L"Music") : string(t)=="video" ? T(L"فیلم",L"Video") :
                          string(t)=="text" ? T(L"متن جانبی",L"Sidecar") : T(L"عکس",L"Photos"), choices);
            }
            f.backButton=true;
            if (f.run()) {
                if(f.result==13) continue;
                for (auto t : {"music", "image", "video", "text"}) {
                    int j = f.data[t];
                    settings[t] = j ? names[j - 1] : "";
                }
                invalidatePlans();
                savePrefs();
            }
            return;
        }
        applyAppearance();
        return;
    }
}
static J mergeEdits(const J &base,const J &patch) {
    auto row=merged(base,patch);
    for(auto k:{"fields","mediaFields"}) if(patch.contains(k))
        row[k]=merged(base.value(k,J::object()),patch.at(k));
    return row;
}
static J fileCfg(){
    const J &base=items.count(focusId)?policy(utf(items.at(focusId).type)):cfg;
    auto key=to_string(focusId);
    return visibleSelected<=1 && overrides.contains(key)?mergeEdits(base,overrides.at(key)):base;
}
static void updateRow(int id,const J &patch) {
    if(!items.count(id)) return;
    string key=to_string(id);
    overrides[key]=mergeEdits(overrides.value(key,J::object()),patch);
    staleDetails.insert(id);
    if(items[id].status==L"preview") {items[id].status.clear();items[id].reason.clear();}
}
static bool enableCustom(const vector<int> &ids){
    bool needs=false;
    for(int i:ids) if(rowPolicy(utf(items.at(i).type),i)!="custom") needs=true;
    if(!needs) return true;
    if(!ask(T(L"برای اجرای این ویرایش، حالت حذف یا حفظ کلی فایل‌های هدف به «سفارشی» تغییر کند؟",L"Switch the target files to Custom mode so these edits take effect?"))) return false;
    for(int i:ids) if(rowPolicy(utf(items.at(i).type),i)!="custom")
        updateRow(i,{{"metadataMode","custom"},{"tagSelection",J::object()}});
    return true;
}
// An explicit edit supersedes an older bulk exception for that field only.
static J explicitEdit(const J &base, J patch) {
    auto choices=base.value("tagSelection",J::object());
    if (choices.empty()) return patch;
    if(patch.contains("cover")) choices.erase("cover");
    for(auto group:{"fields","mediaFields"}) if(patch.contains(group))
        for(auto it=patch.at(group).begin();it!=patch.at(group).end();++it) choices.erase(it.key());
    patch["tagSelection"]=std::move(choices);
    return patch;
}
static void apply(J patch, bool global) {
    if (global || items.empty()) {
        string key=items.count(focusId) ? policyName(utf(items.at(focusId).type)) : active;
        J &profile = key==active ? cfg : profiles.at(key);
        if(profile.value("metadataMode","custom")!="custom"){
            if(!ask(T(L"پروفایل برای پذیرش ویرایش به حالت سفارشی تغییر کند؟",L"Switch this profile to custom for editing?"))) return;
            profile["metadataMode"]="custom"; profile["tagSelection"]=J::object();
        }
        profile=mergeEdits(profile,explicitEdit(profile,patch));
        changed();
    } else {
        auto ids = chosen();
        if (selected.empty() && focusId)
            ids = {focusId};
        if(!enableCustom(ids)) return;
        for(int id:ids) {
            const auto &base=policy(utf(items.at(id).type));
            auto row=overrides.value(to_string(id),J::object());
            updateRow(id,explicitEdit(row.contains("tagSelection") ? row : base,patch));
        }
        toast(T(L"برای فایل‌های انتخابی تنظیم شد.", L"Applied to the selection."));
    }
    repaint();
}
static void act(int id);
static void conversionPanel();
static void conversionSuggest(const string &preset);
#include "metadata_ui.hpp"
#include "workflow.hpp"
#include "convert.hpp"
static w fieldValue(const string &key) {
    if (!info.contains("fields") || !info["fields"].contains(key) || visibleSelected > 1)
        return {};
    w s;
    for (auto &v : info["fields"][key]) {
        if (s.size())
            s += L"\r\n";
        s += str(v);
    }
    return s;
}
static void tagForm(int id) {
    bool music = !items.count(focusId) || items[focusId].type == L"music";
    if(visibleSelected>1) {
        auto ids=chosen();
        music=all_of(ids.begin(),ids.end(),[](int i){return items.at(i).type==L"music";});
    }
    if (!music && id == Fields) {
        auto ids = selected.empty() && focusId ? vector<int>{focusId} : chosen();
        bool visuals = !ids.empty() && all_of(ids.begin(), ids.end(), [](int i) {
            return items.at(i).type==L"video" || items.at(i).type==L"image";
        });
        if(visuals) {
            startCatalog(ids, "", true);
            return;
        }
        id = CustomFields;
    }
    auto config = fileCfg();
    auto values = config.value("fields", J::object());
    if(visibleSelected<=1 && config.value("metadataMode","custom")=="custom") {
        auto choices=config.value("tagSelection",J::object());
        for(auto it=choices.begin();it!=choices.end();++it) {
            if(it.key()=="cover") config["cover"]=it.value();
            else if(it.key().find(':')==string::npos || it.key().rfind("x:",0)==0)
                values[it.key()]=it.value();
        }
    }
    w note = items.empty() ? T(L"برای پروفایل فعال", L"For current profile")
             : visibleSelected > 1
                 ? T(L"ویرایش گروهی، مقادیر هر فایل جدا می‌مانند.",
                     L"Batch mode keeps each file’s distinct values.")
                 : items[focusId].name;
    if(visibleSelected>1 && id==CustomFields) {
        map<w,int> count;
        for(auto i:chosen()) ++count[items.at(i).type];
        note=T(L"موسیقی  ",L"Music  ")+to_wstring(count[L"music"])+T(L"   •   عکس  ",L"   •   Image  ")+to_wstring(count[L"image"])+
             T(L"   •   فیلم  ",L"   •   Video  ")+to_wstring(count[L"video"])+T(L"   •   جانبی  ",L"   •   Sidecars  ")+to_wstring(count[L"text"]);
    }
    Form f(id == Lyrics  ? T(L"ویرایش لیریک", L"Lyrics editor")
           : id == Cover ? T(L"مدیریت کاور", L"Cover art")
                         : T(L"ویرایش تگ‌ها", L"Tag editor"),
           note);
    J patch = J::object();
    if (id == Cover) {
        f.data["coverAction"] = config["cover"] == "remove"    ? 1
                                : config["cover"] == "replace" ? 2
                                : config["cover"] == "add"     ? 3
                                                               : 0;
        f.data["coverPath"] = config.value("coverPath", "");
        f.data["stripCover"] = config.value("stripCover", true);
        vector<w> coverChoices{T(L"حفظ همه", L"Keep all"), T(L"حذف همه", L"Remove all"),
                 T(L"جایگزینی جلد جلو", L"Replace front or set"), T(L"افزودن جلد", L"Add cover")};
        if(visibleSelected>1) {
            f.data["coverAction"]=4;
            coverChoices.push_back(T(L"بدون تغییر در تنظیم هر فایل",L"Keep each edit unchanged"));
        }
        f.combo("coverAction", T(L"عملیات", L"Action"),coverChoices);
        f.choose("coverPath", T(L"تصویر کاور", L"Cover image"));
        f.check("stripCover", T(L"حذف متادیتا با حفظ پیکسل‌ها",
                                L"Clean metadata without changing pixels"));
        f.help(val(info, "coverInfo", T(L"کاوری انتخاب نشده.", L"No cover selected.")) + L"   ·   " +
               to_wstring(info.value("count", 0)) + T(L" تصویر", L" image(s)"));
    } else if (id == CustomFields) {
        f.help(
            T(L"هر سطر یک قانون. نام به‌تنهایی برای حفظ، علامت منفی برای حذف و مساوی برای تعیین مقدار است.",
              L"One rule per line. A bare key keeps it, minus removes it, equals sets a value."),
            57);
        f.help(L"genre\r\n-comment\r\nx:custom=Text\r\nXMP:Description=Text\r\nEXIF:Artist=Name", 100);
        w text;
        auto addRules = [&](J obj) {
            for (auto it = obj.begin(); it != obj.end(); ++it) {
                w a = str(it.value());
                text += (a == L"remove" ? L"-" : L"") + wide(it.key()) +
                        (a == L"keep" || a == L"remove" ? L"" : a) + L"\n";
            }
        };
        J others = values;
        for (auto key : {"lyrics", "syncedlyrics"})
            others.erase(key);
        if(visibleSelected<=1) {
            addRules(others);
            addRules(config.value("mediaFields", J::object()));
        } else f.help(T(L"فقط قوانین تازه را وارد کنید. ویرایش‌های دیگر هر فایل حفظ می‌شوند.",L"Enter only new rules. Other per-file edits are preserved."));
        f.data["rules"] = utf(text);
        f.edit("rules",
               T(L"قواعد مستقیم موسیقی و متادیتای عکس و فیلم", L"Audio fields and qualified image/video tags"),
               210);
        if (visibleSelected<=1 && info.contains("fields") && !info["fields"].empty()) {
            f.data["current"] = info["fields"].dump(2, ' ', false, J::error_handler_t::replace);
            f.edit("current", T(L"مقادیر فعلی", L"Current values"), 150, 7);
        } else if (!items.empty())
            f.help(T(L"برای دیدن مقدارهای واقعی و انتخاب تگ‌ها از F2 یا مدیریت متادیتا استفاده کنید.",
                     L"Use F2 or Metadata to inspect detected fields and choose tags."), 54);
    } else {
        vector<pair<string, w>> cols;
        if (id == Lyrics)
            cols = {{"lyrics", T(L"متن آهنگ", L"Lyrics")},
                    {"syncedlyrics", T(L"لیریک هماهنگ", L"Synced lyrics")}};
        else
            cols = {{"title", T(L"عنوان آهنگ", L"Title")},
                    {"artist", T(L"هنرمند", L"Artist")},
                    {"album", T(L"آلبوم", L"Album")},
                    {"albumartist", T(L"هنرمند آلبوم", L"Album artist")},
                    {"lyricist", T(L"ترانه‌سرا", L"Lyricist")},
                    {"composer", T(L"آهنگساز", L"Composer")},
                    {"year", T(L"سال", L"Year")},
                    {"genre", T(L"سبک", L"Genre")},
                    {"tracknumber", T(L"شماره ترک", L"Track")},
                    {"discnumber", T(L"شماره دیسک", L"Disc")},
                    {"publisher", T(L"ناشر", L"Publisher")},
                    {"copyright", L"Copyright"},
                    {"comment", T(L"توضیحات", L"Comment")},
                    {"url", T(L"نشانی کانال • URL", L"URL (Channel)")},
                    {"replaygain_track_gain", L"ReplayGain Track"},
                    {"replaygain_album_gain", L"ReplayGain Album"},
                    {"lyrics", T(L"لیریک", L"Lyrics")},
                    {"syncedlyrics", T(L"لیریک زمان‌دار", L"Synced lyrics")},
                    {"encoder", T(L"کدگذار • تگ متنی", L"Encoder text tag")},
                    {"bpm", L"BPM"}, {"isrc", L"ISRC"}, {"grouping", T(L"گروه", L"Grouping")},
                    {"subtitle", T(L"زیرعنوان", L"Subtitle")}};
        if(id==Fields && visibleSelected<=1 && info.contains("fields")) {
            const auto &detected=info.at("fields");
            for(auto it=detected.begin(); it!=detected.end() && cols.size()<96; ++it) {
                const auto &key=it.key();
                if(key=="woar" || key.empty() || key.size()>1024 || key.find_first_of("\r\n")!=string::npos) continue;
                if (key=="mwoar" || key=="find" || key=="replace") continue;
                if(none_of(cols.begin(),cols.end(),[&](const auto &c){
                    return c.first==key || "m"+c.first==key || c.first=="m"+key;
                }))
                    cols.emplace_back(key,wide(key));
            }
        }
        const bool showAuthor = items.empty() || visibleSelected>1 ||
            (items.count(focusId) && set<w>{L"MP3",L"MP2",L"AAC",L"TTA",L"WMA",L"WAV",L"WAVE",L"AIF",L"AIFF",L"AIFC"}.count(items.at(focusId).ext));
        if (id == Fields && showAuthor)
            cols.insert(find_if(cols.begin(), cols.end(), [](const auto &p){return p.first=="url";}),
                        {"woar", L"Author's URL (Windows)"});
        if (id == Lyrics) {
            f.help(
                T(L"برای ذخیرهٔ متن ویرایش‌شده، حالت «جایگزینی» را انتخاب کن. برچسب‌های زمانی را حفظ کن.",
                  L"Choose Replace to save edits. Keep the [timestamp] lines for synchronized lyrics."),
                48);
        } else
            f.help(
                T(L"برای ویرایش، «جایگزینی» را بزنید. «حفظ» مقدار هر آهنگ را نگه می‌دارد. نام فایل با {stem} قابل درج است.",
                  L"Keep uses the original value for each track. Use {stem} to insert a filename."),
                50);
        for (auto &[k, label] : cols) {
            bool keep = k == "title" || k == "artist" || k == "album" || k == "lyrics" || k == "syncedlyrics";
            bool author = k == "woar";
            auto old = val(values, k, author ? L"auto" : keep ? L"keep" : L"remove");
            auto cur = fieldValue(k);
            w key = author ? T(L"نشانی هنرمند", L"Artist URL") : wide(k);
            int m = old == L"keep" ? 0 : old == L"remove" ? 1 : 2;
            if (author && old == L"auto") m = 4;
            f.data["m" + k] = visibleSelected>1 ? 3 : m == 4 ? 3 : m;
            f.data[k] = utf(m == 2 ? old.substr(old[0] == L'=' ? 1 : 0) : cur);
            vector<w> choices{T(L"حفظ", L"Keep"), T(L"حذف", L"Remove"), T(L"جایگزینی", L"Replace")};
            if(visibleSelected>1) choices.push_back(T(L"بدون تغییر در تنظیم هر فایل",L"Keep each edit unchanged"));
            if (author)
                choices.push_back(T(L"خودکار با لینک جدید",L"Auto with new link"));
            f.combo("m" + k, label, choices);
            // A label and its source value form one unit even on narrow screens.
            auto &selector = f.fields.back();
            if (k=="title") selector.heading=T(L"مشخصات آهنگ و آلبوم",L"Track and album");
            else if (k=="publisher") selector.heading=T(L"انتشار و نشانی‌ها",L"Publication and links");
            else if (k=="replaygain_track_gain") selector.heading=T(L"بلندی صدا",L"Playback gain");
            else if (k=="lyrics") selector.heading=T(L"متن و زمان‌بندی لیریک",L"Lyrics and timing");
            else if (k=="encoder") selector.heading=T(L"تگ‌های تکمیلی",L"Additional fields");
            else selector.divider=true;
            f.edit(k, visibleSelected > 1 ? T(L"مقادیر مستقل هر فایل", L"Mixed values") : key,
                   k == "lyrics" ? (id == Lyrics ? 245 : 118) : k == "syncedlyrics" ? 114 : 33);
            f.tip("m"+k,T(L"حفظ از مقدار هر فایل استفاده می‌کند. برای نوشتن متن جدید «جایگزینی» را انتخاب کنید.",
                          L"Keep uses each file’s own value. Choose Replace to write a new value."));
            if (author)
                f.help(T(L"خودکار از تیک نشانی هنرمند در تنظیمات امضا پیروی می‌کند. بدون امضا، نشانی جدید کانال را می‌نویسد و در غیر این‌صورت حذف می‌کند. برای نگه‌داشتن آدرس قبلی «حفظ» را بزنید.",
                         L"Auto follows the signature’s Author’s URL switch. Without a signature it copies a new channel link or removes this value. Choose Keep to retain it."), 74);
            if (k=="url" && visibleSelected==1 && info.value("damagedChannel",false))
                f.help(T(L"ویندوز مقدار کانال را ناقص ذخیره کرده است. نشانی هنرمند را در فیلد بالاتر ببینید.",
                         L"The channel value was damaged by Windows. See Author's URL above."), 54);
        }
        if (id == Lyrics) {
            f.data["find"] = config.value("lyricsFind", "");
            f.data["replace"] = config.value("lyricsReplace", "");
            f.help(
                T(L"جستجو و جایگزینی روی متن مستقل هر آهنگ اجرا می‌شود.",
                  L"Find and replace runs on each song’s own lyrics."),
                44);
            f.edit("find", T(L"جستجو", L"Find"));
            f.edit("replace", T(L"جایگزین", L"Replace with"));
        }
    }
    if (!items.empty())
        f.second = T(L"ذخیره در پروفایل", L"Save in profile");
    f.okText = items.empty() ? T(L"ذخیره", L"Save") : T(L"اعمال", L"Apply");
    if (id==Fields && !items.empty()) f.extraText=T(L"همهٔ تگ‌ها به تفکیک گروه",L"Browse all tag groups");
    if (!f.run(id == Lyrics ? 770 : 710))
        return;
    if (id==Fields && f.result==15) {
        if (!f.changedKeys.empty() && !ask(T(L"تغییرات ثبت‌نشده کنار گذاشته شود و تگ‌های ورودی باز شوند؟",
                L"Discard uncommitted changes and inspect the original tags?"))) return;
        startCatalog(selected.empty() && focusId ? vector<int>{focusId} : chosen(),"",true);
        return;
    }
    if (id == Cover) {
        int n = f.data["coverAction"];
        if (n<4) {
            patch["cover"] = vector<string>{"keep", "remove", "replace", "add"}.at(n);
            patch["coverPath"] = f.data["coverPath"];
        }
        if (f.dirty("stripCover") || visibleSelected<=1) patch["stripCover"] = f.data["stripCover"];
        if ((n==2 || n==3) && !fs::is_regular_file(fs::path(val(f.data, "coverPath")))) {
            errorbox(T(L"یک تصویر انتخاب کن.", L"Select a cover image."));
            return;
        }
    } else if (id == CustomFields) {
        istringstream in(f.data["rules"].get<string>());
        string line;
        J med = J::object(), tag = J::object();
        while (getline(in, line)) {
            if (line.empty() || line[0] == '#')
                continue;
            bool rm = line[0] == '-';
            if (rm)
                line.erase(0, 1);
            auto sep = line.find('=');
            string key = line.substr(0, sep), action = rm                    ? "remove"
                                                       : sep == string::npos ? "keep"
                                                                             : line.substr(sep);
            if (key.empty())
                continue;
            if (key.find(':') != string::npos && key.rfind("x:", 0) != 0)
                med[key] = action;
            else
                tag[key] = action;
        }
        if(!f.dirty("rules") && f.result!=11) return;
        patch["fields"] = tag;
        if (visibleSelected<=1 || !med.empty()) patch["mediaFields"] = med;
    } else {
        patch["fields"] = J::object();
        for (auto it = f.data.begin(); it != f.data.end(); it++) {
            if (it.key()[0] != 'm' || !it.value().is_number())
                continue;
            int m = it.value();
            string k = it.key().substr(1), v = f.data[k].get<string>();
            if (id == Lyrics && k == "lyrics" && (f.dirty("find") || f.dirty("replace"))) {
                patch["lyricsFind"] = f.data["find"];
                patch["lyricsReplace"] = f.data["replace"];
            }
            if (k=="woar" && m==(visibleSelected>1 ? 4 : 3)) m=4;
            if (m==3 || (!f.dirty("m"+k) && !(m==2 && f.dirty(k)) && f.result!=11)) continue;
            patch["fields"][k] = m == 4 ? "auto" : m == 0 ? "keep" : m == 1 ? "remove" : "=" + v;
        }
    }
    if(patch.contains("fields") && patch["fields"].empty()) patch.erase("fields");
    if(!patch.empty()) apply(patch, f.result == 11);
}
static void shortcuts() {
    w a = T(
        L"راهنمای سریع\n\n۱. یک فایل، پوشه، یا بخش اول یک آرشیو رو وارد کن.\n۲. برای اجرای گروهی فایل‌های موردنظرت رو با Ctrl یا Shift انتخاب کن. اگر هیچ ردیفی انتخاب نشده، همهٔ ردیف‌های قابل مشاهده پردازش می‌شن.\n۳. تگ‌ها، لیریک و کاور از پنل جزئیات قابل تغییرند. «اعمال» برای انتخاب فعلی و «ذخیره در پروفایل» برای دفعات بعده.\n۴. در پیش‌نمایش، روی یک ردیف دوبار کلیک کن تا تگ‌ها و تغییرات پیشنهادی رو ببینی.\n۵. یک پوشهٔ خروجی انتخاب کن. پیش‌فرض، پوشهٔ Metadata Cleaned کنار اولین ورودی انتخاب‌شده است.\n۶. بعد از پاک‌سازی، گزارش هر فایل رو با دوبار کلیک باز کن. «نیاز به توجه» یعنی باید علت هشدار را بررسی کنید. روی وضعیت بزنید. علامت اطلاعات کنار «تأیید» توضیح فنی مثل نام رمزگذار LAME را نشان می‌دهد. توضیح کامل را در F3 ببینید.\n\nامضای دلخواه لینک و آیدی قبلی را فیلتر می‌کند. در فیلترها، متن، لینک و محل درج امضا را انتخاب کنید. تنها لیریک معمولی موجود امضا می‌گیره. اطلاعات ضروری نمایش و پخش در فایل حفظ می‌شن. استخراج داده‌های پنهان در خود صدا و پیکسل‌ها تضمین نمی‌شه. برای فایل‌های جانبی، تنظیمات آرشیوها رو بررسی کن.\n\n", L"1. Add media files, folders, or the first volume of a split archive.\n2. Select multiple rows with Ctrl or Shift. With no selection every visible row is processed.\n3. Choose tag policies, edit lyrics or change artwork. Apply affects the current selection. Save in profile changes the defaults.\n4. Run a preview and double-click rows for detailed comparisons.\n5. Choose a destination. A Metadata Cleaned folder by the first selected input is the default.\n6. After cleaning, double-click to see the verification results. Review means additional checks are recommended.\n\nSignature filters old links and handles. In Filters choose the signature text, URL and destinations. Only existing, untimed lyrics receive a footer. Change it in Filters. Essential playback and display data remain. Data hidden in pixels or samples is outside the audit. Configure sidecars in Archives.\n\n");
    displayText(
        T(L"راهنمای آفلاین", L"Offline help"),
        a + L"Ctrl+O   Files     Ctrl+Shift+O   Folder\nCtrl+A   Select all     Ctrl+I   Invert     Ctrl+F   Search\nCtrl+D   Dry run     Ctrl+Enter   Clean     F2   Tags\nF3   Inspect     Ctrl+F3   Saved result     Delete   Remove from queue\nF4   Metadata     F5   Convert     F6   Tour     F7   Guide\nF8   Codecs & plugins     F9   Buy Me a Coffee\nF10   Local API     F11   Hover tips     Alt+Left   Back\nCtrl+1…9   Profiles     Ctrl+,   Settings\n\nAudio · MP3 / FLAC / M4A / AAC / WAV / AIFF / OGG / OPUS / WMA / APE / WV / TTA\nImages · JPEG / PNG / WebP / TIFF / GIF / BMP / HEIC / AVIF\nVideo · MP4 / MOV / MKV / WEBM / AVI / M4V / TS\n\nMediaClean 2.6.0   |   GPL-2.0-or-later\nExifTool • FFmpeg • 7-Zip • Mutagen • Pillow",
        false);
}
static void tools(bool queue) {
    vector<pair<int, w>> v;
    if (queue)
        v = {{Metadata,T(L"حذف یا حفظ متادیتا",L"Metadata selection")},
             {ConvertMedia,T(L"تبدیل و فشرده‌سازی",L"Convert and compress")},
             {CodecManager,T(L"کدک‌ها و افزونه‌ها    F8", L"Codecs and plugins    F8")},
             {SelectAll, T(L"انتخاب همه", L"Select all")},
             {Invert, T(L"معکوس کردن انتخاب", L"Invert selection")},
             {ResetFilter, T(L"لغو انتخاب و فیلتر", L"Clear selection & filters")},
             {Search, T(L"جستجو", L"Search")},
             {FilterFiles, T(L"فیلتر و ترتیب", L"Filter and sort")},
             {0, L""},
             {Fields, T(L"ویرایش تگ‌ها", L"Edit tags")},
             {Lyrics, T(L"لیریک", L"Lyrics")},
             {BatchText, T(L"ویرایش گروهی و برش لیریک",L"Batch lyrics and trimming")},
             {Cover, T(L"مدیریت کاور", L"Cover art")},
             {CustomFields,
              T(L"تگ دلخواه و تگ‌های عکس و فیلم", L"Custom, image and video tags")},
             {ResetItem, T(L"لغو ویرایش فایل‌های انتخابی", L"Reset selection edits")},
             {0, L""},
             {Published,T(L"گزارش آخرین خروجی ذخیره‌شده",L"Last saved output")},
             {Planned,T(L"آخرین پیش‌نمایش",L"Last preview")},
             {Inspector, T(L"جزییات فایل و گزارش", L"Inspect and compare")},
             {Compare, T(L"مقایسهٔ دو فایل", L"Compare two files")},
             {Duplicate, T(L"پیدا کردن تکراری‌ها", L"Find duplicates")},
             {OpenSrc, T(L"نمایش ورودی", L"Show original")},
             {OpenOut, T(L"نمایش خروجی", L"Show output")},
             {OutputCover, viewingOutput ? T(L"بازگشت به ورودی", L"Show input") : T(L"بازخوانی خروجی", L"Read saved output")},
             {Retry, T(L"تلاش مجدد موارد ناموفق", L"Retry failures")},
             {Remove, T(L"حذف از صف", L"Remove from queue")},
             {Clear, T(L"خالی کردن صف", L"Clear queue")}};
    else
        v = {{Add, T(L"افزودن فایل یا آرشیو", L"Add media or archive")},
             {AddFolder, T(L"افزودن پوشه", L"Add folder")},
             {MenuQueue, T(L"ابزارهای صف و ویرایش…", L"Queue and editing…")},
             {0, L""},
             {Metadata,T(L"متادیتا و حذف عمیق",L"Metadata and deep clean")},
             {ConvertMedia,T(L"تبدیل و فشرده‌سازی",L"Convert and compress")},
             {CodecManager,T(L"کدک‌ها و افزونه‌ها    F8", L"Codecs and plugins    F8")},
             {Profile, T(L"پروفایل‌ها", L"Profiles")},
             {Fields, T(L"ویرایش تگ‌های موسیقی", L"Music tags")},
             {CustomFields, T(L"تگ‌های دلخواه", L"Custom tags")},
             {Cover, T(L"کاور", L"Artwork")},
             {Filters, T(L"فیلترها و امضا", L"Filters & signature")},
             {Advanced, T(L"قواعد پاک‌سازی", L"Cleaning options")},
             {Archives, T(L"آرشیو و خروجی ZIP", L"Archives and ZIP output")},
             {ChooseDest, T(L"پوشهٔ خروجی", L"Output directory")},
             {ClearDest, T(L"مقصد پیش‌فرض", L"Reset output")},
             {Export, T(L"گزارش", L"Reports")},
             {0, L""},
             {OpenSettings, T(L"تنظیمات", L"Preferences")},
             {Tutorial,T(L"راهنمای تعاملی",L"Interactive tour")},
             {GuidedTour,T(L"آموزش در پنج صفحه",L"Five-page guide")},
             {Assistant,T(L"دستیار و راهنمای آفلاین",L"Assistant and offline guide")},
             {Bridge,T(L"اتصال هوش مصنوعی محلی    F10",L"Connect a local AI client    F10")},
             {Hints,hintsEnabled?T(L"خاموش کردن نکته‌ها    F11",L"Disable hover tips    F11")
                                :T(L"روشن کردن نکته‌ها    F11",L"Enable hover tips    F11")},
             {BatchText,T(L"ویرایش گروهی لیریک",L"Batch lyrics")},
             {Help, T(L"راهنما و میانبرها", L"Help and shortcuts")},
             {SendTo, T(L"مدیریت میانبر Send to ویندوز…", L"Manage Windows Send to shortcut…")},
             {ViewLicense, T(L"مجوزها", L"Licenses")},
             {Support, L"Buy Me a Coffee     F9"}};
    int i = menu(v);
    if (i)
        act(i);
}
static void sendToEntry() {
    wchar_t folder[MAX_PATH];
    if (FAILED(SHGetFolderPathW(nullptr, CSIDL_SENDTO, nullptr, SHGFP_TYPE_CURRENT, folder))) {
        errorbox(L"SendTo unavailable");
        return;
    }
    auto link = fs::path(folder) / L"MediaClean Portable.lnk";
    if (fs::exists(link)) {
        if (ask(T(L"میانبر MediaClean از منوی Send to ویندوز حذف شود؟",
                  L"Remove the MediaClean shortcut from Send to?"))) {
            if (!DeleteFileW(link.c_str()))
                errorbox(L"Cannot remove shortcut");
            else
                toast(T(L"میانبر حذف شد.", L"Shortcut removed."));
        }
        return;
    }
    if (!ask(T(
            L"میانبر برنامه را به منوی Send to همین کاربر ویندوز اضافه کنم؟ اگر فایل اجرایی را جابه‌جا کنی، باید میانبر را دوباره بسازی.",
            L"Add a shortcut to your Windows Send to menu? Recreate it if you move the EXE.")))
        return;
    IShellLinkW *sl = nullptr;
    IPersistFile *file = nullptr;
    HRESULT hr = CoCreateInstance(CLSID_ShellLink, nullptr, CLSCTX_INPROC_SERVER, IID_PPV_ARGS(&sl));
    if (SUCCEEDED(hr))
        hr = sl->SetPath(module.c_str());
    if (SUCCEEDED(hr))
        hr = sl->SetWorkingDirectory(homeDir.c_str());
    if (SUCCEEDED(hr))
        hr = sl->QueryInterface(IID_PPV_ARGS(&file));
    if (SUCCEEDED(hr))
        hr = file->Save(link.c_str(), TRUE);
    if (file)
        file->Release();
    if (sl)
        sl->Release();
    if (FAILED(hr))
        errorbox(L"Cannot add shortcut");
    else
        toast(T(L"میانبر اضافه شد.", L"Shortcut added."));
}
#include "extras.hpp"
#include "bridge_ui.hpp"
#include "interactions.hpp"
static void showImage() {
    if (!thumb)
        return;
    w s = val(info, "coverInfo", val(info, "spec"));
    if (info.value("count", 0)) {
        int q = menu({{CopyCover,T(L"کپی عکس اصلی",L"Copy original artwork")},
                      {OutputCover, viewingOutput ? T(L"بازگشت به کاور ورودی",L"Show input cover") : T(L"نمایش کاور خروجی",L"Show output cover")},
                      {FoldPreview, T(L"نمایش بزرگ", L"Larger preview")},
                      {SaveCover, T(L"ذخیرهٔ تصویر اصلی", L"Export original image")},
                      {NextCover, T(L"کاور بعدی", L"Next cover")},
                      {Cover, T(L"افزودن یا جایگزینی", L"Add or replace")},
                      {0, L""},
                      {-1, s}});
        if (q > 0)
            act(q);
    } else {
        enlarged = true;
        repaint();
    }
}
static void act(int id) {
    if (!id) return;
    hover=0;
    clearHint();
    if(tourStep>=0) {
        if(id==TourNext && ++tourStep==int(lessons.size())) finishTour();
        if(id==TourBack) tourStep=max(0,tourStep-1);
        if(id==TourDone) finishTour();
        if(id==TourBack || id==TourNext) highlightLesson();
        if(id==TourShow && tourStep>=0){
            int action=lessons[tourStep].target;
            finishTour();
            if(action==ChangeTheme) {
                if(appearance::editor(cfg,false)) {appearance::remember(cfg);applyAppearance();}
            } else {
                if(action==OpenSettings || action==Profile || action==Metadata || action==Signature || action==Filters)
                    Form::tourNext(action==OpenSettings?"threads":action==Metadata?"metadataMode":"");
                act(action==Signature?Filters:action);
                Form::startWithTour=false;
            }
        }
        repaint(); return;
    }
    if(id==ZoomIn || id==ZoomOut || id==FitCover) {changeZoom(id==ZoomIn?1:id==ZoomOut?-1:0);return;}
    if (id == FoldPreview) {
        if(enlarged) closeLarge(); else openArtwork();
        return;
    }
    if (id==Hints) {toggleHints();return;}
    if (id == Languages) {
        fa = !fa;
        savePrefs();
        repaint();
        return;
    }
    if (id == ChangeTheme) {
        if (!available) return;
        if (mode == 0 || mode == 4) cfg["softNeon"] = mode == 4;
        if (mode == 1 || mode == 5) cfg["warmPaper"] = mode == 5;
        mode = night ? (cfg.value("warmPaper",false) ? 5 : 1)
                     : (cfg.value("softNeon",false) ? 4 : 0);
        cfg["theme"] = mode;
        theme(mode, cfg.value("accent", 0), cfg.value("baseTone",-1));
        dark(mainWin);
        changed();
        return;
    }
    if (id == Help) {
        shortcuts();
        return;
    }
    if (id == Pause || id == Cancel) {
        if (!processing || control.empty())
            return;
        if (id == Cancel) {
            ofstream(control / L"stop").close();
            toast(T(L"درخواست لغو ثبت شد.", L"Cancellation requested."));
        } else {
            paused = !paused;
            if (paused)
                ofstream(control / L"pause").close();
            else
                DeleteFileW((control / L"pause").c_str());
            repaint();
        }
        return;
    }
    if (!available && id != Add && id != AddFolder) {
        toast(stepName());
        return;
    }
    if (busy) {
        toast(stepName());
        return;
    }
    vector<int> ids;
    if(id==Clear || id==Remove || id==Inspector || id==ResetItem || id==Published || id==Planned) ids=chosen();
    switch (id) {
    case Add:
        addPaths(pickFiles(mainWin, true));
        break;
    case AddFolder:
        addPaths(pickFiles(mainWin, false, true));
        break;
    case Advanced:
        advanced();
        break;
    case CodecManager: codecRequest("status"); break;
    case Support: supportPanel(); break;
    case ConvertMedia: conversionPanel(); break;
    case Metadata: metadataPanel(); break;
    case QuickBalanced: case QuickDeep:
        startCatalog(chosen(),id==QuickDeep?"deep":"balanced",false);
        break;
    case Bridge: bridgePanel(); break;
    case Assistant: aiPanel(); break;
    case Tutorial: startTour(); break;
    case GuidedTour: guide(); break;
    case BatchText: batchText(); break;
    case Profile:
        chooseProfiles();
        break;
    case Archives:
        archiveSettings();
        break;
    case More:
        tools(false);
        break;
    case MenuQueue:
        tools(true);
        break;
    case OpenSettings:
        prefs();
        break;
    case Filters:
        filters();
        break;
    case Signature: {
        const string target = policyName("music");
        J &musicConfig = target==active ? cfg : profiles.at(target);
        bool v = !musicConfig.value("signature", false) || musicConfig.value("metadataMode","custom")!="custom";
        if(v) {
            const bool link = !val(musicConfig,"link").empty();
            const bool text = !val(musicConfig,"signatureText").empty();
            if(!(link && (musicConfig.value("urlTag",true) || musicConfig.value("authorUrlTag",true))) && !((text || link) && musicConfig.value("lyricsLink",true))) {
                filterProfile=target;
                filterDraft=musicConfig;
                filterDraft["signature"]=true;
                filters();
                break;
            }
        }
        if(v && musicConfig.value("metadataMode","custom")!="custom"){
            if(!ask(T(L"امضا فقط با سیاست سفارشی نوشته می‌شود. پروفایل موسیقی به سفارشی تغییر کند؟",L"Signatures require Custom. Switch the music profile to Custom?"))) break;
            musicConfig["metadataMode"]="custom";
            musicConfig["tagSelection"]=J::object();
        }
        int affected=0;
        for(auto &[i,row]:items) if(row.type==L"music" && overrides.contains(to_string(i)) &&
            overrides.at(to_string(i)).contains("signature")) ++affected;
        if(affected && ask(T(L"امضای اختصاصی ردیف‌های موسیقی هم از تنظیم جدید پیروی کند؟  ",L"Use this setting on music rows with their own signature rule too?  ")+to_wstring(affected))) {
            for(auto &[i,row]:items) if(row.type==L"music" && overrides.contains(to_string(i))) {
                auto &o=overrides.at(to_string(i));
                if(o.erase("signature")) {
                    for (auto key : {"link","signatureText","urlTag","authorUrlTag","lyricsLink"}) o.erase(key);
                    if(v){o["sites"]=true;o["handles"]=true;}
                }
            }
        }
        musicConfig["signature"] = v;
        if (v) {
            musicConfig["priorSites"] = musicConfig.value("sites", false);
            musicConfig["priorHandles"] = musicConfig.value("handles", false);
            musicConfig["sites"] = true;
            musicConfig["handles"] = true;
        } else {
            musicConfig["sites"] = musicConfig.value("priorSites", musicConfig.value("sites", false));
            musicConfig["handles"] = musicConfig.value("priorHandles", musicConfig.value("handles", false));
            musicConfig.erase("priorSites");
            musicConfig.erase("priorHandles");
        }
        changed();
        size_t excluded=0;
        if(v) for(const auto &pair:items) if(pair.second.type==L"music" && rowPolicy("music",pair.first)!="custom") ++excluded;
        if(excluded) toast(T(L"امضا روشن است. تعداد آهنگ‌های خارج از سیاست سفارشی و بدون امضا  ",L"Signature enabled. Tracks with an overriding policy, left unsigned  ")+to_wstring(excluded));
        else toast(profileName(target) + (v ? T(L"   •   امضای دلخواه با تنظیمات پروفایل فعال شد.",L"   •   Signature enabled with your profile settings")
                : T(L"   •   امضای دلخواه خاموش شد.", L"   •   Signature off.")));
        break;
    }
    case ChooseDest: {
        auto paths = pickFiles(mainWin, false, true);
        if (paths.size()) {
            dest = paths[0];
            if (cfg.value("rememberDest", false)) {
                settings["dest"] = utf(dest);
                savePrefs();
            }
        }
        break;
    }
    case ClearDest:
        dest.clear();
        settings.erase("dest");
        savePrefs();
        break;
    case Start:
        batch("run");
        break;
    case Preview:
        batch("dry");
        break;
    case Duplicate:
        batch("dups");
        break;
    case Compare:
        if (visibleSelected != 2)
            toast(T(L"دقیقاً دو فایل را انتخاب کن.", L"Select exactly two files."));
        else
            call({{"op", "compare"}, {"ids", chosen()}});
        break;
    case SelectAll: {
        bool all = all_of(view.begin(), view.end(), [](int i) { return selected.count(i); });
        selected.clear();
        if (!all)
            selected.insert(view.begin(), view.end());
        if(filter==8) refresh(); else countSelection();
        syncFocus();
        break;
    }
    case Invert:
        for (int i : view) {
            if (selected.count(i))
                selected.erase(i);
            else
                selected.insert(i);
        }
        if(filter==8) refresh(); else countSelection();
        syncFocus();
        break;
    case Clear:
    case Remove: {
        if (id == Clear) {
            ids.clear();
            for (auto &it : items)
                ids.push_back(it.first);
        } else if (selected.empty()) {
            ids.clear();
            if (focusId)
                ids.push_back(focusId);
        }
        if (ids.empty())
            return;
        call({{"op", "drop"}, {"ids", ids}});
        for (int i : ids) {
            items.erase(i);
            selected.erase(i);
            overrides.erase(to_string(i));
        }
        if (!items.count(focusId)) {
            viewingOutput=false;
            forgetArtPassword();
            focusId = anchor = 0;
            info = J::object();
            thumb.reset();
        }
        if (items.empty()) {
            summary = J::object();
            settings.erase("pending");
            savePrefs();
        }
        refresh(); syncFocus();
        if(cfg.value("history",false)) savePrefs();
        break;
    }
    case ResetItem:
        for (int i : ids) { overrides.erase(to_string(i)); staleDetails.insert(i); }
        invalidatePlans();
        break;
    case Fields:
    case CustomFields:
    case Cover:
    case Lyrics:
        syncFocus();
        if(!items.empty() && !focusId) {toast(T(L"ابتدا ردیفی را انتخاب کنید.",L"Select a row.")); break;}
        if(enlarged) closeLarge();
        // Opening an editor immediately after selecting a row can precede the delayed info request.
        if(viewingOutput || (focusId && visibleSelected<=1 && needsInfo)) {
            queuedAction=id;
            coverInfoRequest(false,0);
            break;
        }
        tagForm(id);
        break;
    case Published:
    case Planned:
    case Inspector:
        if (!focusId && ids.size())
            selectItem(ids.front());
        if(id==Published || id==Planned){
            if(!items.count(focusId) || (id==Published?items[focusId].output.empty():!items[focusId].hasPreview)){
                toast(T(L"این گزارش هنوز موجود نیست.",L"This report is not available yet.")); break;
            }
            call({{"op","detail"},{"id",focusId},{"source",id==Published?"output":"preview"}});break;
        }
        if (items.count(focusId) && items[focusId].status == L"error" && !items[focusId].detail.empty()) {
            const auto &item=items.at(focusId);
            w reason=why(item.detail);
            if(reason!=item.detail) reason+=L"\n\n"+item.detail;
            displayText(T(L"علت توقف فایل", L"Processing error"), item.rel+L"\n\n"+reason, false);
            break;
        }
        if (items.count(focusId))
        {
            J types=J::object();
            for(auto k:{"music","video","image","text"}) types[k]=policy(k);
            call({{"op","detail"},{"id",focusId},{"ids",chosen()},{"byType",types},{"out",utf(dest)},
                  {"overrides",overrides},{"refresh",staleDetails.count(focusId)>0 && items.at(focusId).output.empty()}});
        }
        break;
    case OpenSrc:
        if (focusId && items.count(focusId))
            shellFolder(items[focusId].original, true);
        break;
    case OpenFolder:
    case OpenOut: {
        error_code ec;
        if (items.count(focusId) && !items.at(focusId).output.empty() && fs::is_regular_file(items.at(focusId).output,ec))
            shellFolder(items.at(focusId).output, true);
        else if (lastOut.size() && fs::is_directory(lastOut,ec))
            shellFolder(lastOut);
        else toast(T(L"پوشهٔ خروجی در دسترس نیست.",L"Output folder unavailable."));
    }
        break;
    case Retry:
        selected.clear();
        filter = 0;
        query.clear();
        refresh();
        for (auto &[i, x] : items)
            if (x.status == L"error" || x.status == L"cancelled")
                selected.insert(i);
        countSelection();
        if (selected.empty())
            toast(T(L"مورد ناموفقی نیست.", L"No failed files."));
        else
            batch("run");
        break;
    case Export: {
        int q = menu({{ReportJson, L"JSON"},
                      {ReportCsv, L"CSV"},
                      {OpenOut, T(L"باز کردن پوشهٔ خروجی", L"Open output")},
                      {LastStatus, T(L"خلاصهٔ آخرین عملیات", L"Last summary")}});
        if (q)
            act(q);
        break;
    }
    case ReportJson:
    case ReportCsv: {
        Form f(T(L"دامنهٔ گزارش",L"Report scope"),T(L"نتیجه‌های قدیمی فقط با انتخاب شما وارد گزارش می‌شوند.",L"Include older results only when explicitly selected."));
        size_t numLast=0;
        if(summary.contains("stats")) for(const auto &v:summary.at("stats")) numLast+=v.get<size_t>();
        f.combo("scope",T(L"کدام ردیف‌ها؟",L"Which entries?"),{T(L"آخرین اجرا  ·  ",L"Last run  ·  ")+to_wstring(numLast),
            T(L"ردیف‌های انتخابی",L"Selected rows"),T(L"خروجی‌های ذخیره‌شده",L"Published outputs"),T(L"تمام نتایج صف",L"Entire queue")});
        f.help(cfg.value("redact",true)?T(L"گزارش خصوصی است. نام و مقادیر تگ‌ها کنار گذاشته می‌شوند. علت‌های عمومی باقی می‌مانند.",L"Private report. No names or tag values. Safe reasons are included."):
            T(L"گزارش کامل ممکن است مسیر، نام و متن‌های حذف‌شده را هم داشته باشد.",L"Full reports can include paths and removed private values."),57);
        if(!f.run()) break;
        string scope=vector<string>{"last","selected","published","all"}.at(f.data["scope"].get<int>());
        if(scope=="selected" && !visibleSelected){toast(T(L"ردیفی انتخاب نشده است.",L"No rows selected."));break;}
        auto paths = pickFiles(mainWin, false, false, id == ReportCsv ? L"MediaClean.csv" : L"MediaClean.json");
        if (paths.size()) {
            if (lower(paths[0]) == lower(preferences.wstring()))
                errorbox(T(L"برای گزارش نامی جدا از فایل تنظیمات انتخاب کنید.", L"Choose a report name separate from the settings file."));
            else
                call({{"op", "report"}, {"scope",scope},{"ids",scope=="selected"?chosen():vector<int>{}},{"path", utf(paths[0])}});
        }
        break;
    }
    case LastStatus: {
        w body;
        const auto results=summary.value("stats",J::object());
        for(const auto &stat:results.items())
            body+=statusText(wide(stat.key()))+L"    "+str(stat.value())+L"\n";
        if(body.empty()) body=T(L"هنوز اجرایی ثبت نشده است.",L"No run recorded yet.");
        else {
            body+=T(L"\nخطاهای آخرین ورود     ",L"\nLast import errors     ")+to_wstring(summary.value("importErrors",0));
            body+=T(L"\nورودی‌های ردشده     ",L"\nSkipped during import     ")+to_wstring(summary.value("importSkipped",0));
            if(!val(summary,"path").empty()) body+=L"\n\n"+val(summary,"path");
        }
        displayText(T(L"نتایج", L"Results"), body, false);
        break;
    }
    case ToggleSide:
        if (width < 870 || height <= 500) {
            if (focusId)
                act(Inspector);
            else
                act(Advanced);
        } else {
            sidebar = !sidebar;
            savePrefs();
        }
        break;
    case ShowCover:
        openArtwork();
        break;
    case SavePreview: saveVisiblePreview(); break;
    case CopyCover:
        if(fullCover) copyArtwork(); else if(thumb) openArtwork(true);
        break;
    case CoverMenu:
        showImage();
        break;
    case SendTo:
        sendToEntry();
        break;
    case OutputCover:
        if(!items.count(focusId) || (!viewingOutput && items.at(focusId).output.empty())){
            toast(T(L"ابتدا یک خروجی ذخیره کنید.",L"Save an output first."));break;
        }
        coverInfoRequest(!viewingOutput,0);
        break;
    case PrevCover:
    case NextCover:
        if(focusId) coverInfoRequest(viewingOutput,info.value("index",0)+(id==PrevCover?-1:1));
        break;
    case SaveCover:
        if (focusId && info.value("count", 0) > 0) {
            w ext = val(info,"coverFormat",val(info, "coverInfo"));
            w name = ext.find(L"PNG") != w::npos    ? L"Cover.png"
                     : ext.find(L"WEBP") != w::npos ? L"Cover.webp"
                     : ext.find(L"BMP") != w::npos  ? L"Cover.bmp"
                     : ext.find(L"GIF") != w::npos  ? L"Cover.gif"
                     : ext.find(L"TIFF") != w::npos ? L"Cover.tif"
                                                    : L"Cover.jpg";
            auto paths = pickFiles(mainWin, false, false, name);
            if (!paths.empty()) requestCover(paths[0]);
        }
        break;
    case ResetFilter:
        selected.clear();
        query.clear();
        filter = 0;
        pos = 0;
        refresh(); syncFocus();
        break;
    case Search: {
        Form f(T(L"جستجوی سریع", L"Quick search"), T(L"نام فایل یا بخشی از مسیر", L"File or path name"),
               {{"query", utf(query)}});
        f.edit("query", T(L"جستجو", L"Search"));
        if (f.run()) {
            query = val(f.data, "query");
            pos = 0;
            refresh();
            syncFocus();
        }
        break;
    }
    case FilterFiles:
    case Sort: {
        Form f(T(L"مرتب‌سازی و فیلتر", L"Sort & filter"),
               T(L"محدودهٔ کار، فایل‌های قابل مشاهده است.",
                 L"Runs apply to the matching files."),
               {{"filter", filter}, {"sort", sortCol}, {"reverse", reverseOrder}});
        f.combo("filter", T(L"نمایش", L"View"),
                {T(L"همه", L"All"), T(L"موسیقی", L"Music"), T(L"تصویر", L"Photos"), T(L"ویدئو", L"Video"),
                 T(L"جانبی", L"Sidecars"), T(L"ناموفق", L"Failed"), T(L"نیاز به توجه", L"Review"),
                 T(L"از آرشیو", L"From archives"), T(L"انتخاب شده", L"Selected")});
        f.combo("sort", T(L"ترتیب", L"Sort by"),
                {T(L"ورود", L"Added"), T(L"نام", L"Name"), T(L"فرمت", L"Format"), T(L"حجم", L"Size"),
                 T(L"وضعیت", L"Status")});
        f.check("reverse", T(L"معکوس", L"Reverse"));
        if (f.run()) {
            filter = f.data["filter"];
            sortCol = f.data["sort"];
            reverseOrder = f.data["reverse"];
            pos = 0;
            refresh();
            syncFocus();
        }
        break;
    }
    case ViewLicense:
        shellFolder((stage / L"licenses").wstring());
        break;
    }
    repaint();
}
static void eventMsg(J msg) {
    auto ev = msg.value("event", "");
    if(ev=="bridgeNotice") {
        bridgePending=true;
        toast(T(L"پیشنهاد تازه از هوش مصنوعی • برای بازبینی F10 را بزنید.",L"New local suggestion • F10 to review"));
        return;
    }
    if(ev=="bridge") pendingBridge=std::move(msg);
    else if(ev=="codecs") pendingCodecs=std::move(msg);
    else if(ev=="catalog") pendingCatalog=msg;
    else if(ev=="cover") receiveCover(msg);
    else if(ev=="exported") toast(savedName(val(msg,"path")));
    else if (ev=="convertInfo" || ev=="convertSample" || ev=="convertPlan") conversionReply(msg);
    else if (ev == "ready") {
        control = val(msg, "base");
        defaults = msg["defaults"];
        defaults["theme"] = 0;
        defaults["accent"] = 0;
        defaults["baseTone"] = -1;
        defaults["softNeon"] = false;
        defaults["warmPaper"] = false;
        defaults["zoom"] = 0;
        defaults["animation"] = true;
        defaults["compact"] = false;
        defaults["autoOpen"] = false;
        for(auto &profile:profiles) {
            if(!validateProfile(profile,true)) repairedSettings=true;
            profile=loadProfile(profile);
        }
        if (!profiles.contains("Default"))
            profiles["Default"] = defaults;
        if (!profiles.contains(active))
            active = "Default";
        cfg = merged(defaults, profiles[active]);
        available = true;
        busy = false;
        PostMessageW(mainWin, WM_APP + 23, 0, 0);
        workerPriority(cfg.value("lowPriority",false));
        if(repairedSettings) toast(T(L"تنظیم نامعتبر بازیابی شد. پیش از ذخیره از نسخهٔ قبلی پشتیبان گرفته می‌شود.",L"Invalid options restored. The previous settings will be backed up."));
        if (cfg.value("history", false) && settings.contains("pending") && startFiles.empty()) {
            if (ask(T(L"مسیرهای صف قبلی دوباره باز بشن؟", L"Restore previous queue paths?")))
                for (auto &s : settings["pending"])
                    startFiles.push_back(str(s));
            settings.erase("pending");
        }
        if (!repairedSettings && startFiles.empty() && !settings.value("seenGuide24",false))
            toast(T(L"برای شروع، «آموزش» را باز کنید یا F1 بزنید.",L"Start with Guide or press F1."));
        if (!startFiles.empty()) {
            addPaths(startFiles);
            startFiles.clear();
        }
    } else if (ev == "items") {
        for (auto &row : msg["rows"]) {
            Item it;
            it.id = row["id"];
            it.rel = val(row, "rel");
            it.name = fs::path(it.rel).filename().wstring();
            it.type = val(row, "type");
            it.path = val(row, "path");
            it.original = val(row, "original");
            it.ext = fs::path(it.name).extension().wstring();
            if (it.ext.size())
                it.ext.erase(0, 1);
            CharUpperBuffW(it.ext.data(), it.ext.size());
            it.bytes = row["size"].get<double>();
            if (!focusId)
                focusId = it.id;
            items[it.id] = std::move(it);
        }
        refresh();
    } else if (ev == "info") {
        if (msg.value("id", -1) == focusId && items.count(focusId)) {
            info = msg;
            if(enlarged) clearLarge();
            viewingOutput=msg.value("source","input")=="output";
            if(!viewingOutput) { items[focusId].type = val(msg, "kind"); forgetArtPassword(); }
            thumb.reset();
            auto file = val(msg, "picture");
            if(!file.empty()) thumb=loadPixels(file);
        }
            if(msg.value("id",-1)==focusId && enlarged && !thumb) {
                closeLarge(); toast(T(L"این فایل کاور خواندنی ندارد.",L"No readable artwork."));
            }
    } else if (ev == "progress") {
        working = msg["id"];
        phase = msg["stage"].get<string>();
        done = msg["done"];
        total = msg["count"];
        progress = msg["overall"];
        part = msg["part"];
        nowFile = items.count(working) ? items[working].name : L"";
        if (taskbar)
            taskbar->SetProgressValue(mainWin, ULONGLONG(progress * 1000), 1000);
        return;
    } else if (ev == "row") {
        auto &r = msg["row"];
        int i = r["id"];
        if (!items.count(i))
            return;
        auto &it = items[i];
        it.status = val(r, "status");
        it.detail = val(r, "note");
        it.type = val(r, "type", it.type);
        it.hasNote = !r.value("technicalNotes", J::array()).empty();
        it.reason = resultSummary(r);
        it.explanation=it.hasNote?why(str(r.at("technicalNotes")[0])):L"";
        staleDetails.erase(i);
        if (it.status==L"preview") it.hasPreview=true;
        if(!val(r,"output").empty() && it.status!=L"unchanged") it.output=val(r,"output");
        if ((job=="run"||job=="convert") && !val(r,"output").empty() && it.status!=L"unchanged") latestPublished=true;
        it.spec = val(r, "quality");
        it.tags = r.value("tags", -1);
        it.gps = r.value("gps", false);
        if (it.status == L"error")
            nErrors++;
        return;
    } else if (ev == "notice" || ev == "fatal") {
        processing = false;
        busy = false;
        loadAfterInfo=false; copyOnLoad=false;
        queuedAction=0; deferredPreset.clear(); assistantSnapshot=nullptr;
        if(!viewingOutput) forgetArtPassword();
        requestPW.clear();
        if (ev == "fatal")
            available = false;
        auto v = val(msg, "message");
        if (v == L"Cancelled")
            toast(T(L"عملیات لغو شد.", L"Cancelled."));
        else
            errorbox(v);
    } else if (ev == "summary") {
        summary = msg;
        if (latestPublished && !val(msg,"path").empty()) lastOut = val(msg, "path");
        if ((job=="run"||job=="convert") && cfg.value("autoOpen",false) && !val(msg,"path").empty() &&
            latestPublished)
            openAfterRun = true;
        auto stats = msg["stats"];
        w result;
        for (auto it = stats.begin(); it != stats.end(); ++it) {
            if (!result.empty())
                result += L"     ·     ";
            result += statusText(wide(it.key())) + L"  " + str(it.value());
        }
        toast(result);
        if (cfg.value("sound", false))
            MessageBeep(nErrors ? MB_ICONWARNING : MB_OK);
        if (IsIconic(mainWin)) {
            FLASHWINFO f{sizeof(f), mainWin, FLASHW_TRAY, 4, 0};
            FlashWindowEx(&f);
        }
    } else if (ev == "advice") {
        aiReply(msg);
    } else if (ev == "validated") {
        if (filterDraft.is_object()) {
            filterDraft.erase("sample");
            if(filterProfile!=active && profiles.contains(filterProfile)) profiles[filterProfile]=filterDraft;
            else cfg=filterDraft;
            filterDraft = nullptr;
            changed();
            toast(T(L"فیلترها ذخیره شدند.", L"Filters saved."));
        }
    } else if (ev == "detail" || ev == "text") {
        J value = ev == "text" ? msg["value"] : msg["data"];
        if (ev == "detail")
            inspector(value);
        else {
            displayText(T(L"نتیجهٔ فیلتر", L"Filter preview"), str(value), false);
            PostMessageW(mainWin, WM_APP + 24, 0, 0);
        }
    } else if (ev == "idle") {
        bool was = processing;
        busy = processing = paused = false;
        KillTimer(mainWin, 1);
        if (taskbar)
            taskbar->SetProgressState(mainWin, TBPF_NOPROGRESS);
        if (job == "add") {
            query.clear();
            filter = 0;
            refresh();
            if(cfg.value("history",false)) savePrefs();
            inspectLater();
        }
        if (was)
            refresh();
        if (needsInfo)
            SetTimer(mainWin, 6, 120, 0);
        job.clear();
        conversionIdle();
        dispatchDeferred();
        if (openAfterRun) {
            openAfterRun = false;
            if (!lastOut.empty()) shellFolder(lastOut);
        }
    }
    repaint();
}
static void uiDPI(HWND h) {
    HDC dc = GetDC(h);
    auto getDpi = (UINT(WINAPI *)(HWND))GetProcAddress(GetModuleHandleW(L"user32"), "GetDpiForWindow");
    auto dpi = getDpi ? getDpi(h) : GetDeviceCaps(dc, LOGPIXELSX);
    ReleaseDC(h, dc);
    auto z = clamp(cfg.value("zoom", 0), 0, 3);
    scale = max(0.8, dpi / 96.0) * vector<double>{1., 1.1, 1.25, 1.5}[z];
    freeFonts();
    repaint();
}
static LRESULT CALLBACK windowProc(HWND h, UINT m, WPARAM a, LPARAM b) {
    try {
        if (m == EVT) {
            unique_ptr<J> p((J *)b);
            eventMsg(std::move(*p));
            return 0;
        }
        if(m==WM_APP+31){deferredUI();return 0;}
        if (m == WM_APP + 24) {
            if (filterDraft.is_object())
                filters();
            return 0;
        }
        if (m == WM_APP + 23) {
            uiDPI(h);
            return 0;
        }
        int mx = lround(GET_X_LPARAM(b) / scale), my = lround(GET_Y_LPARAM(b) / scale);
        switch (m) {
        case WM_MEASUREITEM: {
            auto p=(MEASUREITEMSTRUCT*)b;
            if(p->CtlType==ODT_MENU){p->itemWidth=px(276);p->itemHeight=px(31);return TRUE;}
            break;
        }
        case WM_DRAWITEM:
            if(paintMenuItem(*(DRAWITEMSTRUCT*)b)) return TRUE;
            break;
        case WM_SIZE:
            if (a != SIZE_MINIMIZED)
                repaint();
            return 0;
        case WM_GETMINMAXINFO: {
            auto i = (MINMAXINFO *)b;
            i->ptMinTrackSize = {min(px(560), GetSystemMetrics(SM_CXSCREEN)),
                                 min(px(456), GetSystemMetrics(SM_CYSCREEN) - 45)};
            return 0;
        }
        case WM_DPICHANGED: {
            RECT r = *(RECT *)b;
            SetWindowPos(h, 0, r.left, r.top, r.right - r.left, r.bottom - r.top, SWP_NOZORDER | SWP_NOACTIVATE);
            uiDPI(h);
            return 0;
        }
        case WM_SETTINGCHANGE:
            if (mode == 2) {
                theme(mode, cfg.value("accent", 0), cfg.value("baseTone",-1));
                dark(h);
                repaint();
            }
            return 0;
        case WM_PAINT:
            paint(h);
            return 0;
        case WM_ERASEBKGND:
            return 1;
        case WM_DROPFILES: {
            if(enlarged || tourStep>=0){DragFinish((HDROP)a);return 0;}
            auto drop = (HDROP)a;
            vector<w> paths;
            for (UINT i = 0; i < DragQueryFileW(drop, 0xFFFFFFFF, 0, 0); i++) {
                UINT n = DragQueryFileW(drop, i, 0, 0);
                w s(n + 1, 0);
                DragQueryFileW(drop, i, s.data(), n + 1);
                s.resize(n);
                paths.push_back(std::move(s));
            }
            DragFinish(drop);
            if (paths.size()==1 && !busy && available) {
                w name=fs::path(paths.front()).filename().wstring();
                if (((name.rfind(L"MediaClean-",0)==0 && name.size()>11 &&
                    name.compare(name.size()-11,11,L"-Codecs.zip")==0) ||
                    name==L"imageio_ffmpeg-0.6.0-py3-none-win_amd64.whl") &&
                    ask(T(L"این بسته را به‌عنوان افزونهٔ کدک نصب کنم؟ با پاسخ منفی مثل آرشیو رسانه باز می‌شود.",
                          L"Install this codec pack? Choose No to open it as a media archive."))) {
                    codecRequest("import", {{"path",utf(paths.front())}});
                    return 0;
                }
            }
            addPaths(paths);
            return 0;
        }
        case WM_LBUTTONDOWN:
            if(enlarged && my>64 && my<height-76 && !findHit(mx,my)) {
                panning=true; lastPoint={mx,my}; SetCapture(h); return 0;
            }
            break;
        case WM_CAPTURECHANGED: panning=false; break;
        case WM_MOUSEMOVE: {
            if(enlarged && panning && (a&MK_LBUTTON)){
                panX+=mx-lastPoint.x;panY+=my-lastPoint.y;lastPoint={mx,my};repaint();return 0;
            }
            int q = findHit(mx, my);
            if (q != hover) {
                bool switching=!hoverHint.empty();
                clearHint();
                hover = q;
                repaint();
                if (q && hintsEnabled)
                    SetTimer(h, 7, switching ? 65 : 240, 0);
            }
            SetCursor(LoadCursorW(0, q ? IDC_HAND : IDC_ARROW));
            if (!hovering) {
                TRACKMOUSEEVENT tm{sizeof(tm), TME_LEAVE, h, 0};
                TrackMouseEvent(&tm);
                hovering = true;
            }
            return 0;
        }
        case WM_MOUSELEAVE:
            hover = 0;
            hovering = false;
            clearHint();
            repaint();
            return 0;
        case WM_MOUSEWHEEL:
            clearHint(); hover=0;
            if(tourStep>=0) return 0;
            if(enlarged){changeZoom(GET_WHEEL_DELTA_WPARAM(a)>0?1:-1);return 0;}
            pos = clamp(pos - int(GET_WHEEL_DELTA_WPARAM(a)) * 3 / 120, 0, max(0, int(view.size()) - visible));
            repaint();
            return 0;
        case WM_LBUTTONUP:
        case WM_LBUTTONDBLCLK:
        case WM_RBUTTONUP: {
            clearHint();
            int id = findHit(mx, my);
            if(panning && m==WM_LBUTTONUP){panning=false; ReleaseCapture(); return 0;}
            if(tourStep>=0 || enlarged){
                if(m==WM_LBUTTONUP)act(id);
                if(enlarged && m==WM_RBUTTONUP)act(CoverMenu);
                if(enlarged && m==WM_LBUTTONDBLCLK) { coverZoom=1./scale; repaint(); }
                return 0;
            }
            if (m==WM_RBUTTONUP && id==ChangeTheme) {
                if (available && appearance::editor(cfg,false)) {
                    appearance::remember(cfg);
                    applyAppearance();
                }
                return 0;
            }
            if (statusHits.count(id)) {
                if (m == WM_LBUTTONUP && !busy) {
                    int i = statusHits.at(id);
                    int old=focusId;
                    focusId=i;
                    act(Inspector);
                    focusId=old;
                }
                return 0;
            }
            if (id < 0) {
                int i = -id;
                if (m == WM_RBUTTONUP) {
                    if (!selected.count(i))
                        selectItem(i);
                    tools(true);
                } else if (m == WM_LBUTTONDBLCLK) {
                    focusId = i;
                    act(Inspector);
                } else
                    selectItem(i,
                               a & MK_CONTROL || (fa ? mx > tableBox.x + tableBox.d - 34 : mx < tableBox.x + 33),
                               a & MK_SHIFT);
            } else if (m == WM_RBUTTONUP)
                tools(false);
            else if (m == WM_LBUTTONUP)
                act(id);
            return 0;
        }
        case WM_TIMER:
            if(a==guideTimer) {
                if(tourStep<0 || GetTickCount64()-lessonTime>=340) {KillTimer(h,guideTimer);lessonTime=0;}
                repaint();return 0;
            }
            if (a == 1) {
                shown = (!cfg.value("animation", true) || cfg.value("low", false))
                            ? progress
                            : shown + (progress - shown) * .43;
                if (!IsIconic(h))
                    repaint();
            }
            if (a == 3) {
                toasty.clear();
                KillTimer(h, 3);
                repaint();
            }
            if (a == 7) {
                KillTimer(h, 7);
                if (!busy && tourStep<0) tooltip(hover);
            }
            if (a == 6 && !busy && needsInfo) {
                KillTimer(h, 6);
                needsInfo = false;
                if (items.count(focusId))
                    call({{"op", "info"}, {"id", focusId}});
            }
            return 0;
        case WM_SYSKEYDOWN:
            if(a==VK_F10 && !enlarged && tourStep<0 && !(GetKeyState(VK_MENU)&0x8000)){
                act(Bridge); return 0;
            }
            break;
        case WM_KEYDOWN: {
            bool ctrl=GetKeyState(VK_CONTROL)<0,shift=GetKeyState(VK_SHIFT)<0;
            if(tourStep>=0){
                if(a==VK_HOME || a==VK_END) {tourStep=a==VK_HOME?0:int(lessons.size())-1;highlightLesson();repaint();}
                if(a==VK_ESCAPE)finishTour();
                if(a==VK_RETURN || a==VK_NEXT || a==VK_RIGHT) act(TourNext);
                if(a==VK_PRIOR || a==VK_LEFT) act(TourBack);
                return 0;
            }
            if(enlarged){
                if(a==VK_ESCAPE)closeLarge();
                if(ctrl && a=='S')act(info.value("count",0)>0?SaveCover:SavePreview);
                if(ctrl && a=='C')act(CopyCover);
                if(a==VK_LEFT)act(PrevCover);
                if(a==VK_RIGHT)act(NextCover);
                if(a==VK_OEM_PLUS || a==VK_ADD)changeZoom(1);
                if(a==VK_OEM_MINUS || a==VK_SUBTRACT)changeZoom(-1);
                if(a=='0')changeZoom(0);
                if(a=='1'){coverZoom=1./scale;repaint();}
                return 0;
            }
            if(a==VK_F4)act(Metadata);
            if(a==VK_F5)act(ConvertMedia);
            if(a==VK_F6)act(Tutorial);
            if(a==VK_F7)act(GuidedTour);
            if(a==VK_F8)act(CodecManager);
            if(a==VK_F9)act(Support);
            if(a==VK_F10){act(Bridge);return 0;}
            if(a==VK_F11){act(Hints);return 0;}
            if(ctrl && a==VK_F3){act(Published);return 0;}
            if (ctrl) {
                if (a == 'O')
                    act(shift ? AddFolder : Add);
                if (a == 'A')
                    act(SelectAll);
                if (a == 'I')
                    act(Invert);
                if (a == 'F')
                    act(Search);
                if (a == 'D')
                    act(Preview);
                if (a == VK_RETURN)
                    act(Start);
                if (a == VK_OEM_COMMA)
                    act(OpenSettings);
                if (a >= '1' && a <= '9' && int(profiles.size()) > int(a - '1') && !busy) {
                    auto i = profiles.begin();
                    advance(i, int(a - '1'));
                    endSessionPatch();
                    active = i.key();
                    cfg = merged(defaults, i.value());
                    applyAppearance();
                }
            } else {
                if (a == VK_F1)
                    act(Help);
                if (a == VK_F2)
                    act(Fields);
                if (a == VK_F3 || a == VK_RETURN)
                    act(Inspector);
                if (a == VK_DELETE)
                    act(Remove);
                if (a == VK_ESCAPE)
                    act(ResetFilter);
                if ((a == VK_DOWN || a == VK_UP || a == VK_HOME || a == VK_END || a == VK_NEXT ||
                     a == VK_PRIOR) &&
                    !view.empty()) {
                    int at = find(view.begin(), view.end(), focusId) - view.begin();
                    at = clamp(a == VK_HOME  ? 0
                               : a == VK_END ? (int)view.size() - 1
                                             : at + (a == VK_DOWN   ? 1
                                                     : a == VK_UP   ? -1
                                                     : a == VK_NEXT ? visible
                                                                    : -visible),
                               0, int(view.size()) - 1);
                    selectItem(view[at], false, shift);
                    pos = clamp(pos, max(0, at - visible + 1), at);
                    repaint();
                }
            }
            return 0;
        }
        case WM_CLOSE: {
            if (processing) {
                if (ask(T(L"ابتدا عملیات جاری متوقف بشه؟", L"Cancel the current batch first?")))
                    act(Cancel);
                return 0;
            }
            if (busy && !control.empty()) {
                ofstream(control / L"stop").close();
            }
            WINDOWPLACEMENT wp{sizeof(wp)};
            GetWindowPlacement(h, &wp);
            RECT r = wp.rcNormalPosition;
            settings["width"] = r.right - r.left;
            settings["height"] = r.bottom - r.top;
            if (available)
                savePrefs();
            if (!control.empty())
                DeleteFileW((control / L"pause").c_str());
            closing=true;
            sendJob({{"op", "quit"}});
            DestroyWindow(h);
            return 0;
        }
        case WM_DESTROY:
            PostQuitMessage(0);
            return 0;
        }
    } catch (const exception &e) {
        if (m != WM_PAINT)
            errorbox(wide(e.what()));
        else
            ValidateRect(h, NULL);
        return 0;
    }
    return DefWindowProcW(h, m, a, b);
}
int WINAPI wWinMain(HINSTANCE in, HINSTANCE, PWSTR, int show) {
    instance = in;
    SetDefaultDllDirectories(LOAD_LIBRARY_SEARCH_SYSTEM32 | LOAD_LIBRARY_SEARCH_APPLICATION_DIR);
    wchar_t path[32768];
    GetModuleFileNameW(0, path, 32768);
    module = path;
    homeDir = module.parent_path();
    preferences = homeDir / L"MediaClean.settings.json";
    int argc;
    auto argv = CommandLineToArgvW(GetCommandLineW(), &argc);
    for (int i = 1; i < argc; i++)
        startFiles.push_back(argv[i]);
    LocalFree(argv);
    if (any_of(startFiles.begin(), startFiles.end(), [](auto &s) { return s.rfind(L"--", 0) == 0; })) {
        if (AttachConsole(ATTACH_PARENT_PROCESS))
            SetConsoleOutputCP(CP_UTF8);
        return engine(true, startFiles);
    }
    CoInitializeEx(NULL, COINIT_APARTMENTTHREADED);
    GdiplusStartupInput gd;
    ULONG_PTR token;
    GdiplusStartup(&token, &gd, NULL);
    INITCOMMONCONTROLSEX cc{sizeof(cc), ICC_STANDARD_CLASSES | ICC_WIN95_CLASSES};
    InitCommonControlsEx(&cc);
    try {
        loadPreferences();
        hintsEnabled = settings.value("hoverTips",true);
    } catch (...) {
        settings = cfg = profiles = J::object();
        repairedSettings=true;
        theme(0, 0);
    }
    WNDCLASSEXW wc{sizeof(wc)};
    wc.hInstance = in;
    wc.hIcon = LoadIconW(in, MAKEINTRESOURCE(1));
    wc.hCursor = LoadCursorW(0, IDC_ARROW);
    wc.lpszClassName = L"MediaClean.Main";
    wc.style = CS_DBLCLKS;
    wc.lpfnWndProc = windowProc;
    RegisterClassExW(&wc);
    wc.lpfnWndProc = Form::proc;
    wc.lpszClassName = L"MediaClean.Form";
    wc.style = 0;
    RegisterClassExW(&wc);
    RECT wa;
    SystemParametersInfoW(SPI_GETWORKAREA, 0, &wa, 0);
    int sw = wa.right - wa.left, sh = wa.bottom - wa.top;
    auto dc = GetDC(0);
    scale = GetDeviceCaps(dc, LOGPIXELSX) / 96.;
    ReleaseDC(0, dc);
    int wd = min(sw, max(px(560), settings.value("width", px(1150)))),
        ht = min(sh, max(px(470), settings.value("height", px(790))));
    mainWin = CreateWindowExW(WS_EX_ACCEPTFILES, L"MediaClean.Main", L"MediaClean   •   2.6.0", WS_OVERLAPPEDWINDOW,
                              wa.left + (sw - wd) / 2, wa.top + (sh - ht) / 2, wd, ht, NULL, NULL, in, NULL);
    if (!mainWin)
        return 1;
    dark(mainWin);
    uiDPI(mainWin);
    DragAcceptFiles(mainWin, TRUE);
    ShowWindow(mainWin, show);
    UpdateWindow(mainWin);
    core = thread([] { engine(false, {}); });
    if (SUCCEEDED(CoCreateInstance(CLSID_TaskbarList, NULL, CLSCTX_INPROC_SERVER, IID_PPV_ARGS(&taskbar))))
        taskbar->HrInit();
    MSG msg;
    while (GetMessageW(&msg, NULL, 0, 0) > 0) {
        TranslateMessage(&msg);
        DispatchMessageW(&msg);
    }
    if (taskbar)
        taskbar->Release();
    closeLarge();
    thumb.reset();
    freeFonts();
    GdiplusShutdown(token);
    CoUninitialize();
    if (core.joinable()) {waitForShutdown();core.join();}
    return 0;
}
