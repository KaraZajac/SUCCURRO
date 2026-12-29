"""Record emission: place resolution and source-owned record replacement.

Storage layout:
- sites/meetings: per-place LIST files — data/<kind>/<state>/<place-slug>.yaml
  holds a list of records; a record's id is <state>/<place-slug>/<slug>.
- orgs: one file per record — data/orgs/<state>/<slug>.yaml.
- merged.yaml: the orgs that reconcile merged, each with the records it was
  made from.

Each pipeline module owns exactly the records that cite its source id. Re-running
a module drops its old records and writes the new pull (newest wins), leaving
other sources' records untouched. A record that was there before keeps its id; a
new one gets an id that no record on disk has.
"""
import datetime
import re
import unicodedata
from collections import Counter, defaultdict
from math import hypot
from pathlib import Path
from urllib.parse import urlsplit

from .anonymity import withhold_people
from .contacts import tidy
from .corrections import withheld
from .suppress import denylist, withhold_location
from .util import DATA, Flow, dump_yaml, load_yaml, slugify

_norm = re.compile(r"[^a-z0-9]+")


def norm(text: str) -> str:
    return _norm.sub("", text.lower())


NEIGHBORHOODS = Path(__file__).parent / "curated" / "neighborhoods.yaml"
SPELLINGS = Path(__file__).parent / "curated" / "spellings.yaml"
OFFICES = DATA / "crosswalk" / "post-offices.yaml"
NEW_ENGLAND = {"ct", "ma", "me", "nh", "ri", "vt"}
# how the ZIP codes of New York City begin
BOROUGHS = {"100": "manhattan", "101": "manhattan", "102": "manhattan",
            "103": "staten-island", "104": "bronx", "11004": "queens", "11005": "queens",
            "111": "queens", "112": "brooklyn", "113": "queens", "114": "queens",
            "116": "queens"}


