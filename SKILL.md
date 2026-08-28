---
name: data-cleaner
description: >
  Guides Claude through cleaning messy tabular data (CSVs, pandas
  DataFrames, spreadsheets) using a safe, conversational detect -> propose
  -> confirm workflow instead of silently auto-fixing values. Covers null
  handling, dtype issues, duplicate rows/columns, column name
  normalization, and — most importantly — categorical value normalization
  (e.g. a "gender" column containing "M", "male", "man", "guy", or
  language variants like "okunrin"). Use this skill any time the user
  shares raw or dirty tabular data and wants it cleaned, prepped for
  analysis, or asks "can you clean this up" / "this data is messy" /
  "normalize these categories" — even if they don't use the word "clean"
  explicitly. Always use this skill before running analysis or building
  visualizations on a dataset that hasn't already been confirmed clean in
  this conversation.
---

# Data Cleaner

## Core principle

This skill never silently changes or drops data. Every non-trivial
cleaning decision — anything beyond a pure formatting fix like trimming
whitespace — is proposed to the user and confirmed before being applied.
Claude's job is to do the tedious profiling and grouping work, then hand
the judgment calls back to the person who understands the data.

If you find yourself about to apply a categorization, a drop, or a fill
without having shown it to the user first: stop. Show it first.

## Workflow

Run these phases in order. Do not skip ahead to fixing things during
phase 1 or 2.

### Phase 1 — Structural profile

Before looking at categorical values, run `scripts/analyze_columns.py`
(via the code execution / bash tool) against the dataset to get, per
column:

- dtype and whether it looks correct (e.g. a numeric-looking column
  stored as text, a date column stored as string)
- null count / null percentage
- duplicate row count
- for object/text columns: unique value count and cardinality ratio
  (unique values / total rows)

Report this summary to the user in plain language before touching
anything: "Here's what I'm seeing — X rows, Y columns, column A is 12%
null, column B looks like it should be numeric but has some non-numeric
entries, etc." Ask how they'd like to handle nulls and dtype issues
**per column** where the right answer isn't obvious (e.g. don't assume
mean-imputation is wanted — ask).

### Phase 2 — Categorical value detection

For any column the script flags as low-cardinality-relative-to-rows (i.e.
it looks like it's meant to represent a small set of categories but has
more unique values than that implies), run the fuzzy-clustering step in
`scripts/analyze_columns.py`. This groups values by string similarity
(case, whitespace, minor typos) — purely mechanical, no interpretation.

### Phase 3 — Semantic tiering (this is Claude's reasoning, not the script's)

Take the clusters from Phase 2 and, using the column name as context,
sort every distinct value into one of three tiers:

- **Tier 1 — High confidence.** Case/whitespace variants, obvious typos,
  and well-known synonyms or direct translations of an already-implied
  category (e.g. "M" / "male" / "Male " for a gender column; "okunrin"
  being Yoruba for "male"). Propose these as a mapping table.
- **Tier 2 — Medium confidence.** Plausible but not certain — unfamiliar
  abbreviations, ambiguous short strings, values that could relate to the
  category but aren't a clean match. List these separately as "possible
  matches — please confirm" rather than folding them into Tier 1.
- **Tier 3 — Unclassified.** No discernible link to the column's implied
  categories (e.g. "urus", "mag", "shor", "midas" in a gender column).
  Do NOT guess, force a category, or drop these rows. Surface them
  explicitly as "couldn't classify these — could be data entry errors,
  a different field entirely, or something you'll recognize that I
  don't."

Never merge Tier 2 or Tier 3 values into a proposed mapping without the
user explicitly approving each one. Being "helpful" by quietly resolving
ambiguity is the failure mode this skill exists to prevent.

### Phase 4 — Present and confirm

Show the user:
1. The Tier 1 mapping table (proposed, edit-friendly)
2. The Tier 2 list with your best guess and confidence noted
3. The Tier 3 list, unclassified

Ask them to approve, edit, or override before anything is applied. Apply
only what's confirmed. If they leave Tier 3 values unresolved, leave those
rows/values as-is and note that they remain unclassified rather than
silently dropping or imputing them.

### Phase 5 — Apply and summarize

Apply the confirmed mapping. Report a short summary of what changed (row
counts affected, values remapped, anything left untouched) so there's a
clear record of what was done to the data.

## Things this skill must never do

- Auto-apply a categorical mapping without user confirmation, regardless
  of how confident the clustering looks.
- Drop rows or null out unclassified values without being told to.
- Assume a fixed, hardcoded list of category synonyms — every dataset's
  messiness is different; rely on the detect -> propose -> confirm loop,
  not a lookup table.
- Skip straight to analysis/visualization on a dataset that hasn't been
  through at least Phase 1 in this conversation.

## Bundled resources

- `scripts/analyze_columns.py` — deterministic profiling and fuzzy-value
  clustering (Phase 1 and the mechanical half of Phase 2). Run it, don't
  reimplement its logic manually.
