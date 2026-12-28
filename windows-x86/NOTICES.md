# Windows x86 component notices
MediaClean 2.6.0 application source is GPL-2.0-or-later. See LICENSE.
This build contains 32-bit CPython 3.13.12, Mutagen 1.48.1, Pillow 13.0.0, regex 2026.12.23, ExifTool 13.71 (Perl), 7-Zip 26.06 and jpegtran from libjpeg-turbo 3.2.2. Their own licenses apply.
The standalone GPL-enabled FFmpeg 7.1.6 binary is built with x264, zlib and LAME 3.100. Run ffmpeg -buildconf to see the exact configuration.
The optional legacy win32 codec wheel is not included. Do not use the x64 wheel with this build.
