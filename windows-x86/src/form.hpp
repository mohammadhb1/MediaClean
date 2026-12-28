// One composited viewport clips all scrollable fields. The header and footer are fixed.
static bool hintsEnabled = true;
static void toggleHints();
static bool guideMotionAllowed();
static constexpr int questionOffset = 2000;
static constexpr UINT_PTR guideTimer = 18;
static const UINT DOFOCUS = WM_APP + 12;
static w editorValue(HWND h) {
    w t = content(h);
    t.erase(remove(t.begin(), t.end(), L'\r'), t.end());
    return t;
}
struct Field {
    string key;
    w title;
    int type = 0, height = 32;
    vector<w> choices;
    HWND box = nullptr, browse = nullptr;
    int y = 0, h = 0;
    bool stacked = false;
    w explanation;
    int explanationHeight = 0;
    bool locked = false;
    vector<w> choiceNotes;
    HWND question = nullptr;
    int guideIndex = -1, labelHeight = 28;
    w heading;
    int headingHeight = 0;
    bool divider = false;
    int helpWidth() const { return guideIndex < 0 ? 0 : 32; }
};
struct Form {
    J data;
    w title, sub, okText, second, extraText;
    bool backButton = false;
    HWND backNav = nullptr, extra = nullptr;
    int result = 0, guideStep = -1;
    vector<Field> fields;
    std::function<void(Canvas &, Box)> illustration;
    std::function<void(int)> onChoice;
    std::function<void(Field &)> onInput, onBrowse;
    map<string,vector<RGB24>> swatches;
    HWND hw = nullptr, body = nullptr, ok = nullptr, other = nullptr, cancel = nullptr,
         tipsWindow = nullptr, hot = nullptr;
    HBRUSH field = nullptr;
    int offset = 0, full = 0, width = 0, height = 0, first = 80, footer = 68, page = 1, margin = 22;
    bool built = false, arranging = false;
    double displayScale = scale;
    UINT screenDpi = 96;
    map<string, w> tips;
    set<string> changedKeys;
    map<string, w> notes;
    struct Guide {
        vector<int> stops;
        int cursor = -1;
        int savedOffset = 0;
        ULONGLONG started = 0;
        int previousCount = 0;
        HWND dismiss = nullptr;
        HWND launch = nullptr, back = nullptr, next = nullptr, tryField = nullptr, oldFocus = nullptr;
        bool active() const { return cursor >= 0; }
    } tour;
    static inline bool startWithTour = false;
    static inline string firstTourKey;
    // The main walkthrough can hand the very next dialog a specific destination.
    static void tourNext(string key = {}) {
        firstTourKey = std::move(key);
        startWithTour = true;
    }
    Field *currentStep();
    int stepIndex(const string &key) const;
    void showStep(int cursor);
    void leaveTour(bool focusTarget = false);
    bool guideCommand(int id);
    void prepareHints();
    void syncDependencies();
    w hint(const Field &f) const;
    w tourText();
    void inlineHelp(const string &k, const w &s) { notes[k] = s; }
    bool economy = false;
    w normalThreads;

