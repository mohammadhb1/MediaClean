package io.github.mohammadhb1.mediaclean;

import java.io.*;
import java.util.*;
import java.security.MessageDigest;
import static java.nio.charset.StandardCharsets.*;
import static io.github.mohammadhb1.mediaclean.VisualData.*;

/** ISO BMFF editor. Keep all media data offsets stable, even in fast-start files. */
final class MovieBoxes {
    private static final Map<String,String> FIELDS = new LinkedHashMap<>();
    static {
        FIELDS.put("©nam","title");
        FIELDS.put("©ART","artist");
        FIELDS.put("©alb","album");
        FIELDS.put("©gen","genre");
        FIELDS.put("©day","year");
        FIELDS.put("©cmt","comment");
        FIELDS.put("©too","encoder");
        FIELDS.put("©wrt","composer");
        FIELDS.put("cprt","copyright");
        FIELDS.put("desc","description");
        FIELDS.put("©lyr","lyrics");
        FIELDS.put("aART","albumartist");
    }

    private static final Set<String> STRUCTURAL = new HashSet<>(Arrays.asList(
            "vmhd","smhd","elst","stts","ctts","stss","stsc","stsz","stco","co64","sgpd","sbgp",
            "btrt","pasp","avcC","hvcC","esds","colr","fiel","clap","sdtp","cslg","mdcv","clli"));
    private static final Set<String> OPTIONAL = new HashSet<>(Arrays.asList(
            "meta","udta","uuid","free","skip","XMP_","loci","©xyz","name","wide"));
    final LinkedHashMap<String,String> tags = new LinkedHashMap<>();
    private byte[] movie;
    private long position = -1, media = -1, mediaSize;
    private String limit;
    private final List<long[]> gaps = new ArrayList<>();
    private final List<Chunk> chunks = new ArrayList<>();
    private int tracks, videos, count;
    private boolean metadata;

    private static final class Box {
        final int at, start, end;
        final String key;
        Box(byte[] b,int at,int limit) throws IOException {
            this.at = at;
            int n = read(b,at,4,false);
            check(n >= 8 && n <= limit-at,"Invalid MP4 box");
            start = at+8;
            end = at+n;
            key = new String(b,at+4,4,ISO_8859_1);
        }
        int size() { return end-start; }
    }

    private static final class Chunk {
        final long offset;
        final int sizes, constant, count;
        final boolean video;
        Chunk(long offset,int sizes,int constant,int count,boolean video) {
            this.offset=offset; this.sizes=sizes; this.constant=constant; this.count=count; this.video=video;
        }
    }

    static LinkedHashMap<String,String> inspect(File src) throws Exception {
        MovieBoxes scan = new MovieBoxes(src,false);
        if (scan.limit != null) note(scan.tags,"MP4:Inspection",scan.limit);
        return scan.tags;
    }

    private MovieBoxes(File src,boolean deep) throws Exception {
        try (RandomAccessFile f = new RandomAccessFile(src,"r")) {
            long length = f.length();
            for (long pos = 0; pos < length;) {
                check(++count <= 20000 && length-pos >= 8,"Invalid MP4 header");
                f.seek(pos);
                long n = f.readInt() & 0xffffffffL;
                byte[] key = new byte[4];
                f.readFully(key);
                String k = new String(key,ISO_8859_1);
                int header = n == 1 ? 16 : 8;
                if (header == 16) n = f.readLong();
                check(n >= header && n <= length-pos,"Incomplete or open-ended MP4 box");
                if ("moov".equals(k)) {
                    check(position == -1 && header == 8 &&
                          n <= Math.min(32L << 20,Runtime.getRuntime().maxMemory()/8),
                          "Unsupported or oversized movie index");
                    position = pos;
                    movie = new byte[(int)n];
                    f.seek(pos);
                    f.readFully(movie);
                } else if ("mdat".equals(k)) {
                    check(media == -1,"Multiple MP4 media regions require remuxing");
                    media = pos+header;
                    mediaSize = n-header;
                } else if ("ftyp".equals(k)) {
                    check(n <= 256,"Unknown MP4 brands");
                } else if (OPTIONAL.contains(k)) {
                    check(header == 8 && n <= Integer.MAX_VALUE,"Extended metadata requires remuxing");
                    gaps.add(new long[]{pos,n});
                    if (n > header && !zero(f,n-header)) {
                        note(tags,"MP4:"+k,n+" bytes");
                        metadata = true;
                    }
                } else throw new IOException("Unsupported MP4 layout: " + k);
                pos += n;
            }
        }
        check(position >= 0 && media > 0 && mediaSize > 0, "Movie or media data missing");
        walk(8,movie.length,0,deep);
        check(videos > 0,"No ordinary video track");
        if (deep) check(limit == null,"Deep inspection unavailable: " + limit);
    }

