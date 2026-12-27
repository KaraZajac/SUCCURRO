"""Cross-source reconciliation. Runs after all source modules (make build).

Co-located records offering different services (a school that is both a Head
Start center and a summer meal site) are legitimate and left alone. True
duplicates are removed by layered precedence — currently one rule:

- A SAMHSA FindTreatment record sharing a normalized (street, city, state)
  with a VA Facilities record is the same VA-run facility seen through a
  weaker lens (no hours/services); the VA record wins and the SAMHSA copy is
  dropped. Deterministic: re-running modules re-adds copies, re-running
  reconcile re-drops them.

Usage: python3 -m pipeline.reconcile
"""
import copy
import re
import sys

from .emit import MERGED, _reflow, merged_orgs
from .suppress import withhold_location
from .util import DATA, Flow, dump_yaml, load_yaml

_norm = re.compile(r"[^a-z0-9]+")


def norm(text):
    return _norm.sub("", (text or "").lower())


def addr_key(rec):
    a = rec.get("address") or {}
    if not a.get("street") or not a.get("city"):
        return None
    return (norm(a["street"]), norm(a["city"]), a.get("state"))


def source_family(rec):
    src = (rec.get("sources") or [""])[0]
    return src.split("/")[0]


MERGE_FILL = ("address", "geo", "phone", "email", "website", "description",
              "service_area", "parent_org")

LEGAL = {"legal-aid", "immigration-legal"}


def merge_org_duplicates():
    """Same-name, same-state orgs arriving via different source networks are
    the same organization wearing multiple hats (a food bank that is also a
    diaper-bank member; a refugee agency that is also a Catholic Charities).
    Merge: the fuller record wins as base, categories/sources/external_ids union,
    missing scalars fill from the others. The records themselves move to
    data/merged.yaml, where emit finds them when one of the sources is pulled
    again, so module re-runs followed by reconcile converge. The org keeps the id
    it is published under, or takes the lowest of theirs.

    A name that one source lists more than once is an agency with several offices,
    each in a town of its own; those stay apart.

    Domestic violence programs are left out. Merged, they took on the other
    record's street address and office phone and lost their own hotline."""
    parts = {entry["id"]: entry["parts"] for entry in merged_orgs()}
    groups = {}
    for path in sorted((DATA / "orgs").rglob("*.yaml")):
        rec = load_yaml(path)
        key = (norm(rec.get("name", "")), rec["id"].split("/")[0])
        groups.setdefault(key, []).append(rec)

    def path_of(rid):
        return DATA / "orgs" / f"{rid}.yaml"

    merged = hidden = 0
    for group in groups.values():
        entries = [r for r in group if "domestic-violence" not in r["categories"]]
        if len(entries) < len(group):
            # a legal-aid directory lists such a program under its street address
            for rec in entries:
                if LEGAL.issuperset(rec["categories"]) and withhold_location(
                        rec, program=True):
                    dump_yaml(_reflow(rec), path_of(rec["id"]))
                    hidden += 1
        sources = [src for r in entries for src in r["sources"]]
        if (len({r["sources"][0].split("/")[0] for r in entries}) < 2
                or len(set(sources)) < len(sources)):
            continue
        entries.sort(key=lambda r: (-len(r), r["id"]))
        rid = next((r["id"] for r in entries if r["id"] in parts),
                   min(r["id"] for r in entries))
        made_from = [part for r in entries for part in parts.pop(r["id"], None) or [r]]
        base = copy.deepcopy(entries[0])
        for other in entries[1:]:
            for cat in other.get("categories", []):
                if cat not in base["categories"]:
                    base["categories"].append(cat)
            for src in other.get("sources", []):
                if src not in base["sources"]:
                    base["sources"].append(src)
            if other.get("external_ids"):
                ids = dict(other["external_ids"])
                ids.update(base.get("external_ids") or {})
                base["external_ids"] = Flow(ids)
            for field in MERGE_FILL:
                if field not in base and field in other:
                    base[field] = other[field]
            if (other.get("verified", {}).get("on", "") >
                    base.get("verified", {}).get("on", "")):
                base["verified"] = other["verified"]
        for rec in entries:
            path_of(rec["id"]).unlink()
        base["id"], parts[rid] = rid, made_from
        dump_yaml(_reflow(base), path_of(rid))
        merged += len(entries) - 1
    dump_yaml([{"id": rid, "parts": [_reflow(part) for part in parts[rid]]}
               for rid in sorted(parts) if parts[rid]], MERGED)
    print(f"reconcile: merged {merged} cross-source duplicate orgs, withheld the "
          f"address of {hidden} legal-aid listings of domestic violence programs")


def main(argv):
    merge_org_duplicates()
    va_addrs = set()
    files = sorted((DATA / "sites").rglob("*.yaml"))
    for path in files:
        for rec in load_yaml(path) or []:
            if source_family(rec) == "va":
                key = addr_key(rec)
                if key:
                    va_addrs.add(key)

    dropped = 0
    for path in files:
        records = load_yaml(path) or []
        kept = []
        for rec in records:
            if (source_family(rec) == "samhsa" and addr_key(rec) in va_addrs):
                dropped += 1
                continue
            kept.append(rec)
        if len(kept) != len(records):
            if kept:
                dump_yaml(kept, path)
            else:
                path.unlink()
    print(f"reconcile: dropped {dropped} SAMHSA duplicates of VA facilities")


if __name__ == "__main__":
    main(sys.argv[1:])
