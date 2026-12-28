package io.github.mohammadhb1.mediaclean;

import android.app.*;
import android.os.*;
import android.view.*;
import android.content.*;
import android.content.res.Configuration;
import android.graphics.*;
import android.net.Uri;
import android.widget.*;
import java.io.*;
import java.util.*;
import java.util.concurrent.*;

public final class MainActivity extends StudioOptions {
    private final ArrayList<Jobs.Item> queue=new ArrayList<>();
    private final ExecutorService worker=Executors.newSingleThreadExecutor();
    private boolean busy;
    private volatile boolean stopped;
    private volatile Thread active;
    private String status="";
    private Uri destination;
    private ScrollView scroll;
    private int page=0;
    private static final int OPEN=11, FOLDER=12, TARGET=13, EXPORT=14;
    private Bitmap photo;
    private Jobs jobs;
    private TextView progress;
    private View screen;
    @Override public void onCreate(Bundle state){
        super.onCreate(state);style();
        jobs=new Jobs(getApplicationContext(),this::update);
        options=read(prefs.getString("options","{}"));conversion=prefs.getBoolean("conversion",false);
        String uri=prefs.getString("destination","");
        if(!uri.isEmpty())destination=Uri.parse(uri);
        if(state!=null){
            ArrayList<String> items=state.getStringArrayList("queue");
            if(items!=null)for(String item:items){
                org.json.JSONObject o=read(item);
                Jobs.Item it=new Jobs.Item(Uri.parse(o.optString("uri")),o.optString("name"));
                it.selected=o.optBoolean("checked",true);queue.add(it);
            }
        }
        render();
    }
    @Override protected void onSaveInstanceState(Bundle state){
        super.onSaveInstanceState(state);
        ArrayList<String> files=new ArrayList<>();int length=0;
        for(Jobs.Item it:queue){
            org.json.JSONObject o=new org.json.JSONObject();
            put(o,"uri",it.uri.toString());put(o,"name",it.name);put(o,"checked",it.selected);
            String s=o.toString();length+=s.length();if(length>100000)break;
            files.add(s);
        }
        state.putStringArrayList("queue",files);
    }
    @Override public void onConfigurationChanged(Configuration c){super.onConfigurationChanged(c);render();}
    @Override public void onDestroy(){stop();worker.shutdownNow();super.onDestroy();}
    @Override public void onBackPressed(){
        if(busy)new AlertDialog.Builder(this).setMessage(t("عملیات متوقف شود؟","Stop the current job?"))
            .setPositiveButton(t("توقف","Stop"),(d,n)->stop()).setNegativeButton(t("ادامه","Continue"),null).show();
        else super.onBackPressed();
    }
    private void stop(){stopped=true;Thread w=active;if(w!=null)w.interrupt();}
    private void update(String s){
        runOnUiThread(()->{status=s;if(progress!=null)progress.setText(s);});
    }
    interface Background { Runnable work()throws Exception; }
    private void submit(String task,Background work){
        if(busy)return;
        busy=true;stopped=false;status=task;render();
        worker.submit(()->{
            active=Thread.currentThread();
            Runnable result;
            try{
                if(stopped)throw new InterruptedIOException();
                result=work.work();
            }catch(Exception | OutOfMemoryError e){
                result=()->{status=stopped?t("متوقف شد","Stopped"):readable(e);if(!stopped)message(t("بررسی فایل","File check"),status);};
            }finally{active=null;Thread.interrupted();}
            Runnable complete=result;
            runOnUiThread(()->{
                if(isDestroyed()||isFinishing())return;
                busy=false;status="";complete.run();render();
            });
        });
    }
    private int selected(){int n=0;for(Jobs.Item it:queue)if(it.selected)n++;return n;}
    private void selectAll(boolean selected){for(Jobs.Item it:queue)it.selected=selected;render();}
    @Override void render(){
        int y=scroll==null?0:scroll.getScrollY();
        LinearLayout root=col();screen=root;root.setBackgroundColor(base);
        root.setOnApplyWindowInsetsListener((v,w)->{
            v.setPadding(w.getSystemWindowInsetLeft(),w.getSystemWindowInsetTop(),w.getSystemWindowInsetRight(),w.getSystemWindowInsetBottom());return w;
        });
        LinearLayout head=row();pad(head,15,10);head.setBackgroundColor(panel);
        ImageView logo=new ImageView(this);logo.setImageResource(R.drawable.icon);
        head.addView(logo,new LinearLayout.LayoutParams(dp(42),dp(42)));
        LinearLayout brand=col();pad(brand,6,0);
        TextView wordmark=label("MediaClean",19,ink,true);
        TextView version=label("2.6.0  /  ANDROID",11,accent,false);
        wordmark.setTextAlignment(View.TEXT_ALIGNMENT_VIEW_START);
        version.setTextAlignment(View.TEXT_ALIGNMENT_VIEW_START);
        add(brand,wordmark,0);add(brand,version,0);flex(head,brand,1);
        head.addView(button(t("منو","Menu"),false,this::menu));add(root,head,0);
        scroll=new ScrollView(this);scroll.setFillViewport(true);
        LinearLayout content=col();pad(content,14,6);scroll.addView(content);root.addView(scroll,new LinearLayout.LayoutParams(-1,0,1));
        if(busy){
            LinearLayout box=card(content);title(box,t("در حال پردازش","Working"));
            progress=hint(box,status);ProgressBar bar=new ProgressBar(this,null,android.R.attr.progressBarStyleHorizontal);
            bar.setIndeterminate(true);add(box,bar,16);action(box,t("توقف","Stop"),this::stop);
        }else{
            progress=null;
            LinearLayout columns=getResources().getConfiguration().screenWidthDp>=740?row():col();
            columns.setGravity(Gravity.TOP);add(content,columns,0);
            LinearLayout settings=col(),list=col();
            if(columns.getOrientation()==LinearLayout.HORIZONTAL){flex(columns,settings,0.92f);flex(columns,list,1.08f);}
            else{add(columns,settings,0);add(columns,list,0);}
            strip(settings);queue(list);
            if(!status.isEmpty()){TextView v=hint(content,status);v.setTextColor(accent);v.setTextIsSelectable(true);}
            if(!queue.isEmpty()){
                LinearLayout bar=col();bar.setBackgroundColor(panel);pad(bar,14,8);
                String n="  ·  "+selected();
                pair(bar,button(t("پیش‌نمایش","Preview"),false,()->run(true)),
                    button((conversion?t("تبدیل","Convert"):t("پاک‌سازی","Clean"))+n,true,()->run(false)));
                add(root,bar,0);
            }
        }
        setContentView(root);
        if(!busy&&y>0)scroll.post(()->scroll.scrollTo(0,y));
    }
    private void strip(LinearLayout box){
        pair(box,button(t("متادیتا","Metadata"),!conversion,()->{conversion=false;persist();render();}),
            button(t("تبدیل و فشرده‌سازی","Convert"),conversion,()->{conversion=true;persist();render();}));
        LinearLayout controls=card(box);
        if(!conversion){
            LinearLayout line=row();flex(line,label(t("روش پاک‌سازی","Cleanup mode"),17,ink,true),1);
            line.addView(button("?",false,()->message(t("روش‌ها","Modes"),modeGuide())));add(controls,line,0);
            pair(controls,modeButton("balanced"),modeButton("deep"));pair(controls,modeButton("keep"),modeButton("remove"));
            hint(controls,explanation(mode()));
        }else{
            String f=options.optString("format","320");
            add(controls,label(formatName(f),20,accent,true),0);hint(controls,details(f));
            hint(controls,t("فایل‌های تبدیل‌شده ممکن است کاور و تگ‌ها را از دست بدهند.","Conversion may discard artwork and metadata."));
        }
        pair(controls,button(t("تنظیمات","Settings"),false,()->editor(read(options.toString()),false,"")),
            button(t("پریست‌ها","Presets"),false,this::presets));
    }
    private String modeGuide(){
        StringBuilder s=new StringBuilder();
        for(String m:MODES)s.append(modeLabel(m)).append("\n").append(explanation(m)).append("\n\n");
        return s.toString();
    }
    private Button modeButton(String m){return button(modeLabel(m),m.equals(mode()),()->{put(options,"mode",m);persist();render();});}
    private void queue(LinearLayout box){
        LinearLayout card=card(box);
        title(card,t("صف فایل‌ها","Queue")+"  ·  "+queue.size());
        if(queue.isEmpty())hint(card,t("فایل‌ها یا یک ZIP را انتخاب کنید. برای پوشه، زیرپوشه‌ها هم خوانده می‌شوند.","Select media, a ZIP or a folder. Folders include subfolders."));
        pair(card,button(t("＋ فایل یا ZIP","＋ Files or ZIP"),true,()->pick(OPEN)),button(t("پوشه","Folder"),false,()->pick(FOLDER)));
        if(!queue.isEmpty()){
            pair(card,button(t("انتخاب همه","Select all"),false,()->selectAll(true)),button(t("لغو انتخاب","Select none"),false,()->selectAll(false)));
            if(selected()>0)action(card,t("حذف انتخاب‌ها از صف","Remove selected from queue"),()->{queue.removeIf(it->it.selected);page=0;render();});
            page=Math.min(page,(queue.size()-1)/12);
            for(int i=page*12;i<Math.min(queue.size(),page*12+12);i++){
                Jobs.Item it=queue.get(i);
                LinearLayout row=card(box);
                CheckBox cb=check(row,it.name,it.selected);
                cb.setOnCheckedChangeListener((v,on)->{it.selected=on;render();});
                if(!it.report.isEmpty()){
                    TextView r=hint(row,it.report);r.setMaxLines(4);r.setTextColor(it.report.startsWith("×")?bad:accent);
                }
                pair(row,button(t("تگ‌ها و تصویر","Tags & image"),false,()->inspect(it)),
                    button(t("نتیجه","Result"),false,()->report(it)));
            }
            if(queue.size()>12){
                hint(box,(page+1)+" / "+((queue.size()+11)/12));
                pair(box,button(t("قبلی","Previous"),false,()->{if(page>0)page--;render();}),
                    button(t("بعدی","Next"),false,()->{if((page+1)*12<queue.size())page++;render();}));
            }
        }
        LinearLayout dest=card(box);title(dest,t("محل ذخیره","Output folder"));
        hint(dest,destination==null?(Build.VERSION.SDK_INT>=29?"Download / MediaClean":t("هنگام ذخیره انتخاب کنید. فایل اصلی تغییر نمی‌کند.","Choose when saving. Original files are left intact.")):
            destination.getLastPathSegment()+"\n"+t("به فایل‌های هم‌نام شماره اضافه می‌شود.","Duplicate names are numbered."));
        action(dest,t("انتخاب پوشهٔ خروجی","Choose output folder"),()->pick(TARGET));
        if(destination!=null&&Build.VERSION.SDK_INT>=29)action(dest,t("ذخیره در دانلودهای گوشی","Use device Downloads"),()->{
            destination=null;prefs.edit().remove("destination").apply();render();
        });
        if(destination!=null)action(dest,t("باز کردن پوشه","Open folder"),()->{
            Uri folder=android.provider.DocumentsContract.buildDocumentUriUsingTree(destination,android.provider.DocumentsContract.getTreeDocumentId(destination));
            open(folder,android.provider.DocumentsContract.Document.MIME_TYPE_DIR);
        });
    }
    private void open(Uri u,String mime){
        try{startActivity(new Intent(Intent.ACTION_VIEW).setDataAndType(u,mime).addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION));}
        catch(Exception e){toast(t("نمایشگر سازگار پیدا نشد.","No compatible viewer."));}
    }
    private void report(Jobs.Item it){
        LinearLayout box=col();
        title(box,it.name);
        TextView summary=hint(box,it.report.isEmpty()?t("هنوز پردازش نشده است.","No job yet."):it.report);
        summary.setTextIsSelectable(true);
        if(it.output!=null)action(box,t("باز کردن خروجی","View output"),()->open(it.output,jobsMime(it)));
        action(box,t("کپی گزارش","Copy report"),()->copyText(it.report));
        sheet(t("نتیجه","Result"),box);
    }
    private String jobsMime(Jobs.Item it){String m=getContentResolver().getType(it.output);return m==null?Jobs.mime(it.name):m;}
    private void pick(int kind){
        Intent i=new Intent(kind==OPEN?Intent.ACTION_OPEN_DOCUMENT:Intent.ACTION_OPEN_DOCUMENT_TREE);
        i.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION|Intent.FLAG_GRANT_PERSISTABLE_URI_PERMISSION);
        if(kind==OPEN)i.addCategory(Intent.CATEGORY_OPENABLE).setType("*/*").putExtra(Intent.EXTRA_ALLOW_MULTIPLE,true);
        if(kind==TARGET||kind==EXPORT)i.addFlags(Intent.FLAG_GRANT_WRITE_URI_PERMISSION);
        startActivityForResult(i,kind);
    }
    private void remember(Uri u,int flags){
        try{getContentResolver().takePersistableUriPermission(u,flags&3);}catch(Exception ignored){}
    }
    @Override public void onActivityResult(int k,int result,Intent data){
        super.onActivityResult(k,result,data);
        if(result!=RESULT_OK||data==null){
            if(k==TARGET)awaiting=false;
            if(k==EXPORT)photo=null;
            return;
        }
        Uri u=data.getData();int flags=data.getFlags();
        if(k==EXPORT&&u!=null){savePhoto(u);return;}
        if(k==TARGET&&u!=null){
            destination=u;remember(u,flags);prefs.edit().putString("destination",u.toString()).apply();
            render();if(awaiting){awaiting=false;run(false);}return;
        }
        List<Uri> selected=new ArrayList<>();
        if(data.getClipData()!=null)for(int i=0;i<data.getClipData().getItemCount();i++)selected.add(data.getClipData().getItemAt(i).getUri());
        else if(u!=null)selected.add(u);
        submit(t("خواندن فهرست","Reading files"),()->{
            List<Jobs.Item> items=new ArrayList<>();int skipped=0;
            if(k==FOLDER&&u!=null){remember(u,flags&1);items.addAll(jobs.folder(u));}
            else for(Uri uri:selected){
                Jobs.Item item=jobs.identify(uri);
                if(Jobs.accepts(Jobs.ext(item.name))){items.add(item);remember(uri,flags&1);}else skipped++;
            }
            int ignored=skipped;
            return ()->{
                Set<Uri> known=new HashSet<>();for(Jobs.Item old:queue)known.add(old.uri);
                for(Jobs.Item item:items)if(known.add(item.uri))queue.add(item);
                if(ignored>0||items.isEmpty())toast(t("فرمت‌های پشتیبانی‌نشده رد شدند.","Unsupported files skipped.")+" "+ignored);
            };
        });
    }
    private boolean awaiting;
    private void run(boolean preview){
        if(selected()==0){toast(t("یک فایل را انتخاب کنید.","Select a file."));return;}
        if(!preview&&destination==null&&Build.VERSION.SDK_INT<29){awaiting=true;pick(TARGET);return;}
        List<Jobs.Item> batch=new ArrayList<>();for(Jobs.Item it:queue)if(it.selected)batch.add(it);
        if(!preview){
            String op=conversion?formatName(options.optString("format","320")):modeLabel(mode());
            String prompt=op+"  ·  "+batch.size()+"\n"+(destination==null?"Download / MediaClean":destination.getLastPathSegment())+"\n"+
                t("نسخهٔ جدید در این پوشه ساخته می‌شود.","New copies will be saved here.");
            new AlertDialog.Builder(this).setTitle(t("تأیید خروجی","Confirm output")).setMessage(prompt)
                .setPositiveButton(t("شروع","Start"),(d,i)->process(batch,false)).setNegativeButton(t("برگشت","Back"),null).show();
        }else process(batch,true);
    }
    private void process(List<Jobs.Item> batch,boolean preview){
        submit(t("آماده‌سازی","Preparing"),()->{
            int good=0,failed=0;
            for(Jobs.Item it:batch){
                if(stopped)break;
                update((good+failed+1)+" / "+batch.size()+"\n"+it.name);
                try{
                    jobs.run(it,destination,config(preview,it));
                    it.report=(preview?t("پیش‌نمایش، ذخیره نشده","Preview, unsaved"):t("ذخیره شد","Saved"))+"\n"+it.report;
                    good++;
                }catch(Exception e){it.report="× "+(stopped?t("متوقف شد","Stopped"):readable(e));failed++;}
            }
            String result=(preview?t("پیش‌نمایش","Preview"):t("ذخیره شد","Saved"))+"  "+good+"  ·  "+t("ناموفق","Failed")+"  "+failed;
            return ()->{status=result;toast(result);if(batch.size()==1)report(batch.get(0));};
        });
    }
    private void inspect(Jobs.Item it){
        submit(t("خواندن تگ‌ها","Reading tags"),()->{
            File file=jobs.copy(it);
            try{
                Map<String,String> values=Jobs.inspect(file);
                Bitmap image=Preview.image(file);
                return ()->showTags(it,values,image);
            }finally{file.delete();}
        });
    }
    private void showTags(Jobs.Item it,Map<String,String> values,Bitmap image){
        LinearLayout b=col();Dialog d=sheet(t("تگ‌ها و تصویر","Tags & image"),b);title(b,it.name);
        if(image!=null){
            ImageView v=new ImageView(this);v.setImageBitmap(image);v.setAdjustViewBounds(true);
            v.setMaxHeight(dp(280));v.setScaleType(ImageView.ScaleType.FIT_CENTER);add(b,v,10);
            Runnable show=()->{LinearLayout zoom=col();ImageView big=new ImageView(this);big.setImageBitmap(image);
                big.setAdjustViewBounds(true);add(zoom,big,0);pair(zoom,button(t("ذخیره PNG","Save PNG"),true,()->{photo=image;pick(EXPORT);}),
                    button(t("کپی تصویر","Copy image"),false,()->Preview.clip(this,image)));sheet(it.name,zoom);};
            v.setOnClickListener(w->show.run());action(b,t("مشاهده و ذخیرهٔ تصویر","View and save picture"),show);
        }
        boolean archive=Jobs.ext(it.name).equals("zip");
        boolean audio=AudioEngine.supports(Jobs.ext(it.name));
        hint(b,archive?t("قوانین گروهی به هر فایل داخل آرشیو اعمال می‌شوند.","Batch rules apply to each entry."):
            t("برای ویرایش روی نام تگ بزنید. تغییر دستی در حالت متعادل اعمال می‌شود.","Tap a field to edit it. Manual changes apply in Balanced mode."));
        Set<String> keys=new TreeSet<>(String.CASE_INSENSITIVE_ORDER);keys.addAll(values.keySet());keys.addAll(it.edits.keySet());
        if(!archive)keys.addAll(Arrays.asList(audio?FIELDS:new String[]{"title","artist","comment","copyright","description","software"}));
        Jobs.Config cfg=config(false,it);
        int n=0;
        for(String key:keys){
            if(++n>180){hint(b,t("برای نمایش، ۱۸۰ مورد اول آمده‌اند.","Showing the first 180 entries."));break;}
            String current=values.get(key);String s=it.edits.containsKey(key)?it.edits.get(key):current;
            boolean editable=!archive && Arrays.asList(FIELDS).contains(key);
            LinearLayout group=card(b);
            add(group,label(key,16,accent,true),0);
            TextView content=hint(group,s==null||s.isEmpty()?"—":s);
            content.setMaxLines(key.equals("lyrics")?8:3);content.setTextColor(ink);
            if(editable){
                String planned=cfg.plan.value(key,current);
                if(!conversion&&audio&&current!=null)hint(group,planned==null?t("حذف","Remove"):planned.equals(current)?t("حفظ","Keep"):t("تغییر","Change"));
                group.setOnClickListener(v->{
                    LinearLayout editor=col();Dialog edit=sheet(key,editor);EditText field=field(editor,key,s==null?"":s,true);
                    hint(editor,t("خالی بگذارید تا تگ حذف شود.","Leave blank to remove the field."));
                    pair(editor,button(t("اعمال","Apply"),true,()->{
                        it.edits.put(key,text(field));conversion=false;put(options,"mode","balanced");persist();
                        edit.dismiss();d.dismiss();showTags(it,values,image);render();
                    }),button(t("بازنشانی","Reset"),false,()->{it.edits.remove(key);edit.dismiss();d.dismiss();showTags(it,values,image);}));
                });
            }else content.setTextIsSelectable(true);
        }
    }
    private void savePhoto(Uri tree){
        Bitmap picture=photo;photo=null;if(picture==null)return;
        submit("PNG",()->{
            File tmp=File.createTempFile("preview-",".png",getCacheDir());
            try{
                Preview.write(picture,tmp);jobs.save(tmp,tree,"MediaClean.png");
                return ()->toast(t("تصویر ذخیره شد","Image saved"));
            }finally{tmp.delete();}
        });
    }
    private void menu(){
        if(busy)return;
        LinearLayout b=col();Dialog d=sheet("MediaClean",b);
        action(b,t("راهنمای قدم‌به‌قدم","Guided tour"),()->{d.dismiss();lesson(0);});
        action(b,t("پوسته و رنگ","Appearance"),()->choose(t("پوسته","Theme"),
            fa?new String[]{"شب","نئون ملایم","بنفش","روشن"}:new String[]{"Midnight","Soft neon","Violet","Day"},i->{
                prefs.edit().putInt("theme",i).apply();choose(t("رنگ دوم","Accent"),fa?new String[]{"فیروزه‌ای","آبی","بنفش","هلویی"}:new String[]{"Mint","Blue","Violet","Peach"},j->{
                    prefs.edit().putInt("accent",j).apply();d.dismiss();style();render();
                });
            }));
        action(b,t("English","فارسی"),()->{prefs.edit().putBoolean("fa",!fa).apply();d.dismiss();style();render();});
        action(b,t("فرمت‌ها و کدک‌های دستگاه","Device codecs"),()->message(t("کدک‌ها","Codecs"),Preview.codecs()));
        action(b,t("دستیار اختیاری","Optional assistant"),()->Extras.assistant(this));
        action(b,t("گزارش صف","Queue report"),()->{
            StringBuilder all=new StringBuilder();for(Jobs.Item it:queue)all.append(it.name).append("\n").append(it.report).append("\n\n");
            message(t("نتایج","Results"),all.toString());
        });
        action(b,"Buy Me a Coffee",()->Extras.donate(this));
        action(b,t("درباره و مجوزها","About & licenses"),()->Extras.notices(this));
        hint(b,t("پردازش روی دستگاه انجام می‌شود. فقط دستیار اختیاری از اینترنت استفاده می‌کند.","Files are processed locally. Only the optional assistant needs the internet."));
    }
    private void lesson(int i){
        String[] pages=fa?new String[]{"از صف، فایل، ZIP یا پوشه‌ای را اضافه کنید. انتخاب هر ردیف تعیین می‌کند روی چه فایل‌هایی کار شود.",
            "متعادل برای انتخاب استثناهاست. برای برداشتن همهٔ تگ‌های اختیاری با بررسی سخت‌گیرانه از عمیق استفاده کنید.",
            "در تنظیمات متعادل، تعداد سطر پایانی، مقصد امضا و تگ‌های مجاز را انتخاب کنید. با تگ‌ها و تصویر هر فایل را جدا بررسی کنید.",
            "در تبدیل، از پریست‌ها قالب صدا، ویدئو یا تصویر را انتخاب کنید. پیش‌نمایش یک خروجی موقت کامل می‌سازد و آن را ذخیره نمی‌کند.",
            "پوشه را تعیین کنید. خروجی هم‌نام شماره می‌گیرد. با نتیجه، تغییرات هر فایل را ببینید."}:
            new String[]{"Add files, a ZIP or a folder. Check the rows you want to process.",
            "Choose Balanced for exceptions or Deep to require verification of metadata removal.",
            "Settings control signatures, lyric trimming and the fields to keep. Tap Tags & image for per-file edits.",
            "Choose a conversion preset for your media type. Preview processes a temporary copy and discards it.",
            "Choose an output folder. Duplicate names get numbers. Open Result for the changes."};
        scroll.smoothScrollTo(0,i==0||i==4?scroll.getChildAt(0).getHeight():0);
        AlertDialog dlg=new AlertDialog.Builder(this).setTitle((i+1)+" / "+pages.length).setMessage(pages[i])
            .setPositiveButton(i==4?t("پایان","Done"):t("بعدی","Next"),(d,n)->{if(i<4)lesson(i+1);})
            .setNegativeButton(t("بستن","Close"),null).setNeutralButton(i>0?t("قبلی","Previous"):null,(d,n)->{if(i>0)lesson(i-1);}).show();
        dlg.getWindow().setGravity(i==0||i==4?Gravity.TOP:Gravity.BOTTOM);
    }
}
