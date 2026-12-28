"""Constrained local encoding for the separate conversion workspace.

Only named options reach a codec. A profile cannot supply an executable,
filter expression, path or command line. The codec manager selects the
conversion engine independently of presets.
"""

import hashlib
import math
import os
import re
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageOps

from common import ctl, run, tool

MUSIC = {"mp3": "libmp3lame", "m4a": "aac", "flac": "flac", "wav": "pcm_s16le", "opus": "libopus"}
MOVIE = {
    "mp4": {"h264", "hevc", "av1", "copy"},
    "mkv": {"h264", "hevc", "av1", "vp9", "copy"},
    "webm": {"vp9", "av1", "copy"},
}
STILL = {"jpg": "JPEG", "png": "PNG", "webp": "WEBP", "avif": "AVIF"}
ENCODERS = {"h264": ("libx264",), "hevc": ("libx265",), "vp9": ("libvpx-vp9",),
            "av1": ("libsvtav1", "libaom-av1"), "copy": ("copy",)}
BITRATES = {"mp3": (32, 320), "m4a": (32, 512), "opus": (16, 512)}
SIZE = 1024 * 1024


def engine():
    if os.environ.get("MEDIACLEAN_HOME"):
        import codec_manager
        return codec_manager.engine()
    # Source-only command line tests may specify a toolchain explicitly.
    file = Path(os.environ.get("MEDIACLEAN_CODECS", ""))
    return str(file) if file.is_absolute() and file.is_file() else tool("ffmpeg")


def ff(args, **kw):
    return run([engine(), "-nostdin", "-hide_banner", "-loglevel", "error", "-y",
                "-protocol_whitelist", "file,pipe", *args], **kw)[0]


@lru_cache(maxsize=3)
def capabilities(exe):
    listing = run([exe, "-hide_banner", "-encoders"], seconds=12)[0].decode("ascii", "ignore")
    names = set(re.findall(r"(?m)^\s*[AVS]\S{5}\s+([\w-]+)", listing))
    enc = {k: next((v for v in group if v in names), "") for k, group in ENCODERS.items()}
    enc["copy"] = "copy"
    # The bundled reduced libvpx 1.16 encoder can terminate with 0xC000001D.
    # Its decoder and packet-copy paths remain available without the pack.
    if exe == tool("ffmpeg"):
        enc["vp9"] = ""
    Image.init()
    return dict(
        pack=exe != tool("ffmpeg"),
        audio=[ext for ext, codec in MUSIC.items() if codec in names],
        video=[k for k, v in enc.items() if v],
        image=[k for k, v in STILL.items() if v in Image.SAVE],
        enc=enc,
        hardware=[k for k in sorted(names) if re.fullmatch(r"(h264|hevc|av1)_(nvenc|amf|qsv)", k)],
    )


def caps():
    return capabilities(engine())


