"""SAMHSA FindTreatment.gov locator -> site records (su-treatment / mh-treatment).

Bulk strategy: the developer guide's state-ID queries (limitType=1) return
empty/garbled results in practice, but a single national radius query
(limitType=2, 6,000 km from the CONUS centroid) returns the full facility set
(~26k rows, 14 pages at pageSize=2000). Raw responses cached under
sources/samhsa/. Federal public domain.

The locator shuffles rows that tie in its sort order on every request, so one
pull repeats a few hundred rows at the page edges and misses as many others.
Pulls in three orders miss none.

A facility that treats both addiction and mental illness has two rows, each with
its own details. One record holds both, so nothing in it depends on which row
came first.

Usage: python3 -m pipeline.findtreatment [--force]
"""
import json
import sys
from collections import defaultdict

from .emit import Places, replace_records, today, write_source
from .util import Flow, SOURCES, fetch

API = ("https://findtreatment.gov/locator/exportsAsJson/v2"
       "?sType=both&sAddr=%2239.8,-98.6%22&limitType=2&limitValue=6000000"
       "&pageSize=2000&page={page}&sort={sort}")
SORTS = (0, 1, 2)  # nearest first, farthest first, by name


def categories_for(row):
    for svc in row.get("services") or []:
        if svc.get("f2") == "TC":
            text = (svc.get("f3") or "").lower()
            cats = []
            if "substance use" in text:
                cats.append("su-treatment")
            if "mental health" in text:
                cats.append("mh-treatment")
            if cats:
                return cats
    return ["su-treatment", "mh-treatment"]


SERVICE_GROUPS = ("Service Setting", "Special Programs/Groups Offered")
AGES = ("Children/Adolescents", "Young Adults", "Adults", "Seniors")

LANGUAGE_CODES = {
    "spanish": "es", "french": "fr", "german": "de", "italian": "it",
    "portuguese": "pt", "russian": "ru", "arabic": "ar", "chinese": "zh",
    "mandarin": "zh", "cantonese": "yue", "vietnamese": "vi", "korean": "ko",
    "tagalog": "tl", "polish": "pl", "haitian creole": "ht", "creole": "ht",
    "japanese": "ja", "hindi": "hi", "greek": "el", "hebrew": "he",
    "farsi": "fa", "persian": "fa", "hmong": "hmn", "navajo": "nv",
}


def answers(row, *groups):
    """The items a row gives under the named blocks of the services list."""
    return [item.strip() for svc in row.get("services") or []
            if (svc.get("f1") or "").strip() in groups
            for item in (svc.get("f3") or "").split(";") if item.strip()]


def cost(row):
    paid = " ".join(answers(row, "Payment/Insurance/Funding Accepted",
                            "Payment Assistance Available")).lower()
    if "sliding fee" in paid:
        return "sliding-scale"
    if "no payment accepted" in paid:
        return "free"
    return "varies" if paid else None


def one_sex(rows):
    """Who a facility takes if it takes only men or only women. Only the addiction
    rows say so, and a mental health row can show it is not true of the whole."""
    said = [set(answers(row, "Sex Accepted")) for row in rows]
    for only, who, others in (("Male", "men", "Adult women"), ("Female", "women", "Adult men")):
        if {only} in said and all(s == {only} or not s and
                                  others not in answers(row, *SERVICE_GROUPS)
                                  for s, row in zip(said, rows)):
            return who
    return None


def enrich(rec, rows):
    """Pull help-seeker-relevant detail from the services blocks of a facility's
    rows: settings and special programs into services:, payment terms into cost:,
    language services into languages:, age/sex acceptance into eligibility:."""
    services = dict.fromkeys(item for group in SERVICE_GROUPS for row in rows
                             for item in answers(row, group))
    if services:
        rec["services"] = list(services)
    langs = dict.fromkeys(LANGUAGE_CODES.get(item.lower()) for row in rows
                          for item in answers(row, "Language Services", "Other Languages"))
    langs.pop(None, None)
    if langs:
        rec["languages"] = ["en", *langs]
    ages = {item for row in rows for item in answers(row, "Age Groups Accepted")}
    parts = [", ".join(a.lower() for a in AGES if a in ages)] if ages else []
    who = one_sex(rows)
    if who:
        parts.append(f"{who} only")
    if parts:
        rec["eligibility"] = "Serves " + "; ".join(parts) + "."
    costs = {cost(row) for row in rows} - {None}
    if costs:  # free only if all of it is
        rec["cost"] = ("sliding-scale" if "sliding-scale" in costs
                       else costs.pop() if len(costs) == 1 else "varies")


