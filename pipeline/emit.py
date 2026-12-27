"""Record emission: place resolution and source-owned record replacement.

Storage layout:
- sites/meetings: per-place LIST files — data/<kind>/<state>/<place-slug>.yaml
  holds a list of records; a record's id is <state>/<place-slug>/<slug>.
- orgs: one file per record — data/orgs/<state>/<slug>.yaml.
- merged.yaml: the orgs that reconcile merged, each with the records it was
  made from.

Each pipeline module owns exactly the records that cite its source id. Re-running
a module drops its old records and writes the new pull (newest wins), leaving
other sources' records untouched. Slugs are uniquified deterministically against
everything already on disk.
"""
import datetime
import re
from collections import defaultdict
from pathlib import Path
from urllib.parse import urlsplit

import yaml

from .corrections import withheld
from .suppress import denylist, withhold_location
from .util import DATA, Flow, dump_yaml, load_yaml, slugify

_norm = re.compile(r"[^a-z0-9]+")


def norm(text: str) -> str:
    return _norm.sub("", text.lower())


class Places:
    """City-name and coordinate -> place lookup built from data/places/."""

    def __init__(self):
        self.by_state: dict[str, dict[str, tuple[str, str]]] = {}
        self._grid: dict[tuple[int, int], list] = {}
        for path in sorted((DATA / "places").glob("*.yaml")):
            index = {}
            for rec in load_yaml(path):
                index.setdefault(norm(rec["name"]), (rec["id"], rec["slug"]))
                lat, lng = rec["geo"]["lat"], rec["geo"]["lng"]
                cell = (int(lat * 2), int(lng * 2))  # ~half-degree grid
                self._grid.setdefault(cell, []).append(
                    (lat, lng, path.stem, rec["id"], rec["slug"]))
            self.by_state[path.stem] = index

    def resolve(self, state: str, city: str) -> tuple[str | None, str]:
        """Return (geoid or None, place path slug). Unmatched cities still get a
        stable slug so records shard sensibly; the validator soft-finds them."""
        if not city:
            return None, "unknown"
        if re.match(r"^\d+(\s|$)", city):
            return None, "unknown"  # a street address leaked into the city field
        state = state.lower()
        index = self.by_state.get(state, {})
        key = norm(city)
        if key in index:
            return index[key]
        # common alias: Saint/St., Mount/Mt., Fort/Ft.
        for a, b in (("saint", "st"), ("mount", "mt"), ("fort", "ft")):
            if key.startswith(a):
                alt = b + key[len(a):]
                if alt in index:
                    return index[alt]
            if key.startswith(b):
                alt = a + key[len(b):]
                if alt in index:
                    return index[alt]
        return None, slugify(city) or "unknown"

    def nearest(self, lat: float, lng: float) -> tuple[str, str, str] | None:
        """Nearest registry place to a coordinate: (state, geoid, slug), or None
        if nothing within ~1.5 degrees. Approximate planar distance — fine for
        assigning a point to its town."""
        cy, cx = int(lat * 2), int(lng * 2)
        best, best_d2 = None, 9.0
        for dy in (-2, -1, 0, 1, 2):
            for dx in (-2, -1, 0, 1, 2):
                for plat, plng, state, geoid, slug in self._grid.get((cy + dy, cx + dx), []):
                    d2 = (plat - lat) ** 2 + ((plng - lng) * 0.78) ** 2
                    if d2 < best_d2:
                        best, best_d2 = (state, geoid, slug), d2
        return best


def today() -> str:
    return datetime.date.today().isoformat()


def write_source(pub_dir: str, slug: str, **fields) -> str:
    """Write/update a first-class source record under data/sources/<pub_dir>/;
    `fields` must include the human-readable `publisher`. Returns the source id."""
    sid = f"{pub_dir}/{slug}"
    rec = {"id": sid, **fields}
    rec.setdefault("retrieved_on", today())
    dump_yaml(rec, DATA / "sources" / pub_dir / f"{slug}.yaml")
    return sid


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
    for rec in sorted(records, key=lambda r: r["_name"]):
        if "id" not in rec:
            rid = base = f"{state}/{slugify(rec['_name'])}"
            n = 2
            while rid in taken:
                rid, n = f"{base}-{n}", n + 1
            taken.add(rid)
            rec["id"] = rid
    return matches


