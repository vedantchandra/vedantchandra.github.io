#!/usr/bin/env python3
"""Generate the publication lists for the CV and the website from ADS.

    python3 pubs/build_pubs.py            # fetch from ADS, write everything
    python3 pubs/build_pubs.py --offline  # rebuild from pubs/cache/ads_raw.json

Outputs, all from the same decisions (sections, venues, overrides, advisees):

    generated/pubs-*.tex                  the CV's sections, \\input by chandra_cv.tex
    ../site/src/data/publications.json    the website's Publications page
                                          (only if the Astro site/ exists)

Sections are split by set arithmetic over three nested ADS libraries:

    lead    = L_lead
    colead  = L_leadcolead - L_lead
    other   = L_all        - L_leadcolead

"Other Publications" is conference proceedings (doctype "inproceedings", e.g.
SPIE papers, pulled out of whichever group they fall in) plus the entries ADS
does not have (white papers), listed under manual_publications in
overrides.yaml. Both are written to generated/pubs-otherpubs.tex.

This needs no author-position parsing: membership is whatever you curated in
ADS. The nesting is asserted on every run, so a paper filed in the wrong
library is a build error rather than a silently missing entry.

This script owns *content*. chandra_cv.tex and config/ own *appearance*.
Never hand-edit anything in generated/ -- every run clobbers it. Corrections
belong in pubs/overrides.yaml.
"""

import argparse
import html
import json
import pathlib
import re
import sys
import urllib.error
import urllib.request

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent
CACHE = HERE / "cache" / "ads_raw.json"
OUT = ROOT / "generated"
SITE_DATA = ROOT.parent / "site" / "src" / "data" / "publications.json"

API = "https://api.scixplorer.org/v1"
ABS = "https://scixplorer.org/abs/{}/abstract"

# A real page: 146, L24, e12. Not: stag1254 (MNRAS advance access).
PAGE_RE = re.compile(r"^[Le]?\d+$")

# Fields pulled from ADS. Keep in sync with what render_item() uses.
FL = "bibcode,title,author,year,pub,volume,page,doctype,pubdate,pubnote"


# --------------------------------------------------------------------------
# config
# --------------------------------------------------------------------------

def load_overrides():
    import yaml
    with open(HERE / "overrides.yaml") as fh:
        return yaml.safe_load(fh) or {}


def token():
    """Read the ADS token from ~/.ads/dev_key or $ADS_DEV_KEY.

    Deliberately never read from the repo, so the key cannot be committed.
    """
    import os
    if os.environ.get("ADS_DEV_KEY"):
        return os.environ["ADS_DEV_KEY"].strip()
    p = pathlib.Path.home() / ".ads" / "dev_key"
    if p.exists():
        return p.read_text().strip()
    sys.exit("No ADS token. Put one in ~/.ads/dev_key or set $ADS_DEV_KEY.\n"
             "Get one at https://scixplorer.org/user/settings/token")


# --------------------------------------------------------------------------
# ADS fetch
# --------------------------------------------------------------------------

def _req(url, data=None, ctype="application/json"):
    hdr = {"Authorization": f"Bearer {token()}", "Content-Type": ctype}
    try:
        return json.load(urllib.request.urlopen(
            urllib.request.Request(url, data=data, headers=hdr)))
    except urllib.error.HTTPError as e:
        hint = {401: "token rejected -- make a new one at "
                     "https://scixplorer.org/user/settings/token",
                404: "not found -- check the library IDs in overrides.yaml",
                429: "rate limited -- wait and retry, or use `make offline`"}
        sys.exit(f"SciX API error {e.code} for {url.split('?')[0]}\n"
                 f"  {hint.get(e.code, e.reason)}")
    except urllib.error.URLError as e:
        sys.exit(f"Cannot reach the SciX API ({e.reason}). "
                 f"`make offline` rebuilds from the cache.")


def fetch_library(libid):
    """All bibcodes in a library, paginating past the 100-row page size."""
    bibs, start = [], 0
    while True:
        d = _req(f"{API}/biblib/libraries/{libid}?rows=100&start={start}")
        docs = d["documents"]
        bibs += docs
        total = d.get("metadata", {}).get("num_documents", len(bibs))
        if not docs or len(bibs) >= total:
            return bibs
        start += 100


