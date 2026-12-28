"""Per-file metadata policies. Keep-all uses source bytes, not a reconstruction."""

import re
from collections import Counter
from pathlib import Path

import audit
import music
import pictures
import rules
import video
from common import copyrange, digest

# Map ExifTool family-1 names to writable family names. Never present codec
# structures or computed / file system fields as deletable text tags.
_FAMILY = {
    "ifd0": "EXIF", "exififd": "EXIF", "gps": "EXIF", "interopifd": "EXIF",
    "exif": "EXIF", "iptc": "IPTC", "quicktime": "QuickTime",
    "itemlist": "ItemList", "png": "PNG", "userdata": "UserData",
}
_NON_EDITABLE = {
    "warning", "error", "xmptoolkit", "exifversion", "flashpixversion", "colorspace",
    "ycbcrpositioning", "componentsconfiguration", "resolutionunit", "xresolution",
    "yresolution", "gpsversionid", "exifimagewidth", "exifimageheight",
    "orientation", "iccprofile", "userdatabox", "maker notes", "makernotes",
}


def is_visual(name):
    prefix, sep, key = name.partition(":")
    return bool(sep and (prefix.lower() in _FAMILY or prefix.lower().startswith("xmp"))
                and re.fullmatch(r"[a-zA-Z0-9_-]+", key))


def _visual_name(tag):
    prefix, *_, name = tag.split(":")
    family = _FAMILY.get(prefix.lower(), prefix if prefix.lower().startswith("xmp") else None)
    return family + ":" + name if family else ""


def visual_keys(raw):
    """Expose only unambiguous, individually addressable scalar values."""
    counts = Counter(_visual_name(tag).casefold() for tag in raw)
    keys = set()
    for tag, value in audit.classified(raw, {})["review"].items():
        key = _visual_name(tag)
        name = tag.split(":")[-1].lower()
        if (is_visual(key) and counts[key.casefold()] == 1 and name not in _NON_EDITABLE
                and not isinstance(value, (list, dict)) and "(Binary data " not in str(value)
                and not any(c in str(value) for c in "\r\n\0")):
            keys.add(key)
    return keys


class Inventory:
    """Summarize a real dry run. Multi-file results never mix tag values."""

    def __init__(self, count):
        self.count = count
        self.counts = Counter()
        self.actions = {}
        self.values = {}
        self.other = {}
        self.technical = {}
        self.limited = 0
        self.failed = 0
        self.skipped = 0
        self.readers = set()
        self.raw = {}
        self.partial = False

    def _sample(self, dst, key, value):
        if len(dst) >= 512:
            self.partial = True
            return
        if self.count != 1:
            dst[key] = ""
            return
        if isinstance(value, (list, tuple)):
            value = " / ".join(str(x)[:200] for x in value[:3])
        text = " ".join(str(value)[:480].split())
        dst[key] = text[:180] + ("…" if len(text) > 180 else "")

    def _field(self, key, value, action):
        self.counts[key] += 1
        self._sample(self.values, key, value)
        self.actions[key] = action if self.actions.get(key, action) == action else "mixed"

    def add(self, plan):
        kind = plan.get("type")
        if kind not in {"music", "video", "image"}:
            self.skipped += 1
            return
        self.limited += int(plan["limitedAudit"])
        self.readers.add(plan["auditBackend"])
        groups = plan["inspection"]
        for name, value in plan["before"].items():
            if name in groups["system"] or name in groups["calculated"]:
                continue
            self._sample(self.raw, name, value)
        if kind == "music":
            for name, value in plan["tags"].items():
                if not name or len(name) > 1024 or any(ord(c) < 32 for c in name) or is_visual(name):
                    continue
                final = plan["planned"].get(name)
                self._field(name, value, "remove" if not final else "keep" if value == final else "edit")
            if plan["inputCoverCount"]:
                self._field("cover", plan["inputCoverCount"], "keep" if plan["outputCoverCount"] else "remove")
            for name, val in groups["review"].items():
                if name.startswith(("APE:", "ID3v1:", "ID3v2", "Mutagen:")):
                    if name.endswith(("Warning", "Error")) or "(Binary data " in str(val) and "Picture" not in name:
                        self._sample(self.other, name, val)
        else:
            writable = visual_keys(plan["before"])
            if plan["auditBackend"] != "ExifTool":
                writable &= audit.fallback_keys(Path(plan["name"]).suffix.lower())
            for group in ("review", "kept"):
                for name, value in groups[group].items():
                    key = _visual_name(name)
                    if key not in writable:
                        self._sample(self.other, name, value)
                        continue
                    action = "keep" if group == "kept" else "remove"
                    if key in plan["planned"] and str(plan["planned"][key]) != str(value):
                        action = "edit"
                    self._field(key, value, action)
        for key, value in groups["technical"].items():
            if key.split(":")[-1] in {"FileType", "ImageWidth", "ImageHeight", "Duration", "VideoFrameRate",
                                        "AudioChannels", "SampleRate", "CompressorID", "AudioFormat",
                                        "ColorSpace", "BitDepth", "ChannelMode", "Streams", "Rotation"}:
                self._sample(self.technical, key, value)

    def supplement(self, path, kind):
        """Read additional groups for F2 without changing the validated write plan."""
        if kind == "video":
            more = video.inspect_streams(path, kind)
        elif kind == "image":
            more = pictures.inspect_image(path)
        else:
            return
        for key, value in more.items():
            if key.startswith(("FFmetadata:", "Pillow:")) and key not in self.raw:
                self._sample(self.raw, key, value)

    def result(self):
        return dict(count=self.count, keys=sorted(self.counts, key=str.casefold), counts=self.counts,
                    actions=self.actions, values=self.values, other=self.other, technical=self.technical,
                    limited=self.limited, failed=self.failed, skipped=self.skipped, readers=sorted(self.readers), raw=self.raw,
                    partialList=self.partial)