class Places:
    """City-name and coordinate -> place lookup built from data/places/.

    A listing goes on the page of the town in its address. Census does not know every
    name on the mail: Van Nuys is a part of Los Angeles, and Conifer, Colorado, is in no
    town at all. The names of post offices have a page of their own, and so do the few
    others in neighborhoods.yaml; their place is the town they are in, or the nearest."""

    def __init__(self, offices=True):
        self.by_state: dict[str, dict[str, tuple[str, str]]] = {}
        self.offices: dict[str, dict[str, str]] = {}
        self._grid: dict[tuple[int, int], list] = {}
        self._zips: list[tuple[float, float, str]] = []
        parts, slips = load_yaml(NEIGHBORHOODS), load_yaml(SPELLINGS)
        mail = load_yaml(OFFICES) if offices else {}
        for path in sorted((DATA / "places").glob("*.yaml")):
            index, former, within = {}, {}, {}
            offices = {name: (geoid, slugify(name))
                       for name, geoid in mail.get(path.stem, {}).items()}
            for rec in load_yaml(path):
                # Cañon City is Canon City to some, and Caon City to others
                for name in (rec["name"], unicodedata.normalize("NFKD", rec["name"])):
                    index.setdefault(norm(name), (rec["id"], rec["slug"]))
                for alias in rec.get("aliases", []):
                    former.setdefault(norm(alias), (rec["id"], rec["slug"]))
                for name in parts.get(f"{path.stem}/{rec['slug']}", []):
                    within[norm(name)] = (rec["id"], slugify(name))  # a page of its own
                if len(rec["id"]) == 10 and path.stem not in NEW_ENGLAND:
                    continue  # the ZIP code finds a borough, and only the name a township:
                    # the registry has not all of them, and would draw in their neighbors
                lat, lng = rec["geo"]["lat"], rec["geo"]["lng"]
                cell = (int(lat * 2), int(lng * 2))  # ~half-degree grid
                self._grid.setdefault(cell, []).append(
                    (lat, lng, path.stem, rec["id"], rec["slug"]))
            pages = {spot[1]: spot for spot in (*offices.values(), *(within | index).values())}
            former |= {norm(name): pages[slug]
                       for name, slug in slips.get(path.stem, {}).items() if slug in pages}
            self.by_state[path.stem] = within | former | index  # a name comes first
            self.offices[path.stem] = {norm(name): spot[0] for name, spot in offices.items()}

    def resolve(self, state: str, city: str) -> tuple[str | None, str]:
        """Return (geoid or None, place path slug). Unmatched cities still get a
        stable slug so records shard sensibly; the validator soft-finds them."""
        if not city:
            return None, "unknown"
        if re.match(r"^\d+(\s|$)", city):
            return None, "unknown"  # a street address leaked into the city field
        state = state.lower()
        index = self.by_state.get(state, {})
        keys = [norm(city)]
        # common alias: Saint/St., Mount/Mt., Fort/Ft.
        for a, b in (("saint", "st"), ("mount", "mt"), ("fort", "ft")):
            if keys[0].startswith(a):
                keys.append(b + keys[0][len(a):])
            if keys[0].startswith(b):
                keys.append(a + keys[0][len(b):])
        for key in keys:
            if key in index:
                return index[key]
        # a post office of that name: the place it is in, and the page of the name
        offices = self.offices.get(state, {})
        geoid = next((offices[key] for key in keys if key in offices), None)
        return geoid, slugify(city) or "unknown"

    def nearest(self, lat: float, lng: float) -> tuple[str, str, str] | None:
        """Nearest registry place to a coordinate: (state, geoid, slug), or None
        if nothing within ~1.5 degrees. Approximate planar distance — fine for
        assigning a point to its town."""
        borough = self._borough(lat, lng)
        if borough:
            return borough
        cy, cx = int(lat * 2), int(lng * 2)
        best, best_d2 = None, 9.0
        for dy in (-2, -1, 0, 1, 2):
            for dx in (-2, -1, 0, 1, 2):
                for plat, plng, state, geoid, slug in self._grid.get((cy + dy, cx + dx), []):
                    d2 = (plat - lat) ** 2 + ((plng - lng) * 0.78) ** 2
                    if d2 < best_d2:
                        best, best_d2 = (state, geoid, slug), d2
        return best

    def _borough(self, lat: float, lng: float) -> tuple[str, str, str] | None:
        """The borough of New York City that a coordinate is in, by the nearest ZIP code:
        right for 99 listings in 100. The nearest place would be a village outside for half
        of Queens, and the middle of the whole city is in Brooklyn."""
        if not (40.49 < lat < 40.92 and -74.27 < lng < -73.69):
            return None
        if not self._zips:
            zips = load_yaml(DATA / "crosswalk" / "zips.yaml")
            self._zips = [(zlat, zlng, code) for code, (zlat, zlng) in zips.items()
                          if 40.3 < zlat < 41.1 and -74.5 < zlng < -73.5]
        code = min(self._zips, key=lambda z: hypot(z[0] - lat, (z[1] - lng) * 0.78))[2]
        slug = BOROUGHS.get(code[:3]) or BOROUGHS.get(code)
        return ("ny", *self.by_state["ny"][norm(slug)]) if slug else None


def today() -> str:
    return datetime.date.today().isoformat()


def write_source(pub_dir: str, slug: str, **fields) -> str:
    """Write/update a first-class source record under data/sources/<pub_dir>/;
    `fields` must include the human-readable `publisher`. Returns the source id.
    Modules call this before they download anything, so a source on file keeps its
    retrieved_on until replace_records has new records from it. The archive link
    that `make archive` found stays as long as the url does."""
    sid = f"{pub_dir}/{slug}"
    path = DATA / "sources" / pub_dir / f"{slug}.yaml"
    old = load_yaml(path) if path.exists() else {}
    rec = {"id": sid, **fields}
    rec.setdefault("retrieved_on", old.get("retrieved_on") or today())
    if "archive_url" in old and old.get("url") == rec.get("url"):
        rec.setdefault("archive_url", old["archive_url"])
    dump_yaml(rec, path)
    return sid


