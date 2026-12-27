"""SMART Recovery USA meetings -> meeting records (recovery-meeting).

meetings.smartrecovery.org is a server-rendered Django app (Pathminder
Meetings platform) behind Cloudflare — there is no JSON meeting API; the
finder UI only does location-radius searches (geocoding via a
location.pathminder.net proxy). But /sitemap.xml enumerates every meeting
detail page (~1,375 as of 2026-12). A page has the format, town, address,
program, audience, languages and join link of its meeting, but shows the time
in UTC, for the browser to convert. The calendar file it links to has the local
start and end, the IANA timezone and the RRULE. So: crawl sitemap -> detail
pages -> calendar files, cached two files per meeting under
sources/smart/meetings/. (Until autumn 2026 the page held all of it, in an
AddEvent block.) Meetings that are not weekly or every so many weeks are left
out: the site shows a day and a time, which would send people there every week.

Cloudflare's challenge is passive as of 2026-07: plain urllib with the
browser UA passes, so no headless capture step is needed. If that changes,
re-capture with Playwright (site/node_modules has playwright; save each
detail page's HTML to the same cache paths) and re-run — the module builds
entirely from cache. Pages that fail to fetch or parse are skipped with a
warning (and not cached); re-runs fetch only what's missing. Detail pages
carry no coordinates, so records get place FKs via city resolution but no
geo — the validator soft-finds that.

Usage: python3 -m pipeline.smart [--force]
"""
import re
import sys
from html import unescape
from urllib.parse import unquote

from .bmlt import norm_state
from .emit import Places, replace_records, today, write_source
from .util import BROWSER_UA, Flow, SOURCES, fetch, slugify

SITEMAP = "https://meetings.smartrecovery.org/sitemap.xml"
MEETING_URL = "https://meetings.smartrecovery.org/meetings/{}/"

BYDAY = {"SU": "sun", "MO": "mon", "TU": "tue", "WE": "wed",
         "TH": "thu", "FR": "fri", "SA": "sat"}
DAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")  # date.weekday() order

LANGS = {"english": "en", "spanish": "es", "french": "fr", "portuguese": "pt",
         "german": "de", "italian": "it", "mandarin": "zh", "chinese": "zh",
         "russian": "ru", "vietnamese": "vi", "korean": "ko", "japanese": "ja",
         "farsi": "fa", "persian": "fa", "arabic": "ar", "hindi": "hi",
         "tagalog": "tl", "polish": "pl", "american sign language": "ase"}

TAG_RE = re.compile(r"<[^>]+>")
MODE_RE = re.compile(r'class="pm-mode pm-mode--(online|in-person|hybrid)"')
NAME_RE = re.compile(r'<h1 class="pm-page-title">(.*?)</h1>', re.S)
# "4-Point Recovery · Soquel, California", or "· hosted from Hayward, California"
SUB_RE = re.compile(r'<div class="pm-detail__sub">(.*?)</div>', re.S)
FACT_RE = re.compile(r'<span class="pm-fact__label">([^<]+)</span>\s*'
                     r'<span class="pm-fact__value[^"]*">(.*?)(?=<div class="pm-fact">|'
                     r'<div class="pm-about">|$)', re.S)
TERM_RE = re.compile(r'data-term-name="([^"]*)"')
DIRLINK_RE = re.compile(r'href="https://www\.google\.com/maps/dir/\?[^"]*destination=([^"&]+)')
VENUE_RE = re.compile(r'<span class="pm-address__name">([^<]+)</span>')
JOIN_RE = re.compile(r'href="(https://meet\.pathminder\.co/j/[^"?]+)')
CALENDAR_RE = re.compile(r'href="(https://www\.pathminder\.co/meetings/[^/"]+/calendar)/')
START_RE = re.compile(r"^DTSTART;TZID=([^:]+):(\d{4})(\d{2})(\d{2})T(\d{2})(\d{2})", re.M)
END_RE = re.compile(r"^DTEND[^:]*:\d{8}T(\d{2})(\d{2})", re.M)
RRULE_RE = re.compile(r"^RRULE:(\S+)", re.M)


