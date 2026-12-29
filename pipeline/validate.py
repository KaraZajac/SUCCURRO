"""Validation gate. Hard errors exit 1; soft findings are reported but non-fatal.

Hard: id/path mismatch, missing required fields, unknown taxonomy tokens, dangling
foreign keys, malformed dates/geo, domestic violence programs whose location shows,
links and phone numbers that cannot work, hand corrections that data/ does not carry,
a data/merged.yaml that does not fit data/orgs.
Soft: stale verification stamps, sites/meetings missing geo or place.
Due: a source whose listings go stale within a month, because nothing has read it since.
The monthly refresh turns red over these, so that somebody does.

If the `jsonschema` package is installed, full JSON Schema conformance
(schemas/succurro.schema.json) runs as well; the native checks above never depend
on it, so the gate works on a bare stdlib+pyyaml install.

Usage: python3 -m pipeline.validate [--conformance-only]
"""
import datetime
import json
import re
import sys
from collections import Counter

from .anonymity import withhold_people
from .contacts import tidy
from .corrections import entries as corrections, withheld
from .emit import MERGED, NEIGHBORHOODS, OFFICES, SPELLINGS, merged_orgs, norm
from .suppress import CONTACT_FIELDS, denylist, withhold_location
from .places import TOWNSHIPS
from .util import DATA, ROOT, load_yaml, slugify

DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
STALE_DAYS = {"orgs": 180, "sites": 180, "meetings": 90}

errors: list[str] = []
findings: list[str] = []
checked: Counter = Counter()  # listings by source, limit and the day of the last check


def err(msg):
    errors.append(msg)


def soft(msg):
    findings.append(msg)


def load_all(subdir):
    """Yield (relpath, record) for every YAML record file under data/<subdir>/."""
    base = DATA / subdir
    if not base.exists():
        return
    for path in sorted(base.rglob("*.yaml")):
        rel = path.relative_to(DATA)
        rec = load_yaml(path)
        yield rel, path, rec


def check_date(rel, field, value):
    if not isinstance(value, str) or not DATE_RE.match(value):
        err(f"{rel}: {field} is not a YYYY-MM-DD string: {value!r}")


def check_verified(rel, rec, kind, today):
    v = rec.get("verified")
    if not isinstance(v, dict) or "on" not in v or "method" not in v:
        err(f"{rel}: missing verified: {{on, method}} stamp")
        return
    check_date(rel, "verified.on", v["on"])
    if DATE_RE.match(str(v["on"])):
        checked[(rec.get("sources") or ["?"])[0], STALE_DAYS[kind], v["on"]] += 1
        age = (today - datetime.date.fromisoformat(v["on"])).days
        if age > STALE_DAYS[kind]:
            soft(f"{rel}: stale — verified {age} days ago (threshold {STALE_DAYS[kind]})")


def due(today):
    """One line for every ten listings or more that go stale before the next refresh."""
    for (source, limit, day), n in sorted(checked.items()):
        stale = datetime.date.fromisoformat(day) + datetime.timedelta(limit + 1)
        if n >= 10 and today < stale <= today + datetime.timedelta(31):
            yield f"{source}: {n} listings, last checked on {day}, are out of date from {stale}"


