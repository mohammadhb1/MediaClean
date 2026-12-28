package io.github.mohammadhb1.mediaclean;

import java.io.*;
import java.nio.file.*;
import java.util.*;
import java.util.stream.Stream;
import static io.github.mohammadhb1.mediaclean.AudioEngine.*;

/**
 * Standalone JDK tests using synthetic input only. Run the class without
 * arguments for ID3/MP3 checks or pass an FFmpeg executable for codec tests.
 * Compile with the app's Plan, AudioEngine, Id3, Vorbis and *Audio classes.
 */
public final class AudioEngineTest {
    private static final String SIGNATURE="https://example.org/music";

    private static void require(boolean value, String message) {
        if (!value) throw new AssertionError(message);
    }

    private static void makeMp3(Path target) throws Exception {
        Tags tags=new Tags();
        tags.add("title","آهنگ @old_name");
        tags.add("artist","Artist");
        tags.add("lyrics","سلام @old\nhttps://old.example.org\nخط دوم\nآخر");
        tags.add("comment","private");
        tags.add("woar","https://author.example.org");
        byte[] png=Base64.getDecoder().decode(
                "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=");
        tags.picture(new Cover(png,"image/png",3));
        tags.picture(new Cover(png,"image/png",4));
        try (DataOutputStream out=new DataOutputStream(Files.newOutputStream(target))) {
            Id3.write(out,tags);
            out.write(new byte[71000]);
            for(int i=0;i<32;i++) {
                out.writeInt(0xfffb9064);
                out.write(new byte[413]);
            }
        }
    }

    private static byte[] generatedChecks(Path directory) throws Exception {
        Path src=directory.resolve("original.mp3"), clean=directory.resolve("clean.mp3");
        Path copy=directory.resolve("copy.mp3"), stripped=directory.resolve("deep.mp3");
        makeMp3(src);
        byte[] original=Files.readAllBytes(src);
        Plan balanced=new Plan();
        balanced.trimLast=1;
        balanced.signature=SIGNATURE;
        clean(src.toFile(),clean.toFile(),balanced);
        Map<String,String> result=inspect(clean.toFile());
        require("آهنگ".equals(result.get("title")),"Title cleanup");
        require(!result.containsKey("comment"),"Comment removed");
        require(("سلام\nخط دوم\n"+SIGNATURE).equals(result.get("lyrics")),"Lyrics cleanup");
        require(SIGNATURE.equals(result.get("url"))&&SIGNATURE.equals(result.get("woar")),"URL fields");
        require(result.get("cover").startsWith("2 ×") &&
                Arrays.equals(cover(src.toFile()),cover(clean.toFile())),"Preserved covers");

        Plan keep=new Plan();
        keep.mode="keep";
        keep.stripLinks=false;
        clean(src.toFile(),copy.toFile(),keep);
        require(Arrays.equals(original,Files.readAllBytes(copy)),"Keep all");

        Plan deep=new Plan();
        deep.mode="deep";
        deep.signature=SIGNATURE;
        deep.edits.put("artist","should be ignored");
        clean(clean.toFile(),stripped.toFile(),deep);
        require(inspect(stripped.toFile()).isEmpty(),"Unexpected tags");
        require(Files.size(stripped)==32L*413+32L*4,"Expected complete MPEG frames only");
        require(Arrays.equals(original,Files.readAllBytes(src)),"Original input changed");
        System.out.println("PASS MP3 tags, long padding, two covers, lyrics, both URLs, keep and deep");
        return original;
    }

    private static void rejectDamaged(Path directory,byte[] sample) throws Exception {
        Path broken=directory.resolve("broken.mp3"), result=directory.resolve("invalid.mp3");
        Files.write(broken,Arrays.copyOf(sample,sample.length-1));
        try {
            clean(broken.toFile(),result.toFile(),new Plan());
            throw new AssertionError("Accepted truncated MPEG frame");
        } catch(IOException expected) {
            require(!Files.exists(result),"Partial file left behind");
        }
        System.out.println("PASS rejected truncated MP3");
    }

    private static void longMetadata() {
        Plan p=new Plan();
        char[] chars=new char[150000];
        Arrays.fill(chars,'N');
        String artist=new String(chars);
        require(artist.equals(p.value("artist",artist)),"Long non-address changed");
        require("Artist".equals(p.value("artist","Artist name@example.org")),"Email not removed");
        System.out.println("PASS long metadata and email filtering");
    }

    private static void run(String... cmd) throws Exception {
        Process process=new ProcessBuilder(cmd).inheritIO().start();
        require(process.waitFor()==0,"Failed command "+Arrays.toString(cmd));
    }

    private static byte[] decode(String ffmpeg,Path input,Path temp) throws Exception {
        run(ffmpeg,"-nostdin","-v","error","-y","-i",input.toString(),
                "-map","0:a:0","-c:a","pcm_s32le","-f","s32le",temp.toString());
        return Files.readAllBytes(temp);
    }

    private static void codecTest(String ffmpeg, Path dir, String ext, String codec) throws Exception {
        Path input=dir.resolve("audio."+ext), decoded=dir.resolve("data.pcm");
        run(ffmpeg,"-nostdin","-v","error","-f","lavfi","-i",
                "anoisesrc=color=pink:sample_rate=44100:amplitude=0.1:seed=372:duration=2",
                "-ac","2","-c:a",codec,"-metadata","title=Sample","-metadata","comment=private",
                input.toString());
        byte[] original=decode(ffmpeg,input,decoded);
        require(original.length>0,"Empty sample");
        for (String mode: Arrays.asList("balanced","deep","remove","keep")) {
            Path dest=dir.resolve(mode+"-audio."+ext);
            Plan plan=new Plan();
            plan.mode=mode;
            if(mode.equals("balanced")) {
                plan.edits.put("artist","هنرمند");
                plan.edits.put("lyrics","آزمایش");
            }
            if(mode.equals("keep")) plan.stripLinks=false;
            clean(input.toFile(),dest.toFile(),plan);
            Map<String,String> tags=inspect(dest.toFile());
            if(mode.equals("balanced")) require("هنرمند".equals(tags.get("artist")),"Artist missing");
            else if(!mode.equals("keep")) require(tags.isEmpty(),"Unexpected metadata: "+tags);
            require(Arrays.equals(original,decode(ffmpeg,dest,decoded)),mode+" changed decoded samples");
        }
        System.out.println("PASS "+ext+" decoded samples match");
    }

    public static void main(String[] args) throws Exception {
        Path dir=Files.createTempDirectory("mediaclean-audio-");
        try {
            longMetadata();
            rejectDamaged(dir,generatedChecks(dir));
            if(args.length==1) {
                String[] codecs={"mp3:libmp3lame","mp2:mp2","aac:aac","flac:flac","tta:tta",
                        "m4a:aac","wav:pcm_s16le","aiff:pcm_s16be","ogg:libvorbis","opus:libopus"};
                for(String spec:codecs) {
                    String[] fields=spec.split(":");
                    codecTest(args[0],dir,fields[0],fields[1]);
                }
            }
        } finally {
            try(Stream<Path> files=Files.list(dir)) {
                for(Path p:(Iterable<Path>)files::iterator) Files.deleteIfExists(p);
            }
            Files.deleteIfExists(dir);
        }
    }
}
