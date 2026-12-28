#!/bin/bash
set -eu
export PATH="/usr/bin:$PATH"
export CROSS=i686-w64-mingw32-
export PKG_CONFIG_LIBDIR="../prefix/lib/pkgconfig"
export PKG_CONFIG_PATH="$PKG_CONFIG_LIBDIR"
cd dep/ffmpeg-7.1.6
bash ./configure --cross-prefix="$CROSS" --pkg-config=pkg-config --arch=x86 --cpu=i686 --target-os=mingw32 --enable-cross-compile --enable-static --disable-shared --disable-everything --disable-network --disable-autodetect --disable-debug --disable-doc --disable-ffplay --disable-ffprobe --disable-avdevice --disable-postproc --enable-ffmpeg --enable-small --enable-gpl --enable-libx264 --enable-libmp3lame --enable-zlib --disable-x86asm --disable-inline-asm --disable-stripping --disable-runtime-cpudetect --disable-iconv --extra-cflags="-Os -I../prefix/include -g0" --extra-ldflags="-L../prefix/lib -static" --enable-protocol=file,pipe --enable-demuxer=mov,avi,matroska,asf,asf_o,ogg,mp3,wav,flac,aac,aiff,ape,tta,wv,mpegts,mpegvideo,mpegps,h264,hevc,flv,ac3,eac3,amr,srt,ass,webvtt,image2,image2pipe,ffmetadata --enable-muxer=mov,mp4,ipod,matroska,webm,avi,asf,ogg,opus,mp3,wav,flac,adts,aiff,ffmetadata,mpegts,image2,image2pipe,null,hash,framehash,streamhash,rawvideo,data,srt,ass,webvtt --enable-bsf=filter_units,h264_metadata,hevc_metadata,extract_extradata,aac_adtstoasc,h264_mp4toannexb,hevc_mp4toannexb,remove_extra,vp9_superframe,vp9_superframe_split,av1_metadata,mpeg4_unpack_bframes --enable-parser=h264,hevc,mjpeg,mpeg4video,mpegaudio,vp8,vp9,aac,aac_latm,opus,flac,ac3,vorbis,av1,png,mpegvideo --enable-decoder=mp3,mp3float,mp2,mp2float,aac,flac,opus,ape,wavpack,tta,alac,vorbis,wmav1,wmav2,wmapro,pcm_s16le,pcm_s16be,pcm_s24le,pcm_s24be,pcm_s32le,pcm_s32be,pcm_f32le,pcm_f64le,h264,hevc,vp8,vp9,av1,mpeg4,msmpeg4v3,mpeg1video,mpeg2video,mjpeg,png,bmp,wmv3,vc1,prores,rawvideo --enable-encoder=libx264,libmp3lame,aac,flac,pcm_s16le,pcm_s24le,pcm_s32le,mpeg4,mjpeg,png,bmp,rawvideo --enable-filter=scale,format,sidedata,transpose,crop,vflip,hflip,null,trim,setpts,thumbnail,select,fps,aresample,aformat,atrim,asetpts,anull > ../config.log 2>&1 || { tail -30 ../config.log; tail -30 ffbuild/config.log; exit 1; }
echo CONFIG_OK
make -j11 ffmpeg.exe > ../media.log 2>&1 || { tail -30 ../media.log; exit 1; }
i686-w64-mingw32-strip ffmpeg.exe
echo FFMPEG_OK
