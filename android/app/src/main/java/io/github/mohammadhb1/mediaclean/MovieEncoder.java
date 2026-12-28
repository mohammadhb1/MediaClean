package io.github.mohammadhb1.mediaclean;

import android.media.*;
import android.os.Build;
import android.os.SystemClock;
import android.view.Surface;

import java.io.*;
import java.nio.*;
import java.security.MessageDigest;
import static android.media.MediaFormat.*;
import static io.github.mohammadhb1.mediaclean.VisualData.check;

/** Bounded, synchronous AVC export. Keep the original AAC samples and timeline. */
final class MovieEncoder implements AutoCloseable {
    private final MediaExtractor source = new MediaExtractor(), audio = new MediaExtractor();
    private final MovieSurface surface = new MovieSurface();
    private MediaCodec decoder, encoder;
    private MediaMuxer muxer;
    private final MediaCodec.BufferInfo input = new MediaCodec.BufferInfo();
    private final MediaCodec.BufferInfo output = new MediaCodec.BufferInfo();
    private final MediaCodec.BufferInfo sound = new MediaCodec.BufferInfo();
    private final ByteBuffer scratch = ByteBuffer.allocateDirect(1024*1024);
    private final MessageDigest audioHash = MessageDigest.getInstance("SHA-256");
    private MediaFormat audioFormat;
    private int width, height, rotation, vt=-1, at=-1;
    private int decoded, encoded, audioSamples;
    private long videoStart=-1, videoEnd=-1;

    private MovieEncoder() throws Exception {}

    static String convert(File src,File dst,int quality,int maxSide) throws Exception {
        try(MovieEncoder task=new MovieEncoder()) {
            task.prepare(src,dst,quality,maxSide);
            task.run();
            task.muxer.stop();
            task.muxer.release();
            task.muxer=null;
            task.verify(dst);
            return "H.264 · "+task.width+" × "+task.height+" · "+task.encoded+" frames checked"
                    +(task.at<0?"":" · AAC samples identical");
        } catch(MediaCodec.CodecException e) {
            throw new IOException("Device codec error. Try a smaller video size. "+e.getDiagnosticInfo(),e);
        } catch(IllegalArgumentException | IllegalStateException e) {
            throw new IOException("Unsupported video or quality settings on this device",e);
        }
    }

    private static int number(MediaFormat format,String key,int fallback) {
        try { return format.containsKey(key) ? format.getInteger(key) : fallback; }
        catch(ClassCastException e) { return Math.round(format.getFloat(key)); }
    }

