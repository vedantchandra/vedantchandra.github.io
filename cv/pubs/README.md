# Publication list pipeline

`build_pubs.py` turns three ADS libraries (served by SciX, `api.scixplorer.org`)
into the CV's publication sections (`generated/*.tex`, which `chandra_cv.tex`
`\input`s) and, from the same decisions, the website's Publications page data
(`../site/src/data/publications.json`, written only where the Astro `site/`
exists). One run, one set of overrides, both outputs.

```bash
make            # refresh from ADS + rebuild the PDF
make offline    # rebuild from the cached ADS response (no network)
make check      # fonts embedded, no LaTeX errors
```

## Division of labour

- **`build_pubs.py` owns content.** Author lists, journal strings, ordering,
  counters.
- **`chandra_cv.tex` and `config/` own appearance.** Fonts, spacing,
  section headings.

If you find yourself parsing text in the `.tex`, or setting font sizes in
Python, the change is in the wrong file.

**Never hand-edit `generated/*.tex`** — every build clobbers it. Corrections
go in `overrides.yaml`.

## How the sections are split

Three nested ADS libraries, differenced:

| CV section | set |
|---|---|
| Lead-Author Publications | `lead` |
| Publications as Co-Lead or Supervising Author | `leadcolead − lead` |
| Co-Authored Publications | `all − leadcolead` |
| Other Publications | any `doctype=inproceedings` (SPIE), whichever library it is in, plus `manual_publications` |

No author-position parsing: membership is whatever you curated in ADS. Move a
paper between sections by moving it between libraries. The build asserts
`lead ⊆ leadcolead ⊆ all` and stops if that breaks, so a paper filed in only
the small library is an error rather than a silent omission.

Entries ADS does not have (white papers, press pieces) are listed under
`manual_publications` in `overrides.yaml`, typed exactly as they should read.
They are merged by year with the proceedings into
`generated/pubs-otherpubs.tex` (bare `\item`s inside the CV's own list) and
into the website's Other Publications.

## `overrides.yaml`

Everything ADS cannot know:

| key | purpose |
|---|---|
| `libraries` | the three ADS library IDs |
| `self_ads_name` | who to bold |
| `advisees` | who gets the `$^\ast$` |
| `name_fixes` | ADS spells some people two ways; normalise before matching |
| `exclude` | in a library but not wanted as a generated CV entry |
| `manual_publications` | Other Publications entries ADS does not have |
| `journal_overrides` | where an eprint was submitted — ADS has no such field |
| `year_overrides` | force a display year |
| `refereed_only` | count only `doctype=article` in `\ntot` |

The build warns about **stale** overrides — a `journal_overrides` entry whose
paper is now published, or whose arXiv bibcode has vanished because ADS
merged it into the journal record — so you know which lines to delete.

Editing this file is enough: `make pdf` / `make cv` notice the change and
regenerate the sections from the cache before rebuilding.

Papers with no ADS record are deliberately out of scope: the CV shows exactly
what is in the libraries. To add a paper, add it to ADS.

## Warnings are the point

A clean run is not the goal; read the warnings. They flag the three things
that need a human:

1. `NO journal known for preprint …` — add it to `journal_overrides`.
2. `journal read from arXiv comment …` — guessed from free text; pin it if wrong.
3. `no final pagination yet` — rendered as "in press"; correct until the
   volume/page appear, then it fixes itself.

## The token

Read from `~/.ads/dev_key` (chmod 600) or `$ADS_DEV_KEY`. Deliberately never
read from inside the repo, so it cannot be committed. Get one at
<https://scixplorer.org/user/settings/token>.

## Known cosmetic difference

ADS title case is not uniform across journals — MNRAS records come back
sentence-cased ("Computational tools for the spectroscopic analysis…") while
ApJ records are title-cased. The old hand-written CV title-cased everything.
Normalising this automatically is risky (`SDSS-V`, `LP 398-9`, `r-process`),
so it is left as ADS provides it.
