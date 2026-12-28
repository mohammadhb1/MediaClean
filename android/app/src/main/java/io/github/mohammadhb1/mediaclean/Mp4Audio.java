package io.github.mohammadhb1.mediaclean;

import java.io.*;
import java.util.*;
import static io.github.mohammadhb1.mediaclean.AudioEngine.*;

/** Unfragmented MP4 audio. Keep absolute media offsets unchanged, even for
 * fast-start files. Retired metadata boxes are zeroed, never just unlinked. */
final class Mp4Audio extends Layout {
    private static final String[] IDS = ("©nam ©ART ©alb aART lyrw ©wrt ©gen ©day trkn disk ©cmt cprt "
            + "publ ©too ©lyr purl tmpo ©grp desc isrc woar slyr").split(" ");
    private static final Set<String> CONTAINERS=new HashSet<>(Arrays.asList(
            "moov","trak","mdia","minf","stbl","edts","dinf"));
    private static final Set<String> OPTIONAL=new HashSet<>(Arrays.asList(
            "uuid","meta","udta","free","skip","wide","XMP_","ID32","cprt","name"));
    private final List<Box> top=new ArrayList<>();
    private Box movie;
    private int boxCount, audioTracks, otherTracks;

    private static final class Box {
        String id;
        long pos, body, end;
        List<Box> children;
        byte[] replacement;
        boolean drop;
        long size() {
            if (drop) return 0;
            if (replacement!=null) return 8L+replacement.length;
            if (children==null) return end-pos;
            long value=8;
            for (Box child:children) value+=child.size();
            return value;
        }
    }

    private Box box(RandomAccessFile in, long pos, long limit) throws IOException {
        check(++boxCount<=65536 && limit-pos>=8,"Unexpected MP4 box header");
        Box b=new Box();
        b.pos=pos;
        in.seek(pos);
        long length=in.readInt()&0xffffffffL;
        b.id=new String(bytes(in,pos+4,4),LATIN);
        b.body=pos+8;
        if (length==1) {
            length=in.readLong();
            b.body+=8;
        } else if (length==0) length=limit-pos;
        check(length>=b.body-pos && length<=limit-pos, "Invalid MP4 box length");
        b.end=pos+length;
        return b;
    }

    Mp4Audio(RandomAccessFile in) throws Exception {
        super("M4A");
        long length=in.length();
        for (long p=0;p<length;) {
            Box b=box(in,p,length);
            top.add(b);
            switch (b.id) {
                case "moov":
                    check(movie==null,"Multiple movie headers");
                    movie=b;
                    walk(in,b,0);
                    break;
                case "mdat":
                    check(start==0,"Multiple media sections");
                    start=b.body;
                    end=b.end;
                    break;
                case "ftyp": break;
                default:
                    check(OPTIONAL.contains(b.id), "Unsupported top-level MP4 box: "+b.id);
                    inspectOptional(in,b);
            }
            p=b.end;
        }
        check(movie!=null && start>0 && audioTracks>0,"Missing MP4 audio");
    }

    private void walk(RandomAccessFile in, Box parent, int depth) throws Exception {
        check(depth<10, "MP4 nesting too deep");
        parent.children=new ArrayList<>();
        for (long pos=parent.body;pos<parent.end;) {
            Box b=box(in,pos,parent.end);
            parent.children.add(b);
            pos=b.end;
            if (CONTAINERS.contains(b.id)) walk(in,b,depth+1);
            else if (OPTIONAL.contains(b.id)) inspectOptional(in,b);
            else if (b.id.equals("mvex") || b.id.equals("moof"))
                throw new IOException("Fragmented audio is not supported");
            else if (b.id.equals("mvhd") || b.id.equals("tkhd") || b.id.equals("mdhd")) {
                check(b.end-b.body<=4096,"Invalid movie header");
                b.replacement=bytes(in,b.body,(int)(b.end-b.body));
                check(b.replacement.length>=12, "Truncated time fields");
                int stop=b.replacement[0]==1?20:12;
                check(b.replacement.length>=stop,"Missing extended time fields");
                Arrays.fill(b.replacement,4,stop,(byte)0);
            } else if (b.id.equals("hdlr") && parent.id.equals("mdia")) {
                check(b.end-b.body>=24 && b.end-b.body<=65536,"Invalid stream handler");
                if (match(in,b.body+8,"soun")) audioTracks++;
                else otherTracks++;
                b.replacement=bytes(in,b.body,24);
                b.replacement=Arrays.copyOf(b.replacement,25);
            } else if (b.id.equals("stsd")) {
                check(b.end-b.body>=16 && !match(in,b.body+12,"enca"),"Protected MP4 audio");
            }
        }
    }

