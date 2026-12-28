// Device-independent paint helpers. Text is laid out using Windows' Unicode shaping.
using RGB24 = unsigned;
struct Box {
    int x = 0, y = 0, d = 0, h = 0;
    bool hit(int a, int b) const {
        return a >= x && a < x + d && b >= y && b < y + h;
    }
    Box pad(int u, int v) const {
        return {x + u, y + v, d - 2 * u, h - 2 * v};
    }
};
static double scale = 1;
static int px(int n) {
    return lround(n * scale);
}
static RECT rect(Box b) {
    return {px(b.x), px(b.y), px(b.x + b.d), px(b.y + b.h)};
}
static bool fa = true, night = true;
static int mode = 0;
static w T(const wchar_t *f, const wchar_t *e) {
    return fa ? f : e;
}
struct Theme {
    RGB24 bg, panel, surface, border, ink, muted, accent, blue, red, amber, btn;
};
static Theme cm;
static RGB24 mix(RGB24 a, RGB24 b, int pct);

// Preserve the original four accent indices, even for custom colors #000000–#000003.
static int customAccent(RGB24 rgb) {
    return rgb <= 3 ? int(rgb | 0x1000000) : int(rgb);
}
static double luminance(RGB24 color) {
    auto linear = [](unsigned channel) {
        double v = (channel & 255) / 255.;
        return v <= .04045 ? v / 12.92 : pow((v + .055) / 1.055, 2.4);
    };
    return .2126 * linear(color >> 16) + .7152 * linear(color >> 8) + .0722 * linear(color);
}
static RGB24 tone(RGB24 rgb, bool lighten, double limit) {
    for (int pct = 0; pct < 100; pct += 2) {
        RGB24 candidate = mix(rgb, lighten ? 0xFFFFFF : 0, pct);
        if (lighten ? luminance(candidate) >= limit : luminance(candidate) <= limit)
            return candidate;
    }
    return lighten ? 0xFFFFFF : 0;
}
static bool darkPalette(int t) {
    if (t != 2) return t == 0 || t == 3 || t == 4;
    DWORD light = 1, n = sizeof(light);
    RegGetValueW(HKEY_CURRENT_USER, L"Software\\Microsoft\\Windows\\CurrentVersion\\Themes\\Personalize",
                 L"AppsUseLightTheme", RRF_RT_REG_DWORD, nullptr, &light, &n);
    return !light;
}
static Theme palette(int t, bool dark, int accent, int base) {
    if (t == 3) return {0, 0, 0x161616, 0xEEEEEE, 0xFFFFFF, 0xEEEEEE, 0xFFFF00, 0x70DFFF,
                        0xFF8090, 0xFFFF00, 0};
    Theme p = dark ? Theme{0x090F20, 0x121D36, 0x1C2B49, 0x354B70, 0xF5F8FF, 0xAFC3E0,
                           0x53EBD0, 0x8ABEFF, 0xFF91A9, 0xFFD083, 0x06252B}
                   : Theme{0xEDF2FA, 0xFFFFFF, 0xF1F6FE, 0xC2D2E8, 0x102549, 0x475D7F,
                           0x006B61, 0x3059C0, 0xAC2542, 0x895000, 0xFFFFFF};
    if (t == 4)
        p = {0x080C12, 0x10161E, 0x1C2430, 0x374352, 0xD8E0E8, 0xA2AFBF,
             0x77D7BE, 0xA7B4E7, 0xEA9BB3, 0xE2C288, 0x071E20};
    if (t == 5)
        p = {0xF5F0E8, 0xFFFCF5, 0xF7F3EB, 0xD9CEC1, 0x29241F, 0x65594F,
             0x88502C, 0x405E91, 0x9A3450, 0x805008, 0xFFFFFF};
    if (base >= 0) {
        // Match the chosen hue to the selected light/dark surface. Always
        // retain the exact RGB in the profile and the recent colors list.
        p.bg = tone(base, !dark, dark ? .014 : .82);
        p.panel = mix(p.bg, 0xFFFFFF, dark ? 4 : 70);
        p.surface = mix(p.bg, 0xFFFFFF, dark ? 9 : 25);
        p.border = mix(p.panel, p.ink, dark ? 21 : 18);
    }
    if (accent)
        p.accent = accent == 1 ? p.blue
                 : accent == 2 ? (dark ? 0xCAB2FF : 0x6243C4)
                 : accent == 3 ? p.amber : RGB24(accent & 0xffffff);
    if (base >= 0 || accent > 0) {
        // The accent doubles as small text on controls as well as button fill.
        double background = luminance(dark ? p.surface : p.bg) + .05;
        p.accent = tone(p.accent, dark, background * (dark ? 5.2 : 1./5.2) - .05);
    }
    p.btn = dark ? 0x061418 : 0xFFFFFF;
    return p;
}
static void theme(int t, int accent, int base = -1) {
    night = darkPalette(t);
    cm = palette(t, night, accent, base);
}
static COLORREF cr(RGB24 c) {
    return RGB((c >> 16) & 255, (c >> 8) & 255, c & 255);
}
static Color co(RGB24 c) {
    return Color(255, c >> 16, c >> 8, c);
}
static RGB24 mix(RGB24 a, RGB24 b, int pct) {
    unsigned f = 0;
    for (int s : {0, 8, 16})
        f |= (((a >> s & 255) * (100 - pct) + (b >> s & 255) * pct) / 100) << s;
    return f;
}
static map<int, HFONT> fonts;
static HFONT font(int sz, int weight = 400, int family = 0) {
    int h = px(sz);
    // Segoe UI ships with Windows and shapes both Persian and English labels.
    if (weight == 500) weight = 600;
    int k = h * 10000 + weight * 10 + family;
    if (!fonts.count(k))
        fonts[k] = CreateFontW(-h, 0, 0, 0, weight, 0, 0, 0, DEFAULT_CHARSET, 0, 0, CLEARTYPE_QUALITY, 0,
                               family == 2   ? L"Consolas"
                               : weight == 600 ? L"Segoe UI Semibold" : L"Segoe UI");
    return fonts[k];
}
static void freeFonts() {
    for (auto &it : fonts)
        DeleteObject(it.second);
    fonts.clear();
}
static w single(w s) {
    for (auto &c : s)
        if (c == L'\r' || c == L'\n' || c == L'\t')
            c = L' ';
    return s;
}
static bool rtl(const w &s) {
    for (auto c : s) {
        if (c >= 0x600 && c <= 0x8ff)
            return true;
        if (c > 64 && c < 123)
            return false;
    }
    return false;
}
static w lines(w s) {
    w o;
    for (auto c : s) {
        if (c == L'\r')
            continue;
        if (c == L'\n')
            o += L'\r';
        o += c;
    }
    return o;
}
static w content(HWND h) {
    int n = GetWindowTextLengthW(h);
    w s(n + 1, 0);
    GetWindowTextW(h, &s[0], n + 1);
    s.resize(n);
    return s;
}
static w lower(w s) {
    if (!s.empty())
        CharLowerBuffW(s.data(), s.size());
    return s;
}
static void dark(HWND h) {
    BOOL b = night;
    DwmSetWindowAttribute(h, 20, &b, sizeof(b));
}
static bool clipText(const w &s) {
    if (!OpenClipboard(mainWin))
        return false;
    bool copied = false;
    auto mem = GlobalAlloc(GMEM_MOVEABLE, (s.size() + 1) * sizeof(wchar_t));
    if (mem) {
        void *p = GlobalLock(mem);
        if (p) {
            memcpy(p, s.c_str(), (s.size() + 1) * 2);
            GlobalUnlock(mem);
            copied = EmptyClipboard() && SetClipboardData(CF_UNICODETEXT, mem);
            if (!copied)
                GlobalFree(mem);
        } else
            GlobalFree(mem);
    }
    CloseClipboard();
    return copied;
}
struct Canvas {
    HWND h;
    HDC target, dc;
    HBITMAP back;
    HGDIOBJ old;
    PAINTSTRUCT ps;
    RECT r;
    Graphics *g;
    // A supplied DC belongs to an owner-drawn child, whose caller owns the paint cycle.
    bool ownPaint;
    Canvas(const Canvas &) = delete;
    Canvas &operator=(const Canvas &) = delete;
    Canvas(HWND hw, HDC supplied = nullptr) : h(hw), ownPaint(!supplied) {
        target = ownPaint ? BeginPaint(h, &ps) : supplied;
        GetClientRect(h, &r);
        dc = CreateCompatibleDC(target);
        back = CreateCompatibleBitmap(target, r.right, r.bottom);
        old = SelectObject(dc, back);
        SetBkMode(dc, TRANSPARENT);
        g = new Graphics(dc);
        g->SetSmoothingMode(SmoothingModeAntiAlias);
        g->SetInterpolationMode(InterpolationModeHighQualityBicubic);
        g->ScaleTransform((REAL)scale, (REAL)scale);
        g->Clear(co(cm.bg));
    }
    ~Canvas() {
        delete g;
        BitBlt(target, 0, 0, r.right, r.bottom, dc, 0, 0, SRCCOPY);
        SelectObject(dc, old);
        DeleteObject(back);
        DeleteDC(dc);
        if (ownPaint)
            EndPaint(h, &ps);
    }
    void fill(Box b, RGB24 c) {
        if (b.d < 1 || b.h < 1)
            return;
        SolidBrush br(co(c));
        g->FillRectangle(&br, b.x, b.y, b.d, b.h);
    }
    void line(int x, int y, int u, int v, RGB24 c, float sw = 1.0f) {
        Pen p(co(c), sw);
        p.SetStartCap(LineCapRound);
        p.SetEndCap(LineCapRound);
        g->DrawLine(&p, x, y, u, v);
    }
    void dot(int x, int y, int a, RGB24 c) {
        SolidBrush br(co(c));
        g->FillEllipse(&br, x - a, y - a, 2 * a, 2 * a);
    }
    void path(GraphicsPath &z, Box b, int a) {
        int x = b.x, y = b.y, d = b.d - 1, h = b.h - 1, s = min({2 * a, d, h});
        if (s < 2) {
            z.AddRectangle(Rect(x, y, b.d, b.h));
            return;
        }
        z.AddArc(x, y, s, s, 180, 90);
        z.AddArc(x + d - s, y, s, s, 270, 90);
        z.AddArc(x + d - s, y + h - s, s, s, 0, 90);
        z.AddArc(x, y + h - s, s, s, 90, 90);
        z.CloseFigure();
    }
    void box(Box b, int a, RGB24 c, RGB24 edge = 0, RGB24 end = 0) {
        if (b.d < 1 || b.h < 1)
            return;
        GraphicsPath z;
        path(z, b, a);
        // A quiet highlight differentiates large panels from flat controls.
        if (!end && mode != 3 && edge == cm.border && c == cm.panel && b.h >= 120) {
            end = c;
            c = mix(c, cm.blue, night ? 5 : 3);
        }
        if (end) {
            LinearGradientBrush br(Point(b.x, b.y), Point(b.x + b.d, b.y + b.h / 2), co(c), co(end));
            g->FillPath(&br, &z);
        } else {
            SolidBrush br(co(c));
            g->FillPath(&br, &z);
        }
        if (edge) {
            Pen p(co(edge), 1);
            g->DrawPath(&p, &z);
        }
    }
    void txt(Box b, w text, RGB24 color, int sz = 14, int weight = 400, int align = 0, bool wrap = false,
             int type = 0) {
        if (text.empty() || b.d < 2 || b.h < 2)
            return;
        bool ar = rtl(text);
        auto f = SelectObject(dc, font(sz, weight, type ? type : ar ? 1 : 0));
        RECT a = rect(b);
        SetTextColor(dc, cr(color));
        UINT flags = DT_NOPREFIX | DT_END_ELLIPSIS |
                     (align == 0   ? DT_CENTER
                      : align == 1 ? DT_RIGHT
                                   : DT_LEFT) |
                     (wrap ? DT_WORDBREAK | DT_EDITCONTROL : DT_SINGLELINE | DT_VCENTER) |
                     (ar ? DT_RTLREADING : 0);
        DrawTextW(dc, text.c_str(), int(text.size()), &a, flags);
        SelectObject(dc, f);
    }
    void label(Box b, w s, RGB24 col, int sz = 14, int weight = 400, bool wrap = false) {
        txt(b, s, col, sz, weight, fa ? 1 : -1, wrap);
    }
    void sparkle(int x, int y, int radius, RGB24 col) {
        GraphicsPath z;
        int a = radius, t = radius / 4;
        Point ps[] = {{x, y - a}, {x + t, y - t}, {x + a, y}, {x + t, y + t},
                      {x, y + a}, {x - t, y + t}, {x - a, y}, {x - t, y - t}};
        z.AddPolygon(ps, 8);
        SolidBrush br(co(col));
        g->FillPath(&br, &z);
    }
    void logo(int x, int y);
    void glyph(int x, int y, int k, RGB24 c);
};
#include "style.hpp"

