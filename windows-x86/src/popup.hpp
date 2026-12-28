// Native menu navigation, with the same colors and typography as the rest of the application.
static bool paintMenuItem(DRAWITEMSTRUCT &i) {
    if(i.CtlType!=ODT_MENU || !i.itemData) return false;
    auto *text=reinterpret_cast<const wchar_t*>(i.itemData);
    bool selected=(i.itemState&ODS_SELECTED)!=0;
    HBRUSH b=CreateSolidBrush(cr(selected?mix(cm.panel,cm.accent,17):cm.panel));
    FillRect(i.hDC,&i.rcItem,b); DeleteObject(b);
    int saved=SaveDC(i.hDC);
    SetLayout(i.hDC,0);
    RECT r=i.rcItem;
    InflateRect(&r,-px(12),0);
    SetTextColor(i.hDC,cr(selected?cm.accent:cm.ink));
    SetBkMode(i.hDC,TRANSPARENT);
    SelectObject(i.hDC,font(14,selected?600:400,fa?1:0));
    DrawTextW(i.hDC,text,-1,&r,DT_VCENTER|DT_END_ELLIPSIS|DT_NOPREFIX|DT_SINGLELINE|(fa?DT_RIGHT|DT_RTLREADING:DT_LEFT));
    RestoreDC(i.hDC,saved);
    return true;
}
static int menu(vector<pair<int,w>> choices) {
    HMENU h=CreatePopupMenu();
    HBRUSH brush=CreateSolidBrush(cr(cm.panel));
    MENUINFO info{sizeof(info)};
    info.fMask=MIM_BACKGROUND;info.hbrBack=brush;
    SetMenuInfo(h,&info);
    for(auto &opt:choices) AppendMenuW(h,opt.first?MF_OWNERDRAW:MF_SEPARATOR,opt.first,opt.second.c_str());
    POINT p; GetCursorPos(&p);
    int id=TrackPopupMenu(h,TPM_RETURNCMD|TPM_NONOTIFY|(fa?TPM_RIGHTALIGN:0),p.x,p.y,0,mainWin,NULL);
    DestroyMenu(h);DeleteObject(brush);
    return id;
}
