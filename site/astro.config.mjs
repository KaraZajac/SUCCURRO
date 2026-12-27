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

// PAGES_SITE / PAGES_BASE allow subpath preview deploys (family convention)
export default defineConfig({
  site: process.env.PAGES_SITE || "https://succurro.org",
  base: process.env.PAGES_BASE || "/",
  output: "static",
  trailingSlash: "ignore",
  redirects,
  integrations: [sitemap()],
});
