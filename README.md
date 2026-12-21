# vedantchandra.com

My personal website — an Astro site in `site/`, served by GitHub Pages — together
with the LaTeX source for my CV in `cv/`.

## Updating the CV

Edit `cv/chandra_cv.tex`. In VS Code, LaTeX Workshop rebuilds on save;
`.vscode/settings.json` pins XeLaTeX, which this template requires. Then:

    make cv

That rebuilds the PDF, checks it, copies it to `site/public/assets/cv.pdf`,
commits, and pushes. GitHub then rebuilds the site — `make status` shows the build.

The publication sections are generated from my ADS libraries (now served by
SciX), not typed by hand, and the website's Publications page is built from the
same data. To refresh both and publish in one step:

    make cv-pubs

Read the warnings it prints — they list what needs a human. Fixes (journal for
a preprint, advisee asterisks, name spellings) go in `cv/pubs/overrides.yaml`;
after editing it, plain `make cv` regenerates and publishes. Move a paper
between sections by moving it between libraries on scixplorer.org. Never edit
`cv/generated/*.tex` — every build overwrites it. Details in `cv/pubs/README.md`.

## Updating the website

    make preview

shows the site at http://localhost:4321 and updates as you save. The text is in
`site/src/pages/`: `index.astro` (homepage) and `research.astro`. Then:

    make site

builds it, commits, and pushes. `site/src/layouts/Base.astro` holds the header
and nav bar; `site/src/styles/site.css` holds the styling. Files in
`site/public/` are served as they are (`site/public/assets/cv.pdf` is
vedantchandra.com/assets/cv.pdf).

## Requirements

- XeLaTeX (MacTeX / TeX Live) and `latexmk`
- `pdfinfo` and `pdffonts` (poppler)
- for `make cv-pubs`: Python 3 with PyYAML, and a SciX/ADS API token in
  `~/.ads/dev_key` (from https://scixplorer.org/user/settings/token)
- for the website: Node.js 22.12 or later
- for `make status`: the GitHub CLI (`gh`)

Run `make` with no arguments for the full list of targets.
