package io.github.mohammadhb1.mediaclean;

import java.io.*;
import java.util.*;
import java.security.MessageDigest;
import java.util.zip.CRC32;
import static java.nio.charset.StandardCharsets.*;
import static io.github.mohammadhb1.mediaclean.VisualData.*;

/** Inspect and rewrite metadata while hashing the actual compressed image packets. */
final class ImagePackets {
    private static final String PNG = "\211PNG\r\n\032\n";
    private static final Set<String> RENDER = new HashSet<>(Arrays.asList(
            "IHDR","IDAT","IEND","PLTE","tRNS","gAMA","cHRM","sRGB","acTL","fcTL","fdAT","cICP","mDCv","cLLi"));
    private static final Set<String> WEBP = new HashSet<>(Arrays.asList(
            "VP8X","VP8 ","VP8L","ALPH","ANIM","ANMF"));

    final LinkedHashMap<String,String> tags = new LinkedHashMap<>();
    int orientation = 1;
    String dimensions() { return width + " × " + height; }
    boolean animated;
    private int frames;
    private int width, height;
    private boolean hasExif;
    private final MessageDigest packets = MessageDigest.getInstance("SHA-256");
    private final OutputStream out;
    private final byte[] metadata;
    private final boolean keepColor;

    private ImagePackets(OutputStream out, byte[] metadata, boolean color) throws Exception {
        this.out = out;
        this.metadata = metadata;
        this.keepColor = color;
    }

    static ImagePackets inspect(File src) throws Exception {
        ImagePackets scan = new ImagePackets(null, new byte[0], true);
        scan.walk(src);
        return scan;
    }

    static String clean(File src, File dest, Plan p) throws Exception {
        ImagePackets before = inspect(src);
        boolean thorough = "deep".equals(p.mode) || "remove".equals(p.mode);
        check(!thorough || before.orientation == 1,
              "Rotate the image before removing orientation. No pixels were changed.");
        boolean gif = ext(src).equals("gif");
        Collection<String> allowed = gif ? Collections.singleton("comment") : ImageExif.fields();
        Map<String,String> wanted = tags(p,before.tags,allowed);
        if ("keep".equals(p.mode)) {
            check(p.edits.isEmpty(), "Use balanced mode to edit individual image tags");
            return copy(src,dest);
        }
        for (String key : p.keep) {
            check(!before.tags.containsKey(key) || allowed.contains(key) || key.equals("ICC"),
                  "Cannot preserve this binary block separately: " + key);
        }
        byte[] block = gif ? wanted.getOrDefault("comment","").getBytes(UTF_8)
                           : ImageExif.encode(wanted,before.orientation);
        try (OutputStream output = new BufferedOutputStream(new FileOutputStream(dest))) {
            ImagePackets writer = new ImagePackets(output,block,!thorough);
            writer.walk(src);
        }
        ImagePackets after = inspect(dest);
        check(MessageDigest.isEqual(before.packets.digest(), after.packets.digest())
                        && before.frames == after.frames && before.orientation == after.orientation,
              "Image packet or orientation mismatch");
        verify(wanted,after.tags,allowed);
        if (thorough) check(after.tags.isEmpty(), "Optional image metadata remains");
        return "Image packets identical · SHA-256 checked · " + after.frames + " frame(s)"
                + (after.orientation != 1 ? " · orientation retained" : "")
                + (after.tags.containsKey("ICC") ? " · color profile retained" : "");
    }

    private void walk(File src) throws Exception {
        byte[] b = bytes(src);
        switch (ext(src)) {
            case "jpeg": case "jpg": jpeg(b); break;
            case "png": png(b); break;
            case "gif": gif(b); break;
            case "webp": webp(b); break;
            default: throw new IOException("No lossless cleaner for this format");
        }
        check(frames > 0 && width > 0 && height > 0, "No complete image");
    }

    private void save(byte[] b, int start, int end) throws IOException {
        packets.update(b, start, end - start);
        if (out != null) out.write(b,start,end-start);
    }

    private void exif(byte[] b, int at, int size) throws IOException {
        check(!hasExif,"Multiple EXIF directories");
        hasExif = true;
        orientation = new ImageExif(b,at,size,tags).orientation();
    }

    private void binary(String key, int size) {
        note(tags,key,size + " bytes");
    }