def effective(profile, kind, before):
    """Fold selected fields into the media-specific editor, without mutating a profile."""
    p = dict(profile)
    mode = p["metadataMode"]
    choices = {} if mode == "deep" else p["tagSelection"]
    if kind == "music":
        fields = dict(p["fields"])
        for name, action in choices.items():
            if name == "cover":
                p["cover"] = action
            elif not is_visual(name):
                fields[name.lower()] = action
                if action == "remove" and name.lower() == "url":
                    p["urlTag"] = False
        p["fields"] = fields
    elif kind in ("video", "image"):
        edits = dict(p.get("mediaFields", {}))
        for name, action in choices.items():
            # A mixed batch can contain a field on just one image.
            if not is_visual(name) or not any(audit.matches_tag(name, k) for k in before):
                continue
            for key in list(edits):
                if audit.matches_tag(key, name) or audit.matches_tag(name, key):
                    del edits[key]
            edits[name] = action
        p["mediaFields"] = edits
    return p


def plan_music(src, stem, p):
    tags, special, notes = music.read(src)
    if p["metadataMode"] == "keep":
        values = {k: v for k, v in tags.items() if p["fields"].get(k) != "remove"}
        return tags, values, special, []
    if p["metadataMode"] in ("remove", "deep", "balanced"):
        p["fields"] = {k: p["fields"].get(k, "remove") for k in tags}
        # In a strip operation an unknown original frame is not itself a
        # residual. The independent readback is the decision point.
        notes = [] if not any(v == "keep" for v in p["fields"].values()) else notes
    notes.extend(rules.lyric_warnings(tags, p))
    return tags, rules.transform(tags, p, stem, special), special, notes


def _id3_name(frame):
    if frame.FrameID == "TXXX":
        key = frame.desc.lower()
        return key if key in music.REPLAYGAIN else music.lyric_key(key) or "x:" + key
    if frame.FrameID == "SYLT":
        return "syncedlyrics"
    if frame.FrameID == "APIC":
        return "cover"
    return next((k for k, v in music.IDS.items() if v == frame.FrameID), frame.FrameID.lower())


def _container_name(name, mapping):
    name = name.lower()
    if name in {"covr", "wm/picture", "metadata_block_picture", "coverart", "coverartmime"} or name.startswith("cover art"):
        return "cover"
    name = next((k for k, v in mapping.items() if v.lower() == name), name)
    name = name.removeprefix("----:com.apple.itunes:")
    return music.lyric_key(name) or name


def _detach_legacy_tag(path, keys):
    """Save the ID3v1 trailer independently. Its values may differ from v2."""
    with path.open("r+b") as f:
        f.seek(max(0, path.stat().st_size - 128))
        block = bytearray(f.read())
        if len(block) != 128 or block[:3] != b"TAG":
            return b""
        f.truncate(f.tell() - 128)
    has_track = block[125] == 0 and block[126] != 0
    for name, start, end in (
        ("title", 3, 33), ("artist", 33, 63), ("album", 63, 93), ("year", 93, 97),
        ("comment", 97, 125 if has_track else 127),
    ):
        if name in keys:
            block[start:end] = bytes(end - start)
    if has_track and "tracknumber" in keys:
        block[126] = 0
    if "genre" in keys:
        block[127] = 255
    return block