def main(argv):
    conformance_only = "--conformance-only" in argv
    today = datetime.date.today()
    deny = denylist()

    taxonomy = load_yaml(DATA / "taxonomy" / "services.yaml") or []
    tokens = {t["id"] for t in taxonomy}
    for t in taxonomy:
        if t.get("parent") and t["parent"] not in tokens:
            err(f"taxonomy: {t['id']} has unknown parent {t['parent']}")

    places = {}
    for rel, path, recs in load_all("places"):
        for rec in recs or []:
            places[rec.get("id")] = rec
            if rec.get("state") != path.stem:
                err(f"{rel}: place {rec.get('id')} state {rec.get('state')} != file {path.stem}")

    for geoid, name in TOWNSHIPS.items():
        if geoid not in places:
            err(f"townships.yaml: {name} ({geoid}) is not in data/places")
    # pipeline/curated/neighborhoods.yaml says which city a neighborhood is in
    slugs = {(p.get("state"), p.get("slug")) for p in places.values()}
    names = {(p.get("state"), norm(p.get("name", ""))) for p in places.values()}
    pages = set(slugs)
    for key, parts in load_yaml(NEIGHBORHOODS).items():
        state, slug = key.split("/")
        if (state, slug) not in slugs:
            err(f"neighborhoods.yaml: {key} is not in data/places")
        for name in parts:
            if (state, norm(name)) in names:
                err(f"neighborhoods.yaml: Census has {name}, {state.upper()} itself")
            pages.add((state, slugify(name)))
    # the names of post offices, each with the place it is in (pipeline/zips.py)
    for state, offices in (load_yaml(OFFICES) or {}).items():
        for name, geoid in offices.items():
            if places.get(geoid, {}).get("state") != state:
                err(f"post-offices.yaml: {name}, {state.upper()} is in no place of the state")
            pages.add((state, slugify(name)))
    # pipeline/curated/spellings.yaml says which page a misspelled town goes on
    for state, spellings in load_yaml(SPELLINGS).items():
        for name, slug in spellings.items():
            if (state, slug) not in pages:
                err(f"spellings.yaml: {state}/{slug} is no page of a town")
            if (state, norm(name)) in names:
                err(f"spellings.yaml: Census has {name}, {state.upper()} itself")

    source_ids = set()
    for rel, path, rec in load_all("sources"):
        expected = f"{path.parent.name}/{path.stem}"
        if rec.get("id") != expected:
            err(f"{rel}: id {rec.get('id')!r} != path-derived {expected!r}")
        if rec.get("url") is None and "url" in rec and not rec.get("notes"):
            err(f"{rel}: url: null requires an explanatory notes field")
        if "retrieved_on" in rec:
            check_date(rel, "retrieved_on", rec["retrieved_on"])
        source_ids.add(rec.get("id"))

    # orgs are one record per file; sites/meetings are per-place list files
    entity_kinds = ("orgs", "sites", "meetings")
    records_by_kind: dict[str, list] = {k: [] for k in entity_kinds}
    for rel, path, rec in load_all("orgs"):
        records_by_kind["orgs"].append((rel, path, rec))
        if not rec.get("id", "").endswith("/" + path.stem):
            err(f"{rel}: id {rec.get('id')!r} does not match filename {path.stem!r}")
    for kind in ("sites", "meetings"):
        for rel, path, recs in load_all(kind):
            prefix = f"{path.parent.name}/{path.stem}/"
            if not isinstance(recs, list):
                err(f"{rel}: expected a list of records")
                continue
            seen_ids = set()
            for rec in recs:
                records_by_kind[kind].append((rel, path, rec))
                rid = rec.get("id", "")
                if not rid.startswith(prefix):
                    err(f"{rel}: id {rid!r} does not match file shard {prefix!r}")
                if rid in seen_ids:
                    err(f"{rel}: duplicate id {rid!r}")
                seen_ids.add(rid)

    org_ids = {rec.get("id") for _, _, rec in records_by_kind["orgs"]}
    site_ids = {rec.get("id") for _, _, rec in records_by_kind["sites"]}
    counted = sum(len(v) for v in records_by_kind.values())

    # The records behind the merged orgs go back to data/orgs when one of their
    # sources is pulled again, so they pass the same checks.
    for entry in merged_orgs():
        ids = {part["id"] for part in entry["parts"]}
        if len(ids) < 2 or org_ids & ids - {entry["id"]} or entry["id"] not in org_ids:
            err(f"merged.yaml: {entry['id']} does not fit data/orgs — "
                f"run python3 -m pipeline.reconcile")
        records_by_kind["orgs"] += [(MERGED.name, MERGED, part) for part in entry["parts"]]

    for kind in entity_kinds:
        for rel, path, rec in records_by_kind[kind]:
            for cat in rec.get("categories", []):
                if cat not in tokens:
                    err(f"{rel}: unknown category token {cat!r}")
            if not conformance_only:
                for s in rec.get("sources", []) or []:
                    if s not in source_ids:
                        err(f"{rel}: dangling source ref {s!r}")
                if rec.get("place") and rec["place"] not in places:
                    err(f"{rel}: dangling place ref {rec['place']!r}")
                if rec.get("org") and rec["org"] not in org_ids:
                    err(f"{rel}: dangling org ref {rec['org']!r}")
                if rec.get("site") and rec["site"] not in site_ids:
                    err(f"{rel}: dangling site ref {rec['site']!r}")
                if rec.get("dv_confidential") and rec.get("address"):
                    err(f"{rel}: dv_confidential record must not carry an address")
                if withhold_location(dict(rec)):
                    err(f"{rel}: {rec.get('id')} is a domestic violence program and shows "
                        f"where it is — emit withholds the street, zip and geo on every "
                        f"write (pipeline/suppress.py)")
                if withhold_people(dict(rec)):
                    err(f"{rel}: {rec.get('id')} names a member of the group — "
                        f"run python3 -m pipeline.anonymity")
                for field in tidy(dict(rec)):
                    err(f"{rel}: {rec.get('id')} has a {field} that cannot work or leads "
                        f"elsewhere, {rec[field]!r} — run python3 -m pipeline.links --rewrite "
                        f"(pipeline/contacts.py, data/websites.yaml)")
                for field in CONTACT_FIELDS:
                    if field in rec and deny.blocks(rec[field], field):
                        err(f"{rel}: {rec.get('id')} carries a suppressed {field} "
                            f"(pipeline/curated/suppressed.yaml) — "
                            f"run python3 -m pipeline.suppress")
                if withheld(rec):
                    err(f"{rel}: {rec.get('id')} is a feed row that is made up, or was "
                        f"corrected by hand (pipeline/curated/corrections.yaml: "
                        f"run python3 -m pipeline.corrections)")
                check_verified(rel, rec, kind, today)
                if kind in ("sites", "meetings") and rec.get("format") != "online":
                    if "geo" not in rec:
                        soft(f"{rel}: no geo coordinates")
                    if "place" not in rec:
                        soft(f"{rel}: not assigned to a place")

    if not conformance_only:
        sites = {rec.get("id"): rec for _, _, rec in records_by_kind["sites"]}
        for entry in corrections():
            rec = sites.get(entry["id"], {})
            if {**rec, **entry["record"]} != rec:
                err(f"corrections.yaml: data/ does not carry {entry['id']} as corrected — "
                    f"run python3 -m pipeline.corrections")

    try:
        import jsonschema
        schema = json.loads((ROOT / "schemas" / "succurro.schema.json").read_text())
        defs = {"orgs": "org", "sites": "site", "meetings": "meeting"}
        for kind, def_name in defs.items():
            sub = {"$ref": f"#/$defs/{def_name}", "$defs": schema["$defs"]}
            for rel, path, rec in records_by_kind[kind]:
                for e in jsonschema.Draft202012Validator(sub).iter_errors(rec):
                    err(f"{rel}: schema: {e.message}")
        print("conformance: full JSON Schema check ran (jsonschema installed)")
    except ImportError:
        print("conformance: jsonschema not installed — native checks only")

    print(f"checked {counted} entity records, {len(source_ids)} sources, "
          f"{len(places)} places, {len(tokens)} taxonomy tokens, "
          f"{len(deny.by_hash)} suppressed contact values, "
          f"{len(corrections())} hand corrections")
    for f in findings:
        print(f"FINDING: {f}")
    if findings:
        print(f"{len(findings)} soft findings (non-fatal)")
    for d in due(today):
        print(f"DUE: {d}")
    for e in errors:
        print(f"ERROR: {e}", file=sys.stderr)
    if errors:
        print(f"{len(errors)} errors", file=sys.stderr)
        sys.exit(1)
    print("validation gate: clean")


if __name__ == "__main__":
    main(sys.argv[1:])
