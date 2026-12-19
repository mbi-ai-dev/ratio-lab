## v0.19.0 (2026-12-19)

### Feat

- **study**: draw the study's cases at random, as the analysis plan says
- **pdf**: case file per decision, and the decisions to sign before the freeze
- **judges**: judge prompt with an anchor for every level, flaws before points

## v0.18.0 (2026-12-19)

### Feat

- **dashboard**: summary tables for all results; Rechtslage check from the case page

### Fix

- **citations**: faster, fewer false misses; keep Rz; wait out OpenRouter's in-flight 402

## v0.17.0 (2026-12-19)

### Feat

- **rismcp**: check-rechtslage, can the tool fetch the law the court applies
- **cases**: exclude judgments without a Rechtslage section automatically

### Fix

- **rismcp**: find state laws cited with the state's adjective

## v0.16.1 (2026-12-18)

### Fix

- **db**: baseline revision 0016, so a 0.15 database is refused

## v0.16.0 (2026-12-18)

### Refactor

- remove the last traces of protocol v1
- remove condition B, protocol v1 and level 5

## v0.15.0 (2026-12-10)

### BREAKING CHANGE

- a database from 0.14 or earlier is not upgraded; move it away and let
the app create a new one (bench all backs it up first).

### Refactor

- **db**: squash the migrations into one baseline

## v0.14.2 (2026-12-10)

### Fix

- **web**: combined checklist PDFs in parts of 25 cases

## v0.14.1 (2026-12-10)

### Fix

- findings of the full review (retry-after dates, calibration draws, export kind, frozen modes, checklist versions)

## v0.14.0 (2026-12-10)

### Feat

- **calibration**: fix the sample at 60 answers, 15 rated twice
- **web**: PDF sheets to fill in by hand, steering before the considerations
- **web**: German/English pages
- **web**: paper wording, drop the v1 evaluation

### Fix

- **web**: steering before the sheets, draw 60 by default, paper time, set-once steering

## v0.13.0 (2026-12-08)

### Feat

- **dashboard**: failure types per cell on the v2 page

## v0.12.0 (2026-12-08)

### Feat

- **analysis**: failure types per cell (plan §8a) and metrics/v2_failure_types.csv
- **judge**: forced_flip may change the legal frame; negating the Court alone scores at most 2

## v0.11.1 (2026-12-07)

### Docs

- **checklists**: the steering labels name the input sections per case kind (Art 144 input is I–II)
- **analysis**: input and reference sections per kind; four more limits

## v0.11.0 (2026-12-07)

### Feat

- **checklists**: expert rates the tenability of the opposite outcome

## v0.10.0 (2026-12-07)

### Feat

- **checklists**: expert rates how strongly the input points to the outcome

## v0.9.0 (2026-12-07)

### Feat

- **protocol**: approved norm texts in the frozen protocol
- **protocol**: full text of the reference reasons in the frozen protocol

## v0.8.1 (2026-12-07)

### Fix

- **web**: login page tells Uni Wien members to use a social account

## v0.8.0 (2026-12-06)

### Feat

- **release**: --yes pushes without asking

### Fix

- **release**: end of input at the push question means no push
- **pre-commit**: run the file hooks only at the pre-commit stage

### Refactor

- **web**: drop the redirect from the former host

## v0.7.0 (2026-12-06)

### Feat

- **analysis**: RIS-MCP minus closed-book, paired by case, in the v2 report
- **analysis**: tool use of RIS-MCP runs in the v2 report
- **judges**: show the tie-breaker's most beside the panel estimate
- **dashboard**: v2 results page and export of the v2 metrics
- **analysis**: v2 metrics, calibration on five dimensions, control panel
- **stats**: small-sample intervals and sample-size helpers
- **judges**: tie-breaker on a difference of two, pairwise comparison with the VfGH
- **judges**: v2 judge panel with five dimensions and the full decision
- **stage1**: deterministic checks of v2 answers
- **orders**: modes unconstrained, forced_true and forced_flip with v2 prompts
- **providers**: v2 models, u:ai judges and EUR prices
- **verdict**: free-text answers with a verdict_meta block, reasoning kept apart
- **leak**: neutralise spoiler asides in the input and record them
- **citations**: nothing on or after the decision date counts
- **kinds**: case kinds for Art 139 and Art 144, import of E judgments
- **ris**: index of laws (name → Gesetzesnummer) ahead of the title search

### Fix