    private void jpeg(byte[] b) throws IOException {
        check(same(b,0,"\377\330"), "Invalid JPEG");
        save(b,0,2);
        if (out != null && metadata.length != 0) {
            DataOutputStream data = new DataOutputStream(out);
            data.writeShort(0xffe1);
            data.writeShort(metadata.length+8);
            data.writeBytes("Exif\0\0");
            data.write(metadata);
        }
        int pos = 2;
        while (pos < b.length) {
            int start = pos;
            check((b[pos++] & 255) == 255, "Invalid JPEG marker");
            while (pos < b.length && b[pos] == -1) pos++;
            check(pos < b.length,"Truncated JPEG marker");
            int marker = b[pos++] & 255;
            if (marker == 0xd9) {
                save(b,start,pos);
                if (pos < b.length) binary("JPEG:Trailer",b.length - pos);
                return;
            }
            int size = read(b,pos,2,false);
            check(size >= 2 && size <= b.length - pos, "Invalid JPEG segment");
            int data = pos+2, len = size-2;
            pos += size;
            boolean image = true;
            if (marker == 0xfe || (marker >= 0xe0 && marker <= 0xef)) {
                image = marker == 0xee && len == 12 && same(b,data,"Adobe");
                if (marker == 0xfe) note(tags,"comment",text(b,data,len));
                else if (marker == 0xe1 && len >= 6 && same(b,data,"Exif\0\0")) exif(b,data,len);
                else if (marker == 0xe1 && same(b,data,"http://ns.adobe.com/")) note(tags,"XMP",text(b,data,len));
                else if (marker == 0xe2 && len >= 12 && same(b,data,"ICC_PROFILE\0")) {
                    binary("ICC",len);
                    if (keepColor && out != null) out.write(b,start,pos-start);
                } else if (!image) {
                    check(marker != 0xe2 || !same(b,data,"MPF\0"), "Multi-picture JPEG requires a separate editor");
                    binary("JPEG:APP" + (marker - 0xe0),len);
                }
            } else if (marker >= 0xc0 && marker <= 0xc2) {
                check(width == 0 && len >= 9 && len == 6 + 3 * (b[data+5] & 255), "Invalid JPEG frame");
                width = read(b,data+3,2,false);
                height = read(b,data+1,2,false);
            } else if (marker == 0xda) {
                check(width > 0 && len >= 6 && len == 4 + 2 * (b[data] & 255), "Invalid JPEG scan");
                frames = 1;
                while (pos < b.length) {
                    if (b[pos] != -1) { pos++; continue; }
                    int next = pos+1;
                    while (next < b.length && b[next] == -1) next++;
                    check(next < b.length,"Truncated JPEG entropy data");
                    int code = b[next] & 255;
                    if (code != 0 && (code < 0xd0 || code > 0xd7)) break;
                    pos = next+1;
                }
            } else check(marker == 0xdb || marker == 0xc4 || marker == 0xdd, "Unsupported JPEG structure");
            if (image) save(b,start,pos);
        }
        throw new IOException("Missing JPEG end marker");
    }

