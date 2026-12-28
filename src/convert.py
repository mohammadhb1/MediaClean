"""Independent, non-destructive conversion pipeline.

The queue owns publication order, cancellation and archive transactions. This
module validates and publishes one converted item or prepares disposable A/B
samples. Normal metadata cleaning never calls an encoder from here.
"""

import json
import tempfile
from pathlib import Path

from PIL import Image, ImageOps

import convert_codecs as codecs
import music
import rules
from common import Cancelled, check_signature, ctl


def size(n):
    return f"{n / 1048576:.2f} MiB" if n >= 1048576 else f"{n / 1024:.1f} KiB"


def folder_for(it, cfg, opt, root):
    name = it["rel"]
    stem = rules.safe_part(name.stem)
    target = root / (name.parent if cfg["keepTree"] else Path())
    if not target.resolve().is_relative_to(root.resolve()):
        raise ValueError("Invalid output folder")
    target.mkdir(exist_ok=True, parents=True)
    if not target.resolve(strict=True).is_relative_to(root.resolve()):
        raise ValueError("Invalid output folder")
    return target / (stem + "." + opt["format"])


def music_metadata(src, dst, cfg, transfer):
    """Report both sides of a tag transfer or intentional removal."""
    from worker import audio_summary, diff

    tags, special, warnings = music.read(src)
    covers = music.read_covers(src, strict=transfer)
    if transfer:
        music.writetags(dst, tags, covers, special)
    actual = music.read(dst)[0]
    written = music.read_covers(dst, strict=True)
    expected = covers if transfer else []
    if sorted(pic[0] for pic in written) != sorted(pic[0] for pic in expected):
        raise ValueError("Cover transfer failed • original retained")
    for k, values in (tags.items() if transfer else ()):
        dest = actual.get(k, actual.get("x:" + k, actual.get(k.removeprefix("x:"), [])))
        if sorted(dest) != sorted(values):
            warnings.append("Check tag: " + k)
    return dict(tags=tags, planned=actual, changes=diff(tags, actual), warnings=warnings,
                **audio_summary(actual, cfg, len(covers), len(written)))


def clean_converted(src, source, cfg, opt, directory):
    """Reuse the ordinary transaction and its independent metadata checks."""
    import worker

    requested = opt["metadata"]
    if requested not in ("profile", "deep"):
        return src, {}
    conf = dict(cfg, keepTree=False, skipClean=False, rename="", cleanNames=False, anonymize=False,
                zip=False, raster=False)
    if requested == "deep":
        conf.update(metadataMode="deep", tagSelection={}, strict=True, level=2)
    temp = worker.Session()
    idx = -source["id"]
    item = dict(source, path=src, size=src.stat().st_size, original=src, rel=Path(source["rel"].stem + src.suffix),
                type=opt["kind"], id=idx)
    root = directory / "checked"
    root.mkdir(exist_ok=True)
    try:
        row = temp.process(item, rules.profile(conf), root, False, idx, {}, typ=opt["kind"])
        detail = json.loads(temp.details[idx].read_text(encoding="utf-8"))
        return Path(row["output"]), detail
    finally:
        if idx in temp.details:
            temp.details[idx].unlink(missing_ok=True)


def _encode(it, cfg, opt, info, folder, sample=False):
    """Budget three attempts for bitrate targets; never publish an oversized result."""
    path = it["path"]
    dst = folder / ("render." + opt["format"])
    estimate = codecs.estimate(opt, info, path.stat().st_size)
    last_ratio = 1.
    for attempt in range(3):
        ctl.check()
        result = codecs.encode(path, dst, opt, info, last_ratio, sample)
        if not dst.is_file() or not dst.stat().st_size:
            raise ValueError("Empty conversion")
        tags = {}
        if opt["kind"] == it["type"] == "music":
            tags = music_metadata(path, dst, cfg, opt["metadata"] in ("transfer", "profile"))
        output, checked = clean_converted(dst, it, cfg, opt, folder)
        if checked:
            if tags:
                from worker import diff
                checked["tags"] = tags["tags"]
                checked["changes"] = diff(tags["tags"], checked.get("planned", {}))
                checked["inputCoverCount"] = tags["inputCoverCount"]
                if opt["metadata"] == "profile":
                    checked["warnings"] = list(dict.fromkeys(tags["warnings"] + checked["warnings"]))
            tags = checked
        size_out = output.stat().st_size
        if not opt["limit"] or size_out <= opt["limit"] or sample:
            result["estimated"] = estimate
            return output, result, tags
        if opt["kind"] == "image" or attempt == 2:
            break
        last_ratio *= min(.9, .92 * opt["limit"] / size_out)
        output.unlink()
    raise ValueError("Output exceeds target • increase size allowance or reduce dimensions")