def options(raw):
    """Validate all file-generation parameters, including imported presets."""
    if not isinstance(raw, dict):
        raise ValueError("Invalid preset")

    def choice(key, allowed, default):
        value = raw.get(key, default)
        if not isinstance(value, str) or value not in allowed:
            raise ValueError("Invalid preset option • " + key)
        return value

    def number(key, low, high, default):
        value = raw.get(key, default)
        if type(value) is not int or not low <= value <= high:
            raise ValueError(f"{key} • {low}–{high}")
        return value

    fmt = choice("format", {*MUSIC, *MOVIE, *STILL}, "jpg")
    typ = "music" if fmt in MUSIC else "video" if fmt in MOVIE else "image"
    codec = fmt
    if typ == "video":
        codec = choice("codec", ENCODERS, "vp9" if fmt == "webm" else "h264")
        if codec not in MOVIE[fmt]:
            raise ValueError(fmt.upper() + " • " + " / ".join(sorted(MOVIE[fmt])))
    target = raw.get("target", 0)
    if type(target) not in (int, float) or not math.isfinite(target) or not (target == 0 or .001 <= target <= 500000):
        raise ValueError("Target • 0.001–500000 MiB")
    hz = number("rate", 0, 192000, 0)
    if hz not in (0, 8000, 12000, 16000, 22050, 24000, 32000, 44100, 48000, 88200, 96000, 192000):
        raise ValueError("Unsupported sample rate")
    if fmt == "opus" and hz not in (0, 8000, 12000, 16000, 24000, 48000):
        raise ValueError("Opus • 8 / 12 / 16 / 24 / 48 kHz")
    if fmt == "mp3" and hz > 48000:
        raise ValueError("MP3 • max 48000 Hz")
    depth = number("depth", 16, 32, 16)
    if depth not in ((16, 24) if fmt == "flac" else (16, 24, 32)):
        raise ValueError("FLAC • 16 / 24 bit")
    va = choice("sound", {"copy", "off", "aac", "opus"}, "copy")
    if fmt == "webm" and va == "aac":
        raise ValueError("WebM • choose Opus")
    opts = dict(
        format=fmt, kind=typ, codec=codec, limit=int(target * SIZE),
        metadata=choice("metadata", {"transfer", "strip", "profile", "deep"}, "transfer"),
        hardware=choice("hardware", {"cpu", "auto", "nvenc", "amf", "qsv"}, "cpu"),
        speed=choice("speed", {"fast", "medium", "slow"}, "medium"),
        sound=va, quality=number("quality", 1, 100, 84), fps=number("fps", 0, 240, 0),
        width=number("width", 0, 16384, 0), height=number("height", 0, 16384, 0),
        bitrate=number("bitrate", 0, 200000, 0), audioK=number("audioK", 16, 512, 128),
        crf=number("crf", 0, 51, 23), rate=hz, channels=number("channels", 0, 2, 0), depth=depth,
    )
    for k in ("vbr", "audioCopy", "lossless", "still", "flatten", "subs", "icc", "hdr", "chapters"):
        value = raw.get(k, k in ("subs", "icc", "chapters"))
        if type(value) is not bool:
            raise ValueError("Expected on/off • " + k)
        opts[k] = value

    available = caps()
    if typ == "image" and fmt not in available["image"]:
        raise ValueError("Image encoder unavailable • " + fmt)
    if typ == "video":
        if codec not in available["video"]:
            raise ValueError("MediaClean.Codecs • encoder unavailable • " + codec)
        if va in ("aac", "opus") and ("m4a" if va == "aac" else "opus") not in available["audio"]:
            raise ValueError("MediaClean.Codecs • audio encoder unavailable")
        if codec == "copy" and any(opts[k] for k in ("width", "height", "fps", "bitrate", "limit")):
            raise ValueError("Stream copy cannot resize, change FPS or target a size")
    if typ == "music":
        if not opts["audioCopy"] and fmt not in available["audio"]:
            raise ValueError("MediaClean.Codecs • audio encoder unavailable")
        if opts["limit"] and (fmt not in BITRATES or opts["audioCopy"]):
            raise ValueError("Bitrate-based target requires MP3, AAC or Opus encoding")
    return opts


def probe(path):
    # The compact engine includes probing but not ffprobe. Use the same probe
    # grammar for the optional pack, which can read additional containers.
    _, log = run([engine(), "-hide_banner", "-v", "info", "-nostdin", "-protocol_whitelist",
                  "file,pipe", "-i", path], ok=(0, 1, 183, 234, 255, 4294967274, 4294967295, 4294967219))
    streams = re.findall(r"(?m)^\s*Stream #0:\d+[^:\r\n]*: (Video|Audio|Subtitle): ([\w]+)(.*)", log)
    vids = [(k, s) for t, k, s in streams if t == "Video" and "attached pic" not in s]
    snd = [(k, s) for t, k, s in streams if t == "Audio"]
    if not vids and not snd:
        raise ValueError("Cannot identify media streams")
    duration = re.search(r"Duration: (\d+):(\d+):([\d.]+)", log)
    seconds = (int(duration[1])*3600 + int(duration[2])*60 + float(duration[3])) if duration else 0
    detail = vids[0][1] if vids else ""
    dim = re.search(r"(?<!\d)(\d{2,5})x(\d{2,5})(?!\w)", detail)
    fps = re.search(r" ([\d.]+) fps", detail)
    hz = re.search(r" (\d+) Hz", snd[0][1]) if snd else None
    rates = [int(m[1]) for _, row in snd if (m := re.search(r"(\d+) kb/s", row))]
    return dict(seconds=seconds, width=int(dim[1]) if dim else 0, height=int(dim[2]) if dim else 0,
                fps=float(fps[1]) if fps else 0, rate=int(hz[1]) if hz else 0,
                hdr=bool(re.search("bt2020|smpte2084|arib-std-b67|Dolby Vision|DOVI", log, re.I)),
                video=[v[0] for v in vids], audio=[v[0] for v in snd], audioK=sum(rates) or 160 * len(snd),
                chapters=len(re.findall(r"(?m)^\s*Chapter #0:\d+:", log)),
                subtitles=[k for t, k, _ in streams if t == "Subtitle"])


