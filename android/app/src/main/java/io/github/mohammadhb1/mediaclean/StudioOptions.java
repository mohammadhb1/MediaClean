package io.github.mohammadhb1.mediaclean;

import android.app.Dialog;
import android.widget.*;
import org.json.*;
import java.util.*;

abstract class StudioOptions extends Ui {
    static final String[] MODES={"balanced","deep","remove","keep"};
    static final String[] FORMATS={"320","v0","v2","wav","jpg","png","webp","mp4"};
    static final String[] FIELDS={"title","artist","album","albumartist","year","genre","tracknumber","composer",
        "lyrics","syncedlyrics","comment","copyright","url","woar","publisher","isrc","encoder","description","software"};
    static final String DEFAULT_URL="https://t.me/Pantheon_Of_Melodies";
    JSONObject options=new JSONObject();
    boolean conversion;
    abstract void render();
    String mode(){return options.optString("mode","balanced");}
    String modeLabel(String mode){
        switch(mode){
            case "deep":return t("عمیق","Deep");
            case "remove":return t("حذف همه","Remove all");
            case "keep":return t("حفظ همه","Keep all");
            default:return t("متعادل","Balanced");
        }
    }
    String explanation(String m){
        switch(m){
            case "deep":return t("حذف تگ‌ها، کاور و امضا. اگر بررسی کامل ممکن نباشد، خروجی ساخته نمی‌شود. داده‌های ضروری پخش باقی می‌مانند.","Strip tags, covers and signatures. Stop if verification is incomplete. Required playback data remains.");
            case "remove":return t("همهٔ تگ‌های قابل حذف و کاور حذف می‌شوند. ویرایش دستی و امضا غیرفعال است.","Remove optional fields and artwork. Manual edits and signatures are disabled.");
            case "keep":return t("یک کپی با حفظ محتوا. ویرایش‌ها، فیلترها و امضا خاموش هستند.","Copy without changing the media. Edits, filters and signatures are off.");
            default:return t("موارد انتخابی را نگه دارید. حذف لینک، متن ترانه و امضا را در تنظیمات تعیین کنید.","Keep chosen fields. Adjust link removal, lyrics and signature in settings.");
        }
    }
    String formatName(String fmt){
        if(fmt.equals("320"))return "MP3 • 320 kbps";
        if(fmt.startsWith("v"))return "MP3 • "+fmt.toUpperCase(Locale.ROOT);
        return fmt.toUpperCase(Locale.ROOT);
    }
    String details(String fmt){
        switch(fmt){
            case "320":return t("نرخ ثابت ۳۲۰، بیشترین حجم بین این سه گزینه و سازگاری خوب با پخش‌کننده‌ها.","Constant bitrate, largest of these three settings and broad player support.");
            case "v0":return t("نرخ متغیر با کیفیت بالا. برای آرشیو شنیداری با حجم کمتر از ۳۲۰.","High quality variable bitrate. Usually smaller than 320.");
            case "v2":return t("نرخ متغیر کم‌حجم‌تر. مناسب گوشی و شنیدن روزمره.","Smaller variable bitrate files for portable listening.");
            case "wav":return t("صدای PCM شانزده بیتی بدون فشرده‌سازی. حجم بالا.","Uncompressed 16-bit PCM. Large output.");
            case "mp4":return t("ویدئوی H.264 با کدک دستگاه. سازگاری به گوشی بستگی دارد.","H.264 video using the device encoder. Availability depends on the device.");
            default:return t("تبدیل عکس. در PNG، فشرده‌سازی کیفیت پیکسل‌ها را کم نمی‌کند.","Image conversion. PNG compression preserves pixel quality.");
        }
    }
    static void put(JSONObject o,String k,Object v){
        try{o.put(k,v);}catch(JSONException error){throw new IllegalArgumentException(error);}
    }
    JSONObject read(String value){
        try{return new JSONObject(value);}catch(Exception ignored){return new JSONObject();}
    }
    void persist(){prefs.edit().putString("options",options.toString()).putBoolean("conversion",conversion).apply();}
    Jobs.Config config(boolean preview,Jobs.Item item){
        Jobs.Config c=new Jobs.Config();c.preview=preview;
        if(conversion){
            c.format=options.optString("format","320");
            c.quality=options.optInt("quality",84);c.side=options.optInt("side",0);
            return c;
        }
        Plan p=c.plan;p.mode=mode();
        boolean balanced=mode().equals("balanced");
        p.stripLinks=balanced&&options.optBoolean("links",true);
        p.keepCover=mode().equals("keep")||(balanced&&options.optBoolean("cover",true));
        if(!balanced)return c;
        p.trimLast=options.optInt("trim",0);
        String ext=Jobs.ext(item.name);
        if(options.optBoolean("enabled",false)&&(AudioEngine.supports(ext)||ext.equals("zip"))){
            p.signature=options.optString("signature",DEFAULT_URL);
            p.signUrl=options.optBoolean("url",true);p.signAuthor=options.optBoolean("author",true);p.signLyrics=options.optBoolean("lyric",true);
        }
        for(String k:FIELDS)if(options.optBoolean("keep."+k,p.keep.contains(k)))p.keep.add(k);else p.keep.remove(k);
        JSONObject defaults=options.optJSONObject("defaults");
        if(defaults!=null)for(String k:FIELDS)if(defaults.has(k))p.edits.put(k,defaults.optString(k));
        p.edits.putAll(item.edits);return c;
    }
    int number(EditText e,int max,int low){
        int n=Integer.parseInt(text(e));
        if(n<low||n>max)throw new IllegalArgumentException(low+" – "+max);
        return n;
    }
    String profilePrefix(){return conversion?"encode/":"profile/";}
    void presets(){
        LinearLayout b=col();Dialog d=sheet(t("پریست‌های من","My presets"),b);
        action(b,t("＋ ساخت از تنظیمات فعلی","＋ New from current settings"),()->{
            d.dismiss();editor(read(options.toString()),true,"");
        });
        title(b,t("الگوهای آماده","Built-in templates"));
        for(String key:conversion?FORMATS:MODES){
            LinearLayout box=card(b);
            add(box,label(conversion?formatName(key):modeLabel(key),16,accent,true),0);
            hint(box,conversion?details(key):explanation(key));
            JSONObject cfg=new JSONObject();put(cfg,conversion?"format":"mode",key);
            pair(box,button(t("استفاده","Use"),true,()->{d.dismiss();activate(cfg);}),
                button(t("ساخت از این الگو","Customize"),false,()->{d.dismiss();editor(cfg,true,"");}));
        }
        title(b,t("ذخیره‌شده","Saved"));
        int count=0;
        for(String key:new TreeSet<>(prefs.getAll().keySet())){
            if(!key.startsWith(profilePrefix()))continue;
            count++;
            String name=key.substring(profilePrefix().length());
            JSONObject cfg=read(prefs.getString(key,"{}"));
            LinearLayout box=card(b);title(box,name);
            pair(box,button(t("استفاده","Use"),true,()->{d.dismiss();activate(cfg);}),
                button(t("ویرایش یا کپی","Edit or copy"),false,()->{d.dismiss();editor(cfg,true,name);}));
            action(box,t("حذف پریست","Delete preset"),()->new android.app.AlertDialog.Builder(this).setMessage(name)
                .setPositiveButton(t("حذف","Delete"),(dlg,w)->{prefs.edit().remove(key).apply();d.dismiss();presets();})
                .setNegativeButton(t("لغو","Cancel"),null).show());
        }
        if(count==0)hint(b,t("برای شروع یک الگو انتخاب کنید.","Choose a template to start."));
    }
    void activate(JSONObject cfg){
        JSONObject next=read(options.toString());
        if(!conversion){
            next=read(cfg.toString());
            for(String k:new String[]{"format","quality","side"})if(options.has(k))put(next,k,options.opt(k));
        }else{
            put(next,"format",cfg.optString("format","320"));
            put(next,"quality",cfg.optInt("quality",84));put(next,"side",cfg.optInt("side",0));
        }
        options=next;persist();render();
    }
    void editor(JSONObject draft,boolean save,String name){
        LinearLayout b=col();
        Dialog d=sheet(save?t("ساخت و ویرایش پریست","Preset editor"):t("تنظیمات کار","Job settings"),b);
        EditText preset=save?field(b,t("نام پریست","Preset name"),name,false):null;
        LinearLayout group=card(b);
        String[] keys=conversion?FORMATS:MODES;
        String field=conversion?"format":"mode";
        String key=draft.optString(field,keys[0]);
        TextView detail=hint(group,conversion?details(key):explanation(key));
        Button type=button(conversion?formatName(key):modeLabel(key),false,()->{});
        group.addView(type,0,new LinearLayout.LayoutParams(-1,-2));
        LinearLayout extra=col();add(b,extra,0);
        type.setOnClickListener(v->{
            String[] names=new String[keys.length];for(int i=0;i<keys.length;i++)names[i]=conversion?formatName(keys[i]):modeLabel(keys[i]);
            choose(t("انتخاب","Choose"),names,i->{
                put(draft,field,keys[i]);type.setText(names[i]);detail.setText(conversion?details(keys[i]):explanation(keys[i]));
                extra.setVisibility(conversion||keys[i].equals("balanced")?0:8);
            });
        });
        Runnable collect;
        if(conversion){
            LinearLayout sizes=card(extra);
            title(sizes,t("کیفیت و اندازهٔ تصویر و ویدئو","Picture and video quality"));
            EditText quality=field(sizes,t("کیفیت، از ۱ تا ۱۰۰","Quality, 1 to 100"),""+draft.optInt("quality",84),false);
            EditText side=field(sizes,t("حداکثر ضلع بر حسب پیکسل، صفر برای اندازهٔ اصلی","Longest edge in pixels, 0 for original size"),""+draft.optInt("side",0),false);
            hint(sizes,t("این دو مقدار روی صدا اثری ندارند. خروجی تبدیل ممکن است تگ‌ها و کاور ورودی را نگه ندارد.","These settings do not affect audio. Converted outputs can lose tags and artwork."));
            collect=()->{put(draft,"quality",number(quality,100,1));int n=number(side,8192,0);if(n>0&&n<64)throw new IllegalArgumentException("64 – 8192 px");put(draft,"side",n);};
        }else{
            extra.setVisibility(key.equals("balanced")?0:8);
            LinearLayout filters=card(extra);title(filters,t("پاک‌سازی گروهی","Batch cleanup"));
            CheckBox cover=check(filters,t("حفظ کاور آهنگ","Keep artwork"),draft.optBoolean("cover",true));
            CheckBox links=check(filters,t("پاک کردن لینک‌ها، ایمیل و شناسه‌ها","Remove links, emails and handles"),draft.optBoolean("links",true));
            EditText trim=field(filters,t("حذف چند خط پایانی متن ترانه پس از فیلتر","Last lyric lines to trim after filters"),""+draft.optInt("trim",0),false);
            LinearLayout sig=card(extra);title(sig,t("امضا","Signature"));
            CheckBox on=check(sig,t("افزودن به فایل صوتی","Sign audio files"),draft.optBoolean("enabled",false));
            EditText link=field(sig,t("نشانی یا متن امضا","URL or signature text"),draft.optString("signature",DEFAULT_URL),false);
            CheckBox url=check(sig,"URL • WXXX",draft.optBoolean("url",true));
            CheckBox author=check(sig,"Author’s URL • WOAR",draft.optBoolean("author",true));
            CheckBox lyrics=check(sig,t("انتهای متن ترانه","End of lyrics"),draft.optBoolean("lyric",true));
            hint(sig,t("اگر فقط متن وارد می‌کنید، گزینه‌های URL را بردارید.","For plain text, turn off both URL options."));
            LinearLayout tags=card(extra);title(tags,t("تگ‌های مورد نظر برای حفظ","Fields to keep"));
            Map<String,CheckBox> boxes=new LinkedHashMap<>();Plan defaults=new Plan();
            pair(tags,button(t("همه","All"),false,()->{for(CheckBox v:boxes.values())v.setChecked(true);}),
                button(t("هیچ‌کدام","None"),false,()->{for(CheckBox v:boxes.values())v.setChecked(false);}));
            for(String k:FIELDS)boxes.put(k,check(tags,k,draft.optBoolean("keep."+k,defaults.keep.contains(k))));
            JSONObject edits=read(draft.optString("defaults","{}"));
            action(tags,t("متن پیش‌فرض برای تگ‌ها","Set default tag values"),()->{
                LinearLayout form=col();Dialog dlg=sheet(t("جایگزینی گروهی","Batch values"),form);
                hint(form,t("مقادیر واردشده در همهٔ فایل‌های سازگار جایگزین می‌شوند. خالی یعنی بدون جایگزینی.","Values apply to the whole batch. Leave blank to skip a field."));
                Map<String,EditText> inputs=new LinkedHashMap<>();
                for(String k:FIELDS)inputs.put(k,field(form,k,edits.optString(k,""),k.equals("lyrics")));
                add(form,button(t("ثبت مقادیر","Set values"),true,()->{
                    for(String k:FIELDS){String s=text(inputs.get(k));if(s.isEmpty())edits.remove(k);else put(edits,k,s);}
                    dlg.dismiss();
                }),12);
            });
            collect=()->{
                if(!draft.optString("mode","balanced").equals("balanced"))return;
                String s=text(link);
                if(on.isChecked()&&(s.isEmpty()||!(url.isChecked()||author.isChecked()||lyrics.isChecked())))
                    throw new IllegalArgumentException(t("متن امضا و حداقل یک مقصد را انتخاب کنید.","Enter a signature and choose a destination."));
                if(on.isChecked()&&(url.isChecked()||author.isChecked())&&!s.matches("https?://[^\\s/]+.*"))
                    throw new IllegalArgumentException(t("برای تگ نشانی، لینک کامل لازم است.","The URL fields need a full link."));
                put(draft,"cover",cover.isChecked());put(draft,"links",links.isChecked());put(draft,"trim",number(trim,10000,0));
                put(draft,"enabled",on.isChecked());put(draft,"signature",s);put(draft,"url",url.isChecked());
                put(draft,"author",author.isChecked());put(draft,"lyric",lyrics.isChecked());
                put(draft,"defaults",edits);
                for(String k:FIELDS)put(draft,"keep."+k,boxes.get(k).isChecked());
            };
        }
        add(b,button(save?t("ذخیره و استفاده از پریست","Save and use preset"):t("اعمال تنظیمات","Apply settings"),true,()->{
            try{
                collect.run();
                if(save){
                    String n=text(preset);if(n.isEmpty()||n.length()>80)throw new IllegalArgumentException(t("نام کوتاهی انتخاب کنید.","Choose a short name."));
                    if(!n.equals(name)&&prefs.contains(profilePrefix()+n))throw new IllegalArgumentException(t("این نام قبلاً استفاده شده است.","Name already used."));
                    prefs.edit().putString(profilePrefix()+n,draft.toString()).apply();
                }
                activate(draft);d.dismiss();
            }catch(Exception e){toast(readable(e));}
        }),14);
    }
}
