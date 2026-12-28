#include "wallets.hpp"

// The event arrives before the final worker idle message. Open the dialog from deferredUI.
static J pendingCodecs;
static void codecRequest(string action, J req = J::object()) {
    req["op"] = "codecs";
    req["action"] = action;
    req["cfg"] = J::object();
    call(std::move(req));
}
static w capabilitiesText(const J &info, const char *key) {
    w result;
    if (info.contains(key)) for (const auto &item : info.at(key)) {
        if (!result.empty()) result += L"   ·   ";
        result += str(item);
    }
    return result.empty() ? L"—" : result;
}
static void chooseEngine(bool archive) {
    Form f(archive ? T(L"ورود بستهٔ کدک", L"Import codec pack") : T(L"اتصال FFmpeg محلی", L"Link local FFmpeg"),
           archive ? T(L"نصب یا به‌روزرسانی بدون راه‌اندازی دوباره", L"Install or update without restarting")
                   : T(L"پیش از اجرا مشخصات فایل را تأیید کنید", L"Review the file before it runs"));
    f.choose("path", archive ? T(L"فایل WHL ناشر یا ZIP کدک‌های MediaClean", L"Publisher WHL or MediaClean Codecs ZIP")
                             : T(L"مسیر محلی ffmpeg.exe", L"Local ffmpeg.exe"));
    f.help(archive ? T(L"فایل زیر را از PyPI بگیرید یا ZIP سازگار قبلی را انتخاب کنید. به استخراج یا نصب پایتون نیاز نیست.\nimageio_ffmpeg-0.6.0-py3-none-win_amd64.whl",
                       L"Select this PyPI file or a compatible MediaClean ZIP. No extraction or Python installation needed.\nimageio_ffmpeg-0.6.0-py3-none-win_amd64.whl")
                   : T(L"فقط یک فایل اجرایی مستقل از منبع مورد اعتماد انتخاب کنید. در مرحلهٔ بعد مسیر و شناسهٔ فایل را بررسی می‌کنید.",
                       L"Choose a standalone executable from a trusted source. Check its path and fingerprint in the next step."), 78);
    f.backButton=true;
    f.okText = archive ? T(L"نصب", L"Install") : T(L"بررسی فایل", L"Inspect file");
    if (!f.run(690)) return conversion::workspace.closeFromCodecs();
    if (f.result==13 || val(f.data,"path").empty()) return codecRequest("status");
    codecRequest(archive ? "import" : "inspect", f.data);
}
static void confirmEngine(const J &candidate) {
    Form f(T(L"تأیید اجرای ابزار بیرونی", L"Trust external executable"),
           L"FFmpeg   ·   " + sizeStr(candidate.value("size", 0.0)), candidate);
    f.edit("path", T(L"مسیر", L"Location"), 54, 7);
    f.edit("sha256", L"SHA-256", 54, 7);
    f.help(T(L"این برنامه با دسترسی حساب شما اجرا خواهد شد. شناسه را با منبع مورد اعتماد مقایسه کنید. با تغییر فایل، تأیید دوباره لازم است.",
             L"This executable will run with your account permissions. Compare the digest with a trusted source. A changed file requires new approval."), 72);
    f.check("confirmed", T(L"منبع را می‌شناسم و اجازهٔ اجرا می‌دهم", L"I trust this file and allow execution"));
    f.backButton=true;
    f.okText = T(L"فعال‌سازی", L"Enable");
    if (!f.run(720)) return conversion::workspace.closeFromCodecs();
    if (f.result==13) return chooseEngine(false);
    if (f.result==IDOK && f.data.value("confirmed", false))
        codecRequest("trust", {{"path", candidate.at("path")}, {"sha256", candidate.at("sha256")}, {"confirmed", true}});
    else codecRequest("status");
}
static void codecPanel(const J &info) {
    if (info.contains("candidate")) return confirmEngine(info.at("candidate"));
    auto source = info.value("source", "base");
    bool enabled = info.value("enabled", false);
    w selected = source=="external" ? T(L"فایل محلی", L"External file")
               : source=="managed" ? T(L"بستهٔ نصب‌شده", L"Installed pack")
               : source=="bundled" ? T(L"پوشهٔ همراه", L"Companion folder")
               : T(L"نسخهٔ پایه", L"Built-in engine");
    w status = enabled ? selected + T(L" • فعال", L" • active") :
               source=="base" ? selected : selected + T(L" • غیرفعال، نسخهٔ پایه در حال استفاده است", L" • disabled, using built-in engine");
    Form f(T(L"کدک‌ها و افزونه‌ها", L"Codecs and plugins"), status, info);
    vector<w> labels;
    vector<string> actions;
    auto option = [&](string id, w title) { actions.push_back(id); labels.push_back(title); };
    option("check", T(L"آزمون سلامت و کارت گرافیک", L"Test engine and GPU"));
    if (source!="base") {
        if (enabled) option("disable", T(L"غیرفعال‌سازی موقت", L"Disable temporarily"));
        else option("enable", T(L"فعال‌سازی دوباره", L"Enable again"));
    }
    if (info.value("managed",false) && source!="managed")
        option("managed", T(L"استفاده از بستهٔ نصب‌شده", L"Use installed pack"));
    if (info.value("bundled",false) && source!="bundled")
        option("bundled", T(L"استفاده از پوشهٔ همراه", L"Use companion folder"));
    option("inspect", T(L"اتصال فایل محلی FFmpeg", L"Link local FFmpeg"));
    if (source=="managed") option("remove", T(L"حذف بستهٔ نصب‌شده", L"Uninstall pack"));
    if (source=="external") option("remove", T(L"قطع اتصال فایل محلی", L"Unlink external file"));
    option("status", T(L"بازخوانی وضعیت", L"Refresh"));
    const auto actionDone=info.value("action","");
    const bool success=info.value("ok",false);
    SYSTEMTIME now{};
    GetLocalTime(&now);
    wchar_t timeText[16]{};
    swprintf(timeText,16,L"%02d:%02d:%02d",now.wHour,now.wMinute,now.wSecond);
    w result=T(L"وضعیت فعلی", L"Current status");
    if (actionDone=="status" && success) result=T(L"وضعیت به‌روز شد", L"Status refreshed");
    if (actionDone=="check" && success) result=T(L"آزمون انجام شد", L"Test complete");
    if (actionDone=="import" || actionDone=="download") result=T(L"بسته نصب و فعال شد",L"Installed and enabled");
    if (actionDone=="disable") result=T(L"بازگشت به موتور پایه",L"Using built-in engine");
    if (actionDone=="remove") result=T(L"بسته حذف یا اتصال قطع شد",L"Pack removed or unlinked");
    if (!success) result=T(L"درخواست انجام نشد",L"Action failed");
    f.group(result+L"    •    "+timeText);
    f.help(T(L"کدک‌ها برای تبدیل و فشرده‌سازی با F5 هستند. بستهٔ تکمیلی تبدیل صوت و قالب‌های ویدئویی بیشتری اضافه می‌کند. برای پاک‌سازی تگ‌ها به آن نیازی نیست.",
             L"Codecs power conversion in F5. The optional pack adds audio encoding and more video formats. Cleaning works without it."),56);
    f.combo("operation", T(L"عملیات", L"Action"), labels);
    f.tip("operation", T(L"ادامه، عملیات انتخابی را اجرا می‌کند. بازخوانی، نتیجه را همین‌جا با ساعت بررسی نشان می‌دهد. آزمون، کارت گرافیک را هم امتحان می‌کند.",
                         L"Continue runs this action. Refresh updates the on-screen report and time. Test also checks the GPU."));
    if (!info.value("ok", false)) {
        f.group(T(L"عملیات کامل نشد", L"Action incomplete"));
        f.help((actionDone=="download" ?
                T(L"اتصال به PyPI و اجازهٔ نوشتن کنار برنامه را بررسی کنید. می‌توانید فایل WHL را هم آفلاین وارد کنید.\n", L"Check PyPI access and folder permissions, or import a local WHL.\n") :
                actionDone=="import" ?
                T(L"بستهٔ اصلی و دسترسی نوشتن کنار برنامه را بررسی کنید.\n", L"Check the original ZIP and folder permissions.\n") :
                T(L"مسیر و دسترسی فایل را بررسی کنید.\n", L"Check the path and access permissions.\n")) + val(info,"message"),65);
    }
    if (success && (actionDone=="import" || actionDone=="download"))
        f.help(T(L"نصب کامل شد. در بخش تبدیل (F5) می‌توانید همین حالا از کدک‌ها استفاده کنید.",
                 L"Installed. Open Convert (F5) to use these codecs now."),42);
    f.help(T(L"نتیجهٔ بازخوانی در همین صفحه نشان داده می‌شود. برای بررسی کارت گرافیک «آزمون سلامت» را اجرا کنید.",
             L"Refresh updates this page. Run the health test to try your GPU."),40);
    f.group(L"FFmpeg   •   " + val(info,"version") + L"   /   " + sizeStr(info.value("size",0.0)));
    f.help(T(L"صوت     ",L"Audio     ") + capabilitiesText(info,"audio") +
           T(L"\nویدئو     ",L"\nVideo     ") + capabilitiesText(info,"video") +
           T(L"\nتصویر     ",L"\nImage     ") + capabilitiesText(info,"image"), 80);
    if (info.value("gpuTested",false)) {
        f.group(T(L"شتاب‌دهنده‌های موفق در آزمون عملی", L"Passed a sample encode"));
        f.help(info.at("gpuReady").empty() ? T(L"شتاب‌دهندهٔ سازگار پیدا نشد. از پردازنده استفاده کنید.",L"No compatible GPU detected. Use CPU encoding.")
                                           : capabilitiesText(info,"gpuReady"), 46);
    } else {
        f.group(T(L"پشتیبانی موتور از شتاب گرافیکی",L"Hardware encoders in this build"));
        f.help(capabilitiesText(info,"hardware") + T(L"\nبرای بررسی روی این دستگاه، آزمون سلامت را اجرا کنید.", L"\nRun the test to check this computer."), 60);
    }
    f.edit("path", T(L"موتور در حال استفاده", L"Effective executable"), 50, 7);
    f.edit("sha256", L"SHA-256", 46, 7);
    f.okText=T(L"ادامه", L"Continue");
    f.second=T(L"ورود ZIP یا WHL", L"Import ZIP / WHL");
    f.extraText=T(L"دریافت از PyPI",L"Get from PyPI");
    f.backButton=conversion::workspace.fromConversion();
    if (!f.run(740)) return conversion::workspace.closeFromCodecs();
    if (f.result==11) return chooseEngine(true);
    if (f.result==13) return;
    const string action = f.result==15 ? "download" : actions.at(f.data.at("operation").get<int>());
    if (action=="download") {
        if (ask(T(L"حدود ۳۰ مگابایت از files.pythonhosted.org دریافت شود؟ برنامه بستهٔ imageio-ffmpeg 0.6.0 و شناسهٔ FFmpeg 7.1 را بررسی و در MediaClean.Plugins نصب می‌کند. فایلی از صف ارسال نمی‌شود.",
                  L"Download about 30 MiB from files.pythonhosted.org? MediaClean verifies imageio-ffmpeg 0.6.0 and FFmpeg 7.1 before installation in MediaClean.Plugins. No queued files are sent.")))
            codecRequest("download",{{"confirmed",true}});
        else codecRequest("status");
        return;
    }
    if (action=="inspect") return chooseEngine(false);
    if (action=="remove" && !ask(source=="external" ?
            T(L"اتصال قطع شود؟ فایل اصلی باقی می‌ماند.",L"Unlink this tool? The original file will be kept.") :
            T(L"بستهٔ نصب‌شده حذف شود؟ نسخهٔ پایه باقی می‌ماند.",L"Uninstall this pack? The built-in engine will remain available."))) return codecRequest("status");
    codecRequest(action);
}

