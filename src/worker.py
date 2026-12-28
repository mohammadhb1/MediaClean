"""Local queue, independent inspection, dry runs and transactional publication."""

import csv
import io
import json
import os
import re
import shutil
import sys
import tempfile
import threading
import time
import zipfile
from contextlib import contextmanager
import uuid
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import archives
import audit
import music
import metadata
import pictures
import rules
import video
from common import (
    IMAGE,
    VERSION,
    Cancelled,
    check_signature,
    copyrange,
    ctl,
    digest,
    ff,
    kind,
    writejson,
)
from rules import safe_part

LOCK = threading.RLock()
OUTPUT_LOCK = threading.Lock()


def out(**kw):
    with OUTPUT_LOCK:
        sys.stdout.buffer.write(
            (json.dumps(kw, ensure_ascii=True, separators=(",", ":"), default=str) + "\n").encode(
                "ascii"
            )
        )
        sys.stdout.buffer.flush()


def publish_new(tmp, target):
    """Expose the completed file in one step without replacing an existing name.

    Staging is always inside the destination directory. Windows rename fails
    on a collision. POSIX rename would overwrite, so use an exclusive link
    there and let the staging directory clean up its own name.
    """
    if os.name == "nt":
        os.rename(tmp, target)
    else:
        os.link(tmp, target)


def move_unique(tmp, name):
    name = Path(name)
    for i in range(100000):
        ctl.check()
        target = name if not i else name.with_name(name.stem + f" ({i})" + name.suffix)
        try:
            publish_new(tmp, target)
        except FileExistsError:
            continue
        except PermissionError:
            # Windows can return ACCESS_DENIED for a directory or a locked
            # file at this name. Never retry a genuine folder access failure.
            if target.exists():
                continue
            raise
        return target
    raise ValueError("Too many filename conflicts")


def textread(path):
    if path.stat().st_size > 12 * 1024**2:
        raise ValueError("Sidecar over 12 MB")
    b = path.read_bytes()
    if b.startswith((b"\xff\xfe", b"\xfe\xff")):
        return b.decode("utf-16"), "utf-16"
    for enc in ["utf-8-sig" if b.startswith(b"\xef\xbb\xbf") else "utf8", "cp1256"]:
        try:
            return b.decode(enc), enc
        except UnicodeError:
            pass
    raise ValueError("Unknown text encoding")


def media_type(path, *, streams=None):
    if path.suffix.lower() in (".mp4", ".mov", ".m4v"):
        if streams is None:
            streams = video.probe(path)[0]
        if not any(s[1] == "Video" and not s[3] for s in streams):
            return "music"
    return kind(path)


def known(raw):
    return {k: v for k, v in raw.items() if not k.startswith(("System:", "ExifTool:", "Composite:"))}


def source_report(src, typ):
    if typ == "text":
        return {"text": [textread(src)[0]]}, {}, []
    if typ != "music":
        return {}, {}, []
    return music.read(src)


def media_edits(p, raw):
    edits = {}
    for tag, action in p.get("mediaFields", {}).items():
        if action == "remove":
            continue
        val = None
        if action == "keep":
            val = audit.qualified_value(raw, tag)
        else:
            val = action.removeprefix("=")
        if val is not None:
            edits[tag] = rules.clean_text(str(val), tag.split(":")[-1].lower(), p)
    return edits


def make_rel(item, cfg, fields):
    f = item["rel"]
    fold = f.parent if cfg["keepTree"] else Path()
    if cfg["cleanNames"]:
        fold = Path(*[safe_part(rules.clean_text(k, "filename", cfg)) for k in fold.parts])
    stem = f.stem
    if cfg["cleanNames"]:
        stem = rules.clean_text(stem, "filename", cfg)
    if cfg["anonymize"]:
        stem = uuid.uuid4().hex[:18]
    elif cfg["rename"] and item["type"] != "text":
        fmt = cfg["rename"]
        for name, value in {
            **{k: " • ".join(v) for k, v in fields.items()},
            "stem": stem,
            "index": str(item["id"]).zfill(3),
        }.items():
            fmt = fmt.replace("{" + name + "}", value)
        if not re.search(r"{[^}]+}", fmt) and fmt.strip():
            stem = fmt
    return fold / (safe_part(stem) + f.suffix)


def diff(before, after):
    return {
        "removed": [k for k in before if k not in after],
        "changed": [k for k, v in before.items() if k in after and v != after[k]],
        "added": [k for k in after if k not in before],
    }


def metadata_diff(before, after):
    """Display a rewritten ID3v2 field once, even across ID3 minor versions."""
    changes = diff(known(before), known(after))
    moved = {}
    merged = {}
    added = set(changes["added"])
    final_id3 = {k.split(":")[-1]: k for k in after if k.startswith("ID3v2_") and k.count(":") == 1}
    for old in changes["removed"]:
        if old.startswith("ID3v2_"):
            new = next((g + old.split(":", 1)[1] for g in ("ID3v2_4:", "ID3v2_3:")
                        if g + old.split(":", 1)[1] in added), None)
            if new in added:
                moved[old] = new
                added.remove(new)
                if before[old] != after[new]:
                    changes["changed"].append(new)
        elif old.startswith("ID3v1:"):
            new = final_id3.get(old.split(":")[-1])
            if new:
                merged[old] = new
    changes["migrated"] = moved
    changes["consolidated"] = merged
    changes["removed"] = [k for k in changes["removed"] if k not in moved and k not in merged]
    changes["added"] = [k for k in changes["added"] if k in added]
    return changes


def audio_summary(tags, cfg, original_count, output_count):
    return dict(
        inputCoverCount=original_count,
        outputCoverCount=output_count,
        authorUrlSet=bool(cfg["link"]) and tags.get("woar") == [cfg["link"]],
        urlSet=bool(cfg["link"]) and tags.get("url") == [cfg["link"]],
        footerSet=any(rules.has_footer(v, cfg) for v in tags.get("lyrics", [])),
    )


def source_folder(it):
    # Paths visible in a flattened queue may come from unrelated directories.
    original = it["original"]
    return (
        original.parent if it["path"] == original else original,
        str(it["rel"].parent).casefold(),
    )


def update_references(text, names, cue=False):
    """Rewrite each original path exactly once (A -> B, B -> C)."""
    if not names:
        return text

    def replace(m):
        name = m["quoted"] or m["bare"]
        new = names.get(name.casefold())
        if not new or new == name:
            return m[0]
        quoted = m["quoted"] is not None or (cue and " " in new)
        return m["lead"] + ('"' + new + '"' if quoted else new) + m["end"]

    pattern = (
        r'(?im)^(?P<lead>[ \t]*FILE[ \t]+)(?:"(?P<quoted>[^"\r\n]+)"|(?P<bare>\S+))'
        r'(?P<end>[ \t]+[^\r\n]+)'
        if cue else
        r'(?m)^(?P<lead>[ \t]*)(?:"(?P<quoted>[^"\r\n]+)"|(?P<bare>[^#\r\n][^\r\n]*?))'
        r'(?P<end>[ \t]*)(?=\r?$)'
    )
    return re.sub(pattern, replace, text)


