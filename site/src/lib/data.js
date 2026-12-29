// Data access layer (family pattern: JUDGMENT/TOCSIN site/src/lib/data.js).
// Reads ../data YAML directly with node:fs at build time. Small shared files
// are cached per process; per-place files are loaded on demand so dev mode
// never parses the whole 100k-record corpus.
import fs from "node:fs";
import path from "node:path";
import { parse } from "yaml";

function findData() {
  let dir = process.cwd();
  for (let i = 0; i < 6; i++) {
    const candidate = path.join(dir, "data", "meta.yaml");
    if (fs.existsSync(candidate)) return path.join(dir, "data");
    dir = path.dirname(dir);
  }
  throw new Error("data/meta.yaml not found walking up from " + process.cwd());
}

export const DATA = findData();
const cache = new Map();

function load(rel) {
  if (cache.has(rel)) return cache.get(rel);
  const file = path.join(DATA, rel);
  const value = fs.existsSync(file)
    ? parse(fs.readFileSync(file, "utf8"))
    : undefined;
  cache.set(rel, value);
  return value;
}

export function loadFresh(rel) {
  const file = path.join(DATA, rel);
  return fs.existsSync(file) ? parse(fs.readFileSync(file, "utf8")) : undefined;
}

// A build reads every place's records three times: for its page, for the search
// index and for the counts. Reading them once saves most of the build's time.
// The dev server reads them anew, so that changes show.
const records = (rel) => (import.meta.env?.PROD ? load(rel) : loadFresh(rel));

export const meta = () => load("meta.yaml");
export const taxonomy = () => load("taxonomy/services.yaml");

export function taxonomyIndex() {
  if (!cache.has("_taxIdx")) {
    const idx = new Map(taxonomy().map((t) => [t.id, t]));
    cache.set("_taxIdx", idx);
  }
  return cache.get("_taxIdx");
}

export const label = (token) => taxonomyIndex().get(token)?.label || token;

export const STATES = () =>
  fs.readdirSync(path.join(DATA, "places")).map((f) => f.replace(/\.yaml$/, "")).sort();

export const placesFor = (state) => load(`places/${state}.yaml`) || [];

// Every (state, placeSlug) that has at least one site or meeting file.
export function servedPlaces() {
  if (cache.has("_served")) return cache.get("_served");
  const found = new Map(); // "st/slug" -> {state, slug}
  for (const kind of ["sites", "meetings"]) {
    const base = path.join(DATA, kind);
    if (!fs.existsSync(base)) continue;
    for (const state of fs.readdirSync(base)) {
      for (const f of fs.readdirSync(path.join(base, state))) {
        const slug = f.replace(/\.yaml$/, "");
        found.set(`${state}/${slug}`, { state, slug });
      }
    }
  }
  const list = [...found.values()];
  cache.set("_served", list);
  return list;
}

// Safety-critical stale records are suppressed from the site, not shown
// wrong (DATA-RIGHTS policy). Thresholds mirror pipeline/validate.py.
const SAFETY_CRITICAL = new Set([
  "crisis", "crisis-hotline", "suicide-prevention", "domestic-violence",
  "sexual-assault", "emergency-shelter", "youth-shelter",
]);
const STALE_DAYS = { sites: 180, meetings: 90 };
const NOW = Date.now();

function suppressStale(records, kind) {
  return records.filter((r) => {
    if (!(r.categories || []).some((c) => SAFETY_CRITICAL.has(c))) return true;
    const on = r.verified?.on ? Date.parse(r.verified.on) : 0;
    return (NOW - on) / 86400000 <= STALE_DAYS[kind];
  });
}

export const sitesFor = (state, slug) =>
  suppressStale(records(`sites/${state}/${slug}.yaml`) || [], "sites");
export const meetingsFor = (state, slug) =>
  suppressStale(records(`meetings/${state}/${slug}.yaml`) || [], "meetings");

