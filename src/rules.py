"""Unicode-aware offline filters, tag policy and filename rules."""

import unicodedata as ud
from functools import lru_cache
from urllib.parse import quote, urlsplit

import regex as re

from common import ROOT

LINK = "https://t.me/Pantheon_Of_Melodies"
DEFS = dict(
    level=1,
    fields={},
    metadataMode='custom',
    tagSelection={},
    cover="keep",
    stripCover=True,
    link=LINK,
    signatureText="",
    signature=False,
    sites=False,
    handles=False,
    emails=False,
    wholeLine=False,
    obfuscated=True,
    regex="",
    lyricsFind="",
    lyricsReplace="",
    trimFirst=0,
    trimLast=0,
    smartAds=False,
    smartCommon=False,
    handleToSpace=False,
    strict=False,
    whitelist="",
    scope="*",
    trimLines=True,
    ignorecase=True,
    removeBlank=False,
    lyricsLink=True,
    urlTag=True,
    authorUrlTag=True,
    videoSEI=False,
    scrubEncoder=True,
    subtitles=True,
    attachments=False,
    chapters=False,
    motion="review",
    side="keep",
    rename="",
    keepTree=True,
    keepDate=False,
    anonymize=False,
    archiveLimit=32,
    maxEntries=20000,
    depth=3,
    threads=1,
    zip=False,
    history=False,
    cleanNames=False,
    redact=True,
    skipClean=False,
    low=False,
    verifyFrames=False,
)
KEEP = ("title", "artist", "album", "lyrics", "syncedlyrics")
TLDS = set(
    t.lower() for t in (ROOT / "data/tld.txt").read_text().splitlines() if t and not t.startswith("#")
)
PSL = {
    t.strip().lower()
    for t in (ROOT / "data/psl.txt").read_text(encoding="utf8").splitlines()
    if t.strip() and not t.startswith("//")
}
ZERO = "\u200b\u200c\u200d\u200e\u200f\u2060\u202a\u202c\u202b\u202d\u202e\u2066\u2067\u2068\u2069\ufeff"
HIDDEN = str.maketrans("", "", ZERO)
DOMAIN = r"[\p{L}\p{N}](?:[\p{L}\p{M}\p{N}\-]{0,61}[\p{L}\p{N}])?"
TRAIL = ".,!?،؛؟:;…)]}»'”"
SYNTAX = r"[^\s<>\x22«»،؛؟|]*"
EMAIL = re.compile(r"(?i)(?<![\w])[-\w+.]+[@＠][-\w]+(?:[.．。][-\w]+)+")
DOT = r"(?:[.．。]|\[\s*(?:\.|dot)\s*\]|\(\s*(?:\.|dot)\s*\)|\bdot\b)"
LYRIC_KEYS = ("lyrics", "syncedlyrics")
SYNC_FRAME = re.compile(r"^\[\d+\] ?")
TIMING = re.compile(r"^(?:[ \t]*\[\d{1,3}:\d\d(?:[.:]\d+)?\])+[ \t]*")
LRC_TIME = re.compile(r"(?:^|[\r\n])[ \t]*\[\d+:\d+")
LRC_META = re.compile(r"(?i)^\s*\[(?:ar|al|ti|by|au|re|ve|offset|length|tool):[^\]]*\]\s*$")
AD = re.compile(
    r"(?i)^(?:دانلود\s+(?:از|رایگان|آهنگ|موزیک)|(?:عضویت|عضو شوید)\s+در\s+کانال"
    r"|پخش\s+اختصاصی|تبلیغات(?:\s+در)?|کانال\s+(?:رسمی|تلگرام)|ما\s+را\s+در\s+"
    r"(?:تلگرام|اینستاگرام)|join\s+(?:us|our\s+channel)|follow\s+us|subscribe\s+to"
    r"|(?:free\s+)?download\s+(?:from|at|now))(?![\p{L}\p{N}_])"
    r"|^(?:telegram|instagram|channel)\s*[:：]"
)