def fetch_metadata(bibcodes):
    """One bigquery call for every paper, rather than N search calls."""
    payload = ("bibcode\n" + "\n".join(bibcodes)).encode()
    url = f"{API}/search/bigquery?q=*:*&fq=%7B!bitset%7D&rows=2000&fl={FL}"
    docs = _req(url, payload, "big-query/csv")["response"]["docs"]
    got = {d["bibcode"] for d in docs}
    missing = [b for b in bibcodes if b not in got]
    if missing:
        sys.exit(f"ADS returned no metadata for: {missing}")
    return docs


def fetch_hindex(bibcodes):
    payload = json.dumps({"bibcodes": bibcodes}).encode()
    d = _req(f"{API}/metrics", payload)
    return int(d["indicators"]["h"])


def fetch_all(cfg):
    libs = {k: fetch_library(v) for k, v in cfg["libraries"].items()}
    for k, v in libs.items():
        print(f"  {k:12s} {len(v):3d}")
    raw = {
        "libraries": libs,
        "docs": fetch_metadata(libs["all"]),
        "hindex": fetch_hindex(libs["all"]),
    }
    CACHE.parent.mkdir(parents=True, exist_ok=True)
    CACHE.write_text(json.dumps(raw, indent=1))
    return raw


# --------------------------------------------------------------------------
# text sanitising
# --------------------------------------------------------------------------

# ADS serves titles with HTML entities, SGML sub/sup tags, and -- reliably --
# U+2500 BOX DRAWINGS LIGHT HORIZONTAL where an en-dash belongs ("Mass─Radius").
UNICODE_MATH = {
    "⊙": r"\odot", "⊕": r"\oplus", "±": r"\pm",
    "≤": r"\leq", "≥": r"\geq", "×": r"\times",
    "≲": r"\lesssim", "≳": r"\gtrsim", "≈": r"\approx", "∼": r"\sim",
    "∝": r"\propto", "°": r"^\circ", "′": r"^\prime",
    "α": r"\alpha", "β": r"\beta", "γ": r"\gamma", "δ": r"\delta",
    "λ": r"\lambda", "μ": r"\mu", "σ": r"\sigma", "Δ": r"\Delta",
}
UNICODE_TEXT = {"−": "-"}    # a minus sign in a title is just a hyphen
DASHES = {"─": "--", "—": "---", "–": "--", "‐": "-"}
ESCAPE = {"&": r"\&", "%": r"\%", "#": r"\#", "_": r"\_"}


def _sub_outside_math(s):
    """Escape LaTeX specials and convert stray Unicode, leaving $...$ alone.

    A math symbol needs $...$ around it in text mode but must NOT be wrapped
    again inside an existing math span (from a <SUB>/<SUP> tag), hence the
    split.
    """
    out = []
    for i, seg in enumerate(s.split("$")):
        if i % 2:                                    # already inside math
            for k, v in UNICODE_MATH.items():
                seg = seg.replace(k, v)
        else:
            for k, v in ESCAPE.items():
                seg = seg.replace(k, v)
            for k, v in UNICODE_MATH.items():
                seg = seg.replace(k, f"${v}$")
        out.append(seg)
    return "$".join(out)


def clean(s, warn=None):
    s = html.unescape(s)
    s = re.sub(r"<SUB>(.*?)</SUB>", r"$_{\1}$", s, flags=re.I)
    s = re.sub(r"<SUP>(.*?)</SUP>", r"$^{\1}$", s, flags=re.I)
    s = re.sub(r"</?[A-Za-z]+>", "", s)          # any stray SGML
    for k, v in DASHES.items():
        s = s.replace(k, v)
    for k, v in UNICODE_TEXT.items():
        s = s.replace(k, v)
    s = _sub_outside_math(s)
    s = re.sub(r"\s+", " ", s).strip()
    # A symbol the CV font lacks is dropped by XeLaTeX with nothing but a
    # "Missing character" line in the log, silently altering a paper title.
    # Accented letters are fine (the font has them); maths and pictographs
    # are not, so flag those and add them to UNICODE_MATH.
    if warn is not None:
        import unicodedata
        stray = sorted({c for c in s
                        if ord(c) > 127
                        and unicodedata.category(c) in ("Sm", "So", "Sk")})
        if stray:
            warn.append(f"unmapped symbol {' '.join(stray)} in: {s[:60]}")
    # A stray backslash outside math is almost always an ADS artefact.
    if warn is not None and re.search(r"\\(?![a-zA-Z&%#_])", s):
        warn.append(f"odd backslash in: {s[:60]}")
    return s


