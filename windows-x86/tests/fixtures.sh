#!/bin/bash
set -e
mkdir -p samples
for e in mp3 flac m4a wav aiff wma ogg opus aac;do ffmpeg -v error -y -f lavfi -i sine=frequency=625:duration=1.2 -metadata title="تست @old" -metadata artist=Test -metadata album="Album 2" -metadata genre=Blues -metadata comment="old.com" -metadata lyrics="hello https://test.ir/long?abc=1" samples/a.$e;done
for e in mp4 mov mkv webm avi;do ffmpeg -v error -y -f lavfi -i testsrc2=duration=1:size=128x80:rate=12 -f lavfi -i sine=d=1 -metadata title=PRIVATE -metadata artist=name -metadata location=+35+051/ samples/v.$e;done
