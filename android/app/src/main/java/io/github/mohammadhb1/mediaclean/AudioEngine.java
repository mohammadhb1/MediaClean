package io.github.mohammadhb1.mediaclean;

import java.io.*;
import java.nio.charset.*;
import java.security.MessageDigest;
import java.util.*;

/** Lossless audio editing. Each format locates its own data and metadata boundaries.
 *  An independent pass over the output verifies both fields and compressed audio. */
final class AudioEngine {
    private AudioEngine() {}

    static final Charset LATIN = StandardCharsets.ISO_8859_1, UTF = StandardCharsets.UTF_8;
    static final int MAX_TAGS = 16 << 20, MAX_TEXT = 1 << 20, MAX_ENTRIES = 4096;
    static final String[] NAMES = ("title artist album albumartist lyricist composer genre year "
            + "tracknumber discnumber comment copyright publisher encoder lyrics url bpm grouping "
            + "subtitle isrc woar syncedlyrics").split(" ");

    static final class Field {
        final String key, value;
        String language = "eng", description = "";
        int timeUnit = 2, contentType = 1;
        boolean timed;
        Field(String key, String value) { this.key = key; this.value = value; }
        Field updated(String text) {
            Field copy = new Field(key, text);
            copy.language = language;
            copy.description = description;
            copy.timed = timed;
            copy.timeUnit = timeUnit;
            copy.contentType = contentType;
            return copy;
        }
    }

    static final class Cover {
        final byte[] data;
        final String mime;
        final int type;
        int width, height, depth, colors;
        Cover(byte[] data, String mime, int type) throws IOException {
            check(data.length != 0 && !"-->".equals(mime), "External or empty cover");
            this.data = data;
            this.mime = mime;
            this.type = type;
        }
    }

    static final class Tags {
        final List<Field> text = new ArrayList<>();
        final List<Cover> pictures = new ArrayList<>();
        final LinkedHashMap<String,String> extra = new LinkedHashMap<>();
        int textSize;

        Field add(String key, String value) throws IOException {
            check(key.length() > 0 && key.length() <= 256 && value.length() <= MAX_TEXT,
                    "Invalid metadata size");
            textSize += value.length() + key.length();
            check(textSize < 4 * MAX_TEXT && text.size() < MAX_ENTRIES, "Too many audio tags");
            Field field = new Field(key, value);
            text.add(field);
            return field;
        }

        void picture(Cover picture) throws IOException {
            check(pictures.size() < 128, "Too many pictures");
            pictures.add(picture);
        }

        void note(String key, long bytes) throws IOException {
            check(extra.size() < MAX_ENTRIES, "Too many metadata blocks");
            extra.put(key, bytes + " bytes");
        }

        boolean has(String key) {
            for (Field field : text) if (field.key.equals(key)) return true;
            return false;
        }

        LinkedHashMap<String,String> summary() {
            LinkedHashMap<String,String> result = new LinkedHashMap<>();
            for (Field field : text) {
                String key = field.key;
                if (!result.containsKey(key)) result.put(key, field.value);
            }
            if (!pictures.isEmpty()) result.put("cover", pictures.size() + " × " + pictures.get(0).mime);
            result.putAll(extra);
            return result;
        }

        Tags plan(Plan plan) throws IOException {
            Tags out = new Tags();
            if ("deep".equals(plan.mode)) return out;
            if (plan.keepCover && !"remove".equals(plan.mode)) out.pictures.addAll(pictures);
            LinkedHashSet<String> todo = new LinkedHashSet<>(plan.edits.keySet());
            todo.addAll(Arrays.asList("url", "woar", "lyrics"));
            Set<String> written = new HashSet<>();
            for (Field f : text) {
                String key = f.key;
                todo.remove(key);
                String next = plan.value(key, f.value);
                if (next == null || next.isEmpty()) continue;
                if (written.contains(key) && (plan.edits.containsKey(key)
                        || key.equals("url") && plan.signUrl && !plan.signature.isEmpty()
                        || key.equals("woar") && plan.signAuthor && !plan.signature.isEmpty())) continue;
                out.text.add(f.updated(next));
                written.add(key);
            }
            for (String key : todo) {
                if (key.equals("cover") || extra.containsKey(key)) continue;
                String next = plan.value(key, "");
                if (next != null && !next.isEmpty()) out.add(key, next);
            }
            for (String key : extra.keySet()) {
                if (plan.keep.contains(key) || ("keep".equals(plan.mode) && !plan.edits.containsKey(key))) {
                    throw new IOException("Cannot rewrite a binary tag safely: " + key);
                }
            }
            return out;
        }

