package io.github.mohammadhb1.mediaclean;

import java.io.*;
import java.util.*;
import java.util.zip.CRC32;
import static io.github.mohammadhb1.mediaclean.AudioEngine.*;

/** Check every frame boundary before treating any trailing bytes as metadata. */
final class FrameAudio extends Layout {
    private static final int[] L3 = {0,32,40,48,56,64,80,96,112,128,160,192,224,256,320};
    private static final int[] L2 = {0,32,48,56,64,80,96,112,128,160,192,224,256,320,384};
    private static final int[] LOW = {0,8,16,24,32,40,48,56,64,80,96,112,128,144,160};
    private static final int[] RATES = {44100,48000,32000};

    FrameAudio(RandomAccessFile in, String ext) throws Exception {
        super(ext.toUpperCase(Locale.ROOT));
        long length=in.length();
        start=prefix(in,this);
        if (ext.equals("tta")) end=readTta(in);
        else {
            boolean aac=ext.equals("aac"), layer2=ext.equals("mp2");
            long p=start;
            int count=0, signature=-1;
            byte[] h=new byte[7];
            while (p<=length-7) {
                if ((count&511)==0) cancelPoint();
                in.seek(p);
                in.readFully(h);
                int size=frameSize(h,aac,layer2);
                if (size==0) break;
                check(p+size<=length, "Truncated audio frame");
                int key=((h[1]&254)<<8)|(h[2]&(aac ? 252 : 12));
                check(signature==-1 || signature==key, "Inconsistent audio format");
                signature=key;
                p+=size;
                count++;
            }
            check(count>0, "No complete " + type + " frames");
            end=p;
        }
        long tail=trailers(in,end,this);
        check(skipZeros(in,end,tail)==tail, "Unexpected bytes after audio frames");
        // Some Windows property editors produce this stale descriptor when
        // writing the distinct Artist URL field.
        if (tags.has("woar")) {
            for (Iterator<Field> it=tags.text.iterator();it.hasNext();) {
                Field f=it.next();
                if (f.key.equals("url") && (f.value.equals("hannel") && f.description.equals("Channel")
                        || f.value.equals("Channel") && f.description.isEmpty())) it.remove();
            }
        }
    }

    @Override void write(RandomAccessFile in, DataOutputStream out, Tags chosen) throws Exception {
        Id3.write(out,chosen);
        writeAudio(in,out);
    }

    private static int frameSize(byte[] h, boolean aac, boolean layer2) {
        if (h[0]!=-1 || (h[1]&224)!=224) return 0;
        if (aac) {
            if ((h[1]&246)!=240 || ((h[2]>>2)&15)>=13) return 0;
            int size=((h[3]&3)<<11)|((h[4]&255)<<3)|((h[5]&255)>>5);
            return size>((h[1]&1)!=0?7:9) ? size : 0;
        }
        int version=(h[1]>>3)&3, layer=(h[1]>>1)&3;
        int bitrate=(h[2]&255)>>4, rate=(h[2]>>2)&3;
        if (version==1 || layer!=(layer2?2:1) || rate==3 || bitrate==0 || bitrate==15) return 0;
        int hz=RATES[rate]/(version==3?1:version==2?2:4);
        int kbps=(version==3?(layer2?L2:L3):LOW)[bitrate];
        return (layer==1 && version!=3 ? 72000:144000)*kbps/hz+((h[2]>>1)&1);
    }

    private static long skipZeros(RandomAccessFile in, long pos, long limit) throws IOException {
        if (pos>=limit) return pos;
        in.seek(pos);
        if (in.read()!=0) return pos;
        byte[] buffer=new byte[32768];
        pos++;
        while (pos<limit) {
            cancelPoint();
            int n=(int)Math.min(limit-pos,buffer.length);
            in.readFully(buffer,0,n);
            for (int i=0;i<n;i++) if (buffer[i]!=0) return pos+i;
            pos+=n;
        }
        return pos;
    }

    static long prefix(RandomAccessFile in, Layout layout) throws Exception {
        long p=0, length=in.length();
        for (int i=0;i<64;i++) {
            p=skipZeros(in,p,length);
            if (match(in,p,"ID3")) p=Id3.read(in,p,length,layout);
            else if (match(in,p,"APETAGEX")) {
                byte[] h=bytes(in,p,32);
                int n=uint(h,12,4,true);
                check(n>=32 && p+32+n<=length && match(in,p+n,"APETAGEX"), "Invalid APE header");
                long end=p+n+32;
                check(readApe(in,end,p,layout)==p, "APE header mismatch");
                p=end;
            } else return p;
        }
        throw new IOException("Too many leading tags");
    }