    // The main window may still repaint on a different monitor while this dialog is open.
    struct LocalScale {
        double previous = scale;
        LocalScale(double value) { scale = value; }
        ~LocalScale() { scale = previous; }
    };
    Form(w name, w note, J j = J::object())
        : data(j.is_object() ? j : J::object()), title(name), sub(note), okText(T(L"ذخیره", L"Save")) {}
    void check(string k, w s) { fields.push_back({k, s, 1, 36}); }
    void edit(string k, w s, int h = 34, int t = 0) { fields.push_back({k, s, t, h}); }
    void group(w s) { fields.push_back({"", s, 4, 34}); }
    void help(w s, int h = 50) { fields.push_back({"", s, 5, h}); }
    void combo(string k, w s, vector<w> choices, vector<w> descriptions = {}) {
        fields.push_back({k, s, 2, 36, std::move(choices)});
        fields.back().choiceNotes = std::move(descriptions);
    }
    void choose(string k, w s) { fields.push_back({k, s, 6, 34}); }
    void tip(const string &k, const w &s) { tips[k] = s; }
    bool dirty(const string &k) const { return changedKeys.count(k) != 0; }
    Field *byId(int id) {
        int idx = id - 100;
        return idx >= 0 && idx < int(fields.size()) ? &fields[idx] : nullptr;
    }
    void registerTip(Field &f) {
        if (!f.box || !tips.count(f.key) || tips[f.key].empty())
            return;
        if (!tipsWindow) {
            tipsWindow = CreateWindowExW(WS_EX_TOPMOST, TOOLTIPS_CLASSW, nullptr,
                                         WS_POPUP | TTS_ALWAYSTIP | TTS_NOPREFIX,
                                         CW_USEDEFAULT, CW_USEDEFAULT, CW_USEDEFAULT, CW_USEDEFAULT,
                                         hw, nullptr, instance, nullptr);
            if (!tipsWindow)
                return;
            SendMessageW(tipsWindow, TTM_SETMAXTIPWIDTH, 0, px(340));
            SendMessageW(tipsWindow, TTM_SETDELAYTIME, TTDT_INITIAL, 260);
            SendMessageW(tipsWindow, TTM_SETDELAYTIME, TTDT_RESHOW, 65);
            SendMessageW(tipsWindow, TTM_SETDELAYTIME, TTDT_AUTOPOP, 5200);
            SendMessageW(tipsWindow, TTM_ACTIVATE, hintsEnabled, 0);
            SetWindowTheme(tipsWindow, night ? L"DarkMode_Explorer" : L"Explorer", nullptr);
        }
        TOOLINFOW ti{sizeof(ti)};
        ti.uFlags = TTF_IDISHWND | TTF_SUBCLASS | (fa ? TTF_RTLREADING : 0);
        ti.hwnd = body;
        ti.uId = reinterpret_cast<UINT_PTR>(f.box);
        ti.lpszText = tips[f.key].data();
        SendMessageW(tipsWindow, TTM_ADDTOOLW, 0, (LPARAM)&ti);
    }
    // Keep the native combo keyboard, accessibility and popup, but paint its closed face
    // and its list independently so neither depends on a Windows dark-theme setting.
    void comboFace(HWND h, Field &f, HDC dc) {
        Canvas c(h, dc);
        int d = lround(c.r.right / scale), ht = lround(c.r.bottom / scale);
        bool focused = GetFocus() == h || currentStep() == &f;
        c.box({0, 0, d, ht}, 8, mix(cm.surface, cm.ink, hot == h ? 5 : 0),
              focused ? cm.accent : hot == h ? cm.muted : cm.border);
        int i = int(SendMessageW(h, CB_GETCURSEL, 0, 0));
        if (i >= 0 && i < int(f.choices.size())) {
            auto colors = swatches.find(f.key);
            bool chip = colors != swatches.end() && i < int(colors->second.size());
            if (chip)
                c.box({fa ? d-29 : 10, ht/2-9, 18, 18}, 5, colors->second[i], cm.muted);
            c.label({fa ? 36 : chip ? 36 : 12, 0, d - (chip ? 72 : 48), ht}, f.choices[i],
                    tour.active() && !focused ? cm.muted : cm.ink, 14, 500);
        }
        c.glyph(fa ? 18 : d - 18, ht / 2, 12, focused ? cm.accent : cm.muted);
    }
    static LRESULT CALLBACK inputProc(HWND h, UINT m, WPARAM a, LPARAM b, UINT_PTR, DWORD_PTR ref) {
        auto self = reinterpret_cast<Form *>(ref);
        LocalScale scope(self->displayScale);
        Field *f = self->byId(GetDlgCtrlID(h));
        bool combo = f && f->type == 2;
        bool nativeEdit = f && f->type != 1 && !combo;
        if (m == WM_KEYDOWN && nativeEdit && a == 'A' && GetKeyState(VK_CONTROL) < 0) {
            SendMessageW(h, EM_SETSEL, 0, -1);
            return 0;
        }
        if (m == WM_MOUSEMOVE && self->hot != h) {
            HWND old = self->hot;
            self->hot = h;
            TRACKMOUSEEVENT track{sizeof(track), TME_LEAVE, h, 0};
            TrackMouseEvent(&track);
            if (old)
                InvalidateRect(old, nullptr, FALSE);
            InvalidateRect(h, nullptr, FALSE);
        } else if (m == WM_MOUSELEAVE && self->hot == h) {
            self->hot = nullptr;
            InvalidateRect(h, nullptr, FALSE);
        }
        if (m == WM_SETFOCUS || m == WM_KILLFOCUS) {
            if (m == WM_SETFOCUS && GetParent(h) == self->body)
                PostMessageW(self->hw, DOFOCUS, (WPARAM)h, 0);
            InvalidateRect(h, nullptr, FALSE);
            if (nativeEdit)
                InvalidateRect(self->body, nullptr, FALSE);
        }
        if (!nativeEdit && m == WM_ERASEBKGND)
            return 1;
        if (combo && (m == WM_PAINT || (m == WM_PRINTCLIENT && a))) {
            PAINTSTRUCT ps{};
            HDC dc = m == WM_PAINT ? BeginPaint(h, &ps) : (HDC)a;
            if (dc)
                self->comboFace(h, *f, dc);
            if (m == WM_PAINT)
                EndPaint(h, &ps);
            return 0;
        }
        auto ret = DefSubclassProc(h, m, a, b);
        if (combo && m == CB_SETCURSEL && self->built) {
            self->syncDependencies();
            if (!f->choiceNotes.empty()) InvalidateRect(self->body, nullptr, FALSE);
        }
        if (combo && (m == CB_SETCURSEL || m == WM_KEYDOWN || m == WM_LBUTTONUP ||
                      m == WM_SETFOCUS || m == WM_KILLFOCUS))
            InvalidateRect(h, nullptr, FALSE);
        return ret;
    }
    void attach(HWND h) {
        if (h)
            SetWindowSubclass(h, inputProc, 1, reinterpret_cast<DWORD_PTR>(this));
    }
    void refreshFonts() {
        for (auto &f : fields) {
            if (!f.box)
                continue;
            SendMessageW(f.box, WM_SETFONT, (WPARAM)font(f.type == 7 ? 14 : 15, 400, fa), FALSE);
            if (f.type == 2) {
                SendMessageW(f.box, CB_SETITEMHEIGHT, 0, px(32));
                SendMessageW(f.box, CB_SETITEMHEIGHT, (WPARAM)-1, max(1, px(36) - 6));
            } else if (f.type != 1) {
                SendMessageW(f.box, EM_SETMARGINS, EC_LEFTMARGIN | EC_RIGHTMARGIN, MAKELONG(px(5), px(5)));
            }
        }
    }
    bool make() {
        dark(hw);
        field = CreateSolidBrush(cr(cm.surface));
        auto getDpi = (UINT(WINAPI *)(HWND))GetProcAddress(GetModuleHandleW(L"user32"), "GetDpiForWindow");
        if (getDpi)
            screenDpi = max(1u, getDpi(hw));
        body = CreateWindowExW(WS_EX_CONTROLPARENT | WS_EX_COMPOSITED, L"MediaClean.Form", L"",
                               WS_CHILD | WS_VISIBLE | WS_CLIPCHILDREN, 0, 0, 1, 1, hw,
                               (HMENU)(intptr_t)30, instance, this);
        if (!body || !field)
            return false;
        int id = 99;
        for (auto &f : fields) {
            ++id;
            if (f.type == 4 || f.type == 5)
                continue;
            DWORD sty = WS_CHILD | WS_TABSTOP | WS_VISIBLE | WS_CLIPSIBLINGS;
            DWORD ex = 0;
            const wchar_t *cls = L"EDIT";
            w v;
            if (f.type == 1) {
                cls = L"BUTTON";
                sty |= BS_OWNERDRAW;
            } else if (f.type == 2) {
                cls = L"COMBOBOX";
                sty |= CBS_DROPDOWNLIST | CBS_OWNERDRAWFIXED | CBS_HASSTRINGS | WS_VSCROLL;
            } else {
                v = lines(val(data, f.key));
                if (f.height > 40)
                    sty |= ES_MULTILINE | ES_AUTOVSCROLL | WS_VSCROLL | ES_WANTRETURN;
                else
                    sty |= ES_AUTOHSCROLL;
                if (f.type == 3)
                    sty |= ES_PASSWORD;
                if (f.type == 7)
                    sty |= ES_READONLY;
                if (f.type == 8 || (rtl(v) && f.type != 7))
                    sty |= ES_RIGHT, ex |= WS_EX_RTLREADING;
            }
            f.box = CreateWindowExW(ex, cls, f.type == 1 ? f.title.c_str() : L"", sty, 0, 0, px(360),
                                    px(40), body, (HMENU)(intptr_t)id, instance, nullptr);
            if (!f.box)
                return false;
            SetWindowTheme(f.box, night ? L"DarkMode_Explorer" : L"Explorer", nullptr);
            if (f.type == 1)
                SetWindowLongPtrW(f.box, GWLP_USERDATA, data.value(f.key, false));
            else if (f.type == 2) {
                for (auto &item : f.choices)
                    SendMessageW(f.box, CB_ADDSTRING, 0, (LPARAM)item.c_str());
                SendMessageW(f.box, CB_SETCURSEL, max(0, min(int(f.choices.size()) - 1, data.value(f.key, 0))), 0);
            } else {
                SendMessageW(f.box, EM_SETLIMITTEXT, 16 * 1024 * 1024, 0);
                if (!v.empty())
                    SetWindowTextW(f.box, v.c_str());
                if (f.type == 6) {
                    f.browse = CreateWindowW(L"BUTTON", L"…", WS_VISIBLE | WS_CHILD | BS_OWNERDRAW | WS_TABSTOP,
                                             0, 0, 1, 1, body, (HMENU)(intptr_t)(id + 1000), instance, nullptr);
                    attach(f.browse);
                }
            }
            if (f.guideIndex >= 0) {
                // F1 provides the same action from the native field. A second tab
                // stop per row would double the cost of keyboard navigation.
                w caption = T(L"راهنمای ", L"Help for ") + f.title;
                f.question = CreateWindowW(L"BUTTON", caption.c_str(), WS_VISIBLE | WS_CHILD | BS_OWNERDRAW,
                                           0, 0, 1, 1, body, (HMENU)(intptr_t)(questionOffset + id), instance, nullptr);
                attach(f.question);
            }
            attach(f.box);
            registerTip(f);
        }
        auto bt = [&](int i, const w &s) {
            auto h = CreateWindowW(L"BUTTON", s.c_str(), WS_VISIBLE | WS_CHILD | WS_TABSTOP | BS_OWNERDRAW,
                                   0, 0, 1, 1, hw, (HMENU)(intptr_t)i, instance, nullptr);
            attach(h);
            return h;
        };
        ok = bt(IDOK, okText);
        cancel = bt(IDCANCEL, T(L"بستن", L"Close"));
        if (!second.empty())
            other = bt(11, second);
        if (backButton)
            backNav = bt(16, T(L"بازگشت", L"Back"));
        if (!extraText.empty())
            extra = bt(17, extraText);
        if (!tour.stops.empty()) {
            tour.launch = bt(12, T(L"راهنما", L"Guide"));
            tour.back = bt(13, T(L"قبلی", L"Back"));
            tour.next = bt(14, T(L"بعدی", L"Next"));
            tour.tryField = bt(15, T(L"خودم امتحان می‌کنم", L"Try this setting"));
            tour.dismiss = bt(18, T(L"خروج از راهنما", L"Exit guide"));
            if (!tour.launch || !tour.back || !tour.next || !tour.tryField || !tour.dismiss)
                return false;
            for (HWND h : {tour.next, tour.tryField, tour.back, tour.dismiss})
                ShowWindow(h, SW_HIDE);
        }
        refreshFonts();
        built = true;
        syncDependencies();
        layout();
        return ok && cancel;
    }

