// Tour highlights the actual hit rectangles collected by paint(), including compact layouts.
struct Lesson { int target; w name, text; };
static int tourStep=-1;
static vector<Lesson> lessons;
static bool guideMotionAllowed() {
    BOOL animations=TRUE;
    SystemParametersInfoW(SPI_GETCLIENTAREAANIMATION,0,&animations,0);
    return animations && !cfg.value("low",false) && cfg.value("animation",true);
}
static ULONGLONG lessonTime=0;
static void highlightLesson() {
    if(tourStep<0) return;
    lessonTime=guideMotionAllowed() ? GetTickCount64() : 0;
    if(lessonTime) SetTimer(mainWin,guideTimer,20,nullptr);
}
static bool lessonCanOpen(int id) {
    switch(id) {
    case Profile: case Metadata: case Signature: case OpenSettings: case ChangeTheme:
    case Filters: case Support: case CodecManager: case Assistant: case Bridge: return true;
    case QuickDeep: case QuickBalanced: case BatchText: case ConvertMedia: case Fields:
    case Inspector: return targetCount()>0;
    default: return false;
    }
}
static void startTour(){
    lessons={
        {Add,T(L"ورود فایل‌ها",L"Add files"),T(L"فایل، پوشه یا ZIP را اینجا رها کنید. با Ctrl چند ردیف و با Shift یک بازه را انتخاب کنید. بدون انتخاب همهٔ ردیف‌های نمای فعلی پردازش می‌شوند.",L"Drop files, folders or a ZIP. Use Ctrl for individual rows or Shift for a range. With no selection all visible rows are targeted.")},
        {Profile,T(L"پروفایل برای هر کار",L"Profiles"),T(L"قواعد دلخواه را با یک نام ذخیره کنید. پروفایل مختص موسیقی، فیلم یا عکس از پروفایل عمومی اولویت بیشتری دارد.",L"Save reusable rules. A media-specific profile takes priority over the general profile.")},
        {Metadata,T(L"چه چیزی بماند؟",L"Choose metadata"),T(L"برای حفظ فقط عنوان و کاور، «حذف همه» و سپس «انتخاب گروهی» را بزنید. عنوان و کاور را برای حفظ علامت بزنید. حالت عمیق استثنا نمی‌پذیرد.",L"To keep only title and artwork use Remove all, then group selection. Mark those two to keep. Deep clean does not allow exceptions.")},
        {Signature,T(L"امضای دلخواه",L"Custom signature"),T(L"در حالت سفارشی، امضای دلخواه حذف لینک و آیدی قبلی را روشن می‌کند. در فیلترها متن یا لینک امضا را تعیین کنید. فقط لینک در تگ نشانی می‌آید. امضا یک بار به لیریک معمولی موجود اضافه می‌شود.",L"In Custom mode Signature enables link and handle removal. Set your text or link in Filters. Only the link goes into the URL tag. The footer appears once in existing untimed lyrics.")},
        {BatchText,T(L"کوتاه‌کردن چند لیریک",L"Trim multiple lyrics"),T(L"عدد ۲ در «حذف از انتها» دو سطر غیرخالی آخر هر متن را حذف می‌کند. زمان‌ها می‌مانند. همیشه قبل از اجرای انبوه پیش‌نمایش بگیرید.",L"Remove last lines = 2 trims two nonblank lines per song. Timestamps stay in place. Preview before running.")},
        {QuickBalanced,T(L"متعادل و قابل تنظیم",L"Balanced clean"),T(L"برای حذف تگ‌های اختیاری، «متعادل» را بزنید. نام‌ها و مقادیر را ببینید و مواردی مثل کاور را برای حفظ علامت بزنید.",L"Review detected fields. Balanced strips optional tags by default. Mark exceptions such as cover art to keep.")},
        {QuickDeep,T(L"عمیق و بدون استثنا",L"Deep inspection"),T(L"فهرست حذف را بخوانید. اگر بررسی ناقص بماند، خروجی ذخیره نمی‌شود. محتوای تصویر و صدا و ساختار ضروری پخش باقی می‌مانند.",L"Check the removal list. Incomplete verification blocks publication. Media content and required technical properties remain.")},
        {Fields,T(L"تگ‌ها و لیریک • F2",L"Edit tags • F2"),T(L"مقدارهای ورودی را ببینید. برای تغییر تگ «جایگزینی» و متن تازه را انتخاب کنید. در ویدئو و تصویر تگ‌ها بر اساس خانواده مرتب‌اند.",L"See the original values. Select Replace and enter text for a new value. Image and video fields are grouped by family.")},
        {Filters,T(L"مقصدهای لینک و لیریک",L"Signature destinations"),T(L"تیک کانال، نشانی هنرمند ویندوز و لیریک مستقل‌اند. پروفایل انتخابتان را نگه می‌دارد. لیریک زمان‌دار امضا نمی‌گیرد.",L"Choose channel, Windows Author’s URL and lyrics separately. Your profile remembers them. Timed lyrics stay unsigned.")},
        {ConvertMedia,T(L"تبدیل و فشرده‌سازی",L"Conversion studio"),T(L"پریست بسازید و پیش از تبدیل گروهی یک نمونه بگیرید. برای فعال کردن کدک‌های بیشتر، F8 را بزنید و فایل ZIP رسمی کدک‌ها را وارد کنید. پاک‌سازی عادی صدا را بازکدگذاری نمی‌کند.",L"Create a preset and try a sample before batch conversion. Press F8 to import the official codec ZIP for additional formats. Regular cleaning does not re-encode your audio.")},
        {OpenSettings,T(L"سرعت و مصرف حافظه",L"Speed & memory"),T(L"در تنظیمات، تعداد فایل‌های هم‌زمان را تعیین کنید. ۱ یعنی یکی‌یکی و ۳ یعنی تا سه فایل با هم. حالت کم‌مصرف همیشه فقط یک فایل را پردازش می‌کند.",L"One job processes files one by one. Three allows up to three at once. Economy mode always uses one.")},
        {ChooseDest,T(L"خروجی را پیدا کنید",L"Find your result"),T(L"مقصد پیش‌فرض پوشهٔ Metadata Cleaned است. بعد از ذخیره از «پوشهٔ خروجی» استفاده کنید. F3 نتیجه و علت هشدار را نشان می‌دهد. در هر پنجره با F1 راهنمای همان بخش را ببینید.",L"Output goes to Metadata Cleaned by default. Open output reveals it after saving. F3 explains each result. Press F1 inside a form to learn its settings.")},
        {CodecManager,T(L"کدک‌های اختیاری • F8",L"Optional codecs • F8"),T(L"وضعیت موتور را ببینید. بستهٔ سازگار ZIP یا WHL را انتخاب کنید. نتیجه و مسیر موتور در همین پنجره می‌آید.",L"Check the active engine. Import a compatible ZIP or wheel. The dialog displays its status and location.")},
        {ChangeTheme,T(L"رنگ‌ها و خوانایی",L"Appearance"),T(L"برای جابه‌جایی روز و شب کلیک کنید. با راست‌کلیک، زمینه، رنگ دوم یا نئون ملایم را تنظیم کنید. رنگ‌های تازه برای استفادهٔ بعدی ذخیره می‌شوند.",L"Click to switch light and dark. Right-click to customize base, accent and soft neon. Recent colors are saved.")},
        {Preview,T(L"پیش از ذخیره • Ctrl+D",L"Preview • Ctrl+D"),T(L"پیش‌نمایش تغییری در فایل ایجاد نمی‌کند. یک ردیف را انتخاب کنید و F3 را بزنید تا طرح حذف یا نگهداری هر تگ را ببینید.",L"Preview makes no file changes. Choose a row and press F3 for planned removals and retained fields.")},
        {Start,T(L"پاک‌سازی و شماره‌گذاری",L"Clean and number outputs"),T(L"تعداد روی دکمه را بررسی کنید. برنامه یک نسخهٔ تازه تولید می‌کند. اگر نام تکراری باشد، یک شماره به انتهای نام اضافه می‌شود.",L"Check the file count before starting. A new file is created. Occupied names receive a numeric suffix.")},
        {Inspector,T(L"کنترل خروجی • F3",L"Check results • F3"),T(L"پس از اجرا، تگ‌ها و موارد نیازمند بررسی را ببینید. شناسهٔ کدگذار اصلی ممکن است جزئی از صدا باشد. نکتهٔ فنی به معنی خطا نیست.",L"Inspect the verified output. The original encoder ID may be part of the audio stream. Technical notes are informational.")},
        {Export,T(L"گزارش و حریم خصوصی",L"Export results"),T(L"گزارش CSV یا JSON را ذخیره کنید. برای اشتراک‌گذاری، حذف اطلاعات خصوصی را روشن نگه دارید.",L"Save CSV or JSON. Keep private field redaction on when sharing.")},
        {Assistant,T(L"دستیار اختیاری",L"Optional assistant"),T(L"پیشنهادها را قبل از اعمال بازبینی کنید. برای ارسال متن به سرویس بیرونی، داده‌های قابل ارسال را ابتدا ببینید.",L"Review suggestions before applying them. Check the text and destination before allowing an external request.")},
        {Bridge,T(L"دستیار محلی • F10",L"Local control • F10"),T(L"به دستیار خودتان دسترسی موقت بدهید، تغییرات پیشنهادی را بررسی کنید و پس از پایان، دسترسی را ببندید.",L"Grant your own client temporary access. Review proposed changes and revoke access when finished.")},
        {Support,T(L"حمایت اختیاری • F9",L"Optional support • F9"),T(L"پیش از کپی آدرس، شبکهٔ مقصد را بررسی کنید. این بخش در منوی اصلی است. برنامه پرداخت انجام نمی‌دهد.",L"Check the network before copying an address from the main menu. The app makes no payments.")},
    };
    tourStep=0;
    highlightLesson();
    toasty.clear();
    repaint();
}
static void paintTour(Canvas &c){
    if(tourStep<0 || tourStep>=int(lessons.size())) return;
    auto &lesson=lessons[tourStep];
    Box target{};
    for(auto &hit:hits) if(hit.id==lesson.target) {target=hit.b;break;}
    if(!target.d) {
        int fallback=lesson.target==QuickDeep || lesson.target==QuickBalanced ? Metadata : More;
        for(auto &hit:hits) if(hit.id==fallback) {target=hit.b;break;}
    }
    if(!target.d) for(auto &hit:hits) if(hit.id==More) {target=hit.b;break;}
    int pulse=lessonTime?int(7.0*max(0.0,1.-double(GetTickCount64()-lessonTime)/340.)):0;
    auto state=c.g->Save();
    c.g->ExcludeClip(Rect(target.x-3,target.y-3,target.d+6,target.h+6));
    SolidBrush veil(Color(182,3,10,26));
    c.g->FillRectangle(&veil,0,0,width,height);
    c.g->Restore(state);
    Pen pen(co(cm.accent),2.4f);
    GraphicsPath outline;
    c.path(outline,target.pad(-5-pulse,-5-pulse),12);
    c.g->DrawPath(&pen,&outline);
    hits.clear();
    int d=min(445,width-26),h=217;
    int x=clamp(target.x+target.d/2-d/2,12,max(12,width-d-12));
    int y=target.y+target.h+16;
    if(y+h>height-8)y=target.y-h-16;
    if(y<8) y=max(8,(height-h)/2);
    c.box({x,y,d,h},16,cm.panel,cm.border);
    c.fill({x+18,y+45,d-36,3},cm.border);
    c.fill({x+18,y+45,int((d-36)*(tourStep+1)/lessons.size()),3},cm.accent);
    c.label({x+19,y+12,d-38,31},to_wstring(tourStep+1)+T(L" از ",L" of ")+to_wstring(lessons.size())+L"    ·    "+lesson.name,cm.accent,16,700);
    c.label({x+19,y+52,d-38,99},lesson.text,cm.ink,14,400,true);
    int iy=y+h-54;
    button(c,TourNext,{x+14,iy,90,38},tourStep+1<int(lessons.size())?T(L"بعدی",L"Next"):T(L"پایان",L"Finish"),1);
    if(tourStep>0) button(c,TourBack,{x+111,iy,72,38},T(L"قبلی",L"Back"));
    if(lessonCanOpen(lesson.target) && !busy && available)
        button(c,TourShow,{x+190,iy,d-255,38},T(L"نشانم بده",L"Show me"),2,20,true,13);
    button(c,TourDone,{x+d-52,iy,38,38},L"",0,10);
}
static void finishTour(){
    KillTimer(mainWin,guideTimer);
    tourStep=-1;
    settings["seenGuide24"]=true;
    savePrefs();
    repaint();
}
