# Changelog

Counts are from `stats.json` in each release bundle. Dataset is CC BY-NC 4.0,
code BSD-3-Clause (MIT up to v1.1); see DATA-RIGHTS.md.

## Unreleased

### Corrections

- **Domestic violence programs are no longer merged with other listings.** 24 of
  them had taken on another source's details: a street address (17), or an office
  number in place of the hotline (8). Three crisis lines in Wyoming were wrong
  because the coalition's page has the old numbers behind the new ones.
- **No shelter from violence shows where it is, whatever source lists it.** 19 had
  come in with an address through food banks, clinics and the Salvation Army. The
  validation gate now fails on one. Releases v1.0 and v1.1, which had them, were taken
  down from GitHub on 2026-12-27, and their tags the day after.
- **Meetings no longer name the members of a group.** The notes of 580 meetings, most of
  them NA groups in Minnesota and Virginia, held a member's first name, phone number or
  private address. What helps to get in is still there: meeting numbers, dial-ins,
  helplines, the mailbox of a group. The validation gate now fails on a name.
- **Treatment centers have all their details.** SAMHSA lists a center for both
  addiction and mental illness twice, and one of the two rows was dropped, not the
  same one every month. 6,800 centers now carry the services, languages and ages of
  both. Some 200 centers that each pull used to miss are back.
- **The 401 pantries of Los Angeles are not open from 9 to 5.** A map plugin fills
  those hours in where a food bank gives none, and 32 other pantries had such hours
  too. Los Angeles writes the real ones in the fax field; they are shown instead.
- **Times say when they do not hold every week.** 1,330 pantries are open on the 2nd
  Saturday, say, or by appointment, and 370 support groups meet once or twice a month;
  they looked weekly. 8,400 online meetings had no time zone. The site shows both.
- **Links no longer lead to casinos.** Directories go on naming a website after its
  domain was sold. 73 of the 21,000 addresses in the listings showed gambling, porn or a
  fake check in place of a clinic, a food pantry or a children's club, 107 were for
  sale, 18 belonged to somebody else, and 431 were gone: 1,030 links are out. Another
  451 lead to the address that works. Nine email addresses at such domains are out too,
  since a stranger would get the mail. The refresh asks every site once a month and
  keeps the list in `data/websites.yaml`; a site has to be gone twice in a row before
  its links go.
- **Indianapolis, Nashville and 20 other cities have all their listings on one page.**
  Census lists them under a name that no address uses, and seven were missing from the
  place registry. 860 meetings and 202 other listings had been filed under the towns
  around them: Nashville's under Berry Hill, Indianapolis' under Warren Park and 15 more.
  These listings have new ids; `docs/moved-2026-12.csv` has the old ones.
- **The towns of New England and the boroughs of New York City do, too.** The registry
  had left out all 976 of them. 1,567 meetings and 1,205 other listings were filed under
  their neighbors: 761 of Brooklyn's under New York, most of Queens' under villages on
  Long Island, and those of Westport, Connecticut, under six parts of the town. They have
  new ids as well, in the same list. A page that this left empty leads to the new one.
- **So do the townships, neighborhoods and villages of the rest of the country.** Where
  Census does not list the name in an address, the listing went to the nearest town: those
  in Upper Darby, Pennsylvania, to Millbourne, those in North Hollywood to Burbank, those
  in Conifer, Colorado, to Aspen Park. The registry has 208 more townships now, and the
  names of 3,560 post offices come from the Census Bureau
  (`data/crosswalk/post-offices.yaml`). 979 meetings and 504 other listings have new ids,
  in the same list.
- **Two organizations are withdrawn** because nothing shows that they still exist:
  Career Gear (New York) and Lotus Rising (Las Vegas).
- **North Carolina's veteran offices** were read from an archived guide of June 2024,
  and each refresh gave them its own date. They come from the state's own list now.
- **Links and phone numbers work or are left out.** 1,490 treatment centers linked
  to an empty address; 64 other listings had one like `http://http://…`, or a number
  like 999-999-9999. The validation gate now fails on these.
- **Eleven made-up listings are gone**, rows that directories hold to test
  themselves ("Example Site B", "Test Organization").
- **An id stays with its listing.** Every refresh had passed a few hundred ids on to
  another listing of the same name, and gave a renamed listing a new one.
- **A source's `retrieved_on` is the day it was last read.** Six claimed a later one.
  60 links to archived copies, which the refresh had deleted, are back.

### Recovered coverage

- **1,183 Narcotics Anonymous meetings** in Greater Philadelphia, Wisconsin and
  Indiana. This was most of the drop noted under v1.1: those regions' servers
  refuse automated clients, and the August refresh deleted their meetings.
- **491 AA and NA meetings with an address, 265 of them in New York City.** Their groups
  meet in a room and online at the same hour, or share a name and an hour with another
  group in the same city, and the second of the two was dropped as a double. 139 online
  meetings are back for the same reason.
- **The other days of 71 ACA groups** that meet more than once a week. Each was listed
  for one day, and not always the same one.
- **3,038 food pantries and meal programs** of the food banks whose download failed
  in a refresh, with the date they were last seen.
- **Eleven food banks are read again** after their sites changed: Maine, Rhode Island,
  western Massachusetts, Worcester, West Virginia, Akron-Canton, southeastern Ohio,
  northeast Louisiana, Columbus (Georgia), San Francisco-Marin, and Mid-Ohio, which
  now lists 167 pantries instead of its own 8 markets.
