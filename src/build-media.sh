#!/bin/bash
set -e
: "${B:=$PWD}"
export X="$B/local/cross"
export CROSS=x86_64-w64-mingw32-
export PKG_CONFIG_LIBDIR="$X/lib/pkgconfig"
export PKG_CONFIG_PATH="$PKG_CONFIG_LIBDIR"
mkdir -p "$X"
if ! test -e "$X/lib/libx264.a";then
 (cd "$B/dep/x264-master" && ./configure --host=x86_64-w64-mingw32 --prefix="$X" --cross-prefix="$CROSS" --disable-cli --disable-opencl --disable-avs --enable-static --bit-depth=8 --disable-asm --extra-cflags='-Os' && make -j4 && make install) > "$B/dep/x.log" 2>&1 &
 P1=$!
fi
if ! test -e "$X/lib/libvpx.a";then
 (cd "$B/dep/libvpx-1.16.0" && ./configure --target=x86_64-win64-gcc --prefix="$X" --disable-examples --disable-tools --disable-docs --disable-unit-tests --disable-vp8 --disable-vp9-decoder --disable-runtime-cpu-detect --size-limit=8192x8192 --enable-small --extra-cflags=-Os && make -j4 && make install) > "$B/dep/v.log" 2>&1 &
 P2=$!
fi
if [[ -n $P1 ]]; then wait "$P1" || tail "$B/dep/x.log";fi
if [[ -n $P2 ]]; then wait "$P2" || tail "$B/dep/v.log";fi
cd "$B/dep/ffmpeg-7.1.6"
./configure --cross-prefix="$CROSS" --pkg-config=pkg-config --arch=x86_64 --target-os=mingw32 --enable-cross-compile --enable-static --disable-shared --disable-everything --disable-network --disable-autodetect --disable-debug --disable-doc --disable-ffplay --disable-ffprobe --disable-avdevice --disable-postproc --enable-ffmpeg --enable-small --enable-gpl --enable-libx264 --enable-libvpx --enable-zlib --disable-x86asm --disable-iconv --extra-cflags="-Os -I$X/include" --extra-ldflags="-L$X/lib -static" --enable-protocol=file,pipe --enable-demuxer=mov,avi,matroska,asf,asf_o,ogg,mp3,wav,flac,aac,aiff,ape,tta,wv,mpegts,mpegvideo,mpegps,h264,hevc,flv,ac3,eac3,amr,srt,ass,webvtt,image2,image2pipe,ffmetadata --enable-muxer=mov,mp4,ipod,matroska,webm,avi,asf,ogg,opus,mp3,wav,flac,adts,aiff,ffmetadata,mpegts,image2,image2pipe,null,hash,framehash,streamhash,rawvideo,data,srt,ass,webvtt --enable-bsf=filter_units,h264_metadata,hevc_metadata,extract_extradata,aac_adtstoasc,h264_mp4toannexb,hevc_mp4toannexb,remove_extra,vp9_superframe,vp9_superframe_split,av1_metadata,mpeg4_unpack_bframes --enable-parser=h264,hevc,mjpeg,mpeg4video,mpegaudio,vp8,vp9,aac,aac_latm,opus,flac,ac3,vorbis,av1,png,mpegvideo --enable-decoder=h264,hevc,vp8,vp9,av1,mpeg4,msmpeg4v3,mpeg1video,mpeg2video,mjpeg,png,bmp,wmv3,vc1,prores,rawvideo --enable-encoder=libx264,libvpx_vp9,mpeg4,mjpeg,png,bmp,rawvideo --enable-filter=scale,format,sidedata,transpose,crop,vflip,hflip,null,trim,setpts,thumbnail,select,fps,aresample,anull
make -j7 ffmpeg.exe
cp ffmpeg.exe "$B/staging/"