# Inverse of UNICODE_MATH, for TeX that ADS itself puts in titles ($\\alpha$).
TEX_TO_UNICODE = {v: k for k, v in UNICODE_MATH.items()}


def _math_to_html(m):
    s = m.group(1)
    for k, v in sorted(TEX_TO_UNICODE.items(), key=lambda kv: -len(kv[0])):
        s = s.replace(k, v)
    s = re.sub(r"\^\{(.*?)\}|\^(\S)", lambda g: f"<sup>{g.group(1) or g.group(2)}</sup>", s)
    s = re.sub(r"_\{(.*?)\}|_(\S)", lambda g: f"<sub>{g.group(1) or g.group(2)}</sub>", s)
    return s.replace("{", "").replace("}", "")


def html_text(s, warn=None):
    """clean() for the website: HTML-escaped text, Unicode kept, ADS's SGML
    sub/sup tags and inline $...$ maths turned into <sub>/<sup>."""
    s = html.escape(html.unescape(s), quote=False)
    s = re.sub(r"&lt;SUB&gt;(.*?)&lt;/SUB&gt;", r"<sub>\1</sub>", s, flags=re.I)
    s = re.sub(r"&lt;SUP&gt;(.*?)&lt;/SUP&gt;", r"<sup>\1</sup>", s, flags=re.I)
    s = re.sub(r"&lt;/?[A-Za-z]+&gt;", "", s)
    # TeX dash ligatures in ADS titles ("ATLAS--Aliqa Uma") print literally
    # in HTML, so spell them out; LaTeX does this itself for the CV.
    for k, v in {"─": "–", "‐": "-", "---": "—", "--": "–"}.items():
        s = s.replace(k, v)
    s = re.sub(r"\$(.+?)\$", _math_to_html, s)
    s = re.sub(r"\s+", " ", s).strip()
    if warn is not None and "\\" in s:
        warn.append(f"unconverted TeX in web title: {s[:60]}")
    return s


def flip(name):
    """ADS 'Chandra, Vedant' -> CV 'Vedant Chandra'."""
    if "," in name:
        last, first = name.split(",", 1)
        return f"{first.strip()} {last.strip()}".strip()
    return name.strip()


# --------------------------------------------------------------------------
# rendering
# --------------------------------------------------------------------------

def author_list(authors, cfg):
    """The authors to show, as (display name, is_me, is_advisee), and whether
    the list is cut short. Both renderings below share this rule."""
    me = cfg["self_ads_name"]
    advisees = {a for a in cfg.get("advisees", [])}
    fixes = cfg.get("name_fixes", {})
    etal = len(authors) > cfg["max_authors"]
    shown = authors[:cfg["etal_authors"]] if etal else authors
    out = []
    for a in shown:
        # Normalise first: ADS spells some people more than one way, so self
        # and advisee matching must happen on the canonical form.
        canon = fixes.get(a, a)
        out.append((flip(canon), canon == me, canon in advisees))
    return out, etal


def render_authors(authors, cfg):
    shown, etal = author_list(authors, cfg)

    def one(name, is_me, is_advisee):
        disp = clean(name)
        if is_me:
            return r"\textbf{" + disp + "}"
        if is_advisee:
            return disp + r"$^\ast$"
        return disp

    names = [one(*a) for a in shown]
    if len(names) == 2 and not etal:
        return f"{names[0]} \\& {names[1]}"
    return ", ".join(names) + (", et al." if etal else "")


# Free-text arXiv comments, e.g. "submitted to ApJ", "Submitted to the Open
# Journal of Astrophysics", "accepted for publication in ApJ", "to appear in
# MNRAS". Authors write these however they like, hence the tolerance.
JOURNAL_HINT = re.compile(
    r"(?P<verb>submitted|accepted|to appear|in press)"
    r"(?:\s+(?:for\s+publication|to\s+be\s+published))?"
    r"\s+(?:to|in|at|by)\s+(?:the\s+)?"
    r"(?P<journal>[A-Za-z][\w .&'-]+)", re.I)