def inspect(path, opt):
    if opt["kind"] == "image":
        with Image.open(path) as im:
            info = dict(width=im.width, height=im.height, seconds=0,
                        motion=getattr(im, "n_frames", 1) > 1,
                        alpha="A" in im.getbands() or "transparency" in im.info)
        if info["motion"] and not opt["still"]:
            raise ValueError("تصویر متحرک • برای نگه داشتن فقط فریم نخست اجازه بدهید / Allow first frame only")
        if info["alpha"] and opt["format"] == "jpg" and not opt["flatten"]:
            raise ValueError("JPEG شفافیت را حذف می‌کند • پس‌زمینهٔ سفید را تأیید کنید / Allow white background")
        return info
    info = probe(path)
    if opt["kind"] == "music":
        if not info["audio"]:
            raise ValueError("No audio stream")
        if opt["audioCopy"]:
            compatible = {"mp3": ("mp3",), "m4a": ("aac", "alac"), "flac": ("flac",),
                          "wav": ("pcm_s16le", "pcm_s24le", "pcm_s32le"), "opus": ("opus",)}
            if info["audio"][0] not in compatible[opt["format"]]:
                raise ValueError("Audio stream incompatible with " + opt["format"].upper())
    else:
        if len(info["video"]) != 1:
            raise ValueError("Select a single-video-stream source")
        if info["hdr"] and opt["codec"] != "copy" and not opt["hdr"]:
            raise ValueError("HDR • برای حفظ رنگ از کپی استفاده کنید / Use stream copy for HDR")
        if (opt["format"] == "webm" and opt["sound"] == "copy" and
                any(k not in ("vorbis", "opus") for k in info["audio"])):
            raise ValueError("WebM • select Opus audio")
    if opt["limit"] and not info["seconds"]:
        raise ValueError("Cannot estimate duration")
    return info


def bounds(dimensions, opt):
    ow, oh = dimensions
    factor = min(1., (opt["width"] or ow) / ow, (opt["height"] or oh) / oh)
    return max(1, round(ow*factor)), max(1, round(oh*factor))