def date_sources(source_id: str, records: list[dict]):
    """Set retrieved_on, which the site shows, to the day of the newest record."""
    newest = {}
    for rec in records:
        for sid in rec["sources"]:
            if _cites({"sources": [sid]}, source_id):
                newest[sid] = max(newest.get(sid, ""), rec["verified"]["on"])
    for sid, day in newest.items():
        path = DATA / "sources" / f"{sid}.yaml"
        if path.exists():
            dump_yaml({**load_yaml(path), "retrieved_on": day}, path)


FLOW_KEYS = ("geo", "verified", "address", "venue", "external_ids", "service_area")
FLOW_LIST_KEYS = ("schedule", "hours")


def _reflow(rec: dict) -> dict:
    """Re-apply flow style to small structured values on records loaded from
    disk, so re-dumping kept records doesn't flatten earlier formatting."""
    for key in FLOW_KEYS:
        if isinstance(rec.get(key), dict):
            rec[key] = Flow(rec[key])
    for key in FLOW_LIST_KEYS:
        if isinstance(rec.get(key), list):
            rec[key] = [Flow(e) if isinstance(e, dict) else e for e in rec[key]]
    return rec


def _cites(rec: dict, source_id: str) -> bool:
    """True if the record cites source_id. A trailing-slash source_id is a
    prefix match ("aa/" owns every record citing any aa/<feed> source) so a
    multi-feed module owns its whole family, including feeds since removed
    from its registry."""
    sources = rec.get("sources") or []
    if source_id.endswith("/"):
        return any(s.startswith(source_id) for s in sources)
    return source_id in sources


MERGED = DATA / "merged.yaml"


def merged_orgs() -> list[dict]:
    return load_yaml(MERGED) or [] if MERGED.exists() else []


def split_merged(source_id: str) -> set[str]:
    """Take apart the merged orgs that `source_id` has a part in, so that pulling
    it again replaces that part and no other. Without this, an org that a food bank
    list and a refugee agency list share would lose its second half every month the
    second list fails to download. reconcile merges the parts again; the entry stays
    until then, for the id the org is published under. Returns the ids of the parts
    that stay merged, which are still taken."""
    entries, taken = merged_orgs(), set()
    split = False
    for entry in entries:
        parts = entry["parts"]
        if any(_cites(part, source_id) for part in parts):
            (DATA / "orgs" / f"{entry['id']}.yaml").unlink(missing_ok=True)
            for part in parts:
                dump_yaml(_reflow(part), DATA / "orgs" / f"{part['id']}.yaml")
            entry["parts"], split = [], True
        else:
            entry["parts"] = [_reflow(part) for part in parts]
            taken.update(part["id"] for part in parts)
    if split:
        dump_yaml(entries, MERGED)
    return taken


def likeness(a: dict, b: dict) -> float:
    """How alike two orgs are: up to 2 for the words of the name, 1 more if it is
    letter for letter the same, 1 each for the phone, the website and a county or
    town in common. A town in common counts once: HIAS New York and CWS New York
    are strangers."""
    def name(rec):
        return rec.get("_name") or rec["name"]

    def split(text):
        return set(slugify(text, 200).split("-"))

    def words(rec):
        return split(name(rec)) - split(" ".join(common))

    def host(rec):
        host = urlsplit(rec.get("website") or "").netloc.removeprefix("www.")
        return "" if host == "facebook.com" else host

    def areas(rec):
        found = set(re.findall(r"(?:Serves |, )([^,]+?) County", rec.get("description", "")))
        return found | {(rec.get("service_area") or {}).get("name")} - {None}

    common = areas(a) & areas(b)
    return (2 * len(words(a) & words(b)) / (len(words(a) | words(b)) or 1)
            + (name(a) == name(b))
            + bool(a.get("phone") and a["phone"] == b.get("phone"))
            + bool(host(a) and host(a) == host(b))
            + bool(common))


