"""Reusable population analytics on cleaned OpenDOSM tables.

All functions expect output of ``data_processing.clean_population`` and are
careful to select a single aggregation level per dimension.
"""
from __future__ import annotations

from collections.abc import Sequence

import numpy as np
import pandas as pd

from .data_processing import AGE_RANK, available_categories, slice_population


def aggregate_population(
    df: pd.DataFrame,
    by: Sequence[str] = ("year",),
    sex: str = "both",
    ethnicity: str = "overall",
    ages: Sequence[str] | None = None,
) -> pd.DataFrame:
    """Total population grouped by ``by`` for the given filter combination."""
    sliced = slice_population(df, sex=sex, ethnicity=ethnicity, ages=ages)
    return sliced.groupby(list(by), as_index=False, observed=True)["population"].sum()


def yoy_growth(series_df: pd.DataFrame, value: str = "population", by: str | None = None) -> pd.DataFrame:
    """Add absolute and % year-over-year change. Gaps in years yield NaN."""
    out = series_df.sort_values(([by] if by else []) + ["year"]).copy()
    grp = out.groupby(by)[[value, "year"]] if by else out[[value, "year"]]
    prev = grp.shift(1)
    consecutive = (out["year"] - prev["year"]) == 1
    out["yoy_abs"] = np.where(consecutive, out[value] - prev[value], np.nan)
    out["yoy_pct"] = np.where(consecutive, (out[value] / prev[value] - 1) * 100, np.nan)
    return out


def state_ranking(state_df: pd.DataFrame, year: int, **filters) -> pd.DataFrame:
    """States ranked by population with national share (%)."""
    agg = aggregate_population(state_df[state_df["year"] == year], by=("state",), **filters)
    agg = agg.sort_values("population", ascending=False).reset_index(drop=True)
    total = agg["population"].sum()
    agg["share_pct"] = agg["population"] / total * 100 if total else np.nan
    agg["rank"] = np.arange(1, len(agg) + 1)
    return agg


def state_share(state_df: pd.DataFrame, year: int, state: str, **filters) -> float:
    r = state_ranking(state_df, year, **filters)
    row = r.loc[r["state"] == state, "share_pct"]
    return float(row.iloc[0]) if len(row) else float("nan")


def sex_ratio(df: pd.DataFrame, year: int, ethnicity: str = "overall", ages=None) -> float:
    """Males per 100 females."""
    d = df[df["year"] == year]
    m = slice_population(d, "male", ethnicity, ages)["population"].sum()
    f = slice_population(d, "female", ethnicity, ages)["population"].sum()
    return float(m / f * 100) if f else float("nan")


def age_distribution(df: pd.DataFrame, year: int, ethnicity: str = "overall") -> pd.DataFrame:
    """Male / female population per age band (for a population pyramid)."""
    d = df[df["year"] == year]
    bands = available_categories(d, year, "age")
    rows = d[d["age"].isin(bands) & d["sex"].isin(["male", "female"]) & (d["ethnicity"] == ethnicity)]
    out = rows.groupby(["age", "sex"], as_index=False)["population"].sum()
    out["order"] = out["age"].map(AGE_RANK)
    total = out["population"].sum()
    out["share_pct"] = out["population"] / total * 100 if total else np.nan
    return out.sort_values("order")


def ethnicity_distribution(df: pd.DataFrame, year: int, sex: str = "both", ages=None) -> pd.DataFrame:
    d = df[df["year"] == year]
    groups = available_categories(d, year, "ethnicity")
    parts = [aggregate_population(d, by=("year",), sex=sex, ethnicity=g, ages=ages).assign(ethnicity=g) for g in groups]
    if not parts:
        return pd.DataFrame(columns=["ethnicity", "population", "share_pct"])
    out = pd.concat(parts, ignore_index=True)[["ethnicity", "population"]]
    total = out["population"].sum()
    out["share_pct"] = out["population"] / total * 100 if total else np.nan
    return out.sort_values("population", ascending=False)


def broad_age_structure(df: pd.DataFrame, year: int, sex="both", ethnicity="overall") -> dict[str, float]:
    """Share (%) of children (0-14), working age (15-64) and elderly (65+)."""
    d = slice_population(df[df["year"] == year], sex, ethnicity, available_categories(df, year, "age"))
    def bucket(a: str) -> str:
        lo = int(a.split("-")[0].rstrip("+"))
        return "0-14" if lo < 15 else ("15-64" if lo < 65 else "65+")
    g = d.assign(b=d["age"].map(bucket)).groupby("b")["population"].sum()
    total = g.sum()
    return {k: float(g.get(k, 0) / total * 100) if total else float("nan") for k in ("0-14", "15-64", "65+")}


def historical_comparison(state_df: pd.DataFrame, start: int, end: int, **filters) -> pd.DataFrame:
    """Per-state change and compound annual growth rate between two years."""
    a = aggregate_population(state_df[state_df["year"] == start], by=("state",), **filters)
    b = aggregate_population(state_df[state_df["year"] == end], by=("state",), **filters)
    m = a.merge(b, on="state", suffixes=(f"_{start}", f"_{end}"))
    p0, p1 = m[f"population_{start}"], m[f"population_{end}"]
    m["change"] = p1 - p0
    m["change_pct"] = (p1 / p0 - 1) * 100
    years = max(end - start, 1)
    m["cagr_pct"] = ((p1 / p0) ** (1 / years) - 1) * 100
    return m.sort_values("cagr_pct", ascending=False).reset_index(drop=True)
