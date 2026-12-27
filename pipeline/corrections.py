"""Hand corrections: listings whose upstream feed is wrong.

pipeline/curated/corrections.yaml holds, for each one, the upstream rows to
withhold and the listing to publish in their place; its header says why an edit
to data/ alone does not hold. It is consulted in three places:

- emit.replace_records  — every module write, so a re-pull cannot bring the
                          wrong listing back
- this module           — puts the corrected listing and its sources in data/
- validate              — hard error if a withheld row is in data/, or if a
                          corrected listing is missing or differs from its entry

The rows that directories hold to test themselves ("Example Site B", 123 Western
Drive) are withheld in the same places.

Only the file that holds the listing is rewritten. replace_records would re-dump
all of data/sites, and a one-listing correction should read as one in the diff.

Usage: python3 -m pipeline.corrections
"""
import re
from functools import cache

from .util import DATA, ROOT, dump_yaml, load_yaml

LIST = ROOT / "pipeline" / "curated" / "corrections.yaml"

MADE_UP = re.compile(r"(?:test|example|sample|dummy) (?:organi[sz]ation|location|site|"
                     r"pantry|meeting|group|agency|chapter|clinic|record)\b", re.I)

_words = re.compile(r"[a-z0-9]+")


@cache
def entries() -> list[dict]:
    return load_yaml(LIST) or []


def words(text: str | None) -> list[str]:
    return _words.findall((text or "").lower())


def withheld(rec: dict) -> bool:
    """True if `rec` is made up, or an upstream row that a correction replaces: it
    cites the row's source and sits at its address. The street matches on its leading
    words, so a feed that starts to spell out "Avenue" is still caught."""
    if MADE_UP.match(rec.get("_name") or rec.get("name", "")):
        return True
    addr = rec.get("address") or {}
    for entry in entries():
        for row in entry["replaces"]:
            street = words(row["street"])
            if (row["source"] in (rec.get("sources") or [])
                    and words(addr.get("street"))[:len(street)] == street
                    and words(addr.get("city")) == words(row["city"])
                    and addr.get("state") == row["state"]):
                return True
    return False


def main():
    from .emit import _reflow, write_source  # emit imports withheld() from here

    for entry in entries():
        checked_on = entry["checked_on"]
        for src in entry["sources"]:
            fields = {k: v for k, v in src.items() if k != "id"}
            write_source(*src["id"].split("/"), **fields, retrieved_on=checked_on)

        state, place_slug, _ = entry["id"].split("/")
        path = DATA / "sites" / state / f"{place_slug}.yaml"
        rec = {"id": entry["id"], **entry["record"],
               "sources": [src["id"] for src in entry["sources"]],
               "verified": {"on": checked_on, "method": "scrape"}}
        on_disk = load_yaml(path) if path.exists() else []
        kept = [r for r in on_disk if r["id"] != entry["id"] and not withheld(r)]
        dump_yaml(sorted(map(_reflow, [*kept, rec]), key=lambda r: r["id"]), path)
        print(f"corrections: wrote {entry['id']}")


if __name__ == "__main__":
    main()