static void drawWallet(Canvas &c, Box area, const Wallet &wallet) {
    // Whole device pixels and a four-module quiet zone, including at fractional DPI.
    RECT r = rect(area);
    const int count = wallet.modules + 8;
    const int unit = min(r.right-r.left, r.bottom-r.top) / count;
    if (unit < 1) return;
    const int side = count * unit;
    const int x = (r.left + r.right - side)/2, y = (r.top + r.bottom - side)/2;
    auto saved = c.g->Save();
    c.g->ResetTransform();
    c.g->SetSmoothingMode(SmoothingModeNone);
    c.fill({x,y,side,side},0xFFFFFF);
    for (int j=0; j<wallet.modules; ++j)
        for (int i=0; i<wallet.modules; ++i)
            if ((wallet.rows[j] >> i) & 1)
                c.fill({x+(i+4)*unit, y+(j+4)*unit, unit, unit},0x000000);
    c.g->Restore(saved);
}
static void supportPanel() {
    static constexpr int mapToWallet[] = {0,1,2,1,1,1};
    vector<w> networks = {L"Solana   /   SOL, USDC, USDT", L"Ethereum   /   ETH, USDC, USDT",
                          L"Bitcoin   /   BTC   ·   Taproot", L"BNB Smart Chain   /   BNB",
                          L"Base   /   ETH, USDC", L"Polygon PoS   /   POL, USDC"};
    Form f(L"Buy Me a Coffee", T(L"حمایت اختیاری از توسعهٔ MediaClean", L"Optional support for MediaClean development"),
           {{"wallet",utf(wallets[0].address)}});
    f.combo("network", T(L"شبکه و نمونهٔ ارز", L"Network and example assets"),networks);
    f.tip("network", T(L"با انتخاب شبکه، کد و آدرس تغییر می‌کنند. برای انتقال، نام شبکه را در کیف پول تطبیق دهید.",
                       L"Choose a network to display the matching QR and address. Check the same network in your wallet."));
    f.help(L"",215);
    f.fields.back().key="illustration";
    f.edit("wallet",T(L"آدرس عمومی", L"Public address"), 48, 7);
    f.help(T(L"کد QR فقط آدرس است. در کیف پول، شبکه و ارز را دقیق بررسی کنید. آدرس مشترک بین چند شبکه به معنی انتقال بین آن‌ها نیست.",
             L"The QR contains only the address. Verify the network and asset in your wallet. Shared addresses do not transfer funds between networks."),62);
    int selected=0;
    f.onChoice=[&](int i) {
        if (i<0 || i>=int(networks.size())) return;
        selected=i;
        SetWindowTextW(f.fields[2].box,wallets[mapToWallet[i]].address);
    };
    f.illustration=[&](Canvas &c, Box b) { drawWallet(c,b,wallets[mapToWallet[selected]]); };
    f.okText=T(L"کپی آدرس", L"Copy address");
    if (!f.run(680)) return;
    int i=f.data.at("network").get<int>();
    if (i<0 || i>=int(networks.size()) || i!=selected || val(f.data,"wallet")!=wallets[mapToWallet[i]].address) {
        toast(T(L"شبکه را دوباره انتخاب کنید.",L"Please select the network again."));
        return;
    }
    toast(clipText(wallets[mapToWallet[i]].address) ? T(L"آدرس کپی شد   •   ", L"Address copied   •   ")+networks[i]
                                                   : T(L"کپی انجام نشد. دوباره امتحان کنید.", L"Clipboard busy. Try again."));
}

