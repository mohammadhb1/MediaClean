package io.github.mohammadhb1.mediaclean;

import android.media.*;
import java.nio.*;
import java.io.*;

/** Decode the first audio track without loading the complete recording into RAM. */
final class AudioExport {
    private static final long WAIT=12000;
    static String convert(File input,File output,String profile) throws Exception {
        MediaExtractor source=new MediaExtractor();
        try {
            source.setDataSource(input.getPath());
            for(int i=0;i<source.getTrackCount();i++){
                MediaFormat fmt=source.getTrackFormat(i);
                String mime=fmt.getString(MediaFormat.KEY_MIME);
                if(mime!=null && mime.startsWith("audio/")){
                    source.selectTrack(i);
                    try(Sink sink=new Sink(output,profile)){
                        if(mime.equals("audio/raw")){
                            ByteBuffer data=ByteBuffer.allocateDirect(1024*1024);
                            while(true){
                                check();
                                data.clear();
                                int n=source.readSampleData(data,0);
                                if(n<0)break;
                                data.position(0);data.limit(n);
                                sink.write(fmt,data);
                                if(!source.advance())break;
                            }
                        }else decode(source,mime,fmt,sink);
                        if(sink.samples==0)throw new IOException("Empty audio track");
                        if(fmt.containsKey(MediaFormat.KEY_DURATION)){
                            long duration=fmt.getLong(MediaFormat.KEY_DURATION);
                            if(duration>0 && Math.abs(sink.samples*1000000L/sink.hz-duration)>Math.max(800000L,duration/100))
                                throw new IOException("Duration mismatch");
                        }
                    }
                    verify(output);
                    return "Audio • "+profile.toUpperCase(java.util.Locale.ROOT)+" • "+output.length()+" B";
                }
            }
            throw new IOException("No audio track");
        }finally{source.release();}
    }
    private static void verify(File file)throws Exception{
        MediaExtractor test=new MediaExtractor();
        try{
            test.setDataSource(file.getPath());
            if(test.getTrackCount()!=1||!test.getTrackFormat(0).getString(MediaFormat.KEY_MIME).startsWith("audio/"))
                throw new IOException("Unreadable audio output");
            test.selectTrack(0);
            if(test.getSampleTime()<0)throw new IOException("Empty audio export");
        }finally{test.release();}
    }
    static void check()throws InterruptedIOException{
        if(Thread.currentThread().isInterrupted())throw new InterruptedIOException("Cancelled");
    }
    private static void decode(MediaExtractor source,String mime,MediaFormat fmt,Sink sink)throws Exception {
        MediaCodec decoder=MediaCodec.createDecoderByType(mime);
        try{
            decoder.configure(fmt,null,null,0);
            decoder.start();
            MediaFormat pcm=null;
            MediaCodec.BufferInfo info=new MediaCodec.BufferInfo();
            boolean end=false;
            int stalls=0;
            for(;;){
                check();
                if(++stalls>1200)throw new IOException("Decoder timeout");
                if(!end){
                    int index=decoder.dequeueInputBuffer(WAIT);
                    if(index>=0){
                        ByteBuffer b=decoder.getInputBuffer(index);
                        b.clear();
                        int n=source.readSampleData(b,0);
                        end=n<0;
                        decoder.queueInputBuffer(index,0,Math.max(0,n),end?0:source.getSampleTime(),end?MediaCodec.BUFFER_FLAG_END_OF_STREAM:0);
                        if(!end)source.advance();
                        stalls=0;
                    }
                }
                int index=decoder.dequeueOutputBuffer(info,WAIT);
                if(index==MediaCodec.INFO_OUTPUT_FORMAT_CHANGED)pcm=decoder.getOutputFormat();
                if(index<0)continue;
                stalls=0;
                try{
                    if(info.size>0&&(info.flags&MediaCodec.BUFFER_FLAG_CODEC_CONFIG)==0){
                        ByteBuffer bytes=decoder.getOutputBuffer(index);
                        bytes.position(info.offset);bytes.limit(info.offset+info.size);
                        sink.write(pcm==null?decoder.getOutputFormat():pcm,bytes);
                    }
                }finally{decoder.releaseOutputBuffer(index,false);}
                if((info.flags&MediaCodec.BUFFER_FLAG_END_OF_STREAM)!=0)break;
            }
        }finally{decoder.release();}
    }
    private static final class Sink implements Closeable {
        final File output;
        final String mode;
        Mp3Writer mp3;
        RandomAccessFile wav;
        int hz,channels;
        long samples;
        Sink(File target,String mode){output=target;this.mode=mode;}
        void write(MediaFormat fmt,ByteBuffer data)throws IOException {
            if(fmt.containsKey(MediaFormat.KEY_PCM_ENCODING)&&fmt.getInteger(MediaFormat.KEY_PCM_ENCODING)!=AudioFormat.ENCODING_PCM_16BIT)
                throw new IOException("Requires 16-bit decoder output");
            int rate=fmt.getInteger(MediaFormat.KEY_SAMPLE_RATE),count=fmt.getInteger(MediaFormat.KEY_CHANNEL_COUNT);
            if(hz==0){
                hz=rate;channels=count;
                if(count<1||count>2||hz<=0)throw new IOException("Requires mono or stereo");
                if(mode.equals("wav")){
                    wav=new RandomAccessFile(output,"rw");
                    wav.setLength(44);wav.seek(44);
                }else mp3=new Mp3Writer(output,hz,channels,mode);
            }
            if(hz!=rate||count!=channels||data.remaining()%(channels*2)!=0)throw new IOException("Mixed PCM formats");
            samples+=data.remaining()/(channels*2);
            if(wav==null)mp3.write(data);
            else{
                if(samples*channels*2L>4294967259L)throw new IOException("WAV exceeds 4 GiB");
                while(data.hasRemaining())wav.getChannel().write(data);
            }
        }
        public void close()throws IOException {
            if(mp3!=null)mp3.close();
            if(wav!=null)try{
                int size=(int)(samples*channels*2L);
                ByteBuffer b=ByteBuffer.allocate(44).order(ByteOrder.LITTLE_ENDIAN);
                b.putInt(0x46464952).putInt(size+36).putInt(0x45564157).putInt(0x20746d66);
                b.putInt(16).putShort((short)1).putShort((short)channels).putInt(hz).putInt(hz*channels*2);
                b.putShort((short)(channels*2)).putShort((short)16).putInt(0x61746164).putInt(size);
                wav.seek(0);wav.write(b.array());
            }finally{wav.close();}
        }
    }
}
