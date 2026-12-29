# SUCCURRO data model

Everything under `data/` is YAML, one file per record, sharded by state (USPS
two-letter, lowercase) and place slug. Conventions shared with JUDGMENT/TOCSIN/AUSPEX:

- Dates are plain quoted strings `YYYY-MM-DD` — never YAML timestamp objects.
- **Absent means absent** — omit fields the source didn't provide; never write `null`.
  (Exception: a source record may carry `url: null` *with an explanatory note* when no
  live URL exists.)
- Enumerated fields are kebab-case tokens validated against `data/taxonomy/`.
- Foreign keys are id strings; the validator errors on dangling references.
- Slugs are stable forever. Corrections add `aliases:`; ids never change. One exception
  was made in December 2026 for cities, New England towns and New York boroughs whose
  listings had been filed under the towns around them; `docs/moved-2026-12.csv` has the
  3,834 old and new ids.
- Small structured values use YAML flow style (`geo: {lat: 33.7743, lng: -117.9380}`).

## Entities

### Place — `data/places/<state>.yaml` (one file per state, list of records)

The geo backbone: every incorporated place and census-designated place, the towns of New
England, the boroughs of New York City, and the townships that stand in addresses elsewhere
(`pipeline/curated/townships.yaml`), derived from the Census Bureau gazetteer.
Authoritative upstream id = Census `GEOID`: seven digits for a place, ten for a town, a
township or a borough. Where a town and the place in its middle have one name, the place
stands for both. The name is the one that people use and that stands in addresses: Nashville, not
"Nashville-Davidson metropolitan government (balance)". A slug that a place had before is
in `aliases`; the lookup knows it, and the site leads from its old page to the new one.

```yaml
- id: "0630000"            # Census GEOID (string — leading zeros matter)
  slug: garden-grove       # url-safe, unique within state
  name: Garden Grove
  state: ca
  kind: city               # city | town | village | borough | cdp | township
  county: Orange
  geo: {lat: 33.7787, lng: -117.9601}
```

### Organization — `data/orgs/<state>/<slug>.yaml`

The canonical entity: a NAMI affiliate, an AA intergroup, a food bank, a shelter
operator, an LGBTQ+ center. Statewide/national orgs live under the state of their HQ;
national umbrella orgs (AA GSO, Feeding America) use state `us`.

```yaml
id: ca/nami-orange-county          # <state>/<slug>
name: NAMI Orange County
categories: [mental-health, peer-support]   # tokens from taxonomy/services.yaml
parent_org: us/nami                # optional FK — affiliate/chapter hierarchy
website: https://namioc.org
phone: "714-544-8488"              # phones are strings, E.164 or US 10-digit dashed
email: info@namioc.org
service_area: {kind: county, name: Orange, state: ca}   # county | place | state | national
languages: [en, es, vi]            # ISO 639-1
sources: [nami/affiliate-directory-2026]
verified: {on: "2026-07-19", method: scrape}   # method: api | scrape | human
```

### Site — `data/sites/<state>/<place-slug>.yaml` (per-place list file)

