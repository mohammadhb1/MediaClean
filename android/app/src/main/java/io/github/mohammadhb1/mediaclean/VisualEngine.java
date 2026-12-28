package io.github.mohammadhb1.mediaclean;

import android.graphics.*;
import android.os.Build;

import java.io.*;
import java.util.*;

import static io.github.mohammadhb1.mediaclean.VisualData.*;

/** Local image/video operations. Only successful, verified temporary files may be exported. */
final class VisualEngine {
    private VisualEngine() {}
    private static final Set<String> MOVIES = new HashSet<>(Arrays.asList("mp4","m4v","mov"));
    private static final Set<String> PICTURES = new HashSet<>(Arrays.asList("jpeg","jpg","png","webp","gif"));
    private static final Set<String> CONVERT_ONLY = new HashSet<>(Arrays.asList("heic","heif","bmp"));

    static boolean supports(String suffix) {
        return MOVIES.contains(suffix) || PICTURES.contains(suffix) || CONVERT_ONLY.contains(suffix);
    }

    private static BitmapFactory.Options size(File src) throws IOException {
        BitmapFactory.Options options = new BitmapFactory.Options();
        options.inJustDecodeBounds = true;
        BitmapFactory.decodeFile(src.getAbsolutePath(),options);
        check(options.outWidth > 0 && options.outHeight > 0,"No compatible image decoder on this phone");
        return options;
    }

    static LinkedHashMap<String,String> inspect(File src) throws Exception {
        String suffix=ext(src);
        if (MOVIES.contains(suffix)) return MovieBoxes.inspect(src);
        check(supports(suffix),"Unsupported image extension");
        LinkedHashMap<String,String> result = new LinkedHashMap<>();
        if (PICTURES.contains(suffix)) {
            ImagePackets scan = ImagePackets.inspect(src);
            result.put("Image:Size",scan.dimensions());
            if (scan.animated) result.put("Image:Animation","Yes");
            result.putAll(scan.tags);
        } else {
            BitmapFactory.Options info=size(src);
            result.put("Image:Size",info.outWidth+" × "+info.outHeight);
            result.put("Image:Inspection","Conversion only · metadata inspection unavailable");
        }
        return result;
    }

    static String clean(File src,File dst,Plan plan) throws Exception {
        check(!src.getCanonicalFile().equals(dst.getCanonicalFile()),"Output must be a new file");
        String suffix=ext(src);
        if ("keep".equals(plan.mode) && plan.edits.isEmpty()) return copy(src,dst);
        if (MOVIES.contains(suffix)) return MovieBoxes.clean(src,dst,plan);
        check(PICTURES.contains(suffix),"Conversion only · lossless cleaning unavailable");
        return ImagePackets.clean(src,dst,plan);
    }

    private static Bitmap rotate(Bitmap input,int orientation) {
        Matrix m=new Matrix();
        switch(orientation) {
            case 2: m.setScale(-1,1); break;
            case 3: m.setRotate(180); break;
            case 4: m.setScale(1,-1); break;
            case 5: m.setRotate(90); m.postScale(-1,1); break;
            case 6: m.setRotate(90); break;
            case 7: m.setRotate(-90); m.postScale(-1,1); break;
            case 8: m.setRotate(-90); break;
            default: return input;
        }
        return Bitmap.createBitmap(input,0,0,input.getWidth(),input.getHeight(),m,true);
    }

    private static Bitmap swap(Bitmap old, Bitmap next) {
        if (old!=next) old.recycle();
        return next;
    }

    @SuppressWarnings("deprecation")
    private static Bitmap.CompressFormat format(String suffix,int quality) throws IOException {
        switch (suffix) {
            case "jpg": case "jpeg": return Bitmap.CompressFormat.JPEG;
            case "png": return Bitmap.CompressFormat.PNG;
            case "webp":
                if (Build.VERSION.SDK_INT >= 30) return quality == 100 ?
                        Bitmap.CompressFormat.WEBP_LOSSLESS : Bitmap.CompressFormat.WEBP_LOSSY;
                return Bitmap.CompressFormat.WEBP;
            default: throw new IOException("Choose JPEG, PNG or WebP");
        }
    }

