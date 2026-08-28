"""
analyze_columns.py

Deterministic profiling + fuzzy value clustering for the `data-cleaner`
Claude Skill. This script does NOT interpret meaning — no language
reasoning, no hardcoded category synonyms. It only does the mechanical
work: shape/dtype/null/duplicate profiling, and grouping similar string
values by edit distance. Semantic tiering (deciding whether a value is a
plausible variant of a category) happens in Claude's own reasoning per
SKILL.md, not here.

Usage (standalone, for manual testing without a Claude session):
    python analyze_columns.py path/to/data.csv

Usage (from Claude, via code execution):
    from scripts.analyze_columns import profile_columns, cluster_similar_values
    profile = profile_columns(df)
    clusters = cluster_similar_values(df["gender"].dropna().unique())
"""

from __future__ import annotations

import sys
from dataclasses import dataclass, field
from difflib import SequenceMatcher

import pandas as pd

# Cardinality ratio above which a text column is flagged as "looks
# categorical but is messier than expected." This is a heuristic starting
# point, not a hard rule -- tune based on real usage.
CATEGORICAL_CARDINALITY_THRESHOLD = 0.5

# Similarity score (0-1, via difflib) above which two values are grouped
# as a likely match. This catches case/whitespace/minor-typo variants only
# -- it will NOT catch semantic synonyms like "guy" -> "male" or
# translations like "okunrin" -> "male". That's intentional; those need
# Claude's reasoning layer, not string distance.
SIMILARITY_THRESHOLD = 0.82


@dataclass
class ColumnProfile:
    name: str
    dtype: str
    null_count: int
    null_pct: float
    unique_count: int | None = None
    cardinality_ratio: float | None = None
    looks_categorical_but_messy: bool = False


@dataclass
class ProfileResult:
    row_count: int
    duplicate_row_count: int
    columns: list[ColumnProfile] = field(default_factory=list)


def profile_columns(df: "pd.DataFrame") -> ProfileResult:
    """
    Produce a structural profile of the DataFrame: shape, nulls, dtypes,
    duplicate rows, and for object/text columns, cardinality info used to
    flag likely-categorical columns worth running cluster_similar_values
    on.

    Returns a ProfileResult. Does not mutate df. Does not fix anything --
    profiling only.
    """
    row_count = len(df)
    duplicate_row_count = int(df.duplicated().sum())

    columns: list[ColumnProfile] = []
    for col in df.columns:
        series = df[col]
        null_count = int(series.isna().sum())
        null_pct = round((null_count / row_count) * 100, 2) if row_count else 0.0

        profile = ColumnProfile(
            name=col,
            dtype=str(series.dtype),
            null_count=null_count,
            null_pct=null_pct,
        )

        # Match both the legacy `object` dtype and pandas 3.x's StringDtype.
        if pd.api.types.is_string_dtype(series):
            non_null = series.dropna()
            unique_count = non_null.nunique()
            cardinality_ratio = (
                round(unique_count / len(non_null), 4) if len(non_null) else 0.0
            )
            profile.unique_count = unique_count
            profile.cardinality_ratio = cardinality_ratio
            # Heuristic: "looks categorical" columns have relatively few
            # unique values overall, but still messier than a truly clean
            # categorical column would be (some threshold band, not just
            # "any duplicates exist"). Refine this heuristic with real
            # data -- it's a starting point, not gospel.
            profile.looks_categorical_but_messy = (
                unique_count > 1
                and cardinality_ratio < CATEGORICAL_CARDINALITY_THRESHOLD
                and unique_count > _expected_clean_category_count(non_null)
            )

        columns.append(profile)

    return ProfileResult(
        row_count=row_count,
        duplicate_row_count=duplicate_row_count,
        columns=columns,
    )


def _expected_clean_category_count(series: "pd.Series") -> int:
    """
    Rough heuristic for "how many categories would this column have if it
    were clean" -- currently a placeholder. TODO(opencode): consider
    approaches like counting values above a minimum frequency threshold
    (e.g. values appearing in >5% of rows are 'real' categories, the long
    tail is noise) rather than a fixed guess. Keep this simple and
    explainable -- it only needs to flag columns for review, not be
    perfectly accurate.
    """
    return 8


@dataclass
class ValueCluster:
    representative: str
    members: list[str]


def cluster_similar_values(values: list[str]) -> list[ValueCluster]:
    """
    Group a list of distinct string values into clusters by string
    similarity (case-insensitive, whitespace-insensitive, edit-distance
    based). Purely mechanical -- does not know or guess what the values
    *mean*. A value like "guy" will NOT be grouped with "male" here (no
    string similarity); that kind of semantic match is Claude's job per
    SKILL.md Phase 3, not this function's.

    Returns clusters sorted by size descending. Singleton clusters (no
    similar match found) are still returned as single-member clusters --
    the caller decides what to do with them (Tier 2/3 classification).
    """
    normalized = {v: v.strip().lower() for v in values}
    unclustered = list(values)
    clusters: list[ValueCluster] = []

    while unclustered:
        seed = unclustered.pop(0)
        members = [seed]
        remaining = []
        for candidate in unclustered:
            score = SequenceMatcher(
                None, normalized[seed], normalized[candidate]
            ).ratio()
            if score >= SIMILARITY_THRESHOLD:
                members.append(candidate)
            else:
                remaining.append(candidate)
        unclustered = remaining
        clusters.append(ValueCluster(representative=seed, members=members))

    clusters.sort(key=lambda c: len(c.members), reverse=True)
    return clusters


def _print_report(path: str) -> None:
    """Standalone CLI entry point for manual testing without Claude."""
    df = pd.read_csv(path)
    result = profile_columns(df)

    print(f"Rows: {result.row_count} | Duplicate rows: {result.duplicate_row_count}\n")
    for col in result.columns:
        print(f"- {col.name} ({col.dtype}): {col.null_pct}% null", end="")
        if col.cardinality_ratio is not None:
            flag = " <-- looks categorical but messy" if col.looks_categorical_but_messy else ""
            print(f", {col.unique_count} unique values, ratio {col.cardinality_ratio}{flag}")
        else:
            print()

    print("\nFlagged columns -- clustering values:")
    for col in result.columns:
        if col.looks_categorical_but_messy:
            values = df[col.name].dropna().unique().tolist()
            clusters = cluster_similar_values(values)
            print(f"\n  {col.name}:")
            for cluster in clusters:
                print(f"    {cluster.representative!r}: {cluster.members}")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("Usage: python analyze_columns.py path/to/data.csv")
        sys.exit(1)
    _print_report(sys.argv[1])