export function orgsFor(state) {
  const base = path.join(DATA, "orgs", state);
  if (!fs.existsSync(base)) return [];
  return fs.readdirSync(base).map((f) => records(`orgs/${state}/${f}`));
}

export const source = (id) => loadFresh(`sources/${id}.yaml`);

export function allSources() {
  if (cache.has("_sources")) return cache.get("_sources");
  const base = path.join(DATA, "sources");
  const list = [];
  for (const dir of fs.readdirSync(base)) {
    for (const f of fs.readdirSync(path.join(base, dir))) {
      list.push(loadFresh(`sources/${dir}/${f}`));
    }
  }
  list.sort((a, b) => (a.publisher + a.title).localeCompare(b.publisher + b.title));
  cache.set("_sources", list);
  return list;
}

export function sourceIndex() {
  if (!cache.has("_srcIdx")) {
    cache.set("_srcIdx", new Map(allSources().map((s) => [s.id, s])));
  }
  return cache.get("_srcIdx");
}

export function rootOf(token) {
  const tax = taxonomyIndex();
  let t = tax.get(token);
  while (t?.parent) t = tax.get(t.parent);
  return t?.id || token;
}

export const nationalGeometry = () => load("geometry/national.yaml");
export const stateGeometry = (st) => load(`geometry/${st}.yaml`);
export const zipCentroids = () => load("crosswalk/zips.yaml") || {};

const registry = (state) => {
  const key = `_registry/${state}`;
  if (!cache.has(key)) cache.set(key, new Map(placesFor(state).map((p) => [p.slug, p])));
  return cache.get(key);
};

// "st-michaels" -> "St. Michaels", "mckees-rocks" -> "McKees Rocks",
// "mata-de-platano" -> "Mata de Platano"
const SMALL = new Set(["of", "the", "and", "on", "in", "by", "de", "del", "du"]);
const SHORT = { st: "St.", ste: "Ste.", ft: "Ft.", mt: "Mt." };
function nameFrom(slug, state) {
  const words = slug.split("-").filter(Boolean);
  return words.map((w, i) => {
    const last = i === words.length - 1;
    if (i > 0 && last && w === state) return w.toUpperCase();
    if (i > 0 && (SMALL.has(w) || (/^(?:la|las|los)$/.test(w) && words[i - 1] === "de"))) return w;
    if (SHORT[w] && !last) return SHORT[w];
    if (/^mc[a-z]{2}/.test(w)) return `Mc${w[2].toUpperCase()}${w.slice(3)}`;
    return w[0].toUpperCase() + w.slice(1);
  }).join(" ");
}

// The part of the map a state's places are in, half a degree more on each side
function around(state) {
  const key = `_around/${state}`;
  if (!cache.has(key)) {
    const at = placesFor(state).map((p) => p.geo).filter(Boolean);
    const span = (ns) => [Math.min(...ns) - 0.5, Math.max(...ns) + 0.5];
    cache.set(key, at.length ? { lat: span(at.map((g) => g.lat)), lng: span(at.map((g) => g.lng)) } : null);
  }
  return cache.get(key);
}
const within = (geo, area) => !area || ["lat", "lng"].every((k) => geo[k] >= area[k][0] && geo[k] <= area[k][1]);

const middle = (numbers) => numbers.sort((a, b) => a - b)[Math.floor(numbers.length / 2)];

// The middle of some listings of a place, and how many of them have a position.
function middleOf(state, slug, some = () => true) {
  const at = [...sitesFor(state, slug), ...meetingsFor(state, slug)].filter(some)
    .map((r) => r.geo).filter((g) => g?.lat && g?.lng);
  // a listing filed under the wrong state would put its town there
  const geo = at.length && { lat: middle(at.map((g) => g.lat)), lng: middle(at.map((g) => g.lng)) };
  return geo && within(geo, around(state)) ? { geo, count: at.length } : null;
}

