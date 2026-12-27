"""ORR local resettlement providers -> org records.

The Office of Refugee Resettlement lists the local offices of the resettlement
agencies on one page (acf.gov): by state, the office's name, linked to its
website, and its city. In autumn 2026 this page took the place of one page per
state. Those gave phone numbers too, and this one does not, so an office that was
on them keeps the number it had. Federal public domain. acf.gov's WAF challenges
non-browser clients, so fetches use BROWSER_UA (rhy.py convention).

Providers default to family-support only: the page doesn't say which provide legal
services, so immigration-legal is never guessed.

Usage: python3 -m pipeline.orr [--force]
"""
import html
import re
import sys
from collections import defaultdict

from .emit import Places, keep_ids, replace_records, today, write_source
from .util import BROWSER_UA, Flow, SOURCES, fetch

URL = "https://acf.gov/orr/programs-services/refugees/contacts/LRPs"

# a state's anchor and name, then the list of its providers
STATE_RE = re.compile(r'<a class="ck-anchor[^>]*></a>([^<]+)</p>\s*<ul>(.*?)</ul>', re.S)
PROVIDER_RE = re.compile(
    r'<li[^>]*>\s*<a[^>]*href="(https?://[^"]+)"[^>]*>(.*?)</a>(.*?)</li>', re.S)

STATE_NAMES = {
    "alabama": "al", "alaska": "ak", "arizona": "az", "arkansas": "ar",
    "california": "ca", "colorado": "co", "connecticut": "ct",
    "delaware": "de", "district of columbia": "dc", "florida": "fl",
    "georgia": "ga", "hawaii": "hi", "idaho": "id", "illinois": "il",
    "indiana": "in", "iowa": "ia", "kansas": "ks", "kentucky": "ky",
    "louisiana": "la", "maine": "me", "maryland": "md",
    "massachusetts": "ma", "michigan": "mi", "minnesota": "mn",
    "mississippi": "ms", "missouri": "mo", "montana": "mt", "nebraska": "ne",
    "nevada": "nv", "new hampshire": "nh", "new jersey": "nj",
    "new mexico": "nm", "new york": "ny", "north carolina": "nc",
    "north dakota": "nd", "ohio": "oh", "oklahoma": "ok", "oregon": "or",
    "pennsylvania": "pa", "rhode island": "ri", "south carolina": "sc",
    "south dakota": "sd", "tennessee": "tn", "texas": "tx", "utah": "ut",
    "vermont": "vt", "virginia": "va", "washington": "wa",
    "west virginia": "wv", "wisconsin": "wi", "wyoming": "wy",
}


TYPOS = {"Bismark": "Bismarck", "Council Buffs": "Council Bluffs"}


def strip_tags(fragment: str) -> str:
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", fragment)).split())


def providers(page: str):
    """Yield (state, name, city, website) for every office on the page."""
    for state, items in STATE_RE.findall(page):
        st = STATE_NAMES.get(strip_tags(state).lower())
        if not st:
            raise SystemExit(f"orr: unknown state {strip_tags(state)!r}")
        for url, name, rest in PROVIDER_RE.findall(items):
            city = strip_tags(rest).rpartition(",")[2].strip(" -")
            yield st, strip_tags(name), TYPOS.get(city, city), html.unescape(url)


def main(argv):
    places = Places()
    page = fetch(URL, SOURCES / "orr" / "local-providers.html",
                 force="--force" in argv, ua=BROWSER_UA).read_text(errors="replace")
    by_state = defaultdict(list)
    for st, name, city, website in providers(page):
        rec = {
            "_state": st, "_place_slug": "", "_name": name,
            "categories": ["family-support"],
            "description": "Refugee resettlement agency — local "
                           "affiliate listed in the ORR state directory.",
        }
        if city:
            rec["address"] = Flow(city=city, state=st)
            rec["service_area"] = Flow(kind="place", name=city, state=st)
            geoid, _ = places.resolve(st, city)
            if geoid:
                rec["place"] = geoid
        else:
            rec["service_area"] = Flow(kind="state", state=st)
        rec["website"] = website
        by_state[st].append(rec)

    records = [rec for recs in by_state.values() for rec in recs]
    if len(by_state) < 40 or len(records) < 200:
        raise SystemExit(f"orr: only {len(records)} providers in {len(by_state)} "
                         "states — expected ~277 in 46; layout changed?")

    source_id = write_source(
        "acf", "orr-state-affiliates",
        kind="directory", publisher="ACF Office of Refugee Resettlement",
        title="Local Resettlement Providers by City and State",
        url=URL, tier="primary",
        notes="The page gives no phone numbers. Those shown are from the per-state "
              "pages it replaced, last read on 2026-09-05.",
    )
    numbers = 0
    for st, recs in by_state.items():
        for rec, old in keep_ids(st, source_id, recs):
            if old.get("phone") and old.get("address") == rec.get("address"):
                rec["phone"] = old["phone"]
                numbers += 1
    for rec in records:
        rec["sources"] = [source_id]
        rec["verified"] = Flow(on=today(), method="scrape")
    print(f"orr: {len(records)} providers in {len(by_state)} states, "
          f"{numbers} with the phone number from before")
    replace_records("orgs", source_id, records)


if __name__ == "__main__":
    main(sys.argv[1:])