    private void png(byte[] b) throws IOException {
        check(same(b,0,PNG), "Invalid PNG");
        save(b,0,8);
        int pos = 8, seq = 0, expected = 0;
        boolean data = false;
        while (pos <= b.length - 12) {
            int n = read(b,pos,4,false);
            check(n >= 0 && n <= b.length - pos - 12, "Invalid PNG chunk");
            int at = pos+8, end = at+n+4;
            String key = new String(b,pos+4,4,ISO_8859_1);
            CRC32 crc = new CRC32();
            crc.update(b,pos+4,n+4);
            check((int) crc.getValue() == read(b,at+n,4,false),"PNG checksum mismatch");
            check((pos == 8) == key.equals("IHDR"),"Invalid PNG header");
            switch (key) {
                case "IHDR":
                    check(n == 13, "Invalid PNG dimensions");
                    width = read(b,at,4,false);
                    height = read(b,at+4,4,false);
                    break;
                case "acTL":
                    check(!animated && n == 8 && !data && (expected = read(b,at,4,false)) > 0,
                          "Invalid PNG animation");
                    animated = true;
                    break;
                case "fcTL": case "fdAT":
                    check(animated && (key.equals("fcTL") ? n == 26 : n >= 4) && read(b,at,4,false) == seq++,
                          "Broken animation sequence");
                    if (key.equals("fcTL")) frames++;
                    break;
                case "IDAT": data = true; break;
                case "IEND":
                    check(n == 0 && data && frames == expected, "Incomplete PNG");
                    if (!animated) frames = 1;
                    save(b,pos,end);
                    if (end != b.length) binary("PNG:Trailer",b.length-end);
                    return;
                case "eXIf": exif(b,at,n); break;
                case "iCCP":
                    binary("ICC",n);
                    if (keepColor && out != null) out.write(b,pos,end-pos);
                    break;
                case "tEXt": case "iTXt":
                    int k = at;
                    while (k < at+n && k-at < 80 && b[k] != 0) k++;
                    if (k < at+n && b[k] == 0) {
                        String field = new String(b,at,k-at,ISO_8859_1).toLowerCase(Locale.ROOT);
                        String val = key.equals("tEXt") ? new String(b,k+1,Math.min(16384,at+n-k-1),ISO_8859_1)
                                                       : text(b,k+1,at+n-k-1);
                        if (key.equals("iTXt") && at+n-k > 1 && b[k+1] != 0) binary("PNG:"+field,n);
                        else note(tags, ImageExif.fields().contains(field) ? field : "PNG:" + field,val);
                    } else binary("PNG:"+key,n);
                    break;
                default:
                    if (!RENDER.contains(key)) {
                        check((b[pos+4] & 32) != 0, "Unknown critical PNG chunk");
                        binary("PNG:"+key,n);
                    }
            }
            if (RENDER.contains(key)) save(b,pos,end);
            if (pos == 8 && out != null && metadata.length > 0) {
                DataOutputStream d = new DataOutputStream(out);
                d.writeInt(metadata.length);
                d.writeBytes("eXIf");
                d.write(metadata);
                crc.reset();
                crc.update("eXIf".getBytes(US_ASCII));
                crc.update(metadata);
                d.writeInt((int)crc.getValue());
            }
            pos = end;
        }
        throw new IOException("Missing PNG end marker");
    }

    private void webp(byte[] b) throws IOException {
        check(same(b,0,"RIFF") && same(b,8,"WEBP") && read(b,4,4,true) == b.length-8, "Invalid WebP");
        boolean extended = false, alpha = false;
        long body = 4;
        for (int pos = 12; pos < b.length;) {
            int n = read(b,pos+4,4,true);
            check(n >= 0 && n <= b.length-pos-8-(n&1), "Invalid WebP block");
            int at = pos+8, end = at+n+(n&1);
            String k = new String(b,pos,4,ISO_8859_1);
            switch (k) {
                case "VP8X":
                    check(n == 10 && pos == 12, "Invalid WebP extension");
                    extended = true;
                    width = read(b,at+4,3,true)+1;
                    height = read(b,at+7,3,true)+1;
                    alpha = (b[at] & 0x10) != 0;
                    break;
                case "VP8L":
                    check(n >= 5 && (b[at]&255) == 47 && !animated && frames++ == 0,"Invalid lossless WebP");
                    if (!extended) {
                        int v = read(b,at+1,4,true);
                        width = (v & 16383)+1;
                        height = ((v>>>14)&16383)+1;
                        alpha = (v & (1<<28)) != 0;
                    }
                    break;
                case "VP8 ":
                    check(n >= 10 && !animated && frames++ == 0,"Invalid WebP image");
                    if (!extended) {
                        width = read(b,at+6,2,true)&16383;
                        height = read(b,at+8,2,true)&16383;
                    }
                    break;
                case "EXIF": exif(b,at,n); break;
                case "XMP ": note(tags,"XMP",text(b,at,n)); break;
                case "ICCP": binary("ICC",n); break;
                case "ANIM": check(extended && n == 6 && !animated && frames == 0,"Invalid WebP animation");
                    animated = true; break;
                case "ANMF":
                    check(animated && n > 16, "Invalid WebP frame");
                    for (int f = at+16; f < at+n;) {
                        int size = read(b,f+4,4,true);
                        check(size > 0 && size <= at+n-f-8-(size&1)
                            && (same(b,f,"ALPH") || same(b,f,"VP8 ") || same(b,f,"VP8L"))
                            && ((size&1)==0 || b[f+8+size]==0), "Unexpected data in WebP frame");
                        f += size + 8 + (size&1);
                    }
                    frames++;
                    break;
                case "ALPH": alpha = true; break;
                default: binary("WebP:" + k,n);
            }
            if (WEBP.contains(k) && !k.equals("VP8X")) packets.update(b,pos,n+8);
            if (WEBP.contains(k) || k.equals("ICCP") && keepColor) body += end-pos;
            pos = end;
        }
        if (out == null) return;
        if (metadata.length != 0) body += 8 + metadata.length + (metadata.length&1) + (extended ? 0 : 18);
        DataOutputStream d = new DataOutputStream(out);
        d.writeBytes("RIFF");
        d.writeInt(Integer.reverseBytes((int)body));
        d.writeBytes("WEBP");
        boolean color = tags.containsKey("ICC") && keepColor;
        if (extended || metadata.length != 0) {
            d.writeBytes("VP8X");
            d.writeInt(Integer.reverseBytes(10));
            d.write((color?32:0) | (alpha?16:0) | (metadata.length!=0?8:0) | (animated?2:0));
            d.write(new byte[3]);
            for (int v : new int[]{width-1,height-1}) {
                d.write(v); d.write(v>>8); d.write(v>>16);
            }
        }
        for (int pos = 12; pos < b.length;) {
            int n = read(b,pos+4,4,true);
            String k = new String(b,pos,4,ISO_8859_1);
            if (WEBP.contains(k) && !k.equals("VP8X") || color && k.equals("ICCP")) {
                d.write(b,pos,n+8);
                if ((n&1) != 0) d.write(0);
            }
            pos += n+8+(n&1);
        }
        if (metadata.length != 0) {
            d.writeBytes("EXIF");
            d.writeInt(Integer.reverseBytes(metadata.length));
            d.write(metadata);
            if ((metadata.length&1) != 0) d.write(0);
        }
    }

