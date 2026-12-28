package io.github.mohammadhb1.mediaclean;

import android.content.*;
import android.database.Cursor;
import android.net.Uri;
import android.provider.DocumentsContract;
import android.provider.DocumentsContract.Document;
import android.provider.OpenableColumns;
import android.webkit.MimeTypeMap;
import java.io.*;
import java.util.*;
import java.util.zip.*;

final class Jobs {
    static final class Item {
        final Uri uri;
        final String name;
        final LinkedHashMap<String,String> edits=new LinkedHashMap<>();
        boolean selected=true;
        volatile String report="";
        volatile Uri output;
        Item(Uri uri,String name){this.uri=uri;this.name=name;}
    }
    static class Config {
        Plan plan=new Plan();
        String format="";
        int quality=84, side=0;
        boolean preview;
        String suffix(String in){
            if(format.isEmpty())return in;
            return Arrays.asList("v0","v2","320").contains(format)?"mp3":format;
        }
    }
    interface Tick { void update(String text); }
    private final ContentResolver resolver;
    private final File cache;
    private final Tick tick;
    private final byte[] buffer=new byte[65536];
    private long expanded;
    private static final long LIMIT=4L*1024*1024*1024;
    Jobs(Context c,Tick tick){
        resolver=c.getContentResolver();
        cache=c.getCacheDir();
        this.tick=tick;
    }
    static String ext(String name){
        int i=name.lastIndexOf('.');
        return i<0?"":name.substring(i+1).toLowerCase(Locale.ROOT);
    }
    static boolean accepts(String e){
        return e.equals("zip")||AudioEngine.supports(e)||VisualEngine.supports(e)||
            Arrays.asList("ogg","opus","3gp","webm","mkv","wav","mp4","flac","m4a","aac").contains(e);
    }
    static String name(String value){
        return value.replaceAll("[/\\\\:*?\"<>|\\p{Cntrl}]","_").trim();
    }
    static String title(String name){
        int index=name.lastIndexOf('.');
        return index<=0?name:name.substring(0,index);
    }
    static String mime(String filename){
        String m=MimeTypeMap.getSingleton().getMimeTypeFromExtension(ext(filename));
        return m==null?"application/octet-stream":m;
    }
    Item identify(Uri u)throws IOException {
        String n=null;
        try(Cursor c=resolver.query(u,new String[]{OpenableColumns.DISPLAY_NAME},null,null,null)){
            if(c!=null&&c.moveToFirst())n=c.getString(0);
        }
        if(n==null||n.trim().isEmpty())throw new IOException("Filename unavailable");
        return new Item(u,name(n));
    }
    List<Item> folder(Uri tree)throws IOException {
        ArrayList<Item> files=new ArrayList<>();
        ArrayDeque<String> pending=new ArrayDeque<>();
        HashSet<String> seen=new HashSet<>();
        pending.add(DocumentsContract.getTreeDocumentId(tree));
        while(!pending.isEmpty()){
            AudioExport.check();
            String id=pending.remove();
            if(!seen.add(id))continue;
            if(seen.size()>1500||files.size()>5000)throw new IOException("Folder too large");
            try(Cursor c=children(tree,id)){
                while(c.moveToNext()){
                    String doc=c.getString(0),n=c.getString(1);
                    if(Document.MIME_TYPE_DIR.equals(c.getString(2)))pending.add(doc);
                    else if(n!=null && accepts(ext(n))){
                        files.add(new Item(DocumentsContract.buildDocumentUriUsingTree(tree,doc),name(n)));
                        if(files.size()>5000)throw new IOException("More than 5000 files");
                    }
                }
            }
        }
        return files;
    }
    private Cursor children(Uri tree,String id)throws IOException {
        Cursor c=resolver.query(DocumentsContract.buildChildDocumentsUriUsingTree(tree,id),
            new String[]{Document.COLUMN_DOCUMENT_ID,Document.COLUMN_DISPLAY_NAME,Document.COLUMN_MIME_TYPE},null,null,null);
        if(c==null)throw new IOException("Folder access unavailable");
        return c;
    }
    File copy(Item it)throws IOException{
        String suffix=ext(it.name);
        if(!suffix.matches("[a-z0-9]{1,10}"))throw new IOException("Unknown extension");
        File temp=File.createTempFile("in-","."+suffix,cache);
        boolean ok=false;
        try(InputStream in=resolver.openInputStream(it.uri);OutputStream out=new FileOutputStream(temp)){
            if(in==null)throw new IOException("No file access");
            transfer(in,out,true,false);ok=true;return temp;
        }finally{if(!ok)temp.delete();}
    }
    private void transfer(InputStream in,OutputStream out,boolean local,boolean zip)throws IOException{
        int n;long written=0;
        while((n=in.read(buffer))!=-1){
            AudioExport.check();
            if(local && (written&((1<<22)-1))<65536 && cache.getUsableSpace()<33554432L)
                throw new IOException("Insufficient temporary storage");
            written+=n;
            if(zip && (expanded+=n)>LIMIT)throw new IOException("ZIP exceeds 4 GiB expanded");
            out.write(buffer,0,n);
        }
    }
    static LinkedHashMap<String,String> inspect(File f)throws Exception{
        if(AudioEngine.supports(ext(f.getName())))return AudioEngine.inspect(f);
        if(ext(f.getName()).equals("zip")){
            LinkedHashMap<String,String> list=new LinkedHashMap<>();
            try(ZipFile zip=new ZipFile(f)){
                Enumeration<? extends ZipEntry> it=zip.entries();
                while(it.hasMoreElements()){
                    ZipEntry e=it.nextElement();
                    if(!e.isDirectory())list.put(e.getName(),e.getSize()+" B");
                    if(list.size()>5000)throw new IOException("ZIP exceeds 5000 entries");
                }
            }
            return list;
        }
        return VisualEngine.inspect(f);
    }
    private String process(File src,File dst,Config cfg)throws Exception{
        if(!cfg.format.isEmpty()){
            if(Arrays.asList("v0","v2","320","wav").contains(cfg.format))return AudioExport.convert(src,dst,cfg.format);
            return VisualEngine.convert(src,dst,cfg.quality,cfg.side);
        }
        return AudioEngine.supports(ext(src.getName()))?AudioEngine.clean(src,dst,cfg.plan):VisualEngine.clean(src,dst,cfg.plan);
    }
    private String archive(File src,File dst,Config cfg)throws Exception{
        int count=0;
        expanded=0;
        Set<String> used=new TreeSet<>(String.CASE_INSENSITIVE_ORDER);
        try(ZipFile zip=new ZipFile(src);ZipOutputStream out=new ZipOutputStream(new BufferedOutputStream(new FileOutputStream(dst)))){
            if(zip.size()>5000)throw new IOException("ZIP exceeds 5000 entries");
            Enumeration<? extends ZipEntry> entries=zip.entries();
            while(entries.hasMoreElements()){
                AudioExport.check();
                ZipEntry entry=entries.nextElement();
                if(entry.isDirectory())continue;
                String n=entry.getName().replace('\\','/');
                if(n.startsWith("/")||n.contains(":")||n.contains("\0")||Arrays.asList(n.split("/")).contains(".."))
                    throw new IOException("Unsafe ZIP path");
                String e=ext(n);
                if(!accepts(e)||e.equals("zip"))throw new IOException("ZIP contains an unsupported file • "+n);
                tick.update((count+1)+" / "+zip.size()+" · "+n);
                File from=File.createTempFile("member-","."+e,cache);
                File to=File.createTempFile("result-","."+cfg.suffix(e),cache);
                try{
                    try(InputStream in=zip.getInputStream(entry);OutputStream f=new FileOutputStream(from)){transfer(in,f,true,true);}
                    process(from,to,cfg);
                    if(to.length()==0)throw new IOException("Empty output");
                    String target=unique(title(n)+"."+cfg.suffix(e),used);
                    ZipEntry member=new ZipEntry(target);
                    member.setTime(315532800000L);
                    out.putNextEntry(member);
                    try(InputStream in=new FileInputStream(to)){transfer(in,out,true,false);}
                    out.closeEntry();count++;
                }catch(Exception fail){throw new IOException(n+" • "+fail.getMessage(),fail);}
                finally{from.delete();to.delete();}
            }
        }
        if(count==0)throw new IOException("Empty archive");
        try(ZipFile result=new ZipFile(dst)){if(result.size()!=count)throw new IOException("ZIP entry count mismatch");}
        return "ZIP • "+count;
    }
    static String unique(String n,Set<String> used){
        String next=n;int i=1;
        while(!used.add(next))next=title(n)+" ("+(i++)+")."+ext(n);
        return next;
    }
    void run(Item it,Uri tree,Config cfg)throws Exception{
        it.output=null;
        String e=ext(it.name);
        boolean zip=e.equals("zip");
        String outExt=zip?"zip":cfg.suffix(e);
        File src=copy(it);
        File dst=null;
        try{
            dst=File.createTempFile("out-","."+outExt,cache);
            String summary=zip?archive(src,dst,cfg):process(src,dst,cfg);
            if(!dst.isFile()||dst.length()==0)throw new IOException("Empty output");
            AudioExport.check();
            if(!zip&&cfg.format.isEmpty()){
                Map<String,String> a=inspect(src),b=inspect(dst);
                Set<String> fields=new LinkedHashSet<>(a.keySet());
                fields.addAll(b.keySet());
                StringBuilder diff=new StringBuilder();
                for(String k:fields){
                    if(!Objects.equals(a.get(k),b.get(k)))diff.append("\n").append(!b.containsKey(k)?"− ":!a.containsKey(k)?"+ ":"↔ ").append(k);
                }
                summary+="\n\u200E"+a.size()+" → "+b.size()+diff;
            }
            if(!cfg.preview)it.output=save(dst,tree,title(it.name)+"."+outExt);
            it.report=summary+"\n\u200E"+src.length()+" → "+dst.length()+" B";
            if(it.output!=null){
                try{it.report+="\n"+identify(it.output).name;}
                catch(Exception ignored){it.report+="\n"+it.output.getLastPathSegment();}
            }
        }finally{src.delete();if(dst!=null)dst.delete();}
    }
    Uri save(File f,Uri tree,String suggested)throws Exception{
        if(tree==null&&android.os.Build.VERSION.SDK_INT>=29)return saveDownload(f,name(suggested));
        String folder=DocumentsContract.getTreeDocumentId(tree);
        Set<String> used=new TreeSet<>(String.CASE_INSENSITIVE_ORDER);
        Set<String> ids=new HashSet<>();
        try(Cursor c=children(tree,folder)){
            while(c.moveToNext()){ids.add(c.getString(0));if(c.getString(1)!=null)used.add(c.getString(1));}
        }
        String filename=unique(name(suggested),used);
        Uri dest=DocumentsContract.createDocument(resolver,DocumentsContract.buildDocumentUriUsingTree(tree,folder),mime(filename),filename);
        if(dest==null||ids.contains(DocumentsContract.getDocumentId(dest)))throw new IOException("Could not create a new output");
        boolean ok=false;
        try{
            try(InputStream in=new FileInputStream(f);OutputStream out=resolver.openOutputStream(dest,"w")){
                if(out==null)throw new IOException("Write access denied");
                transfer(in,out,false,false);
            }
            ok=true;return dest;
        }finally{
            if(!ok)try{DocumentsContract.deleteDocument(resolver,dest);}catch(Exception ignored){}
        }
    }
    @android.annotation.TargetApi(29)
    private Uri saveDownload(File src,String name)throws Exception{
        ContentValues meta=new ContentValues();
        meta.put("_display_name",name);
        meta.put("mime_type",mime(name));
        meta.put("relative_path","Download/MediaClean/");
        meta.put("is_pending",1);
        Uri to=resolver.insert(android.provider.MediaStore.Downloads.EXTERNAL_CONTENT_URI,meta);
        if(to==null)throw new IOException("Downloads unavailable");
        boolean saved=false;
        try{
            try(InputStream in=new FileInputStream(src);OutputStream out=resolver.openOutputStream(to,"w")){
                if(out==null)throw new IOException("Cannot write to Downloads");
                transfer(in,out,false,false);
            }
            meta.clear();meta.put("is_pending",0);
            if(resolver.update(to,meta,null,null)!=1)throw new IOException("Could not finalize output");
            saved=true;
            return to;
        }finally{
            if(!saved)try{resolver.delete(to,null,null);}catch(Exception ignored){}
        }
    }
}
