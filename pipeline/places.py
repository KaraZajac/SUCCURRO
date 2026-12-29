"""Build the national place registry from Census Bureau gazetteer files.

Places (incorporated places + CDPs) give city/town resolution nationwide; county
subdivisions add the towns of New England, where the town, not the place, is the
operative municipal unit, the boroughs of New York City, and the townships that stand in
addresses elsewhere (pipeline/curated/townships.yaml).
Output: data/places/<state>.yaml, one list per state, sorted by slug.

A city goes by its everyday name, the one that stands in addresses: Census has Nashville
as "Nashville-Davidson metropolitan government (balance)". Until December 2026 its
meetings were filed under the towns around it, as were those of Westport, Connecticut,
and half of Brooklyn's. A slug that a place had before is kept in `aliases`; the site
leads from there to the new page.

Usage: python3 -m pipeline.places [--year 2025] [--force]
"""
import datetime
import re
import sys
import zipfile
from collections import Counter, defaultdict
from pathlib import Path

from .util import DATA, SOURCES, Flow, dump_yaml, fetch, load_yaml, slugify

GAZ = "https://www2.census.gov/geo/docs/maps-data/data/gazetteer/{y}_Gazetteer/{y}_Gaz_{kind}_national.zip"

# LSAD code -> kind token (subset that appears in place/cousub gazetteers)
LSAD_KIND = {
    "25": "city", "43": "town", "47": "village", "21": "borough",
    "57": "cdp", "44": "township", "45": "township", "46": "town",
    "37": "municipality", "53": "city", "62": "city", "00": "other",
}
# suffixes the NAME column appends per LSAD, to strip for display names
SUFFIXES = (
    " city (balance)", " city and borough", " city", " town", " village", " borough",
    " CDP", " township", " municipality", " corporation", " zona urbana", " plantation",
)
# GEOID -> everyday name, former slugs. "Balance" is what Census calls a city that has
# merged with its county, less the towns in it that did not.
EVERYDAY = {
    "0236400": ("Juneau", "juneau-city-and"),
    "0270540": ("Sitka", "sitka-city-and"),
    "0286380": ("Wrangell", "wrangell-city-and"),
    "1303440": ("Athens",),
    "1304204": ("Augusta",),
    "1321017": ("Cusseta", "cusseta-chattahoochee-county-unified-government"),
    "1326156": ("Echols County", "echols-county-consolidated-government"),
    "1332528": ("Georgetown-Quitman County",
                "georgetown-quitman-county-unified-government"),
    "1349008": ("Macon", "macon-bibb-county"),
    "1381128": ("Webster County", "webster-county-unified-government"),
    "1571550": ("Honolulu", "urban-honolulu"),
    "1608830": ("Boise", "boise-city"),
    "2028412": ("Greeley County",),
    "2146027": ("Lexington", "lexington-fayette-urban-county"),
    "2301957936": ("Indian Island",),
    "2302957082": ("Indian Township",),
    "2302957090": ("Pleasant Point",),
    "2502340850": ("Middleborough", "middleboro"),
    "2546598": ("North Attleborough", "north-attleborough-town", "north-attleboro"),
    "3001675": ("Anaconda", "anaconda-deer-lodge-county"),
    "3011397": ("Butte",),
    "3600508510": ("Bronx", "the-bronx"),
    "3651000": ("New York", "new-york-city"),
    "4732742": ("Hartsville", "hartsville-trousdale-county"),
    "4744382": ("Lynchburg", "lynchburg-moore-county-metropolitan-government"),
    "4752006": ("Nashville",),
}
SKIP = {"2148006"}  # Louisville, which is there as a city too

# states where county subdivisions (towns) are the operative municipal layer
COUSUB_STATES = {"ct", "ma", "me", "nh", "ri", "vt"}
# the kinds of them that govern themselves, by the last word of the name: their file has
# no LSAD. The rest is woodland (grants, gores, purchases, unorganized territories).
COUSUB_KIND = {"town": "town", "plantation": "other", "Reservation": "other"}

# elsewhere, GEOID -> everyday name of the townships that stand in addresses
TOWNSHIPS = {geoid: name for names in load_yaml(
    Path(__file__).parent / "curated" / "townships.yaml").values()
    for name, geoid in names.items()}


def clean_name(name: str) -> str:
    for suffix in SUFFIXES:
        if name.endswith(suffix):
            return name[: -len(suffix)]
    return name


def names(row: dict, twins: Counter) -> tuple[str, list[str]]:
    """The everyday name of a place, and the slugs of its other ones."""
    if row["GEOID"] in EVERYDAY:
        name, *former = EVERYDAY[row["GEOID"]]
        return name, former
    if row["GEOID"] in TOWNSHIPS:
        name = TOWNSHIPS[row["GEOID"]]
        bare = name.removesuffix(" Township")
        # a "Colerain Township" may be the other one, if the state has two
        if bare == name and (row["NAME"].endswith(" town") or twins[_twin(row)] > 1):
            return name, []
        return name, [slug for slug in (slugify(f"{bare} Township"), slugify(f"{bare} Twp"))
                      if slug != slugify(name)]
    name = clean_name(row["NAME"])
    # "Agawam Town city": what Massachusetts calls a town that has a city council
    if row["USPS"] == "MA" and name.endswith(" Town"):
        return name.removesuffix(" Town"), [slugify(name)]
    # "Bath (Berkeley Springs)": the second is the one on the map and on the mail
    both = re.fullmatch(r"(.+) \((.+)\)", name)
    if both and row.get("LSAD") != "57":
        return both[2], [slugify(name), slugify(both[1])]
    return name, []


