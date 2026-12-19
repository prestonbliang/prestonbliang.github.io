#!/usr/bin/env python3
"""Refresh programs.json with current Hack Club programs and upcoming hackathons.

Run by .github/workflows/update-programs.yml every week (and on demand).
Sources:
  - Hack Club events feed: https://hackclub.com/api/v1/events/rss
  - Hack Club events API (card art and logos): https://hackclub.com/api/v1/events
  - Hackathons list:       https://hackathons.hackclub.com/api/events/upcoming
If a source fails or returns nothing, that part of programs.json is kept as it was,
so the site never ends up with an empty list.

Pictures: for each program it saves the official card art from Hack Club's events API,
or else the program site's own share image (og:image), or else its logo, resized into
img/programs/. Hackathons get their banner or logo from the hackathons API in
img/hackathons/. The site loads these copies, so it never depends on links that expire.
"""
import datetime as dt
import html
import io
import json
import re
import sys
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "programs.json"
FEED = "https://hackclub.com/api/v1/events/rss"
EVENTS = "https://hackclub.com/api/v1/events"
HACKATHONS = "https://hackathons.hackclub.com/api/events/upcoming"
UA = {"User-Agent": "westview-hack-club-site/1.0 (+https://westviewhackclub.me)"}


def fetch(url, limit=None):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=30) as r:
        if limit is None:
            return r.read()
        kind = (r.headers.get("Content-Type") or "").lower()
        data = r.read(limit + 1)
        if len(data) > limit:
            raise ValueError("file too large")
        return data, kind


# ---------- pictures ----------
MAX_BYTES = 12 * 1024 * 1024


def slugify(text):
    return re.sub(r"[^a-z0-9]+", "-", (text or "").lower()).strip("-")[:48] or "item"


def host(url):
    m = re.match(r"^https?://([^/?#]+)", (url or "").strip().lower())
    return m[1].removeprefix("www.") if m else ""


def og_image(page_url):
    """The page's own share picture (og:image / twitter:image), as an absolute https URL."""
    if not https(page_url):
        return ""
    raw, kind = fetch(page_url, 3 * 1024 * 1024)
    if "html" not in kind:
        return ""
    head = raw.decode("utf-8", "replace")
    for tag in re.findall(r"<meta\b[^>]*>", head, re.I):
        prop = re.search(r"""(?:property|name)\s*=\s*["']([^"']+)""", tag, re.I)
        val = re.search(r"""content\s*=\s*["']([^"']+)""", tag, re.I)
        if prop and val and prop[1].lower() in ("og:image", "og:image:url", "og:image:secure_url", "twitter:image"):
            return https(urllib.parse.urljoin(page_url, html.unescape(val[1].strip())))
    return ""


def save_picture(src, dest_stem, box):
    """Download src and save a resized .webp at dest_stem. Returns the site-relative path."""
    from PIL import Image  # installed by the workflow

    data, kind = fetch(src, MAX_BYTES)
    if kind and not kind.startswith("image/") and "octet-stream" not in kind:
        raise ValueError(f"not an image ({kind})")
    if "svg" in kind:
        raise ValueError("svg is skipped")
    im = Image.open(io.BytesIO(data))
    im.seek(0)
    im = im.convert("RGBA")
    if box[0] >= 900:  # a background must be a real picture, not a small or blank panel
        from PIL import ImageStat
        spread = sum(ImageStat.Stat(im.convert("RGB").resize((64, 36))).stddev) / 3
        if im.width < 400 or spread < 14:
            raise ValueError("background is too small or plain")
    im.thumbnail(box, Image.LANCZOS)
    dest = ROOT / (dest_stem + ".webp")
    dest.parent.mkdir(parents=True, exist_ok=True)
    im.save(dest, "WEBP", quality=80, method=5)
    return dest.relative_to(ROOT).as_posix()


