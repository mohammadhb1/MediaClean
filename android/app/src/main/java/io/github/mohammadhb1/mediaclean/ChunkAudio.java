package io.github.mohammadhb1.mediaclean;

import java.io.*;
import java.util.*;
import static io.github.mohammadhb1.mediaclean.AudioEngine.*;

/** RIFF/WAVE and IFF/AIFF share word-aligned blocks, with opposite byte orders. */
final class ChunkAudio extends Layout {
    private static final String[] INFO = ("INAM IART IPRD IAAR ILWR IMUS IGNR ICRD ITRK IDIS "
            + "ICMT ICOP IPUB ISFT ILYR IURL IBPM IGRP ISBJ ISRC IWRA ILYS").split(" ");
    private static final class Block {
        final String id;
        final long pos, n;
        Block(String id,long pos,long n) { this.id=id; this.pos=pos; this.n=n; }
    }

    private final boolean wave;
    private final List<Block> kept=new ArrayList<>();

    ChunkAudio(RandomAccessFile in, String ext) throws Exception {
        super(new String(bytes(in,8,4),LATIN));
        wave=ext.equals("wav")||ext.equals("wave");
        check(wave ? match(in,0,"RIFF") && type.equals("WAVE") :
                match(in,0,"FORM") && (type.equals("AIFF") || type.equals("AIFC")),
                "Unsupported audio container");
        long length=readSize(in,4)+8;
        check(length<=in.length() && length>=12,"Truncated audio container");
        if (length<in.length()) {
            check(in.length()==length+1 && bytes(in,length,1)[0]==0, "Data outside audio container");
        }
        int count=0;
        boolean format=false;
        for (long p=12;p<length;) {
            check(++count<=MAX_ENTRIES && length-p>=8,"Too many or incomplete chunks");
            String id=new String(bytes(in,p,4),LATIN);
            long n=readSize(in,p+4);
            p+=8;
            check(n<=length-p,"Truncated chunk: "+id);
            if (id.equals(wave?"data":"SSND")) {
                check(start==0 && n>(wave?0:8),"Ambiguous audio data");
                start=p;
                end=p+n;
                kept.add(new Block(id,p,n));
            } else if (id.equals(wave?"fmt ":"COMM")) {
                check(!format && n>=(wave?16:18) && n<=65536,"Missing channel format");
                format=true;
                kept.add(new Block(id,p,n));
            } else if (wave && id.equals("fact") || !wave && id.equals("FVER")) {
                check(n==4, "Invalid "+id+" size");
                kept.add(new Block(id,p,n));
            } else if (id.equalsIgnoreCase("id3 ")) {
                long after=Id3.read(in,p,p+n,this);
                check(after==p+n || p+n-after==1 && bytes(in,after,1)[0]==0,"Invalid ID3 chunk");
            } else if (wave && id.equals("LIST") && n>=4 && match(in,p,"INFO")) {
                parseInfo(in,p+4,p+n);
            } else if (!wave && (id.equals("NAME")||id.equals("AUTH")||id.equals("ANNO")||id.equals("(c) "))) {
                reserve(n);
                String key=id.equals("NAME")?"title":id.equals("AUTH")?"artist":
                        id.equals("ANNO")?"comment":"copyright";
                tags.add(key,new String(bytes(in,p,(int)n),LATIN).trim());
            } else if (!id.equals("JUNK") && !id.equals("PAD ")) tags.note(type+":"+id,n);
            p+=n+(n&1);
        }
        check(format && end>start,"Required audio chunks missing");
    }

    private long readSize(RandomAccessFile in,long position) throws IOException {
        in.seek(position);
        int n=in.readInt();
        return (wave ? Integer.reverseBytes(n) : n)&0xffffffffL;
    }

    private void parseInfo(RandomAccessFile in,long p,long limit) throws IOException {
        reserve(limit-p);
        while (p<limit) {
            check(p+8<=limit,"Invalid WAVE INFO header");
            String id=new String(bytes(in,p,4),LATIN);
            long n=readSize(in,p+4);
            p+=8;
            check(n<=limit-p,"Incomplete WAVE tag");
            byte[] data=bytes(in,p,(int)n);
            int size=data.length;
            while (size>0 && data[size-1]==0) size--;
            String value=new String(data,0,size,UTF);
            if (value.indexOf('\ufffd')>=0) value=new String(data,0,size,LATIN);
            String key=keyFor(INFO,id,"x:"+id.toLowerCase(Locale.ROOT));
            if (!tags.has(key)) tags.add(key,value);
            p+=n+(n&1);
        }
    }

    private void putSize(DataOutputStream out, long value) throws IOException {
        check(value>=0 && value<=0xffffffffL,"File too large for RIFF/IFF");
        out.writeInt(wave ? Integer.reverseBytes((int)value) : (int)value);
    }

    @Override void write(RandomAccessFile in, DataOutputStream out, Tags chosen) throws Exception {
        int idSize=Id3.size(chosen);
        long total=4;
        for (Block block:kept) total+=8+block.n+(block.n&1);
        if (idSize>0) total+=8+idSize+(idSize&1);
        out.writeBytes(wave?"RIFF":"FORM");
        putSize(out,total);
        out.writeBytes(type);
        for (Block block:kept) {
            out.writeBytes(block.id);
            putSize(out,block.n);
            copy(in,out,block.pos,block.n,null);
            if ((block.n&1)!=0) out.writeByte(0);
        }
        if (idSize>0) {
            out.writeBytes("ID3 ");
            putSize(out,idSize);
            Id3.write(out,chosen);
            if ((idSize&1)!=0) out.writeByte(0);
        }
    }
}