def text(fragment: str) -> str:
    return " ".join(unescape(TAG_RE.sub(" ", fragment)).split())


def day_of(y: int, m: int, d: int) -> str:
    import datetime
    return DAYS[datetime.date(y, m, d).weekday()]


def parse_city_state(blurb: str, by_state):
    """'Soquel, California' -> ('Soquel', 'ca'); None state if not a US state."""
    if "," not in blurb:
        return blurb.strip(), None
    city, state_raw = blurb.rsplit(",", 1)
    return city.strip(), norm_state(state_raw, by_state)


def parse_address(raw: str, by_state):
    """Decoded maps-dir string '4525 Soquel Drive, Soquel, CA, 95073' (state may
    be a full name, zip may be attached or missing, trailing ', USA' possible)
    -> (street, city, state, zip) with state None when not a US state."""
    s = unquote(raw).strip().strip(",")
    s = re.sub(r",?\s*(USA|United States)$", "", s).strip().strip(",")
    zm = re.search(r"(\d{5})(?:-\d{4})?$", s)
    zipc = zm.group(1) if zm else None
    if zm:
        s = s[: zm.start()].strip().strip(",")
    parts = [p.strip() for p in s.split(",") if p.strip()]
    if len(parts) < 2:
        return None, None, None, None
    st = norm_state(parts[-1], by_state)
    if len(parts) == 2:
        # "street+city, ST" (no comma before the city — "305 Elmwood Ave.
        # Alderson, WV"): city can't be split out; caller falls back to the
        # page's home city. Otherwise assume "city-only, ST-less" garble.
        return (None, None, st, zipc) if st else (None, parts[-1], None, zipc)
    if st is None:  # "street, city, State Name" with a stray trailing token
        return None, None, None, None
    if re.fullmatch(r"\d{5}(-\d{4})?", parts[-2]):  # "street, city, zip, ST"
        zipc = zipc or parts[-2][:5]
        parts.pop(-2)
        if len(parts) < 3:
            return None, None, st, zipc
    return ", ".join(parts[:-2]) or None, parts[-2], st, zipc


def split_at_city(raw: str, city: str, st: str, by_state):
    """(street, zip) of an address that has no comma before its city, like "11220
    Clairemont Mesa Blvd San Diego CA 92124". The page names the city elsewhere."""
    m = re.fullmatch(rf"(.+)[\s,]+{re.escape(city)}[\s,]+([A-Za-z. ]+?)[\s,]*"
                     r"(?:(\d{5})(?:-\d{4})?)?(?:[\s,]+(?:USA|United States))?[\s,.]*",
                     unquote(raw).strip(), re.I)
    if not m or norm_state(m[2].strip(" ."), by_state) != st:
        return None, None
    return m[1].strip(" ,"), m[3]


# Per-brand knobs so lifering.py (same Pathminder platform) can reuse parse_page.
BRAND = {
    "program": "smart", "ext_key": "smart", "prefix": "SMART Recovery",
    "url": MEETING_URL,
    # program labels that don't merit inclusion in a fallback meeting name
    "generic_labels": {"4-point recovery", ""},
}


