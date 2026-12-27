# Data rights

The one rule (family-wide): **publish facts and original curation, not third-party
content.** Raw source pages/feeds live only in gitignored `sources/`; what's committed
is factual records (names, addresses, schedules, phone numbers — facts are not
copyrightable) plus URL, archive URL, and retrieval date for every claim.

## Layers

| Layer | Contents | Provenance | Terms |
|---|---|---|---|
| `data/orgs`, `data/sites`, `data/meetings` | Curated factual records | Original curation over sources below | CC BY-NC 4.0 |
| `data/places` | Place registry | US Census Bureau gazetteer | Public domain (US federal) |
| `data/taxonomy`, `docs/`, `schemas/` | Original work | This project | CC BY-NC 4.0 / BSD-3-Clause (code) |
| `data/sources` | Provenance metadata (URLs, dates, hashes) | Original | CC BY-NC 4.0 |
| `sources/` (gitignored) | Raw downloads, scrape caches | Upstream | Upstream terms; never redistributed |

## Per-source terms

| Source | Terms | Handling |
|---|---|---|
| Census, SAMHSA, HRSA, HUD, USDA, VA (CC0), ACF (Head Start, RHY, FVPSA, LIHEAP), IRS EO BMF, EOIR, IHS | US federal public domain | Full use, attributed |
| BMLT (NA), TSML feeds (AA, Recovery Dharma, Refuge Recovery) | Open community feeds, no stated license; Meeting Guide spec is MIT | Facts extracted, feed cited per record; courtesy notification; honor any service-body takedown request |
| Al-Anon WSO locator dataset | Widget data URL, not an offered API; © Al-Anon HQ | Permission email before redistribution; facts-only |
| Mutual Aid Hub | **PDDL 1.0** (public-domain dedication) | Full use, attributed; snapshot early (fragile endpoint) |
| feedam.org HSDS | CC BY-SA / CC BY (inconsistent); relicensing of 211/AmpleHarvest slices questionable | Federal-derived slices usable; rest **not ingestable** — SA share-alike is incompatible with our BY-NC umbrella |
| Eldercare Locator (ACL) | **ODbL 1.0** per data.gov | Share-alike/attribution obligations if ingested — decide before use |
| NAMI, PFLAG, Feeding America, NNEDV, CenterLink, NDBN, MHA, Clubhouse, CCUSA, LSC, 988 roster | Org sites, ToS vary; facts-only | Facts-only re-expression, per-record citation + archive link; throttled, robots-respecting |
| ProPublica Nonprofit Explorer | Attribution + link required; no paywalling | Enrichment only, attributed |
| 211/United Way, findhelp.org | ToS restrict bulk use | **Not bulk-collected.** Manual gap-fill/verification only, cited as secondary |
| domesticshelters.org, OutCare, In The Rooms, Vivery/AccessFood, FoodPantries.org, NFCC, GriefShare, American Cancer Society | ToS prohibit scraping/reuse (verified) | **Not ingested.** Link-out only; Vivery/AmpleHarvest/IAN via partnership ask |
| drugrehabus.org and paid-referral treatment directories | Site discloses it "receives advertising payments from the treatment centers that respond to calls made to the toll-free numbers listed on this website"; "any treatment center receiving calls from the site is a paid advertiser" (verified 2026-09-16) | **Not ingested, not linked.** A paid-placement hotline in front of someone seeking treatment is a referral we are not in a position to vouch for. The underlying facts come from SAMHSA directly (#13, #74) |
| Al-Anon WSO, Immigration Advocates Network | Asked 2026-07-19; no restrictive ToS exists (verified) | No reply by 2026-08-09 → facts-only ingestion, attributed, takedown honored |
| AmpleHarvest | ToS §3 requires prior written consent for redistribution (verified) | **Ingest only on an affirmative yes** |
| ThroughLine, NSPN | No public bulk; partnership-friendly orgs | Contact first — do not scrape |
| NAFC (nafcclinics.org) | Only terms page is a GDPR privacy notice — no anti-scrape/reuse restrictions; robots.txt allows all paths for `*` (verified 2026-07-21) | Facts-only re-expression, attributed; throttled cached crawl |
| BGCA (bgca.org) | No published website ToS (only SMS terms); robots.txt explicitly allows all agents (verified 2026-07-21) | Facts-only re-expression of find-a-club feed, attributed |
| YMCA of the USA (ymca.org) | Terms & Conditions: personal use only; publish/display/exploit requires prior written consent (verified 2026-07-21) | **Not ingested.** Link-out only; partnership ask |
| Pages cited in `pipeline/curated/corrections.yaml` | The listed organization's own site, or the public body that runs the program | Facts-only, one listing at a time, cited per record; never crawled |

## Umbrella license

Dataset (`data/`): **CC BY-NC 4.0**. Code (`pipeline/`, `site/`, `schemas/`): **BSD-3-Clause**.

## Safety and ethics posture

This dataset describes services for people in crisis. Accordingly:

- **Freshness over completeness.** Records failing staleness thresholds are flagged
  and, for safety-critical categories (crisis lines, shelters), suppressed from the
  site rather than shown stale.
- **DV shelter addresses:** confidential shelter locations are *never* published even
  if discoverable; only hotline/intake contact is recorded. Food banks, clinics and
  legal-aid directories list some of these programs too, so the rule holds for every
  source: a record tagged `domestic-violence`, or whose name says it is a shelter from
  violence, keeps its city and loses its street, zip and map point on every write
  (`withhold_location` in `pipeline/suppress.py`). The validation gate fails if one
  shows where it is.
- **12-step anonymity:** meeting records carry venue and schedule facts only — never
  names of members or contacts beyond published intergroup phone numbers. Many groups
  name a member to call in the notes of their meeting; every write takes the name, the
  number and the private address out and says "contact the group" where a sentence needs
  it (`pipeline/anonymity.py`). Helplines and the mailbox of a group stay. The
  validation gate fails if a listing names a member.
- **Takedown:** any listed org may request correction or removal; honored without
  argument. Contact in README.
- **Suppressed contact values.** A source sometimes publishes a private
  individual's number in a field meant for an organization's public contact
  line. Deleting the record is not enough — each module re-emits from its
  upstream pull, so the value returns on the next refresh. Such values go on the
  denylist in `pipeline/curated/suppressed.yaml`, which is applied on every
  write (`pipeline/emit.py`), swept over `data/` by `make suppress`, and
  enforced by the validation gate, so no re-pull can reintroduce one. Entries
  store a SHA-256 of the normalized value, never the value itself. Upstream is
  asked to correct its own record; until it does, the suppression is what keeps
  the value out of this dataset.
- **Corrected listings.** A source can also go on describing a service that has
  changed. `pipeline/curated/corrections.yaml` withholds the source's row on
  every write and publishes a listing checked against the organization's own
  pages, or those of the public body that runs the program. The validation gate
  fails if the row returns. A refresh does not renew the `verified` date on such
  a listing, because it checks nothing.

## Citation

If you use this dataset, cite it (see `CITATION.cff`) and the upstream sources listed
in each record's `sources:` entries.