    static long trailers(RandomAccessFile in, long min, Layout layout) throws Exception {
        long p=in.length();
        for (int i=0;i<64;i++) {
            if (p-min>=32 && match(in,p-32,"APETAGEX")) p=readApe(in,p,min,layout);
            else if (p-min>=128 && match(in,p-128,"TAG")) {
                p-=128;
                Id3.legacy(layout.tags,bytes(in,p,128));
                if (p-min>=227 && match(in,p-227,"TAG+")) {
                    layout.tags.note("ID3:TAG+",227);
                    p-=227;
                }
            } else if (p-min>=20 && match(in,p-10,"3DI\u0004")) {
                byte[] footer=bytes(in,p-10,10);
                long head=p-20-Id3.safeSize(footer,6);
                check(head>=min && Id3.read(in,head,p,layout)==p, "Bad appended ID3 tag");
                p=head;
            } else if (p-min>=26 && match(in,p-9,"LYRICS200")) {
                String digits=new String(bytes(in,p-15,6),LATIN);
                check(digits.matches("[0-9]{6}"), "Invalid Lyrics3 tag");
                int size=Integer.parseInt(digits);
                p-=size+15;
                check(p>=min && size>=11 && match(in,p,"LYRICSBEGIN"), "Missing Lyrics3 header");
                layout.reserve(size);
                int at=11;
                byte[] data=bytes(in,p,size);
                while (at<=size-8) {
                    String key=new String(data,at,3,LATIN);
                    int n=Integer.parseInt(new String(data,at+3,5,LATIN));
                    at+=8;
                    check(n>=0 && n<=size-at,"Invalid Lyrics3 field");
                    if (key.equals("LYR")) layout.tags.add("lyrics",new String(data,at,n,LATIN));
                    else layout.tags.note("Lyrics3:"+key,n);
                    at+=n;
                }
            } else if (p-min>=20 && match(in,p-9,"LYRICSEND")) {
                int n=(int)Math.min(p-min,5200);
                String tail=new String(bytes(in,p-n,n),LATIN);
                int at=tail.lastIndexOf("LYRICSBEGIN");
                check(at>=0,"Missing Lyrics3 header");
                layout.tags.add("lyrics",tail.substring(at+11,n-9));
                p-=n-at;
            } else return p;
        }
        throw new IOException("Too many trailing tags");
    }

    private static long readApe(RandomAccessFile in, long end, long min, Layout layout) throws Exception {
        byte[] footer=bytes(in,end-32,32);
        int size=uint(footer,12,4,true), count=uint(footer,16,4,true);
        long start=end-size;
        check(size>=32 && start>=min && count<=MAX_ENTRIES,"Invalid APE tag");
        layout.reserve(size);
        byte[] data=bytes(in,start,size-32);
        int p=0;
        for(int i=0;i<count;i++) {
            int n=uint(data,p,4,true);
            int type=(uint(data,p+4,4,true)>>1)&3;
            p+=8;
            int k=p;
            while (p<data.length && data[p]!=0) p++;
            check(p>k && p-k<=255 && p<data.length && n<data.length-p, "Invalid APE field");
            String key=keyName(new String(data,k,p-k,LATIN));
            p++;
            if(type==0) layout.tags.add(key,new String(data,p,n,UTF));
            else if(type==1 && key.startsWith("cover art")) {
                int a=p;
                while (a<p+n && data[a]!=0) a++;
                check(a+1<p+n,"Invalid APE cover");
                byte[] cover=Arrays.copyOfRange(data,a+1,p+n);
                layout.tags.picture(new Cover(cover,cover[0]==-119?"image/png":"image/jpeg",
                        key.contains("back")?4:3));
            } else layout.tags.note("APE:"+key,n);
            p+=n;
        }
        if (start-min>=32 && match(in,start-32,"APETAGEX")) {
            check(Arrays.equals(bytes(in,start-32,20),Arrays.copyOf(footer,20)),
                    "Inconsistent APE header");
            start-=32;
        }
        return start;
    }

    private long readTta(RandomAccessFile in) throws Exception {
        byte[] h=bytes(in,start,22);
        check(match(in,start,"TTA1") && uint(h,4,2,true)==1 && uint(h,6,2,true)>0,
                "Invalid TTA header");
        int hz=uint(h,10,4,true), samples=uint(h,14,4,true);
        check(hz>0 && samples>0,"Invalid TTA sample count");
        long perFrame=hz*256L/245;
        long count=(samples+perFrame-1)/perFrame;
        check(count<=1_000_000 && start+26+count*9<=in.length(),"Truncated TTA frames");
        byte[] sizes=bytes(in,start+22,(int)count*4);
        checkCrc(in,start,18);
        checkCrc(in,start+22,sizes.length);
        long p=start+26+sizes.length;
        for(int i=0;i<count;i++) {
            int n=uint(sizes,i*4,4,true);
            check(n>4 && p+n<=in.length(),"Truncated TTA frame");
            checkCrc(in,p,n-4);
            p+=n;
        }
        return p;
    }

    private static void checkCrc(RandomAccessFile in, long pos, int n) throws Exception {
        CRC32 crc=new CRC32();
        byte[] b=new byte[Math.min(n,65536)];
        in.seek(pos);
        while (n>0) {
            cancelPoint();
            int k=Math.min(n,b.length);
            in.readFully(b,0,k);
            crc.update(b,0,k);
            n-=k;
        }
        check(crc.getValue()==(Integer.reverseBytes(in.readInt())&0xffffffffL),"TTA CRC mismatch");
    }
}
