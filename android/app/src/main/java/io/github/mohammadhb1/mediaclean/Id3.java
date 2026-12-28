package io.github.mohammadhb1.mediaclean;

import java.io.*;
import java.nio.charset.*;
import java.util.*;
import java.util.regex.*;
import static io.github.mohammadhb1.mediaclean.AudioEngine.*;

/** ID3 reader shared by MPEG, WAV and AIFF. New tags use ID3v2.4. */
final class Id3 {
    private Id3() {}
    private static final String[] IDS = ("TIT2 TPE1 TALB TPE2 TEXT TCOM TCON TDRC TRCK TPOS COMM "
            + "TCOP TPUB TENC USLT WXXX TBPM TIT1 TIT3 TSRC WOAR SYLT").split(" ");
    private static final String[] OLD_IDS = ("TT2 TP1 TAL TP2 TXT TCM TCO TYE TRK TPA COM "
            + "TCR TPB TEN ULT WXX TBP TT1 TT3 TRC WAR SLT").split(" ");
    private static final Charset[] ENCODINGS = { LATIN, StandardCharsets.UTF_16,
            StandardCharsets.UTF_16BE, UTF };
    private static final Pattern STAMP = Pattern.compile("^\\[(\\d{1,10})\\] ?(.*)$");

    static int safeSize(byte[] data, int pos) throws IOException {
        int value = 0;
        for (int i=0; i<4; i++) {
            check(pos + i < data.length && data[pos+i] >= 0, "Invalid ID3 size");
            value = (value << 7) | data[pos+i];
        }
        return value;
    }

    private static void safeSize(DataOutputStream out, int size) throws IOException {
        for (int n=21; n>=0; n-=7) out.writeByte((size >> n) & 127);
    }

    static long read(RandomAccessFile in, long offset, long limit, Layout layout) throws Exception {
        byte[] h = bytes(in,offset,10);
        int v = h[3] & 255, n = safeSize(h,6);
        check(h[0]=='I' && h[1]=='D' && h[2]=='3' && v >= 2 && v <= 4, "Invalid ID3 header");
        long end = offset + 10 + n;
        check(end <= limit, "Incomplete ID3");
        if (v == 4) {
            h[0]='3'; h[1]='D'; h[2]='I';
            if (end+10 <= limit && Arrays.equals(h,bytes(in,end,10))) end += 10;
            else if ((h[5]&16)!=0) {
                check(n >= 10 && Arrays.equals(h,bytes(in,end-10,10)), "Invalid ID3 footer");
                n -= 10;
            }
        }
        layout.reserve(n + 10L);
        byte[] body = bytes(in, offset+10, n);
        if (v < 4 && (h[5]&128)!=0) body = undoEscape(body);
        int p = 0;
        if ((h[5] & 64)!=0) {
            check(v != 2, "Compressed ID3v2.2");
            p = v == 4 ? safeSize(body,0) : uint(body,0,4,false) + 4;
            check(p >= 6 && p <= body.length, "Invalid ID3 extension");
        }
        int head = v == 2 ? 6 : 10, count = 0;
        while (p < body.length && body[p] != 0) {
            check(++count <= MAX_ENTRIES && p <= body.length-head, "Invalid ID3 frame");
            String id = new String(body,p,v==2 ? 3 : 4,LATIN);
            check(id.matches("[A-Z0-9]{3,4}"), "Invalid ID3 identifier");
            int length = v==2 ? uint(body,p+3,3,false) :
                    v==3 ? uint(body,p+4,4,false) : safeSize(body,p+4);
            int flags = v==2 ? 0 : body[p+9]&255;
            p += head;
            check(length <= body.length-p, "Truncated " + id + " frame");
            if (length == 0) continue;
            if (v==2) {
                int index = Arrays.asList(OLD_IDS).indexOf(id);
                if (index >= 0) id = IDS[index];
            }
            if ((flags & (v==4 ? 12 : 192)) != 0) {
                layout.tags.note("ID3:"+id,length);
                p += length;
                continue;
            }
            int skip = (flags & (v==4 ? 64 : 32)) != 0 ? 1 : 0;
            if (v==4 && (flags&1)!=0) skip += 4;
            check(length >= skip, "Invalid ID3 flags");
            byte[] data = Arrays.copyOfRange(body, p + skip, p + length);
            p += length;
            if (v==4 && ((h[5]&128)!=0 || (flags&2)!=0)) data = undoEscape(data);
            if (data.length > 0) decode(layout.tags,id,data);
        }
        for (;p<body.length;p++) check(body[p]==0, "Unknown data in ID3 padding");
        return end;
    }