// What a served place is called, and where it is. The Census registry knows most
// of them. About 2,000 are not in it: parts of cities (Flushing, Van Nuys), villages
// outside of any town (Conifer, Colorado), and slips in the directories. Those get their
// name from the address and the middle of their listings as position. Without one they
// are missing from the maps, from "near me" and from ZIP searches.
//
// A place of the registry has that position, too, if ten or more listings with its name in
// their address are far away. Census puts the middle of San Francisco out at sea, and
// California has two Lakesides. The dev server skips this, or it would read every listing.
export function placeInfo(state, slug) {
  const key = `_place/${state}/${slug}`;
  if (cache.has(key)) return cache.get(key);
  let info = registry(state).get(slug);
  if (info && import.meta.env?.PROD) {
    const at = middleOf(state, slug, (r) => (r.address || r.venue)?.city);
    if (at?.count >= 10 && MILES(at.geo, info.geo) > 12) info = { ...info, geo: at.geo };
  }
  if (!info && state === "pr") {
    const rec = registry(state).get(`${slug}-comunidad`);
    if (rec) info = { ...rec, name: rec.name.replace(/ comunidad$/, "") };
  }
  if (!info) {
    info = { slug, state, name: nameFrom(slug, state) };
    const at = slug === "online" || slug === "unknown" ? null : middleOf(state, slug);
    if (at) info.geo = at.geo;
  }
  cache.set(key, info);
  return info;
}

// Served places that have a position, plus a half-degree grid for nearest lookups.
export function servedGeo() {
  if (cache.has("_servedGeo")) return cache.get("_servedGeo");
  const list = [];
  const grid = new Map();
  for (const { state, slug } of servedPlaces()) {
    if (slug === "online" || slug === "unknown") continue;
    const rec = placeInfo(state, slug);
    if (!rec.geo) continue;
    const entry = { state, slug, name: rec.name, lat: rec.geo.lat, lng: rec.geo.lng };
    list.push(entry);
    const cell = `${Math.floor(entry.lat * 2)}:${Math.floor(entry.lng * 2)}`;
    if (!grid.has(cell)) grid.set(cell, []);
    grid.get(cell).push(entry);
  }
  const result = { list, grid };
  cache.set("_servedGeo", result);
  return result;
}

const MILES = (a, b) => {
  const dy = (a.lat - b.lat) * 69;
  const dx = (a.lng - b.lng) * 69 * Math.cos((a.lat * Math.PI) / 180);
  return Math.sqrt(dx * dx + dy * dy);
};

export function nearestServed(lat, lng, k = 8, excludeKey = null) {
  const { grid } = servedGeo();
  const origin = { lat, lng };
  const found = [];
  const cy = Math.floor(lat * 2), cx = Math.floor(lng * 2);
  for (let ring = 0; ring <= 3; ring++) {
    for (let dy = -ring; dy <= ring; dy++) {
      for (let dx = -ring; dx <= ring; dx++) {
        if (Math.max(Math.abs(dy), Math.abs(dx)) !== ring) continue;
        for (const p of grid.get(`${cy + dy}:${cx + dx}`) || []) {
          if (`${p.state}/${p.slug}` === excludeKey) continue;
          found.push({ ...p, miles: MILES(origin, p) });
        }
      }
    }
    if (found.length >= k * 3 && ring >= 1) break;
  }
  return found.sort((a, b) => a.miles - b.miles).slice(0, k);
}

function withAncestors(token) {
  const tax = taxonomyIndex();
  const out = [];
  let t = tax.get(token);
  if (!t) return [token];
  while (t) {
    out.push(t.id);
    t = t.parent ? tax.get(t.parent) : null;
  }
  return out;
}

