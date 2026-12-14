// Short citations ("Chandra+26a", "Chiu+26*") for any paper in
// publications.json. Labels are worked out over the whole publication list,
// so a given paper gets the same a/b suffix wherever it is cited.
import data from "../data/publications.json";

type Pub = (typeof data.sections.lead)[number];

const all: Pub[] = Object.values(data.sections).flat() as Pub[];

// One author: "Via Collaboration 2026". Otherwise: "Chandra+26".
const base = (p: Pub) =>
  p.authors.length === 1 && !p.etal ? `${p.surname} ${p.year}` : `${p.surname}+${p.year.slice(-2)}`;

const labels = new Map<string, string>();
const groups = new Map<string, Pub[]>();
for (const p of all) {
  if (!p.bibcode) continue;
  const key = base(p);
  groups.set(key, [...(groups.get(key) ?? []), p]);
}
for (const [key, pubs] of groups) {
  pubs.sort((a, b) => a.pubdate.localeCompare(b.pubdate) || a.bibcode!.localeCompare(b.bibcode!));
  pubs.forEach((p, i) => labels.set(p.bibcode!, pubs.length > 1 ? key + "abcdefghij"[i] : key));
}

const byBib = new Map(all.filter((p) => p.bibcode).map((p) => [p.bibcode!, p]));

export function cite(bibcode: string) {
  const p = byBib.get(bibcode);
  // Fail the build rather than silently drop a mistyped or removed paper.
  if (!p) throw new Error(`cite: ${bibcode} is not in publications.json`);
  return { label: labels.get(bibcode)! + (p.first_advisee ? "*" : ""), url: p.url!, date: p.pubdate };
}
