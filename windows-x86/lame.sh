#!/bin/bash
set -eu
export PATH="/usr/bin:$PATH"
cd dep/lame-3.100
mkdir -p ../prefix/include/lame
cp include/lame.h ../prefix/include/lame/
cp configMS.h config.h
i686-w64-mingw32-gcc -std=gnu99 -DHAVE_CONFIG_H -I. -Iinclude -Ilibmp3lame -Impglib -Os -g0 -c libmp3lame/*.c > ../lame.log 2>&1 || { head -34 ../lame.log; exit 1; }
i686-w64-mingw32-ar rcs ../prefix/lib/libmp3lame.a *.o
echo LAME_OK