# Canonical journal names, keyed by lowercased abbreviation *and* by
# lowercased full name so that "OJAp" and "Open Journal of Astrophysics"
# converge on one spelling.
_JOURNALS = [
    ("The Astrophysical Journal", ["apj"]),
    ("The Astrophysical Journal Letters", ["apjl", "apj letters"]),
    ("The Astrophysical Journal Supplement Series", ["apjs"]),
    ("The Astronomical Journal", ["aj"]),
    ("Monthly Notices of the Royal Astronomical Society", ["mnras"]),
    ("The Open Journal of Astrophysics", ["ojap"]),
    ("Publications of the Astronomical Society of the Pacific", ["pasp"]),
    ("Astronomy and Astrophysics", ["a&a", "aap", "astronomy & astrophysics"]),
    ("Nature Astronomy", []),
    ("Nature", []),
    ("Science", []),
]
CANON = {}
for _full, _abbrs in _JOURNALS:
    CANON[_full.lower()] = _full
    CANON[re.sub(r"^the ", "", _full.lower())] = _full
    for _a in _abbrs:
        CANON[_a] = _full


def canonical_journal(name):
    key = name.strip().lower()
    return CANON.get(key) or CANON.get(re.sub(r"^the ", "", key)) or name.strip()


def render_journal(doc, cfg, warn, esc=clean):
    """Journal string. Published papers come straight from ADS; preprints need
    a hint, because ADS does not know where an eprint was submitted. `esc` is
    clean (LaTeX) or html_text (website)."""
    bib = doc["bibcode"]
    ov = cfg.get("journal_overrides", {})

    # SPIE e-locators (141499P) are final article IDs, not advance-access
    # placeholders, so they bypass the page check below.
    if bib[4:8] == "SPIE":
        pub = esc(doc["pub"])
        page = (doc.get("page") or [None])[0]
        return ", ".join(x for x in (f"Proc. SPIE {doc.get('volume', '')}".strip(),
                                     pub, page) if x)

    if doc.get("pub") != "arXiv e-prints":
        if bib in ov:
            warn.append(f"stale journal_override (now published): {bib}")
        pub = esc(doc["pub"])
        vol = doc.get("volume")
        page = (doc.get("page") or [None])[0]
        # Advance-access papers carry a submission id ("stag1254") rather than
        # a page. Printing that as a page number would be wrong.
        if page and not PAGE_RE.match(page):
            warn.append(f"{bib}: no final pagination yet (page={page!r}) "
                        f"-- rendering as 'in press'")
            page = None
        if vol and page:
            return f"{pub}, {vol}, {page}"
        if vol:
            return f"{pub}, {vol}, in press"
        return f"{pub}, in press"

    if bib in ov:
        return esc(str(ov[bib]))

    # Fall back to parsing the free-text arXiv comment field.
    note = " ".join(doc.get("pubnote") or [])
    m = JOURNAL_HINT.search(html.unescape(note))
    if m:
        raw = re.split(r"[.,;]| comments| \d", m.group("journal"))[0]
        name = canonical_journal(raw)
        status = "submitted" if m.group("verb").lower() == "submitted" \
            else "in press"
        warn.append(f"journal read from arXiv comment for {bib}: "
                    f"{name!r} ({status}) -- pin it in overrides.yaml if wrong")
        return f"{esc(name)}, {status}"

    # Last resort. Not "submitted": nothing here says it was submitted
    # anywhere, and for a white paper that is simply untrue. State only what
    # the record proves -- the warning above asks for the real venue.
    warn.append(f"NO journal known for preprint {bib} -- add to "
                f"journal_overrides in overrides.yaml")
    return "arXiv preprint"


def render_item(doc, cfg, warn):
    authors = render_authors(doc["author"], cfg)
    title = clean(doc["title"][0], warn)
    year = cfg.get("year_overrides", {}).get(doc["bibcode"], doc["year"])
    url = ABS.format(doc["bibcode"])
    journal = render_journal(doc, cfg, warn)
    return (f"    \\item {authors} ({year}) \\\\\n"
            f"    ``{{{title}}}'' \\\\ "
            f"\\textit{{\\href{{{url}}}{{{journal}}}}}\n")


