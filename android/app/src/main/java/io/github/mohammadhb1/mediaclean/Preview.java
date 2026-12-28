package io.github.mohammadhb1.mediaclean;

import android.content.*;
import android.database.*;
import android.graphics.*;
import android.media.*;
import android.net.Uri;
import android.os.ParcelFileDescriptor;
import android.provider.OpenableColumns;
import java.io.*;
import java.util.*;

public final class Preview extends ContentProvider {
    private static final String AUTH="io.github.mohammadhb1.mediaclean.clip";
    static Bitmap image(File f){
        try{
            String e=Jobs.ext(f.getName());
            if(e.equals("zip"))return null;
            if(Arrays.asList("mp4","m4v","mov","mkv","webm","3gp").contains(e)){
                MediaMetadataRetriever r=new MediaMetadataRetriever();
                try{
                    r.setDataSource(f.getPath());
                    return r.getFrameAtTime(0,MediaMetadataRetriever.OPTION_CLOSEST_SYNC);
                }finally{r.release();}
            }
            boolean music=AudioEngine.supports(e);
            byte[] cover=music?AudioEngine.cover(f):null;
            if(music&&cover==null)return null;
            BitmapFactory.Options opts=new BitmapFactory.Options();opts.inJustDecodeBounds=true;
            if(music)BitmapFactory.decodeByteArray(cover,0,cover.length,opts);else BitmapFactory.decodeFile(f.getPath(),opts);
            opts.inJustDecodeBounds=false;opts.inSampleSize=1;
            while(Math.max(opts.outHeight,opts.outWidth)/opts.inSampleSize>2048)opts.inSampleSize*=2;
            return music?BitmapFactory.decodeByteArray(cover,0,cover.length,opts):BitmapFactory.decodeFile(f.getPath(),opts);
        }catch(Exception | OutOfMemoryError noPreview){return null;}
    }
    static String codecs(){
        Set<String> lines=new TreeSet<>();
        for(MediaCodecInfo info:new MediaCodecList(MediaCodecList.REGULAR_CODECS).getCodecInfos()){
            String label=info.isEncoder()?"Encode":"Decode";
            for(String mime:info.getSupportedTypes())lines.add(label+"   "+mime+"   "+info.getName());
        }
        return "MP3 • jump3r 1.0.5\nWAV • PCM 16\n\nAndroid MediaCodec\n"+android.text.TextUtils.join("\n",lines);
    }
    static void write(Bitmap image,File file)throws IOException{
        try(FileOutputStream out=new FileOutputStream(file)){
            if(!image.compress(Bitmap.CompressFormat.PNG,100,out))throw new IOException("PNG export failed");
        }
    }
    static void clip(Ui host,Bitmap image){
        new Thread(()->{
            try{
                File dir=new File(host.getCacheDir(),"clips");dir.mkdirs();
                File[] old=dir.listFiles();
                if(old!=null)for(File item:old)if(item.lastModified()<System.currentTimeMillis()-86400000L)item.delete();
                String id=UUID.randomUUID().toString()+".png";
                write(image,new File(dir,id));
                Uri uri=new Uri.Builder().scheme("content").authority(AUTH).appendPath(id).build();
                host.runOnUiThread(()->{
                    ((ClipboardManager)host.getSystemService(Context.CLIPBOARD_SERVICE)).setPrimaryClip(ClipData.newUri(host.getContentResolver(),"MediaClean",uri));
                    host.toast(host.t("تصویر کپی شد","Image copied"));
                });
            }catch(Exception fail){host.runOnUiThread(()->host.toast(Ui.readable(fail)));}
        }).start();
    }
    private File resolve(Uri uri){
        String id=uri.getLastPathSegment();
        if(id==null||!AUTH.equals(uri.getAuthority())||uri.getPathSegments().size()!=1||!id.matches("[a-f0-9-]{36}\\.png"))throw new IllegalArgumentException();
        return new File(new File(getContext().getCacheDir(),"clips"),id);
    }
    public boolean onCreate(){return true;}
    public String getType(Uri u){resolve(u);return "image/png";}
    public ParcelFileDescriptor openFile(Uri uri,String mode)throws FileNotFoundException{
        if(!"r".equals(mode))throw new FileNotFoundException();
        return ParcelFileDescriptor.open(resolve(uri),ParcelFileDescriptor.MODE_READ_ONLY);
    }
    public Cursor query(Uri uri,String[] projection,String selection,String[] args,String sort){
        File file=resolve(uri);
        String[] cols=projection==null?new String[]{OpenableColumns.DISPLAY_NAME,OpenableColumns.SIZE}:projection;
        MatrixCursor c=new MatrixCursor(cols);MatrixCursor.RowBuilder row=c.newRow();
        for(String k:cols)row.add(OpenableColumns.DISPLAY_NAME.equals(k)?"MediaClean.png":OpenableColumns.SIZE.equals(k)?file.length():null);
        return c;
    }
    public Uri insert(Uri u,ContentValues v){throw new UnsupportedOperationException();}
    public int delete(Uri u,String s,String[] a){throw new UnsupportedOperationException();}
    public int update(Uri u,ContentValues v,String s,String[] a){throw new UnsupportedOperationException();}
}
