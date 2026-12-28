package io.github.mohammadhb1.mediaclean;

import java.io.*;
import java.util.*;
import static io.github.mohammadhb1.mediaclean.AudioEngine.*;

final class FlacAudio extends Layout {
    private final byte[] streamInfo;
    private static final int[] CRC = new int[256];

    static {
        for (int i=0;i<256;i++) {
            int value=i<<8;
            for (int bit=0;bit<8;bit++)
                value=((value<<1)^((value&0x8000)!=0?0x8005:0))&65535;
            CRC[i]=value;
        }
    }

    FlacAudio(RandomAccessFile in) throws Exception {
        super("FLAC");
        long p=FrameAudio.prefix(in,this);
        check(match(in,p,"fLaC"),"Missing FLAC header");
        p+=4;
        byte[] info=null;
        int count=0;
        for (;;) {
            check(++count<=MAX_ENTRIES,"Too many FLAC blocks");
            in.seek(p);
            int header=in.readInt(), kind=(header>>24)&127, n=header&0xffffff;
            p+=4;
            check(n<=in.length()-p && kind!=127, "Invalid FLAC block");
            if (info==null) {
                check(kind==0 && n==34,"Missing FLAC STREAMINFO");
                info=bytes(in,p,n);
            } else {
                check(kind!=0,"Duplicate FLAC STREAMINFO");
                if (kind==4 || kind==6) {
                    reserve(n);
                    byte[] data=bytes(in,p,n);
                    if (kind==4) Vorbis.readTags(tags,data,0,false);
                    else tags.picture(Vorbis.picture(data));
                } else if (kind!=1 && kind!=3) {
                    tags.note(kind==5?"FLAC:CUESHEET":"FLAC:block"+kind,n);
                }
            }
            p+=n;
            if (header<0) break;
        }
        streamInfo=info;
        start=p;
        end=in.length();
        in.seek(start);
        check((in.readUnsignedShort()&0xfffe)==0xfff8, "Missing FLAC frames");
        // The CRC of concatenated complete FLAC frames, including each CRC word,
        // is zero. Only peel external tags when the full data does not validate.
        if (!validFrames(in)) {
            long audioEnd=FrameAudio.trailers(in,start,this);
            check(audioEnd<end && audioEnd>start,"FLAC frame checksum mismatch");
            end=audioEnd;
            check(validFrames(in), "FLAC audio checksum mismatch");
        }
    }

    private boolean validFrames(RandomAccessFile in) throws Exception {
        byte[] buf=new byte[65536];
        in.seek(start);
        long remain=end-start;
        int crc=0;
        while (remain>0) {
            cancelPoint();
            int n=(int)Math.min(remain,buf.length);
            in.readFully(buf,0,n);
            for (int i=0;i<n;i++)
                crc=((crc<<8)&65535)^CRC[(crc>>8)^(buf[i]&255)];
            remain-=n;
        }
        return crc==0;
    }

    @Override void write(RandomAccessFile in, DataOutputStream out, Tags fields) throws Exception {
        int left=fields.pictures.size()+(fields.text.isEmpty()?0:1);
        out.writeBytes("fLaC");
        block(out,0,streamInfo,left==0);
        if (!fields.text.isEmpty()) block(out,4,Vorbis.writeTags(fields,false),--left==0);
        for (Cover cover : fields.pictures) {
            byte[] header=Vorbis.header(cover);
            int n=header.length+cover.data.length;
            check(n<=0xffffff,"FLAC picture too large");
            out.writeInt(((--left==0 ? 134 : 6)<<24)|n);
            out.write(header);
            out.write(cover.data);
        }
        writeAudio(in,out);
    }

    private static void block(DataOutputStream out, int kind, byte[] bytes, boolean last)
            throws IOException {
        check(bytes.length<=0xffffff,"FLAC metadata too large");
        out.writeInt(((kind|(last?128:0))<<24)|bytes.length);
        out.write(bytes);
    }
}