def image(src, dst, opt):
    fmt = opt["format"]
    with Image.open(src) as file:
        im = ImageOps.exif_transpose(file)
        if "A" in im.getbands() or "transparency" in im.info:
            im = im.convert("RGBA")
            if fmt == "jpg":
                canvas = Image.new("RGB", im.size, "white")
                canvas.paste(im, mask=im.getchannel("A"))
                im = canvas
        elif im.mode not in ("L", "RGB", "I;16"):
            im = im.convert("RGB")
        if im.mode == "I;16" and fmt != "png":
            raise ValueError("Use PNG for a 16-bit grayscale source")
        target = bounds(im.size, opt)
        if target != im.size:
            im = im.resize(target, Image.Resampling.LANCZOS)
        extras = {}
        if opt["icc"] and file.info.get("icc_profile") and file.mode not in ("CMYK", "LAB"):
            extras["icc_profile"] = file.info["icc_profile"]
        if opt["metadata"] in ("transfer", "profile") and (exif := file.getexif()):
            exif.pop(274, None)
            extras["exif"] = exif.tobytes()
        im.info.clear()
        if fmt == "webp":
            extras.update(lossless=opt["lossless"], method={"fast": 2, "medium": 4, "slow": 6}[opt["speed"]])
        elif fmt == "jpg":
            extras.update(optimize=True, progressive=True)
        elif fmt == "avif":
            extras.update(speed={"fast": 8, "medium": 6, "slow": 3}[opt["speed"]], max_threads=2)
        elif fmt == "png":
            extras["compress_level"] = {"fast": 3, "medium": 6, "slow": 9}[opt["speed"]]

        def encode(q):
            ctl.check()
            im.save(dst, format=STILL[fmt], quality=q, **extras)
            return dst.stat().st_size

        limit, q = opt["limit"], opt["quality"]
        if encode(q) and limit and dst.stat().st_size > limit:
            if fmt == "png" or extras.get("lossless"):
                raise ValueError("Lossless image exceeds target. Reduce dimensions.")
            low, high, best = 1, q-1, 0
            while low <= high:
                q = (low+high)//2
                if encode(q) <= limit:
                    best, low = q, q+1
                else:
                    high = q-1
            if not best:
                raise ValueError("Image too large. Reduce dimensions.")
            encode(best)
        with Image.open(dst) as check:
            check.load()
            if check.size != target or check.format != STILL[fmt]:
                raise ValueError("Invalid image output")
            if "A" in im.getbands() and "A" not in check.getbands() and im.getchannel("A").getextrema()[0] != 255:
                raise ValueError("Unexpected transparency loss")
            if (fmt == "png" or extras.get("lossless")) and im.tobytes() != check.convert(im.mode).tobytes():
                # Compare composited pixels for formats that discard hidden RGB under full transparency.
                if im.mode != "RGBA" or any(Image.alpha_composite(Image.new("RGBA", im.size, bg), im).tobytes() !=
                        Image.alpha_composite(Image.new("RGBA", im.size, bg), check.convert("RGBA")).tobytes()
                        for bg in ("white", "black")):
                    raise ValueError("Lossless image verification failed")
        return dict(width=target[0], height=target[1], seconds=0, encoder=fmt)


def bitrate(opt, info, ratio=1):
    """Treat the requested size as a ceiling. Final file size is checked separately."""
    if opt["limit"]:
        rate = int(opt["limit"] * 8 / 1000 / info["seconds"] * 0.94 * ratio)
        if opt["kind"] == "video":
            if opt["sound"] == "copy":
                rate -= info["audioK"]
            elif opt["sound"] != "off":
                rate -= opt["audioK"] * len(info["audio"])
            if rate < 40:
                raise ValueError("Increase target size or reduce audio bitrate")
            return min(rate, 200000)
    else:
        rate = opt["bitrate"]
    fmt = opt["format"]
    if fmt in BITRATES:
        low, high = BITRATES[fmt]
        rate = min(rate or 160, high)
        if rate < low:
            raise ValueError("Target too small • audio bitrate under minimum")
        if fmt == "mp3":
            rate = max(n for n in (32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320) if rate >= n)
    return rate


def estimate(opt, info, file_size):
    if opt["kind"] == "image":
        return 0
    seconds, fmt = info["seconds"], opt["format"]
    if opt["kind"] == "music":
        if opt["audioCopy"]:
            rate = info["audioK"]
        elif fmt == "wav":
            rate = (opt["channels"] or 2) * (opt["rate"] or info["rate"]) * opt["depth"] / 1000
        elif fmt == "flac" or (opt["vbr"] and not opt["limit"]):
            return 0
        else:
            rate = bitrate(opt, info)
    else:
        if opt["codec"] == "copy":
            return file_size
        rate = bitrate(opt, info)
        if not rate:
            return 0
        if opt["sound"] != "off":
            rate += info["audioK"] if opt["sound"] == "copy" else len(info["audio"])*opt["audioK"]
    return int(seconds * rate * 125)


def mp3_vbr_level(quality):
    """Use one quality scale for the conversion review and the LAME encoder."""
    return round((100 - quality) * 9 / 100)


