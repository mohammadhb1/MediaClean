package io.github.mohammadhb1.mediaclean;

import android.app.*;
import android.os.*;
import android.view.*;
import android.content.*;
import android.graphics.*;
import android.graphics.drawable.GradientDrawable;
import android.content.res.ColorStateList;
import android.widget.*;
import java.util.*;

abstract class Ui extends Activity {
    SharedPreferences prefs;
    boolean fa;
    int base, panel, raised, accent, ink, muted, border;
    final int bad=0xffff9a91;
    String t(String f,String e){return fa?f:e;}
    int dp(int n){return Math.round(n*getResources().getDisplayMetrics().density);}
    void style(){
        prefs=getSharedPreferences("studio",MODE_PRIVATE);
        fa=prefs.getBoolean("fa",true);
        int i=prefs.getInt("theme",0);
        base=new int[]{0xff0c1322,0xff071713,0xff151320,0xffeff4f9}[i];
        panel=new int[]{0xff151f33,0xff102621,0xff211f32,0xffffffff}[i];
        raised=new int[]{0xff20314b,0xff193931,0xff322d4d,0xffe1eaf4}[i];
        ink=i==3?0xff122541:0xfff1f6ff;
        muted=i==3?0xff47607a:0xffb2c3da;
        border=i==3?0xffccd9e8:0xff364764;
        int a=prefs.getInt("accent",0);
        accent=(i==3?new int[]{0xff087a70,0xff335bbb,0xff753ba4,0xffa14b15}:
            new int[]{0xff61e2cf,0xff8db8ff,0xffcca6ff,0xffffbc81})[a];
        getWindow().setStatusBarColor(base);
        getWindow().setNavigationBarColor(base);
        getWindow().getDecorView().setLayoutDirection(fa?View.LAYOUT_DIRECTION_RTL:View.LAYOUT_DIRECTION_LTR);
    }
    GradientDrawable bg(int color,int radius,int outline){
        GradientDrawable g=new GradientDrawable();g.setColor(color);g.setCornerRadius(dp(radius));
        if(outline!=0)g.setStroke(dp(1),outline);
        return g;
    }
    LinearLayout col(){LinearLayout l=new LinearLayout(this);l.setOrientation(LinearLayout.VERTICAL);return l;}
    LinearLayout row(){LinearLayout l=new LinearLayout(this);l.setGravity(Gravity.CENTER_VERTICAL);return l;}
    void pad(View v,int h,int y){v.setPadding(dp(h),dp(y),dp(h),dp(y));}
    void add(LinearLayout parent,View v,int top){
        LinearLayout.LayoutParams lp=new LinearLayout.LayoutParams(-1,-2);lp.topMargin=dp(top);parent.addView(v,lp);
    }
    void flex(LinearLayout p,View v,float w){
        LinearLayout.LayoutParams lp=new LinearLayout.LayoutParams(0,-2,w);
        if(p.getChildCount()>0)lp.setMarginStart(dp(7));p.addView(v,lp);
    }
    TextView label(String s,int sp,int color,boolean bold){
        TextView v=new TextView(this);v.setText(s);v.setTextSize(sp);v.setTextColor(color);
        if(bold)v.setTypeface(Typeface.DEFAULT_BOLD);
        v.setGravity(Gravity.START|Gravity.CENTER_VERTICAL);
        v.setTextDirection(View.TEXT_DIRECTION_FIRST_STRONG);
        v.setLineSpacing(dp(2),1.04f);return v;
    }
    void title(LinearLayout p,String name){add(p,label(name,19,ink,true),4);}
    TextView hint(LinearLayout p,String s){TextView v=label(s,14,muted,false);add(p,v,6);return v;}
    LinearLayout card(LinearLayout p){
        LinearLayout l=col();l.setBackground(bg(panel,18,border));pad(l,14,14);add(p,l,12);return l;
    }
    Button button(String name,boolean primary,Runnable action){
        Button b=new Button(this);b.setAllCaps(false);b.setText(name);b.setTextSize(14);b.setTypeface(Typeface.DEFAULT_BOLD);
        b.setTextColor(primary?base:ink);b.setBackground(bg(primary?accent:raised,12,primary?0:border));
        b.setMinWidth(0);b.setMinimumWidth(0);b.setMinHeight(dp(48));b.setMinimumHeight(dp(48));pad(b,9,10);
        b.setOnClickListener(v->action.run());return b;
    }
    void action(LinearLayout p,String name,Runnable run){add(p,button(name,false,run),8);}
    void pair(LinearLayout p,Button first,Button second){
        if(getResources().getConfiguration().fontScale>1.4f ||getResources().getConfiguration().screenWidthDp<330){
            add(p,first,7);add(p,second,7);
        }else{LinearLayout l=row();flex(l,first,1);flex(l,second,1);add(p,l,8);}
    }
    EditText field(LinearLayout p,String name,String s,boolean multi){
        hint(p,name);
        EditText e=new EditText(this);e.setSingleLine(!multi);
        if(multi){e.setMinLines(3);e.setGravity(Gravity.TOP|Gravity.START);}
        e.setBackground(bg(base,10,border));e.setTextSize(15);e.setTextColor(ink);e.setText(s);
        e.setTextDirection(View.TEXT_DIRECTION_FIRST_STRONG);e.setMinHeight(dp(48));pad(e,12,8);add(p,e,5);return e;
    }
    CheckBox check(LinearLayout p,String name,boolean value){
        CheckBox c=new CheckBox(this);c.setText(name);c.setChecked(value);c.setTextSize(15);
        c.setTextColor(ink);c.setButtonTintList(ColorStateList.valueOf(accent));c.setMinHeight(dp(48));add(p,c,3);return c;
    }
    Dialog sheet(String heading,LinearLayout body){
        Dialog d=new Dialog(this,android.R.style.Theme_Material_NoActionBar);
        LinearLayout frame=col();frame.setBackgroundColor(base);
        if(Build.VERSION.SDK_INT>=35)frame.setOnApplyWindowInsetsListener((v,w)->{
            v.setPadding(w.getSystemWindowInsetLeft(),w.getSystemWindowInsetTop(),w.getSystemWindowInsetRight(),w.getSystemWindowInsetBottom());
            return w;
        });
        frame.setLayoutDirection(fa?View.LAYOUT_DIRECTION_RTL:View.LAYOUT_DIRECTION_LTR);
        LinearLayout top=row();pad(top,14,10);top.setBackgroundColor(panel);
        top.addView(button(t("برگشت","Back"),false,d::dismiss));
        flex(top,label(heading,19,ink,true),1);add(frame,top,0);
        ScrollView view=new ScrollView(this);view.addView(body);pad(body,16,14);
        frame.addView(view,new LinearLayout.LayoutParams(-1,0,1));d.setContentView(frame);d.show();
        d.getWindow().setSoftInputMode(WindowManager.LayoutParams.SOFT_INPUT_ADJUST_RESIZE);
        return d;
    }
    void message(String heading,String value){
        LinearLayout box=col();TextView text=hint(box,value);text.setTextIsSelectable(true);text.setTextColor(ink);
        action(box,t("کپی متن","Copy text"),()->copyText(value));sheet(heading,box);
    }
    void copyText(String value){
        ((ClipboardManager)getSystemService(CLIPBOARD_SERVICE)).setPrimaryClip(ClipData.newPlainText("MediaClean",value));
        toast(t("کپی شد","Copied"));
    }
    void toast(String value){Toast.makeText(this,value,Toast.LENGTH_LONG).show();}
    void choose(String name,String[] names,Choice callback){
        new AlertDialog.Builder(this).setTitle(name).setItems(names,(d,i)->callback.select(i)).show();
    }
    interface Choice{void select(int i);}
    String text(EditText field){return field.getText().toString().trim();}
    static String readable(Throwable e){return e.getMessage()==null?e.getClass().getSimpleName():e.getMessage();}
}