    private boolean zero(RandomAccessFile f, long remaining) throws IOException {
        byte[] buf = new byte[8192];
        while (remaining > 0) {
            int n=(int)Math.min(remaining,buf.length);
            f.readFully(buf,0,n);
            for (int j=0;j<n;j++) if (buf[j]!=0) return false;
            remaining-=n;
        }
        return true;
    }

    private void walk(int pos,int end,int level,boolean deep) throws Exception {
        check(level < 12,"Too many nested boxes");
        while (pos < end) {
            check(++count <= 25000,"Too many MP4 boxes");
            Box b = new Box(movie,pos,end);
            int p=b.start;
            if (OPTIONAL.contains(b.key)) {
                if (!b.key.equals("free") || !empty(p,b.end)) {
                    metadata = true;
                    note(tags,"MP4:"+b.key,b.size()+" bytes");
                    metadataFields(b,0);
                }
                System.arraycopy("free".getBytes(US_ASCII),0,movie,pos+4,4);
                Arrays.fill(movie,p,b.end,(byte)0);
            } else switch (b.key) {
                case "trak":
                    check(++tracks <= 32,"Too many MP4 tracks");
                    walk(p,b.end,level+1,deep);
                    break;
                case "mdia": case "minf": case "dinf": case "edts":
                    walk(p,b.end,level+1,deep);
                    break;
                case "stbl":
                    if (deep) chunks(p,b.end);
                    walk(p,b.end,level+1,deep);
                    break;
                case "mvhd": case "tkhd": case "mdhd":
                    int length = b.key.equals("mvhd") ? 100 : b.key.equals("tkhd") ? 84 : 24;
                    check(b.size() >= length && (movie[p] == 0 || movie[p] == 1), "Malformed movie header");
                    check(b.size() == length + 12 * movie[p],"Unexpected movie header extension");
                    scrub(p+4,p+12+8*movie[p],"MP4:Timestamps",false);
                    break;
                case "hdlr":
                    check(b.size() >= 24, "Truncated handler");
                    if (same(movie,p+8,"vide")) videos++;
                    else if (!same(movie,p+8,"soun")) limit="Additional data, subtitle or chapter track";
                    scrub(p+24,b.end,"MP4:Handler",true);
                    break;
                case "dref":
                    check(b.size()==20 && read(movie,p+4,4,false)==1 && read(movie,p+8,4,false)==12
                          && same(movie,p+12,"url ") && read(movie,p+16,4,false)==1,
                          "External media references cannot be verified");
                    break;
                case "stsd":
                    check(b.size() >= 16 && read(movie,p+4,4,false)==1,"Multiple sample descriptions");
                    Box sample = new Box(movie,p+8,b.end);
                    check(sample.end==b.end,"Unexpected sample description");
                    int s = sample.start;
                    if (sample.key.equals("avc1") || sample.key.equals("hvc1") || sample.key.equals("hev1")) {
                        check(sample.size()>=78,"Truncated video description");
                        if (!sample.key.equals("avc1")) limit="Deep inspection currently needs H.264";
                        scrub(s+42,s+74,"MP4:Compressor",true);
                        note(tags,"Video:Codec",sample.key);
                        note(tags,"Video:Size",read(movie,s+24,2,false)+" × "+read(movie,s+26,2,false));
                        walk(s+78,sample.end,level+1,deep);
                    } else if (sample.key.equals("mp4a")) {
                        check(sample.size()>=28 && read(movie,s+8,2,false)==0,"Unsupported audio sample entry");
                        note(tags,"Audio:Codec","AAC");
                        walk(s+28,sample.end,level+1,deep);
                    } else throw new IOException("Unsupported movie sample type: " + sample.key);
                    break;
                case "avcC":
                    if (b.size() < 7 || (movie[p+4]&3)!=3) limit="Unsupported AVC framing";
                    break;
                default:
                    if (!STRUCTURAL.contains(b.key)) {
                        limit = "Unverified MP4 box " + b.key;
                        note(tags,"MP4:Unknown "+b.key,b.size()+" bytes");
                    }
            }
            pos = b.end;
        }
    }

