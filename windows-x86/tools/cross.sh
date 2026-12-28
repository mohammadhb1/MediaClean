#!/bin/bash
set -eu
export PATH="/usr/bin:$PATH"
export CROSS=i686-w64-mingw32-
export PKG_CONFIG_LIBDIR="../prefix/lib/pkgconfig"
export PKG_CONFIG_PATH="$PKG_CONFIG_LIBDIR"
export PKG_CONFIG_ALLOW_SYSTEM_LIBS=1
export PKG_CONFIG_ALLOW_SYSTEM_CFLAGS=1
cd dep
mkdir -p prefix/{include,lib/pkgconfig}
if [ ! -f prefix/lib/libz.a ]; then
    ( cd zlib-1.3.1
      export CC="${CROSS}gcc" AR="${CROSS}ar" RANLIB="${CROSS}ranlib" CFLAGS="-Os -g0"
      make -j8 -f win32/Makefile.gcc PREFIX="$CROSS" libz.a
      cp zlib.h zconf.h ../prefix/include/
      cp libz.a ../prefix/lib/
    ) > z.log 2>&1 || { tail -30 z.log; exit 1; }
    echo ZLIB_OK
fi
if [ ! -f prefix/lib/libx264.a ]; then
    ( cd x264-master
      bash ./configure --host=i686-w64-mingw32 --prefix=../prefix --cross-prefix="$CROSS" --disable-cli --disable-opencl --disable-avs --enable-static --bit-depth=8 --disable-asm --extra-cflags='-Os -g0'
      make -j8
      cp x264.h x264_config.h ../prefix/include/
      cp libx264.a ../prefix/lib/
      cp x264.pc ../prefix/lib/pkgconfig/
    ) > x.log 2>&1 || { tail -30 x.log; exit 1; }
    echo X264_OK
fi