    private int palette(int packed) {
        return (packed & 0x80) != 0 ? 6 << (packed & 7) : 0;
    }

    private void gif(byte[] b) throws IOException {
        check(b.length >= 14 && (same(b,0,"GIF87a") || same(b,0,"GIF89a")), "Invalid GIF");
        width = read(b,6,2,true);
        height = read(b,8,2,true);
        int pos = 13 + palette(b[10]);
        check(pos < b.length,"Truncated GIF palette");
        save(b,0,pos);
        if (out != null && metadata.length > 0) {
            out.write(0x21); out.write(0xfe);
            for (int i = 0; i < metadata.length; i += 255) {
                int n = Math.min(255,metadata.length-i);
                out.write(n);
                out.write(metadata,i,n);
            }
            out.write(0);
        }
        while (pos < b.length) {
            int start = pos, marker = b[pos++] & 255;
            if (marker == 0x3b) {
                save(b,start,pos);
                if (pos < b.length) binary("GIF:Trailer",b.length-pos);
                animated = frames > 1;
                return;
            }
            int label = -1;
            if (marker == 0x2c) {
                check(pos <= b.length - 10,"Incomplete GIF frame");
                pos += 9 + palette(b[pos+8]);
                check(pos < b.length && b[pos] >= 2 && b[pos] <= 8,"Invalid GIF coding");
                pos++;
                frames++;
            } else {
                check(marker == 0x21 && pos < b.length,"Invalid GIF block");
                label = b[pos++] & 255;
                check(label != 1, "GIF plain text rendering requires a separate editor");
            }
            int head = pos;
            ByteArrayOutputStream comment = label == 0xfe ? new ByteArrayOutputStream() : null;
            while (true) {
                check(pos < b.length,"Incomplete GIF sub-block");
                int n = b[pos++] & 255;
                if (n == 0) break;
                check(n <= b.length-pos,"Incomplete GIF sub-block");
                if (comment != null && comment.size() < 65536) comment.write(b,pos,n);
                pos += n;
            }
            if (label == -1 || label == 0xf9 && pos-head == 6 && b[head] == 4
                    || label == 0xff && pos-head == 17 && b[head] == 11 && b[head+12] == 3 && b[head+13] == 1
                    && (same(b,head+1,"NETSCAPE2.0") || same(b,head+1,"ANIMEXTS1.0"))) {
                save(b,start,pos);
            } else if (comment != null) note(tags,"comment",new String(comment.toByteArray(),UTF_8));
            else binary("GIF:Extension"+label,pos-start);
        }
        throw new IOException("Missing GIF terminator");
    }
}
