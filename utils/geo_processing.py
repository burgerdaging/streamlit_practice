"""Geographical helpers: Malaysian state boundaries and name matching.

Boundaries come from geoBoundaries (gbOpen, MYS ADM1, simplified), licensed
ODbL 1.0 and derived from OpenStreetMap. State names differ between
geoBoundaries and DOSM (e.g. "Penang" vs "Pulau Pinang"), so features are
joined on the ISO 3166-2 code, which is stable in both worlds.
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW_GEOJSON = ROOT / "assets" / "malaysia_states_raw.geojson"
GEOJSON_PATH = ROOT / "assets" / "malaysia_states.geojson"

GEOBOUNDARIES_URL = "https://www.geoboundaries.org/api/current/gbOpen/MYS/ADM1/"

# DOSM state name -> ISO 3166-2:MY code
STATE_ISO: dict[str, str] = {
    "Johor": "MY-01",
    "Kedah": "MY-02",
    "Kelantan": "MY-03",
    "Melaka": "MY-04",
    "Negeri Sembilan": "MY-05",
    "Pahang": "MY-06",
    "Pulau Pinang": "MY-07",
    "Perak": "MY-08",
    "Perlis": "MY-09",
    "Selangor": "MY-10",
    "Terengganu": "MY-11",
    "Sabah": "MY-12",
    "Sarawak": "MY-13",
    "W.P. Kuala Lumpur": "MY-14",
    "W.P. Labuan": "MY-15",
    "W.P. Putrajaya": "MY-16",
}
ISO_STATE = {v: k for k, v in STATE_ISO.items()}

REGION: dict[str, str] = {s: "Peninsular Malaysia" for s in STATE_ISO}
REGION.update({"Sabah": "East Malaysia", "Sarawak": "East Malaysia", "W.P. Labuan": "East Malaysia"})


def _round_coords(obj, ndigits: int = 4):
    if isinstance(obj, list):
        if obj and isinstance(obj[0], (int, float)):
            return [round(c, ndigits) for c in obj]
        return [_round_coords(o, ndigits) for o in obj]
    return obj


def _signed_area(ring: list) -> float:
    return sum(x1 * y2 - x2 * y1 for (x1, y1), (x2, y2) in zip(ring, ring[1:])) / 2


def _rewind_polygon(rings: list) -> list:
    """Plotly/d3-geo expects exterior rings clockwise and holes counter-clockwise
    (the opposite of RFC 7946). Counter-clockwise exteriors render as
    'whole globe minus the shape', i.e. an empty-looking map."""
    out = []
    for i, ring in enumerate(rings):
        clockwise = _signed_area(ring) < 0
        want_clockwise = i == 0
        out.append(ring if clockwise == want_clockwise else ring[::-1])
    return out


def rewind_for_plotly(geometry: dict) -> dict:
    if geometry["type"] == "Polygon":
        geometry["coordinates"] = _rewind_polygon(geometry["coordinates"])
    elif geometry["type"] == "MultiPolygon":
        geometry["coordinates"] = [_rewind_polygon(p) for p in geometry["coordinates"]]
    return geometry


def build_state_geojson(src: Path = RAW_GEOJSON, dst: Path = GEOJSON_PATH) -> dict:
    """Attach DOSM state names to geoBoundaries features (one-off preprocessing)."""
    gj = json.loads(src.read_text(encoding="utf-8"))
    for feat in gj["features"]:
        iso = feat["properties"]["shapeISO"]
        if iso not in ISO_STATE:
            raise ValueError(f"Unmatched GeoJSON feature: {feat['properties']}")
        feat["properties"] = {
            "state": ISO_STATE[iso],
            "iso": iso,
            "shapeName": feat["properties"]["shapeName"],
        }
        feat["geometry"]["coordinates"] = _round_coords(feat["geometry"]["coordinates"])
        rewind_for_plotly(feat["geometry"])
    dst.write_text(json.dumps(gj, separators=(",", ":")), encoding="utf-8")
    return gj


def load_state_geojson(path: Path = GEOJSON_PATH) -> dict:
    gj = json.loads(Path(path).read_text(encoding="utf-8"))
    validate_geojson(gj)
    for feat in gj["features"]:  # idempotent safety net
        rewind_for_plotly(feat["geometry"])
    return gj


def validate_geojson(gj: dict) -> None:
    names = {f["properties"]["state"] for f in gj["features"]}
    missing = set(STATE_ISO) - names
    if missing:
        raise ValueError(f"GeoJSON is missing states: {sorted(missing)}")


if __name__ == "__main__":
    out = build_state_geojson()
    print(f"Wrote {GEOJSON_PATH} with {len(out['features'])} features")