def is_promo(line):
    """Only strong line-leading cues. Repetition alone never identifies an ad."""
    return bool(AD.match(norm(line).lstrip(" \t-*#•☛📢📣🔥🎧🎵🎶💎✅👇👉▶️✨~|")))


def time_prefix(line, key="lyrics"):
    if key not in LYRIC_KEYS:
        return ""
    m = TIMING.match(line)
    if key == "syncedlyrics" and not m:
        m = SYNC_FRAME.match(line)
    return m[0] if m else ""


@lru_cache(4)
def handles(deob, long):
    start = r"[@＠]" + (r"[ \t]*" if deob else "")
    return re.compile(start + (r"[^\s@＠|]+" if long else
                               r"[\p{L}\p{M}\p{N}_]+(?:[.\-][\p{L}\p{M}\p{N}_]+)*"))


@lru_cache(4)
def urls(deob, punctuation=False):
    dot = r"[ \t]*" + DOT + r"[ \t]*" if deob else r"[.．。]"
    if deob and not punctuation:
        # A period immediately followed by a space often ends the preceding
        # sentence. Handle that spelling only after masking unambiguous URLs.
        dot = r"(?>[ \t]+" + DOT + r"[ \t]*|" + DOT + r"(?<![.．。])[ \t]*|[.．。](?![ \t]))"
    scheme = (r"(?:h(?:tt|xx)ps?|ftp|tg)[ \t]*[:：][ \t]*[/／][ \t]*[/／][ \t]*"
              if deob else r"(?:https?|ftp|tg)://")
    # Allow a separated account on Telegram. A trailing slash on an ordinary
    # website must not remove the first word of the surrounding lyric.
    path = r"[/#?]"
    if deob:
        telegram = r"(?<=\b(?:t|telegram)[ \t]*" + DOT + r"[ \t]*me[ \t]*[/／])"
        path = r"(?:[ \t]*[/／](?:" + telegram + r"[ \t]*)?|[#?])"
    return re.compile(
        r"(?i)(?<![\p{L}\p{N}_@＠.\-])(?P<scheme>" + scheme + r")?"
        + r"(?P<host>(?:" + DOMAIN + dot + r"){1,18}" + DOMAIN + r")"
        + r"(?![\p{L}\p{N}_\-])(?::\d{1,5})?(?:"
        + path + SYNTAX + r")?"
        + r"|(?P<full>" + scheme + r"[^\s<>\x22«»،؛؟|]+)"
    )


def norm(s):
    return ud.normalize("NFKC", s).translate(HIDDEN).casefold()


def hostval(host):
    return re.sub(r"\s*" + DOT + r"\s*", ".", norm(host)).strip(".")


def validhost(host):
    host = hostval(host)
    try:
        t = host.split(".")[-1].encode("idna").decode().lower()
    except Exception:
        return False
    return t in TLDS and host not in PSL and len(host) <= 253


def matches(scope, key):
    names = re.split(r"[,،\s]+", scope.lower().strip())
    return (
        (not scope)
        or "*" in names
        or key.lower() in names
        or (key == "syncedlyrics" and "lyrics" in names)
    )


def _signature_url(value):
    """Normalize web addresses for the Latin-1 URL frames in ID3 tags."""
    if not value:
        return ""
    if re.search(r'[\s\x00-\x1f\x7f<>\\"]', value):
        raise ValueError("Invalid signature URL")
    try:
        parsed = urlsplit(value)
        host, port = parsed.hostname, parsed.port
        if parsed.scheme not in ("http", "https") or not host or parsed.username is not None:
            raise ValueError
        host = f"[{host}]" if ":" in host else host.encode("idna").decode("ascii")
    except ValueError as e:
        raise ValueError("Invalid signature URL") from e
    netloc = host if port is None else f"{host}:{port}"
    return quote(parsed._replace(netloc=netloc).geturl(), safe=":/?#[]@!$&'()*+,;=%")