def keep_ids(state: str, source_id: str, records: list[dict]) -> list[tuple[dict, dict]]:
    """Ids never change, but they start out as names, and a directory that redoes
    its site renames half its orgs. For a source that this has happened to: an org
    in `records`, all from one state, that matches a record on file by name, or by
    two other details, keeps that record's id; best matches first. Returns the
    matches as (new, on file)."""
    taken = split_merged(source_id)
    on_file = [load_yaml(p) for p in sorted((DATA / "orgs" / state).glob("*.yaml"))]
    pairs = sorted((-likeness(rec, old), old["id"], i, n) for n, old in enumerate(on_file)
                   if source_id in old["sources"]
                   for i, rec in enumerate(records))
    taken |= {old["id"] for old in on_file if source_id not in old["sources"]}
    matches = []
    for score, rid, i, n in pairs:
        if -score >= 2 and rid not in taken and "id" not in records[i]:
            records[i]["id"] = rid
            taken.add(rid)
            matches.append((records[i], on_file[n]))
    return matches


def seen_before(rec: dict, seen: dict[tuple, list[dict]], town: str | None = None) -> bool:
    """Whether `seen` has this meeting already; if not, it has from now on.

    Directories repeat themselves, and those of neighbors overlap. But a name, an hour
    and a town do not make a meeting: a group that meets in a church and on Zoom at once
    is two listings, and so are two groups of one name in one city. Until December 2026
    the second was dropped, and 490 AA meetings with it that have an address."""
    first = rec["schedule"][0]
    key = (rec["_name"].lower(), first["day"], first["time"], rec["_state"],
           rec["_place_slug"] if town is None else town.lower())
    others = seen.setdefault(key, [])
    if any(_same_spot(rec, other) for other in others):
        return True
    others.append(rec)
    return False


def _same_spot(a: dict, b: dict) -> bool:
    """Whether two meetings can be in the same place: nothing says otherwise."""
    if (a["format"] == "online") != (b["format"] == "online"):
        return False
    if a["format"] == "online":
        # one room has many addresses: zoom.us/j/1, us02web.zoom.us/j/1?pwd=2
        rooms = {urlsplit(rec.get("conference_url") or "").path for rec in (a, b)}
        return len(rooms - {""}) < 2
    street, street2 = (norm((rec.get("venue") or {}).get("street") or "") for rec in (a, b))
    if street and street == street2:
        return True
    if a.get("geo") and b.get("geo"):
        (lat, lng), (lat2, lng2) = ((g["lat"], g["lng"]) for g in (a["geo"], b["geo"]))
        return hypot(lat - lat2, (lng - lng2) * 0.78) < 0.003  # 300 yards
    return not (street and street2)


def _number(rec: dict) -> tuple:
    """The source's own number for a listing."""
    return rec["sources"][0], *sorted((rec.get("external_ids") or {}).items())


def _traits(rec: dict) -> dict[str, set]:
    """What tells records of one name in one town or state apart."""
    spot, geo = rec.get("address") or rec.get("venue") or {}, rec.get("geo")
    return {
        "street": {norm(spot.get("street") or "")},
        "schedule": {(e.get("day"), e.get("time")) for e in rec.get("schedule") or []},
        "geo": {(round(geo["lat"], 3), round(geo["lng"], 3))} if geo else set(),
        "url": {rec.get("url"), rec.get("conference_url")},
        "service_area": {tuple((rec.get("service_area") or {}).values())} - {()},
        **{key: {rec.get(key)} for key in ("venue_name", "phone", "website", "email")},
    }


WEIGHTS = {"street": 3, "schedule": 3, "geo": 2, "url": 2, "service_area": 2,
           "venue_name": 2, "phone": 2, "website": 2, "email": 2}


def _alike(old: dict, new: dict) -> tuple[int, int]:
    """How much two records of one name have in common: what tells them apart, then
    how many fields are the same, the full name (an id has 48 letters of it) too."""
    a, b = _traits(old), _traits(new)
    return (sum(w for key, w in WEIGHTS.items() if (a[key] & b[key]) - {"", None}),
            sum(old[key] == new.get(key) for key in old) + (old["name"] == new["_name"]))