def _twin(row: dict) -> tuple[str, str]:
    return row["USPS"], row["NAME"].replace(" charter ", " ")


def read_gazetteer(year: int, kind: str, force: bool) -> list[dict]:
    cache = SOURCES / "census" / f"{year}_gaz_{kind}_national.zip"
    fetch(GAZ.format(y=year, kind=kind), cache, force=force)
    with zipfile.ZipFile(cache) as z:
        names = [n for n in z.namelist() if n.endswith(".txt")]
        if len(names) != 1:
            raise SystemExit(f"expected exactly one .txt in {cache.name}, got {names}")
        text = z.read(names[0]).decode("utf-8", "replace")
    lines = text.splitlines()
    delim = "|" if "|" in lines[0] else "\t"  # Census switched tab -> pipe in 2025
    header = [h.strip() for h in lines[0].split(delim)]
    rows = []
    for line in lines[1:]:
        if not line.strip():
            continue
        rows.append(dict(zip(header, (v.strip() for v in line.split(delim)))))
    return rows


def kind_of(row: dict, kind_source: str) -> str | None:
    """The kind of a place, or None if it does not belong in the registry."""
    if kind_source == "cousubs":
        if row["USPS"] == "NY" and row["FUNCSTAT"] == "G":
            return "borough"  # governed as a part of New York City
        # the tribal towns of Maine have no status of their own, and are in the list above
        if (row["USPS"].lower() in COUSUB_STATES
                and (row["FUNCSTAT"] in ("A", "C") or row["GEOID"] in EVERYDAY)):
            return COUSUB_KIND.get(row["NAME"].rsplit(" ", 1)[-1])
        if row["GEOID"] in TOWNSHIPS:
            return row["NAME"].rsplit(" ", 1)[-1]  # township; town in New York
        return None
    # keep active/consolidated governments, statistical entities (CDPs), nonfunctioning-
    # but-real ones (Washington DC is coded N), and the balance of a consolidated city (F)
    if row["FUNCSTAT"] not in ("A", "S", "B", "C", "N", "F") or row["GEOID"] in SKIP:
        return None
    return "city" if row["FUNCSTAT"] == "F" else LSAD_KIND.get(row["LSAD"], "other")


def build_records(rows: list[dict], kind_source: str) -> dict[str, list[dict]]:
    by_state: dict[str, list[dict]] = defaultdict(list)
    twins = Counter(map(_twin, rows))
    for row in rows:
        kind = kind_of(row, kind_source)
        if not kind:
            continue
        name, aliases = names(row, twins)
        try:
            geo = Flow(lat=round(float(row["INTPTLAT"]), 5),
                       lng=round(float(row["INTPTLONG"]), 5))
        except (KeyError, ValueError):
            continue
        by_state[row["USPS"].lower()].append({
            "id": row["GEOID"],
            "slug": slugify(name),
            "name": name,
            "state": row["USPS"].lower(),
            "kind": kind,
            "geo": geo,
            **({"aliases": aliases} if aliases else {}),
        })
    return by_state


def add_towns(by_state: dict[str, list[dict]], towns: dict[str, list[dict]]):
    """Census calls the middle of many towns a place, by the name of the town. An address
    does not tell the two apart, so that place stands for the town."""
    for state, records in towns.items():
        known = {rec["slug"] for rec in by_state[state]}
        by_state[state] += [rec for rec in records if rec["slug"] not in known]


def dedupe_slugs(records: list[dict]):
    seen: dict[str, int] = defaultdict(int)
    for rec in records:
        seen[rec["slug"]] += 1
    for rec in records:
        if seen[rec["slug"]] > 1:
            rec["slug"] = f"{rec['slug']}-{rec['id'][-4:]}"
        # Centerville (Thurman) must not answer for the city of Centerville
        aliases = [alias for alias in rec.pop("aliases", []) if alias not in seen]
        if aliases:
            rec["aliases"] = aliases


def main(argv):
    year = 2025
    force = "--force" in argv
    if "--year" in argv:
        year = int(argv[argv.index("--year") + 1])

    by_state = build_records(read_gazetteer(year, "place", force), "place")
    add_towns(by_state, build_records(read_gazetteer(year, "cousubs", force), "cousubs"))

    total = 0
    out_dir = DATA / "places"
    for state, records in sorted(by_state.items()):
        # two places of one state can have the same name; keep both, disambiguate slugs
        records.sort(key=lambda r: (r["slug"], r["id"]))
        dedupe_slugs(records)
        dump_yaml(records, out_dir / f"{state}.yaml")
        total += len(records)
    print(f"wrote {total} places across {len(by_state)} states/territories -> data/places/")

    meta_path = DATA / "meta.yaml"
    meta = load_yaml(meta_path) if meta_path.exists() else {}
    meta.setdefault("counts", {})["places"] = total
    meta["places_gazetteer_year"] = year
    meta["places_built"] = datetime.date.today().isoformat()
    dump_yaml(meta, meta_path)


if __name__ == "__main__":
    main(sys.argv[1:])
