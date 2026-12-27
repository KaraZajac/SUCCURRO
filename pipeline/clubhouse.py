"""Clubhouse International directory -> US clubhouse org records (mental-health).

Since autumn 2026 the directory is one page (before, one per letter): every
clubhouse in the world is a div whose data- attributes hold its name, address, map
point, phone, email, website and director. Those outside the US are filtered out.
Many of the emails are the director's own; one that contains a part of the
director's name is left out, like the name itself.

Usage: python3 -m pipeline.clubhouse [--force]
"""
import html
import re
import sys
from collections import defaultdict

from .emit import Places, keep_ids, replace_records, today, write_source
from .util import Flow, SOURCES, fetch

URL = "https://clubhouse-intl.org/Clubhouse-Directory"

ITEM_RE = re.compile(r'<div class="dir-map-item"([^>]*)>')
ATTR_RE = re.compile(r'data-([a-z-]+)="([^"]*)"')
ZIP_RE = re.compile(r"\d{5}(-\d{4})?")

STATE_CODES = {
    "alabama": "al", "alaska": "ak", "arizona": "az", "arkansas": "ar",
    "california": "ca", "colorado": "co", "connecticut": "ct", "delaware": "de",
    "district of columbia": "dc", "florida": "fl", "georgia": "ga", "hawaii": "hi",
    "idaho": "id", "illinois": "il", "indiana": "in", "iowa": "ia", "kansas": "ks",
    "kentucky": "ky", "louisiana": "la", "maine": "me", "maryland": "md",
    "massachusetts": "ma", "michigan": "mi", "minnesota": "mn", "mississippi": "ms",
    "missouri": "mo", "montana": "mt", "nebraska": "ne", "nevada": "nv",
    "new hampshire": "nh", "new jersey": "nj", "new mexico": "nm", "new york": "ny",
    "north carolina": "nc", "north dakota": "nd", "ohio": "oh", "oklahoma": "ok",
    "oregon": "or", "pennsylvania": "pa", "puerto rico": "pr", "rhode island": "ri",
    "south carolina": "sc", "south dakota": "sd", "tennessee": "tn", "texas": "tx",
    "utah": "ut", "vermont": "vt", "virginia": "va", "washington": "wa",
    "west virginia": "wv", "wisconsin": "wi", "wyoming": "wy",
}


def norm_phone(raw: str) -> str | None:
    digits = re.sub(r"\D", "", raw)[-10:]
    return f"{digits[:3]}-{digits[3:6]}-{digits[6:]}" if len(digits) == 10 else None


def clubhouses(page: str) -> list[dict]:
    """The data- attributes of every US clubhouse on the page."""
    found = []
    for tag in ITEM_RE.findall(page):
        item = {k: " ".join(html.unescape(v).split()) for k, v in ATTR_RE.findall(tag)}
        # "Hawai`i"
        state = STATE_CODES.get(re.sub(r"[^a-z ]", "", item["state"].lower()))
        if item["country"] == "USA" and state:
            found.append({**item, "state": state})
    return found


def main(argv):
    places = Places()
    page = fetch(URL, SOURCES / "clubhouse-intl" / "directory.html",
                 force="--force" in argv).read_text()
    by_state = defaultdict(list)
    for item in clubhouses(page):
        st, city = item["state"], item["city"]
        address = {"street": item["address"], "city": city, "state": st}
        if ZIP_RE.fullmatch(item["zip"]):
            address["zip"] = item["zip"]
        rec = {
            "_state": st, "_place_slug": "", "_name": item["name"],
            "categories": ["mental-health", "peer-support"],
            "parent_org": "us/clubhouse-international",
            "address": Flow({k: v for k, v in address.items() if v}),
        }
        geoid, _ = places.resolve(st, city)
        if geoid:
            rec["place"] = geoid
        # one entry has "25.8501267 25.8501267"
        lat, lng = (re.match(r"-?\d+\.\d+", item[k]) for k in ("lat", "lng"))
        if lat and lng:
            rec["geo"] = Flow(lat=round(float(lat[0]), 5), lng=round(float(lng[0]), 5))
        phone = norm_phone(item["phone"])
        if phone:
            rec["phone"] = phone
        mailbox = item["email"].partition("@")[0].lower()
        if mailbox and not any(len(part) > 2 and part.lower() in mailbox
                               for part in re.findall(r"\w+", item["director"])):
            rec["email"] = item["email"]
        if item["website"]:
            url = item["website"]
            rec["website"] = url if url.startswith("http") else f"https://{url}"
        by_state[st].append(rec)

    records = [rec for recs in by_state.values() for rec in recs]
    print(f"parsed {len(records)} US clubhouses in {len(by_state)} states")
    if len(records) < 150:
        raise SystemExit(f"clubhouse: only {len(records)} records — expected 150+; aborting")

    source_id = write_source(
        "clubhouse-intl", "international-directory",
        kind="directory", publisher="Clubhouse International",
        title="Clubhouse International directory (US clubhouses)",
        url=URL, tier="primary",
    )
    for st, recs in by_state.items():
        keep_ids(st, source_id, recs)
    for rec in records:
        rec["sources"] = [source_id]
        rec["verified"] = Flow(on=today(), method="scrape")

    records.append({
        "_state": "us", "_place_slug": "", "_name": "Clubhouse International",
        "id": "us/clubhouse-international",
        "categories": ["mental-health", "peer-support"],
        "description": "Global network of Clubhouses offering the Clubhouse model of "
                       "psychosocial rehabilitation for people living with mental illness.",
        "website": "https://clubhouse-intl.org",
        "service_area": Flow(kind="national"),
        "sources": [source_id],
        "verified": Flow(on=today(), method="scrape"),
    })

    replace_records("orgs", source_id, records)


if __name__ == "__main__":
    main(sys.argv[1:])