    private boolean empty(int begin,int end) {
        for(int p=begin;p<end;p++) if(movie[p]!=0) return false;
        return true;
    }

    private void scrub(int start,int end,String key,boolean visible) {
        if (empty(start,end)) return;
        metadata = true;
        note(tags,key,visible ? text(movie,start,end-start) : "Creation or modification time");
        Arrays.fill(movie,start,end,(byte)0);
    }

    private void metadataFields(Box parent,int level) {
        int p = parent.start;
        if ("meta".equals(parent.key)) p+=4;
        else if (!"udta".equals(parent.key) && !"ilst".equals(parent.key)) return;
        if (level>4) return;
        try {
            while (p<parent.end && ++count < 25000) {
                Box entry = new Box(movie,p,parent.end);
                if ("ilst".equals(parent.key)) {
                    String k=FIELDS.get(entry.key);
                    if (k==null) note(tags,"MP4:"+entry.key,entry.size()+" bytes");
                    else {
                        Box data=new Box(movie,entry.start,entry.end);
                        if ("data".equals(data.key) && data.size()>=8) {
                            note(tags,k,text(movie,data.start+8,data.size()-8));
                        }
                    }
                } else if (entry.key.equals("©xyz") && entry.size()>4) {
                    note(tags,"GPS:Location",text(movie,entry.start+4,entry.size()-4));
                } else metadataFields(entry,level+1);
                p=entry.end;
            }
        } catch (IOException e) {
            note(tags,"MP4:Opaque",parent.size()+" bytes");
        }
    }

    private int table(Box b,int width) throws IOException {
        check(b!=null && b.size()>=8,"MP4 table missing");
        int cells = read(movie,b.start+4,4,false);
        check(cells > 0 && cells* (long)width == b.size()-8,"Truncated MP4 table");
        return cells;
    }

    private void chunks(int from,int end) throws IOException {
        Map<String,Box> map=new HashMap<>();
        for(int p=from;p<end;) {
            Box b = new Box(movie,p,end);
            check(map.put(b.key,b)==null,"Repeated sample table");
            p = b.end;
        }
        Box desc=map.get("stsd"), lengths=map.get("stsz"), groups=map.get("stsc");
        check(desc!=null && lengths!=null && lengths.size()>=12,"Incomplete MP4 table");
        boolean video=same(movie,desc.start+12,"avc1");
        int fixed=read(movie,lengths.start+4,4,false);
        int count=read(movie,lengths.start+8,4,false);
        check(count>0 && count<=5000000 && fixed>=0 && lengths.size()==12+(fixed>0?0:4*count),
              "Invalid MP4 sample count");
        int groupCount=table(groups,12);
        boolean wide=map.containsKey("co64");
        check(wide != map.containsKey("stco"),"Missing MP4 chunk offsets");
        Box offsets=map.get(wide?"co64":"stco");
        int n=table(offsets,wide?8:4);
        check(n<=120000-chunks.size(),"Too many chunks for deep inspection");
        int group=0,per=0,next=1,index=0;
        for(int i=1;i<=n;i++) {
            if(i==next) {
                int row=groups.start+8+12*group;
                check(read(movie,row,4,false)==i && read(movie,row+8,4,false)==1,"Invalid MP4 chunk group");
                per=read(movie,row+4,4,false);
                next=++group<groupCount?read(movie,row+12,4,false):n+1;
                check(next>i,"Invalid MP4 chunk sequence");
            }
            check(per>0 && per<=count-index,"Invalid MP4 sample range");
            int p=offsets.start+8+(i-1)*(wide?8:4);
            long offset=read(movie,p,4,false)&0xffffffffL;
            if(wide) offset=(offset<<32)|(read(movie,p+4,4,false)&0xffffffffL);
            chunks.add(new Chunk(offset,lengths.start+12+4*index,fixed,per,video));
            index+=per;
        }
        check(index==count && group==groupCount,"Incomplete MP4 chunk coverage");
    }