def steady_ids(prefix_of, records: list[dict], before: dict[str, dict], taken: set[str]):
    """Give every record its id: the one it came with, or had `before`, or a new one.

    Ids never change, but they start out as names. A listing keeps its id when the
    source renames it, as long as its town and the source's own number for it stay the
    same, and one more thing: USDA numbers its sites anew every summer. And one name
    in one town can stand for sixty meetings, told apart by a number that used to
    follow the order of the source: one meeting that closed renumbered the rest, and a
    source that shuffles its rows swapped two clinics. Those are matched with the
    records on file by address and time, best match first."""
    new = []
    for rec in records:
        if rec.get("id") and rec["id"] not in taken:
            taken.add(rec["id"])
        else:
            rec.pop("id", None)
            new.append(rec)

    numbers = Counter(map(_number, new)), Counter(map(_number, before.values()))
    known = {_number(rec): rid for rid, rec in before.items()}
    names = defaultdict(list)
    for rec in new:
        prefix, number = prefix_of(rec), _number(rec)
        rid = known.get(number, "")
        if (rid.rsplit("/", 1)[0] == prefix and rid not in taken and len(number) > 1
                and numbers[0][number] == numbers[1][number] == 1
                and (before[rid]["name"] == rec["_name"] or _alike(before[rid], rec)[0])):
            rec["id"] = rid
            taken.add(rid)
        else:
            names[f"{prefix}/{slugify(rec['_name']) or 'unnamed'}"].append(rec)

    on_file = defaultdict(dict)
    for rid, rec in before.items():
        base = f"{rid.rsplit('/', 1)[0]}/{slugify(rec['name']) or 'unnamed'}"
        if base in names and rid not in taken:
            on_file[base][rid] = rec
    for base, recs in names.items():
        old, left = on_file[base], dict(enumerate(recs))
        pairs = [(_alike(was, rec), rid, i)
                 for rid, was in old.items() for i, rec in enumerate(recs)]
        for (much, _), rid, i in sorted(pairs, key=lambda p: p[0], reverse=True):
            # nothing in common but the name: only if there is no other candidate
            if rid in old and i in left and (much or len(old) == len(left) == 1):
                left.pop(i)["id"] = rid
                del old[rid]
                taken.add(rid)
        for rec in left.values():
            rid, n = base, 2
            while rid in taken or rid in before:
                rid, n = f"{base}-{n}", n + 1
            rec["id"] = rid
            taken.add(rid)


def report_losses(before: list[dict], records: list[dict]):
    """Warn when listings are gone by the dozen, or a detail is gone from most of them. A
    site that turns us away halfway leaves out whole states: Indiana had 437 NA meetings
    in July 2026 and 51 from August on. One that starts to load its phone numbers from
    somewhere else breaks no parser either: by December, 1,600 pantries had none."""
    old, new = defaultdict(list), defaultdict(list)
    for recs, by_source in ((before, old), (records, new)):
        for rec in recs:
            by_source[rec["sources"][0]].append(rec)

    def states(recs):
        return Counter(rec.get("_state") or rec["id"].split("/")[0] for rec in recs)

    for sid, was in sorted(old.items()):
        now = new[sid]
        if len(was) >= 20 and len(now) < .7 * len(was):
            print(f"::error::{sid}: {len(was)} listings before, {len(now)} now")
        else:
            left = states(now)
            for state, n in sorted(states(was).items()):
                if n >= 20 and left[state] < n / 2:
                    print(f"::error::{sid}: {n} listings in {state.upper()} before, "
                          f"{left[state]} now")
        # geo and place come later, from enrich
        fields = {key for rec in was for key in rec} - {"id", "name", "geo", "place"}
        for field in sorted(fields) if len(was) >= 10 and now else []:
            had, has = (sum(field in rec for rec in recs) / len(recs) for recs in (was, now))
            if had > .4 and has < had / 2:
                print(f"::error::{sid}: {field} was in {had:.0%} of the listings, "
                      f"now in {has:.0%}")


