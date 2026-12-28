package io.github.mohammadhb1.mediaclean;

import java.io.*;
import java.util.*;
import static io.github.mohammadhb1.mediaclean.AudioEngine.*;

/** Vorbis comments and picture blocks shared by FLAC, Opus and Vorbis. */
final class Vorbis {
    private Vorbis() {}
    static void readTags(Tags tags, byte[] b, int p, boolean framing) throws IOException {
        int vendor=uint(b,p,4,true);
        check(vendor<=b.length-p-4,"Invalid vendor length");
        p+=4+vendor;
        int count=uint(b,p,4,true);
        p+=4;
        check(count<=MAX_ENTRIES,"Excessive Vorbis comments");
        for (int i=0;i<count;i++) {
            int n=uint(b,p,4,true);
            p+=4;
            check(n<=b.length-p, "Truncated Vorbis comment");
            int end=p+n, split=p;
            while (split<end && b[split]!='=') split++;
            check(split>p && split<end && split-p<=255,"Malformed Vorbis comment");
            String key=keyName(new String(b,p,split-p,UTF));
            split++;
            if (key.equals("metadata_block_picture"))
                tags.picture(picture(decode(b,split,end)));
            else if (key.equals("coverart")) {
                byte[] cover=decode(b,split,end);
                tags.picture(new Cover(cover,cover.length>0 && cover[0]==-119 ? "image/png":"image/jpeg",3));
            } else if (!key.equals("coverartmime")) {
                if (end-split<=MAX_TEXT*2) tags.add(key,new String(b,split,end-split,UTF));
                else tags.note("Vorbis:"+key,end-split);
            }
            p=end;
        }
        if (framing) check(p<b.length && (b[p]&1)==1,"Missing Vorbis framing bit");
    }

    static Cover picture(byte[] b) throws IOException {
        int kind=uint(b,0,4,false), mimeSize=uint(b,4,4,false);
        check(kind<=255 && mimeSize<=255 && mimeSize<=b.length-8,"Invalid artwork header");
        String mime=new String(b,8,mimeSize,LATIN);
        int p=8+mimeSize;
        int desc=uint(b,p,4,false);
        check(desc<=b.length-p-24,"Invalid artwork description");
        p+=4+desc;
        int n=uint(b,p+16,4,false);
        check(n==b.length-p-20,"Incomplete artwork");
        Cover cover=new Cover(Arrays.copyOfRange(b,p+20,b.length),mime,kind);
        cover.width=uint(b,p,4,false);
        cover.height=uint(b,p+4,4,false);
        cover.depth=uint(b,p+8,4,false);
        cover.colors=uint(b,p+12,4,false);
        return cover;
    }

    static byte[] header(Cover cover) throws IOException {
        ByteArrayOutputStream bytes=new ByteArrayOutputStream();
        DataOutputStream out=new DataOutputStream(bytes);
        out.writeInt(cover.type);
        out.writeInt(cover.mime.length());
        out.writeBytes(cover.mime);
        out.writeInt(0);
        out.writeInt(cover.width);
        out.writeInt(cover.height);
        out.writeInt(cover.depth);
        out.writeInt(cover.colors);
        out.writeInt(cover.data.length);
        return bytes.toByteArray();
    }

    static byte[] writeTags(Tags tags, boolean includePictures) throws IOException {
        ByteArrayOutputStream bytes=new ByteArrayOutputStream();
        DataOutputStream out=new DataOutputStream(bytes);
        out.writeInt(0); // No vendor text in generated comments.
        out.writeInt(Integer.reverseBytes(tags.text.size()+(includePictures?tags.pictures.size():0)));
        for (Field f : tags.text) {
            String name=f.key.equals("year") ? "DATE" : f.key.equals("url") ? "CONTACT"
                    : f.key.toUpperCase(Locale.ROOT);
            check(name.matches("[ -<>-}]+"),"Invalid Vorbis metadata name");
            byte[] value=(name+"="+f.value).getBytes(UTF);
            out.writeInt(Integer.reverseBytes(value.length));
            out.write(value);
        }
        if (includePictures) {
            for (Cover c : tags.pictures) {
                String prefix="METADATA_BLOCK_PICTURE=";
                byte[] head=header(c);
                int n=head.length+c.data.length;
                int encoded=((n+2)/3)*4;
                check(encoded<=MAX_TAGS-out.size(),"Picture too large for comments");
                out.writeInt(Integer.reverseBytes(prefix.length()+encoded));
                out.writeBytes(prefix);
                encode(out,head,c.data);
            }
        }
        return bytes.toByteArray();
    }

    // java.util.Base64 is unavailable on API levels 24 and 25.
    private static final String B64="ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
    private static byte[] decode(byte[] source, int p, int end) throws IOException {
        byte[] result=new byte[(end-p)*3/4+3];
        int current=0, bits=0, n=0;
        for (;p<end;p++) {
            int value=source[p]&255;
            if (value=='=') break;
            if (value=='\r'||value=='\n'||value==' '||value=='\t') continue;
            int part=B64.indexOf(value);
            check(part>=0,"Invalid base64 artwork");
            current=(current<<6)|part;
            bits+=6;
            if (bits>=8) {
                bits-=8;
                result[n++]=(byte)(current>>bits);
            }
        }
        return Arrays.copyOf(result,n);
    }

    private static void encode(OutputStream out, byte[] header, byte[] data) throws IOException {
        int current=0, bits=0, written=0;
        for (byte[] part : new byte[][]{header,data}) {
            for (byte b : part) {
                current=(current<<8)|(b&255);
                bits+=8;
                while (bits>=6) {
                    bits-=6;
                    out.write(B64.charAt((current>>bits)&63));
                    written++;
                }
            }
        }
        if (bits>0) {
            out.write(B64.charAt((current<<(6-bits))&63));
            written++;
        }
        while ((written++&3)!=0) out.write('=');
    }
}
