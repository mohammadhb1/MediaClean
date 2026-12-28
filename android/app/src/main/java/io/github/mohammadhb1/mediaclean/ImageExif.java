package io.github.mohammadhb1.mediaclean;

import java.io.*;
import java.util.*;
import static java.nio.charset.StandardCharsets.*;
import static io.github.mohammadhb1.mediaclean.VisualData.*;

/** Bounded TIFF directories. When cleaning, never copy thumbnail offsets or maker notes. */
final class ImageExif {
    private static final Map<Integer,String> FIELDS = new TreeMap<>();
    static {
        FIELDS.put(0x010e, "description");
        FIELDS.put(0x010f, "make");
        FIELDS.put(0x0110, "model");
        FIELDS.put(0x0131, "software");
        FIELDS.put(0x0132, "date");
        FIELDS.put(0x013b, "artist");
        FIELDS.put(0x8298, "copyright");
        FIELDS.put(0x9c9b, "title");
        FIELDS.put(0x9c9c, "comment");
        FIELDS.put(0x9c9d, "author");
        FIELDS.put(0x9c9e, "keywords");
        FIELDS.put(0x9c9f, "subject");
    }

    static Collection<String> fields() { return FIELDS.values(); }

    private final byte[] data;
    private final int start;
    private final int end;
    private final boolean little;
    private final Map<String,String> tags;
    private int orientation = 1;
    private int directories;

    ImageExif(byte[] data, int offset, int length, Map<String,String> tags) throws IOException {
        this.data = data;
        this.tags = tags;
        end = offset + length;
        start = length >= 6 && same(data, offset, "Exif\0\0") ? offset + 6 : offset;
        little = same(data, start, "II");
        check(end - start >= 8 && (little || same(data, start, "MM")) && get(start + 2, 2) == 42,
              "Unsupported EXIF header");
        directory(get(start + 4, 4), "EXIF");
    }

    int orientation() { return orientation; }

    private int get(int p, int n) throws IOException {
        check(p >= start && p <= end - n, "Invalid EXIF offset");
        return read(data, p, n, little);
    }

    private void directory(int offset, String group) throws IOException {
        check(++directories <= 4 && offset >= 8 && offset <= end - start - 2, "Invalid EXIF directory");
        int pos = start + offset;
        int count = get(pos, 2);
        check(count <= 2048 && count <= (end - pos - 2) / 12, "Truncated EXIF directory");
        boolean root = group.equals("EXIF");
        for (int i = 0; i < count; i++) {
            int p = pos + 2 + i * 12;
            int id = get(p, 2), type = get(p+2, 2), n = get(p+4, 4);
            if (root && (id == 0x8825 || id == 0x8769) && type == 4 && n == 1) {
                directory(get(p + 8, 4), id == 0x8825 ? "GPS" : "Photo");
                continue;
            }
            if (root && id == 0x0112) {
                check(type == 3 && n == 1, "Invalid EXIF orientation");
                orientation = get(p+8, 2);
                check(orientation >= 1 && orientation <= 8, "Invalid EXIF orientation");
                note(tags, "EXIF:Orientation", Integer.toString(orientation));
                continue;
            }
            if (type <= 0 || type > 12 || n <= 0) continue;
            int width = "0112481124848".charAt(type) - '0';
            if (n > (end-start) / width) continue;
            int size = width * n;
            int at = size <= 4 ? p + 8 : start + get(p + 8, 4);
            if (at < start || at > end - size) continue;
            String key = root ? FIELDS.get(id) : null;
            if (key == null) key = String.format(Locale.ROOT, "%s:0x%04X", group, id);
            String value = size + " bytes";
            if (type == 2) value = text(data, at, size);
            else if (root && id >= 0x9c9b && id <= 0x9c9f && size <= 65536)
                value = new String(data, at, size, UTF_16LE).replace("\0","").trim();
            else if (n == 1 && width <= 4) value = Long.toString(get(at,width) & 0xffffffffL);
            else if (group.equals("GPS") && type == 5 && n == 3) {
                key = id == 2 ? "GPS:Latitude" : id == 4 ? "GPS:Longitude" : key;
                double coord = 0;
                for (int j = 0; j < 3; j++) {
                    double d = get(at + j*8 + 4, 4) & 0xffffffffL;
                    if (d != 0) coord += (get(at+j*8,4) & 0xffffffffL) / d / Math.pow(60,j);
                }
                value = Double.toString(coord);
            } else if (id == 0x9286 && type == 7 && size > 8 && same(data,at,"ASCII")) {
                key = "comment";
                value = text(data,at+8,size-8);
            }
            note(tags,key,value);
        }
    }

    static byte[] encode(Map<String,String> tags, int orientation) throws IOException {
        int count = orientation == 1 ? 0 : 1;
        for (String key : FIELDS.values()) if (tags.containsKey(key)) count++;
        if (count == 0) return new byte[0];
        int base = 8 + 2 + count * 12 + 4;
        byte[] prefix = new byte[base];
        prefix[0] = prefix[1] = 'M';
        put(prefix,2,2,42);
        put(prefix,4,4,8);
        put(prefix,8,2,count);
        int pos = 10;
        ByteArrayOutputStream values = new ByteArrayOutputStream();
        Map<Integer,String> ordered = new TreeMap<>(FIELDS);
        if (orientation != 1) ordered.put(0x0112,"");
        for (Map.Entry<Integer,String> entry : ordered.entrySet()) {
            int id = entry.getKey();
            if (id == 0x0112) {
                put(prefix,pos,2,id);
                put(prefix,pos+2,2,3);
                put(prefix,pos+4,4,1);
                put(prefix,pos+8,2,orientation);
            } else {
                String text = tags.get(entry.getValue());
                if (text == null) continue;
                boolean wide = id >= 0x9c9b && id <= 0x9c9f;
                byte[] data = (text + "\0").getBytes(wide ? UTF_16LE : UTF_8);
                put(prefix,pos,2,id);
                put(prefix,pos+2,2,wide ? 1 : 2);
                put(prefix,pos+4,4,data.length);
                if (data.length <= 4) System.arraycopy(data,0,prefix,pos+8,data.length);
                else {
                    put(prefix,pos+8,4,base+values.size());
                    values.write(data);
                    if ((values.size() & 1) != 0) values.write(0);
                }
            }
            pos += 12;
        }
        check(base + values.size() <= 65527, "EXIF exceeds 64 KiB");
        ByteArrayOutputStream result = new ByteArrayOutputStream();
        result.write(prefix);
        values.writeTo(result);
        return result.toByteArray();
    }
}