def convert(it, cfg, opts, folder, mapping, move_unique):
    opt = codecs.options(opts)
    if it["type"] != opt["kind"] and not (it["type"] == "video" and opt["kind"] == "music"):
        raise ValueError("Selected format does not match the input type")
    path = it["path"]
    stat = path.stat()
    dest = folder_for(it, cfg, opt, folder)
    info = codecs.inspect(path, opt)
    ctl.tick("scan", .06)
    with tempfile.TemporaryDirectory(prefix=".mc-convert-", dir=dest.parent) as temp:
        output, result, entry = _encode(it, cfg, opt, info, Path(temp))
        ctl.tick("verify", .96)
        check_signature(output)
        final = path.stat()
        if (stat.st_size, stat.st_mtime_ns) != (final.st_size, final.st_mtime_ns):
            raise ValueError("Input modified during conversion")
        bytes_out = output.stat().st_size
        spec = dict(sourceBytes=stat.st_size, outputBytes=bytes_out, format=opt["format"].upper(),
                    codec=result["encoder"], width=result["width"], height=result["height"],
                    seconds=result["seconds"], metadata=opt["metadata"], estimate=result["estimated"],
                    targetBytes=opt["limit"])
        for k in ("rate", "fps", "audio", "video", "subtitles"):
            if k in result:
                spec[k] = result[k]
        warnings = list(entry.get("warnings", []))
        if info.get("motion"):
            warnings.append("First frame only • فقط تصویر نخست")
        if info.get("hdr") and opt["kind"] == "video" and opt["codec"] != "copy":
            warnings.append("Check HDR and color • رنگ و HDR بررسی شود")
        if info.get("alpha") and opt["format"] == "jpg":
            warnings.append("White background • پس‌زمینهٔ سفید")
        review = list(entry.get("inspection", {}).get("review", {}))
        if entry.get("status") == "review" and not warnings and not review:
            warnings.append("Review metadata after conversion")
        quality = f"{spec['format']}  ·  {result['encoder']}  ·  {size(stat.st_size)} → {size(bytes_out)}"
        status = "review" if warnings or review else "verified"
        idx = it["id"]
        target = move_unique(output, dest)
    basic = dict(id=idx, name=str(it["rel"]), type=opt["kind"], quality=quality, status=status,
                 conversion=spec)
    entry.update(**basic, destination=str(target), warnings=warnings)
    row = dict(**basic, size=stat.st_size, output=str(target), outputSize=bytes_out,
               note=" · ".join(warnings + review)[:300], remaining=len(review), reviewKeys=review)
    for k in ("inputCoverCount", "outputCoverCount", "urlSet", "authorUrlSet", "footerSet", "technicalNotes", "reasonCodes"):
        if k in entry:
            row[k] = entry[k]
    return row, entry


def _sample_pair(source, converted, opt, info, folder):
    """Only locally generated previews go to the mini viewer."""
    files = {}
    kind = opt["kind"]
    for key, path in (("before", source), ("after", converted)):
        if kind in ("image", "video"):
            if kind == "video":
                snap = folder / (key + ".png")
                time = min(info["seconds"] * .3, 1.)
                codecs.ff(["-ss", str(time), "-i", path, "-map", "0:V:0", "-frames:v", "1",
                           "-vf", "scale='min(iw,1920)':-1", "-f", "image2", "-update", "1", snap])
                path_to_load = snap
            else:
                path_to_load = path
            with Image.open(path_to_load) as file:
                image = ImageOps.exif_transpose(file)
                x, y = image.width // 2, image.height // 2
                crop = image.crop((max(x-260, 0), max(y-190, 0), min(x+260, image.width), min(y+190, image.height)))
                for postfix, pic in (("", image), ("Crop", crop)):
                    pic.thumbnail((1100, 900))
                    dest = folder / (key + postfix + ".png")
                    pic.convert("RGBA").save(dest, format="PNG")
                    files[key + postfix] = str(dest)
        if info.get("audio") and codecs.caps()["pack"] and (kind == "music" or opt["sound"] != "off"):
            wav = folder / (key + ".wav")
            codecs.ff(["-i", path, "-map", "0:a:0", "-vn", "-t", "6", "-ac", "2", "-ar", "44100",
                       "-c:a", "pcm_s16le", wav])
            files[key+"Audio"] = str(wav)
    return files


