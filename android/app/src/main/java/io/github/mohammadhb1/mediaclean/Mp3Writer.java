package io.github.mohammadhb1.mediaclean;

import java.io.*;
import java.nio.*;
import de.sciss.jump3r.mp3.*;
import de.sciss.jump3r.mpg.MPGLib;
import de.sciss.jump3r.mpg.Interface;
import de.sciss.jump3r.mpg.Common;

/** Streaming signed PCM16 input with a seekable file for the final Xing header. */
final class Mp3Writer implements Closeable {
    private final Lame lame=new Lame();
    private final VBRTag tag=new VBRTag();
    private final LameGlobalFlags flags;
    private final int channels;
    private final int[] left=new int[4096],right=new int[4096];
    private final byte[] out=new byte[16384];
    private final RandomAccessFile file;
    private long samples;

    Mp3Writer(File dst,int hz,int channels,String profile) throws IOException {
        if(channels<1||channels>2)throw new IOException("MP3 needs mono or stereo input");
        this.channels=channels;
        GainAnalysis gain=new GainAnalysis();
        BitStream bits=new BitStream();
        Quantize quant=new Quantize();
        QuantizePVT tables=new QuantizePVT();
        Takehiro huffman=new Takehiro();
        Presets presets=new Presets();
        Version version=new Version();
        Reservoir reservoir=new Reservoir();
        ID3Tag id3=new ID3Tag();
        MPGLib mpg=new MPGLib();
        Interface decoder=new Interface();
        Common common=new Common();
        lame.setModules(gain,bits,presets,tables,quant,tag,version,id3,mpg);
        bits.setModules(gain,mpg,version,tag);
        presets.setModules(lame);
        id3.setModules(bits,version);
        quant.setModules(bits,reservoir,tables,huffman);
        tables.setModules(huffman,reservoir,lame.enc.psy);
        reservoir.setModules(bits);
        huffman.setModules(tables);
        tag.setModules(lame,bits,version);
        mpg.setModules(decoder,common);
        decoder.setModules(tag,common);
        flags=lame.lame_init();
        flags.num_channels=channels;
        flags.in_samplerate=hz;
        flags.out_samplerate=hz==48000?48000:44100;
        flags.mode=channels==1?MPEGMode.MONO:MPEGMode.JOINT_STEREO;
        flags.write_id3tag_automatic=false;
        flags.bWriteVbrTag=true;
        flags.quality=2;
        if(profile.equals("v0")||profile.equals("v2")){
            flags.VBR=VbrMode.vbr_default;
            flags.VBR_q=profile.equals("v0")?0:2;
        }else flags.brate=320;
        if(lame.lame_init_params(flags)<0)throw new IOException("MP3 encoder initialization failed");
        file=new RandomAccessFile(dst,"rw");
        file.setLength(0);
    }
    void write(ByteBuffer data) throws IOException {
        data.order(ByteOrder.LITTLE_ENDIAN);
        if(data.remaining()%(channels*2)!=0)throw new IOException("Incomplete PCM frame");
        while(data.hasRemaining()){
            int frames=Math.min(left.length,data.remaining()/(channels*2));
            for(int i=0;i<frames;i++){
                left[i]=data.getShort()<<16;
                right[i]=channels==2?data.getShort()<<16:left[i];
            }
            packet(lame.lame_encode_buffer_int(flags,left,right,frames,out,0,out.length));
            samples+=frames;
        }
    }
    private void packet(int len)throws IOException{
        if(len<0)throw new IOException("MP3 encoder failed ("+len+")");
        file.write(out,0,len);
    }
    public void close()throws IOException {
        try {
            if(samples==0)throw new IOException("No audio samples");
            packet(lame.lame_encode_flush(flags,out,0,out.length));
            int size=tag.getLameTagFrame(flags,out);
            if(size<=0||size>out.length||size>=file.length())throw new IOException("Invalid MP3 seek table");
            file.seek(0);
            file.write(out,0,size);
        }finally{file.close();lame.lame_close(flags);}
    }
}