    private static byte[] atom(String name,byte[]... parts) throws IOException {
        ByteArrayOutputStream buf = new ByteArrayOutputStream();
        DataOutputStream d = new DataOutputStream(buf);
        int size = 8;
        for (byte[] part:parts) size+=part.length;
        d.writeInt(size);
        d.write(name.getBytes(ISO_8859_1));
        for (byte[] part:parts) d.write(part);
        return buf.toByteArray();
    }

    private static byte[] metadata(Map<String,String> wanted) throws IOException {
        if(wanted.isEmpty()) return new byte[0];
        ByteArrayOutputStream list = new ByteArrayOutputStream();
        for(Map.Entry<String,String> entry:FIELDS.entrySet()) {
            String value = wanted.get(entry.getValue());
            if(value==null) continue;
            list.write(atom(entry.getKey(),atom("data",new byte[]{0,0,0,1,0,0,0,0},value.getBytes(UTF_8))));
        }
        byte[] handler = atom("hdlr",new byte[8],"mdirappl".getBytes(US_ASCII),new byte[9]);
        return atom("udta",atom("meta",new byte[4],handler,atom("ilst",list.toByteArray())));
    }

    private static void transfer(InputStream in,OutputStream out,byte[] buf,long count,
                                 MessageDigest digest) throws IOException {
        while(count>0) {
            int n=in.read(buf,0,(int)Math.min(count,buf.length));
            check(n>0,"Truncated movie payload");
            if(out!=null) out.write(buf,0,n);
            if(digest!=null) digest.update(buf,0,n);
            count-=n;
        }
    }

    private static void free(RandomAccessFile f,long at,long size) throws IOException {
        f.seek(at);
        f.writeInt((int)size);
        f.writeBytes("free");
        size-=8;
        byte[] padding = new byte[65536];
        while(size>0) {
            int n=(int)Math.min(size,padding.length);
            f.write(padding,0,n);
            size-=n;
        }
    }

    private static final String X264_ID =
            "\334\105\351\275\346\331\110\267\226\054\330\040\331\043\356\357";

    /** Accept a single x264 version message. Never strip unknown SEI, HDR or captions. */
    private static boolean encoderMessage(byte[] b) {
        if (b.length < 26 || b[0]!=6 || b[1]!=5 || (b[b.length-1]&255)!=128) return false;
        int p=2, length=0;
        while(p<b.length-1 && b[p]==-1) { p++; length+=255; }
        length+=b[p++]&255;
        return length==b.length-p-1 && same(b,p,X264_ID+"x264 - core");
    }

    private boolean scrubbed;