def _sample(session, it, cfg, opt):
    if getattr(session, "render_sample", None):
        session.render_sample.cleanup()
    session.render_sample = tempfile.TemporaryDirectory(prefix="sample-", dir=ctl.base)
    folder = Path(session.render_sample.name)
    source = it["path"]
    info = codecs.inspect(source, opt)
    output, result, _ = _encode(it, cfg, opt, info, folder, sample=True)
    files = _sample_pair(source, output, opt, info, folder)
    actual = output.stat().st_size
    return dict(name=str(it["rel"]), sourceBytes=source.stat().st_size, sampleBytes=actual,
                width=result["width"], height=result["height"], codec=result["encoder"],
                seconds=result["seconds"], sourceDuration=info["seconds"], files=files)


def handle(session, req, p, out):
    import worker

    op = req["op"]
    rows = [session.items[i] for i in req["ids"] if i in session.items]
    if op == "convertInfo":
        groups = {"music": [], "image": [], "video": []}
        errors = []
        for item in rows:
            ctl.check()
            try:
                typ = worker.media_type(item["path"])
                item["type"] = typ
                if typ in groups:
                    groups[typ].append(item["id"])
            except (OSError, ValueError) as exc:
                errors.append(str(item["rel"]) + " • " + str(exc))
        return out(event=op, groups=groups, capabilities=codecs.caps(),
                   errors=errors[:12], ignored=len(rows)-sum(map(len, groups.values())))
    if not rows:
        raise ValueError("No matching files")
    try:
        opt = codecs.options(req["convert"])
        if op == "convertSample":
            item = rows[0]
            cfg = worker.config_for(req, p, item, item["type"])
            return out(event=op, **_sample(session, item, cfg, opt))
        encoder = codecs.video_encoder(opt) if opt["kind"] == "video" else "copy" if opt["audioCopy"] else opt["format"]
    except Cancelled:
        raise
    except (OSError, ValueError, TimeoutError) as exc:
        return out(event="convertPlan", errors=1, issues=[str(exc)], encoder="")
    if op != "convertPlan":
        raise ValueError("Unsupported conversion action")

    bytes_in = sum(it["size"] for it in rows)
    estimate = 0
    known = 0
    issues = []
    errors = 0
    hdr = animation = alpha = remux = 0
    for it in rows:
        ctl.check()
        try:
            path = it["path"]
            check_signature(path)
            info = codecs.inspect(path, opt)
            n = codecs.estimate(opt, info, it["size"])
            estimate += n
            known += int(n > 0)
            hdr += int(info.get("hdr", False))
            animation += int(info.get("motion", False))
            alpha += int(info.get("alpha", False))
            if opt["kind"] == "video" and info["video"][0] in MOVIE_COPY[opt["format"]]:
                remux += 1
        except Cancelled:
            raise
        except Exception as exc:
            errors += 1
            if len(issues) < 10:
                issues.append(str(it["rel"]) + "  •  " + str(exc))
    mp3_mode = ""
    if opt["format"] == "mp3" and not opt["audioCopy"]:
        encoder = codecs.MUSIC["mp3"]
        if not opt["limit"] and not errors:
            mp3_mode = (f"V{codecs.mp3_vbr_level(opt['quality'])}  •  VBR" if opt["vbr"]
                        else f"{codecs.bitrate(opt, {})} kbps  •  CBR")
    out(event=op, count=len(rows), sourceBytes=bytes_in, estimate=estimate, known=known, errors=errors,
        mp3Mode=mp3_mode,
        issues=issues, hdr=hdr, animation=animation, alpha=alpha, remux=remux, encoder=encoder)


MOVIE_COPY = {"mp4": {"h264", "hevc", "av1", "mpeg4"}, "webm": {"vp9", "av1", "vp8"},
              "mkv": {"h264", "hevc", "av1", "mpeg4", "vp9", "vp8"}}

