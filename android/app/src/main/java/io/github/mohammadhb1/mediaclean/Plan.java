package io.github.mohammadhb1.mediaclean;

import java.util.*;
import java.util.regex.Pattern;

/** A job receives its own immutable-by-convention snapshot of these options. */
final class Plan {
    String mode="balanced", signature="";
    boolean keepCover=true, stripLinks=true, signUrl=true, signAuthor=true, signLyrics=true;
    int trimLast;
    final Map<String,String> edits=new LinkedHashMap<>();
    final Set<String> keep=new LinkedHashSet<>(Arrays.asList("title","artist","album","lyrics","syncedlyrics"));
    private static final Pattern LINK=Pattern.compile(
        "(?iu)(?:(?:https?|tg|ftp)://|www\\.)\\S+|(?<![\\w.+-])[\\w.+-]{1,320}@[\\w.-]{1,253}\\.[a-z]{2,63}|(?<![\\w.])[@＠][\\p{L}\\p{N}_]{2,}|"+
        "(?<![\\w.-])(?:[\\p{L}\\p{N}_-]{1,63}(?:\\.|\\[\\.\\])){1,12}(?:com|net|org|me|ir|io|co|music|info|xyz|app|ru|de|uk|tv|ly|us|pro|site|link|cc|biz|in|online|dev)(?!\\w)(?:/\\S*)?");
    private static final Pattern STAMP=Pattern.compile("^\\s*(?:\\[\\d+(?::\\d+)?(?:[.:]\\d+)?\\]\\s*)+");
    String value(String key,String original) {
        if ("deep".equals(mode) || "remove".equals(mode)) return null;
        if (edits.containsKey(key)) {
            String text=edits.get(key);
            return text==null||text.trim().isEmpty()?null:text;
        }
        if (!signature.isEmpty() && ((signUrl && "url".equals(key)) || (signAuthor && "woar".equals(key)))) return signature;
        if (!"keep".equals(mode) && !keep.contains(key)) return null;
        boolean lyric=key.equals("lyrics")||key.equals("syncedlyrics");
        if (original==null && !(key.equals("lyrics") && signLyrics && !signature.isEmpty())) return null;
        String s=original==null?"":original;
        if (!stripLinks && (!lyric || (trimLast==0 && (signature.isEmpty()||!signLyrics)))) return s;
        if (!lyric) {
            String cleaned=LINK.matcher(s).replaceAll("").trim();
            return cleaned.isEmpty()?null:cleaned;
        }
        List<String> lines=new ArrayList<>();
        for(String line:s.split("\\r?\\n|\\r",-1)) {
            String text=stripLinks?LINK.matcher(line).replaceAll("").trim():line;
            if(!text.isEmpty() && STAMP.matcher(text).replaceFirst("").isEmpty())continue;
            if(!text.isEmpty()||line.trim().isEmpty())lines.add(text);
        }
        int count=trimLast;
        while(!lines.isEmpty()){
            boolean blank=lines.get(lines.size()-1).trim().isEmpty();
            if(!blank && count==0)break;
            if(!blank)count--;
            lines.remove(lines.size()-1);
        }
        if(signLyrics&&!signature.isEmpty()&&key.equals("lyrics")&&!lines.contains(signature))lines.add(signature);
        StringBuilder result=new StringBuilder();
        for(String line:lines){if(result.length()>0)result.append('\n');result.append(line);}
        return result.length()==0?null:result.toString();
    }
}