    private void prepare(File src,File dst,int quality,int maxSide) throws Exception {
        source.setDataSource(src.getAbsolutePath());
        int video=-1, music=-1;
        for(int i=0;i<source.getTrackCount();i++) {
            MediaFormat f=source.getTrackFormat(i);
            String mime=f.getString(KEY_MIME);
            if(mime!=null && mime.startsWith("video/") && video==-1) video=i;
            else if(MIMETYPE_AUDIO_AAC.equals(mime) && music==-1) music=i;
            else throw new IOException("Choose a video with one picture track and optional AAC audio");
        }
        check(video>=0,"No compatible video track");
        source.selectTrack(video);
        if(music>=0) {
            audio.setDataSource(src.getAbsolutePath());
            audio.selectTrack(music);
            audioFormat=audio.getTrackFormat(music);
        }
        MediaFormat f=source.getTrackFormat(video);
        String mime=f.getString(KEY_MIME);
        rotation=number(f,KEY_ROTATION,0);
        f.setInteger(KEY_ROTATION,0);
        int transfer=number(f,KEY_COLOR_TRANSFER,0);
        check(transfer!=COLOR_TRANSFER_ST2084 && transfer!=COLOR_TRANSFER_HLG,
              "HDR video cannot be safely converted to SDR here");
        int w=f.getInteger(KEY_WIDTH),h=f.getInteger(KEY_HEIGHT);
        check(w>0 && h>0 && w<=8192 && h<=8192, "Unsupported resolution");
        double ratio=maxSide>0?Math.min(1.,(double)maxSide/Math.max(w,h)):1;
        width=(int)(w*ratio)&~1;
        height=(int)(h*ratio)&~1;
        check(width>=16 && height>=16,"Video dimensions too small");
        int fps=Math.max(1,Math.min(120,number(f,KEY_FRAME_RATE,30)));
        int rate=(int)Math.max(96000,Math.min(100000000,
                (double)width*height*fps*(.025 + .22 * quality*quality/10000.)));
        MediaFormat target=MediaFormat.createVideoFormat(MIMETYPE_VIDEO_AVC,width,height);
        target.setInteger(KEY_COLOR_FORMAT,MediaCodecInfo.CodecCapabilities.COLOR_FormatSurface);
        target.setInteger(KEY_BIT_RATE,rate);
        target.setInteger(KEY_FRAME_RATE,fps);
        target.setInteger(KEY_I_FRAME_INTERVAL,2);
        if (Build.VERSION.SDK_INT>=29) f.setInteger(KEY_ALLOW_FRAME_DROP,0);
        encoder=MediaCodec.createEncoderByType(MIMETYPE_VIDEO_AVC);
        encoder.configure(target,null,null,MediaCodec.CONFIGURE_FLAG_ENCODE);
        Surface decoderTarget=surface.open(encoder.createInputSurface(),width,height);
        encoder.start();
        decoder=MediaCodec.createDecoderByType(mime);
        decoder.configure(f,decoderTarget,null,0);
        decoder.start();
        muxer=new MediaMuxer(dst.getAbsolutePath(),MediaMuxer.OutputFormat.MUXER_OUTPUT_MPEG_4);
        muxer.setOrientationHint(rotation);
    }

    private void copyAudio(long through) throws Exception {
        while(at>=0 && audio.getSampleTrackIndex()>=0 && audio.getSampleTime()<=through) {
            check((audio.getSampleFlags() & ~MediaExtractor.SAMPLE_FLAG_SYNC)==0,
                  "Cannot copy protected or partial audio packets");
            scratch.clear();
            int size=audio.readSampleData(scratch,0);
            check(size>0 && size<=scratch.capacity(),"Bad AAC sample");
            scratch.position(0);
            scratch.limit(size);
            audioHash.update(scratch.duplicate());
            sound.set(0,size,audio.getSampleTime(),MediaCodec.BUFFER_FLAG_KEY_FRAME);
            muxer.writeSampleData(at,scratch,sound);
            audioSamples++;
            audio.advance();
        }
    }