    private void inspectOptional(RandomAccessFile in, Box b) throws Exception {
        b.drop=true;
        if (b.id.equals("meta")) metadata(in,b);
        else if (b.id.equals("udta")) {
            for (long p=b.body;p<b.end;) {
                if (b.end-p==4 && uint(bytes(in,p,4),0,4,false)==0) break;
                Box child=box(in,p,b.end);
                if (child.id.equals("meta")) metadata(in,child);
                else tags.note("MP4:"+child.id,child.end-child.body);
                p=child.end;
            }
        } else if (!b.id.equals("skip") && !b.id.equals("wide") && !b.id.equals("free")) {
            tags.note("MP4:"+b.id,b.end-b.body);
        }
    }

    private void metadata(RandomAccessFile in, Box meta) throws Exception {
        for (long p=meta.body+4;p<meta.end;) {
            Box b=box(in,p,meta.end);
            if (b.id.equals("ilst")) {
                for (long at=b.body;at<b.end;) {
                    Box item=box(in,at,b.end);
                    readItem(in,item);
                    at=item.end;
                }
            } else if (!b.id.equals("hdlr") && !b.id.equals("free"))
                tags.note("MP4:"+b.id,b.end-b.body);
            p=b.end;
        }
    }

    private void readItem(RandomAccessFile in, Box item) throws Exception {
        String key=keyFor(IDS,item.id,"x:"+item.id.toLowerCase(Locale.ROOT));
        for (long p=item.body;p<item.end;) {
            Box b=box(in,p,item.end);
            p=b.end;
            if (b.id.equals("name") && b.end-b.body>4 && b.end-b.body<=260) {
                String name=new String(bytes(in,b.body+4,(int)(b.end-b.body-4)),UTF);
                key=name.startsWith("x:")?name:keyName(name);
                continue;
            }
            if (!b.id.equals("data")) continue;
            long size=b.end-b.body-8;
            reserve(size);
            in.seek(b.body);
            int kind=in.readInt()&0xffffff;
            byte[] data=bytes(in,b.body+8,(int)size);
            switch (item.id) {
                case "covr":
                    tags.picture(new Cover(data,kind==14?"image/png":"image/jpeg",3));
                    break;
                case "trkn": case "disk":
                    int index=uint(data,2,2,false), total=uint(data,4,2,false);
                    tags.add(key,index+(total==0?"":"/"+total));
                    break;
                case "tmpo":
                    tags.add(key,Integer.toString(uint(data,0,data.length,false)));
                    break;
                default:
                    if (kind==1 || kind==2) tags.add(key,new String(data,
                            kind==1?UTF:java.nio.charset.StandardCharsets.UTF_16BE));
                    else if ((kind==21 || kind==22) && data.length>0 && data.length<=4)
                        tags.add(key,Integer.toString(uint(data,0,data.length,false)));
                    else tags.note("MP4:"+item.id,size);
            }
        }
    }

    private static void header(DataOutputStream out, String id, long n) throws IOException {
        check(n>=8 && n<=0xffffffffL && id.length()==4,"Invalid rewritten MP4 box");
        out.writeInt((int)n);
        out.writeBytes(id);
    }

    private static void item(DataOutputStream out, String id, int kind, byte[] payload) throws IOException {
        header(out,id,payload.length+12L);
        out.writeInt(kind);
        out.write(payload);
    }

    private static int number(String value) throws IOException {
        check(value.matches("[0-9]{1,5}"),"Expected a numeric MP4 tag");
        int n=Integer.parseInt(value);
        check(n<=65535, "MP4 number out of range");
        return n;
    }