def picture_for(item, candidates, folder, old):
    """Try each (url, fit) in turn; fall back to last week's picture if all fail."""
    stem = f"img/{folder}/{slugify(item['name'])}"
    for url, fit in candidates:
        if not https(url):
            continue
        try:
            item["image"] = save_picture(url, stem, (900, 600) if fit == "cover" else (400, 240))
            item["fit"] = fit
            return
        except Exception as err:
            print(f"  picture for {item['name']} from {host(url)} failed: {err}", file=sys.stderr)
    prev = old.get(item["name"].lower()) or {}
    if prev.get("image") and (https(prev["image"]) or (ROOT / prev["image"]).exists()):
        item["image"], item["fit"] = prev["image"], prev.get("fit", "cover")


def event_art():
    """Card art and logos from Hack Club's events API, keyed by slug, name and site."""
    data = json.loads(fetch(EVENTS))
    events = data.get("data", data) if isinstance(data, dict) else data
    found = {}
    for e in events if isinstance(events, list) else []:
        bg = e.get("background") or {}
        art = {"bg": bg.get("imageUrl") if bg.get("type") != "color" else "", "logo": e.get("logoUrl") or ""}
        for key in (slugify(e.get("slug")), slugify(e.get("name")), host(e.get("url"))):
            if key:
                found.setdefault(key, art)
    return found


def add_pictures(result, old_programs, old_hackathons):
    try:
        art = event_art()
    except Exception as err:
        print(f"events API failed: {err}; using share images only", file=sys.stderr)
        art = {}
    for p in result.get("programs", []):
        p.pop("image", None), p.pop("fit", None)
        a = art.get(host(p.get("url"))) or art.get(slugify(p["name"])) or {}
        try:
            share = og_image(p.get("url"))
        except Exception:
            share = ""
        picture_for(p, [(a.get("bg"), "cover"), (share, "cover"), (a.get("logo"), "contain")], "programs", old_programs)
    for h in result.get("hackathons", []):
        src = h.pop("_banner", ""), h.pop("_logo", "")
        h.pop("image", None), h.pop("fit", None)
        picture_for(h, [(src[0], "cover"), (src[1], "contain")], "hackathons", old_hackathons)
    # remove pictures nothing points to any more
    used = {x.get("image") for k in ("programs", "hackathons") for x in result.get(k, [])}
    for folder in ("programs", "hackathons"):
        for f in (ROOT / "img" / folder).glob("*.webp"):
            if f.relative_to(ROOT).as_posix() not in used:
                f.unlink()


def clean(text, limit=170):
    text = html.unescape(re.sub(r"<[^>]+>", " ", text or ""))
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) > limit:
        text = text[: limit - 1].rsplit(" ", 1)[0].rstrip(",;:") + "…"
    return text


def https(url):
    url = (url or "").strip()
    return url if re.match(r"^https://[^\s\"'<>]+$", url) else ""


def parse_day(s):
    s = (s or "").strip()
    m = re.match(r"(\d{4})-(\d{2})-(\d{2})", s)
    if m:
        return dt.date(int(m[1]), int(m[2]), int(m[3]))
    for fmt in ("%a, %d %b %Y %H:%M:%S %Z", "%a, %d %b %Y %H:%M:%S %z"):
        try:
            return dt.datetime.strptime(s, fmt).date()
        except ValueError:
            pass
    return None


def fmt_day(d, with_year=True):
    return d.strftime("%b ") + str(d.day) + (d.strftime(", %Y") if with_year else "")


def local(tag):
    return tag.rsplit("}", 1)[-1].lower()