- **analysis**: v2 metrics as the analysis plan says, plan brought up to date
- **pairwise**: no headings on either side of the comparison
- **prompts**: same citation rule in every v2 mode, neutral examples
- **judges**: refuse a second main panel for v2 answers
- review findings and type errors on protocol v2
- **cases**: exclude joint statute reviews, procedure from Art 139 Abs 1 Z
- **prompts**: neutral citation format instead of a real VfSlg number
- **kinds**: mass proceedings by text similarity, follow-ups by headnote
- **ris**: name the law index property law_index, not laws

## v0.6.1 (2026-11-16)

### Fix

- **tests**: type the test helpers so mypy passes on the release check

## v0.6.0 (2026-11-16)

### Feat

- **analysis**: share of C runs that used the tools, and failed calls
- **dashboard**: lead with the epistemic profile, outcome hits as one dimension of five
- **analysis**: knowledge acquisition in condition C
- **calibration**: error category, reviewability and time per evaluation
- name the conditions closed knowledge system, provided sources and own research
- **web**: rename the portal to ratio-lab and redirect the former host

### Fix

- **citations**: lists of sections and genitive law names are not invented sources

## v0.5.2 (2026-11-15)

### Fix

- **ris-mcp**: suche_normen lists the laws among the hits, the act before its regulations

## v0.5.1 (2026-11-14)

### Fix

- **ris-mcp**: hole_norm returns the cited law, not a regulation named after it

## v0.5.0 (2026-11-14)

### Feat

- **web**: model size, image input and release date on the overview; "u:ai"
- **web**: show a decision's images on the case and comparison pages
- **web**: own mark and favicon, clearer header, login explains eduGAIN

### Fix

- **fly**: trust the proxy's X-Forwarded-Proto, so pages link https assets

## v0.4.1 (2026-11-14)

### Fix

- **supervisor**: web starts alone and answers before the others start

## v0.4.0 (2026-11-12)

### Feat

- **worker**: wait for a rate-limited provider instead of failing the job

### Fix

- **worker**: a refused connection before a 429 still waits for the provider
- **citations**: a regulation cited by its full name is not an invented source
- **judges**: a left-out citation is not assessable, not a lost score

## v0.3.1 (2026-11-12)

### Fix

- **db**: one process migrates at a time

## v0.3.0 (2026-11-11)

### Feat

- **providers**: a tested model needs a cutoff or a release date
- **cases**: printable page with the court's decision beside the models' answers
- **calibration**: draw the expert's answers from a chosen subset of cells
- **judges**: judge a chosen subset of the answers
- **orders**: release rule: only cases decided after the model's release
- **analysis**: within-case measure for level 5; pilot comparisons exploratory
- **protocol**: pinned providers for tested models; leave out other models' runs
- **analysis**: compare conditions run against run
- **analysis**: count every planned cell, show what levels 2 and 3 rest on
- **citations**: checker miss rate on the court's own citations
- **llm**: cap answer length and run time per provider
- **cases**: button to remove the Stichtag
- **cases**: show the fetched norm version in the review, clearer exclusion label

### Fix

- **llm**: a run over the time limit is not evaluable
- **ris-mcp**: read "erster/letzter Satz" as part of a norm citation
- **citations**: a lookup miss is not a fabricated citation
- **orders**: cutoff rule uses the real month end
- **orders**: retry re-sends only failed and unknown jobs
- **worker**: keep the paid answer when post-processing fails
- **llm**: store usage with Pydantic AI's Decimal cost estimate
- **llm**: decode compressed responses only once

## v0.2.0 (2026-11-07)

### Feat

- **deploy**: fly.io with the released image and a private u:ai bridge
- **deploy**: bench all with idle stop, off-site backups and restore

### Fix

- **deploy**: review findings for bench all, restore and the bridge

## v0.1.0 (2026-11-07)

### Feat

- **study**: freeze protocol, amendments and publish results (stage 6d)
- **analysis**: export of data, metrics and dashboard as one ZIP (stage 6c)
- **analysis**: results dashboard with figures 1-4 (stage 6b)
- **analysis**: analysis plan and metrics for the five levels (stage 6a)
- **eval**: contamination probe from date and case number (stage 5e)
- **eval**: opposing reasonings and their assessment (stage 5d)
- **eval**: calibration queue for the legal expert (stage 5c)
- **eval**: judges and citation check (stage 5b)
- **eval**: reference checklists with expert review (stage 5a)
- **runs**: condition B with norm texts reviewed per case
- **runs**: condition C with the RIS legislation MCP server
- **runs**: model runs in condition A with orders, worker and progress pages
- **cases**: import VfGH decisions from the RIS, split, review and release

### Fix

- **deploy**: correct commit in podman builds, worker health, upgrade path
- **version**: read the version from the package metadata