def profile(p):
    cfg = {**DEFS, **(p or {})}
    # Before separate destinations, a disabled URL switch meant no URL tags.
    if not p or "authorUrlTag" not in p:
        cfg["authorUrlTag"] = cfg["urlTag"]
    mode = cfg["metadataMode"]
    if mode not in ("custom", "keep", "remove", "deep", "balanced"):
        raise ValueError("Unknown metadata policy")
    if mode == "deep":
        cfg["tagSelection"] = {}
    if not isinstance(cfg["tagSelection"], dict) or any(
        not isinstance(k, str) or not k or len(k) > 1024 or any(ord(c)<32 for c in k)
        or v not in ("keep", "remove") for k,v in cfg["tagSelection"].items()
    ):
        raise ValueError("Invalid metadata selection")
    if mode != "custom":
        # Explicit bulk policies override old filters even in imported profiles.
        cfg.update(signature=False, sites=False, handles=False, emails=False, regex="",
                   lyricsFind="", lyricsReplace="", smartAds=False, smartCommon=False,
                   trimFirst=0, trimLast=0, removeBlank=False, raster=False,
                   videoSEI=False, chapters=False, attachments=False, scrubEncoder=True,
                   fields={}, mediaFields={}, side="keep" if mode == "keep" else "skip",
                   cover="keep" if mode == "keep" else "remove", stripCover=False)
        if mode == "balanced":
            cfg.update(level=max(1, cfg["level"]), subtitles=True, keepDate=False)
        if mode == "deep":
            cfg.update(level=2, strict=True, keepDate=False, skipClean=False)
    cfg["fields"] = {str(k).lower(): v for k, v in cfg["fields"].items()}
    for name in ("replaygain_track_gain", "replaygain_album_gain"):
        if "x:" + name in cfg["fields"]:
            cfg["fields"].setdefault(name, cfg["fields"].pop("x:" + name))
    for name in ("trimFirst", "trimLast"):
        if type(cfg[name]) is not int or not 0 <= cfg[name] <= 10000:
            raise ValueError(name + " must be between 0 and 10000")
    for name in ("smartAds", "smartCommon", "signature", "lyricsLink", "urlTag", "authorUrlTag"):
        if type(cfg[name]) is not bool:
            raise ValueError("Invalid option: " + name)
    if cfg["signature"]:
        if not isinstance(cfg["link"], str) or not isinstance(cfg["signatureText"], str):
            raise ValueError("Invalid signature text or URL")
        cfg["link"] = _signature_url(cfg["link"].strip())
        text = cfg["signatureText"].replace("\r\n", "\n").replace("\r", "\n").strip()
        if LRC_TIME.search(text) or re.search(r"[\x00-\x08\x0b-\x1f\x7f]", text):
            raise ValueError("Use plain signature text without timing or control characters")
        cfg["signatureText"] = text
        if not (cfg["link"] or text):
            raise ValueError("Enter signature text or a URL")
        if not (cfg["lyricsLink"] or ((cfg["urlTag"] or cfg["authorUrlTag"]) and cfg["link"])):
            raise ValueError("Select a signature destination in Filters")
    compile_rules(cfg["regex"], cfg["ignorecase"])
    return cfg


@lru_cache(16)
def compile_rules(text, ignore):
    result = []
    for i, line in enumerate(text.splitlines(), 1):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        scope = "*"
        if "::" in line:
            scope, line = line.split("::", 1)
        expr, _, replacement = line.partition("=>")
        expr = expr.strip()
        if not expr:
            raise ValueError("Empty regex " + str(i))
        try:
            result.append(
                (
                    scope.strip(),
                    re.compile(expr, (re.IGNORECASE if ignore else 0) | re.VERSION1),
                    replacement.strip(),
                )
            )
        except Exception as e:
            raise ValueError(f"Regex {i}: {e}")
    return result


@lru_cache(16)
def exceptions(text):
    return frozenset(norm(s.strip()).rstrip("/") for s in re.split(r"[,،\s]+", text) if s.strip())