    int measure(HDC dc, const w &s, int d, int sz = 14) const {
        if (s.empty())
            return 0;
        RECT rc{0, 0, px(max(30, d)), 0};
        auto old = SelectObject(dc, font(sz, 400, fa));
        DrawTextW(dc, s.c_str(), int(s.size()), &rc, DT_CALCRECT | DT_WORDBREAK | DT_NOPREFIX |
                  (rtl(s) ? DT_RTLREADING : 0));
        SelectObject(dc, old);
        return int(ceil(rc.bottom / scale));
    }
    int editorHeight(const Field &f) const {
        // Keep the edit's own scrollbar reachable on small or high-DPI displays.
        return f.height > 40 && page > 1 ? min(f.height, max(48, page - f.labelHeight - 20)) : f.height;
    }
    int total() {
        int y = 10;
        auto dc = GetDC(hw);
        int available = width - 2 * margin;
        for (auto &f : fields) {
            if (!f.heading.empty()) {
                f.headingHeight = max(48, measure(dc, f.heading, available - 32, 15) + 28);
                y += f.headingHeight;
            } else if (f.divider) y += 10;
            f.y = y;
            f.stacked = false;
            if (f.type == 4)
                f.h = max(f.height+14,measure(dc,f.title,available-32,15)+24);
            else if (f.type == 5)
                f.h = max(f.height, measure(dc, f.title, available - 12) + 16);
            else if (f.type == 1)
                f.h = max(48, measure(dc, f.title, available - 85 - f.helpWidth()) + 21);
            else {
                f.stacked = f.height > 40 || f.type == 6 || f.type == 3 || width < 460 ||
                            measure(dc, f.title, width * 46 / 100 - margin - 20 - f.helpWidth()) > 24;
                if (f.stacked)
                    f.labelHeight = max(28, measure(dc, f.title, available - f.helpWidth() - 6) + 8);
                f.h = f.stacked ? editorHeight(f) + f.labelHeight + 14 : 50;
            }
            int hintWidth = available - (f.type == 1 ? 84 + f.helpWidth() : 12);
            f.explanationHeight = f.explanation.empty() ? 0 :
                                    measure(dc, f.explanation, hintWidth, 13) + 8;
            // Reserve enough room for every choice so switching presets never moves the next row.
            for (const auto &note : f.choiceNotes)
                f.explanationHeight = max(f.explanationHeight, measure(dc, note, hintWidth, 14) + 10);
            f.h += f.explanationHeight;
            y += f.h;
        }
        ReleaseDC(hw, dc);
        return y + 10;
    }
    int range() const { return max(0, full - page); }
    Box fieldBox(const Field &f) const {
        int split = width * 46 / 100;
        int x = f.stacked ? margin : (fa ? margin : split);
        int d = width - (f.stacked ? margin : split) - margin - (f.browse ? 50 : 0);
        return {x, f.y - offset + (f.stacked ? f.labelHeight : 6), max(20, d), editorHeight(f)};
    }
    void positionFields() {
        // Every child, including those just outside the viewport, participates in a single
        // layout transaction. No show/hide, window regions, copied pixels or per-row paints.
        struct Move { HWND h; RECT r; };
        vector<Move> entries;
        entries.reserve(fields.size() + tour.stops.size() + 2);
        auto put = [&](HWND h, Box b, int extra = 0) {
            RECT r = rect(b);
            r.bottom += extra;
            entries.push_back({h, r});
        };
        for (auto &f : fields) {
            if (!f.box)
                continue;
            if (f.question) {
                int center = f.stacked ? f.labelHeight / 2 : f.type == 1 ? f.h / 2 : 24;
                put(f.question, {fa ? width - margin - 26 : margin, f.y - offset + center - 13, 26, 26});
            }
            if (f.type == 1) {
                put(f.box, {margin + (fa ? 0 : f.helpWidth()), f.y - offset + 3,
                            width - 2 * margin - f.helpWidth(), f.h - 6});
                continue;
            }
            Box b = fieldBox(f);
            if (f.browse)
                put(f.browse, {b.x + b.d + 6, b.y, 44, b.h});
            if (f.type == 2)
                put(f.box, b, px(245));
            else
                put(f.box, b.pad(5, f.height > 40 ? 5 : 6));
        }
        constexpr UINT flags = SWP_NOZORDER | SWP_NOACTIVATE | SWP_NOCOPYBITS | SWP_NOREDRAW;
        auto batch = BeginDeferWindowPos(max(1, int(entries.size())));
        for (auto &it : entries) {
            if (!batch)
                break;
            auto &a = it.r;
            batch = DeferWindowPos(batch, it.h, nullptr, a.left, a.top, a.right - a.left, a.bottom - a.top, flags);
        }
        if (!batch || !EndDeferWindowPos(batch)) {
            for (auto &it : entries) {
                auto &a = it.r;
                SetWindowPos(it.h, nullptr, a.left, a.top, a.right - a.left, a.bottom - a.top, flags);
            }
        }
        RedrawWindow(body, nullptr, nullptr, RDW_INVALIDATE | RDW_ALLCHILDREN | RDW_FRAME);
    }
    void layout(bool settled = false) {
        if (!built || arranging)
            return;
        arranging = true;
        RECT rc{};
        GetClientRect(hw, &rc);
        width = max(1, int(lround(rc.right / scale)));
        height = max(1, int(lround(rc.bottom / scale)));
        margin = width < 480 ? 12 : 22;
        auto dc = GetDC(hw);
        if (tour.active()) {
            int descriptionHeight = measure(dc, tourText(), width - 2 * margin - 12);
            first = min(60 + descriptionHeight, max(64, height / 2));
        } else {
            first = min(max(76, 54 + measure(dc, sub, width - 2 * margin - 10)), max(44, height / 3));
        }
        ReleaseDC(hw, dc);
        const bool guided = tour.active();
        const int extras = int(other != nullptr) + int(extra != nullptr) + int(backNav != nullptr);
        const bool multiRow = !guided && (extras >= 2 || (extras && width < 410));
        footer = multiRow ? 106 : height < 260 ? 50 : 68;
        page = max(1, height - first - footer);
        full = total();
        if (auto target = currentStep())
            offset = target->y - max(0, (page - target->h) / 2);
        offset = clamp(offset, 0, range());
        // Set the range only at reflow. A fitting dialog has no disabled white scroll rail.
        SCROLLINFO si{sizeof(si), SIF_RANGE | SIF_PAGE | SIF_POS,
                      0, full - 1, UINT(tour.active() ? full : page), offset};
        SetScrollInfo(hw, SB_VERT, &si, TRUE);
        RECT finalSize{};
        GetClientRect(hw, &finalSize);
        if (!settled && finalSize.right != rc.right) {
            arranging = false;
            layout(true);
            return;
        }
        rc = finalSize;
        SetWindowPos(body, nullptr, 0, px(first), rc.right, max(1, int(rc.bottom) - px(first) - px(footer)),
                     SWP_NOZORDER | SWP_NOACTIVATE | SWP_NOCOPYBITS | SWP_NOREDRAW);
        positionFields();
        const int gap = 8;
        auto place = [&](HWND btn, int x, int d, int row) {
            if (!btn) return;
            int y = height - footer + (multiRow ? 11 + row*46 : (footer-38)/2);
            RECT r = rect({fa ? x : width-x-d, y, d, 38});
            SetWindowPos(btn, nullptr, r.left, r.top, r.right-r.left, r.bottom-r.top,
                         SWP_NOZORDER | SWP_NOACTIVATE | SWP_NOCOPYBITS | SWP_NOREDRAW);
        };
        auto footerRow = [&](HWND firstBtn, HWND mid, HWND last, int row) {
            int room = width - 2*margin - gap*(last ? 2 : 1);
            int a = min(184,room*(last ? 35 : 55)/100);
            int b = min(114,room*(last ? 22 : 45)/100);
            int rest = min(240,room-a-b);
            place(firstBtn,margin,a,row);
            place(mid,margin+a+gap,b,row);
            place(last,width-margin-rest,rest,row);
        };
        if (guided)
            footerRow(tour.next, tour.back, tour.tryField, 0);
        else if (!multiRow)
            footerRow(ok, cancel, other ? other : extra ? extra : backNav, 0);
        else {
            // Stable navigation below the optional task-specific commands.
            footerRow(ok, cancel, width >= 410 ? backNav : nullptr, 1);
            vector<HWND> actions;
            for (auto h : {other,extra,width < 410 ? backNav : nullptr})
                if (h) actions.push_back(h);
            int part = (width-2*margin-gap*(int(actions.size())-1))/max(1,int(actions.size()));
            for(int i=0;i<int(actions.size());++i)
                place(actions[i],margin+i*(part+gap),part,0);
        }
        if (tour.launch) {
            int d = !guided && width >= 500 ? 101 : 35;
            RECT a = rect({fa ? margin : width - margin - d, 8, d, 33});
            SetWindowPos(guided ? tour.dismiss : tour.launch, nullptr, a.left, a.top, a.right - a.left, a.bottom - a.top,
                         SWP_NOZORDER | SWP_NOACTIVATE | SWP_NOCOPYBITS | SWP_NOREDRAW);
        }
        RedrawWindow(hw, nullptr, nullptr, RDW_INVALIDATE | RDW_ALLCHILDREN);
        arranging = false;
    }
    void scrollTo(int y) {
        y = clamp(y, 0, range());
        if (offset == y)
            return;
        if (tipsWindow)
            SendMessageW(tipsWindow, TTM_POP, 0, 0);
        offset = y;
        hot = nullptr;
        SetScrollPos(hw, SB_VERT, offset, TRUE);
        positionFields();
    }
    void collect() {
        changedKeys.clear();
        for (auto &f : fields) {
            if (!f.box)
                continue;
            J old, cur;
            if (f.type == 1) {
                old = data.value(f.key, false);
                cur = bool(GetWindowLongPtrW(f.box, GWLP_USERDATA));
            } else if (f.type == 2) {
                old = max(0, min(int(f.choices.size()) - 1, data.value(f.key, 0)));
                cur = max(0, int(SendMessageW(f.box, CB_GETCURSEL, 0, 0)));
            } else {
                w v = val(data, f.key);
                v.erase(remove(v.begin(), v.end(), L'\r'), v.end());
                old = utf(v);
                cur = utf(f.key == "threads" && economy ? normalThreads : editorValue(f.box));
            }
            if (old != cur)
                changedKeys.insert(f.key);
            data[f.key] = std::move(cur);
        }
    }
    void paintBody() {
        Canvas c(body);
        int split = width * 46 / 100;
        auto target = currentStep();
        auto heading = [&](const w &title, int y, int h, RGB24 ink) {
            c.box({margin-2, y+7, width-2*margin+4, h-12}, 8,
                  mix(cm.panel,cm.accent,8),mix(cm.panel,cm.accent,20));
            c.box({fa ? width-margin-8 : margin+4, y+14, 4, h-26}, 2, cm.accent);
            int lines = measure(c.dc, title, width-2*margin-32, 15);
            c.label({margin+16, y+max(8, (h-lines)/2), width-2*margin-32, lines+6},
                    title, ink, 15, 700, true);
        };
        for (auto &f : fields) {
            int y = f.y - offset;
            if (f.headingHeight && y > 0 && y-f.headingHeight < page)
                heading(f.heading, y-f.headingHeight, f.headingHeight, cm.accent);
            else if (f.divider && y >= 5 && y-5 < page)
                c.fill({margin, y-5, width-2*margin, 1}, mix(cm.bg,cm.border,60));
            if (y + f.h <= 0 || y >= page || f.type == 1)
                continue;
            bool highlight = target == &f;
            bool dim = target && !highlight && mode != 3;
            if (highlight) {
                c.box({margin - 7, y + 1, width - 2 * margin + 14, f.h - 2}, 11,
                      mix(cm.panel, cm.accent, 11), cm.accent);
            }
            if (f.type == 5 && f.key == "illustration" && illustration) {
                illustration(c, {margin, y, width - 2 * margin, f.h});
                continue;
            }
            if (f.type == 4) {
                heading(f.title, y, f.h, dim ? cm.muted : cm.accent);
                continue;
            }
            if (f.type == 5) {
                c.label({margin + 5, y + 6, width - 2 * margin - 10, f.h - 10}, f.title,
                        mode==3 ? cm.ink : mix(cm.muted,cm.ink,14), 14, 400, true);
                continue;
            }
            RGB24 label = highlight ? cm.accent : dim || f.locked ? cm.muted : cm.ink;
            int inset = fa ? 0 : f.helpWidth();
            if (f.stacked)
                c.label({margin + inset, y + 3, width - 2 * margin - f.helpWidth(), f.labelHeight - 4},
                        f.title, label, 14, 500, true);
            else
                c.label({fa ? width - split + 12 : margin + inset, y, split - margin - 12 - f.helpWidth(), 48},
                        f.title, label, 14, 500);
            if (f.type != 2) {
                auto b = fieldBox(f);
                c.box(b, 8, cm.surface, highlight || f.box == GetFocus() ? cm.accent : cm.border);
                if (f.locked)
                    c.fill({fa ? b.x + b.d - 4 : b.x + 1, b.y + 6, 3, b.h - 12}, cm.muted);
            }
            if (f.explanationHeight) {
                int choice = f.choiceNotes.empty() ? -1 : int(SendMessageW(f.box, CB_GETCURSEL, 0, 0));
                bool described = choice >= 0 && choice < int(f.choiceNotes.size());
                const w &note = described ? f.choiceNotes[choice] : f.explanation;
                c.label({margin + 4, y + f.h - f.explanationHeight - 2, width - 2 * margin - 8,
                         f.explanationHeight}, note, described ? cm.ink : cm.muted, described ? 14 : 13, 400, true);
            }
        }
    }
    void paint() {
        Canvas c(hw);
        c.g->Clear(co(cm.panel));
        if (auto step = currentStep()) {
            c.box({0,0,width+1,first+1}, 0, cm.panel, 0, mode == 3 ? 0 : mix(cm.panel, cm.accent, 9));
            w progress = to_wstring(tour.cursor + 1) + L" / " + to_wstring(tour.stops.size());
            int countWidth = width < 400 ? 72 : 96;
            int x = fa ? margin + 42 : width - margin - countWidth - 42;
            c.box({x, 9, countWidth, 29}, 10, mix(cm.panel, cm.accent, 12));
            c.txt({x, 9, countWidth, 29}, progress, cm.accent, 14, 700);
            c.label({fa ? margin + countWidth + 50 : margin, 5, width - 2 * margin - countWidth - 50, 38},
                    step->title, cm.ink, width < 400 ? 15 : 18, 700);
            c.label({margin + 4, 45, width - 2 * margin - 8, first - 49}, tourText(), cm.ink, 14, 400, true);
            double remaining = tour.started ? max(0., 1. - (GetTickCount64() - tour.started) / 190.) : 0.;
            double done = tour.cursor + 1 + (tour.previousCount - tour.cursor - 1) * remaining * remaining;
            int d = max(1, int(width * done / tour.stops.size()));
            c.fill({fa ? width - d : 0, first - 4, d, 3}, cm.accent);
        } else {
            int reserve = tour.launch ? (width >= 500 ? 110 : 44) : 0;
            if (guideStep >= 0 && width > 510)
                reserve += 196;
            c.box({fa ? width - margin - 5 : margin, 15, 5, 23}, 2, cm.accent);
            c.label({margin + 14 + (fa ? reserve : 0), 7, width - 2 * margin - 28 - reserve, 37}, title, cm.ink, 20, 700);
            if (first > 58)
                c.label({margin + 3, 44, width - 2 * margin - 6, first - 48}, sub, cm.muted, 14, 400, true);
            if (guideStep >= 0 && width > 510) {
                constexpr int icons[] = {5, 15, 1, 17, 7};
                int left = fa ? margin + 15 : width - margin - 15 - 4 * 39;
                int y = 24;
                c.line(left, y, left + 4 * 39, y, cm.border, 2.f);
                for (int step = 0; step < 5; ++step) {
                    int x = left + 39 * (fa ? 4 - step : step);
                    bool here = step == guideStep;
                    c.dot(x, y, 15, here ? cm.accent : cm.surface);
                    c.glyph(x, y, icons[step], here ? cm.btn : step < guideStep ? cm.accent : cm.muted);
                }
            }
        }
        c.fill({0, first - 1, width, 1}, cm.border);
        c.fill({0, height - footer, width, 1}, cm.border);
    }
    void button(DRAWITEMSTRUCT *di) {
        int id = int(di->CtlID);
        auto f = byId(id);
        if (di->CtlType == ODT_COMBOBOX) {
            if (!f)
                return;
            bool active = (di->itemState & ODS_SELECTED) && !(di->itemState & ODS_COMBOBOXEDIT);
            RECT r = di->rcItem;
            auto dc = di->hDC;
            int saved = SaveDC(dc);
            SetDCBrushColor(dc, cr(active ? cm.accent : cm.surface));
            FillRect(dc, &r, (HBRUSH)GetStockObject(DC_BRUSH));
            if (di->itemID < f->choices.size()) {
                auto &s = f->choices[di->itemID];
                SelectObject(dc, font(14, 500, fa));
                SetTextColor(dc, cr(active ? cm.btn : cm.ink));
                SetBkMode(dc, TRANSPARENT);
                InflateRect(&r, -px(9), 0);
                auto colors = swatches.find(f->key);
                if (colors != swatches.end() && di->itemID < colors->second.size()) {
                    int x = fa ? r.right - px(17) : r.left, y = (r.top+r.bottom-px(17))/2;
                    RECT chip{x,y,x+px(17),y+px(17)};
                    SetDCBrushColor(dc, cr(colors->second[di->itemID]));
                    FillRect(dc, &chip, (HBRUSH)GetStockObject(DC_BRUSH));
                    SetDCBrushColor(dc, cr(active ? cm.btn : cm.muted));
                    FrameRect(dc, &chip, (HBRUSH)GetStockObject(DC_BRUSH));
                    if (fa) r.right -= px(24); else r.left += px(24);
                }
                DrawTextW(dc, s.c_str(), int(s.size()), &r, DT_SINGLELINE | DT_VCENTER | DT_NOPREFIX |
                          DT_END_ELLIPSIS | (fa ? DT_RIGHT : DT_LEFT) | (rtl(s) ? DT_RTLREADING : 0));
            }
            RestoreDC(dc, saved);
            return;
        }
        if (di->CtlType != ODT_BUTTON)
            return;
        Canvas c(di->hwndItem, di->hDC);
        int d = lround(c.r.right / scale), ht = lround(c.r.bottom / scale);
        bool focus = di->itemState & ODS_FOCUS, down = di->itemState & ODS_SELECTED;
        bool over = hot == di->hwndItem;
        if (id >= questionOffset + 100 || id == 18) {
            bool close = id == 18;
            auto base = close ? cm.panel : cm.bg;
            auto ink = over || focus ? cm.accent : cm.muted;
            c.g->Clear(co(base));
            if (focus || over || down)
                c.box({0, 0, d, ht}, 8, mix(base, cm.accent, down ? 20 : 11), focus ? ink : 0);
            c.glyph(d / 2, ht / 2, close ? 10 : 20, ink);
        } else if (f && f->type == 1) {
            bool active = GetWindowLongPtrW(di->hwndItem, GWLP_USERDATA) != 0;
            bool highlight = currentStep() == f;
            RGB24 bg = highlight ? mix(cm.panel, cm.accent, 11) : down ? cm.surface : over ? cm.panel : cm.bg;
            c.box({0, 0, d, ht}, 9, bg, focus || highlight ? cm.accent : 0);
            int x = fa ? 6 : d - 50, y = (ht - 24) / 2;
            c.box({x, y, 45, 25}, 12, active ? cm.accent : mix(cm.surface, cm.muted, 30));
            c.dot(x + (active ? 32 : 12), y + 12, 9, active ? cm.btn : cm.ink);
            if (active) {
                c.line(x + 28, y + 12, x + 31, y + 15, cm.accent, 2);
                c.line(x + 31, y + 15, x + 36, y + 9, cm.accent, 2);
            }
            int textHeight = measure(c.dc, f->title, d - 82);
            int textY = max(1, (ht - textHeight - f->explanationHeight) / 2);
            RGB24 fg = highlight ? cm.accent : tour.active() ? cm.muted : cm.ink;
            c.label({fa ? 65 : 6, textY, d - 71, textHeight + 4}, f->title, fg, 14, 400, true);
            if (f->explanationHeight)
                c.label({fa ? 65 : 6, textY + textHeight + 3, d - 71, f->explanationHeight},
                        f->explanation, cm.muted, 13, 400, true);
        } else {
            bool primary = id == IDOK || id == 14, footerButton = id < 100;
            bool disabled = (di->itemState & ODS_DISABLED) != 0;
            c.g->Clear(co(footerButton ? cm.panel : cm.bg));
            auto bg = primary ? cm.accent : id == 12 ? mix(cm.panel, cm.accent, 11) : cm.surface;
            if (over || down)
                bg = mix(bg, primary ? cm.btn : cm.ink, down ? 16 : 7);
            RGB24 edge = focus ? (primary ? cm.ink : cm.accent) : primary ? bg : cm.border;
            c.box({0, 0, d, ht}, 9, bg, edge, primary && mode != 3 ? mix(bg, cm.blue, 22) : 0);
            if (id >= 1100)
                c.glyph(d / 2, ht / 2, 7, cm.ink);
            else if (id == 12) {
                c.glyph(d < 60 ? d / 2 : fa ? d - 18 : 18, ht / 2, 20, cm.accent);
                if (d >= 60)
                    c.txt({fa ? 4 : 31, 0, d - 35, ht}, content(di->hwndItem), cm.accent, 13, 600);
            } else {
                w text = content(di->hwndItem);
                int sz = d < 115 ? 13 : 14;
                if (id == 15 && d < 160)
                    text = T(L"امتحان می‌کنم", L"Try it");
                c.txt({4, down ? 1 : 0, d - 8, ht}, text,
                      disabled ? cm.muted : primary ? cm.btn : cm.ink, sz, primary ? 700 : 500);
            }
        }
    }