    private void run() throws Exception {
        boolean fed=false, finished=false;
        long last=SystemClock.elapsedRealtime();
        while(true) {
            check(SystemClock.elapsedRealtime()-last<20000,"Video encoder stalled");
            int out=encoder.dequeueOutputBuffer(output,finished?10000:0);
            if(out==MediaCodec.INFO_OUTPUT_FORMAT_CHANGED) {
                check(vt<0,"Encoder changed format midstream");
                vt=muxer.addTrack(encoder.getOutputFormat());
                if (audioFormat!=null) at=muxer.addTrack(audioFormat);
                muxer.start();
                last=SystemClock.elapsedRealtime();
                continue;
            }
            if(out>=0) {
                if(output.size>0 && (output.flags&MediaCodec.BUFFER_FLAG_CODEC_CONFIG)==0) {
                    check(vt>=0,"Encoder format absent");
                    copyAudio(output.presentationTimeUs);
                    ByteBuffer packet=encoder.getOutputBuffer(out);
                    check(packet!=null,"Missing output buffer");
                    packet.position(output.offset);
                    packet.limit(output.offset+output.size);
                    muxer.writeSampleData(vt,packet,output);
                    encoded++;
                }
                encoder.releaseOutputBuffer(out,false);
                last=SystemClock.elapsedRealtime();
                if((output.flags&MediaCodec.BUFFER_FLAG_END_OF_STREAM)!=0) break;
                continue;
            }
            if(finished) continue;
            if(!fed) {
                int slot=decoder.dequeueInputBuffer(1000);
                if(slot>=0) {
                    check((source.getSampleFlags() & MediaExtractor.SAMPLE_FLAG_ENCRYPTED)==0
                          || source.getSampleTrackIndex()<0,"Protected movie track");
                    ByteBuffer buf=decoder.getInputBuffer(slot);
                    check(buf!=null,"Missing decoder input");
                    buf.clear();
                    int size=source.readSampleData(buf,0);
                    if(size<0) {
                        decoder.queueInputBuffer(slot,0,0,0,MediaCodec.BUFFER_FLAG_END_OF_STREAM);
                        fed=true;
                    } else {
                        decoder.queueInputBuffer(slot,0,size,source.getSampleTime(),0);
                        source.advance();
                    }
                    last=SystemClock.elapsedRealtime();
                }
            }
            int picture=decoder.dequeueOutputBuffer(input,2000);
            if(picture>=0) {
                boolean render=input.size>0 && (input.flags&MediaCodec.BUFFER_FLAG_CODEC_CONFIG)==0;
                decoder.releaseOutputBuffer(picture,render);
                if(render) {
                    if(decoded==0) videoStart=input.presentationTimeUs;
                    check(input.presentationTimeUs>videoEnd,"Unexpected video timestamps");
                    videoEnd=input.presentationTimeUs;
                    surface.draw(videoEnd);
                    decoded++;
                }
                if((input.flags&MediaCodec.BUFFER_FLAG_END_OF_STREAM)!=0) {
                    encoder.signalEndOfInputStream();
                    finished=true;
                }
                last=SystemClock.elapsedRealtime();
            }
        }
        check(decoded>0 && decoded==encoded,"Encoder dropped video frames");
        copyAudio(Long.MAX_VALUE);
        check(at<0 || audioSamples>0,"No audio packets copied");
    }

    private void verify(File file) throws Exception {
        MediaExtractor verify=new MediaExtractor();
        try {
            verify.setDataSource(file.getAbsolutePath());
            check(verify.getTrackCount()==(at<0?1:2),"Incorrect number of output tracks");
            MediaFormat video=verify.getTrackFormat(vt);
            check(MIMETYPE_VIDEO_AVC.equals(video.getString(KEY_MIME)) && video.getInteger(KEY_WIDTH)==width
                    && video.getInteger(KEY_HEIGHT)==height && number(video,KEY_ROTATION,0)==rotation,
                    "Output video format mismatch");
            verify.selectTrack(vt);
            int samples=0;
            long first=-1,end=-1;
            while(verify.getSampleTrackIndex()>=0) {
                check(verify.getSampleTime()>end,"Out-of-order video samples");
                if(samples==0) first=verify.getSampleTime();
                end=verify.getSampleTime();
                samples++;
                verify.advance();
            }
            check(samples==encoded && Math.abs((end-first)-(videoEnd-videoStart))<50000,
                  "Video duration or frame count mismatch");
            if(at>=0) {
                // A timestamp-based seek may omit the AAC priming packet at a negative timestamp.
                // Reopen the file so every original sample participates in the comparison.
                verify.release();
                verify=new MediaExtractor();
                verify.setDataSource(file.getAbsolutePath());
                verify.selectTrack(at);
                MessageDigest hash=MessageDigest.getInstance("SHA-256");
                int count=0;
                while(verify.getSampleTrackIndex()>=0) {
                    scratch.clear();
                    int size=verify.readSampleData(scratch,0);
                    check(size>0 && size<=scratch.capacity(),"Invalid output AAC sample");
                    scratch.position(0);
                    scratch.limit(size);
                    hash.update(scratch);
                    count++;
                    verify.advance();
                }
                check(count==audioSamples && MessageDigest.isEqual(hash.digest(),audioHash.digest()),
                      "Audio stream mismatch ("+audioSamples+" / "+count+" packets)");
            }
        } finally { verify.release(); }
    }

    @Override public void close() {
        if(decoder!=null) decoder.release();
        if(encoder!=null) encoder.release();
        if(muxer!=null) muxer.release();
        surface.close();
        source.release();
        audio.release();
    }
}