def music_args(opt, info, ratio):
    fmt = opt["format"]
    is_copy = opt["audioCopy"]
    encoder = "copy" if is_copy else MUSIC[fmt]
    if fmt == "wav" and not is_copy:
        encoder = f"pcm_s{opt['depth']}le"
    args = ["-map", "0:a:0", "-vn", "-c:a", encoder]
    if is_copy:
        return args, encoder
    if opt["rate"]:
        args += ["-ar", str(opt["rate"])]
    if opt["channels"]:
        args += ["-ac", str(opt["channels"])]
    if fmt == "flac":
        args += ["-sample_fmt", "s16" if opt["depth"] == 16 else "s32",
                 "-compression_level", {"fast": "2", "medium": "5", "slow": "8"}[opt["speed"]]]
    elif fmt in BITRATES:
        variable = opt["vbr"] and not opt["limit"]
        if fmt == "mp3" and variable:
            args += ["-q:a", str(mp3_vbr_level(opt["quality"]))]
        elif fmt == "m4a" and variable:
            args += ["-q:a", str(round(.4+opt["quality"]*.025, 2))]
        else:
            args += ["-b:a", str(bitrate(opt, info, ratio))+"k"]
            if fmt == "opus":
                args += ["-vbr", "on" if variable else "off"]
    return args, encoder


@lru_cache(maxsize=12)
def acceleration_test(exe, encoder):
    """Try a synthetic frame before using a GPU encoder on a user's file."""
    try:
        run([exe, "-hide_banner", "-nostdin", "-v", "error", "-f", "lavfi", "-i",
             "color=size=640x360:rate=1:duration=1", "-frames:v", "1",
             "-c:v", encoder, "-f", "null", "-"], seconds=12)
        return True
    except (ValueError, OSError, TimeoutError):
        return False


def video_encoder(opt):
    codec = opt["codec"]
    hw = opt["hardware"]
    if hw != "cpu" and codec != "copy":
        for candidate in caps()["hardware"]:
            if (candidate.startswith(codec+"_") and (hw == "auto" or candidate.endswith("_"+hw))
                    and acceleration_test(engine(), candidate)):
                return candidate
        if hw != "auto":
            raise ValueError("GPU encoder unavailable or test failed • " + hw)
    return caps()["enc"][codec]


def video_args(opt, info, ratio):
    fmt, audio = opt["format"], opt["sound"]
    encoder = video_encoder(opt)
    args = ["-map", "0:V:0", "-c:v", encoder]
    if encoder != "copy":
        filters = []
        w, h = opt["width"], opt["height"]
        if w or h:
            filters.append(f"scale=w='min({w or 32768},iw)':h='min({h or 32768},ih)':"
                           "force_original_aspect_ratio=decrease:force_divisible_by=2")
        elif info["width"] % 2 or info["height"] % 2:
            filters.append("scale=ceil(iw/2)*2:ceil(ih/2)*2")
        if opt["fps"]:
            filters.append("fps="+str(opt["fps"]))
        if filters:
            args += ["-vf", ",".join(filters)]
        args += ["-threads:v", "2", "-pix_fmt", "yuv420p"]
        target = bitrate(opt, info, ratio)
        if target:
            args += ["-b:v", str(target)+"k"]
        elif encoder.endswith("_nvenc"):
            args += ["-rc", "vbr", "-cq", str(opt["crf"]), "-b:v", "0"]
        elif encoder.endswith("_qsv"):
            args += ["-global_quality", str(max(1, opt["crf"]))]
        elif encoder.endswith("_amf"):
            args += ["-rc", "cqp", "-qp_i", str(opt["crf"]), "-qp_p", str(opt["crf"])]
        else:
            args += ["-crf", str(opt["crf"])]
            if encoder in ("libvpx-vp9", "libaom-av1"):
                args += ["-b:v", "0"]
        speed = opt["speed"]
        if encoder in ("libx264", "libx265"):
            args += ["-preset", speed]
            if encoder == "libx265":
                args += ["-x265-params", "pools=2:frame-threads=2:log-level=error"]
        if encoder in ("libvpx-vp9", "libaom-av1"):
            args += ["-cpu-used", {"fast":"6","medium":"4","slow":"2"}[speed]]
        if encoder == "libsvtav1":
            args += ["-preset", {"fast":"11","medium":"8","slow":"5"}[speed], "-svtav1-params", "lp=2"]
    if audio != "off" and info["audio"]:
        args += ["-map", "0:a", "-c:a", "libopus" if audio == "opus" else audio]
        if audio != "copy":
            args += ["-b:a", str(opt["audioK"])+"k"]
    if opt["subs"] and info["subtitles"]:
        args += ["-map", "0:s"]
        for index, original in enumerate(info["subtitles"]):
            required = {"mp4": "mov_text", "webm": "webvtt"}.get(fmt)
            sub = required if required and original != required else "copy"
            if fmt == "mkv" and original == "mov_text":
                sub = "srt"
            if sub != "copy" and not caps()["pack"]:
                raise ValueError("MediaClean.Codecs • subtitle conversion required")
            args += [f"-c:s:{index}", sub]
    if fmt == "mp4":
        args += ["-movflags", "+faststart"]
        if opt["codec"] == "hevc":
            args += ["-tag:v", "hvc1"]
    return args, encoder


