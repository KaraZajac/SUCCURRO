"""ZIP (ZCTA) centroids -> data/crosswalk/zips.yaml, for search-by-ZIP, and the
names of the post offices that are no Census places -> data/crosswalk/post-offices.yaml.

Census ZCTA gazetteer, same format/family as the place registry. The site
resolves a ZIP's centroid to the nearest served community at build time, so
this stays a pure geo table (~33k entries). Public domain.

The names come from the ZIP Code Business Patterns, in which the Census Bureau gives each
ZIP code its post office. One in six is not in the place registry: parts of cities (North
Hollywood), and villages outside of any town (Conifer, Colorado). Each is written with the
place that the middle of its ZIP codes is in, or else with the nearest. Left out are the
names that the registry has in other words, like Port Hadlock for Port Hadlock-Irondale,
and those in New England, where the town counts.

Run it again after a new gazetteer: python3 -m pipeline.zips [--year 2025] [--force]
"""
import csv
import io
import re
import sys
import zipfile
from collections import Counter, defaultdict
from math import hypot

from .emit import NEW_ENGLAND, OFFICES, Places
from .geometry import read_dbf, read_shp
from .places import read_gazetteer
from .util import DATA, SOURCES, dump_yaml, fetch, load_yaml, slugify

SHORT = {"saint": "st", "sainte": "ste", "mount": "mt", "fort": "ft"}
# the same town as one in the registry, though the words do not show it
TWINS = {("ar", "Helena"), ("hi", "Kamuela"), ("ky", "Middlesboro"),
         ("md", "Andrews Air Force Base"), ("ut", "Heber City")}
SAME = .22  # in degrees; 15 miles, since a ZIP code can be a whole valley
PATTERNS = ("https://www2.census.gov/programs-surveys/cbp/datasets/{y}/"
            "zbp{yy:02}totals.zip")
BOUNDARIES = "https://www2.census.gov/geo/tiger/GENZ{y}/shp/cb_{y}_us_place_500k.zip"


def read_zip(url: str, force: bool) -> dict[str, bytes]:
    """The files of a ZIP archive of the Census Bureau, by the ending of their name."""
    cache = SOURCES / "census" / url.rsplit("/", 1)[-1]
    fetch(url, cache, force=force)
    with zipfile.ZipFile(cache) as z:
        return {name.rsplit(".", 1)[-1]: z.read(name) for name in z.namelist()}


class Boundaries:
    """Which place a coordinate is in."""

    def __init__(self, year: int, force: bool):
        files = read_zip(BOUNDARIES.format(y=year), force)
        self.grid = defaultdict(list)
        for row, rings in zip(read_dbf(files["dbf"]), read_shp(files["shp"])):
            lngs, lats = zip(*(point for ring in rings for point in ring))
            box = min(lngs), max(lngs), min(lats), max(lats)
            for x in range(int(box[0] * 4) - 1, int(box[1] * 4) + 2):
                for y in range(int(box[2] * 4) - 1, int(box[3] * 4) + 2):
                    self.grid[x, y].append((row["GEOID"], box, rings))

    def at(self, lat: float, lng: float) -> str | None:
        for geoid, (west, east, south, north), rings in self.grid[int(lng * 4), int(lat * 4)]:
            if west <= lng <= east and south <= lat <= north and _inside(rings, lng, lat):
                return geoid
        return None


def _inside(rings, x: float, y: float) -> bool:
    """A line from the point to the east crosses the boundary an odd number of times."""
    inside = False
    for ring in rings:
        for (x1, y1), (x2, y2) in zip(ring, ring[1:]):
            if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
                inside = not inside
    return inside


def post_offices(zips: dict, year: int, force: bool) -> dict[str, dict[str, str]]:
    """{state: {name: GEOID of the place it is in or next to}}"""
    spots = defaultdict(list)  # (state, name) -> the middles of its ZIP codes
    text = read_zip(PATTERNS.format(y=year - 2, yy=year % 100 - 2), force)["txt"]
    for row in csv.DictReader(io.StringIO(text.decode("latin-1"))):
        if row["zip"] in zips:
            name = re.sub(r"^Mc (.)", r"Mc\1", row["city"].title())
            spots[row["stabbr"].lower(), name].append(zips[row["zip"]])

    places, boundaries = Places(offices=False), Boundaries(year, force)
    out = defaultdict(dict)
    for state in sorted(set(places.by_state) - NEW_ENGLAND):
        registry = load_yaml(DATA / "places" / f"{state}.yaml")
        known = {rec["id"] for rec in registry}
        for (st, name), middles in sorted(spots.items()):
            if st != state or (st, name) in TWINS or places.resolve(state, name)[0]:
                continue
            near = sorted((_far(rec, middles), rec["id"], rec["name"]) for rec in registry)
            within = Counter(geoid for middle in middles
                             if (geoid := boundaries.at(*middle)) in known)
            geoid = within.most_common(1)[0][0] if within else near[0][1]
            if not any(_same_town(name, other) for far, other_id, other in near
                       if far < SAME or other_id == geoid):
                out[state][name] = geoid
    return dict(out)


def _far(rec: dict, middles: list) -> float:
    return min(hypot(rec["geo"]["lat"] - lat, (rec["geo"]["lng"] - lng) * .78)
               for lat, lng in middles)


def _same_town(name: str, other: str) -> bool:
    """Whether the words of the one name are all in the other: Pryor is Pryor Creek. But
    East Amherst is not Amherst."""
    a, b = ({SHORT.get(word, word) for word in slugify(text).split("-")}
            for text in (name, other))
    return (a <= b or b <= a) and not (a ^ b and a ^ b <= {"north", "south", "east", "west"})


def main(argv):
    year = 2025
    force = "--force" in argv
    if "--year" in argv:
        year = int(argv[argv.index("--year") + 1])
    zips = {}
    for row in read_gazetteer(year, "zcta", force):
        try:
            zips[row["GEOID"]] = [round(float(row["INTPTLAT"]), 4),
                                  round(float(row["INTPTLONG"]), 4)]
        except (KeyError, ValueError):
            continue
    if len(zips) < 30000:
        raise SystemExit(f"zips: only {len(zips)} ZCTAs — expected ~33k")
    dump_yaml(zips, DATA / "crosswalk" / "zips.yaml")
    print(f"wrote {len(zips)} ZCTA centroids -> data/crosswalk/zips.yaml")

    names = post_offices(zips, year, force)
    dump_yaml(names, OFFICES)
    print(f"wrote {sum(map(len, names.values()))} names -> data/crosswalk/post-offices.yaml")


if __name__ == "__main__":
    main(sys.argv[1:])