def config_for(req, p, item, typ):
    policy = req.get("byType", {}).get(typ, {})
    patch = req.get("overrides", {}).get(str(item["id"]), {})
    # Use the editable profile until the final mode is known. A normalized
    # Remove/Deep profile has intentionally discarded its inactive custom rules.
    general = p
    if "cfg" in req and p.get("metadataMode", "custom") != "custom":
        general = {**rules.DEFS, **req["cfg"]}
    base = {**general, **policy}
    cfg = {**base, **patch, "zip": p["zip"]}
    for field in ("fields", "mediaFields"):
        cfg[field] = {**base.get(field, {}), **patch.get(field, {})}
    # The bulk editor submits the full list of checked exceptions. Clearing
    # every checkbox must also clear prior row-specific exceptions.
    if "metadataMode" in patch and "tagSelection" not in patch:
        cfg["tagSelection"] = {}
    # Only a scan of the current selection may supply repeated lines.
    cfg.pop("commonLines", None)
    return rules.profile(cfg)


def common_promos(items, req, p):
    """Count independent files, not repeated choruses within one song."""
    if not (p.get("smartCommon") or req.get("cfg", {}).get("smartCommon") or any(
        v.get("smartCommon")
        for group in ("byType", "overrides") for v in req.get(group, {}).values()
    )):
        return []
    counts = Counter()
    for item in items:
        ctl.check()
        src = item["path"]
        try:
            typ = media_type(src)
            cfg = config_for(req, p, item, typ)
            if not cfg.get("smartCommon"):
                continue
            if typ == "music":
                tags = music.read(src)[0]
            elif typ == "text" and src.suffix.lower() in (".lrc", ".txt") and cfg["side"] == "clean":
                tags = {"lyrics": [textread(src)[0]]}
            else:
                continue
            candidates = set()
            for key in ("lyrics", "syncedlyrics"):
                for block in tags.get(key, []):
                    for line in block.splitlines():
                        line = line[len(rules.time_prefix(line, key)):].strip()
                        if 0 < len(line) <= 400 and rules.is_promo(line):
                            candidates.add(line)
            for line in candidates:
                if line in counts or len(counts) < 20000:
                    counts[line] += 1
        except Cancelled:
            raise
        except Exception:
            # The regular processing pass reports all per-file read failures.
            continue
    return [line for line, count in counts.most_common(2048) if count >= 2]


