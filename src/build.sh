#!/bin/bash
set -eu
mkdir -p build
export CC=x86_64-w64-mingw32-gcc CXX=x86_64-w64-mingw32-g++
if ! test -f build/media0.pack || test -f staging/python.exe; then
    mkdir -p staging
    test -f staging/ffmpeg.exe || bash src/build-media.sh
    test -f staging/python.exe || python3 src/prepare.py
fi
python3 src/pack.py
$CC -Os -c src/sdk/LzmaDec.c -o build/dec.o
$CC -Os -c src/sdk/Bra86.c -o build/bcj.o
x86_64-w64-mingw32-windres -I. src/resources.rc -O coff -o build/res.o
$CXX -std=c++17 -Os -Isrc -I. -static -municode -mwindows -s -ffunction-sections -fdata-sections \
    -Wl,--gc-sections,--no-insert-timestamp src/app.cpp build/dec.o build/bcj.o build/res.o \
    -o build/MediaClean.exe -lgdiplus -lgdi32 -ldwmapi -luxtheme -lcomctl32 -lcomdlg32 -lshell32 -lole32 -luuid