    private static byte[] undoEscape(byte[] bytes) {
        int n=0;
        for (int i=0; i<bytes.length; i++) {
            bytes[n++] = bytes[i];
            if (bytes[i]==-1 && i+1<bytes.length && bytes[i+1]==0) i++;
        }
        return Arrays.copyOf(bytes,n);
    }

    private static final class Text {
        final byte[] b;
        int p;
        Charset charset;
        Text(byte[] b, boolean encoded) throws IOException {
            this.b=b;
            int charsetIndex=encoded ? b[p++]&255 : 0;
            check(charsetIndex<ENCODINGS.length, "Invalid ID3 string encoding");
            charset=ENCODINGS[charsetIndex];
        }

        String read(Charset encoding, boolean terminated) throws IOException {
            int start=p;
            check(start<=b.length, "Truncated ID3 text");
            boolean wide=encoding!=UTF && encoding!=LATIN;
            if (terminated) {
                while (p<b.length && (b[p]!=0 || wide && (p+1>=b.length || b[p+1]!=0)))
                    p+=wide?2:1;
                check(p<b.length && (!wide || p+1<b.length), "Missing ID3 field separator");
            } else p=b.length;
            int size=p-start;
            if (terminated) p+=wide?2:1;
            check(size<=MAX_TEXT*2 && (!wide || (size&1)==0), "Invalid ID3 text length");
            if (wide && size>=2) {
                if (b[start]==-1 && b[start+1]==-2) charset=StandardCharsets.UTF_16LE;
                if (b[start]==-2 && b[start+1]==-1) charset=StandardCharsets.UTF_16BE;
                encoding=charset;
            }
            String s=new String(b,start,size,encoding);
            int first=s.startsWith("\ufeff")?1:0, last=s.length();
            while (last>first && s.charAt(last-1)==0) last--;
            return s.substring(first,last);
        }
        String part() throws IOException { return read(charset,true); }
        String content() throws IOException { return read(charset,false); }
    }

    private static void decode(Tags tags, String id, byte[] b) throws Exception {
        if (id.equals("TYER")) id="TDRC";
        String key=keyFor(IDS,id,id.toLowerCase(Locale.ROOT));
        if (id.equals("APIC") || id.equals("PIC")) {
            Text t=new Text(b,true);
            String mime;
            if (id.equals("APIC")) mime=t.read(LATIN,true);
            else {
                check(b.length>=5, "Truncated PIC");
                mime=new String(b,1,3,LATIN);
                mime=mime.equals("JPG")?"image/jpeg":mime.equals("PNG")?"image/png":mime;
                t.p=4;
            }
            check(t.p<b.length, "Truncated cover");
            int type=b[t.p++]&255;
            t.part();
            tags.picture(new Cover(Arrays.copyOfRange(b,t.p,b.length),mime,type));
        } else if (id.equals("COMM") || id.equals("USLT") || id.equals("SYLT")) {
            Text t=new Text(b,true);
            boolean timed=id.equals("SYLT");
            t.p=timed ? 6 : 4;
            String description=t.part();
            String value;
            if (timed) {
                StringBuilder result=new StringBuilder();
                while (t.p<b.length) {
                    String part=t.part();
                    check(t.p<=b.length-4, "Invalid lyric timestamp");
                    long time=0;
                    for (int j=0;j<4;j++) time=(time<<8)|(b[t.p++]&255);
                    if (result.length()>0) result.append('\n');
                    result.append('[').append(time).append("] ").append(part.replace('\n',' '));
                    check(result.length()<=MAX_TEXT, "Too many synchronized lyrics");
                }
                value=result.toString();
            } else value=t.content();
            Field f=tags.add(key,value);
            f.language=new String(b,1,3,LATIN);
            f.description=description;
            if (timed) {
                f.timed=true;
                f.timeUnit=b[4]&255;
                f.contentType=b[5]&255;
            }
        } else if (id.equals("WXXX")) {
            Text t=new Text(b,true);
            String description=t.part();
            String url=t.read(LATIN,false);
            tags.add(key,url).description=description;
        } else if (id.startsWith("W")) tags.add(key,new Text(b,false).content());
        else if (id.startsWith("T")) {
            Text t=new Text(b,true);
            if (id.equals("TXXX")) {
                String name=t.part();
                String canon=keyName(name);
                key=canon.equals("lyrics") || canon.equals("syncedlyrics")
                        || canon.startsWith("replaygain_") ? canon : "x:"+name.toLowerCase(Locale.ROOT);
            }
            String value=t.content();
            tags.add(key,value);
        } else tags.note("ID3:"+id,b.length);
    }