class Session:
    def __init__(self):
        self.items = {}
        self.idx = 0
        self.keys = set()
        self.summaries = {}
        self.details = {}
        self.last_ids = []
        self.run_id = 0
        self.published = {}
        self.output_details = {}
        self.previews = {}
        self.archive_entries = {}
        self.extractions = Counter()
        self.thumbnails = {}
        self.import_failures = self.import_skipped = 0
        self.token = uuid.uuid4().hex

    def add(self, paths, cfg, pw=""):
        batch = []
        errors = []
        rejected = []

        def insert(path, rel, original):
            key = (str(original).casefold(), str(rel).casefold())
            if key in self.keys:
                if path != original:
                    path.unlink(missing_ok=True)
                return
            k = kind(path)
            if k == "other":
                rejected.append("Skipped: " + str(rel))
                return
            self.idx += 1
            item = {
                "id": self.idx,
                "rel": rel,
                "type": k,
                "size": path.stat().st_size,
                "original": original,
            }
            batch.append({**item, "path": path})
            self.items[self.idx] = {**item, "path": path, "key": key}
            self.keys.add(key)
            if path != original:
                self.extractions[path.parent] += 1
            if len(batch) >= 150:
                out(event="items", rows=batch)
                batch.clear()

        def one(src, rel):
            if kind(src) == "archive":
                if re.search(r"(?i)\.part0*(?:[2-9]|\d\d+)\.rar$", src.name):
                    return
                source_key = (src.resolve(), str(rel).casefold())
                stat = src.stat()
                stamp = (stat.st_size, stat.st_mtime_ns)
                old_stamp, keys = self.archive_entries.get(source_key, (None, set()))
                if old_stamp == stamp and keys and keys <= self.keys:
                    return
                if old_stamp and old_stamp != stamp and not keys.isdisjoint(self.keys):
                    raise ValueError("Archive changed. Remove its old entries before adding it again.")
                t = Path(tempfile.mkdtemp(dir=ctl.base))
                try:
                    entries = list(archives.unpack(src, pw, cfg, t))
                    if not entries:
                        raise ValueError("No readable archive members")
                    member_keys = set()
                    for path, f in entries:
                        if path is None:
                            rejected.append("Skipped: " + str(f))
                        else:
                            sub = rel.with_suffix("") / f
                            insert(path, sub, src)
                            member_keys.add((str(src).casefold(), str(sub).casefold()))
                    self.archive_entries[source_key] = stamp, member_keys
                finally:
                    if not self.extractions[t]:
                        shutil.rmtree(t, ignore_errors=True)
            else:
                insert(src, rel, src)

        for s in paths:
            src = Path(s).absolute()
            try:
                if src.is_dir():
                    for base, dirs, files in os.walk(src, followlinks=False):
                        ctl.check()
                        dirs[:] = [
                            d
                            for d in dirs
                            if d != "Metadata Cleaned"
                            and not d.startswith(".mc-")
                            and not (Path(base) / d).is_symlink()
                            and not getattr(os.path, "isjunction", lambda s: False)(Path(base) / d)
                        ]
                        for name in sorted(files):
                            f = Path(base) / name
                            if f.is_symlink():
                                continue
                            try:
                                one(f, f.relative_to(src.parent))
                            except Cancelled:
                                raise
                            except Exception as e:
                                errors.append(f.name + " · " + str(e))
                elif src.is_file():
                    one(src, Path(src.name))
                else:
                    raise ValueError("File not found")
            except Cancelled:
                raise
            except Exception as e:
                errors.append(src.name + " · " + str(e))
        if batch:
            out(event="items", rows=batch)
        self.import_failures = len(errors)
        self.import_skipped = len(rejected)
        errors.extend(rejected)
        if errors:
            out(
                event="notice",
                message="\n".join(errors[:24]) + (" … " + str(len(errors)) if len(errors) > 24 else ""),
            )

    def drop(self, ids):
        for i in ids:
            x = self.items.pop(i, None)
            if not x:
                continue
            self.keys.discard(x["key"])
            if x["path"] != x["original"]:
                directory = x["path"].parent
                x["path"].unlink(missing_ok=True)
                self.extractions[directory] -= 1
                if not self.extractions[directory]:
                    self.extractions.pop(directory)
                    shutil.rmtree(directory, ignore_errors=True)
            self.summaries.pop(i, None)
            self.published.pop(i, None)
            for table in (self.details, self.previews, self.output_details, self.thumbnails):
                if i in table:
                    table.pop(i).unlink(missing_ok=True)
        self.last_ids = [i for i in self.last_ids if i in self.items]
        self.archive_entries = {k:v for k,v in self.archive_entries.items() if not self.keys.isdisjoint(v[1])}
        if not self.items:
            self.import_failures = self.import_skipped = 0

    @contextmanager
    def item_for_request(self, req):
        i = req["id"]
        item = self.items[i]
        if req.get("source") != "output":
            yield item
            return
        row = self.published.get(i, {})
        if not row.get("output"):
            raise ValueError("No published result for this file")
        target = Path(row["output"])
        if not row.get("member"):
            yield {**item, "path": target}
            return
        # A ZIP name never determines the filesystem location.
        member = Path(row["member"]).as_posix()
        with tempfile.TemporaryDirectory(dir=ctl.base) as tmp:
            path = Path(tmp) / ("media" + Path(member).suffix.lower())
            with zipfile.ZipFile(target) as z, path.open("xb") as dst:
                entry = z.getinfo(member)
                if entry.file_size != row.get("outputSize", entry.file_size):
                    raise ValueError("Archive member changed")
                if entry.file_size > shutil.disk_usage(tmp).free - 32 * 1024**2:
                    raise ValueError("Insufficient temporary disk space")
                if entry.flag_bits & 1:
                    if not req.get("password"):
                        raise ValueError("Password required")
                    archives.seven_out(target, member, entry.file_size, req["password"], dst)
                else:
                    with z.open(entry) as stream:
                        copyrange(stream, dst, entry.file_size)
            yield {**item, "path": path}

    def remember_preview(self, i, name):
        path = Path(name)
        old = self.thumbnails.pop(i, None)
        if old and old != path:
            old.unlink(missing_ok=True)
        self.thumbnails[i] = path
        while len(self.thumbnails) > 24:
            self.thumbnails.pop(next(iter(self.thumbnails))).unlink(missing_ok=True)

    def info(self, req, p):
        with self.item_for_request(req) as item:
            self.describe(req, item)

    def describe(self, req, item):
        src = item["path"]
        n = req.get("coverIndex", 0)
        check_signature(src)
        probe = video.probe(src) if kind(src) == "video" else None
        k = media_type(src, streams=probe[0] if probe else None)
        item["type"] = k
        tags, source_info, notes = source_report(src, k)
        info = {
            "id": item["id"],
            "source": req.get("source", "input"),
            "kind": k,
            "readerBackend": {"music": "Mutagen", "image": "Pillow", "video": "FFmpeg"}.get(k, "Text"),
            "fields": tags,
            "damagedChannel": bool(source_info.get("damaged_channel")),
            "notes": notes,
            "count": 0,
            "picture": "",
            "index": n,
            "spec": "",
        }
        # Selecting a row loads a preview, not a deep metadata scan. Only display
        # the last completed audit for this row.
        index = self.published if info["source"] == "output" else self.summaries
        row = index.get(item["id"], {})
        if "auditBackend" in row:
            info.update({key: row[key] for key in ("auditBackend", "limitedAudit", "auditReason")})
        try:
            if k == "music":
                pics = music.read_covers(src)
                info["count"] = len(pics)
                try:
                    a = music.mutagen.File(src)
                    if a is not None:
                        info["spec"] = a.info.pprint()
                except (music.MutagenError, OSError, ValueError) as exc:
                    # An optional bitrate probe must not hide a readable cover.
                    notes.append(str(exc))
                if pics:
                    n = n % len(pics)
                    b = pics[n][0]
                    info["index"] = n
                    with pictures.Image.open(io.BytesIO(b)) as im:
                        info["coverFormat"] = im.format
                        info["coverInfo"] = (
                            f"{im.width} × {im.height}    {im.format}    {len(b) // 1024} KB"
                        )
                    info["picture"] = pictures.preview(str(src) + str(n), b)
            elif k == "image":
                with pictures.Image.open(src) as im:
                    info["spec"] = (
                        f"{im.width} × {im.height}   {im.mode}   {im.format}   ×{getattr(im, 'n_frames', 1)}"
                    )
                info["picture"] = pictures.preview(src)
            elif k == "video":
                streams, duration = probe
                info["spec"] = f"{duration:.1f} s  " + " / ".join(s[2] for s in streams)
                thumb = ctl.base / ("thumbnail-" + str(item["id"]) + ".bmp")
                ff(
                    [
                        "-y", "-i",
                        src,
                        "-map",
                        "0:V:0",
                        "-frames:v",
                        "1",
                        "-vf",
                        "scale=400:-1",
                        "-f",
                        "image2",
                        "-update",
                        "1",
                        thumb,
                    ],
                    seconds=40,
                )
                info["picture"] = str(thumb)
        except Exception as exc:
            notes.append(str(exc))
        if info["picture"]:
            self.remember_preview(item["id"], info["picture"])
        out(event="info", **info)

    def process(self, it, p, root, dry, order, mapping, *, typ=None, inspect=False):
        src = it["path"]
        idx = it["id"]
        check_signature(src)
        ctl.tick("scan", 0.02)
        start_stat = src.stat()
        k = typ or media_type(src)
        it["type"] = k
        mode = p["metadataMode"]
        keep_all = mode == "keep"
        before = {}
        after = {}
        warnings = []
        technical = []
        tags = {}
        values = {}
        special = {}
        covers = []
        origcovers = []
        quality = ""
        edits = {}
        local_text = False
        scope = {}
        if k != "text":
            before, scope = audit.scan(src, k, p["level"])
            if scope["limitedAudit"]:
                warnings.append(audit.limitation(scope))
            p = metadata.effective(p, k, before)
            if k in ("video", "image") and scope["auditBackend"] != "ExifTool":
                local_text = True
                requested = set(p.get("mediaFields", {}))
                unsupported = requested - audit.fallback_keys(src.suffix.lower())
                if unsupported or (keep_all and "remove" in p.get("mediaFields", {}).values()):
                    if not dry:
                        raise ValueError("Selected visual metadata cannot be verified without ExifTool.")
                    warnings.append("Selected visual metadata requires ExifTool.")
            if k == "music":
                tags, values, special, notes = metadata.plan_music(src, it["rel"].stem, p)
                if (p["signature"] and p["link"] and p["authorUrlTag"] and not p["urlTag"]
                        and not special["author_url"]):
                    notes.append("Author's URL is unavailable for this format. Select the channel URL instead.")
                origcovers = music.read_covers(
                    src, strict=not keep_all and p["cover"] != "remove", audit_tags=before
                )
                special["cover_types"] = [int(pic[2]) for pic in origcovers]
                for k0, suffixes in [
                    ("lyrics", (":UnsyncedLyrics", ":Lyrics", ":UnsynchronizedLyrics")),
                    ("syncedlyrics", (":SynchronizedLyrics",)),
                ]:
                    if (
                        not keep_all and not tags.get(k0)
                        and p["fields"].get(k0, "keep") == "keep"
                        and any(t.endswith(suffixes) and v for t, v in before.items())
                    ):
                        raise ValueError("Cannot safely preserve " + k0)
                if not dry:
                    if keep_all:
                        covers = origcovers if p["cover"] == "keep" else []
                    else:
                        covers, w = pictures.artwork(origcovers, p)
                        warnings.extend(w)
                    if p["cover"] == "keep" and len(covers) != len(origcovers):
                        raise ValueError("Artwork count changed. Output rejected.")
                warnings.extend(notes)
            else:
                edits = {} if keep_all else media_edits(p, before)
        else:
            if p["side"] == "skip":
                if inspect:
                    return {"id": idx, "name": str(it["rel"]), "warnings": ["Sidecar excluded"]}
                return {"status": "skipped", "note": "Sidecar excluded"}
            text, enc = textread(src)
            tags = {"text": [text]}
            if p["side"] == "clean":
                key = "lyrics" if src.suffix.lower() in (".lrc", ".txt") else "text"
                if key == "lyrics":
                    warnings.extend(rules.lyric_warnings({key: [text]}, p))
                text = rules.clean_text(text, key, p)
                if key == "lyrics":
                    text = rules.signature(text, p)
            if not keep_all and src.suffix.lower() in (".cue", ".m3u", ".m3u8"):
                text = update_references(
                    text, mapping.get(source_folder(it), {}), src.suffix.lower() == ".cue"
                )
            values = {"text": [text]}
        rel = make_rel(it, p, values)
        root = root.resolve()
        dest = root / rel
        # Serialise the existence check and directory creation. Under Windows
        # concurrent mkdir while resolving a missing target can retain a \\?\
        # namespace prefix on one path only. Final name reservation uses xb.
        with LOCK:
            if not dest.parent.resolve().is_relative_to(root):
                raise ValueError("Destination outside output root")
            if not dry:
                dest.parent.mkdir(exist_ok=True, parents=True)
                if not dest.parent.resolve(strict=True).is_relative_to(root):
                    raise ValueError("Destination outside output root")
        if dry:
            with LOCK:
                names = mapping.setdefault("reserved", set())
                for i in range(100000):
                    candidate = rel if not i else rel.with_name(rel.stem + f" ({i})" + rel.suffix)
                    if str(candidate).casefold() not in names and (p["zip"] or not (root / candidate).exists()):
                        rel = candidate
                        names.add(str(rel).casefold())
                        break
                else:
                    raise ValueError("Too many filename conflicts")
                if k != "text":
                    mapping.setdefault(source_folder(it), {})[it["rel"].name.casefold()] = rel.name
        entry = {
            **scope,
            "id": idx,
            "name": str(it["rel"]),
            "type": k,
            "metadataMode": mode,
            "before": before,
            "tags": tags,
            "planned": values or edits,
            "changes": diff(tags, values),
            "destination": str(rel),
            "warnings": warnings,
            "technicalNotes": technical,
        }
        summary = dict(
            **scope,
            id=idx,
            metadataMode=mode,
            name=str(it["rel"]),
            size=it["size"],
            tags=len(known(before)),
            changed=sum(len(v) for v in entry["changes"].values()),
            cover=bool(k == "music" and origcovers),
            lyrics=bool(tags.get("lyrics") or tags.get("syncedlyrics")),
            gps=any("gps" in t.lower() for t in before),
        )
        if dry:
            entry["inspection"] = audit.classified(
                before, values or edits, k == "music" and p["cover"] != "remove"
            )
            if keep_all:
                removed = set(tags) - set(values)
                if k == "music" and p["cover"] == "remove" and origcovers:
                    removed.add("cover")
                if k in ("image", "video"):
                    removed = {key for key, action in p["mediaFields"].items() if action == "remove"}
                entry["plannedRemovalCandidates"] = sorted(removed)
                retained = entry["inspection"]["kept"]
                review = entry["inspection"]["review"]
                for key in list(review):
                    if not any(audit.matches_tag(tag, key) for tag in removed):
                        retained[key] = review.pop(key)
            else:
                entry["plannedRemovalCandidates"] = list(entry["inspection"]["review"])
            if k == "music":
                warnings.extend(rules.residual_warnings(values, p))
                count = len(origcovers)
                if p["cover"] == "remove":
                    count = 0
                elif p["cover"] == "add":
                    count += 1
                elif p["cover"] == "replace":
                    count = 1 + sum(pic[2] != 3 for pic in origcovers)
                overview = audio_summary(values, p, len(origcovers), count)
                summary.update(overview)
                entry.update(overview)
            elif k == "text" and p["side"] == "clean":
                warnings.extend(rules.residual_warnings({key: [text]}, p))
            if inspect:
                return entry
            if scope.get("limitedAudit"):
                entry["reasonCodes"] = summary["reasonCodes"] = ["limited_audit"]
            return self.record(
                idx,
                entry,
                {**summary, "status": "preview", "note": " · ".join(warnings)[:300],
                 "candidates": len(entry["plannedRemovalCandidates"])},
            )
        if shutil.disk_usage(dest.parent).free < it["size"] + 1024 * 1024:
            raise ValueError("Insufficient disk space")
        if scope.get("limitedAudit") and (p["strict"] or mode == "deep"):
            raise ValueError("Strict verification unavailable. " + audit.limitation(scope))
        with tempfile.TemporaryDirectory(prefix=".mc-", dir=dest.parent) as temp:
            tmp = Path(temp) / ("output" + src.suffix)
            ctl.tick("clean", 0.21)
            if keep_all:
                quality = metadata.preserve(
                    src, tmp, k, p, before, tags, values, covers, origcovers, special
                )
            elif k == "music":
                quality = music.write(src, tmp, p, values, special, covers)
                if "audioFrames" in special:
                    entry["audioFrames"] = summary["audioFrames"] = special["audioFrames"]
            elif k == "image":
                quality = pictures.strip(src, tmp, p)
            elif k == "video":
                quality, notes = video.clean(src, tmp, p, container_text=edits if local_text else None)
                warnings.extend(notes)
            else:
                if text == tags["text"][0]:
                    shutil.copyfile(src, tmp)
                else:
                    tmp.write_bytes(text.encode(enc))
                quality = "text"
                if tmp.read_bytes().decode(enc) != text:
                    raise ValueError("Text encoding changed")
                if p["side"] == "clean":
                    warnings.extend(rules.residual_warnings({key: [text]}, p))
            if edits:
                original_video = music.streamid(tmp, "V") if k == "video" else None
                if local_text:
                    if any(any(c in v for c in "\r\n\0") for v in edits.values()):
                        raise ValueError("Single-line metadata value required")
                    if k == "image":
                        pictures.write_png_text(tmp, edits)
                else:
                    audit.assign(tmp, edits)
                if (
                    k == "image"
                    and not p.get("raster")
                    and pictures.pixels(src) != pictures.pixels(tmp)
                ):
                    raise ValueError("Edit affects image")
                if (
                    k == "video"
                    and any(s[1] == "Audio" for s in video.probe(src)[0])
                    and music.streamid(src, "a") != music.streamid(tmp, "a")
                ):
                    raise ValueError("Metadata edit affects audio")
                if k == "video" and original_video != music.streamid(tmp, "V"):
                    raise ValueError("Edit affects video")
            if k == "image" and src.suffix.lower() in (".png", ".apng"):
                pictures.verify_png_color(src, tmp)
            if k != "text" and not tmp.stat().st_size:
                raise ValueError("Empty output")
            ctl.tick("audit", 0.87)
            if k != "text":
                if "verified_audit" in special:
                    after = special["verified_audit"]
                else:
                    after, checked = audit.scan(tmp, k, p["level"], reason=scope["auditReason"])
                    if checked["limitedAudit"] and (p["strict"] or mode == "deep"):
                        raise ValueError("Incomplete output verification. " + audit.limitation(checked))
                    if checked != scope:
                        if edits:
                            raise ValueError("Selected visual metadata could not be verified after writing.")
                        if checked["limitedAudit"]:
                            warnings.append(audit.limitation(checked))
                        scope = checked
                        summary.update(scope)
                        entry.update(scope)
                if mode == "deep" and k in {"image", "video"} and scope["auditBackend"] == "ExifTool":
                    # Cross-check supported layouts for extra chunks, trailers and
                    # stream user data that a tag-only pass may miss.
                    import visual_audit
                    layout = visual_audit.inspect(tmp, k)
                    if layout is not None:
                        after.update({key: value for key, value in layout.items()
                                      if key.startswith(("Pillow:", "FFmetadata:"))})
                        technical.append("MediaClean • " + layout["File:FileType"] + " • structural audit")
                if k in {"image", "video"}:
                    for name, action in p.get("mediaFields", {}).items():
                        if action == "remove" and any(audit.matches_tag(name, key) and str(value).strip()
                                                       for key, value in after.items()):
                            raise ValueError("Metadata removal failed: " + name)
                if not any(t.endswith(":FileType") for t in after):
                    raise ValueError("Unidentified output")
                for tag, val in edits.items():
                    actual = audit.qualified_value(after, tag)
                    if actual is None and val == "":
                        continue
                    if actual is None or str(val) != str(actual):
                        raise ValueError("Metadata round-trip failed: " + tag)
                    warnings.extend(rules.residual_warnings({tag.split(":")[-1].lower(): [str(actual)]}, p))
            groups = audit.classified(
                after, values or edits, bool(covers),
                verified_mp3_input=before if k == "music" and src.suffix.lower() == ".mp3"
                and quality in ("audio identical", "file identical") else None,
                verified_aac_input=before if k == "music" and src.suffix.lower() == ".aac"
                and quality in ("audio identical", "file identical") else None,
            )
            got = {}
            if k == "music":
                got = special["verified_tags"]
                if quality != "file identical":
                    music.verify_cover_count(after, len(covers))
                overview = audio_summary(got, p, len(origcovers), len(covers))
                summary.update(overview)
                entry.update(overview)
                warnings.extend(rules.residual_warnings(got, p))
                if "MPEG:Encoder" in groups["technical"] and audit.known_lame_header(
                    groups["technical"]["MPEG:Encoder"]
                ):
                    technical.append("MPEG:Encoder • LAME • unchanged audio header")
                for name in set(got) - set(values):
                    if name.removeprefix("x:") not in values:
                        warnings.append("Additional audio tag: " + name)
            metadata.verify_policy(mode, k, before, after, groups, got, values, covers)
            if any(
                re.search(
                    r"(?i)(GPSLatitude|GPSLongitude|CameraSerialNumber|OwnerName|LocationInformation)$",
                    name,
                )
                for name in groups["review"]
            ):
                raise ValueError("Residual personal metadata. Output rejected.")
            s = src.stat()
            if s.st_size != start_stat.st_size or s.st_mtime_ns != start_stat.st_mtime_ns:
                raise ValueError("Input modified during operation")
            ctl.check()
            if p["keepDate"]:
                os.utime(tmp, ns=(s.st_atime_ns, s.st_mtime_ns))
            status = "review" if groups["review"] or warnings else "verified"
            if quality == "re-encoded / changed":
                warnings.append("Image has been re-encoded by request")
                status = "review"
            if k == "text" and status != "review":
                status = "sidecar"
            if p.get("strict") and status == "review":
                raise ValueError(
                    "Review required. Output blocked by strict mode: "
                    + ", ".join([*groups["review"], *warnings])[:560]
                )
            if (
                p["skipClean"]
                and status == "verified"
                and src == it["original"]
                and it["size"] == tmp.stat().st_size
                and digest(src) == digest(tmp)
                and not (p["zip"] or p["rename"] or p["anonymize"] or p["cleanNames"])
            ):
                status = "unchanged"
                target = src
            else:
                target = move_unique(tmp, dest)
            if k == "music":
                entry["verifiedTags"] = got
                entry["changes"] = diff(tags, got)
            entry.update(
                after=after,
                inspection=groups,
                metadataDiff=metadata_diff(before, after),
                quality=quality,
                status=status,
                destination=str(target),
            )
            codes = []
            if scope.get("limitedAudit"):
                codes.append("limited_audit")
            if any(v.startswith("MPEG:Encoder") for v in technical):
                codes.append("audio_encoder_preserved")
            if mode != "custom" and not scope.get("limitedAudit"):
                codes.append({"deep": "deep_verified", "remove": "metadata_removed", "balanced": "metadata_removed",
                              "keep": "metadata_retained"}[mode])
            if groups["review"]:
                codes.append("unverified_metadata")
            if warnings:
                codes.append("review_warnings")
            entry["reasonCodes"] = codes
            summary.update(
                output=str(target),
                outputSize=target.stat().st_size,
                reasonCodes=codes,
                status=status,
                quality=quality,
                remaining=len(groups["review"]),
                reviewKeys=list(groups["review"]),
                technicalNotes=technical,
                note=" · ".join([*warnings, *groups["review"], *technical])[:300],
            )
            if it["type"] != "text":
                with LOCK:
                    mapping.setdefault(source_folder(it), {})[it["rel"].name.casefold()] = target.name
            return self.record(idx, entry, summary)

    def record(self, idx, entry, summary):
        # A failed publication must never wipe the previous successful report.
        f = ctl.base / f"{self.token}-{self.run_id}-{idx}.json"
        writejson(f, entry)
        self.details[idx] = f
        if summary["status"] == "preview":
            old = self.previews.get(idx)
            self.previews[idx] = f
            if old and old != f:
                old.unlink(missing_ok=True)
        return summary

    def publish(self, ids):
        for i in ids:
            row = self.summaries.get(i, {})
            if row.get("output") and i in self.details:
                self.published[i] = dict(row)
                old = self.output_details.get(i)
                self.output_details[i] = self.details[i]
                if old and old != self.details[i]:
                    old.unlink(missing_ok=True)

    def batch(self, req, p):
        ids = list(dict.fromkeys(req.get("ids", self.items)))
        op = req["op"]
        if not ids:
            raise ValueError("No files")
        items = [self.items[i] for i in ids]
        self.last_ids = []
        self.run_id += 1
        root = Path(req.get("out") or (items[0]["original"].parent / "Metadata Cleaned")).absolute()
        dry = op in ("dry", "dups")
        if not dry:
            if p["zip"] and self.import_failures and (p["strict"] or any(
                config_for(req, p, it, it.get("type", ""))["strict"] for it in items
            )):
                raise ValueError("Batch incomplete. Input read errors prevent strict ZIP publication.")
            root.mkdir(parents=True, exist_ok=True)
        # Resolve short Windows paths before the first worker creates its
        # subdirectories. Otherwise concurrent lookups can mix 8.3 and long
        # forms and incorrectly fail containment checks or ZIP-relative names.
        root = root.resolve()
        zipped = p["zip"] and not dry
        storage = tempfile.TemporaryDirectory(prefix=".mc-zip-", dir=root) if zipped else None
        folder = Path(storage.name) / "batch" if zipped else root
        if zipped:
            folder.mkdir()
        totals = sum(max(it["size"], 65536) for it in items)
        completed_weight = 0
        active_weights = {}
        last_progress = 0.0
        mapping = {}
        stats = {}
        seen = {}
        seen_files = {}
        finished = 0
        published = False
        started = set()

        def work(it):
            nonlocal finished, completed_weight
            i = it["id"]
            started.add(i)
            weight = max(it["size"], 65536)

            def progress(stage, pct):
                nonlocal last_progress
                now = time.monotonic()
                with LOCK:
                    if pct < 1:
                        active_weights[i] = weight * pct
                    if now - last_progress < 0.08 and finished < len(ids):
                        return
                    last_progress = now
                    overall = (completed_weight + sum(active_weights.values())) / totals
                    done = finished
                out(event="progress", id=i, stage=stage, part=pct,
                    overall=(0.97 if zipped else 1) * overall, done=done, count=len(ids))

            ctl.ctx.progress = progress
            self.details.pop(i, None)
            try:
                ctl.check()
                check_signature(it["path"])
                typ = media_type(it["path"])
                it["type"] = typ
                cfg = config_for(req, p, it, typ)
                if cfg.get("smartCommon"):
                    cfg["commonLines"] = common
                if op == "dups":
                    progress("scan", 0.2)
                    full = digest(it["path"])
                    h = music.audioid(it["path"]) if typ == "music" else full
                    with LOCK:
                        first = seen.setdefault((typ, h), i)
                        exact = seen_files.setdefault(full, i)
                    st = "duplicate" if exact != i else "sameAudio" if first != i else "unique"
                    row = {"status": st, "hash": h, "note": "#" + str(exact if exact != i else first)}
                elif op == "convert":
                    import convert
                    row, entry = convert.convert(it, cfg, req["convert"], folder, mapping, move_unique)
                    if row.get("output"):
                        result = Path(row["output"])
                        row["outputSize"] = result.stat().st_size
                    if entry is not None:
                        self.record(i, entry, row)
                else:
                    row = self.process(it, cfg, folder, dry, i, mapping, typ=typ)
                row["type"] = typ
                row["signature"] = bool(cfg["signature"])
            except Cancelled:
                row = {"status": "cancelled"}
            except Exception as exc:
                row = {"status": "error", "note": str(exc) or type(exc).__name__}
            with LOCK:
                active_weights.pop(i, None)
                completed_weight += weight
                finished += 1
                row.update(id=i, name=str(it["rel"]), runId=self.run_id, operation=op)
                self.summaries[i] = row
                stats[row["status"]] = stats.get(row["status"], 0) + 1
            if not zipped:
                self.publish([i])
            # Never leak a staging path to the UI. Only the published ZIP
            # replaces the previous saved result, after all files succeed.
            if not zipped or not row.get("output"):
                out(event="row", row=row)
            progress("finish", 1)

        try:
            common = [] if op == "dups" else common_promos(items, req, p)
            n = 1 if p["low"] or op == "dups" else max(1, min(6, int(p["threads"])))
            with ThreadPoolExecutor(n) as ex:
                for side in [False, True]:
                    pending = {}
                    for it in items:
                        if (it["type"] == "text") != side:
                            continue
                        ctl.check()
                        if len(pending) >= n * 2:
                            f = next(as_completed(pending))
                            f.result()
                            pending.pop(f)
                        pending[ex.submit(work, it)] = it
                    for f in as_completed(pending):
                        f.result()
            ctl.check()
            archive = ""
            if zipped:
                if stats.get("error") or stats.get("cancelled") or not any(folder.rglob("*.*")):
                    raise ValueError("Batch incomplete. No ZIP published. See rows and retry.")
                tmp = Path(storage.name) / "out.zip"
                out(
                    event="progress",
                    id=ids[-1],
                    stage="zip",
                    overall=0.99,
                    part=0,
                    done=finished,
                    count=len(ids),
                )
                archives.build_zip(folder, tmp, req.get("zipPassword", ""))
                ctl.check()
                archive = str(move_unique(tmp, root / "MediaClean.zip"))
                published = True
                for i in ids:
                    row = self.summaries[i]
                    if row.get("output"):
                        member = str(Path(row["output"]).relative_to(folder))
                        row.update(output=archive, member=member)
                        detail = json.loads(self.details[i].read_text(encoding="utf8"))
                        detail.update(destination=archive, member=member)
                        writejson(self.details[i], detail)
                        out(event="row", row=row)
                out(
                    event="progress",
                    id=ids[-1],
                    stage="finish",
                    overall=1,
                    part=1,
                    done=finished,
                    count=len(ids),
                )
            if zipped:
                self.publish(ids)
            out(event="summary", stats=stats, archive=archive, path=str(root) if not dry else "",
                runId=self.run_id, importErrors=self.import_failures, importSkipped=self.import_skipped)
        finally:
            self.last_ids = [i for i in ids if i in started and self.summaries.get(i, {}).get("runId") == self.run_id]
            if storage:
                if not published:
                    for i in started:
                        row = self.summaries.get(i, {})
                        if row.get("output") and Path(row["output"]).is_relative_to(folder):
                            row.pop("output")
                            row.update(status="cancelled", note="ZIP not published")
                            if i in self.details:
                                self.details.pop(i).unlink(missing_ok=True)
                            out(event="row", row=row)
                storage.cleanup()
            audit.stop_all()

    @staticmethod
    def check_export(dest, extensions):
        dest = Path(dest)
        if dest.suffix.lower() not in extensions:
            raise ValueError("Use one of the following extensions: " + ", ".join(extensions))
        return dest

    def report(self, dest, redact, *, scope="last", ids=None):
        dest = self.check_export(dest, (".json", ".csv"))
        with tempfile.TemporaryDirectory(dir=dest.parent) as d:
            tmp = Path(d) / dest.name
            self.write_report(tmp, redact, scope, ids)
            return move_unique(tmp, dest)

    def write_report(self, dest, redact, scope="last", ids=None):
        rows = []
        source = self.published if scope == "published" else self.summaries
        details = self.output_details if scope == "published" else self.details
        selection = {
            "last": self.last_ids,
            "selected": ids or [],
            "published": list(self.published),
            "all": list(self.items),
        }.get(scope)
        if selection is None:
            raise ValueError("Invalid report scope")
        for i in dict.fromkeys(selection):
            if i not in source:
                continue
            row = source[i]
            if redact:
                r = {
                    k: v
                    for k, v in row.items()
                    if k
                    in (
                        "id",
                        "runId",
                        "operation",
                        "metadataMode",
                        "auditBackend",
                        "limitedAudit",
                        "auditReason",
                        "technicalNotes",
                        "audioFrames",
                        "reasonCodes",
                        "outputSize",
                        "size",
                        "changed",
                        "tags",
                        "quality",
                        "status",
                        "remaining",
                        "cover",
                        "inputCoverCount",
                        "outputCoverCount",
                        "urlSet",
                        "authorUrlSet",
                        "footerSet",
                        "lyrics",
                        "gps",
                        "candidates",
                    )
                }
            else:
                r = row
            rows.append(r)
        if not rows:
            raise ValueError("No matching results to export")
        if dest.suffix.lower() == ".csv":
            with dest.open("w", encoding="utf-8-sig", newline="") as f:
                w = csv.DictWriter(f, fieldnames=sorted(set(k for r in rows for k in r)))
                w.writeheader()
                for r in rows:
                    w.writerow(
                        {
                            k: (
                                "'" + v
                                if isinstance(v, str) and v.startswith(("=", "+", "-", "@"))
                                else v
                            )
                            for k, v in r.items()
                        }
                    )
        else:
            with dest.open("w", encoding="utf8") as f:
                header = dict(version=VERSION, scope=scope, count=len(rows),
                              importErrors=self.import_failures, importSkipped=self.import_skipped)
                f.write(json.dumps(header)[:-1] + ',"files":[')
                for j, r in enumerate(rows):
                    if j:
                        f.write(",")
                    r = dict(r)
                    if not redact and r["id"] in details:
                        r["detail"] = json.loads(details[r["id"]].read_text(encoding="utf8"))
                    json.dump(r, f, ensure_ascii=False)
                f.write("]}")

    def request(self, req):
        op = req["op"]
        if op == "bridge":
            if not hasattr(self, "_bridge"):
                from local_api import Bridge
                self._bridge = Bridge()
            self._bridge.request(req, out)
            return
        if op == "codecs":
            import codec_manager
            if req.get("action") == "download":
                from codec_fetch import download
                result = download(req)
            else:
                result = codec_manager.handle(req)
            out(event="codecs", **result)
            return
        p = rules.profile(req.get("cfg", {}))
        if op == "add":
            self.add(req["paths"], p, req.get("password", ""))
        elif op == "drop":
            self.drop(req["ids"])
        elif op == "info":
            self.info(req, p)
        elif op == "assist":
            import ai_assist
            ai_assist.handle(self, req, p, out)
        elif op == "catalog":
            ids = list(dict.fromkeys(req.get("ids", self.items)))
            inventory = metadata.Inventory(len(ids))
            mode = req.get("catalogMode")
            changes = req.get("overrides", {})
            if mode:
                # Match the policy that will actually be applied to the queue.
                changes = {str(i): dict(changes.get(str(i), {}), metadataMode=mode) for i in ids}
                for override in changes.values():
                    if req.get("resetTags"):
                        override["tagSelection"] = {}
            try:
                for i in ids:
                    ctl.check()
                    item = self.items[i]
                    try:
                        typ = media_type(item["path"])
                        patch = changes.get(str(i), {})
                        if mode and "tagSelection" not in patch:
                            base = req.get("byType", {}).get(typ, p)
                            patch["tagSelection"] = base.get("tagSelection", {})
                        options = config_for(dict(req, overrides=changes), p, item, typ)
                        root = Path(req.get("out") or item["original"].parent / "Metadata Cleaned")
                        plan = self.process(item, options, root, True, i, {}, typ=typ, inspect=True)
                        inventory.add(plan)
                        if req.get("supplement") and plan.get("auditBackend") == "ExifTool":
                            try:
                                inventory.supplement(item["path"], typ)
                            except (OSError, ValueError, RuntimeError):
                                inventory.partial = True
                    except Cancelled:
                        raise
                    except Exception:
                        inventory.failed += 1
            finally:
                audit.stop_all()
            out(event="catalog", **inventory.result())
        elif op in ("convertPlan", "convertSample", "convertInfo"):
            import convert
            convert.handle(self, req, p, out)
        elif op in ("run", "dry", "dups", "convert"):
            self.batch(req, p)
        elif op == "report":
            saved = self.report(req["path"], p["redact"], scope=req.get("scope", "last"), ids=req.get("ids"))
            out(event="exported", path=str(saved))
        elif op == "validate":
            out(event="validated")
        elif op == "filter":
            out(event="text", value=rules.signature(rules.clean_text(req["value"], "lyrics", p), p))
        elif op == "compare":
            pair = [self.items[i]["path"] for i in req["ids"][:2]]
            (a, left), (b, right) = (audit.scan(f, media_type(f), p["level"]) for f in pair)
            changes = {t: [a.get(t), b.get(t)] for t in sorted(set(a) | set(b)) if a.get(t) != b.get(t)}
            if left["limitedAudit"] or right["limitedAudit"]:
                changes["Inspection scope"] = [
                    audit.limitation(d) if d["limitedAudit"] else d["auditBackend"] for d in (left, right)
                ]
            out(
                event="detail",
                data=changes,
            )
        elif op == "getcover":
            with self.item_for_request(req) as source:
                pics = music.read_covers(source["path"])
            if not pics:
                raise ValueError("No embedded artwork available")
            index = req.get("index", 0) % len(pics)
            data = pics[index][0]
            with pictures.Image.open(io.BytesIO(data)) as im:
                fmt = im.format
                if req.get("path"):
                    target = self.check_export(req["path"], IMAGE)
                    ext = target.suffix.lower()
                    expected = pictures.Image.registered_extensions().get(ext)
                    if fmt != expected and not (fmt == "PNG" and ext == ".apng"):
                        raise ValueError("Cover format is " + fmt + ". Use its original file extension.")
                    with tempfile.TemporaryDirectory(dir=target.parent) as temp:
                        tmp = Path(temp) / target.name
                        tmp.write_bytes(data)
                        saved = move_unique(tmp, target)
                    out(event="exported", path=str(saved))
                else:
                    target = ctl.base / f"full-cover-{self.token}.png"
                    rgba = pictures.ImageOps.exif_transpose(im).convert("RGBA")
                    rgba.info.clear()
                    rgba.save(target, "PNG", compress_level=1)
                    out(event="cover", id=req["id"], path=str(target), index=index,
                        source=req.get("source", "input"), format=fmt,
                        width=rgba.width, height=rgba.height)
        elif op == "detail":
            i = req["id"]
            f = self.items[i]["path"]
            source = req.get("source")
            reports = {"preview": self.previews, "output": self.output_details}.get(source, self.details)
            if source in ("preview", "output") and i not in reports:
                raise ValueError("Requested report is unavailable")
            if i in reports and not req.get("refresh"):
                data = json.loads(reports[i].read_text(encoding="utf8"))
            else:
                item = self.items[i]
                typ = media_type(f)
                cfg = config_for(req, p, item, typ)
                if cfg.get("smartCommon"):
                    cfg["commonLines"] = common_promos(
                        [self.items[x] for x in (req.get("ids") or [i]) if x in self.items], req, p
                    )
                root = Path(req.get("out") or item["original"].parent / "Metadata Cleaned")
                data = self.process(
                    item, cfg, root, True, i, {}, typ=typ, inspect=True,
                )
            out(event="detail", data=data)


