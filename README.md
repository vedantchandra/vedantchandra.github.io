# vedantchandra.com

My personal website — a Jekyll site served by GitHub Pages — together with the
LaTeX source for my CV.

## Updating the CV

Edit `cv/chandra_cv.tex`. In VS Code, LaTeX Workshop rebuilds on save;
`.vscode/settings.json` pins XeLaTeX, which this template requires. Then:

    make cv

That rebuilds the PDF, checks it, copies it to `assets/cv.pdf`, commits, and
pushes. GitHub Pages redeploys in about a minute — `make status` shows the build.

The publication sections are generated from my ADS libraries (now served by
SciX), not typed by hand. To refresh them and publish in one step:

    make cv-pubs

Read the warnings it prints — they list what needs a human. Fixes (journal for
a preprint, advisee asterisks, name spellings) go in `cv/pubs/overrides.yaml`;
after editing it, plain `make cv` regenerates and publishes. Move a paper
between sections by moving it between libraries on scixplorer.org. Never edit
`cv/generated/*.tex` — every build overwrites it. Details in `cv/pubs/README.md`.

## Updating the website

Edit `index.md` (about, publications, contact), `research.md`, or `friends.md`.
Then:

    make site

`_layouts/default.html` holds the header and nav bar; `_sass/` holds the styling.

## Requirements

- XeLaTeX (MacTeX / TeX Live) and `latexmk`
- `pdfinfo` and `pdffonts` (poppler)
- for `make cv-pubs`: Python 3 with PyYAML, and a SciX/ADS API token in
  `~/.ads/dev_key` (from https://scixplorer.org/user/settings/token)
- for `make status`: the GitHub CLI (`gh`)

Run `make` with no arguments for the full list of targets.
