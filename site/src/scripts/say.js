// Every sentence a script puts on the page goes through say() as one plain
// string. The site's other languages get copies of these scripts with that
// string swapped for its translation, so write the whole sentence in one piece,
// with {names} for what changes: say("{n} seats", { n }).
//
// A word that also stands elsewhere in the scripts as a plain string ("change"
// is an event, too) needs a hint after "##", which makes it unique and tells the
// translator what it is: say("change##a button: change your name"). The hint is
// never shown.
//
// A translation may bring more forms, for languages where the number decides
// the word: "{n} мест||one:{n} место||few:{n} места".
const page = document.documentElement.lang || "en";
/** For dates and numbers. English pages keep what they always had. */
export const locale = { en: "en-US", es: "es-US", ar: "ar-u-nu-latn" }[page] ?? page; // Spanish as in the U.S.: 51.2
const rules = new Intl.PluralRules(locale);
export const num = (n) => n.toLocaleString(locale);
// Between Arabic words a Latin name needs a wall around it, or its full stop changes sides.
const name = (v) => (page === "ar" && /[A-Za-z]/.test(v) ? `\u2068${v}\u2069` : v);

// Nor may "+49" become "49+", or ">99%" "99%<": the sign belongs in front.
const signs = (t) => (page === "ar" ? t.replace(/(?<![\p{L}\d\u2066>+/])[<>≥≤+−]\d+(?:[.,]\d+)*%?/gu, "\u2066$&\u2069") : t);

export function say(text, values = {}) {
  const [other, ...forms] = text.split("##")[0].split("||");
  const form = typeof values.n === "number" ? rules.select(values.n) + ":" : ":";
  const t = forms.find((f) => f.startsWith(form))?.slice(form.length) ?? other;
  return signs(t.replace(/\{(\w+)\}/g, (_, k) => (typeof values[k] === "number" ? num(values[k]) : name(values[k]))));
}
