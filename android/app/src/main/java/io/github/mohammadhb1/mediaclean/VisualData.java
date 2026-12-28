package io.github.mohammadhb1.mediaclean;

import java.io.*;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.*;

import static java.nio.charset.StandardCharsets.*;

/** Shared, bounded operations on local copies. All offsets are checked before use. */
final class VisualData {
    private VisualData() {}

    static String ext(File file) {
        String name = file.getName();
        return name.substring(name.lastIndexOf('.') + 1).toLowerCase(Locale.ROOT);
    }

    static void check(boolean condition, String message) throws IOException {
        if (!condition) throw new IOException(message);
        if (Thread.currentThread().isInterrupted()) throw new InterruptedIOException("Cancelled");
    }

    static byte[] bytes(File src) throws IOException {
        long size = src.length();
        check(size > 0 && size <= Math.min(96L << 20, Runtime.getRuntime().maxMemory() / 4),
              "Image exceeds the safe memory limit on this device");
        byte[] data = new byte[(int) size];
        try (DataInputStream in = new DataInputStream(new BufferedInputStream(new FileInputStream(src)))) {
            in.readFully(data);
        }
        return data;
    }

    static String copy(File src, File dst) throws Exception {
        MessageDigest before = MessageDigest.getInstance("SHA-256");
        MessageDigest after = MessageDigest.getInstance("SHA-256");
        byte[] buf = new byte[65536];
        try (InputStream in = new FileInputStream(src); OutputStream out = new FileOutputStream(dst)) {
            for (int n; (n = in.read(buf)) != -1;) {
                check(n > 0, "Input stalled");
                before.update(buf, 0, n);
                out.write(buf, 0, n);
            }
        }
        try (InputStream in = new FileInputStream(dst)) {
            for (int n; (n = in.read(buf)) != -1;) {
                check(n > 0, "Output stalled");
                after.update(buf, 0, n);
            }
        }
        check(src.length() == dst.length() && MessageDigest.isEqual(before.digest(), after.digest()),
              "Copy verification failed");
        return "Identical copy · SHA-256 checked";
    }

    static boolean same(byte[] b, int at, String text) {
        if (at < 0 || b.length - at < text.length()) return false;
        for (int i = 0; i < text.length(); i++) if ((b[at + i] & 255) != text.charAt(i)) return false;
        return true;
    }

    static int read(byte[] b, int p, int n, boolean little) throws IOException {
        check(p >= 0 && p <= b.length - n, "Truncated data");
        int value = 0;
        for (int j = 0; j < n; j++) value = (value << 8) | (b[p + (little ? n - 1 - j : j)] & 255);
        return value;
    }

    static void put(byte[] b, int p, int n, int v) {
        for (int i = n - 1; i >= 0; i--) {
            b[p + i] = (byte) v;
            v >>>= 8;
        }
    }

    static void note(Map<String,String> map, String key, String value) {
        if (map.size() < 160 && !value.isEmpty()) {
            String s = value.replace('\0', ' ').trim();
            if (!s.isEmpty() && !map.containsKey(key)) map.put(key, s);
        }
    }

    static Map<String,String> tags(Plan plan, Map<String,String> source, Collection<String> allowed)
            throws IOException {
        Map<String,String> result = new LinkedHashMap<>();
        if ("deep".equals(plan.mode) || "remove".equals(plan.mode)) return result;
        for (String k : plan.edits.keySet()) {
            check(allowed.contains(k) || plan.edits.get(k).isEmpty(), "Cannot write this field here: " + k);
        }
        for (String k : allowed) {
            if (!plan.edits.containsKey(k) && !source.containsKey(k)) continue;
            String value = plan.value(k, source.get(k));
            if (value == null || value.isEmpty()) continue;
            check(value.length() <= 16384 && value.indexOf(0) == -1, "Invalid or oversized field: " + k);
            result.put(k, value);
        }
        return result;
    }

    static void verify(Map<String,String> expected, Map<String,String> read,
                       Collection<String> fields) throws IOException {
        for (String key : fields) {
            check(Objects.equals(expected.get(key), read.get(key)), "Tag verification failed: " + key);
        }
    }

    static String text(byte[] b, int start, int length) {
        return new String(b, start, Math.min(length, 16384), StandardCharsets.UTF_8).replace("\0", "").trim();
    }
}
