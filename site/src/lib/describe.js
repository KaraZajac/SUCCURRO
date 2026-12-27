// A description, sentence by sentence.
//
// The pipeline writes most descriptions from a limited number of sentences with
// names in fixed places ("LIHEAP intake office serving <Teton County>"). The
// site's other languages hold each of these sentences once, without the names.
// Everything else is a text of its own, in the words of the organization or its
// directory; the page marks it with data-record, and it is translated separately.
//
// When a pipeline module gets a new sentence, add it here: names in (brackets),
// anything else in (?:…). A sentence that is missing here still shows, as a text
// of its own.
const NAMES = String.raw`((?:(?:[A-Z][\w.'’-]*|of|and|the|qui|city|town|counties|&|&amp;)[ ,;]+)+[A-Z]{2})`; // Bath County, Town of Vienna, VA
const WIC = "Special Supplemental Nutrition Program for Women, Infants, and Children: healthy food benefits, nutrition counseling, and breastfeeding support for pregnant and postpartum parents and children under 5";

const SENTENCES = [
  // meals, child care, energy, legal aid, housing
  /Free summer meals for kids and teens \(\d{4} season\)(?: — sponsored by (.+))?\.$/,
  /Head Start early childhood program(?: — \d+ funded slots)?(?:; operated by (.+))?\.$/,
  /LIHEAP intake office serving (?:\d+ counties|(\D.*))$/,
  /LSC-funded legal aid (?:main |branch )?office of (.+)$/,
  /(?:Public housing \(Low-Rent\)|Public housing and Housing Choice Voucher|Housing Choice Voucher \(Section 8\)) agency$/,
  /HUD Continuum of Care — coordinates homeless services for its region\./,
  /(?:Food Distribution Program on Indian Reservations \(FDPIR\)|Commodity Supplemental Food Program \(CSFP\)) administering agency — [^.]+\.$/,
  /Community Action Agency — local anti-poverty agency [^.]+\.$/,
  new RegExp(`WIC clinic — ${WIC}\\.`),
  /Operated by (.+?)\.(?=$| \()/,

  // clinics, centers
  /Boys & Girls Club$/, /NAFC member clinic$/,
  /Salvation Army [a-z ]+$/,
  /(?:IHS|Tribal|Urban Indian organization) (?:[a-z]+ )*(?:center|facility|clinic|station|hospital)$/,
  /(?:Primary Care|Multi-Specialty) CBOC$/, /VA Medical Center \(VAMC\)$/, /Health Care Center \(HCC\)$/, /Other Outpatient Services \(OOS\)$/,
  /(?:Extended Care Site \(Community Living Center\)|Residential Care Site \(MH RRTP\/DRRTP\)) \(Stand-Alone\)$/,
  /(?:Satellite|Regional Benefit|Veteran Readiness and Employment) Office$/, /(?:Pre-Discharge|IDES) Site$/, /VetSuccess On Campus$/, /(MCS)$/,
  /Center for Independent Living — disability services and advocacy\./,
  /Peer respite — voluntary, peer-run crisis alternative\./,
  /Refugee resettlement agency — local affiliate listed in the ORR state directory\./,

  // veteran service offices
  new RegExp(`(?:County veteran service office|Parish veteran service office|County veterans service agency|County director of veterans affairs office|Illinois Department of Veterans' Affairs service office|New Jersey DMAVA veteran service office) serving ${NAMES}\\.`),
  /State veteran service office of the Missouri Veterans Commission serving (.+? (?:County|counties))\./,
  /County veteran service office for (.+? County, [A-Z]{2})\./, /Served through the (.+? Office)\./,
  /County veterans service point for (.+? County, [A-Z]{2}), served through a nearby veterans service center \(contact details are the serving center's\)\./,
  /Veteran service office location listed in the Michigan Veterans Affairs Agency \(MVAA\) office locator\./,
  /(?:Assists|Veteran service officers assist|Accredited veteran service officers assist) veterans and their families with VA benefit claims(?: and local veteran services)?\./,
  /Itinerant service point of the parish office\./, /Listed as temporarily closed in the directory\./,

  // domestic violence programs
  /Serves (?:New York|New Jersey|Washington|Ohio|Vermont) statewide\./,
  /Serves (?:New York City area, NY|New York City \(all 5 NYC boroughs\), NY|Central Ohio area, OH|-- State-Wide County, NC)\./,
  new RegExp(`Serves ${NAMES}\\.`),
  /Provides (?:residential|non-residential|both residential and non-residential|residential, transitional and non-residential) domestic violence services(?:\.|$)/,
  /OCFS Licensed and Approved\./, /Operates a shelter\./, /(?:Main Office|Website)$/,
  /(?:(?:Civil Legal Representation|Domestic Violence|Emergency Safe House|Sexual Assault Services)(?:, )?)+\.$/,
  /(?:Domestic violence|Sexual assault|Domestic violence and sexual assault) program(?: \((?:East|Middle|West) Tennessee\)\.|$)/,
  /Counties served: (?:Statewide|(.+?))\.$/,
  /(?:Domestic violence shelter|Dual domestic violence and sexual assault) program(?: based in (.+?, [A-Z]{2}))?\.$/,
  /(?:WVCADV partner domestic violence|ZeroV member domestic violence shelter) program\./,
  /Domestic violence and sexual assault shelter\./, /(?:Service center|Municipal program for women|Homeless shelter or services)(?: in (.+?))?\./,
  /(?:Member|In the directory) of Coordinadora Paz para las Mujeres \(Puerto Rico\)\./, /Extension: ([\d, ]+)\./, /Office: ([\d-]+)(?: x\. (\d+))?\./,
  /State administrator of federal Family Violence Prevention and Services Act \(FVPSA\) funds for [A-Z][A-Za-z ]+: [^.]+\.$/,
  /Native American tribe or tribal organization receiving an FY \d{4} FVPSA grant for domestic violence shelter and supportive services\./,
  /Runaway and Homeless Youth grantee of the HHS Family and Youth Services Bureau\./,

  // support groups and lines
  /(?:Nationwide online suicide|Suicide)-loss \(bereavement\) support group listed in AFSP's Find a Support Group directory\./,
  /Sponsored (?:in part )?by (.+?)\.(?=$| Open to:| No fee\.| Fee)/,
  /No fee\.$/, /Fee charged\.$/, /Fee: \$?[\d.,]+\.$/,
  /Offices in: (.+)$/,
  /Warmline \(non-crisis peer support\)\./, /National peer-support line \(listed in NAMI's warmline directory\)\./,
  /Serves residents of (.+?)\.(?= Hours:)/, /Population: [\w /]+\./,
  /Hours: .+?\.(?=$| Additional number:| Spanish-language| Chat| Text)/, /Additional number: ([\d-]+)\./,
  /Spanish-language support available\./, /(?:Chat|Text|Chat & Text) support available\./, /Chat\/text: .+$/,
  /Online support group for families of transgender and gender-diverse children\./, /Meets [1-5](?:st|nd|rd|th) .+$/,

  // what to dial and text in a crisis
  /Call or text 988; chat at 988lifeline\.org\./, /Call 988 and press 1, or text 838255\./, /Text HOME to 741741$/, /Call (800-799-7233), text START to 88788\./,
  /Crisis support for LGBTQ\+ young people\./, /Peer support hotline run by and for trans people\./,
  /National Alliance on Mental Illness — HelpLine (800-950-6264), text NAMI to 62640\./,
].map((r) => new RegExp(`^(?:${r.source})(?=\\s|$)`, "d"));

// Phone numbers stand apart like names: between Arabic words they would read
// backwards, 7233-799-800
const PHONE = /(?<![\d-])(?:1[-. ])?(?:\(\d{3}\) ?|\d{3}[-. ])\d{3}[-. ]\d{4}(?![\d-])/dg;
// Labels before a text of its own, and lists of programs with a name each
const LABELS = { "Open to:": "open-to", "Fee:": "fee" };
const PROGRAMS = /^Programs: (.+)\.$/;
// A clinic's note is its opening hours, or the building it is in
const NOTE = /^\((.+)\)$/, HOURS = /\b(?:Mon|Tues?|Wed|Wednesay|Thur?s?|Fri|(?:Mon|Tues|Wednes|Thurs|Fri)days?|month|clinics?|Appointment)\b|\d-\d/;
// Where one of the pipeline's sentences follows a text of its own
const NEXT = / (?=(?:No fee|Fee charged)\.$|Fee: |Hours: |OCFS Licensed and Approved\.$|Provides (?:both )?(?:non-)?residential)/;

const cache = new Map();

/**
 * The description in pieces: plain strings (the spaces between), and sentences
 * { parts: [text, { name }, …] }. A text of its own says which kind it is, own:
 * "description", "open-to" or "fee". Put together again the pieces are the
 * description, letter for letter (but for a second full stop after "Inc.").
 */
export function describe(text) {
  if (cache.has(text)) return cache.get(text);
  const out = [];
  let rest = text;
  while (rest) {
    const space = rest.match(/^\s+/)?.[0];
    if (space) { out.push(space); rest = rest.slice(space.length); continue; }
    const [length, ...pieces] = next(rest, out.findLast((p) => p.parts)?.parts[0]);
    out.push(...pieces);
    rest = rest.slice(length);
  }
  if (cache.size < 50000) cache.set(text, out);
  return out;
}

function next(rest, before) {
  for (const sentence of SENTENCES) {
    const m = sentence.exec(rest);
    if (m) return [m[0].length, { parts: around(m[0], m.indices.slice(1)) }];
  }
  const programs = rest.match(PROGRAMS);
  if (programs) return [rest.length, { parts: ["Programs:"] }, " ", ...programs[1].split("; ").flatMap((p, i) => [...(i ? ["; "] : []), { parts: [p] }]), "."];
  const note = before && rest.match(NOTE);
  if (note) return [rest.length, { parts: HOURS.test(rest) ? [rest] : ["(", { name: note[1] }, ")"] }];
  const label = Object.keys(LABELS).find((l) => rest.startsWith(`${l} `));
  if (label) return [label.length, { parts: [label] }];
  const end = rest.search(NEXT), text = end > 0 ? rest.slice(0, end) : rest;
  return [text.length, { parts: around(text, [...text.matchAll(PHONE)].map((m) => m.indices[0])), own: LABELS[before] ?? "description" }];
}

function around(text, names) {
  const parts = [];
  let at = 0;
  for (const range of names) {
    if (!range) continue;
    // "operated by Family Services, Inc.." has a full stop too many
    const name = text.slice(...range), twice = name.endsWith(".") && text[range[1]] === ".";
    parts.push(text.slice(at, range[0]), { name: twice ? name.slice(0, -1) : name });
    at = range[1];
  }
  return [...parts, text.slice(at)].filter(Boolean);
}