        void verify(Tags actual, boolean deep) throws IOException {
            check(!deep || actual.extra.isEmpty(), "Additional metadata found after deep clean");
            check(pictures.size() == actual.pictures.size(), "Cover count changed");
            for (int i = 0; i < pictures.size(); i++) {
                Cover a = pictures.get(i), b = actual.pictures.get(i);
                check(a.type == b.type && Arrays.equals(a.data, b.data), "Cover data changed");
            }
            check(values().equals(actual.values()), "Written audio tags do not match the preview");
        }

        private Map<String,List<String>> values() {
            Map<String,List<String>> result = new HashMap<>();
            for (Field f : text) {
                if (!result.containsKey(f.key)) result.put(f.key, new ArrayList<>());
                result.get(f.key).add(f.value);
            }
            return result;
        }
    }

    abstract static class Layout {
        final Tags tags = new Tags();
        long start, end;
        int metadata;
        String type;
        Layout(String type) { this.type = type; }
        void reserve(long bytes) throws IOException {
            check(bytes >= 0 && bytes <= MAX_TAGS - metadata, "Audio metadata exceeds 16 MiB");
            metadata += (int)bytes;
        }
        abstract void write(RandomAccessFile in, DataOutputStream out, Tags chosen) throws Exception;
        byte[] audioHash(RandomAccessFile in) throws Exception {
            MessageDigest digest=MessageDigest.getInstance("SHA-256");
            copy(in,null,start,end-start,digest);
            return digest.digest();
        }
        void writeAudio(RandomAccessFile in, DataOutputStream out) throws Exception {
            copy(in, out, start, end - start, null);
        }
    }

    static boolean supports(String ext) {
        switch (ext.toLowerCase(Locale.ROOT)) {
            case "ogg": case "oga": case "opus":
            case "mp3": case "mp2": case "aac": case "flac": case "tta":
            case "wav": case "wave": case "aif": case "aiff": case "aifc":
            case "m4a": case "m4b":
                return true;
            default: return false;
        }
    }

    private static Layout read(RandomAccessFile in, File file) throws Exception {
        String name = file.getName();
        String ext = name.substring(name.lastIndexOf('.') + 1).toLowerCase(Locale.ROOT);
        check(supports(ext), "Unsupported audio format");
        Layout layout;
        switch (ext) {
            case "ogg": case "oga": case "opus": layout = new OggAudio(in); break;
            case "mp3": case "mp2": case "aac": case "tta": layout = new FrameAudio(in, ext); break;
            case "flac": layout = new FlacAudio(in); break;
            case "m4a": case "m4b": layout = new Mp4Audio(in); break;
            default: layout = new ChunkAudio(in, ext);
        }
        check(layout.start >= 0 && layout.end <= in.length() && layout.end > layout.start,
                "Missing audio data");
        return layout;
    }

    static LinkedHashMap<String,String> inspect(File src) throws Exception {
        try (RandomAccessFile in = new RandomAccessFile(src,"r")) {
            return read(in,src).tags.summary();
        }
    }

    static byte[] cover(File src) throws Exception {
        try (RandomAccessFile in = new RandomAccessFile(src,"r")) {
            List<Cover> pictures = read(in,src).tags.pictures;
            for (Cover p : pictures) if (p.type == 3) return p.data;
            return pictures.isEmpty() ? null : pictures.get(0).data;
        }
    }

