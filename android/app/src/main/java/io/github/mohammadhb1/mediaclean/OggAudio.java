package io.github.mohammadhb1.mediaclean;

import java.io.*;
import java.security.MessageDigest;
import java.util.*;
import static io.github.mohammadhb1.mediaclean.AudioEngine.*;

/** Single-stream Vorbis/Opus. Replace only packet 2, retaining every later
 * packet boundary, granule position and CRC-protected page payload. */
final class OggAudio extends Layout {
    private static final int[] TABLE=new int[256];
    static {
        for(int i=0;i<256;i++) {
            int n=i<<24;
            for(int j=0;j<8;j++) n=(n<<1)^(n<0?0x04c11db7:0);
            TABLE[i]=n;
        }
    }

    private static final class Page {
        byte[] header, sizes, payload;
        Page(byte[] header,byte[] sizes,byte[] payload) {
            this.header=header;
            this.sizes=sizes;
            this.payload=payload;
        }
        int crc() {
            Arrays.fill(header,22,26,(byte)0);
            int value=0;
            for(byte[] a:new byte[][]{header,sizes,payload})
                for(byte v:a) value=(value<<8)^TABLE[((value>>>24)^v)&255];
            return value;
        }
        static Page read(RandomAccessFile in) throws Exception {
            cancelPoint();
            byte[] h=new byte[27];
            in.readFully(h);
            check(new String(h,0,4,LATIN).equals("OggS") && h[4]==0, "Invalid Ogg page");
            byte[] sizes=new byte[h[26]&255];
            in.readFully(sizes);
            int n=0;
            for(byte v:sizes)n+=v&255;
            byte[] payload=new byte[n];
            in.readFully(payload);
            Page page=new Page(h,sizes,payload);
            int expected=0;
            for(int i=25;i>=22;i--)expected=(expected<<8)|(h[i]&255);
            check(expected==page.crc(),"Ogg checksum error");
            return page;
        }
        void emit(DataOutputStream out, int seq) throws IOException {
            for(int i=0;i<4;i++)header[18+i]=(byte)(seq>>>(8*i));
            header[26]=(byte)sizes.length;
            int sum=crc();
            for(int i=0;i<4;i++)header[22+i]=(byte)(sum>>>(8*i));
            out.write(header);
            out.write(sizes);
            out.write(payload);
        }
    }

    private final boolean opus;
    private final Page first;
    private Page rest;
    private long following;
    private final byte[] packets;

    OggAudio(RandomAccessFile in) throws Exception {
        super("Ogg");
        in.seek(0);
        first=Page.read(in);
        opus=first.payload.length>=19 && new String(first.payload,0,8,LATIN).equals("OpusHead");
        check(opus || first.payload.length>=30 &&
                new String(first.payload,0,7,LATIN).equals("\001vorbis"), "Expected Vorbis or Opus");
        type=opus?"Opus":"Vorbis";
        check(first.header[5]==2 && first.sizes.length==1 &&
                (first.sizes[0]&255)<255,"Unexpected Ogg header page");
        byte[] serial=Arrays.copyOfRange(first.header,14,18);
        MessageDigest digest=MessageDigest.getInstance("SHA-256");
        digest.update(first.payload);
        ByteArrayOutputStream comment=new ByteArrayOutputStream();
        boolean more=true, continued=false, eos=false;
        int seq=1, count=0;
        end=in.length();
        while (in.getFilePointer()<end) {
            Page page=Page.read(in);
            byte[] h=page.header;
            check(!eos && ((h[5]&1)!=0)==continued && (h[5]&2)==0 &&
                    Arrays.equals(serial,Arrays.copyOfRange(h,14,18)) &&
                    uint(h,18,4,true)==seq++, "Chained or discontinuous Ogg stream");
            eos=(h[5]&4)!=0;
            int offset=0;
            for (int i=0;i<page.sizes.length;i++) {
                int n=page.sizes[i]&255;
                continued=n==255;
                if (more) {
                    reserve(n);
                    comment.write(page.payload,offset,n);
                    if (!continued) {
                        more=false;
                        following=in.getFilePointer();
                        if (i+1<page.sizes.length) {
                            h[5]&=~1;
                            rest=new Page(h,Arrays.copyOfRange(page.sizes,i+1,page.sizes.length),
                                    Arrays.copyOfRange(page.payload,offset+n,page.payload.length));
                        }
                    }
                } else {
                    digest.update((byte)n);
                    digest.update(page.payload,offset,n);
                    if (!continued)count++;
                }
                offset+=n;
            }
        }
        check(eos && !continued && !more && count>(opus?0:1),"Incomplete Ogg file");
        byte[] data=comment.toByteArray();
        String prefix=opus?"OpusTags":"\003vorbis";
        check(data.length>=prefix.length() && new String(data,0,prefix.length(),LATIN).equals(prefix),
                "Missing Ogg comments");
        Vorbis.readTags(tags,data,prefix.length(),!opus);
        packets=digest.digest();
    }

    @Override byte[] audioHash(RandomAccessFile in) { return packets; }

    @Override void write(RandomAccessFile in,DataOutputStream out,Tags chosen) throws Exception {
        first.emit(out,0);
        ByteArrayOutputStream bytes=new ByteArrayOutputStream();
        bytes.write((opus?"OpusTags":"\003vorbis").getBytes(LATIN));
        bytes.write(Vorbis.writeTags(chosen,true));
        if (!opus) bytes.write(1);
        byte[] data=bytes.toByteArray();
        int seq=1, pos=0;
        for (;;) {
            int remaining=data.length-pos;
            int pages=Math.min(255,remaining/255+1);
            int n=Math.min(remaining,pages*255);
            boolean last=n<pages*255;
            byte[] lengths=new byte[pages];
            Arrays.fill(lengths,(byte)255);
            if(last)lengths[pages-1]=(byte)(n%255);
            byte[] h=first.header.clone();
            h[5]=(byte)(pos==0?0:1);
            Arrays.fill(h,6,14,(byte)(last?0:255));
            new Page(h,lengths,Arrays.copyOfRange(data,pos,pos+n)).emit(out,seq++);
            pos+=n;
            if(last)break;
        }
        if(rest!=null)rest.emit(out,seq++);
        in.seek(following);
        while(in.getFilePointer()<end)Page.read(in).emit(out,seq++);
    }
}