// One full-corpus scan, cached: root-category site counts nationally and per
// state, per-place totals (sites + meetings) for map dot sizing, and a
// token -> state -> place -> count index (tokens count toward themselves and
// every ancestor) powering the filtered by-need pages.
export function categoryCounts() {
  if (cache.has("_catCounts")) return cache.get("_catCounts");
  const national = {};
  const byState = {};
  const byPlaceTotal = {};
  const tokenPlaces = {};
  const bump = (tokens, state, slug) => {
    const seen = new Set();
    for (const raw of tokens) {
      for (const t of withAncestors(raw)) {
        if (seen.has(t)) continue;
        seen.add(t);
        ((tokenPlaces[t] ??= {})[state] ??= {})[slug] =
          (tokenPlaces[t][state][slug] || 0) + 1;
      }
    }
  };
  for (const { state, slug } of servedPlaces()) {
    const key = `${state}/${slug}`;
    let total = 0;
    for (const s of sitesFor(state, slug)) {
      const root = rootOf((s.categories || [])[0] || "other");
      national[root] = (national[root] || 0) + 1;
      (byState[state] ??= {})[root] = (byState[state][root] || 0) + 1;
      total += 1;
      bump(s.categories || [], state, slug);
    }
    for (const m of meetingsFor(state, slug)) {
      bump(m.categories || [], state, slug);
      total += 1;
    }
    byPlaceTotal[key] = total;
  }
  // organizations carry much of the category coverage (chapters, centers,
  // hotlines) — index them token -> state -> org ids so by-need pages can
  // list them alongside site/meeting communities
  const tokenOrgs = {};
  for (const state of STATES().concat("us")) {
    for (const org of orgsFor(state)) {
      const seen = new Set();
      for (const raw of org.categories || []) {
        for (const t of withAncestors(raw)) {
          if (seen.has(t)) continue;
          seen.add(t);
          ((tokenOrgs[t] ??= {})[state] ??= []).push(org.id);
        }
      }
    }
  }
  const result = { national, byState, byPlaceTotal, tokenPlaces, tokenOrgs };
  cache.set("_catCounts", result);
  return result;
}

// fixed entity->color assignment (Latte hues, CVD-validated chart order)
export const CATEGORY_COLORS = {
  food: "#fe640b", health: "#1e66f5", "family-youth": "#df8e1d",
  "mental-health": "#8839ef", recovery: "#40a02b", lgbtq: "#ea76cb",
  housing: "#209fb5", veterans: "#179299", crisis: "#d20f39",
  legal: "#e64553", financial: "#dd7878", seniors: "#04a5e5",
  "mutual-aid": "#dc8a78", reentry: "#7c7f93", other: "#9ca0b0",
};
export const catColor = (root) => CATEGORY_COLORS[root] || CATEGORY_COLORS.other;

export const STATE_NAMES = {
  al: "Alabama", ak: "Alaska", az: "Arizona", ar: "Arkansas", ca: "California",
  co: "Colorado", ct: "Connecticut", de: "Delaware", dc: "District of Columbia",
  fl: "Florida", ga: "Georgia", hi: "Hawaii", id: "Idaho", il: "Illinois",
  in: "Indiana", ia: "Iowa", ks: "Kansas", ky: "Kentucky", la: "Louisiana",
  me: "Maine", md: "Maryland", ma: "Massachusetts", mi: "Michigan",
  mn: "Minnesota", ms: "Mississippi", mo: "Missouri", mt: "Montana",
  ne: "Nebraska", nv: "Nevada", nh: "New Hampshire", nj: "New Jersey",
  nm: "New Mexico", ny: "New York", nc: "North Carolina", nd: "North Dakota",
  oh: "Ohio", ok: "Oklahoma", or: "Oregon", pa: "Pennsylvania",
  pr: "Puerto Rico", ri: "Rhode Island", sc: "South Carolina",
  sd: "South Dakota", tn: "Tennessee", tx: "Texas", ut: "Utah", vt: "Vermont",
  va: "Virginia", wa: "Washington", wv: "West Virginia", wi: "Wisconsin",
  wy: "Wyoming", us: "National",
};