def schedule_of(ics: str) -> tuple[list | None, str | None]:
    """(schedule in the meeting's local time, its timezone) from a calendar file;
    no schedule if the meeting does not come round every week or every few weeks."""
    start, end, rule = (r.search(ics) for r in (START_RE, END_RE, RRULE_RE))
    if not start or not rule:
        return None, None
    rrule = dict(part.split("=", 1) for part in rule[1].split(";") if "=" in part)
    if rrule.get("FREQ") != "WEEKLY":
        return None, None
    tz, y, m, d, hh, mm = start.groups()
    days = [BYDAY[c] for c in rrule.get("BYDAY", "").split(",") if c in BYDAY]
    minutes = ((int(end[1]) * 60 + int(end[2]) - int(hh) * 60 - int(mm)) % 1440
               if end else 0)
    schedule = []
    for day in days or [day_of(int(y), int(m), int(d))]:
        entry = Flow(day=day, time=f"{hh}:{mm}")
        if 0 < minutes <= 480:
            entry["duration_min"] = minutes
        if int(rrule.get("INTERVAL", 1)) > 1:
            entry["note"] = f"every {rrule['INTERVAL']} weeks"
        schedule.append(entry)
    return schedule, tz


def parse_page(html: str, ics: str, mid: int, places: Places, source_id: str,
               brand=BRAND):
    """One meeting detail page and its calendar file -> record dict, or
    (None, why) on skip."""
    mode, name_m, sub_m = (r.search(html) for r in (MODE_RE, NAME_RE, SUB_RE))
    if not mode or not name_m or not sub_m:
        return None, "layout changed"
    schedule, tz = schedule_of(ics)
    if not schedule:
        return None, "not weekly"

    fmt = mode[1]
    home_blurb = text(sub_m[1]).rpartition("·")[2].strip().removeprefix("hosted from ")
    home_city, home_st = parse_city_state(home_blurb, places.by_state)
    street = zipc = None
    city, st = home_city, home_st
    dirm = DIRLINK_RE.search(html)
    if fmt != "online" and dirm:
        raw = unescape(dirm[1])
        found = parse_address(raw, places.by_state)
        zipc = found[3]
        if found[1] and found[2]:
            street, city, st = found[:3]
        elif home_city and home_st:
            # a string that is malformed in another way ("Pleasant HIll. CA", missing
            # state...) leaves the meeting at its home city, without a street
            street, zip_at_end = split_at_city(raw, home_city, home_st, places.by_state)
            zipc = zipc or zip_at_end
    if st is None:
        return None, "not a US state"

    facts = {label.strip(): value for label, value in FACT_RE.findall(html)}

    def terms(*labels):
        return [unescape(t) for label in labels
                for t in TERM_RE.findall(facts.get(label, ""))]

    program_label = next(iter(terms("Program", "Format")), "")
    name = text(name_m[1])
    if not name or name == f"Meeting #{mid}" or slugify(name) == slugify(home_blurb):
        name = f"{brand['prefix']} Meeting #{mid}"
        if program_label and program_label.lower() not in brand["generic_labels"]:
            name = f"{brand['prefix']} {program_label} Meeting #{mid}"

    rec = {
        "_state": st, "_place_slug": "online", "_name": name,
        "program": brand["program"],
        "categories": ["recovery-meeting"],
        "schedule": schedule,
        "format": fmt,
    }
    types = []
    for term in terms("Program", "Format", "Audience"):
        token = slugify(term)
        if token and token not in types and len(types) < 8:
            types.append(token)
    if types:
        rec["types"] = types

    if fmt == "online":
        for entry in schedule:
            entry.setdefault("note", tz)
    else:
        geoid, place_slug = places.resolve(st, city)
        rec["_place_slug"] = place_slug
        vm = VENUE_RE.search(html)
        if vm and not text(vm[1])[:1].isdigit():
            rec["venue_name"] = text(vm[1])
        venue = {"street": street, "city": city, "state": st, "zip": zipc}
        rec["venue"] = Flow({k: v for k, v in venue.items() if v})
        if geoid:
            rec["place"] = geoid

    join = JOIN_RE.search(html)
    if join and fmt != "in-person":
        rec["conference_url"] = join[1]

    langs = []
    for part in text(facts.get("Languages", "")).split("·"):
        code = LANGS.get(part.strip().lower())
        if code and code not in langs:
            langs.append(code)
    if langs:
        rec["languages"] = langs

    rec["url"] = brand["url"].format(mid)
    rec["external_ids"] = Flow(**{brand["ext_key"]: str(mid)})
    rec["sources"] = [source_id]
    rec["verified"] = Flow(on=today(), method="scrape")
    return rec, None