def render_manual(m):
    """An overrides.yaml manual_publications entry, typed as it reads."""
    authors = clean(m["authors"]).replace("Vedant Chandra",
                                          r"\textbf{Vedant Chandra}")
    venue = clean(m["venue"])
    if m.get("url"):
        venue = f"\\href{{{m['url']}}}{{{venue}}}"
    return (f"    \\item {authors} ({m['year']}) \\\\\n"
            f"    ``{{{clean(m['title'])}}}'' \\\\ \\textit{{{venue}}}\n")


def web_record(doc, cfg, warn):
    shown, etal = author_list(doc["author"], cfg)
    first = cfg.get("name_fixes", {}).get(doc["author"][0], doc["author"][0])
    return {
        "bibcode": doc["bibcode"],
        # For short citations ("Chiu+26"): ADS's surname field, so multi-word
        # surnames ("Adams Redai") survive, and the date to order a/b by.
        "surname": html.escape(first.split(",")[0].strip(), quote=False),
        "pubdate": doc.get("pubdate") or f"{doc['year']}-00-00",
        "first_advisee": shown[0][2],
        "url": ABS.format(doc["bibcode"]),
        "year": str(cfg.get("year_overrides", {}).get(doc["bibcode"],
                                                     doc["year"])),
        "title": html_text(doc["title"][0], warn),
        "venue": render_journal(doc, cfg, [], esc=html_text),
        "authors": [{"name": html.escape(n, quote=False), "me": me,
                     "advisee": adv} for n, me, adv in shown],
        "etal": ", et al." if etal else None,
    }


def web_manual(m):
    parts = [p.strip() for p in re.split(r",\s*|\s+&\s+", m["authors"])]
    etal = None
    if parts and parts[-1].lower().startswith("et al"):
        etal = ", " + parts.pop()
    return {
        "bibcode": None,
        "surname": html.escape(parts[0].split()[-1], quote=False),
        "pubdate": f"{m['year']}-00-00",
        "first_advisee": False,
        "url": m.get("url"),
        "year": str(m["year"]),
        "title": html.escape(m["title"], quote=False),
        "venue": html.escape(m["venue"], quote=False),
        "authors": [{"name": html.escape(n, quote=False),
                     "me": n == "Vedant Chandra", "advisee": False}
                    for n in parts],
        "etal": etal,
    }


PREAMBLE = (r"\begin{etaremune}\fontsize{1em}{1em}\fontspec[Path = fonts/,"
            r"LetterSpace= 0,BoldFont=CrimsonText-Bold,"
            r"ItalicFont=CrimsonText-Italic]{CrimsonText-Roman}")


HEADER = ("% GENERATED by pubs/build_pubs.py -- do not edit.\n"
          "% Corrections go in pubs/overrides.yaml.\n")


def render_section(docs, cfg, warn):
    body = "\n".join(render_item(d, cfg, warn) for d in docs)
    return f"{HEADER}{PREAMBLE}\n\n{body}\n\\end{{etaremune}}\n"


def render_items(items):
    """Bare \\items, for \\input inside a list the .tex already opened."""
    return f"{HEADER}\n" + "\n".join(items)