static vector<w> pickFiles(HWND owner, bool many = false, bool folders = false, w file = L"",
                           const wchar_t *pairs = L"Files\0*.*\0\0") {
    vector<w> out;
    if (folders) {
        IFileOpenDialog *p = nullptr;
        if (SUCCEEDED(CoCreateInstance(CLSID_FileOpenDialog, 0, CLSCTX_INPROC_SERVER, IID_PPV_ARGS(&p)))) {
            FILEOPENDIALOGOPTIONS o;
            p->GetOptions(&o);
            p->SetOptions(o | FOS_PICKFOLDERS | FOS_FORCEFILESYSTEM | FOS_DONTADDTORECENT);
            if (SUCCEEDED(p->Show(owner))) {
                IShellItem *q = nullptr;
                if (SUCCEEDED(p->GetResult(&q))) {
                    LPWSTR s;
                    if (SUCCEEDED(q->GetDisplayName(SIGDN_FILESYSPATH, &s))) {
                        out.push_back(s);
                        CoTaskMemFree(s);
                    }
                    q->Release();
                }
            }
            p->Release();
        }
        return out;
    }
    vector<wchar_t> buf(262144, 0);
    if (!file.empty())
        wcscpy(buf.data(), file.c_str());
    OPENFILENAMEW dlg{};
    dlg.lStructSize = sizeof(dlg);
    dlg.hwndOwner = owner;
    dlg.lpstrFilter = pairs;
    dlg.lpstrFile = buf.data();
    dlg.nMaxFile = buf.size();
    dlg.Flags = OFN_EXPLORER | OFN_DONTADDTORECENT | OFN_NOCHANGEDIR | OFN_PATHMUSTEXIST |
                (file.empty() ? OFN_FILEMUSTEXIST : OFN_NOTESTFILECREATE) | (many ? OFN_ALLOWMULTISELECT : 0);
    if (file.empty() ? GetOpenFileNameW(&dlg) : GetSaveFileNameW(&dlg)) {
        w prefix = buf.data();
        const wchar_t *v = &buf[prefix.size() + 1];
        if (!many || !*v)
            out.push_back(prefix);
        else
            while (*v) {
                out.push_back((fs::path(prefix) / v).wstring());
                v += wcslen(v) + 1;
            }
    }
    return out;
}
static void shellFolder(w path, bool select = false) {
    auto param = select ? L"/select," + quote(path) : quote(path);
    w exe(32768, 0);
    exe.resize(GetWindowsDirectoryW(exe.data(), 32768));
    exe += L"\\explorer.exe";
    ShellExecuteW(mainWin, L"open", exe.c_str(), param.c_str(), NULL, SW_SHOWNORMAL);
}