def replace_records(kind: str, source_id: str, records: list[dict], keep=None):
    """Replace all records of `kind` owned by `source_id` with `records`.

    Incoming records carry `_state`, `_place_slug`, `_name` (and everything else
    final). Ids are assigned here (steady_ids). Records already carrying `id` keep
    it, unless another source has it.

    A module that owns a whole family ("foodbank/") passes `keep`, a test for the
    records of a source it could not pull this run. A failed download is not
    evidence that a pantry closed, but without `keep` it deletes every listing
    from that source. Records that pass stay as they are, old verified.on
    included, so the staleness report still catches them.
    """
    base = DATA / kind
    kept: dict[Path, list[dict]] = defaultdict(list)
    before: dict[str, dict] = {}
    taken: set[str] = set()
    dl = denylist()
    scrubbed = spared = 0

    def replaced(rec: dict) -> bool:
        nonlocal spared
        if not _cites(rec, source_id):
            return False
        if keep and keep(rec):
            spared += 1
            return False
        before[rec["id"]] = rec
        return True

    if kind == "orgs":
        taken = split_merged(source_id)
        for path in sorted(base.rglob("*.yaml")) if base.exists() else []:
            rec = load_yaml(path)
            if replaced(rec):
                path.unlink()
            else:
                taken.add(rec["id"])
    else:
        for path in sorted(base.rglob("*.yaml")) if base.exists() else []:
            remaining = [r for r in load_yaml(path) or [] if not replaced(r)]
            if remaining:
                for r in remaining:  # other sources' records are re-dumped here too
                    scrubbed += len(dl.scrub(r))
                kept[path] = [_reflow(r) for r in remaining]
                taken.update(r["id"] for r in remaining)
            else:
                path.unlink()  # file held only this source's records (or was empty)

    # A removal request outlives the pull it came from: a suppressed contact
    # value is stripped on every write, so re-running a module or the monthly
    # refresh cannot reintroduce it (pipeline/curated/suppressed.yaml). The place
    # where a domestic violence program is stays out in the same way, and so do the
    # members that a 12-step group names in its notes.
    hidden = unnamed = tidied = 0
    for rec in records:
        scrubbed += len(dl.scrub(rec))
        hidden += withhold_location(rec)
        unnamed += withhold_people(rec)
        tidied += len(tidy(rec))

    # So does a correction: the row it replaces is withheld on every write, or the
    # wrong listing would come back beside the corrected one under a second id
    # (pipeline/curated/corrections.yaml).
    pulled = len(records)
    records = [rec for rec in records if not withheld(rec)]

    report_losses(list(before.values()), records)
    records.sort(key=lambda r: (r["_state"], r["_place_slug"], r["_name"]))
    steady_ids(lambda r: r["_state"] if kind == "orgs" else f"{r['_state']}/{r['_place_slug']}",
               records, before, taken)
    grouped: dict[Path, list[dict]] = defaultdict(list)
    for rec in records:
        state, place_slug = rec.pop("_state"), rec.pop("_place_slug")
        rid = rec.pop("id")
        rec = _reflow({"id": rid, "name": rec.pop("_name"), **rec})
        if kind == "orgs":
            grouped[base / state / f"{rid.split('/')[-1]}.yaml"].append(rec)
        else:
            grouped[base / state / f"{place_slug}.yaml"].append(rec)

    if kind == "orgs":
        for path, recs in grouped.items():
            dump_yaml(recs[0], path)
    else:
        merged: dict[Path, list[dict]] = defaultdict(list, kept)
        for path, recs in grouped.items():
            merged[path].extend(recs)
        for path, recs in merged.items():
            dump_yaml(sorted(recs, key=lambda r: r["id"]), path)
    date_sources(source_id, records)

    msg = f"{kind}: wrote {len(records)} records for {source_id}"
    notes = []
    if scrubbed:
        notes.append(f"{scrubbed} suppressed values stripped")
    if hidden:
        notes.append(f"{hidden} locations withheld")
    if unnamed:
        notes.append(f"{unnamed} without the member they named")
    if tidied:
        notes.append(f"{tidied} unusable links, emails or phones")
    if spared:
        notes.append(f"{spared} kept, source not pulled")
    if pulled > len(records):
        notes.append(f"{pulled - len(records)} withheld, made up or corrected by hand")
    print(f"{msg} ({', '.join(notes)})" if notes else msg)
