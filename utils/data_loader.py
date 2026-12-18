"""Download and cache OpenDOSM population datasets.

Data: Department of Statistics Malaysia (DOSM), OpenDOSM data catalogue,
licensed CC BY 4.0. Values are published in thousands of people.
"""
from __future__ import annotations

import io
from pathlib import Path

import pandas as pd
import requests

ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = ROOT / "data" / "raw"

BASE_URL = "https://storage.dosm.gov.my/population"
DATASETS = {
    "malaysia": {
        "url": f"{BASE_URL}/population_malaysia.csv",
        "catalogue": "https://open.dosm.gov.my/data-catalogue/population_malaysia",
        "columns": ["date", "sex", "age", "ethnicity", "population"],
    },
    "state": {
        "url": f"{BASE_URL}/population_state.csv",
        "catalogue": "https://open.dosm.gov.my/data-catalogue/population_state",
        "columns": ["state", "date", "sex", "age", "ethnicity", "population"],
    },
    "district": {
        "url": f"{BASE_URL}/population_district.csv",
        "catalogue": "https://open.dosm.gov.my/data-catalogue/population_district",
        "columns": ["state", "district", "date", "sex", "age", "ethnicity", "population"],
    },
}


class DataLoadError(RuntimeError):
    """Raised when a dataset cannot be downloaded or fails validation."""


def _validate(df: pd.DataFrame, name: str) -> pd.DataFrame:
    expected = DATASETS[name]["columns"]
    missing = [c for c in expected if c not in df.columns]
    if missing:
        raise DataLoadError(f"Dataset '{name}' is missing columns: {missing}")
    if df.empty:
        raise DataLoadError(f"Dataset '{name}' is empty")
    df = df[expected].copy()
    df["population"] = pd.to_numeric(df["population"], errors="coerce")
    return df


def fetch_dataset(name: str, timeout: int = 60) -> tuple[pd.DataFrame, str]:
    """Return (dataframe, provenance). Tries the live DOSM URL first and keeps a
    local copy; if the network fails, falls back to the last downloaded copy of
    the same official file. Never substitutes synthetic data."""
    if name not in DATASETS:
        raise KeyError(name)
    url = DATASETS[name]["url"]
    local = RAW_DIR / Path(url).name
    try:
        resp = requests.get(url, timeout=timeout)
        resp.raise_for_status()
        df = _validate(pd.read_csv(io.BytesIO(resp.content)), name)
        RAW_DIR.mkdir(parents=True, exist_ok=True)
        local.write_bytes(resp.content)
        return df, f"live download from {url}"
    except (requests.RequestException, pd.errors.ParserError, DataLoadError) as exc:
        if local.exists():
            df = _validate(pd.read_csv(local), name)
            return df, f"local copy of {url} (live download failed: {type(exc).__name__})"
        raise DataLoadError(
            f"Could not download {url} and no local copy exists. Error: {exc}"
        ) from exc