    private void deepMedia(DataInputStream in,OutputStream out,byte[] buf,MessageDigest digest)
            throws IOException {
        Collections.sort(chunks,(a,b)->Long.compare(a.offset,b.offset));
        long position=media;
        byte[] header = new byte[4];
        for(Chunk chunk:chunks) {
            check(position==chunk.offset,"Unreferenced MP4 media data");
            for(int i=0;i<chunk.count;i++) {
                int n=chunk.constant==0 ? read(movie,chunk.sizes+4*i,4,false):chunk.constant;
                check(n>0 && n<=media+mediaSize-position,"Broken sample size");
                position+=n;
                if(!chunk.video) {
                    int first=in.readUnsignedByte();
                    check((first>>5)!=4 && (first>>5)!=5,"Unknown AAC data element");
                    if(out!=null) out.write(first);
                    digest.update((byte)first);
                    transfer(in,out,buf,n-1,digest);
                    continue;
                }
                while(n>0) {
                    check(n>=5,"Truncated AVC frame");
                    in.readFully(header);
                    int size=read(header,0,4,false);
                    check(size>0 && size<=n-4,"Invalid AVC frame length");
                    n-=size+4;
                    if(out!=null) out.write(header);
                    digest.update(header);
                    int first=in.readUnsignedByte();
                    int kind=first&31;
                    check(first<128,"Invalid AVC header");
                    if (kind==6 || kind==12) {
                        check(size<=1048576,"Unverifiable supplemental frame");
                        byte[] unit=new byte[size];
                        unit[0]=(byte)first;
                        in.readFully(unit,1,size-1);
                        if(kind==6) {
                            check(out!=null && encoderMessage(unit),"Supplemental video data requires review");
                            // Replacing a complete encoder message with filler keeps NAL lengths and offsets.
                            unit[0]=12;
                            Arrays.fill(unit,1,size-1,(byte)255);
                            scrubbed = true;
                        } else {
                            check(size>1 && unit[size-1]==(byte)128,"Unexpected AVC filler");
                            for(int p=1;p<size-1;p++) if(unit[p]!=-1)
                                throw new IOException("Unexpected AVC filler");
                        }
                        if(out!=null) out.write(unit);
                        digest.update(unit);
                    } else {
                        check(kind==1||kind==5||kind==7||kind==8||kind==9,"Unexpected AVC packet");
                        if(out!=null) out.write(first);
                        digest.update((byte)first);
                        transfer(in,out,buf,size-1,digest);
                    }
                }
            }
        }
        check(position==media+mediaSize,"MP4 contains unmapped bytes");
    }

    private byte[] stream(File src,File dst,boolean deep) throws Exception {
        byte[] buf = new byte[131072];
        MessageDigest digest=MessageDigest.getInstance("SHA-256");
        try (FileInputStream file = new FileInputStream(src);
             DataInputStream in = new DataInputStream(new BufferedInputStream(file,buf.length));
             OutputStream out = dst==null ? null : new BufferedOutputStream(new FileOutputStream(dst))) {
            if(out==null) file.getChannel().position(media);
            else transfer(in,out,buf,media,null);
            if(deep) deepMedia(in,out,buf,digest);
            else transfer(in,out,buf,mediaSize,digest);
            if(out!=null) transfer(in,out,buf,src.length()-media-mediaSize,null);
        }
        return digest.digest();
    }

    static String clean(File src,File dst,Plan plan) throws Exception {
        if("keep".equals(plan.mode)) {
            check(plan.edits.isEmpty(),"Use balanced mode to edit movie metadata");
            return copy(src,dst);
        }
        boolean deep="deep".equals(plan.mode);
        MovieBoxes before = new MovieBoxes(src,deep);
        Map<String,String> wanted=tags(plan,before.tags,FIELDS.values());
        if (!deep && !"remove".equals(plan.mode)) {
            check(!plan.keepCover || !before.tags.containsKey("MP4:covr"),
                  "Embedded video cover present. Clear cover retention to remove it.");
            for (String key : plan.keep)
                check(!before.tags.containsKey(key) || FIELDS.containsValue(key),
                      "Cannot preserve this movie block separately: " + key);
        }
        byte[] append = metadata(wanted);
        byte[] expected = before.stream(src,dst,deep);
        try (RandomAccessFile f=new RandomAccessFile(dst,"rw")) {
            for(long[] gap:before.gaps) free(f,gap[0],gap[1]);
            if(append.length>0 && before.position+before.movie.length!=f.length()) {
                free(f,before.position,before.movie.length);
                f.seek(f.length());
            } else f.seek(before.position);
            put(before.movie,0,4,before.movie.length+append.length);
            f.write(before.movie);
            f.write(append);
        }
        MovieBoxes after = new MovieBoxes(dst,deep);
        check(after.media==before.media && after.mediaSize==before.mediaSize
                && after.tracks==before.tracks && after.videos==before.videos
                && MessageDigest.isEqual(expected,after.stream(dst,null,deep)), "Movie verification failed");
        verify(wanted,after.tags,FIELDS.values());
        check(!deep || !after.metadata,"Unexpected metadata in movie output");
        String status=before.scrubbed ? "Encoder message removed · coded picture and audio checked"
                                      : "Media packets identical · SHA-256 checked";
        if (!deep) status+=" · container tags only";
        return before.limit == null ? status : status+" · "+before.limit;
    }
}
