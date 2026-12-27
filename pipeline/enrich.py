"""Cross-cutting enrichment post-pass. Runs after modules (make build).

Two gap-fillers, applied in place:
1. place assignment: sites and meetings with geo but no place FK get the
   nearest registry place (state-matched) — fixes city-name variants like
   "Anchroage" that name-matching missed. Orgs get the place their address
   names; half of the modules leave that out.
2. geocoding: site records with a street address but no geo are batched to
   the Census geocoder (free, public domain). Results are cached in
   sources/geocode/cache.json keyed by normalized address, so re-runs only
   geocode new addresses. The monthly refresh starts without a cache and asks
   for all 4,700; if the geocoder does not answer, or does not know an address
   any more, that keeps the position it has in the last commit.

Deterministic given the cache; the cache itself is regenerable.

Usage: python3 -m pipeline.enrich [--no-geocode]
"""
import csv
import io
import json
import re
import subprocess
import sys
import tarfile
import time
import uuid
from http.client import HTTPException
from urllib.request import Request, urlopen

import yaml

from .emit import Places, _reflow
from .util import DATA, ROOT, SOURCES, UA, Flow, _Loader, dump_yaml, load_yaml

GEOCODER = "https://geocoding.geo.census.gov/geocoder/locations/addressbatch"
CACHE = SOURCES / "geocode" / "cache.json"
BATCH = 1000

_norm = re.compile(r"[^a-z0-9]+")


def addr_key(a):
    return "|".join(_norm.sub("", str(a.get(k, "")).lower())
                    for k in ("street", "city", "state", "zip"))


def geocode_batch(rows):
    """rows: list of (key, street, city, state, zip). Returns {key: (lat, lng)}, with
    None for an address the geocoder does not know. It answers every address on a line
    of its own; one that is not in the result was not answered."""
    body = io.StringIO()
    writer = csv.writer(body)
    for i, (key, street, city, state, zipc) in enumerate(rows):
        writer.writerow([i, street, city, state, zipc])
    boundary = uuid.uuid4().hex
    payload = (
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="addressFile"; filename="batch.csv"\r\n'
        f"Content-Type: text/csv\r\n\r\n{body.getvalue()}\r\n"
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="benchmark"\r\n\r\nPublic_AR_Current\r\n'
        f"--{boundary}--\r\n"
    ).encode()
    req = Request(GEOCODER, data=payload, headers={
        "User-Agent": UA,
        "Content-Type": f"multipart/form-data; boundary={boundary}",
    })
    with urlopen(req, timeout=120) as resp:
        text = resp.read().decode("utf-8", "replace")
    out = {}
    for line in csv.reader(io.StringIO(text)):
        if len(line) < 3 or not line[0].isdigit():
            continue
        key = rows[int(line[0])][0]
        out[key] = None
        if line[2] == "Match":
            lng, lat = line[5].split(",")
            out[key] = (round(float(lat), 5), round(float(lng), 5))
    return out


def last_positions():
    """{address key: (lat, lng)} of the sites in the last commit."""
    try:
        files = subprocess.run(["git", "archive", "HEAD", "data/sites"], cwd=ROOT,
                               capture_output=True, check=True).stdout
    except (OSError, subprocess.CalledProcessError) as e:
        print(f"enrich: no last commit to look in ({e})")
        return {}
    known = {}
    with tarfile.open(fileobj=io.BytesIO(files)) as tar:
        for member in filter(tarfile.TarInfo.isfile, tar):
            for rec in yaml.load(tar.extractfile(member), Loader=_Loader) or []:
                if rec.get("geo") and rec.get("address"):
                    known[addr_key(rec["address"])] = (rec["geo"]["lat"], rec["geo"]["lng"])
    return known


def main(argv):
    do_geocode = "--no-geocode" not in argv
    places = Places()
    cache = json.loads(CACHE.read_text()) if CACHE.exists() else {}

    # pass 1: collect addresses needing geocoding (sites only; meetings carry
    # venue geo from their feeds or nothing meaningful to geocode)
    pending = {}
    if do_geocode:
        for path in sorted((DATA / "sites").rglob("*.yaml")):
            for rec in load_yaml(path) or []:
                a = rec.get("address") or {}
                if rec.get("geo") or not a.get("street") or not a.get("city"):
                    continue
                key = addr_key(a)
                if key not in cache:
                    pending[key] = (key, a["street"], a["city"],
                                    (a.get("state") or "").upper(), a.get("zip", ""))
        todo = list(pending.values())
        print(f"geocoding {len(todo)} new addresses (cache holds {len(cache)})")
        CACHE.parent.mkdir(parents=True, exist_ok=True)
        for pause in (0, 30, 300):  # the refresh is hours in by now, so it can wait
            time.sleep(pause if todo else 0)
            for i in range(0, len(todo), BATCH):
                try:
                    cache.update(geocode_batch(todo[i:i + BATCH]))
                except (OSError, HTTPException, ValueError, IndexError) as e:
                    print(f"enrich: {e or type(e).__name__}")
            CACHE.write_text(json.dumps(cache))
            todo = [row for row in todo if row[0] not in cache]
        without = [key for key in pending if cache.get(key) is None]
        print(f"  {len(pending) - len(without)}/{len(pending)} matched")
        if without:
            known = last_positions()
            again = {key: known[key] for key in without if key in known}
            cache.update(again)  # but not on disk: the next run asks for them again
            print(f"  {len(again)} keep the position they had")
        if todo:
            print(f"::warning::the geocoder did not answer for {len(todo)} addresses")

    # pass 2: apply geo from cache + nearest-place assignment
    geo_added = place_added = 0
    for kind in ("sites", "meetings"):
        for path in sorted((DATA / kind).rglob("*.yaml")):
            records = load_yaml(path) or []
            changed = False
            for rec in records:
                if kind == "sites" and not rec.get("geo"):
                    a = rec.get("address") or {}
                    hit = cache.get(addr_key(a)) if a.get("street") else None
                    if hit:
                        rec["geo"] = Flow(lat=hit[0], lng=hit[1])
                        geo_added += 1
                        changed = True
                if rec.get("geo") and not rec.get("place") and rec.get("format") != "online":
                    state = rec["id"].split("/")[0]
                    near = places.nearest(rec["geo"]["lat"], rec["geo"]["lng"])
                    if near and near[0] == state:
                        rec["place"] = near[1]
                        place_added += 1
                        changed = True
            if changed:
                dump_yaml([_reflow(rec) for rec in records], path)
    for path in sorted((DATA / "orgs").rglob("*.yaml")):
        rec = load_yaml(path)
        a = rec.get("address") or {}
        if a.get("city") and not rec.get("place"):
            geoid, _ = places.resolve(a["state"], a["city"])
            if geoid:
                rec["place"] = geoid
                place_added += 1
                dump_yaml(_reflow(rec), path)
    print(f"enrich: {geo_added} geo added, {place_added} place FKs assigned")


if __name__ == "__main__":
    main(sys.argv[1:])
