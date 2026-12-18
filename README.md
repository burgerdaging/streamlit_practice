# 🇲🇾 Malaysia Population Analytics Dashboard

An interactive Streamlit dashboard of Malaysia's population from 1970 to 2026, by state, sex, age group and ethnic group. It uses official open data from the Department of Statistics Malaysia (DOSM). Its development approach follows a US population dashboard tutorial (Streamlit + Pandas + Altair + Plotly), adapted to Malaysian data, geography and demographic categories.

## Features

- **Sidebar filters:** year (1970–2026), state or federal territory, sex, ethnic group, and age groups (multi-select). Ethnicity and age options change with the year, because DOSM's categories changed over time.
- **KPI cards:** population for the selected scope, year-over-year growth, and the most and least populated states (with national share). All of them respond to the filters.
- **Interactive choropleth map** of all 13 states and 3 federal territories, covering Peninsular Malaysia, Sabah and Sarawak:
  - Hover shows the state's population, share and rank.
  - Selecting a state in the sidebar outlines it on the map.
  - The colour scale can be linear or logarithmic.
  - The selected state is outlined.
- **State ranking** bar chart with population share.
- **Historical trend** (Altair) that tells census years apart from intercensal estimates.
- **Demographics:**
  - Age–sex pyramid.
  - Sex split with the sex ratio (males per 100 females).
  - Broad age structure and dependency ratio.
  - Population by ethnic group.
  - District breakdown for 2020 onwards (loaded on demand).
- **State comparison:** multi-state trend lines (absolute or indexed to 100) and a growth league table (change and CAGR).
- **Data explorer:** filtered table you can sort, plus CSV download.

## Data sources

| Data | Source | Coverage | Licence |
|---|---|---|---|
| National population | [OpenDOSM `population_malaysia`](https://open.dosm.gov.my/data-catalogue/population_malaysia) | 1970–2026 | CC BY 4.0 |
| State population (primary) | [OpenDOSM `population_state`](https://open.dosm.gov.my/data-catalogue/population_state) | 1970–2026, 16 states/FTs | CC BY 4.0 |
| District population | [OpenDOSM `population_district`](https://open.dosm.gov.my/data-catalogue/population_district) | 2020–2026, 166 districts | CC BY 4.0 |
| State boundaries | [geoBoundaries gbOpen MYS ADM1](https://www.geoboundaries.org/) (simplified) | 16 ADM1 units | ODbL 1.0 (OpenStreetMap) |

The CSVs are downloaded from `storage.dosm.gov.my` when the app runs and cached for 24 h with `st.cache_data`. A local copy is saved to `data/raw/`. If DOSM is unreachable, the app uses that last downloaded official file and says so. It never substitutes synthetic data.

### Data handling notes

- **Units:** DOSM publishes values in thousands. The app multiplies them by 1,000 to show persons, so figures are accurate to about ±50 people.
- **No double counting:** the tables are a full cube in which `both` and `overall` rows are pre-computed aggregates. Every query picks exactly one level per dimension: either the aggregate row or a set of detailed categories that don't overlap. Totals always come from DOSM's own aggregate rows.
- **Census vs estimate:** 1970, 1980, 1991, 2000, 2010 and 2020 are census-based. All other years are intercensal mid-year estimates. Both the UI and the trend chart mark which is which.
- **Category changes over time:**
  - 1970–79: no ethnic breakdown, and the oldest age band is 70+.
  - 1980–90: ethnic groups are Bumiputera, Chinese, Indian and Other, and the oldest band is 80+.
  - 1991 onward: the full breakdown, with 85+ as the oldest band.
  
  Trend charts only use years in which every selected category exists, so they never show partial sums.
- **Boundary changes:** Kuala Lumpur was counted under Selangor before 1980, Labuan under Sabah before 1991, and Putrajaya under Selangor before 2010.
- **Map name matching:** the app joins states on ISO 3166-2 codes (`MY-01`…`MY-16`), because geoBoundaries names differ from DOSM's (Penang → Pulau Pinang, Malacca → Melaka, Kuala Lumpur → W.P. Kuala Lumpur, and so on).

## Project structure

```
streamlit_practice/
├── app.py                       # Streamlit dashboard
├── requirements.txt
├── README.md
├── .streamlit/config.toml       # theme
├── assets/malaysia_states.geojson   # geoBoundaries ADM1 with DOSM names + ISO codes
├── data/raw/                    # downloaded OpenDOSM CSVs (git-ignored)
├── data/processed/
└── utils/
    ├── data_loader.py           # download, cache, validate, offline fallback
    ├── data_processing.py       # cleaning, units, labels, no-double-count slicing
    ├── population_metrics.py    # aggregation, YoY, ranking, share, sex ratio, age/ethnicity, CAGR
    └── geo_processing.py        # ISO-code name matching, GeoJSON build/validation
```

## Run locally

```bash
python -m venv .venv
.venv\Scripts\activate        # Windows  (macOS/Linux: source .venv/bin/activate)
pip install -r requirements.txt
streamlit run app.py
```

The first run downloads about 40 MB of CSVs from DOSM (the district file is fetched only when you open the district breakdown).

To rebuild the GeoJSON, download the geoBoundaries `MYS ADM1` simplified GeoJSON to `assets/malaysia_states_raw.geojson`, then run `python -m utils.geo_processing`.

## Attribution

Population data © Department of Statistics Malaysia (DOSM), OpenDOSM, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Boundaries © OpenStreetMap contributors via geoBoundaries (Runfola et al., 2020), [ODbL](https://opendatacommons.org/licenses/odbl/).