def _delete_audio(path, keys):
    """Start from a copy with native frames intact. Never flatten surviving tags."""
    if path.suffix.lower() in music.ID3_APE:
        legacy = b"" if music.has_ape_footer(path) else _detach_legacy_tag(path, keys)
        try:
            t = music.ID3(path, load_v1=False)
        except music.id3.ID3NoHeaderError:
            t = None
        if t is not None:
            remove = [k for k, frame in t.items() if _id3_name(frame) in keys]
            if remove:
                if t.unknown_frames:
                    raise ValueError("Cannot safely preserve unknown ID3 frames during selective erase")
                for name in remove:
                    del t[name]
                version = 3 if t.version[:2] == (2, 3) else 4
                if version == 3:
                    t.update_to_v23()
                t.save(path, v1=0, v2_version=version)
        try:
            ape = music.APEv2(path)
        except music.APENoHeaderError:
            ape = None
        if ape:
            remove = [k for k in ape if _container_name(k, {}) in keys]
            if remove:
                for k in remove:
                    del ape[k]
                ape.save(path)
        if legacy:
            with path.open("ab") as f:
                f.write(legacy)
        return
    obj = music.mutagen.File(path)
    if obj is None:
        raise ValueError("Unknown format for selective erase")
    if isinstance(obj, music.FLAC) and "cover" in keys:
        obj.clear_pictures()
    tags = obj.tags
    if tags:
        mapping = music.MP if isinstance(obj, music.MP4) else music.WM if isinstance(obj, music.ASF) else music.GEN
        for key in list(tags.keys()):
            field = _id3_name(tags[key]) if isinstance(tags, music.ID3) else _container_name(key, mapping)
            if field in keys:
                del tags[key]
    obj.save()


def validate_visual(src, dst, kind, before, deleted, level):
    if kind == "image":
        if pictures.pixels(src) != pictures.pixels(dst):
            raise ValueError("Metadata edit affects image")
    else:
        streams = video.probe(src)[0]
        if any(s[1] == "Audio" for s in streams) and music.streamid(src, "a") != music.streamid(dst, "a"):
            raise ValueError("Metadata edit affects audio")
        if music.streamid(src, "V") != music.streamid(dst, "V"):
            raise ValueError("Metadata edit affects video")
    after = audit.extract(dst, level)
    for name in deleted:
        if any(audit.matches_tag(name, key) for key in after):
            raise ValueError("Metadata removal failed: " + name)
    # Verify both supported and opaque descriptive entries other than the
    # requested deletions. Generated offsets and file timestamps are excluded.
    for name, val in audit.classified(before, {})["review"].items():
        if not any(audit.matches_tag(tag, name) for tag in deleted) and after.get(name) != val:
            raise ValueError("Cannot safely preserve metadata: " + name)
    return after


def preserve(src, dst, kind, p, before, tags, expected, covers, original_covers, special):
    with src.open("rb") as a, dst.open("xb") as b:
        copyrange(a, b)
    removed = set(tags) - set(expected)
    if kind == "music" and p["cover"] == "remove" and original_covers:
        removed.add("cover")
    if kind in ("image", "video"):
        removed = {k for k,v in p["mediaFields"].items() if v == "remove"}
    if not removed:
        if digest(src) != digest(dst):
            raise ValueError("Keep-all copy does not match the source")
        if kind == "music":
            special["verified_tags"] = tags
        return "file identical"
    if kind == "music":
        _delete_audio(dst, removed)
        if music.audioid(src) != music.audioid(dst):
            raise ValueError("Audio mismatch. Output rejected.")
        actual = music.read(dst)[0]
        if set(actual) != set(expected) or any(Counter(actual[k]) != Counter(v) for k,v in expected.items()):
            raise ValueError("Cannot safely preserve all other audio metadata")
        if Counter(music.read_covers(dst, strict=True)) != Counter(covers):
            raise ValueError("Artwork mismatch. Output rejected.")
        special["verified_tags"] = actual
        return "audio identical"
    audit.assign(dst, {name: "" for name in removed})
    special["verified_audit"] = validate_visual(src, dst, kind, before, removed, p["level"])
    return "pixels identical" if kind == "image" else "audio/video packets identical"


def verify_policy(mode, kind, before, after, groups, tags, expected, covers):
    if mode == "keep":
        # A deliberately retained input tag is not a failed deletion. Only
        # previously present, identical values are reclassified as retained.
        for key, value in list(groups["review"].items()):
            if key.rsplit(":", 1)[-1] not in ("Warning", "Error") and before.get(key) == value:
                groups["kept"][key] = groups["review"].pop(key)
    if mode != "deep":
        return
    if after.get("Structural:MetadataBytes", 0):
        raise ValueError("Deep clean blocked. Extra bytes remain outside the audio frames.")
    if kind == "music" and (tags or expected or covers):
        raise ValueError("Deep clean blocked. Audio tags or artwork remain.")
    if groups["kept"]:
        raise ValueError("Deep clean blocked. Unexpected retained metadata.")
    # Blank user tags can be ignored in a regular review. In deep mode
    # require the removable fields themselves to be absent.
    for key in after:
        g = key.split(":")[0].lower()
        if g.startswith(("xmp", "id3v2")) or g in {"gps", "id3v1", "ape", "iptc", "photoshop", "ifd1", "makernotes", "mutagen", "pillow", "ffmetadata", "itemlist", "userdata", "keys"}:
            groups["review"][key] = after[key]