A physical location where services are delivered: a pantry address, a shelter, a VA
clinic, a drop-in center. Sites and meetings are stored as **per-place list files**
(all of a town's sites in one YAML list) — at national scale one-file-per-record
would mean 100k+ files; a per-place file keeps a town's services one diffable unit.
Record ids remain `<state>/<place-slug>/<slug>`. `org:` is optional — standalone
facilities (e.g. a treatment center that is its own operator) omit it. Records for
cities that don't match a registry place still shard under the slugified city name;
the validator soft-finds the missing `place` FK. A neighborhood or village that stands in
addresses shards under its own name, with the town that it is in, or else the nearest, as
`place`: North Hollywood is in Los Angeles. Most of these names are those of post offices
(`data/crosswalk/post-offices.yaml`), others are in `pipeline/curated/neighborhoods.yaml`,
and `pipeline/curated/spellings.yaml` has what some sources write for a town's name.

```yaml
id: ca/garden-grove/oc-food-bank-distribution-center
org: ca/oc-food-bank                   # FK
name: OC Food Bank Distribution Center
categories: [food-pantry]
address: {street: 11870 Monarch St, city: Garden Grove, state: ca, zip: "92841"}
place: "0630000"                       # FK → place GEOID
geo: {lat: 33.7743, lng: -117.9380}
phone: "714-897-6670"
hours:                                 # day tokens mon..sun; 24h HH:MM strings
  - {days: [mon, tue, wed, thu, fri], open: "08:00", close: "16:30"}
                                       # note: "1st and 3rd Friday" or "by appointment"
                                       # where they do not hold every week
services: [Food boxes, SNAP application help]   # source-provided labels, free-form
                                   # (categories: is the controlled vocabulary;
                                   # services: preserves upstream detail verbatim)
eligibility: Open to all OC residents; photo ID requested but not required.
cost: free                             # free | sliding-scale | insurance | varies
accessibility: [wheelchair]
sources: [oc-food-bank/locations-page-2026]
verified: {on: "2026-07-19", method: scrape}
```

### Meeting — `data/meetings/<state>/<place-slug>.yaml` (per-place list file)

A recurring group meeting: an AA/NA/Al-Anon meeting, a NAMI support group, a grief
group. May reference a site or carry its own venue; online-only meetings set
`format: online` and omit place/venue.

```yaml
id: ca/garden-grove/serenity-at-seven
name: Serenity at Seven
program: aa                        # aa | na | al-anon | alateen | smart | nami | ...
categories: [recovery-meeting]
org: ca/oc-aa-central-office       # optional FK
schedule:
  - {day: tue, time: "19:00", duration_min: 60}
                                   # note: "2nd Tuesday of each month", or the time
                                   # zone of an online meeting (America/New_York)
format: in-person                  # in-person | online | hybrid
types: [open, discussion]          # program-specific tokens (TSML-derived for 12-step)
venue: {name: St Anselm Church, street: 13091 Galway St, city: Garden Grove, state: ca, zip: "92844"}
place: "0630000"
geo: {lat: 33.7621, lng: -117.9445}
languages: [en]
sources: [oc-aa/meeting-guide-feed-2026]
verified: {on: "2026-07-19", method: api}
```

### Source — `data/sources/<publisher>/<slug>.yaml`

First-class provenance records, AUSPEX-style. Every org/site/meeting cites at least
one. Copyrighted page bodies are never committed — only URL, archive URL, and hash;
raw snapshots live in gitignored `sources/`. `retrieved_on` is the day its newest
records were read, so it stands still while a source cannot be reached.

```yaml
id: nami/affiliate-directory-2026
kind: directory                    # directory | api-feed | dataset | org-website | registry
publisher: NAMI
title: NAMI Affiliate Directory
url: https://www.nami.org/findsupport
archive_url: https://web.archive.org/web/2026.../...
retrieved_on: "2026-07-19"
tier: primary                      # primary (the org itself / official feed)
                                   # secondary (aggregator, e.g. 211)
                                   # tertiary (news, third-party lists)
```

### Taxonomy — `data/taxonomy/services.yaml`

Single file, flat list, hierarchy via `parent`. Tokens referenced by `categories:`
everywhere. Never delete a token; deprecate with `superseded_by`.

## Identity, dedup, precedence

- **Authoritative upstream ids are kept** whenever they exist (Census GEOID, VA
  facility id, BMLT meeting id) in an `external_ids:` map, e.g.
  `external_ids: {bmlt: "1234"}`. Dedup across sources joins on these first, then on
  normalized (name, address) match.
- **A listing keeps its id** when its source renames it, and when others of the same
  name come and go. Each pull is matched with the records on file by upstream id, then
  by name, address and time (`emit.steady_ids`). Only a move to another town changes an
  id, because the town is part of it.
- **Orgs merge by name and state** when different sources list them. The records they
  were made from are in `data/merged.yaml`: pulling one source again replaces its own
  part, and a source that fails to download loses nothing. Domestic violence programs
  are never merged (another record's street address and office phone do not belong next
  to a hotline), nor are the offices of one agency that a source lists one by one.
- **Layered precedence** (JUDGMENT pattern): a record built from a primary source
  (the org's own feed/site or an official government dataset) supersedes one built
  from an aggregator. Provisional records carry `provisional: true` until verified.
- **A meeting is a name, an hour and a place.** A group that meets in a church and on
  Zoom at once is two listings, one under its town and one under `online`; two groups of
  one name in one city are two as well (`emit.seen_before`). A group that meets on
  several days has a listing for each, or one with several entries in `schedule`, as its
  directory has it.
- **Newest wins** within a source (TOCSIN pattern): a re-pull replaces its records.
- **Hand corrections win over every source.** An entry in
  `pipeline/curated/corrections.yaml` replaces the upstream row it names. The listing
  keeps its id, and its `verified.on` stays at the day it was checked until someone
  checks it again.
- **A link leads to the organization or is left out.** The directories go on naming a
  website after its domain was sold, often to a casino. Once a month `pipeline/links.py`
  asks every listed site for one page and writes the lost ones down in
  `data/websites.yaml`; a listing's link to one of them is left out, or replaced where
  the file names a host that works. A site that is not there is `missing` at first, and
  `gone`, without links, when the next check a month later finds nothing either. An email
  address goes when the domain has a new owner. Entries can be made by hand, followed by
  `python3 -m pipeline.links --rewrite`.

## Freshness

`verified: {on, method}` is required on org/site/meeting records. The validator warns
(soft finding) when `on` is older than 180 days for sites/orgs, 90 days for meetings,
and errors on missing stamps. Staleness thresholds live in `pipeline/validate.py`.