def programs_from_feed(today):
    root = ET.fromstring(fetch(FEED))
    out = []
    for item in root.iter():
        if local(item.tag) != "item":
            continue
        f = {}
        for child in item:
            f.setdefault(local(child.tag), (child.text or "").strip())
        name = clean(f.get("title"), 60)
        url = https(f.get("link"))
        desc = f.get("description", "")
        blob = " ".join(f.values())
        status = (f.get("status") or "").lower()
        if not status:
            m = re.search(r"status[:\s]+(ongoing|upcoming|ended|active|completed|draft)", blob, re.I)
            status = m[1].lower() if m else ""
        start = parse_day(f.get("start") or f.get("startdate") or f.get("starts") or "")
        end = parse_day(f.get("end") or f.get("enddate") or f.get("ends") or f.get("deadline") or "")
        if not (start and end):
            m = re.search(r"(\d{4}-\d{2}-\d{2})\D{1,12}(\d{4}-\d{2}-\d{2})", blob)
            if m:
                start, end = start or parse_day(m[1]), end or parse_day(m[2])
        if status in ("active",):
            status = "ongoing"
        if not status:
            status = "upcoming" if (start and start > today) else "ongoing"
        if status not in ("ongoing", "upcoming"):
            continue
        if end and end < today:
            continue
        when = ""
        if status == "upcoming" and start and end:
            when = f"{fmt_day(start, start.year != end.year)} – {fmt_day(end)}"
        elif end:
            when = f"until {fmt_day(end)}"
        desc = re.sub(r"(Runs|Status)[^.]*\.?", "", clean(desc, 400)).strip()
        if not name:
            continue
        out.append({"name": name, "status": status, "when": when, "desc": clean(desc), "url": url,
                    "_end": end.isoformat() if end else "9999"})
    return out


def hackathons_from_api(today):
    data = json.loads(fetch(HACKATHONS))
    events = data if isinstance(data, list) else data.get("events", [])
    out = []
    for e in events:
        start = parse_day(e.get("start") or e.get("startDate") or "")
        end = parse_day(e.get("end") or e.get("endDate") or "") or start
        if not start or start < today:
            continue
        if e.get("virtual"):
            where = "Online"
        else:
            parts = [e.get("city"), e.get("state") or e.get("country")]
            where = ", ".join(p for p in parts if p) or "In person"
        if start == end:
            date = fmt_day(start)
        elif start.year == end.year and start.month == end.month:
            date = f"{start.strftime('%b')} {start.day}–{end.day}, {end.year}"
        else:
            date = f"{fmt_day(start, start.year != end.year)} – {fmt_day(end)}"
        out.append({"name": clean(e.get("name"), 60), "date": date, "where": where,
                    "url": https(e.get("website") or e.get("url")), "_start": start.isoformat(),
                    "_banner": e.get("banner") or "", "_logo": e.get("logo") or ""})
    out.sort(key=lambda x: x["_start"])
    return out[:12]


def main():
    today = dt.date.today()
    current = json.loads(OUT.read_text()) if OUT.exists() else {"programs": [], "hackathons": []}
    old_desc = {p.get("name", "").lower(): p.get("desc", "") for p in current.get("programs", [])}
    old_programs = {p.get("name", "").lower(): p for p in current.get("programs", [])}
    old_hackathons = {h.get("name", "").lower(): h for h in current.get("hackathons", [])}
    result = dict(current)

    try:
        progs = programs_from_feed(today)
        for p in progs:  # keep a hand-written description when the feed has none
            if not p["desc"] or p["desc"].lower().strip(" .") == "hack club event":
                p["desc"] = old_desc.get(p["name"].lower(), "")
        progs.sort(key=lambda p: (p["status"] != "ongoing", p["_end"]))
        for p in progs:
            p.pop("_end", None)
        if progs:
            result["programs"] = progs
        else:
            print("feed returned no programs; keeping the old list", file=sys.stderr)
    except Exception as err:  # keep the old list
        print(f"programs feed failed: {err}; keeping the old list", file=sys.stderr)

    try:
        hacks = hackathons_from_api(today)
        for h in hacks:
            h.pop("_start", None)
        if hacks:
            result["hackathons"] = hacks
        else:
            print("hackathons API returned nothing; keeping the old list", file=sys.stderr)
    except Exception as err:
        print(f"hackathons API failed: {err}; keeping the old list", file=sys.stderr)

    try:
        add_pictures(result, old_programs, old_hackathons)
    except ImportError:
        print("Pillow is not installed; pictures were not refreshed", file=sys.stderr)

    result["updated"] = today.isoformat()
    result["source"] = "Hack Club events feed (hackclub.com/api/v1/events/rss) and hackathons.hackclub.com"
    OUT.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    print(f"{len(result.get('programs', []))} programs, {len(result.get('hackathons', []))} hackathons")


if __name__ == "__main__":
    main()
