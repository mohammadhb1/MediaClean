// Schedule follow-up dialogs after the worker has acknowledged the previous request.
static void requestCover(const w &path=L"") {
    if(!focusId || !info.value("count",0) || busy) return;
    J req={{"op","getcover"},{"source",viewingOutput?"output":"input"},{"id",focusId},
           {"index",info.value("index",0)},{"password",viewingOutput?utf(artPassword):""}};
    if(!path.empty()) req["path"]=utf(path);
    call(std::move(req));
}
static void openArtwork(bool copy=false) {
    if(!thumb || busy) return;
    clearLarge();
    enlarged=true;
    copyOnLoad=copy;
    toasty.clear();
    requestCover();
    repaint();
}
static void coverInfoRequest(bool output,int index) {
    if(!items.count(focusId) || busy) return;
    if(!output || !viewingOutput) forgetArtPassword();
    if(output && !viewingOutput && !_wcsicmp(fs::path(items.at(focusId).output).extension().c_str(),L".zip")){
        Form f(T(L"خواندن از فایل فشرده",L"Read saved archive"),
               T(L"اگر برای ZIP رمز انتخاب نکرده‌اید این قسمت را خالی بگذارید.",L"Leave this blank for an unencrypted ZIP."));
        f.edit("pw",T(L"رمز اختیاری",L"Optional password"),34,3);
        if(!f.run(620)) return;
        artPassword=val(f.data,"pw");
    }
    needsInfo=false;
    KillTimer(mainWin,6);
    loadAfterInfo=enlarged;
    call({{"op","info"},{"id",focusId},{"source",output?"output":"input"},
          {"coverIndex",index},{"password",utf(artPassword)}});
}
static void dispatchDeferred() {
    if(loadAfterInfo || pendingCodecs.is_object() || pendingCatalog.is_object() || pendingBridge.is_object() || queuedAction || !deferredPreset.empty())
        PostMessageW(mainWin,WM_APP+31,0,0);
}
static void deferredUI() {
    if(busy) return;
    if(loadAfterInfo) {
        loadAfterInfo=false;
        if(enlarged && thumb) requestCover();
    } else if(pendingCodecs.is_object()) {
        J status=std::move(pendingCodecs);
        pendingCodecs=nullptr;
        codecPanel(status);
        if (!busy) resumeConversionAfterCodecs();
    } else if(pendingBridge.is_object()) {
        J data = std::move(pendingBridge);
        pendingBridge=nullptr;
        bridgeResult(data);
    } else if(pendingCatalog.is_object()) {
        J catalog=std::move(pendingCatalog);
        pendingCatalog=nullptr;
        chooseTagGroups(catalog);
    } else if(!deferredPreset.empty()) {
        string preset=std::move(deferredPreset);
        deferredPreset.clear();
        conversionSuggest(preset);
    } else if(queuedAction) {
        int next=queuedAction;
        queuedAction=0;
        act(next);
    }
}