# --------------------------------------------------------------------------

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--offline", action="store_true",
                    help="rebuild from pubs/cache/ads_raw.json")
    args = ap.parse_args()

    cfg = load_overrides()

    if args.offline:
        if not CACHE.exists():
            sys.exit(f"No cache at {CACHE}; run once without --offline.")
        raw = json.loads(CACHE.read_text())
        print(f"Using cached ADS data ({CACHE}).")
    else:
        print("Fetching ADS libraries...")
        raw = fetch_all(cfg)

    libs = {k: set(v) for k, v in raw["libraries"].items()}
    excluded = set(cfg.get("exclude", []))

    # The libraries must nest, or the set arithmetic below is meaningless.
    for small, big in (("lead", "leadcolead"), ("leadcolead", "all")):
        orphans = sorted(libs[small] - libs[big])
        if orphans:
            sys.exit(f"ERROR: in '{small}' but not '{big}': {orphans}\n"
                     f"Fix the libraries in ADS, then re-run.")

    by_bib = {d["bibcode"]: d for d in raw["docs"]}
    procs = {b for b in libs["all"]
             if by_bib[b].get("doctype") == "inproceedings"}

    groups = {
        "lead":        libs["lead"] - procs,
        "colead":      libs["leadcolead"] - libs["lead"] - procs,
        "other":       libs["all"] - libs["leadcolead"] - procs,
        "otherpubs":   procs,
    }
    manual = cfg.get("manual_publications") or []
    warn = []

    for stale in sorted(excluded - libs["all"]):
        warn.append(f"stale exclude (not in any library): {stale}")
    # ADS replaces an eprint's bibcode with the journal one on publication, so
    # an override keyed on the arXiv bibcode silently stops matching anything.
    for key in ("journal_overrides", "year_overrides"):
        for stale in sorted(set(cfg.get(key) or {}) - libs["all"]):
            warn.append(f"stale {key[:-1]} (not in any library -- published "
                        f"under a new bibcode?): {stale}")

    counts, kept, web = {}, [], {}
    OUT.mkdir(exist_ok=True)
    for name, bibs in groups.items():
        docs = [by_bib[b] for b in bibs if b not in excluded]
        # newest first; etaremune numbers downward so the top item is highest
        docs.sort(key=lambda d: (d.get("pubdate") or "", d["bibcode"]),
                  reverse=True)
        counts[name] = len(docs)
        kept += docs
        path = OUT / f"pubs-{name}.tex"
        if name == "otherpubs":
            # Merge the manual entries in by year; within a year they keep
            # their order in overrides.yaml and sit below dated ADS records.
            entries = [((d.get("pubdate") or "", 1, d["bibcode"]), "ads", d)
                       for d in docs]
            entries += [((f"{m['year']}-00-00", 0, f"{len(manual) - i:04d}"),
                         "manual", m) for i, m in enumerate(manual)]
            entries.sort(key=lambda e: e[0], reverse=True)
            path.write_text(render_items(
                [render_item(x, cfg, warn) if kind == "ads"
                 else render_manual(x) for _, kind, x in entries]))
            web[name] = [web_record(x, cfg, warn) if kind == "ads"
                         else web_manual(x) for _, kind, x in entries]
            n = len(entries)
        else:
            path.write_text(render_section(docs, cfg, warn))
            web[name] = [web_record(d, cfg, warn) for d in docs]
            n = len(docs)
        print(f"  wrote {path.relative_to(ROOT)}  ({n} items)")

    refereed = sum(1 for d in kept if d.get("doctype") == "article")
    total = len(kept) if not cfg.get("refereed_only") else refereed

    counts_tex = (
        "% GENERATED by pubs/build_pubs.py -- do not edit.\n"
        f"\\renewcommand{{\\ntot}}{{{total}}}\n"
        f"\\renewcommand{{\\nlead}}{{{counts['lead']}}}\n"
        f"\\renewcommand{{\\nco}}{{{counts['colead']}}}\n"
        f"\\renewcommand{{\\hindex}}{{{raw['hindex']}}}\n")
    (OUT / "pubs-counts.tex").write_text(counts_tex)

    # The website reads the same lists. Only written where the Astro site
    # exists, so this stays a no-op on branches without it.
    if SITE_DATA.parent.parent.is_dir():
        SITE_DATA.parent.mkdir(exist_ok=True)
        SITE_DATA.write_text(json.dumps({
            "_note": "GENERATED by cv/pubs/build_pubs.py -- do not edit.",
            "counts": {"total": total, "lead": counts["lead"],
                       "colead": counts["colead"], "hindex": raw["hindex"]},
            "library": "https://scixplorer.org/public-libraries/"
                       + cfg["libraries"]["all"],
            "sections": web,
        }, indent=1, ensure_ascii=False) + "\n")
        print(f"  wrote {SITE_DATA.relative_to(ROOT.parent)}")

    print(f"\n  lead={counts['lead']}  colead={counts['colead']}  "
          f"other={counts['other']}  proceedings={counts['otherpubs']}  "
          f"manual={len(manual)}")
    print(f"  \\ntot={total} (all={len(kept)}, refereed-only={refereed})  "
          f"h-index={raw['hindex']}")
    if excluded & libs["all"]:
        print(f"  excluded {len(excluded & libs['all'])}: "
              f"{sorted(excluded & libs['all'])}")

    if warn:
        print(f"\n{len(warn)} warning(s):")
        for w in sorted(set(warn)):
            print(f"  ! {w}")


if __name__ == "__main__":
    main()
