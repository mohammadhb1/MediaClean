// Full resolution is requested only while viewing artwork or copying it.
// GDI+ can keep a decoder stream alive even after Bitmap::Clone. Copy
// pixels into an independent surface so the worker can recycle its previews.
static unique_ptr<Bitmap> loadPixels(const w &path) {
    Bitmap source(path.c_str());
    if(source.GetLastStatus()!=Ok || !source.GetWidth() || !source.GetHeight()) return {};
    const int width=source.GetWidth(), height=source.GetHeight();
    auto result=make_unique<Bitmap>(width,height,PixelFormat32bppARGB);
    if(result->GetLastStatus()!=Ok) return {};
    BitmapData data{}, dest{};
    Rect area(0,0,width,height);
    if(source.LockBits(&area,ImageLockModeRead,PixelFormat32bppARGB,&data)!=Ok) return {};
    bool locked=result->LockBits(&area,ImageLockModeWrite,PixelFormat32bppARGB,&dest)==Ok;
    if(locked) {
        for(int y=0;y<height;++y) {
            auto row=static_cast<const BYTE*>(data.Scan0)+ptrdiff_t(y)*data.Stride;
            memcpy(static_cast<BYTE*>(dest.Scan0)+ptrdiff_t(y)*dest.Stride,row,size_t(width)*4);
        }
        result->UnlockBits(&dest);
    }
    source.UnlockBits(&data);
    if(!locked) return {};
    return result;
}
static unique_ptr<Bitmap> fullCover;
static vector<unsigned char> pngBytes;
static bool copyOnLoad=false, loadAfterInfo=false;
static double coverZoom=0;
static int panX=0,panY=0;
static bool panning=false;
static POINT lastPoint{};
static void clearLarge() {
    fullCover.reset();
    vector<unsigned char>().swap(pngBytes);
    panX=panY=0;
    coverZoom=0;
    panning=false;
    copyOnLoad=false;
}
static void closeLarge() {
    enlarged=false;
    loadAfterInfo=false;
    clearLarge();
    repaint();
}
static double fitImage(Bitmap &b) {
    return max(0.001,min((width-48.)/max(1u,b.GetWidth()),(height-158.)/max(1u,b.GetHeight())));
}
static void changeZoom(int delta) {
    Bitmap *b=fullCover ? fullCover.get() : thumb.get();
    if(!b) return;
    if(!delta) {coverZoom=0; panX=panY=0;}
    else {
        const double f=fitImage(*b);
        double current=coverZoom ? coverZoom : f;
        coverZoom=clamp(current*(delta>0?1.25:0.8),min(f,0.05),max(8.,f));
        panX=int(panX*coverZoom/current);
        panY=int(panY*coverZoom/current);
    }
    repaint();
}
// Save the pixels that are already on screen. Reopening the input here could
// select a different video frame, artwork index, archive member or output.
static fs::path savePreviewPng(Bitmap &image, const fs::path &target) {
    UINT count=0, bytes=0;
    if(GetImageEncodersSize(&count,&bytes)!=Ok || !count || !bytes) return {};
    vector<BYTE> buffer(bytes);
    auto encoders=reinterpret_cast<ImageCodecInfo *>(buffer.data());
    if(GetImageEncoders(count,bytes,encoders)!=Ok) return {};
    auto encoder=find_if(encoders,encoders+count,[](const ImageCodecInfo &codec) {
        return IsEqualGUID(codec.FormatID,ImageFormatPNG);
    });
    if(encoder==encoders+count) return {};

    // Publish only a completed PNG. Moving without REPLACE_EXISTING protects
    // the source and any file another process created while encoding.
    auto tmp=target.parent_path() / (L".mediaclean-"+guid()+L".tmp");
    HANDLE reserved=CreateFileW(tmp.c_str(),GENERIC_WRITE,0,nullptr,CREATE_NEW,FILE_ATTRIBUTE_NORMAL,nullptr);
    if(reserved==INVALID_HANDLE_VALUE) return {};
    CloseHandle(reserved);
    if(image.Save(tmp.c_str(),&encoder->Clsid,nullptr)==Ok) {
        auto saved=publishExport(tmp,target);
        if(!saved.empty()) return saved;
    }
    DeleteFileW(tmp.c_str());
    return {};
}
static void saveVisiblePreview() {
    if(busy || needsInfo || !thumb || !focusId || info.value("id",0)!=focusId) {
        toast(T(L"ابتدا صبر کنید تا پیش‌نمایش فایل نمایش داده شود.",L"Wait for the selected preview to load."));
        return;
    }
    const int id=focusId, index=info.value("index",0);
    const bool output=viewingOutput;
    Bitmap *shown=enlarged && fullCover ? fullCover.get() : thumb.get();
    w name=info.value("kind","")=="video" ? L"Frame" : info.value("count",0)>0 ?
           L"Cover-"+to_wstring(index+1) : L"Preview";
    name+=L"-"+to_wstring(shown->GetWidth())+L"x"+to_wstring(shown->GetHeight())+L".png";
    auto paths=pickFiles(mainWin,false,false,name,L"PNG (*.png)\0*.png\0\0");
    if(paths.empty()) return;
    if(id!=focusId || output!=viewingOutput || index!=info.value("index",0) ||
       shown!=(enlarged && fullCover ? fullCover.get() : thumb.get())) {
        toast(T(L"پیش‌نمایش تغییر کرد. دوباره ذخیره کنید.",L"Preview changed. Please save again."));
        return;
    }
    fs::path target(paths.front());
    if(!target.has_extension()) target+=L".png";
    if(_wcsicmp(target.extension().c_str(),L".png")) {
        toast(T(L"نام فایل را با پسوند PNG وارد کنید.",L"Use a filename ending in .png."));
        return;
    }
    const auto saved=savePreviewPng(*shown,target);
    toast(!saved.empty() ? savedName(saved) :
          T(L"ذخیرهٔ پیش‌نمایش ناموفق بود. نام و دسترسی پوشه را بررسی کنید.",L"Cannot save preview. Check filename and folder permissions."));
}
static void drawLarge(Canvas &c) {
    if(!thumb && !fullCover) return;
    auto &b=fullCover?*fullCover:*thumb;
    const bool artwork=info.value("count",0)>0;
    double zoom=coverZoom?coverZoom:fitImage(b);
    int dw=max(1,int(b.GetWidth()*zoom)), dh=max(1,int(b.GetHeight()*zoom));
    int dx=max(0,(dw-width+48)/2),dy=max(0,(dh-height+158)/2);
    panX=clamp(panX,-dx,dx); panY=clamp(panY,-dy,dy);
    c.fill({0,0,width,62},cm.panel);
    c.fill({0,height-75,width,75},cm.panel);
    w title=items.count(focusId)?items.at(focusId).name:L"";
    int count=info.value("count",0);
    if(count) title+=L"   ·   "+to_wstring(info.value("index",0)+1)+L"/"+to_wstring(count);
    c.txt({68,3,width-136,31},title,cm.ink,15,600);
    c.txt({52,32,width-104,24},(viewingOutput?T(L"خروجی",L"Output"):T(L"ورودی",L"Input")) + L"    ·    " +
          val(info,"coverInfo",val(info,"spec"))+ L"    ·    "+fmt(zoom*scale*100,0)+L"%",cm.muted,12);
    auto state=c.g->Save();
    c.g->SetClip(Rect(0,63,width,max(1,height-139)));
    c.g->SetInterpolationMode(InterpolationModeHighQualityBicubic);
    c.g->DrawImage(&b,(width-dw)/2+panX,(height-13-dh)/2+panY,dw,dh);
    c.g->Restore(state);
    button(c,FoldPreview,{width-54,12,39,39},L"",0,10);
    int y=height-58;
    if(count>1){
        button(c,PrevCover,{12,height/2-20,38,40},L"‹",0,0,true,22);
        button(c,NextCover,{width-50,height/2-20,38,40},L"›",0,0,true,22);
    }
    int x=16;
    button(c,ZoomOut,{x,y,38,40},L"−",0,0,true,20);
    button(c,FitCover,{x+43,y,40,40},L"",0,26);
    button(c,ZoomIn,{x+88,y,38,40},L"",0,5);
    const bool wideView=width>=765;
    const int cw=wideView?148:94;
    const bool canSwitch=items.count(focusId) && !items.at(focusId).output.empty() && width>510;
    if(artwork){
        button(c,CopyCover,{width-16-cw,y,cw,40},wideView?T(L"کپی عکس",L"Copy image"):T(L"کپی",L"Copy"),1,25,!busy,13);
        button(c,SaveCover,{width-23-2*cw,y,cw,40},wideView?T(L"ذخیرهٔ اصل",L"Save original"):T(L"ذخیره",L"Save"),0,32,!busy,13);
    }
    if(canSwitch)
        button(c,OutputCover,{157,y,103,40},viewingOutput?T(L"ورودی",L"Input"):T(L"خروجی",L"Output"),2,2,!busy,13);
    const int previewRight=artwork ? width-30-2*cw : width-16;
    const int room=previewRight-(canSwitch?270:152);
    if(room>=40) {
        const int pw=min(room,148);
        w caption=pw>=130 ? T(L"ذخیرهٔ پیش‌نمایش",L"Save preview") : pw>=78 ? L"PNG" : L"";
        button(c,SavePreview,{previewRight-pw,y,pw,40},caption,artwork?0:1,32,!busy,13);
    }
    if(!toasty.empty() && toastEnd>GetTickCount64()){
        int w1=min(width-24,580);
        c.box({(width-w1)/2,height-130,w1,42},12,cm.panel,cm.border);
        c.txt({(width-w1)/2+9,height-128,w1-18,38},toasty,cm.ink,13);
    }
}
static bool putClipboard(UINT type,const void *ptr,size_t size) {
    if(!type || !size) return false;
    HGLOBAL mem=GlobalAlloc(GMEM_MOVEABLE,size);
    if(!mem) return false;
    void *dst=GlobalLock(mem);
    if(dst){
        memcpy(dst,ptr,size);
        GlobalUnlock(mem);
        if(SetClipboardData(type,mem)) return true;
    }
    GlobalFree(mem);
    return false;
}
static void copyArtwork() {
    if(!fullCover) return;
    const UINT w1=fullCover->GetWidth(),h1=fullCover->GetHeight();
    if(!w1 || !h1 || size_t(w1)*h1>64000000){toast(T(L"تصویر برای کلیپ‌بورد بیش از حد بزرگ است.",L"Artwork too large to copy."));return;}
    vector<unsigned char> buf(sizeof(BITMAPV5HEADER)+size_t(w1)*h1*4,0);
    BITMAPV5HEADER hd{};
    hd.bV5Size=sizeof(hd); hd.bV5Width=w1; hd.bV5Height=h1;
    hd.bV5Planes=1; hd.bV5BitCount=32; hd.bV5Compression=BI_BITFIELDS;
    hd.bV5RedMask=0xff0000; hd.bV5GreenMask=0xff00; hd.bV5BlueMask=0xff; hd.bV5AlphaMask=0xff000000;
    hd.bV5CSType=LCS_sRGB; hd.bV5SizeImage=w1*h1*4;
    memcpy(buf.data(),&hd,sizeof(hd));
    BitmapData pixels{};
    Rect r(0,0,w1,h1);
    if(fullCover->LockBits(&r,ImageLockModeRead,PixelFormat32bppARGB,&pixels)!=Ok) {toast(T(L"خواندن تصویر ناموفق بود.",L"Cannot read image."));return;}
    for(UINT y=0;y<h1;++y)
        memcpy(buf.data()+sizeof(hd)+size_t(h1-1-y)*w1*4,static_cast<BYTE*>(pixels.Scan0)+ptrdiff_t(y)*pixels.Stride,w1*4);
    fullCover->UnlockBits(&pixels);
    bool ok=false;
    if(OpenClipboard(mainWin)) {
        if(EmptyClipboard()) {
            if(!pngBytes.empty()) ok=putClipboard(RegisterClipboardFormatW(L"PNG"),pngBytes.data(),pngBytes.size());
            ok=putClipboard(CF_DIBV5,buf.data(),buf.size()) || ok;
        }
        CloseClipboard();
    }
    toast(ok?T(L"تصویر با وضوح اصلی کپی شد.",L"Full-size image copied."):T(L"کلیپ‌بورد در دسترس نیست.",L"Clipboard unavailable."));
}
static void receiveCover(const J &msg) {
    if(!enlarged || msg.value("id",0)!=focusId) return;
    auto path=val(msg,"path");
    fullCover=loadPixels(path);
    if(!fullCover) {
        copyOnLoad=false;
        toast(T(L"دریافت تصویر کامل ناموفق بود.",L"Full resolution unavailable."));return;
    }
    ifstream f(fs::path(path),ios::binary);
    pngBytes.assign(istreambuf_iterator<char>(f),istreambuf_iterator<char>());
    if(copyOnLoad) {copyOnLoad=false;copyArtwork();}
    repaint();
}