    static LRESULT CALLBACK proc(HWND h, UINT m, WPARAM a, LPARAM b) {
        auto f = (Form *)GetWindowLongPtrW(h, GWLP_USERDATA);
        if (m == WM_NCCREATE) {
            auto cs = (CREATESTRUCTW *)b;
            f = (Form *)cs->lpCreateParams;
            SetWindowLongPtrW(h, GWLP_USERDATA, (LONG_PTR)f);
            if (cs->style & WS_CHILD)
                f->body = h;
            else
                f->hw = h;
        }
        if (!f)
            return DefWindowProcW(h, m, a, b);
        LocalScale scope(f->displayScale);
        switch (m) {
        case WM_CLOSE:
            if (f->tour.active()) {
                f->leaveTour();
                return 0;
            }
            f->result = IDCANCEL;
            return 0;
        case WM_SIZE:
            if (h == f->hw)
                f->layout();
            return 0;
        case WM_DPICHANGED:
            if (h == f->hw && f->built) {
                auto r = (RECT *)b;
                UINT dpi = max(1u, UINT(HIWORD(a)));
                f->displayScale *= double(dpi) / f->screenDpi;
                f->screenDpi = dpi;
                LocalScale updated(f->displayScale);
                f->refreshFonts();
                SetWindowPos(h, nullptr, r->left, r->top, r->right - r->left, r->bottom - r->top,
                             SWP_NOZORDER | SWP_NOACTIVATE);
                f->layout();
            }
            return 0;
        case WM_ERASEBKGND:
            return 1;
        case WM_PAINT:
            if (f->built) {
                if (h == f->body)
                    f->paintBody();
                else
                    f->paint();
                return 0;
            }
            break;
        case WM_MEASUREITEM: {
            auto mi = (MEASUREITEMSTRUCT *)b;
            if (mi->CtlType == ODT_COMBOBOX) {
                mi->itemHeight = px(32);
                return TRUE;
            }
            break;
        }
        case WM_DRAWITEM:
            f->button((DRAWITEMSTRUCT *)b);
            return TRUE;
        case WM_CTLCOLORBTN:
        case WM_CTLCOLOREDIT:
        case WM_CTLCOLORSTATIC:
        case WM_CTLCOLORLISTBOX: {
            auto field = f->byId(GetDlgCtrlID((HWND)b));
            bool secondary = field && (field->locked || (f->tour.active() && field != f->currentStep()));
            SetTextColor((HDC)a, cr(secondary ? cm.muted : cm.ink));
            SetBkColor((HDC)a, cr(cm.surface));
            return (LRESULT)f->field;
        }
        case WM_TIMER:
            if (a != guideTimer || h != f->hw)
                break;
            if (!f->tour.active() || GetTickCount64() - f->tour.started >= 190) {
                KillTimer(h, guideTimer);
                f->tour.started = 0;
            }
            InvalidateRect(h, nullptr, FALSE);
            return 0;
        case WM_MOUSEWHEEL:
            if (f->tour.active())
                return 0;
            f->scrollTo(f->offset - GET_WHEEL_DELTA_WPARAM(a) * 62 / WHEEL_DELTA);
            return 0;
        case WM_VSCROLL: {
            if (f->tour.active())
                return 0;
            int action = LOWORD(a), y = f->offset;
            if (action == SB_THUMBTRACK || action == SB_THUMBPOSITION) {
                SCROLLINFO si{sizeof(si), SIF_TRACKPOS};
                GetScrollInfo(f->hw, SB_VERT, &si);
                y = si.nTrackPos;
            } else if (action == SB_TOP)
                y = 0;
            else if (action == SB_BOTTOM)
                y = f->range();
            else if (action <= SB_PAGEDOWN)
                y += (action % 2 ? 1 : -1) * (action >= 2 ? max(40, f->page - 40) : 40);
            f->scrollTo(y);
            return 0;
        }
        case DOFOCUS:
            if (!f->tour.active() && GetFocus() == (HWND)a) {
                for (auto &v : f->fields)
                    if (v.box == (HWND)a || v.browse == (HWND)a || v.question == (HWND)a) {
                        if (v.y < f->offset || (v.h > f->page && v.y >= f->offset + f->page))
                            f->scrollTo(v.y);
                        else if (v.h <= f->page && v.y + v.h > f->offset + f->page)
                            f->scrollTo(v.y + v.h - f->page);
                        break;
                    }
            }
            return 0;
        case WM_COMMAND: {
            int i = LOWORD(a);
            auto fld = f->byId(i);
            if (fld && f->onInput && f->built && (HWND)b == fld->box &&
                (fld->type == 2 ? HIWORD(a) == CBN_SELCHANGE : HIWORD(a) == EN_CHANGE))
                f->onInput(*fld);
            if (fld && fld->type == 2) {
                if (!fld->choiceNotes.empty() && (HIWORD(a) == CBN_SELCHANGE || HIWORD(a) == CBN_CLOSEUP))
                    InvalidateRect(f->body, nullptr, FALSE);
                if (HIWORD(a) == CBN_SELCHANGE && f->built) {
                    f->syncDependencies();
                    if (f->onChoice) {
                        f->onChoice(int(SendMessageW(fld->box, CB_GETCURSEL, 0, 0)));
                        InvalidateRect(f->body, nullptr, FALSE);
                    }
                }
                if (fld->box)
                    InvalidateRect(fld->box, nullptr, FALSE);
                return 0;
            }
            if (HIWORD(a) == BN_CLICKED) {
                if (i >= questionOffset + 100) {
                    auto target = f->byId(i - questionOffset);
                    if (!f->tour.active() && target && target->question == (HWND)b && target->guideIndex >= 0)
                        f->showStep(target->guideIndex);
                    return 0;
                }
                if (f->guideCommand(i))
                    return 0;
                if ((i==16 && f->backNav) || (i==17 && f->extra)) {
                    f->result = i==16 ? 13 : 15;
                    return 0;
                }
                if (i == IDOK || i == IDCANCEL || i == 11) {
                    f->result = i;
                    return 0;
                }
                if (i >= 1100) {
                    auto browse = f->byId(i - 1000);
                    if (!browse || browse->type != 6)
                        break;
                    if (f->onBrowse) {
                        f->onBrowse(*browse);
                        return 0;
                    }
                    auto sel = pickFiles(f->hw);
                    if (!sel.empty())
                        SetWindowTextW(browse->box, sel[0].c_str());
                    return 0;
                }
                if (fld && fld->type == 1 && (HWND)b == fld->box) {
                    SetWindowLongPtrW(fld->box, GWLP_USERDATA, !GetWindowLongPtrW(fld->box, GWLP_USERDATA));
                    InvalidateRect(fld->box, nullptr, FALSE);
                    if (fld->key == "low")
                        f->syncDependencies();
                    return 0;
                }
            }
            break;
        }
        }
        return DefWindowProcW(h, m, a, b);
    }
    bool run(int widthLogical = 620, int maxHeight = 820) {
        prepareHints();
        bool startGuided = startWithTour && !tour.stops.empty();
        int initialStep = startGuided ? stepIndex(firstTourKey) : 0;
        startWithTour = false;
        firstTourKey.clear();
        MONITORINFO mi{sizeof(mi)};
        GetMonitorInfoW(MonitorFromWindow(mainWin, MONITOR_DEFAULTTONEAREST), &mi);
        auto a = mi.rcWork;
        width = min(widthLogical, max(1, int(lround((a.right - a.left - 16) / scale)))) - 20;
        int wd = min(int(a.right - a.left) - 16, px(widthLogical));
        int ht = min(int(a.bottom - a.top) - 24, px(min(maxHeight, total() + 203 + ((backButton && !second.empty()) || !extraText.empty() ? 46 : 0))));
        auto pr = CreateWindowExW(WS_EX_CONTROLPARENT, L"MediaClean.Form", title.c_str(),
                                  WS_CAPTION | WS_SYSMENU | WS_POPUP | WS_VSCROLL | WS_CLIPCHILDREN,
                                  a.left + (a.right - a.left - wd) / 2, a.top + (a.bottom - a.top - ht) / 2,
                                  wd, ht, mainWin, nullptr, instance, this);
        if (!pr)
            return false;
        EnableWindow(mainWin, FALSE);
        if (!make())
            result = IDCANCEL;
        else {
            ShowWindow(hw, SW_SHOW);
            UpdateWindow(hw);
            auto target = find_if(fields.begin(), fields.end(), [](const Field &f) { return f.box != nullptr; });
            SetFocus(target == fields.end() ? ok : target->box);
            if (startGuided)
                showStep(initialStep);
        }
        MSG msg{};
        while (!result && GetMessageW(&msg, nullptr, 0, 0) > 0) {
            HWND focused = GetFocus();
            auto focusField = focused ? byId(GetDlgCtrlID(focused)) : nullptr;
            bool dropped = focusField && focusField->type == 2 && SendMessageW(focused, CB_GETDROPPEDSTATE, 0, 0);
            if (msg.message == WM_KEYDOWN && dropped &&
                (msg.wParam == VK_RETURN || msg.wParam == VK_ESCAPE)) {
                // Give the list its own commit/cancel before considering a dialog shortcut.
                DispatchMessageW(&msg);
                continue;
            }
            if (msg.message == WM_KEYDOWN && !dropped) {
                LocalScale local(displayScale);
                if (msg.wParam == VK_F11) {
                    toggleHints();
                    if(tipsWindow) {
                        SendMessageW(tipsWindow, TTM_POP, 0, 0);
                        SendMessageW(tipsWindow, TTM_ACTIVATE, hintsEnabled, 0);
                    }
                    continue;
                }
                if (msg.wParam == VK_F1 && !tour.stops.empty()) {
                    if (tour.active())
                        leaveTour();
                    else
                        showStep(focusField ? stepIndex(focusField->key) : 0);
                    continue;
                }
                if (tour.active()) {
                    if (msg.wParam == VK_ESCAPE)
                        leaveTour();
                    else if (msg.wParam == VK_RETURN)
                        guideCommand(focused == tour.back ? 13 : focused == tour.tryField ? 15 : focused == tour.dismiss ? 18 : 14);
                    else if (msg.wParam == VK_NEXT || msg.wParam == (fa ? VK_LEFT : VK_RIGHT))
                        showStep(tour.cursor + 1);
                    else if (msg.wParam == VK_PRIOR || msg.wParam == (fa ? VK_RIGHT : VK_LEFT))
                        showStep(tour.cursor - 1);
                    else if (msg.wParam == VK_HOME)
                        showStep(0);
                    else if (msg.wParam == VK_END)
                        showStep(int(tour.stops.size()) - 1);
                    else if (msg.wParam == VK_TAB || msg.wParam == VK_SPACE || msg.wParam == VK_SHIFT) {
                        if (!IsDialogMessageW(hw, &msg))
                            DispatchMessageW(&msg);
                    }
                    continue;
                }
                bool ctrl = GetKeyState(VK_CONTROL) < 0;
                if (msg.wParam == VK_ESCAPE) {
                    result = IDCANCEL;
                    break;
                }
                if (msg.wParam == VK_RETURN) {
                    if (ctrl || (focusField && focusField->height <= 40 && focusField->type != 1 &&
                                 focusField->type != 2)) {
                        result = IDOK;
                        break;
                    }
                    if ((extra && focused==extra) || (backNav && focused==backNav) ||
                        (focused && GetDlgCtrlID(focused) >= questionOffset + 100)) {
                        SendMessageW(focused, BM_CLICK, 0, 0);
                        continue;
                    }
                    if (focused == ok || focused == cancel || (other && focused == other) ||
                        (tour.launch && focused == tour.launch) ||
                        (focusField && focusField->type == 1)) {
                        SendMessageW(focused, BM_CLICK, 0, 0);
                        continue;
                    }
                }
                if ((msg.wParam == VK_NEXT || msg.wParam == VK_PRIOR) &&
                    (!focusField || (focusField->height <= 40 && focusField->type != 2))) {
                    scrollTo(offset + (msg.wParam == VK_NEXT ? 1 : -1) * max(40, page - 40));
                    continue;
                }
            }
            if (msg.message==WM_SYSKEYDOWN && msg.wParam==VK_LEFT && !dropped &&
                backNav && !tour.active() && (GetKeyState(VK_MENU)&0x8000)) {
                result=13;
                break;
            }
            if (msg.message == WM_MOUSEWHEEL && tour.active())
                continue;
            if (msg.message == WM_MOUSEWHEEL && !dropped && msg.hwnd != hw && IsChild(hw, msg.hwnd)) {
                // Only the actual multi-line edit under the pointer should capture the wheel.
                auto over = WindowFromPoint(msg.pt);
                Field *f = over ? byId(GetDlgCtrlID(over)) : nullptr;
                if (f && f->box == over && f->height > 40 && f->type != 1 && f->type != 2) {
                    SCROLLINFO si{sizeof(si), SIF_RANGE | SIF_PAGE | SIF_POS};
                    if (GetScrollInfo(over, SB_VERT, &si) &&
                        (GET_WHEEL_DELTA_WPARAM(msg.wParam) > 0 ? si.nPos > si.nMin
                                                                : si.nPos + int(si.nPage) <= si.nMax)) {
                        SendMessageW(over, msg.message, msg.wParam, msg.lParam);
                        continue;
                    }
                }
                SendMessageW(hw, msg.message, msg.wParam, msg.lParam);
                continue;
            }
            if (!IsDialogMessageW(hw, &msg)) {
                TranslateMessage(&msg);
                DispatchMessageW(&msg);
            }
        }
        if (result == IDOK || result == 11 || result == 13 || result == 15)
            collect();
        EnableWindow(mainWin, TRUE);
        if (tipsWindow)
            DestroyWindow(tipsWindow);
        DestroyWindow(hw);
        SetActiveWindow(mainWin);
        if (field)
            DeleteObject(field);
        return result == IDOK || result == 11 || result == 13 || result == 15;
    }
};
#include "form_help.hpp"
