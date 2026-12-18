"""Cleaning and slicing of OpenDOSM population tables.

The OpenDOSM tables are a full cube over sex x age x ethnicity, where
'both' / 'overall' rows are pre-computed aggregates. To avoid double counting,
every query selects exactly ONE level per dimension: either the aggregate
('both' / 'overall') or a set of mutually exclusive detailed categories.
"""
from __future__ import annotations

from collections.abc import Sequence

import numpy as np
import pandas as pd

CENSUS_YEARS = (1970, 1980, 1991, 2000, 2010, 2020)

SEX_LABELS = {"both": "Both sexes", "male": "Male", "female": "Female"}

ETHNICITY_LABELS = {
    "overall": "All ethnic groups",
    "bumi": "Bumiputera (1980-1990 only)",
    "bumi_malay": "Malay",
    "bumi_other": "Other Bumiputera",
    "chinese": "Chinese",
    "indian": "Indian",
    "other": "Other (1980-1990 only)",
    "other_citizen": "Other citizens",
    "other_noncitizen": "Non-citizens",
}

# Age bands differ by era (70+ in 1970s, 80+ in 1980s, 85+ from 1991);
# within any single year they never overlap.
AGE_ORDER = [
    "0-4", "5-9", "10-14", "15-19", "20-24", "25-29", "30-34", "35-39",
    "40-44", "45-49", "50-54", "55-59", "60-64", "65-69", "70+", "70-74",
    "75-79", "80+", "80-84", "85+",
]
AGE_RANK = {a: i for i, a in enumerate(AGE_ORDER)}

BOUNDARY_NOTES = {
    "W.P. Kuala Lumpur": "Counted under Selangor before 1980.",
    "W.P. Labuan": "Counted under Sabah before 1991.",
    "W.P. Putrajaya": "Counted under Selangor before 2010.",
}


def clean_population(df: pd.DataFrame) -> pd.DataFrame:
    """Standardise types, add year, convert thousands -> persons."""
    out = df.copy()
    out = out.dropna(subset=["population"])
    out["year"] = pd.to_datetime(out["date"]).dt.year.astype(int)
    for col in ("sex", "age", "ethnicity"):
        out[col] = out[col].astype(str).str.strip().str.lower()
    if "state" in out.columns:
        out["state"] = out["state"].astype(str).str.strip()
    out = out.rename(columns={"population": "population_k"})
    # Published values are rounded to 0.1 thousand; persons are therefore
    # precise to roughly +/-50 people.
    out["population"] = (out["population_k"] * 1000).round().astype("int64")
    out["is_census"] = out["year"].isin(CENSUS_YEARS)
    key = [c for c in ("state", "district", "year", "sex", "age", "ethnicity") if c in out.columns]
    out = out.drop_duplicates(subset=key, keep="last")
    return out.drop(columns=["date"]).reset_index(drop=True)


def available_categories(df: pd.DataFrame, year: int, col: str) -> list[str]:
    vals = df.loc[df["year"] == year, col].unique().tolist()
    vals = [v for v in vals if v not in ("overall", "both")]
    if col == "age":
        return sorted(vals, key=lambda a: AGE_RANK.get(a, 99))
    if col == "ethnicity":
        order = list(ETHNICITY_LABELS)
        return sorted(vals, key=lambda e: order.index(e) if e in order else 99)
    return sorted(vals)


def slice_population(
    df: pd.DataFrame,
    sex: str = "both",
    ethnicity: str = "overall",
    ages: Sequence[str] | None = None,
) -> pd.DataFrame:
    """Rows for one sex level, one ethnicity level and either the 'overall' age
    row or a set of detailed age bands (never both -> no double counting)."""
    mask = (df["sex"] == sex) & (df["ethnicity"] == ethnicity)
    if ages:
        mask &= df["age"].isin(list(ages))
    else:
        mask &= df["age"] == "overall"
    return df.loc[mask]


def label_ethnicity(s: pd.Series) -> pd.Series:
    return s.map(ETHNICITY_LABELS).fillna(s)


def fmt_people(n: float | int | None) -> str:
    if n is None or (isinstance(n, float) and np.isnan(n)):
        return "n/a"
    n = float(n)
    if abs(n) >= 1e6:
        return f"{n / 1e6:,.2f}M"
    if abs(n) >= 1e3:
        return f"{n / 1e3:,.1f}K"
    return f"{n:,.0f}"