    static String convert(File src,File dst,int quality,int maxSide) throws Exception {
        check(!src.getCanonicalFile().equals(dst.getCanonicalFile()),"Output must be a new file");
        check(quality>=1 && quality<=100 && maxSide>=0,"Invalid conversion settings");
        String suffix=ext(src);
        if (MOVIES.contains(suffix)) {
            check("mp4".equals(ext(dst)),"Choose MP4 for video");
            return MovieEncoder.convert(src,dst,quality,maxSide);
        }
        check(supports(suffix),"Unsupported image format");
        Bitmap.CompressFormat target=format(ext(dst),quality);
        int orientation=1;
        if (PICTURES.contains(suffix)) {
            ImagePackets info=ImagePackets.inspect(src);
            check(!info.animated,"Static export would lose animation. Use lossless cleaning.");
            orientation=info.orientation;
        }
        BitmapFactory.Options options=size(src);
        int width=options.outWidth, height=options.outHeight;
        int longSide=Math.max(width,height);
        double ratio=maxSide==0?1:Math.min(1.,(double)maxSide/longSide);
        int w=Math.max(1,(int)Math.round(width*ratio)), h=Math.max(1,(int)Math.round(height*ratio));
        int sample=1;
        while (sample < 16384 && longSide / (sample*2) >= Math.max(w,h)) sample*=2;
        long estimate=4L*((width+sample-1L)/sample)*((height+sample-1L)/sample);
        check(width<=100000 && height<=100000 && estimate>0 &&
              estimate<=Math.min(160L<<20,Runtime.getRuntime().maxMemory()/5),
              "Image is too large. Reduce the longest side and retry.");
        options.inSampleSize=sample;
        options.inPreferredConfig=Bitmap.Config.ARGB_8888;
        options.inJustDecodeBounds=false;
        Bitmap image;
        if (suffix.equals("heic") || suffix.equals("heif")) {
            check(Build.VERSION.SDK_INT>=28,"HEIF conversion requires Android 9+");
            image=Heif.load(src,sample);
            if ((image.getWidth()>image.getHeight()) != (width>height)) {
                int t=w; w=h; h=t;
            }
        } else image=BitmapFactory.decodeFile(src.getAbsolutePath(),options);
        check(image!=null,"Cannot decode image");
        boolean flattened=false;
        try {
            if (image.getWidth()!=w || image.getHeight()!=h)
                image=swap(image,Bitmap.createScaledBitmap(image,w,h,true));
            image=swap(image,rotate(image,orientation));
            if (target==Bitmap.CompressFormat.JPEG && image.hasAlpha()) {
                Bitmap opaque=Bitmap.createBitmap(image.getWidth(),image.getHeight(),Bitmap.Config.ARGB_8888);
                Canvas c=new Canvas(opaque);
                c.drawColor(Color.WHITE);
                c.drawBitmap(image,0,0,null);
                image=swap(image,opaque);
                flattened=true;
            }
            try (OutputStream out=new BufferedOutputStream(new FileOutputStream(dst))) {
                check(image.compress(target,quality,out),"Image encoder rejected the settings");
            }
            BitmapFactory.Options encoded=size(dst);
            check(encoded.outWidth==image.getWidth() && encoded.outHeight==image.getHeight(),
                  "Unexpected output dimensions");
            ImagePackets.inspect(dst);
            return ext(dst).toUpperCase(Locale.ROOT)+" · "+encoded.outWidth+" × "+encoded.outHeight
                    +" · structure checked"+(flattened?" · white background":"");
        } finally { image.recycle(); }
    }

    private static final class Heif {
        static Bitmap load(File src,int sample) throws IOException {
            return ImageDecoder.decodeBitmap(ImageDecoder.createSource(src),(decoder,info,source)->{
                decoder.setAllocator(ImageDecoder.ALLOCATOR_SOFTWARE);
                decoder.setTargetSampleSize(sample);
            });
        }
    }
}
