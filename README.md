# data-cleaner

A [Claude Agent Skill](https://docs.anthropic.com/en/docs/agents-and-tools/agent-skills/overview) that gives Claude a consistent, safe procedure for cleaning messy tabular data (pandas DataFrames, CSVs).

The skill never silently changes or drops data. Every non-trivial cleaning decision — categorization, drop, or fill — is measured, proposed to the user, and confirmed before being applied. Claude does the tedious profiling and grouping; the person who understands the data makes the judgment calls.

## The workflow it encodes

1. **Structural profile** — shape, dtypes, nulls, duplicates, and cardinality per column.
2. **Categorical value detection** — mechanical fuzzy-clustering of similar-looking string values.
3. **Semantic tiering** — Claude sorts values into *high confidence* (propose a mapping), *medium confidence* (ask), and *unclassified* (never guess or drop).
4. **Present and confirm** — mappings are shown to the user, who approves/edits/overrides.
5. **Apply and summarize** — apply only what's confirmed and report what changed.

## Folder layout

```
data-cleaner/
├── SKILL.md                       — the skill definition (instructions Claude follows)
├── scripts/
│   ├── analyze_columns.py         — deterministic profiling + fuzzy clustering
│   └── test_analyze_columns.py    — sanity tests for the deterministic layer
└── references/
    └── .gitkeep                   — reserved for future domain variant lists
```

## Running the script standalone

The deterministic layer works without Claude and only needs `pandas` (clustering uses stdlib `difflib`):

```bash
pip install pandas
python scripts/analyze_columns.py path/to/data.csv
```

The script prints a structural profile and, for flagged columns, groups of string-similar values. It deliberately does **not** interpret meaning — no language reasoning, no hardcoded category synonyms. That judgment belongs to Claude, per `SKILL.md`.

Run the sanity tests with:

```bash
python scripts/test_analyze_columns.py
# or
python -m pytest scripts/test_analyze_columns.py
```

## What this repo can and cannot validate

- **Can validate:** the deterministic profiling and clustering logic (shape/dtype/nulls/duplicates/cardinality, and string-similarity grouping).
- **Cannot validate:** the conversational detect → propose → confirm *behavior*. The skill's actual value lives in how Claude pauses to ask the user instead of guessing, which only runs inside a real Claude session. This repo alone lets you check the deterministic layer; testing the loop itself requires loading the skill into Claude (Console/API with the Skills API, or Claude.ai / Claude Code).