- **Phone numbers and opening hours of 1,650 pantries** in Oregon, North Carolina,
  Virginia, Washington and Las Vegas. Their food banks' sites had started to send them
  separately, and nothing noticed. Another 1,080 pantries, whose sites give no weekly
  hours, now have their opening times in words.
- The **refugee-agency half of 41 organizations**, lost when their directory moved.
- **28 more LGBTQ+ centers**, and new phone numbers for 7, from CenterLink's directory.
- Hotlines for **16 domestic violence programs** in New York and Virginia that were
  listed without a number.
- Sources that had stopped refreshing: SMART Recovery and LifeRing, the county
  veteran offices of 21 states, Clubhouse International, AFSP, HUD, and four small
  directories.
- Modules that read many sites (food banks, WIC, NA, domestic violence coalitions,
  veteran offices) keep the records of one that fails. What a failed source had
  merged with another is kept in `data/merged.yaml`. Modules that read a page for each
  meeting, chapter or state keep the listings of a page that fails.
- The refresh tells when something is lost. It names a source whose listings or
  details fall away, and one that goes out of date; then the run turns red, with its
  data saved. A page that says "One moment, please" to a program no longer passes for
  an empty list, and the map positions of 4,400 places no longer depend on one request
  to the Census geocoder, or on what it knows that day.
- Every organization whose address names a town that Census or the post office knows has
  the `place` of it, 2,601 more than before.

### Known gaps

- Some sites refuse the monthly refresh, or everyone; see *Sources that refuse
  GitHub* in `docs/sources.md`.
- About 2,000 listings whose address names no town are on the page of a neighboring one.
  They go by their position to the town whose middle is nearest, and Census puts that of
  San Francisco out at sea: 339 of the city's are on the pages of Daly City and Sausalito.
- 1,872 AA meetings in San Francisco, Marin County and Las Vegas have no address, because
  their intergroups write it in a form that the module does not read. It also takes some
  600 online and hybrid meetings there and around San José for in-person ones.
- Some 300 listings are on the page of a namesake in their state. California has two
  Lakesides: those of the one near San Diego are on the page of the one near Bakersfield.
- Some 600 listings are on a second page of their town, under another spelling of its
  name: East Saint Louis next to East St. Louis.
- 120 listings have an address that was cut in the wrong place, which puts them on a page
  like "Suite 104 Westlake Village", or on none.
- 75 listings are not in the United States: 56 little free pantries in Canada, 18 AA
  meetings in Mexico and an office in Germany, most of them on the page of the American
  town that is nearest. And 58 clinics of the Indian Health Service have a position far
  from their address, as in the agency's own list.

## v1.1 — 2026-09-15

Data through 2026-09-15. **12,950** organizations · **136,526** sites ·
**74,790** meetings · **32,307** places · **251** sources.

### Corrections

- **A private phone number has been removed** from the Residencial Enrique
  Catoni meal-site listing (`pr/vega-baja/residencial-enrique-catoni`). It was
  published upstream by USDA FNS in the `Site_Phone` field of master record
  `Cycle 07_PR_SFSP_0198` and copied here verbatim; its owner asked for its
  removal. A correction has been requested from USDA FNS. See
  `docs/takedowns.md`.
- **Removal requests now survive a refresh.** Deleting a record was never
  enough: each module re-emits from its upstream pull, so the next refresh
  restored whatever the source still served — as in fact happened on
  2026-09-05, ten days before this release. Suppressed contact values now live
  in `pipeline/curated/suppressed.yaml` as one-way hashes, are applied at every
  write, and are enforced by the validation gate.

### Recovered coverage

- **7,174 AA meetings are back.** Eight intergroup TSML feeds began returning
  403/401 to the project's user agent; `tsml.py` logged a warning and carried
  on, and because the module owns the whole `aa/` prefix, every meeting those
  feeds owned was deleted. AA listings for Philadelphia, Atlanta, Kansas City,
  Portland, the East Bay, South Dakota Area 63 and Raleigh were missing from
  the site between the 2026-08-05 refresh and this release. They are restored.
- Two defects behind that, both fixed: a feed refused the project UA is now
  retried once with the browser UA the project already keeps for such hosts,
  and a feed that fails outright now keeps its existing records — with their
  original `verified.on`, so staleness reporting stays honest — instead of
  having them deleted. A family-wide floor guard refuses any run that would
  drop more than 20% of the records on disk.

### Known gaps

- `aa/aacentralohio` (Central Ohio, 852 meetings in v1.0) still returns 401 and
  is absent. Its records were deleted by the August refresh, before the
  carry-over above existed, so there was nothing left on disk to preserve.
- NA/BMLT meetings are down 2,080 (−9.3%) against v1.0. That is within the
  module's floor guard and has **not** been investigated; it may be ordinary
  churn across a federated volunteer network or the same class of fetch
  failure. Treat NA counts in this release as a lower bound.

## v1.0 — 2026-07-27

First citable release. **12,947** organizations · **136,038** sites ·
**77,714** meetings · **32,307** places · **251** sources.

First national Open Referral HSDS 3.0 export of a US help-services dataset
published with a DOI, alongside the canonical YAML, a JSON Schema, an
independent validation gate, and a datasheet following Gebru et al.
