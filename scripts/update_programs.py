#!/usr/bin/env python3
"""Refresh programs.json with current Hack Club programs and upcoming hackathons.

Run by .github/workflows/update-programs.yml every week (and on demand).
Sources:
  - Hack Club events feed: https://hackclub.com/api/v1/events/rss
  - Hackathons list:       https://hackathons.hackclub.com/api/events/upcoming
If a source fails or returns nothing, that part of programs.json is kept as it was,
so the site never ends up with an empty list.
"""
import datetime as dt
import html
import json
import re
import sys
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "programs.json"
FEED = "https://hackclub.com/api/v1/events/rss"
HACKATHONS = "https://hackathons.hackclub.com/api/events/upcoming"
UA = {"User-Agent": "westview-hack-club-site/1.0 (+https://westviewhackclub.me)"}


def fetch(url):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read()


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
                    "url": https(e.get("website") or e.get("url")), "_start": start.isoformat()})
    out.sort(key=lambda x: x["_start"])
    return out[:12]


def main():
    today = dt.date.today()
    current = json.loads(OUT.read_text()) if OUT.exists() else {"programs": [], "hackathons": []}
    old_desc = {p.get("name", "").lower(): p.get("desc", "") for p in current.get("programs", [])}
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

    result["updated"] = today.isoformat()
    result["source"] = "Hack Club events feed (hackclub.com/api/v1/events/rss) and hackathons.hackclub.com"
    OUT.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    print(f"{len(result.get('programs', []))} programs, {len(result.get('hackathons', []))} hackathons")


if __name__ == "__main__":
    main()