def service():
    session = Session()
    out(event="ready", base=ctl.base, defaults=rules.DEFS)
    for line in sys.stdin.buffer:
        try:
            req = json.loads(line)
            if req["op"] == "quit":
                break
            ctl.reset()
            session.request(req)
        except Cancelled:
            out(event="notice", message="Cancelled")
        except Exception as exc:
            out(event="notice", message=str(exc) or type(exc).__name__)
        finally:
            out(event="idle")
    if hasattr(session, "_bridge"):
        session._bridge.close()


def cli_profiles(arg):
    """Resolve a settings file, a single exported profile, and CLI overrides."""
    current = {}
    per_type = {}
    if arg.config:
        obj = json.loads(Path(arg.config).read_text(encoding="utf-8-sig"))
        if not isinstance(obj, dict):
            raise ValueError("Expected a JSON configuration object")
        profiles = obj.get("profiles", {})
        if not isinstance(profiles, dict):
            raise ValueError("Invalid profiles section")
        if profiles:
            key = arg.profile or obj.get("active") or obj.get("profile") or "Default"
            if key not in profiles:
                raise ValueError("Profile not found: " + str(key))
            current = profiles[key]
            if not arg.profile:
                for typ in ("music", "image", "video", "text"):
                    name = obj.get(typ)
                    if isinstance(name, str) and name in profiles:
                        per_type[typ] = profiles[name]
        elif arg.profile:
            raise ValueError("No named profiles in the selected configuration")
        else:
            current = obj.get("settings", obj)
    elif arg.profile:
        raise ValueError("Use --config with --profile")

    def resolve(profile):
        if not isinstance(profile, dict):
            raise ValueError("Expected a JSON profile object")
        cfg = dict(profile)
        if getattr(arg, "metadata_mode", None):
            cfg["metadataMode"] = arg.metadata_mode
            cfg["tagSelection"] = {}
        if arg.signature:
            cfg.update(signature=True, sites=True, handles=True, lyricsLink=True)
            cfg.setdefault("urlTag", True)
            cfg.setdefault("authorUrlTag", cfg["urlTag"])
        if arg.zip:
            cfg["zip"] = True
        if arg.strict:
            cfg["strict"] = True
        return rules.profile(cfg)

    return resolve(current), {k: resolve(v) for k, v in per_type.items()}