def packet_hash(path, track):
    digest = ff(["-i", path, "-map", "0:" + track, "-c", "copy", "-f", "hash",
                 "-hash", "sha256", "-"], seconds=86400).strip()
    if not re.fullmatch(rb"SHA256=[0-9a-fA-F]{64}", digest) or hashlib.sha256().hexdigest().encode() in digest:
        raise ValueError("No comparable data • " + track)
    return digest


def encode(src, dst, opt, info, ratio=1., sample=False):
    if opt["kind"] == "image":
        return image(src, dst, opt)
    music = opt["kind"] == "music"
    args, enc = (music_args if music else video_args)(opt, info, ratio)
    tmp = dst.with_suffix(".progress")
    seconds = min(info["seconds"], 6) if sample else info["seconds"]
    def progress():
        if not tmp.is_file() or not seconds:
            return
        try:
            with tmp.open("rb") as stream:
                stream.seek(max(0, tmp.stat().st_size-2048))
                times = re.findall(rb"out_time_us=(\d+)", stream.read(2048))
            if times:
                ctl.tick("copy", .08 + .62 * min(1., int(times[-1])/1e6/seconds))
        except OSError:
            pass

    if music or opt["metadata"] in ("strip", "deep"):
        args += ["-map_metadata", "-1", "-map_metadata:s", "-1", "-map_chapters", "-1", "-fflags", "+bitexact"]
    else:
        args += ["-map_metadata", "0", "-map_chapters", "0" if opt["chapters"] else "-1"]
    if sample:
        args += ["-t", "6"]
    ff(["-i", src, *args, "-progress", tmp, dst], seconds=86400, progress=progress)
    result = probe(dst)
    if seconds and abs(result["seconds"]-seconds) > max(.45, .005*seconds):
        raise ValueError("Duration mismatch")
    if music:
        if len(result["audio"]) != 1:
            raise ValueError("Audio export failed")
        if opt["rate"] and enc != "copy" and opt["format"] != "opus" and result["rate"] != opt["rate"]:
            raise ValueError("Sample rate mismatch")
    else:
        if len(result["video"]) != 1 or len(result["audio"]) != (0 if opt["sound"] == "off" else len(info["audio"])):
            raise ValueError("Stream count mismatch")
        if not sample:
            wanted = info["chapters"] if opt["chapters"] and opt["metadata"] in ("transfer", "profile") else 0
            if result["chapters"] != wanted:
                raise ValueError("Chapter count mismatch")
        if not sample and opt["subs"] and len(result["subtitles"]) != len(info["subtitles"]):
            raise ValueError("Subtitle count mismatch")
        if enc != "copy" and ((opt["width"] and result["width"] > opt["width"]) or
                              (opt["height"] and result["height"] > opt["height"])):
            raise ValueError("Output dimensions exceed selected limits")
    if not sample:
        tracks = []
        if music and enc == "copy":
            tracks.append("a:0")
        elif not music:
            if enc == "copy":
                tracks.append("V:0")
            if info["audio"] and opt["sound"] == "copy":
                tracks.append("a")
        # Legacy x86 encoders have no streamhash muxer. Compare each mapped
        # stream separately so an absent or empty track cannot pass verification.
        if "a" in tracks:
            if len(info["audio"]) != len(result["audio"]):
                raise ValueError("Audio track count mismatch")
            tracks.remove("a")
            tracks.extend(f"a:{i}" for i in range(len(info["audio"])))
        for track in tracks:
            if packet_hash(src, track) != packet_hash(dst, track):
                raise ValueError("Stream copy could not be verified • " + track)
    result["encoder"] = enc
    return result