def _spans(s, p):
    """Return original, non-overlapping spans. Never normalize the user's text."""
    if not (p["sites"] or p["handles"] or p["emails"]):
        return []
    flat = s.translate(HIDDEN)
    allow = exceptions(p["whitelist"])
    cuts = []
    # Mask recognized URLs and emails even when allowed, so a social handle
    # embedded in an exempt URL or an email's domain is never removed by itself.
    def scan(rx, kind, simple=False):
        nonlocal flat
        chunks = []
        last = 0
        for m in rx.finditer(flat, timeout=0.25):
            a = m.start()
            piece = m[0].rstrip(TRAIL)
            if not piece:
                continue
            protected = norm(piece).rstrip("/") in allow
            if kind == "sites":
                host = m.group("host")
                if host:
                    if not m.group("scheme") and not validhost(host):
                        continue
                    hostname = hostval(host)
                else:
                    if simple:
                        continue
                    try:
                        hostname = urlsplit(norm(piece).replace(" ", "")).hostname or ""
                    except ValueError:
                        hostname = ""
                protected |= any(hostname == x or hostname.endswith("." + x) for x in allow)
            b = a + len(piece)
            if p[kind] and not protected:
                cuts.append((a, b))
            if kind != "handles":
                chunks.extend([flat[last:a], "|" * (b - a)])
                last = b
        if last:
            flat = "".join(chunks) + flat[last:]

    deob = p["obfuscated"]
    if deob:
        scan(urls(True), "sites", simple=True)
    scan(urls(deob, punctuation=True), "sites")
    if "@" in flat or "＠" in flat:
        scan(EMAIL, "emails")
        if p["handles"]:
            scan(handles(p["obfuscated"], p["handleToSpace"]), "handles")
    if not cuts:
        return []
    if len(flat) != len(s):
        pos = [i for i, c in enumerate(s) if c not in ZERO]
        cuts = [(pos[a], pos[b - 1] + 1) for a, b in cuts]
    return sorted(cuts)


def _trim_lines(lines, key, p):
    """Count only original visible words, before any find/replace or cleanup."""
    start, end = p["trimFirst"], p["trimLast"]
    if key not in LYRIC_KEYS or not (start or end):
        return set(), False
    indices = []
    for i, line in enumerate(lines):
        body = line[len(time_prefix(line, key)):].strip()
        if body and not LRC_META.fullmatch(body):
            indices.append(i)
    if len(indices) <= start + end:
        return set(), bool(indices)
    return set(indices[:start] + indices[len(indices) - end:]), False


def _items(tags):
    for name, values in tags.items():
        for v in values if isinstance(values, (tuple, list)) else [values]:
            if isinstance(v, str) and v:
                yield name, v


def lyric_warnings(tags, p):
    if p["trimFirst"] or p["trimLast"]:
        for key, text in _items(tags):
            if key in LYRIC_KEYS and p["fields"].get(key, "keep") == "keep":
                if key == "lyrics" and p["signature"] and p["lyricsLink"]:
                    text = _without_footer(text, p)
                if _trim_lines(text.splitlines(), key, p)[1]:
                    return ["Lyric trim skipped: too few lines"]
    return []


def _shared(p):
    return set(p.get("commonLines") or ()) if p["smartCommon"] else set()