    private static byte[] buildMetadata(Tags fields) throws Exception {
        if (fields.text.isEmpty() && fields.pictures.isEmpty()) return new byte[0];
        ByteArrayOutputStream items=new ByteArrayOutputStream();
        DataOutputStream out=new DataOutputStream(items);
        for (Field f : fields.text) {
            String id=idFor(IDS,f.key,"----");
            byte[] payload=f.value.getBytes(UTF);
            int kind=1;
            if (id.equals("trkn") || id.equals("disk")) {
                String[] parts=f.value.split("/",-1);
                check(parts.length<=2,"Expected track or disc number");
                int index=number(parts[0]), total=parts.length<2?0:number(parts[1]);
                payload=new byte[id.equals("trkn") ? 8 : 6];
                payload[2]=(byte)(index>>8);
                payload[3]=(byte)index;
                payload[4]=(byte)(total>>8);
                payload[5]=(byte)total;
                kind=0;
            } else if (id.equals("tmpo")) {
                int n=number(f.value);
                payload=new byte[]{(byte)(n>>8),(byte)n};
                kind=21;
            }
            byte[] name=f.key.getBytes(UTF), mean="com.apple.iTunes".getBytes(UTF);
            boolean custom=id.equals("----");
            header(out,id,24L+payload.length+(custom?24+name.length+mean.length:0));
            if (custom) {
                item(out,"mean",0,mean);
                item(out,"name",0,name);
            }
            header(out,"data",16L+payload.length);
            out.writeInt(kind);
            out.writeInt(0);
            out.write(payload);
        }
        if (!fields.pictures.isEmpty()) {
            int length=8;
            for (Cover cover : fields.pictures) length+=16+cover.data.length;
            header(out,"covr",length);
            for (Cover cover : fields.pictures) {
                header(out,"data",16L+cover.data.length);
                out.writeInt(cover.mime.equals("image/png")?14:13);
                out.writeInt(0);
                out.write(cover.data);
            }
        }
        ByteArrayOutputStream meta=new ByteArrayOutputStream();
        out=new DataOutputStream(meta);
        long n=items.size()+8L;
        header(out,"udta",n+53);
        header(out,"meta",n+45);
        out.writeInt(0);
        header(out,"hdlr",33);
        out.writeLong(0);
        out.writeBytes("mdirappl");
        out.writeLong(0);
        out.writeByte(0);
        header(out,"ilst",n);
        items.writeTo(out);
        return meta.toByteArray();
    }

    private void emit(RandomAccessFile in, DataOutputStream out, Box box) throws Exception {
        if (box.drop) return;
        if (box.children!=null) {
            header(out,box.id,box.size());
            for (Box child:box.children) emit(in,out,child);
        } else if (box.replacement!=null) {
            header(out,box.id,box.size());
            out.write(box.replacement);
        } else copy(in,out,box.pos,box.end-box.pos,null);
    }

    private static void clear(DataOutputStream out,long size) throws Exception {
        if (size>0xffffffffL) throw new IOException("Large free MP4 section");
        header(out,"free",size);
        byte[] zeros=new byte[32768];
        long n=size-8;
        while (n>0) {
            cancelPoint();
            int chunk=(int)Math.min(n,zeros.length);
            out.write(zeros,0,chunk);
            n-=chunk;
        }
    }

    @Override void write(RandomAccessFile in, DataOutputStream out, Tags fields) throws Exception {
        check(otherTracks==0,"Additional MP4 tracks require remuxing");
        for (Box b:top) {
            if (b.id.equals("mdat")) {
                in.seek(b.pos);
                if (in.readInt()==0) {
                    header(out,b.id,b.end-b.pos);
                    writeAudio(in,out);
                } else emit(in,out,b);
            } else if (b.id.equals("ftyp")) emit(in,out,b);
            else if (b.pos<start) clear(out,b.end-b.pos);
        }
        byte[] metadata=buildMetadata(fields);
        header(out,"moov",movie.size()+metadata.length);
        for (Box child:movie.children) emit(in,out,child);
        out.write(metadata);
    }
}