def cli():
    import argparse

    a = argparse.ArgumentParser(prog="MediaClean")
    a.add_argument("files", nargs="*")
    for k in [
        "dry-run",
        "inspect",
        "signature",
        "zip",
        "duplicates",
        "self-test",
        "full-report",
        "strict",
    ]:
        a.add_argument("--" + k, action="store_true")
    for k in ["config", "out", "report", "profile"]:
        a.add_argument("--" + k)
    a.add_argument("--metadata-mode", choices=["custom", "keep", "remove", "deep", "balanced"])
    arg = a.parse_args()
    if arg.self_test:
        import selftest

        selftest.run_tests()
        return
    p, by_type = cli_profiles(arg)
    s = Session()
    s.add(arg.files, p)
    if not s.items:
        raise ValueError("No supported files")
    if arg.inspect:
        # Scan shared lines once for the whole selection, like a dry batch.
        common = common_promos(s.items.values(), {"byType": by_type}, p)
        mapping = {}
        first = next(iter(s.items.values()))
        root = Path(arg.out or first["original"].parent / "Metadata Cleaned")
        for i in sorted(s.items, key=lambda idx: s.items[idx]["type"] == "text"):
            item = s.items[i]
            typ = media_type(item["path"])
            cfg = config_for({"byType": by_type}, p, item, typ)
            if cfg.get("smartCommon"):
                cfg["commonLines"] = common
            data = s.process(item, cfg, root, True, i, mapping, typ=typ, inspect=True)
            data.update(
                fields=data.get("tags", {}),
                groups=data.get("inspection", {}),
                rawExifTool=data.get("before", {}) if data.get("auditBackend") == "ExifTool" else {},
            )
            out(event="detail", data=data)
        if s.import_failures:
            raise SystemExit(2)
        return
    s.batch(dict(op="dups" if arg.duplicates else "dry" if arg.dry_run else "run",
                 out=arg.out, byType=by_type), p)
    if arg.report:
        saved = s.report(arg.report, not arg.full_report)
        out(event="exported", path=str(saved))
    if s.import_failures or any(r["status"] in ("error", "cancelled") for r in s.summaries.values()):
        raise SystemExit(2)


if __name__ == "__main__":
    try:
        if sys.argv[1:] == ["--worker"]:
            service()
        else:
            cli()
    except Exception as exc:
        out(event="notice", message=str(exc))
        sys.exit(1)
    finally:
        audit.stop_all()
        ctl.clean()