def clean_text(text, key, p):
    if not text:
        return text
    if key == "lyrics" and p["signature"] and p["lyricsLink"]:
        # Keep the configured signature out of line counts and text filters.
        text = _without_footer(text, p)
    lyric = key in LYRIC_KEYS
    scoped = matches(p["scope"], key)
    find = p["lyricsFind"] if lyric else ""
    common = _shared(p) if lyric else set()
    if not (lyric and (find or p["trimFirst"] or p["trimLast"] or common or p["smartAds"])) and not (
        scoped and any(p[k] for k in ("sites", "handles", "emails", "regex", "removeBlank"))
    ):
        return text
    rules = compile_rules(p["regex"], p["ignorecase"]) if scoped else ()

    def one(line, trim):
        pref = time_prefix(line, key)
        base = line[len(pref):]
        if trim or (lyric and (base.strip() in common or (p["smartAds"] and is_promo(base)))):
            return pref.rstrip()
        s = base.replace(find, p["lyricsReplace"]) if find else base
        cuts = _spans(s, p) if scoped else []
        if cuts and p["wholeLine"]:
            return pref.rstrip()
        if cuts:
            chunks, last = [], 0
            for a, b in cuts:
                chunks.append(s[last:a])
                last = b
            s = "".join(chunks) + s[last:]
        for fields, r, rep in rules:
            if matches(fields, key):
                if rep == "@LINE":
                    if r.search(s, timeout=0.25):
                        return pref.rstrip()
                else:
                    s = r.sub(rep, s, timeout=0.25)
        if s != base and p["trimLines"]:
            s = re.sub("[ \t]{2,}", " ", s).strip()
        return pref + s if s or not pref else pref.rstrip()

    parts = re.split("(\r\n|\r|\n)", text)
    remove, _ = _trim_lines(parts[::2], key, p)
    kept = []
    for i in range(0, len(parts), 2):
        old = parts[i]
        value = one(old, i // 2 in remove)
        if not value.strip() and ((scoped and p["removeBlank"]) or (old.strip() and value != old)):
            continue
        if kept:
            kept.append(parts[i - 1])
        kept.append(value)
    return "".join(kept)


def _footer(p):
    text, link = p.get("signatureText", ""), p["link"]
    if link and link not in text.splitlines():
        return text + "\n" + link if text else link
    return text


def has_footer(text, p):
    if not text or LRC_TIME.search(text):
        return False
    footer = _footer(p)
    # A single preceding newline remains sufficient for old link-only profiles.
    separator = "\n\n" if p.get("signatureText") else "\n"
    return bool(footer) and text.rstrip().replace("\r\n", "\n").endswith(separator + footer)


def _without_footer(text, p):
    if not has_footer(text, p):
        return text
    # Remove only the complete matching suffix. Preserve newline style in the song.
    return text.rstrip().rsplit("\n", _footer(p).count("\n") + 1)[0].rstrip("\r\n")


def _strip_link(text, link):
    if not link:
        return text.strip("\r\n ")
    return re.sub(
        re.escape(link.rstrip("/")) + r"/?(?=\s|$)", "", text, flags=re.I, timeout=0.25
    ).strip("\r\n ")


def signature(text, p):
    if not p["signature"] or not p["lyricsLink"] or not text or LRC_TIME.search(text):
        return text
    body = _strip_link(_without_footer(text, p), p["link"])
    nl = "\r\n" if "\r\n" in text else "\n"
    return body + nl * 2 + _footer(p).replace("\n", nl) if body else ""


def residual_warnings(tags, p):
    """Re-scan *read-back* text, including matches introduced by later rules.

    Only the intended URL field and a single exact closing signature are exempt.
    Report field names, never the private text itself.
    """
    flags = set()
    signed = p["signature"]
    common = _shared(p)
    rules = compile_rules(p["regex"], p["ignorecase"])
    footer, urls_written = False, set()
    for name, text in _items(tags):
        key = name.lower() if name.lower().startswith("x:") else name.rsplit(":", 1)[-1].lower()
        scoped = matches(p["scope"], key)
        label = "custom" if key.startswith("x:") else key
        if scoped and _spans(name, p):
            flags.add("Possible link or handle in tag name")
        if key == "woar" and p["fields"].get(key) == "keep":
            continue
        if key in ("url", "woar") and key not in urls_written:
            manual = p["fields"].get(key)
            if key == "woar" and manual in (None, "auto"):
                manual = p["fields"].get("url")
            destination = "authorUrlTag" if key == "woar" else "urlTag"
            if (signed and p[destination] and text == p["link"]) or manual == "=" + text:
                urls_written.add(key)
                continue
        if signed and not footer and key == "lyrics" and p["lyricsLink"] and has_footer(text, p):
            text = _without_footer(text, p)
            footer = True
        for line in text.splitlines():
            s = line[len(time_prefix(line, key)):]
            if not s.strip():
                continue
            if scoped and _spans(s, p):
                flags.add("Possible link or handle: " + label)
            if key in LYRIC_KEYS and (s.strip() in common or (p["smartAds"] and is_promo(s))):
                flags.add("Possible promotional text: " + label)
            if scoped and any(
                rep in ("", "@LINE") and matches(fields, key) and r.search(s, timeout=0.25)
                for fields, r, rep in rules
            ):
                flags.add("Possible promotional text: " + label)
    return sorted(flags)


def transform(orig, p, stem, special=None):
    out = {}
    if special is not None:
        special["planned_id3"] = {}
        special.pop("planned_urls", None)
    for k in dict.fromkeys([*orig, *p["fields"]]):
        mode = p["fields"].get(k, "keep" if k in KEEP else "remove")
        if mode == "remove" or (k == "woar" and mode == "auto"):
            continue
        if k == "woar" and special is not None and not special.get("author_url") and k not in orig:
            continue
        vals = (orig.get(k, []) if mode == "keep" else
                [str(mode).removeprefix("=").replace("{stem}", stem)])
        input_values = vals
        if k == "woar" and mode == "keep":
            vals = list(input_values)
        elif k in ("url", "woar") and str(mode).startswith("="):
            vals = [v.strip() for v in vals]
        else:
            vals = [clean_text(v, k, p) for v in vals]
        if k == "url" and mode == "keep" and special and "url_descriptions" in special:
            special["planned_urls"] = [desc for desc, value in zip(special["url_descriptions"], vals) if value]
        if k == "lyrics" and p["signature"] and p["lyricsLink"]:
            # ID3 serialization can reorder multiple translations by size.
            # Keep the existing signature in its own translation on repeat runs.
            order = sorted(range(len(vals)), key=lambda i: not has_footer(input_values[i], p))
            added = False
            for i in order:
                v = vals[i]
                if v and not LRC_TIME.search(input_values[i]) and not LRC_TIME.search(v):
                    vals[i] = _strip_link(v, p["link"]) if added else signature(v, p)
                    added |= bool(vals[i])
        if any(vals):
            out[k] = [v for v in vals if v]
            if special is not None and k in LYRIC_KEYS:
                info = special.get("id3", {}).get(k, [])
                frames = []
                for i, value in enumerate(vals):
                    if not value:
                        continue
                    meta = info[i] if i < len(info) else None
                    if meta and meta[0] in ("SYLT", "USLT"):
                        # Preserve the description alongside its own language. Strip
                        # advertising there too, without applying lyric line trims.
                        desc = meta[2]
                        if desc and matches(p["scope"], k):
                            desc = clean_text(desc, "description", dict(p, scope="*"))
                        meta = (*meta[:2], desc, *meta[3:])
                    frames.append(meta)
                special["planned_id3"][k] = frames
    signed_url = p["link"] if p["signature"] else ""
    if signed_url and p["urlTag"]:
        out["url"] = [signed_url]
        if special is not None:
            special.pop("planned_urls", None)
    # Only a newly written link is mirrored. Keeping an existing WXXX
    # never copies a private address into another field.
    if special and special.get("author_url") and p["fields"].get("woar", "auto") == "auto":
        if signed_url and p["authorUrlTag"]:
            out["woar"] = [signed_url]
        elif not p["signature"] and out.get("url") and str(p["fields"].get("url", "")).startswith("="):
            out["woar"] = list(out["url"])
    return out


def safe_part(n):
    n = re.sub(r'[\x00-\x1f<>:"/\\|?*]', "_", n).strip(" .")[:180]
    if re.fullmatch(r"(?i)(con|prn|aux|nul|com[0-9]|lpt[0-9])(\..*)?", n):
        n = "_" + n
    return n or "_"
