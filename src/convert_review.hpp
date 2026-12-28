// The sample viewer owns its private bitmaps and plays only generated PCM WAVs.
// No shell association or external playback application is invoked.
namespace conversion {
class SampleViewer {
    using Sound = BOOL (WINAPI *)(LPCWSTR, HMODULE, DWORD);
    HMODULE audio = nullptr;
    Sound play = nullptr;
    J files;
    w heading, details;
    bool crop = false, done = false;
    int playing = 0;
    array<unique_ptr<Gdiplus::Bitmap>, 4> images;
    vector<pair<int, Box>> hits;

    void sound(int part) {
        if (!play) return;
        play(nullptr, nullptr, 0);
        playing = 0;
        if (!part) return;
        w path = val(files, part == 1 ? "beforeAudio" : "afterAudio");
        if (play(path.c_str(), nullptr, 0x00020003)) playing = part; // filename, async, no default
        else errorbox(T(L"پخش این نمونه ممکن نیست.",L"Cannot play this preview."));
    }
    void choose(int id) {
        if (id == 4) crop = !crop;
        if (id == 5) done = true;
        if (id >= 1 && id <= 3) sound(id == 3 ? 0 : id);
    }
    void draw(HWND h) {
        Canvas c(h);
        int size = int(c.r.right / scale), tall = int(c.r.bottom / scale);
        int gap = 16, half = (size - 3*gap)/2;
        hits.clear();
        auto action = [&](int id, Box area, const w &label, bool active = false) {
            c.box(area, 9, active ? cm.accent : cm.surface, active ? cm.accent : cm.border);
            c.txt(area, label, active ? cm.btn : cm.ink, 14, 600);
            hits.push_back({id, area});
        };
        c.fill({0,0,size,85},cm.panel);
        c.label({20,12,size-40,30},heading,cm.ink,18,700);
        c.label({20,48,size-40,26},details,cm.muted,14,500);
        for (int i = 0; i < 2; ++i) {
            int left = gap + (fa ? 1-i : i) * (half+gap);
            Box frame{left, 100, half, tall-169};
            c.box(frame, 11, cm.panel, cm.border);
            c.txt({left,108,half,29}, i ? T(L"بعد از تبدیل", L"Converted") : T(L"ورودی", L"Source"),
                    i ? cm.accent : cm.muted, 15, 600);
            if (images[i]) {
                auto &img=images[i+(crop ? 2 : 0)];
                if (img && img->GetWidth() && img->GetHeight()) {
                    int avail = max(8,frame.h-(play ? 108 : 52));
                    float ratio = min(float(half-16)/img->GetWidth(),float(avail)/img->GetHeight());
                    int a = int(ratio*img->GetWidth()), b=int(ratio*img->GetHeight());
                    c.g->DrawImage(img.get(), left+(half-a)/2,143+(avail-b)/2,a,b);
                }
            }
            if (play) {
                int y = frame.y + frame.h - 56;
                action(i+1,{left+12,y,half-24,41},i ? T(L"پخش خروجی  •  ۲",L"Play result  •  2")
                       : T(L"پخش ورودی  •  ۱",L"Play source  •  1"),playing==i+1);
            }
        }
        int slot = (size-4*gap)/3;
        action(5,{gap,tall-53,slot,38},T(L"بازگشت",L"Back"),true);
        if (images[0]) action(4,{2*gap+slot,tall-53,slot,38},crop ? T(L"نمای کامل",L"Fit image")
            : T(L"جزئیات مرکز", L"Center detail"));
        if (play) action(3,{3*gap+2*slot,tall-53,slot,38},T(L"توقف",L"Stop"));
    }
    static LRESULT CALLBACK proc(HWND h,UINT m,WPARAM a,LPARAM b) {
        auto *self = reinterpret_cast<SampleViewer*>(GetWindowLongPtrW(h,GWLP_USERDATA));
        if (m==WM_NCCREATE) {
            self=static_cast<SampleViewer*>(reinterpret_cast<CREATESTRUCTW*>(b)->lpCreateParams);
            SetWindowLongPtrW(h,GWLP_USERDATA,(LONG_PTR)self);
        }
        if (!self) return DefWindowProcW(h,m,a,b);
        switch(m) {
        case WM_PAINT:self->draw(h);return 0;
        case WM_ERASEBKGND:return 1;
        case WM_KEYDOWN:
            if (a==VK_ESCAPE || a==VK_RETURN) self->done=true;
            if (a=='1' || a=='2') self->choose(int(a-'0'));
            if (a=='Z') self->choose(4);
            if (a==VK_SPACE) self->choose(3);
            InvalidateRect(h,NULL,FALSE);
            return 0;
        case WM_LBUTTONUP:
            for (auto &q:self->hits)
                if (q.second.hit(int(GET_X_LPARAM(b)/scale),int(GET_Y_LPARAM(b)/scale))) {
                    self->choose(q.first);break;
                }
            InvalidateRect(h,NULL,FALSE);
            return 0;
        case WM_CLOSE:self->done=true;return 0;
        }
        return DefWindowProcW(h,m,a,b);
    }
public:
    explicit SampleViewer(const J &reply):files(reply.at("files")),heading(val(reply,"name")) {
        int pos=0;
        for(auto key:{"before","after","beforeCrop","afterCrop"}) {
            if (files.contains(key)) images[pos]=make_unique<Gdiplus::Bitmap>(val(files,key).c_str());
            ++pos;
        }
        if(files.contains("beforeAudio") && files.contains("afterAudio")) {
            audio=LoadLibraryExW(L"winmm.dll",nullptr,LOAD_LIBRARY_SEARCH_SYSTEM32);
            if(audio) play=reinterpret_cast<Sound>(GetProcAddress(audio,"PlaySoundW"));
        }
        details=val(reply,"codec")+L"     •     ";
        if (reply.value("width",0)) details+=val(reply,"width")+L" × "+val(reply,"height")+L"     •     ";
        if (reply.value("seconds",0.)>0)
            details+=fmt(reply.value("seconds",0.),1)+T(L" ثانیهٔ نخست   •   حجم نمونه ",L" s from start   •   Sample ");
        else details+=sizeStr(reply.value("sourceBytes",0.))+L"  →  ";
        details+=sizeStr(reply.value("sampleBytes",0.));
    }
    ~SampleViewer() {
        if(playing) sound(0);
        if(audio) FreeLibrary(audio);
    }
    void show() {
        if(!images[0] && !play) {
            displayText(heading, details+T(L"\nپخش صدا به بستهٔ کدک نیاز دارد.",L"\nPlayback requires the codec pack."),false);
            return;
        }
        WNDCLASSW wc{};
        wc.hInstance=instance;wc.lpfnWndProc=proc;wc.hCursor=LoadCursorW(nullptr,IDC_ARROW);
        wc.lpszClassName=L"MediaClean.Sample";
        RegisterClassW(&wc);
        MONITORINFO mi{sizeof(mi)};
        GetMonitorInfoW(MonitorFromWindow(mainWin,MONITOR_DEFAULTTONEAREST),&mi);
        auto area=mi.rcWork;
        int a=min(px(images[0]?1030:670),int(area.right-area.left)-16);
        int b=min(px(images[0]?700:360),int(area.bottom-area.top)-20);
        HWND h=CreateWindowExW(0,wc.lpszClassName,T(L"مقایسهٔ نمونه",L"Compare sample").c_str(),
            WS_CAPTION|WS_SYSMENU|WS_POPUP,area.left+(area.right-area.left-a)/2,
            area.top+(area.bottom-area.top-b)/2,a,b,mainWin,nullptr,instance,this);
        if(!h) return;
        dark(h);
        EnableWindow(mainWin,FALSE);
        ShowWindow(h,SW_SHOW);
        MSG event{};
        while(!done && GetMessageW(&event,nullptr,0,0)>0) {
            TranslateMessage(&event);DispatchMessageW(&event);
        }
        EnableWindow(mainWin,TRUE);
        DestroyWindow(h);
        SetActiveWindow(mainWin);
    }
};
} // namespace conversion
