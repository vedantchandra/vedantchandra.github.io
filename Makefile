# Repo-root tasks. One command takes a CV edit all the way to the live site.
#
#   make cv        rebuild the CV, commit, push -> live
#   make cv-pubs   same, but refresh publications (CV and website) from SciX first
#   make site      build the website, commit, push -> live (everything but the CV)
#   make preview   website on http://localhost:4321, updating as you edit
#   make status    show the GitHub builds for recent pushes
#   make pdf       rebuild the CV PDF only, no git (same as editor build)
#
# Custom commit message:  make cv MSG="Add Hubble fellowship"

SITE_PDF := site/public/assets/cv.pdf
# Written by the CV's publication pipeline for the website, so it ships with it.
SITE_PUBS := site/src/data/publications.json
BRANCH   := master
MSG      ?=

# Exported, not interpolated into the recipe: a message with newlines or
# quotes would otherwise be pasted straight into /bin/sh and break it.
export MSG
export DEFMSG

.PHONY: help cv cv-pubs site preview pdf status _push
.DEFAULT_GOAL := help

help:
	@grep -E '^#' $(MAKEFILE_LIST) | head -10 | sed 's/^# \{0,1\}//'

# The usual loop: you edited cv/chandra_cv.tex, now put it on the site.
# cv/Makefile's `publish` runs `check` first, so a CV with a dropped font or
# a LaTeX error never reaches the website.
cv:
	@$(MAKE) --no-print-directory -C cv publish
	@$(MAKE) --no-print-directory _push PATHS="cv $(SITE_PDF) $(SITE_PUBS)" DEFMSG="Update CV"

# Same, but hit ADS first and regenerate the publication sections.
# Read the warnings it prints -- see cv/pubs/README.md.
cv-pubs:
	@$(MAKE) --no-print-directory -C cv pubs
	@$(MAKE) --no-print-directory -C cv publish
	@$(MAKE) --no-print-directory _push PATHS="cv $(SITE_PDF) $(SITE_PUBS)" DEFMSG="Update CV"

# Everything that is not the CV. Deliberately leaves out what `make cv` ships,
# so a half-finished CV never rides along with a typo fix. Builds first, so a
# broken page is caught here rather than on GitHub.
site: site/node_modules
	@npm --prefix site run --silent build
	@$(MAKE) --no-print-directory _push DEFMSG="Update site" \
	  PATHS="site ':!$(SITE_PDF)' ':!$(SITE_PUBS)' \
	         README.md Makefile .github .vscode .gitignore"

preview: site/node_modules
	@npm --prefix site run dev

# First use on a new machine, or after package-lock.json changes.
site/node_modules: site/package-lock.json
	npm --prefix site ci
	@touch $@

# Rebuild the PDF without touching git. Identical to the VS Code build.
pdf:
	@$(MAKE) --no-print-directory -C cv pdf

status:
	@gh run list --workflow=deploy.yml --limit 5

# ---------------------------------------------------------------------------
# Shared: stage PATHS, commit, push, tell you where to look.
# ---------------------------------------------------------------------------
_push:
	@branch=$$(git rev-parse --abbrev-ref HEAD); \
	if [ "$$branch" != "$(BRANCH)" ]; then \
	  echo "on branch '$$branch', not '$(BRANCH)'."; \
	  echo "only '$(BRANCH)' goes live -- not pushing."; \
	  exit 1; \
	fi; \
	if [ -z "$$(git status --porcelain -- $(PATHS) 2>/dev/null)" ]; then \
	  echo "nothing changed -- the live site already matches."; \
	  exit 0; \
	fi; \
	git add -- $(PATHS); \
	git status --short -- $(PATHS); \
	msg="$$MSG"; [ -n "$$msg" ] || msg="$$DEFMSG"; \
	git commit -q -m "$$msg"; \
	git push -q origin $(BRANCH); \
	echo; \
	echo "pushed. GitHub is building the site (a minute or two):"; \
	echo "    make status                            # watch it"; \
	echo "    https://vedantchandra.com"
