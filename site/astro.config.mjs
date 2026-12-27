import { existsSync, readFileSync, readdirSync } from "node:fs";
import { defineConfig } from "astro/config";
import sitemap from "@astrojs/sitemap";
import { parse } from "yaml";

// A place whose slug has changed keeps the old one as an alias; the page there leads on.
const base = (process.env.PAGES_BASE || "/").replace(/\/$/, "");
const data = new URL("../data/", import.meta.url);
const served = (state, slug) =>
  ["sites", "meetings"].some((kind) => existsSync(new URL(`${kind}/${state}/${slug}.yaml`, data)));
const redirects = {};
for (const file of readdirSync(new URL("places/", data))) {
  const text = readFileSync(new URL(`places/${file}`, data), "utf8");
  const state = file.replace(/\.yaml$/, "");
  for (const { slug, aliases = [] } of text.includes("aliases:") ? parse(text) : []) {
    for (const alias of served(state, slug) ? aliases : []) {
      if (!served(state, alias)) redirects[`/${state}/${alias}`] = `${base}/${state}/${slug}/`;
    }
  }
}

// In December 2026 the listings of many cities and towns got a page of their own, away
// from the towns around them. A page that this left empty leads to where most of its
// listings went: /ct/staples to /ct/westport.
const list = new URL("../docs/moved-2026-12.csv", import.meta.url);
const went = {};
for (const line of existsSync(list) ? readFileSync(list, "utf8").trim().split("\n").slice(1) : []) {
  const [from, to] = line.split(",").slice(1).map((id) => id.split("/", 2).join("/"));
  (went[from] ??= {})[to] = (went[from][to] || 0) + 1;
}
for (const [from, pages] of Object.entries(went)) {
  const [to] = Object.keys(pages).sort((a, b) => pages[b] - pages[a]);
  if (!served(...from.split("/")) && served(...to.split("/"))) redirects[`/${from}`] ??= `${base}/${to}/`;
}

// PAGES_SITE / PAGES_BASE allow subpath preview deploys (family convention)
export default defineConfig({
  site: process.env.PAGES_SITE || "https://succurro.org",
  base: process.env.PAGES_BASE || "/",
  output: "static",
  trailingSlash: "ignore",
  redirects,
  integrations: [sitemap()],
});
