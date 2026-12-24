// ZIP (ZCTA) centroids for search-by-ZIP: {"90210": [lat, lng], ...}.
// The search page resolves a ZIP to nearby communities client-side against
// the places index (which carries per-place geo).
import { zipCentroids } from "../../lib/data.js";

export async function GET() {
  // the YAML file has 02139 and 08030 without quotes, and they arrive as numbers: 2139
  const zips = Object.fromEntries(Object.entries(zipCentroids()).map(([zip, at]) => [zip.padStart(5, "0"), at]));
  return new Response(JSON.stringify(zips), {
    headers: { "Content-Type": "application/json" },
  });
}