def crawl(ids, cache_dir, places: Places, source_id: str, force: bool, brand=BRAND):
    """Fetch + parse every meeting detail page and calendar file; returns records, and
    a test for the listings on file whose pages could not be read, for replace_records
    to keep. Shared with pipeline.lifering (same platform). Failures are skipped loudly;
    a cached page that is not a meeting page (a captured challenge) is evicted."""
    tag = brand["ext_key"]
    records, seen_exact, fetch_failed, parse_failed = [], set(), [], []
    unread = set()
    for mid in ids:
        cache = cache_dir / "meetings" / f"{mid}.html"
        try:
            html = fetch(brand["url"].format(mid), cache, force=force,
                         ua=BROWSER_UA).read_text()
            calendar = CALENDAR_RE.search(html)
            ics = fetch(calendar[1] + ".ics", cache.with_suffix(".ics"), force=force,
                        ua=BROWSER_UA).read_text() if calendar else ""
        except SystemExit as e:
            print(f"WARNING: {tag} meeting {mid}: {e}")
            fetch_failed.append(mid)
            if "Error 404" not in str(e):  # that one is over
                unread.add(str(mid))
            if len(fetch_failed) > 60:
                raise SystemExit(
                    f"{tag}: too many fetch failures — Cloudflare likely blocking; "
                    f"re-capture pages with a headless browser into {cache_dir}/meetings/")
            continue
        rec, why = parse_page(html, ics, mid, places, source_id, brand)
        if rec is None:
            parse_failed.append(f"{mid} ({why})")
            # a captured Cloudflare challenge lacks the site chrome
            if "athminder" not in html:
                cache.unlink(missing_ok=True)
            continue
        exact = (rec["_name"].lower(), rec["schedule"][0]["day"],
                 rec["schedule"][0]["time"], rec["_state"], rec["_place_slug"])
        if exact in seen_exact:
            continue
        seen_exact.add(exact)
        records.append(rec)

    by_fmt = {}
    for r in records:
        by_fmt[r["format"]] = by_fmt.get(r["format"], 0) + 1
    print(f"{tag}: kept {len(records)} ({by_fmt}), "
          f"{len(fetch_failed)} fetch failures, {len(parse_failed)} parse skips")
    if parse_failed:
        print("parse skips:", ", ".join(parse_failed[:20]),
              "..." if len(parse_failed) > 20 else "")
    return records, lambda rec: rec["external_ids"][tag] in unread


def main(argv):
    force = "--force" in argv
    places = Places()
    cache_dir = SOURCES / "smart"

    sitemap = fetch(SITEMAP, cache_dir / "sitemap.xml", force=force,
                    ua=BROWSER_UA).read_text()
    ids = sorted({int(m) for m in re.findall(
        r"<loc>https://meetings\.smartrecovery\.org/meetings/(\d+)/</loc>", sitemap)})
    if len(ids) < 500:
        raise SystemExit(f"smart: sitemap lists only {len(ids)} meetings — layout changed?")
    print(f"smart: {len(ids)} meetings in sitemap")

    source_id = write_source(
        "smart", "meeting-finder",
        kind="directory", publisher="SMART Recovery USA",
        title="SMART Recovery USA meeting finder (SMARTfinder)",
        url="https://meetings.smartrecovery.org/meetings/", tier="primary",
    )

    records, keep = crawl(ids, cache_dir, places, source_id, force, brand=BRAND)
    if len(records) < 800:
        raise SystemExit(f"smart: only {len(records)} US meetings — expected 800+; aborting")
    replace_records("meetings", source_id, records, keep)


if __name__ == "__main__":
    main(sys.argv[1:])
