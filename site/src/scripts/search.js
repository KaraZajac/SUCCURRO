// The search page: a town, a ZIP code or this device's location against the
// index of communities, and below it Pagefind's full-text search.
import { say } from "./say.js";

const $ = (id) => document.getElementById(id);
const q = $("q"), need = $("need"), geoBtn = $("geo"), results = $("results");
const base = import.meta.env.BASE_URL.replace(/\/$/, "");
// Results lead to pages in the language of this one: "/" here, "/lang/de/" in German
const home = document.querySelector("a.brand").getAttribute("href");
const stateNames = JSON.parse(results.dataset.states);
let index = null, zips = null;

async function ensureIndex() {
  if (!index) index = await (await fetch(`${base}/api/places-index.json`)).json();
  return index;
}
async function ensureZips() {
  if (!zips) zips = await (await fetch(`${base}/api/zips-index.json`)).json();
  return zips;
}

// Los Ángeles is Los Angeles, Bayamon is Bayamón, Saint Louis and St Louis are
// St. Louis, and a phone types the apostrophe of O’Fallon another way
const fold = (s) => s.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase()
  .replace(/[.'’ʼ]/g, "").replace(/[-‐‑\s]+/g, " ").trim()
  .replace(/\bsaint\b/g, "st").replace(/\bft\b/g, "fort").replace(/\bmt\b/g, "mount");
// What Spanish, Portuguese and French call some of the biggest cities
const ALSO = {
  "nueva york": "new york", "nova york": "new york", "nova iorque": "new york",
  "nueva orleans": "new orleans", "nova orleans": "new orleans", "la nouvelle orleans": "new orleans",
  "filadelfia": "philadelphia", "philadelphie": "philadelphia", "sao francisco": "san francisco",
};

function score(entry, term) {
  const name = (entry.f ??= fold(entry.n));
  if (name === term) return 100;
  if (name.startsWith(term)) return 50;
  if (name.includes(term)) return 10;
  return 0;
}
const total = (e) => Object.values(e.c).reduce((a, b) => a + b, 0);
const miles = (a, b) => {
  const dy = (a[0] - b[0]) * 69;
  const dx = (a[1] - b[1]) * 69 * Math.cos((a[0] * Math.PI) / 180);
  return Math.sqrt(dx * dx + dy * dy);
};

// n decides the word; the figure itself is shown as it is, without a comma
const meetings = (n) => say(n === 1 ? "{count} meeting" : "{count} meetings", { n, count: String(n) });
const services = (n) => say(n === 1 ? "{count} service" : "{count} services", { n, count: String(n) });
const away = (d) => (d < 1 ? say("<1 mi away") : say("{miles} mi away", { n: Math.round(d), miles: String(Math.round(d)) }));

function card(e, extra = "") {
  const needToken = need.value;
  const anchor = needToken ? `#${needToken}` : "";
  const bits = [];
  if (e.c.meetings) bits.push(meetings(e.c.meetings));
  const siteCount = total(e) - (e.c.meetings || 0);
  if (siteCount) bits.push(services(siteCount));
  if (extra) bits.push(extra);
  return `<div class="card"><h3>
    <a href="${home}${e.st}/${e.p}${anchor}">${e.n}, ${(stateNames[e.st] || e.st.toUpperCase())}</a>
    </h3><div class="meta">${bits.join(" · ")}</div></div>`;
}

async function renderNear(origin, headline) {
  const idx = await ensureIndex();
  const needToken = need.value;
  const near = idx
    .filter((e) => e.g)
    .filter((e) => !needToken || e.c[needToken])
    .map((e) => ({ e, d: miles(origin, e.g) }))
    .sort((a, b) => a.d - b.d)
    .slice(0, 12);
  results.innerHTML = `<p class="meta">${headline}</p>` + near.map(({ e, d }) => card(e, away(d))).join("");
}

// 芝加哥 or Чикаго finds nothing, though Chicago has hundreds of services: then
// it would be wrong to say that there are none.
const OTHER_SCRIPT = /[^\p{Script=Latin}\p{M}\p{N}\p{P}\p{Z}]/u;

async function render() {
  const term = q.value.trim().toLowerCase();
  if (term.length < 2) { results.innerHTML = ""; return; }
  if (/^\d{5}$/.test(term)) {
    const z = await ensureZips();
    if (z[term]) {
      renderNear(z[term], say("Communities with services near ZIP {zip}:", { zip: term }));
    } else {
      results.innerHTML = `<p class="meta">${say("ZIP {zip} isn't in the Census ZIP-area table — try your town's name.", { zip: term })}</p>`;
    }
    return;
  }
  const idx = await ensureIndex();
  const needToken = need.value;
  const town = ALSO[fold(term)] || fold(term);
  const matches = idx
    .map((e) => ({ e, s: score(e, town) }))
    .filter((m) => m.s > 0)
    .filter((m) => !needToken || m.e.c[needToken])
    .sort((a, b) => b.s - a.s || total(b.e) - total(a.e))
    .slice(0, 20);
  if (!matches.length && OTHER_SCRIPT.test(term)) {
    results.innerHTML = `<p class="meta">${say("This search knows towns by their English names only, such as Chicago. You can also type a ZIP code.")}</p>`;
    return;
  }
  if (!matches.length) {
    const none = needToken ? say("No listed services match that need there yet.") : say("No listed services match there yet.");
    results.innerHTML = `<p class="meta">${none} ${say("Try a ZIP code, the nearest larger town, or the full-text search below.")}</p>`;
    return;
  }
  results.innerHTML = matches.map(({ e }) => card(e)).join("");
}

const idle = geoBtn.textContent; // "Use my location"
geoBtn.addEventListener("click", () => {
  geoBtn.textContent = say("Locating…");
  navigator.geolocation.getCurrentPosition(
    (pos) => {
      geoBtn.textContent = idle;
      renderNear([pos.coords.latitude, pos.coords.longitude], say("Communities with services near you:"));
    },
    () => {
      geoBtn.textContent = idle;
      results.innerHTML = `<p class="meta">${say("Couldn't get your location — type your town or ZIP instead.")}</p>`;
    },
    { timeout: 10000 });
});

q.addEventListener("input", render);
need.addEventListener("change", render);
const params = new URLSearchParams(location.search);
if (params.get("q")) { q.value = params.get("q"); render(); }

// Pagefind full-text (present only in production builds). It indexes the
// English pages, so on the others its results are marked as English.
const foreign = document.documentElement.lang === "en" ? "" : ' lang="en" dir="ltr"';
(async () => {
  const box = $("pagefind");
  try {
    const pf = await import(/* @vite-ignore */ `${base}/pagefind/pagefind.js`);
    await pf.options({ ranking: { termFrequency: 0.8 } });
    const input = document.createElement("input");
    input.type = "search";
    input.placeholder = say("e.g. food pantry, NAMI, Serenity");
    input.style.cssText =
      "width:100%;max-width:24rem;padding:0.5rem 0.7rem;border:1px solid var(--line);" +
      "border-radius:var(--radius);background:var(--bg);color:var(--text);font-size:1rem;";
    const out = document.createElement("div");
    box.append(input, out);
    let timer;
    input.addEventListener("input", () => {
      clearTimeout(timer);
      timer = setTimeout(async () => {
        const term = input.value.trim();
        if (term.length < 2) { out.innerHTML = ""; return; }
        const search = await pf.search(term);
        const top = await Promise.all(search.results.slice(0, 10).map((r) => r.data()));
        out.innerHTML = top.map((d) => {
          const url = d.url.startsWith(`${base}/`) ? home + d.url.slice(base.length + 1) : d.url;
          return `<div class="card"${foreign}><h3><a href="${url}">${d.meta.title || d.url}</a></h3>
           <div class="meta">${d.excerpt}</div></div>`;
        }).join("");
      }, 150);
    });
  } catch {
    box.innerHTML = `<p class="meta">${say("Full-text search is available on the published site (it indexes the built pages).")}</p>`;
  }
})();