    static void legacy(Tags tags, byte[] block) throws Exception {
        int[] indexes={3,33,63,93,97,127};
        String[] keys={"title","artist","album","year","comment"};
        boolean hasTrack=block[125]==0 && block[126]!=0;
        if (hasTrack) indexes[5]=125;
        for(int i=0;i<keys.length;i++){
            String value=new String(block,indexes[i],indexes[i+1]-indexes[i],LATIN).trim();
            if (!value.isEmpty() && !tags.has(keys[i])) tags.add(keys[i],value);
        }
        if (hasTrack && !tags.has("tracknumber")) tags.add("tracknumber",String.valueOf(block[126]&255));
        if (block[127]!=-1 && !tags.has("genre")) tags.add("genre",String.valueOf(block[127]&255));
    }

    static int size(Tags tags) throws Exception {
        int n=0;
        for (Field f : tags.text) n+=10+payload(f).length;
        for (Cover c : tags.pictures) n+=14+c.mime.length()+c.data.length;
        check(n>=0 && n<=MAX_TAGS, "ID3 tag too large");
        return n==0 ? 0 : n+10;
    }

    private static String id(Field f) {
        if (f.key.equals("syncedlyrics") && !f.timed) return "TXXX";
        String fallback=f.key.matches("[tw][a-z0-9]{3}") ? f.key.toUpperCase(Locale.ROOT) : "TXXX";
        return idFor(IDS,f.key,fallback);
    }

    private static byte[] payload(Field f) throws Exception {
        ByteArrayOutputStream buffer=new ByteArrayOutputStream();
        DataOutputStream out=new DataOutputStream(buffer);
        String id=id(f);
        if (id.startsWith("W")) {
            check(LATIN.newEncoder().canEncode(f.value) && !f.value.contains("\0"),
                    "URL contains unsupported characters");
            if (id.equals("WXXX")) {
                out.writeByte(0);
                out.writeByte(0);
            }
            out.writeBytes(f.value);
        } else {
            out.writeByte(3);
            if (id.equals("TXXX")) {
                String name=f.key.startsWith("x:") ? f.key.substring(2) : f.key;
                out.write(name.getBytes(UTF));
                out.writeByte(0);
            } else if (!id.startsWith("T")) {
                out.writeBytes(f.language);
                if (f.timed) {
                    out.writeByte(f.timeUnit);
                    out.writeByte(f.contentType);
                }
                out.write(f.description.getBytes(UTF));
                out.writeByte(0);
            }
            if (f.timed) {
                for (String line : f.value.split("\\r?\\n")) {
                    Matcher m=STAMP.matcher(line);
                    check(m.matches(), "Synchronized lyrics require [time] markers");
                    long milliseconds=Long.parseLong(m.group(1));
                    check(milliseconds<=0xffff_ffffL, "Lyric timestamp out of range");
                    out.write(m.group(2).getBytes(UTF));
                    out.writeByte(0);
                    out.writeInt((int)milliseconds);
                }
            } else out.write(f.value.getBytes(UTF));
        }
        return buffer.toByteArray();
    }

    static void write(DataOutputStream out, Tags tags) throws Exception {
        int n=size(tags);
        if (n==0) return;
        out.writeBytes("ID3");
        out.writeByte(4);
        out.writeShort(0);
        safeSize(out,n-10);
        for (Field f : tags.text) {
            byte[] data=payload(f);
            out.writeBytes(id(f));
            safeSize(out,data.length);
            out.writeShort(0);
            out.write(data);
        }
        for (Cover c : tags.pictures) {
            out.writeBytes("APIC");
            safeSize(out,c.mime.length()+4+c.data.length);
            out.writeShort(0);
            out.writeByte(0);
            out.writeBytes(c.mime);
            out.writeByte(0);
            out.writeByte(c.type);
            out.writeByte(0);
            out.write(c.data);
        }
    }
}