def point(row):
    try:
        return round(float(row["latitude"]), 5), round(float(row["longitude"]), 5)
    except (KeyError, TypeError, ValueError):
        return None


def same(row):
    """What a row says, without its place in the results."""
    return json.dumps({k: v for k, v in row.items() if k not in ("_irow", "miles")},
                      sort_keys=True)


def fetch_all(force):
    rows = {}
    for sort in SORTS:
        page, total_pages = 1, 1
        while page <= total_pages:
            cache = SOURCES / "samhsa" / "findtreatment" / f"national-{sort}-p{page}.json"
            path = fetch(API.format(page=page, sort=sort), cache, force=force)
            data = json.loads(path.read_text())
            if "rows" not in data:
                raise SystemExit(f"findtreatment: unexpected payload on page {page}: {data}")
            total_pages = data.get("totalPages") or 1
            rows.update((same(row), row) for row in data["rows"])
            page += 1
        print(f"findtreatment: {len(rows)} rows after pull {sort + 1} of {len(SORTS)}")
    if len(rows) < 20000:
        raise SystemExit(f"findtreatment: only {len(rows)} rows — expected ~26k; aborting")
    return [rows[key] for key in sorted(rows)]


def facilities(rows):
    """The rows of each facility: same name, street, city and state."""
    found = defaultdict(list)
    for row in rows:
        name = " ".join(p for p in (row.get("name1"), row.get("name2")) if p).strip()
        if name:
            found[tuple((part or "").strip().lower() for part in (
                row.get("state"), row.get("city"), name, row.get("street1")))].append(row)
    return [sorted(group, key=lambda row: row.get("typeFacility") or "")
            for _, group in sorted(found.items())]


def main(argv):
    force = "--force" in argv
    places = Places()
    source_id = write_source(
        "samhsa", "findtreatment",
        kind="dataset", publisher="SAMHSA (BHSIS)",
        title="FindTreatment.gov Treatment Facility Locator",
        url="https://findtreatment.gov/", tier="primary",
    )

    records, skipped_state = [], 0
    for rows in facilities(fetch_all(force)):
        def first(field):
            return next((row[field] for row in rows if row.get(field)), None)

        name = " ".join(p for p in (rows[0].get("name1"), rows[0].get("name2")) if p).strip()
        city = (first("city") or "").strip()
        st = (first("state") or "").strip().lower()
        if st not in places.by_state:
            skipped_state += len(rows)
            continue
        geoid, place_slug = places.resolve(st, city)
        cats = {cat for row in rows for cat in categories_for(row)}
        rec = {
            "_state": st, "_place_slug": place_slug, "_name": name,
            "categories": [c for c in ("su-treatment", "mh-treatment") if c in cats],
            "address": Flow({k: v for k, v in {
                "street": first("street1"), "city": city,
                "state": st, "zip": (first("zip") or "")[:5] or None,
            }.items() if v}),
        }
        if geoid:
            rec["place"] = geoid
        points = [p for p in dict.fromkeys(map(point, rows)) if p]
        if len(points) > 1:  # they disagree: the one in the facility's own town
            points.sort(key=lambda p: geoid not in (places.nearest(*p) or ()))
        if points:
            rec["geo"] = Flow(lat=points[0][0], lng=points[0][1])
        phone = next((row["phone"] for row in rows
                      if sum(c.isdigit() for c in row.get("phone") or "") >= 10), None)
        if phone:  # some rows give an area code and no more
            rec["phone"] = phone
        if first("website"):
            rec["website"] = first("website")
        enrich(rec, rows)
        rec["sources"] = [source_id]
        rec["verified"] = Flow(on=today(), method="api")
        records.append(rec)
    if skipped_state:
        print(f"skipped {skipped_state} rows in states/territories outside the place registry")

    replace_records("sites", source_id, records)


if __name__ == "__main__":
    main(sys.argv[1:])