    static String clean(File src, File dst, Plan plan) throws Exception {
        check(!src.getCanonicalFile().equals(dst.getCanonicalFile()), "Output must be a new file");
        boolean exact = "keep".equals(plan.mode) && plan.edits.isEmpty() && plan.keepCover
                && !plan.stripLinks && plan.trimLast == 0 && plan.signature.isEmpty();
        boolean deep = "deep".equals(plan.mode);
        boolean created = false, ok = false;
        try (RandomAccessFile in = new RandomAccessFile(src, "r")) {
            Layout before = read(in,src);
            Tags target = exact ? before.tags : before.tags.plan(plan);
            created = dst.createNewFile();
            check(created || dst.isFile() && dst.length() == 0, "Output already exists");
            try (DataOutputStream out = new DataOutputStream(
                    new BufferedOutputStream(new FileOutputStream(dst), 65536))) {
                if (exact) copy(in, out, 0, in.length(), null);
                else before.write(in, out, target);
            }
            String summary;
            try (RandomAccessFile result = new RandomAccessFile(dst,"r")) {
                Layout after = read(result,src);
                check(after.type.equals(before.type), "Audio type changed");
                if (exact) {
                    check(in.length()==result.length(), "File length changed");
                    MessageDigest hash=MessageDigest.getInstance("SHA-256");
                    copy(in,null,0,in.length(),hash);
                    byte[] original=hash.digest();
                    copy(result,null,0,result.length(),hash);
                    check(Arrays.equals(original,hash.digest()),"File changed");
                } else {
                    check(Arrays.equals(before.audioHash(in),after.audioHash(result)), "Audio data changed");
                }
                target.verify(after.tags, deep);
                summary = after.type + (exact ? " · File identical" : " · Audio identical")
                        + " (SHA-256) · " + after.tags.text.size() + " fields · "
                        + after.tags.pictures.size() + " covers";
            }
            ok = true;
            return summary;
        } finally {
            if (!ok && created) dst.delete();
        }
    }

    static void check(boolean valid, String message) throws IOException {
        if (!valid) throw new IOException(message);
    }

    static void cancelPoint() throws InterruptedIOException {
        if (Thread.currentThread().isInterrupted()) throw new InterruptedIOException("Cancelled");
    }

    static void copy(RandomAccessFile in, OutputStream out, long offset, long length,
                     MessageDigest digest) throws IOException {
        check(offset >= 0 && length >= 0 && length <= in.length() - offset, "Truncated audio");
        in.seek(offset);
        byte[] block = new byte[(int)Math.min(length, 65536)];
        while (length > 0) {
            cancelPoint();
            int n = (int)Math.min(length, block.length);
            in.readFully(block,0,n);
            if (digest != null) digest.update(block,0,n);
            if (out != null) out.write(block,0,n);
            length -= n;
        }
    }

    static byte[] bytes(RandomAccessFile in, long offset, int length) throws IOException {
        check(length >= 0 && length <= MAX_TAGS && offset >= 0 && offset <= in.length() - length,
                "Truncated metadata");
        byte[] data = new byte[length];
        in.seek(offset);
        in.readFully(data);
        return data;
    }

    static boolean match(RandomAccessFile in, long offset, String marker) throws IOException {
        if (offset < 0 || offset > in.length() - marker.length()) return false;
        in.seek(offset);
        for (int i=0; i<marker.length(); i++) if (in.read() != marker.charAt(i)) return false;
        return true;
    }

    static int uint(byte[] bytes, int pos, int count, boolean le) throws IOException {
        check(pos >= 0 && count >= 1 && count <= 4 && pos <= bytes.length - count, "Truncated value");
        long result = 0;
        for (int i=0; i<count; i++)
            result = (result << 8) | (bytes[pos + (le ? count - 1 - i : i)] & 255);
        check(result <= Integer.MAX_VALUE, "Size exceeds supported range");
        return (int)result;
    }

    static String keyFor(String[] ids, String name, String fallback) {
        for (int i=0; i<ids.length; i++) if (ids[i].equals(name)) return NAMES[i];
        return fallback;
    }

    static String idFor(String[] ids, String name, String fallback) {
        for (int i=0; i<ids.length; i++) if (NAMES[i].equals(name)) return ids[i];
        return fallback;
    }

    static String keyName(String s) {
        String key = s.toLowerCase(Locale.ROOT);
        switch (key.replace(" ","").replace("_","").replace("-","")) {
            case "lyrics": case "unsyncedlyrics": case "unsynchronisedlyrics":
            case "unsynchronizedlyrics": return "lyrics";
            case "syncedlyrics": case "synchronizedlyrics": case "synchronisedlyrics": return "syncedlyrics";
            case "albumartist": return "albumartist";
            case "date": return "year";
            case "track": return "tracknumber";
            case "disc": return "discnumber";
            case "contact": return "url";
            default: return key;
        }
    }
}