def keep_upstream_ids(kind: str, source_id: str, key: str, records: list[dict]):
    """keep_ids for sites or meetings that carry an id of the source's own, in
    external_ids[key]: one that is on file keeps its id when its name changes, as
    long as it stays in the same town."""
    on_file = {}
    for path in (DATA / kind).rglob("*.yaml"):
        text = path.read_text()
        if source_id in text:
            for old in yaml.load(text, Loader=getattr(yaml, "CSafeLoader", yaml.SafeLoader)):
                if source_id in old["sources"] and key in old.get("external_ids", {}):
                    on_file[old["external_ids"][key]] = old["id"]
    taken = set()
    for rec in records:
        old = on_file.get(rec["external_ids"][key], "")
        if old.startswith(f"{rec['_state']}/{rec['_place_slug']}/"):
            rec["id"] = old
            taken.add(old)
    for rec in sorted(records, key=lambda r: r["_name"]):
        if "id" not in rec:
            rid = base = f"{rec['_state']}/{rec['_place_slug']}/{slugify(rec['_name']) or 'unnamed'}"
            n = 2
            while rid in taken:
                rid, n = f"{base}-{n}", n + 1
            taken.add(rid)
            rec["id"] = rid


def replace_records(kind: str, source_id: str, records: list[dict], keep=None):
    """Replace all records of `kind` owned by `source_id` with `records`.

    Incoming records carry `_state`, `_place_slug`, `_name` (and everything else
    final). Ids are assigned here, uniquified against records kept from other
    sources. Records already carrying `id` keep it, unless another source has it.

    A module that owns a whole family ("foodbank/") passes `keep`, a test for the
    records of a source it could not pull this run. A failed download is not
    evidence that a pantry closed, but without `keep` it deletes every listing
    from that source. Records that pass stay as they are, old verified.on
    included, so the staleness report still catches them.
    """
    base = DATA / kind
    kept: dict[Path, list[dict]] = defaultdict(list)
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
    # where a domestic violence program is stays out in the same way.
    hidden = 0
    for rec in records:
        scrubbed += len(dl.scrub(rec))
        hidden += withhold_location(rec)

    # So does a correction: the row it replaces is withheld on every write, or the
    # wrong listing would come back beside the corrected one under a second id
    # (pipeline/curated/corrections.yaml).
    pulled = len(records)
    records = [rec for rec in records if not withheld(rec)]

    grouped: dict[Path, list[dict]] = defaultdict(list)
    for rec in sorted(records, key=lambda r: (r["_state"], r["_place_slug"], r["_name"])):
        state, place_slug = rec.pop("_state"), rec.pop("_place_slug")
        name = rec.pop("_name")
        stem = slugify(name) or "unnamed"
        prefix = f"{state}/{place_slug}" if kind != "orgs" else state
        rid = rec.pop("id", None) or f"{prefix}/{stem}"
        n = 2
        while rid in taken:
            rid = f"{prefix}/{stem}-{n}"
            n += 1
        taken.add(rid)
        rec = {"id": rid, "name": name, **rec}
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

    msg = f"{kind}: wrote {len(records)} records for {source_id}"
    notes = []
    if scrubbed:
        notes.append(f"{scrubbed} suppressed values stripped")
    if hidden:
        notes.append(f"{hidden} locations withheld")
    if spared:
        notes.append(f"{spared} kept, source not pulled")
    if pulled > len(records):
        notes.append(f"{pulled - len(records)} withheld, corrected by hand")
    print(f"{msg} ({', '.join(notes)})" if notes else msg)
