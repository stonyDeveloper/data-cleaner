"""
test_analyze_columns.py

Sanity tests for the deterministic profiling + clustering layer of the
`data-cleaner` skill. These verify the mechanical parts only -- they do
NOT test Claude's semantic tiering (SKILL.md Phase 3), which requires a
real conversation session.

Run with:
    python scripts/test_analyze_columns.py
or:
    python -m pytest scripts/test_analyze_columns.py
"""

from __future__ import annotations

import os
import sys

import pandas as pd

# Make `analyze_columns` importable whether run from the repo root or from
# inside scripts/.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from analyze_columns import cluster_similar_values, profile_columns

# --- Fixtures -------------------------------------------------------------


def _clean_categorical_frame() -> pd.DataFrame:
    """A tidy gender column: exactly two unique values, no nulls."""
    values = ["M"] * 50 + ["F"] * 50
    return pd.DataFrame({"gender": values})


def _messy_categorical_frame() -> pd.DataFrame:
    """A gender column with many messy variants of 'male'/'female'."""
    values = [
        "M",
        "M ",
        "m",
        "Male",
        "male",
        "Male ",
        "man",
        "MAN",
        "guy",
        "Guy",
        "okunrin",
        "Okunrin",
        "F",
        "f",
        "F ",
        "Female",
        "female",
        "Female ",
        "woman",
        "Woman",
        "lady",
        "Lady",
        "Femmale",
        "Femle",
        "femalee",
    ]
    rows = [values[i % len(values)] for i in range(100)]
    return pd.DataFrame({"gender": rows})


def _free_text_frame() -> pd.DataFrame:
    """A high-cardinality free-text column: every row is essentially unique."""
    rows = [f"note number {i} about subject {i * 7}" for i in range(100)]
    return pd.DataFrame({"comment": rows})


def _nulls_and_numeric_frame() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "amount": [12.5, 3, None, 8.2, 10],
            "city": ["Lagos", None, "Abuja", "Lagos", "Kano"],
        }
    )


# --- profile_columns ------------------------------------------------------


def test_clean_categorical_column_is_not_flagged():
    result = profile_columns(_clean_categorical_frame())
    gender = next(c for c in result.columns if c.name == "gender")
    assert gender.looks_categorical_but_messy is False


def test_messy_categorical_column_is_flagged():
    result = profile_columns(_messy_categorical_frame())
    gender = next(c for c in result.columns if c.name == "gender")
    assert gender.looks_categorical_but_messy is True


def test_free_text_column_is_not_flagged():
    result = profile_columns(_free_text_frame())
    comment = next(c for c in result.columns if c.name == "comment")
    assert comment.looks_categorical_but_messy is False


def test_null_count_and_percentage():
    result = profile_columns(_nulls_and_numeric_frame())
    city = next(c for c in result.columns if c.name == "city")
    assert city.null_count == 1
    assert city.null_pct == 20.0


def test_duplicate_row_count():
    df = pd.DataFrame({"a": [1, 1, 2, 2, 2, 3]})
    result = profile_columns(df)
    # Value 1 appears twice -> 1 duplicate; value 2 appears 3 times -> 2 dups.
    assert result.duplicate_row_count == 3


def test_numeric_column_has_no_cardinality_info():
    result = profile_columns(_nulls_and_numeric_frame())
    amount = next(c for c in result.columns if c.name == "amount")
    assert amount.unique_count is None
    assert amount.cardinality_ratio is None


def test_empty_dataframe_does_not_crash():
    df = pd.DataFrame({"a": pd.Series(dtype="object"), "b": pd.Series(dtype="int64")})
    result = profile_columns(df)
    assert result.row_count == 0
    assert result.duplicate_row_count == 0
    for col in result.columns:
        assert col.null_count == 0


# --- cluster_similar_values -----------------------------------------------


def test_case_and_whitespace_variants_cluster():
    values = ["M", "m", "M ", "Male", "male", "Male "]
    clusters = cluster_similar_values(values)
    normalized_clusters = sorted(
        sorted({v.strip().lower() for v in c.members}) for c in clusters
    )
    # "M"/"m"/"M " cluster together on string similarity (normalize to "m"),
    # and "Male"/"male"/"Male " cluster together (normalize to "male"). The
    # two groups stay separate because "M" and "Male" are not similar enough.
    assert len(clusters) == 2
    assert normalized_clusters == [["m"], ["male"]]


def test_typo_variants_cluster():
    values = ["Female", "Femmale", "Femle", "femalee", "woman"]
    cluster = next(
        c for c in cluster_similar_values(values) if c.representative.lower() == "female"
    )
    normalized = {v.strip().lower() for v in cluster.members}
    assert normalized == {"female", "femmale", "femle", "femalee"}


def test_semantic_synonyms_do_not_cluster():
    values = ["male", "man", "guy", "okunrin"]
    clusters = cluster_similar_values(values)
    # No string-similarity link exists between these; each should stay a
    # single-member cluster. Semantic pairing is Claude's job, not ours.
    assert all(len(c.members) == 1 for c in clusters)
    assert len(clusters) == 4


def test_singletons_are_returned():
    clusters = cluster_similar_values(["Alpha", "shor", "midas"])
    assert len(clusters) == 3
    assert all(len(c.members) == 1 for c in clusters)


def test_clusters_sorted_by_size_descending():
    values = ["M", "m", "M ", "Male", "F", "f", "x", "y", "z"]
    clusters = cluster_similar_values(values)
    sizes = [len(c.members) for c in clusters]
    assert sizes == sorted(sizes, reverse=True)


# --- Standalone runner ----------------------------------------------------


def _run_all() -> int:
    tests = [
        (name, obj)
        for name, obj in sorted(globals().items())
        if name.startswith("test_") and callable(obj)
    ]
    failures = 0
    for name, fn in tests:
        try:
            fn()
            print(f"PASS {name}")
        except AssertionError as exc:
            failures += 1
            print(f"FAIL {name}: {exc}")
        except Exception as exc:  # noqa: BLE001 - report any error, don't die
            failures += 1
            print(f"ERROR {name}: {exc!r}")
    print(f"\n{len(tests) - failures}/{len(tests)} passed")
    return failures


if __name__ == "__main__":
    sys.exit(1 if _run_all() else 0)