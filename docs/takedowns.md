# Takedown and correction log

Every removal or correction request received, and what was done about it. The
release checklist (`docs/RELEASE-CHECKLIST.md` §2) requires that each one has
been honored *and* that the source module prevents re-ingestion — a deletion
alone does not survive the next refresh.

Entries record the request and the remedy, never the withheld value or the
requester's identity. Suppressed contact values live as hashes in
`pipeline/curated/suppressed.yaml`, corrected listings in
`pipeline/curated/corrections.yaml`; see DATA-RIGHTS.md for both mechanisms.

---

## 2026-12-26 — Head Start listing for a school that no longer runs one (ACF)

**Request.** Issue #1, opened 2026-09-14 on behalf of the school, asked that the
Joyful Tots listing in Roseville, MI drop its Head Start program, slots and
operator, show the free Pre-K it offers under GSRP instead, and carry a new
phone number and website.

**Cause.** Upstream, not ours. ACF's Head Start Center Locations layer, last
edited 2026-05-02, still carries the site, and `pipeline/headstart.py` copies
it. The 2026-11-05 refresh stamped the old listing as verified again while the
request was open.

**Checked.** The January 2026 preschool flyer from Macomb ISD and Macomb
Community Action marks the school for GSRP and not for Head Start; the 2025
editions marked both. Macomb ISD's 2026-27 dashboard lists it with 13 GSRP
slots. The phone number asked for was on the school's website until at least
2026-09-06. The website has since changed the numbers of all three campuses, so
the listing carries the one it shows now.

**Honored.** `mi/roseville/joyful-tots` is corrected, under the same id and with
the old name as an alias. Re-ingestion is prevented by
`pipeline/curated/corrections.yaml`, introduced in the same commit: the feed's
row is withheld at `emit.replace_records`, and the validation gate fails if it
returns — verified by running the Head Start module with and without the entry,
which withheld that one row and changed no other listing.

**Confirmed.** The requester has confirmed on issue #1 that the phone number
listed is the right one. The issue was closed on 2026-12-28.

**Outstanding.**
- ACF's layer still carries the old row. The school is taking it up with Macomb
  Community Action. Until it is corrected, the entry in `corrections.yaml` is
  what keeps the old listing out on each refresh.
- v1.0 and v1.1 on Zenodo carry the old listing; the next release will not.

## 2026-09-15 — personal number published as a site contact (USDA SFSP)

**Request.** A private individual reported that their personal phone number was
published as the contact number for the Residencial Enrique Catoni summer meal
site in Vega Baja, PR, and asked for its removal and for the source.

**Cause.** Upstream, not ours. USDA FNS Summer Meals Site Finder (2026 season)
carries the number in the `Site_Phone` field of master record
`Cycle 07_PR_SFSP_0198`; `pipeline/summermeals.py` copies `Site_Phone` verbatim.
The same number sits in `Contact_Phone` on `Cycle 08_PR_SFSP_0171` — a field we
never publish, so it never reached `data/`. Both records are for a season that
ended 2026-06-18; USDA already flags the first as expired.

**Honored.** Removed from `pr/vega-baja/residencial-enrique-catoni`, the only
record in the dataset that carried it. Re-ingestion is prevented by the
denylist introduced in the same commit, applied at `emit.replace_records`,
swept by `make suppress`, and enforced by the validation gate — verified
against seven formatting variants of the number.

**Requester told.** The exact source, both USDA master IDs, the field each uses,
and the route to a correction at USDA FNS and the Puerto Rico state agency.

**Archive.** v1.1 was cut on 2026-09-15 and deposited as
`10.5281/zenodo.22779177`. The concept DOI `10.5281/zenodo.21634583` now
resolves to it, so anyone citing or downloading SUCCURRO gets the corrected
data by default.

**Outstanding.**
- The v1.0 deposits (`10.5281/zenodo.21634584`, `10.5281/zenodo.21634634`)
  still carry the value in `sites.jsonl` and `hsds/phone.csv`. The files of a
  Zenodo version cannot be changed, but its owner can restrict them at any time:
  edit the record, set the visibility to restricted, publish.
- The value predates the removal in public git history.
- Upstream correction at USDA FNS is requested but not confirmed. Until it
  lands, the denylist is what keeps the value out on each refresh.
