package io.github.mohammadhb1.mediaclean;

import android.app.*;
import android.graphics.*;
import android.text.InputType;
import android.widget.*;
import org.json.*;
import javax.net.ssl.HttpsURLConnection;
import java.io.*;
import java.net.*;
import java.nio.charset.StandardCharsets;

final class Extras {
    private static String read(InputStream stream)throws IOException{
        try(InputStream in=stream;ByteArrayOutputStream bytes=new ByteArrayOutputStream()){
            byte[] buf=new byte[8192];int n;
            while((n=in.read(buf))!=-1){
                if(bytes.size()+n>1048576)throw new IOException("Response too large");
                bytes.write(buf,0,n);
            }
            return new String(bytes.toByteArray(),StandardCharsets.UTF_8);
        }
    }
    static void notices(Ui a){
        LinearLayout b=a.col();
        a.title(b,"MediaClean Lite 2.6.0");
        a.hint(b,"Android 7+  •  GPL-2.0-or-later\nMP3 • jump3r 1.0.5 • LGPL-2.1-or-later");
        a.hint(b,a.t("صدا، عکس و ویدئو روی دستگاه پردازش می‌شوند. برای تبدیل ویدئو توانایی کدک‌های گوشی مهم است. فایل‌های رمزدار و همهٔ شکل‌های یک فرمت پشتیبانی نمی‌شوند.",
            "Processing runs locally. Video export depends on installed device codecs. Encrypted archives and some file variants are unsupported."));
        for(String license:new String[]{"LICENSE","LGPL-2.1","jump3r-1.0.5.pom"}){
            a.action(b,license,()->{try{a.message(license,read(a.getAssets().open("licenses/"+license)));}catch(Exception e){a.toast(Ui.readable(e));}});
        }
        a.sheet(a.t("مجوزها","Licenses"),b);
    }
    static void donate(Ui a){
        try{
            JSONArray wallets=new JSONArray(read(a.getAssets().open("wallets.json")));
            String[] nets={"Solana","Ethereum","Bitcoin · Taproot","BNB Chain","Base","Polygon"};
            a.choose("Buy Me a Coffee",nets,i->{
                try{
                    JSONArray record=wallets.getJSONArray(i>2?1:i);
                    String address=record.getString(0);
                    int n=record.getInt(1);
                    Bitmap bmp=Bitmap.createBitmap(n+8,n+8,Bitmap.Config.ARGB_8888);
                    bmp.eraseColor(Color.WHITE);
                    for(int y=0;y<n;y++){
                        long line=record.getJSONArray(2).getLong(y);
                        for(int x=0;x<n;x++)if((line&(1L<<x))!=0)bmp.setPixel(4+x,4+y,Color.BLACK);
                    }
                    LinearLayout b=a.col();
                    a.title(b,nets[i]);
                    a.hint(b,a.t("قبل از ارسال، شبکه و نشانی را در کیف پول خودتان کنترل کنید. برنامه تراکنش انجام نمی‌دهد.","Check the network and address in your wallet. No transactions are made in this app."));
                    ImageView qr=new ImageView(a);qr.setImageBitmap(Bitmap.createScaledBitmap(bmp,(n+8)*10,(n+8)*10,false));
                    qr.setAdjustViewBounds(true);qr.setMaxHeight(a.dp(300));a.add(b,qr,12);
                    a.hint(b,address).setTextIsSelectable(true);
                    a.action(b,a.t("کپی نشانی","Copy address"),()->a.copyText(address));
                    a.sheet("Buy Me a Coffee",b);
                }catch(Exception error){a.toast(Ui.readable(error));}
            });
        }catch(Exception e){a.toast(Ui.readable(e));}
    }
    static void assistant(Ui a){
        LinearLayout b=a.col();a.sheet(a.t("دستیار","Assistant"),b);
        a.title(b,a.t("راهنمای آفلاین","Offline tips"));
        a.hint(b,a.t("برای حفظ عکس کاور از متعادل استفاده کنید. برای خروجی سبک‌تر MP3 V2 را امتحان کنید. برای بررسی بدون ذخیره، پیش‌نمایش را بزنید.",
            "Use Balanced to keep artwork. Try MP3 V2 for a smaller file. Preview processes a temporary copy without saving."));
        a.title(b,a.t("سرویس دلخواه","Custom service"));
        a.hint(b,a.t("فقط پرسش تایپ‌شده و توضیح امکانات به سرویس انتخابی فرستاده می‌شود. کلید روی دیسک ذخیره نمی‌شود.","Only your question and a brief feature guide are sent. Your API key is not saved to disk."));
        EditText url=a.field(b,"HTTPS · Chat Completions","",false);
        EditText model=a.field(b,"Model","",false);
        EditText token=a.field(b,"API key","",false);
        token.setInputType(InputType.TYPE_CLASS_TEXT|InputType.TYPE_TEXT_VARIATION_PASSWORD);token.setSaveEnabled(false);
        EditText prompt=a.field(b,a.t("پرسش","Question"),"",true);
        Button send=a.button(a.t("ارسال به نشانی بالا","Send to this endpoint"),true,()->{});
        a.add(b,send,14);TextView reply=a.hint(b,"");reply.setTextIsSelectable(true);
        send.setOnClickListener(v->{
            String endpoint=a.text(url),m=a.text(model),key=a.text(token),q=a.text(prompt);
            if(!endpoint.startsWith("https://")||q.isEmpty()||m.isEmpty()||key.isEmpty()){a.toast(a.t("نشانی HTTPS و همهٔ فیلدها لازم است.","HTTPS and all fields are required."));return;}
            send.setEnabled(false);reply.setText("…");
            new Thread(()->{
                HttpsURLConnection c=null;String answer;
                try{
                    URL address=new URL(endpoint);
                    if(address.getUserInfo()!=null||address.getHost().isEmpty())throw new IOException("Invalid HTTPS address");
                    c=(HttpsURLConnection)address.openConnection();c.setInstanceFollowRedirects(false);
                    c.setConnectTimeout(12000);c.setReadTimeout(40000);c.setRequestMethod("POST");
                    c.setRequestProperty("Authorization","Bearer "+key);c.setRequestProperty("Content-Type","application/json");c.setDoOutput(true);
                    String guide="Help the user operate MediaClean Android in their language. No file or execution access. Queue supports files, folders and ZIP. Metadata modes are Balanced (Settings for bulk fields, lyric trim and signature), Keep all, Remove all, Deep (reject incomplete verification). Tags & image edits a file. Conversion presets MP3 320/V0/V2, WAV, JPG, PNG, WEBP, MP4 subject to device codec availability. Preview makes a temporary copy. Result lists changes. Never claim to have processed files.";
                    JSONArray messages=new JSONArray().put(new JSONObject().put("role","system").put("content",guide))
                        .put(new JSONObject().put("role","user").put("content",q));
                    byte[] data=new JSONObject().put("model",m).put("messages",messages).toString().getBytes(StandardCharsets.UTF_8);
                    try(OutputStream out=c.getOutputStream()){out.write(data);}
                    int code=c.getResponseCode();if(code<200||code>299)throw new IOException("HTTP "+code);
                    answer=new JSONObject(read(c.getInputStream())).getJSONArray("choices").getJSONObject(0).getJSONObject("message").getString("content");
                }catch(Exception error){answer=error instanceof IOException && Ui.readable(error).startsWith("HTTP ")?Ui.readable(error):a.t("پاسخ معتبر دریافت نشد.","No valid response.");}
                finally{if(c!=null)c.disconnect();}
                String value=answer;
                a.runOnUiThread(()->{reply.setText(value);send.setEnabled(true);});
            }).start();
        });
    }
}
