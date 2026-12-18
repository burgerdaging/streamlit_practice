"""Malaysia Population Analytics Dashboard.

Data: Department of Statistics Malaysia (OpenDOSM), CC BY 4.0.
Boundaries: geoBoundaries gbOpen MYS ADM1 (OpenStreetMap), ODbL 1.0.
Run:  streamlit run app.py
"""
from __future__ import annotations

import altair as alt
import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from utils.data_loader import DATASETS, DataLoadError, fetch_dataset
from utils.data_processing import (
    BOUNDARY_NOTES,
    CENSUS_YEARS,
    ETHNICITY_LABELS,
    SEX_LABELS,
    available_categories,
    clean_population,
    fmt_people,
    label_ethnicity,
    slice_population,
)
from utils.geo_processing import GEOBOUNDARIES_URL, REGION, STATE_ISO, load_state_geojson
from utils.population_metrics import (
    age_distribution,
    aggregate_population,
    broad_age_structure,
    ethnicity_distribution,
    historical_comparison,
    sex_ratio,
    state_ranking,
    yoy_growth,
)

st.set_page_config(
    page_title="Malaysia Population Dashboard",
    page_icon="🇲🇾",
    layout="wide",
    initial_sidebar_state="expanded",
)
alt.theme.enable("default")

ALL = "All Malaysia"
PALETTE = {"primary": "#0B5394", "accent": "#E69138", "male": "#3D85C6", "female": "#C27BA0", "muted": "#94A3B8"}
MAP_SCALE = ["#EFF6FC", "#C6DBEF", "#85BCDB", "#4292C6", "#1C6AA8", "#08306B"]

st.markdown(
    """
    <style>
      .block-container {padding-top: 1.6rem; padding-bottom: 2rem;}
      h1 {font-weight: 700; letter-spacing: -0.02em; margin-bottom: 0;}
      .subtitle {color: #64748B; margin-top: 0.1rem; margin-bottom: 1.2rem;}
      .kpi {background: #FFFFFF; border: 1px solid #E2E8F0; border-radius: 12px;
            padding: 14px 18px; box-shadow: 0 1px 2px rgba(15,23,42,.05); height: 100%;}
      .kpi .label {font-size: .78rem; text-transform: uppercase; letter-spacing: .06em; color: #64748B;}
      .kpi .value {font-size: 1.65rem; font-weight: 700; color: #0F172A; line-height: 1.25;}
      .kpi .sub {font-size: .82rem; color: #475569;}
      .pos {color: #15803D;} .neg {color: #B91C1C;}
      .section-note {font-size: .8rem; color: #64748B;}
    </style>
    """,
    unsafe_allow_html=True,
)


# ----------------------------------------------------------------------------
# Data
# ----------------------------------------------------------------------------
@st.cache_data(ttl=24 * 3600, show_spinner="Downloading population data from OpenDOSM…")
def load(name: str) -> tuple[pd.DataFrame, str]:
    raw, provenance = fetch_dataset(name)
    return clean_population(raw), provenance


@st.cache_data(show_spinner=False)
def load_geo() -> dict:
    return load_state_geojson()


try:
    national, nat_src = load("malaysia")
    states, state_src = load("state")
    geojson = load_geo()
except DataLoadError as exc:
    st.error(f"**Population data could not be loaded.** {exc}")
    st.info("Check your internet connection and reload. The dashboard does not substitute placeholder data.")
    st.stop()
except (FileNotFoundError, ValueError) as exc:
    st.error(f"**Map boundaries could not be loaded:** {exc}")
    st.stop()

unknown = set(states["state"]) - set(STATE_ISO)
if unknown:
    st.warning(f"States without map boundaries (excluded from map): {sorted(unknown)}")

YEARS = sorted(states["year"].unique())
STATE_NAMES = sorted(states["state"].unique())


# ----------------------------------------------------------------------------
# Sidebar
# ----------------------------------------------------------------------------
with st.sidebar:
    st.markdown("## 🇲🇾 Filters")
    year = st.select_slider("Year", options=YEARS, value=YEARS[-1])
    st.caption("📍 Census-based figure" if year in CENSUS_YEARS else "Intercensal mid-year estimate (DOSM)")

    state = st.selectbox("State / Federal Territory", [ALL] + STATE_NAMES, key="state_select",
                         help="The selected state is outlined on the map and drives KPIs and demographics.")
    sex = st.radio("Sex", list(SEX_LABELS), format_func=SEX_LABELS.get, horizontal=True)

    eth_opts = ["overall"] + available_categories(states, year, "ethnicity")
    ethnicity = st.selectbox("Ethnic group", eth_opts, format_func=lambda e: ETHNICITY_LABELS.get(e, e))
    if len(eth_opts) == 1:
        st.caption("No ethnic breakdown is published for 1970–1979.")

    age_opts = available_categories(states, year, "age")
    ages = st.multiselect("Age groups", age_opts, placeholder="All ages")

    st.divider()
    st.markdown("### Data sources")
    st.markdown(
        f"- [DOSM – Population: Malaysia]({DATASETS['malaysia']['catalogue']})\n"
        f"- [DOSM – Population: States]({DATASETS['state']['catalogue']})\n"
        f"- [geoBoundaries MYS ADM1]({GEOBOUNDARIES_URL})"
    )
    st.caption(
        "Population © Department of Statistics Malaysia, CC BY 4.0. Values published in thousands, "
        "shown here as persons (±50 rounding). Boundaries © OpenStreetMap contributors / geoBoundaries, ODbL."
    )

filters = dict(sex=sex, ethnicity=ethnicity, ages=ages or None)
scope_df = national if state == ALL else states[states["state"] == state]
scope_name = "Malaysia" if state == ALL else state


def filter_label() -> str:
    parts = []
    if sex != "both":
        parts.append(SEX_LABELS[sex])
    if ethnicity != "overall":
        parts.append(ETHNICITY_LABELS[ethnicity])
    if ages:
        parts.append(f"ages {', '.join(ages)}" if len(ages) <= 3 else f"{len(ages)} age groups")
    return " · ".join(parts) if parts else "Total population"


def valid_years(df: pd.DataFrame) -> list[int]:
    """Years in which every selected filter category exists (avoids partial sums)."""
    yrs = []
    for y, d in df.groupby("year"):
        if ethnicity != "overall" and ethnicity not in set(d["ethnicity"]):
            continue
        if ages and not set(ages) <= set(d["age"]):
            continue
        yrs.append(y)
    return yrs


# ----------------------------------------------------------------------------
# Header
# ----------------------------------------------------------------------------
st.markdown("# Malaysia Population Dashboard")
st.markdown(
    f"<div class='subtitle'>{scope_name} · {year} · {filter_label()} — "
    f"{'census-based figure' if year in CENSUS_YEARS else 'intercensal estimate'}, source: DOSM</div>",
    unsafe_allow_html=True,
)
if state in BOUNDARY_NOTES:
    st.caption(f"ℹ️ {state}: {BOUNDARY_NOTES[state]}")

# ----------------------------------------------------------------------------
# KPIs
# ----------------------------------------------------------------------------
yrs_ok = valid_years(scope_df)
series = aggregate_population(scope_df[scope_df["year"].isin(yrs_ok)], by=("year",), **filters)
series = yoy_growth(series)
cur = series[series["year"] == year]
ranking = state_ranking(states, year, **filters)

if cur.empty:
    st.warning(f"No data for {scope_name} in {year} with the selected filters "
               f"(e.g. W.P. Putrajaya is published from 2010, ethnic groups from 1980).")
    st.stop()

total = float(cur["population"].iloc[0])
yoy_pct = cur["yoy_pct"].iloc[0]
yoy_abs = cur["yoy_abs"].iloc[0]


def kpi(col, label: str, value: str, sub: str = "") -> None:
    col.markdown(f"<div class='kpi'><div class='label'>{label}</div><div class='value'>{value}</div>"
                 f"<div class='sub'>{sub}</div></div>", unsafe_allow_html=True)


k1, k2, k3, k4 = st.columns(4)
share_txt = ""
if state != ALL:
    row = ranking[ranking["state"] == state]
    if len(row):
        share_txt = f"#{int(row['rank'].iloc[0])} of {len(ranking)} · {row['share_pct'].iloc[0]:.1f}% of Malaysia"
else:
    share_txt = f"{total:,.0f} people"
kpi(k1, f"Population · {scope_name}", fmt_people(total), share_txt)

if pd.notna(yoy_pct):
    cls = "pos" if yoy_pct >= 0 else "neg"
    kpi(k2, f"Growth vs {year - 1}", f"<span class='{cls}'>{yoy_pct:+.2f}%</span>",
        f"{'+' if yoy_abs >= 0 else ''}{fmt_people(yoy_abs)} people"
        + (" · ⚠️ census re-basing year" if year in CENSUS_YEARS else ""))
else:
    kpi(k2, "Year-over-year growth", "n/a", "No comparable previous year")

if len(ranking):
    top, bottom = ranking.iloc[0], ranking.iloc[-1]
    kpi(k3, "Most populated state", top["state"], f"{fmt_people(top['population'])} · {top['share_pct']:.1f}% share")
    kpi(k4, "Least populated state", bottom["state"], f"{fmt_people(bottom['population'])} · {bottom['share_pct']:.2f}% share")

st.write("")

# ----------------------------------------------------------------------------
# Tabs
# ----------------------------------------------------------------------------
tab_overview, tab_demo, tab_compare, tab_data, tab_about = st.tabs(
    ["🗺️ Map & trends", "👥 Demographics", "📈 State comparison", "🗂️ Data explorer", "ℹ️ About the data"]
)

# --- Map & ranking -----------------------------------------------------------
with tab_overview:
    with st.container():
        st.subheader(f"Population by state, {year}")
        log_scale = st.toggle("Logarithmic colour scale", value=True,
                              help="Selangor is ~70× larger than Labuan; a log scale keeps smaller states distinguishable.")
        mdf = ranking.copy()
        mdf["region"] = mdf["state"].map(REGION)
        mdf["pop_label"] = mdf["population"].map(lambda v: f"{v:,.0f}")
        color_col = "population"
        if log_scale:
            mdf["log_pop"] = np.log10(mdf["population"].clip(lower=1))
            color_col = "log_pop"
        fig = px.choropleth(
            mdf, geojson=geojson, locations="state", featureidkey="properties.state",
            color=color_col, color_continuous_scale=MAP_SCALE,
            custom_data=["pop_label", "share_pct", "rank", "region"],
        )
        fig.update_traces(
            hovertemplate="<b>%{location}</b><br>%{customdata[3]}<br>Population: %{customdata[0]}"
                          "<br>Share: %{customdata[1]:.2f}%<br>Rank: #%{customdata[2]}<extra></extra>",
            marker_line_color="white", marker_line_width=0.6,
        )
        if log_scale:
            lo, hi = mdf["log_pop"].min(), mdf["log_pop"].max()
            ticks = [v for v in [1e4, 3e4, 1e5, 3e5, 1e6, 3e6, 1e7] if lo - 0.05 <= np.log10(v) <= hi + 0.05]
            fig.update_coloraxes(colorbar=dict(title="Population", orientation="h", x=0.5, xanchor="center", y=-0.02, yanchor="top", len=0.45, thickness=12, title_side="top", tickvals=np.log10(ticks),
                                               ticktext=[fmt_people(t) for t in ticks]))
        else:
            fig.update_coloraxes(colorbar=dict(title="Population", orientation="h", x=0.5, xanchor="center", y=-0.02, yanchor="top", len=0.45, thickness=12, title_side="top"))
        if state != ALL and state in set(mdf["state"]):
            fig.add_trace(go.Choropleth(
                geojson=geojson, locations=[state], featureidkey="properties.state", z=[1],
                colorscale=[[0, "rgba(0,0,0,0)"], [1, "rgba(0,0,0,0)"]], showscale=False,
                marker_line_color=PALETTE["accent"], marker_line_width=3, hoverinfo="skip",
            ))
        fig.update_geos(visible=False, projection_type="mercator",
                        lonaxis_range=[99.4, 119.5], lataxis_range=[0.6, 7.6], center=dict(lon=109.45, lat=4.1))
        fig.update_layout(height=470, margin=dict(l=0, r=0, t=0, b=40), dragmode=False,
                          paper_bgcolor="rgba(0,0,0,0)", geo_bgcolor="rgba(0,0,0,0)")
        st.plotly_chart(fig, width="stretch", key="map_chart", config={"displayModeBar": False})
        st.caption("Hover a state for details; pick one in the sidebar to outline it and explore its demographics. Peninsular Malaysia (left) and Sabah, Sarawak & Labuan on Borneo (right).")
    c_rank, c_trend = st.columns([2, 3], gap="large")
    with c_rank:
        st.subheader("State ranking")
        rdf = ranking.sort_values("population")
        colors = [PALETTE["accent"] if s == state else PALETTE["primary"] for s in rdf["state"]]
        bar = go.Figure(go.Bar(
            x=rdf["population"], y=rdf["state"], orientation="h", marker_color=colors,
            text=[f"{fmt_people(p)} · {s:.1f}%" for p, s in zip(rdf["population"], rdf["share_pct"])],
            textposition="outside", cliponaxis=False,
            hovertemplate="<b>%{y}</b><br>%{x:,.0f} people<extra></extra>",
        ))
        bar.update_layout(height=520, margin=dict(l=0, r=95, t=10, b=0), xaxis_title=None, yaxis_title=None,
                          xaxis=dict(showgrid=True, gridcolor="#EEF2F7"), plot_bgcolor="rgba(0,0,0,0)")
        st.plotly_chart(bar, width="stretch", config={"displayModeBar": False})

    with c_trend:
        st.subheader(f"Population trend · {scope_name}")
        trend = series.copy()
        trend["type"] = np.where(trend["year"].isin(CENSUS_YEARS), "Census", "Estimate")
        trend["yoy_label"] = trend["yoy_pct"].map(lambda v: "n/a" if pd.isna(v) else f"{v:+.2f}%")
        base = alt.Chart(trend).encode(
            x=alt.X("year:Q", title=None, axis=alt.Axis(format="d")),
            y=alt.Y("population:Q", title="Population", axis=alt.Axis(format="~s")),
        )
        tooltip = [alt.Tooltip("year:Q", title="Year", format="d"),
                   alt.Tooltip("population:Q", title="Population", format=",.0f"),
                   alt.Tooltip("yoy_label:N", title="YoY growth"), alt.Tooltip("type:N", title="Source")]
        line = base.mark_line(color=PALETTE["primary"], strokeWidth=2.5)
        pts = base.mark_point(size=70, filled=True).encode(
            color=alt.Color("type:N", scale=alt.Scale(domain=["Census", "Estimate"],
                                                        range=[PALETTE["accent"], PALETTE["primary"]]),
                            legend=alt.Legend(title=None, orient="top-left")),
            size=alt.condition(alt.datum.type == "Census", alt.value(90), alt.value(18)),
            tooltip=tooltip,
        )
        rule = alt.Chart(pd.DataFrame({"year": [year]})).mark_rule(strokeDash=[4, 4], color=PALETTE["muted"]).encode(x="year:Q")
        st.altair_chart((line + pts + rule).properties(height=440), width="stretch")
        note = "Orange points are census years (1970, 1980, 1991, 2000, 2010, 2020); others are DOSM intercensal estimates."
        if len(yrs_ok) < len(YEARS):
            note += f" Selected filters are available for {min(yrs_ok)}–{max(yrs_ok)} only."
        st.caption(note)

# --- Demographics ------------------------------------------------------------
with tab_demo:
    st.markdown(f"**{scope_name}, {year}** — each chart applies all sidebar filters except its own dimension.")
    d1, d2 = st.columns([3, 2], gap="large")
    with d1:
        st.subheader("Age–sex pyramid")
        ad = age_distribution(scope_df, year, ethnicity=ethnicity)
        if ad.empty:
            st.info("No age breakdown for this selection.")
        else:
            order = ad.drop_duplicates("age").sort_values("order")["age"].tolist()
            male = ad[ad["sex"] == "male"].set_index("age").reindex(order)
            female = ad[ad["sex"] == "female"].set_index("age").reindex(order)
            pyr = go.Figure()
            pyr.add_bar(y=order, x=-male["population"], name="Male", orientation="h", marker_color=PALETTE["male"],
                        customdata=male["population"], hovertemplate="Male %{y}: %{customdata:,.0f}<extra></extra>")
            pyr.add_bar(y=order, x=female["population"], name="Female", orientation="h", marker_color=PALETTE["female"],
                        customdata=female["population"], hovertemplate="Female %{y}: %{customdata:,.0f}<extra></extra>")
            mx = float(np.nanmax(ad["population"])) * 1.1
            ticks = np.linspace(-mx, mx, 7)
            pyr.update_layout(barmode="relative", bargap=0.08, height=470, margin=dict(l=0, r=0, t=10, b=0),
                              xaxis=dict(tickvals=ticks, ticktext=[fmt_people(abs(t)) for t in ticks], title=None),
                              legend=dict(orientation="h", y=1.05), plot_bgcolor="rgba(0,0,0,0)")
            st.plotly_chart(pyr, width="stretch", config={"displayModeBar": False})
    with d2:
        st.subheader("Population by sex")
        ratio = sex_ratio(scope_df, year, ethnicity=ethnicity, ages=ages or None)
        sx = pd.DataFrame({"sex": ["Male", "Female"], "population": [
            slice_population(scope_df[scope_df["year"] == year], s, ethnicity, ages or None)["population"].sum()
            for s in ("male", "female")]})
        donut = px.pie(sx, names="sex", values="population", hole=0.6, color="sex",
                       color_discrete_map={"Male": PALETTE["male"], "Female": PALETTE["female"]})
        donut.update_traces(textinfo="percent+label", hovertemplate="%{label}: %{value:,.0f}<extra></extra>")
        donut.update_layout(height=250, margin=dict(l=0, r=0, t=0, b=0), showlegend=False,
                            annotations=[dict(text=f"<b>{ratio:.1f}</b><br>males per<br>100 females",
                                              showarrow=False, font_size=13)])
        st.plotly_chart(donut, width="stretch", config={"displayModeBar": False})

        st.subheader("Broad age structure")
        bas = broad_age_structure(scope_df, year, sex=sex, ethnicity=ethnicity)
        b1, b2, b3 = st.columns(3)
        b1.metric("Children 0–14", f"{bas['0-14']:.1f}%")
        b2.metric("Working 15–64", f"{bas['15-64']:.1f}%")
        b3.metric("Elderly 65+", f"{bas['65+']:.1f}%")
        dep = (bas["0-14"] + bas["65+"]) / bas["15-64"] * 100 if bas["15-64"] else float("nan")
        st.caption(f"Dependency ratio: {dep:.1f} dependants per 100 working-age people.")

    st.subheader("Population by ethnic group")
    ed = ethnicity_distribution(scope_df, year, sex=sex, ages=ages or None)
    if ed.empty:
        st.info("DOSM publishes no ethnic breakdown before 1980.")
    else:
        ed["group"] = label_ethnicity(ed["ethnicity"])
        ed = ed.sort_values("population")
        eb = go.Figure(go.Bar(
            x=ed["population"], y=ed["group"], orientation="h",
            marker_color=[PALETTE["accent"] if e == ethnicity else PALETTE["primary"] for e in ed["ethnicity"]],
            text=[f"{fmt_people(p)} · {s:.1f}%" for p, s in zip(ed["population"], ed["share_pct"])],
            textposition="outside", cliponaxis=False, hovertemplate="%{y}: %{x:,.0f}<extra></extra>",
        ))
        eb.update_layout(height=320, margin=dict(l=0, r=70, t=10, b=0), plot_bgcolor="rgba(0,0,0,0)",
                         xaxis=dict(showgrid=True, gridcolor="#EEF2F7"))
        st.plotly_chart(eb, width="stretch", config={"displayModeBar": False})
        st.caption("Non-citizens are a residency category, not an ethnic group. From 1991 DOSM splits Bumiputera "
                   "into Malay / Other Bumiputera and 'Other' into citizens / non-citizens.")

    if state != ALL and year >= 2020:
        with st.expander(f"District breakdown · {state} (district data available 2020 onwards)"):
            try:
                dist, _ = load("district")
                dd = aggregate_population(dist[(dist["state"] == state) & (dist["year"] == year)],
                                          by=("district",), **filters).sort_values("population")
                if dd.empty:
                    st.info("No district data for this selection.")
                else:
                    dfig = px.bar(dd, x="population", y="district", orientation="h",
                                  color_discrete_sequence=[PALETTE["primary"]])
                    dfig.update_layout(height=max(250, 24 * len(dd)), margin=dict(l=0, r=0, t=10, b=0),
                                       xaxis_title=None, yaxis_title=None, plot_bgcolor="rgba(0,0,0,0)")
                    st.plotly_chart(dfig, width="stretch", config={"displayModeBar": False})
            except DataLoadError as exc:
                st.error(f"District data could not be loaded: {exc}")

# --- State comparison --------------------------------------------------------
with tab_compare:
    default = [s for s in ([state] if state != ALL else []) + ["Selangor", "Johor", "Sabah"] if s in STATE_NAMES]
    picked = st.multiselect("States to compare", STATE_NAMES, default=list(dict.fromkeys(default))[:4])
    cc1, cc2 = st.columns([1, 2])
    mode = cc1.radio("Measure", ["Population", "Indexed (start year = 100)"], horizontal=False)
    comp_years = [y for y in YEARS if y <= year]
    if len(comp_years) > 1:
        default_start = 1991 if 1991 < year else comp_years[0]
        start = cc2.select_slider("Start year", options=comp_years, value=default_start)
    else:
        start = year
        cc2.caption("Select a later year in the sidebar to compare over time.")
    if picked:
        sd = states[states["state"].isin(picked)]
        yrs = [y for y in valid_years(sd) if start <= y <= year]
        cs = aggregate_population(sd[sd["year"].isin(yrs)], by=("state", "year"), **filters)
        ycol, ytitle, fmt = "population", "Population", "~s"
        if mode.startswith("Indexed") and not cs.empty:
            first = cs.sort_values("year").groupby("state")["population"].transform("first")
            cs["index"] = cs["population"] / first * 100
            ycol, ytitle, fmt = "index", "Index (start = 100)", ".0f"
        chart = alt.Chart(cs).mark_line(point=alt.OverlayMarkDef(size=20), strokeWidth=2.2).encode(
            x=alt.X("year:Q", axis=alt.Axis(format="d"), title=None),
            y=alt.Y(f"{ycol}:Q", title=ytitle, axis=alt.Axis(format=fmt), scale=alt.Scale(zero=False)),
            color=alt.Color("state:N", title=None, legend=alt.Legend(orient="top")),
            tooltip=["state:N", alt.Tooltip("year:Q", format="d"), alt.Tooltip("population:Q", format=",.0f")],
        ).properties(height=360)
        st.altair_chart(chart, width="stretch")
        flagged = [s for s in picked if s in BOUNDARY_NOTES or s in ("Selangor", "Sabah")]
        if flagged and start < 2010:
            st.caption("⚠️ Boundary changes: KL was part of Selangor before 1980, Putrajaya before 2010; "
                       "Labuan was part of Sabah before 1991. Jumps in those years reflect reclassification, not growth.")
    else:
        st.info("Select at least one state.")

    st.subheader(f"Growth league table, {start}–{year}")
    hc = historical_comparison(states, start, year, **filters) if start < year else pd.DataFrame()
    if start < year and hc.empty:
        st.info("The selected filters are not available in the start year; choose a later start year.")
    elif start < year:
        hc = hc.rename(columns={f"population_{start}": f"Pop. {start}", f"population_{year}": f"Pop. {year}",
                                "change": "Change", "change_pct": "Change %", "cagr_pct": "CAGR %", "state": "State"})
        st.dataframe(
            hc, hide_index=True, width="stretch",
            column_config={
                f"Pop. {start}": st.column_config.NumberColumn(format="localized"),
                f"Pop. {year}": st.column_config.NumberColumn(format="localized"),
                "Change": st.column_config.NumberColumn(format="localized"),
                "Change %": st.column_config.NumberColumn(format="%.1f%%"),
                "CAGR %": st.column_config.ProgressColumn(format="%.2f%%", min_value=float(min(0, hc["CAGR %"].min())),
                                                          max_value=float(hc["CAGR %"].max())),
            },
        )
        st.caption("CAGR = compound annual growth rate. Census years (e.g. 2020) re-base DOSM estimates, so single-year changes around them can be large. States absent in the start year (e.g. Putrajaya before 2010) are omitted.")
    else:
        st.info("Choose a start year earlier than the selected year.")

# --- Data explorer -----------------------------------------------------------
with tab_data:
    st.markdown("Filtered OpenDOSM records (detailed categories only, no aggregate rows double-counted).")
    e1, e2, e3 = st.columns(3)
    yr_range = e1.select_slider("Year range", options=YEARS, value=(max(YEARS[0], year - 5), year))
    ex_states = e2.multiselect("States", STATE_NAMES, default=[state] if state != ALL else [], placeholder="All states")
    level = e3.radio("Breakdown", ["Totals", "By ethnicity", "By age"], horizontal=True)
    ex = states[states["year"].between(*yr_range)]
    if ex_states:
        ex = ex[ex["state"].isin(ex_states)]
    ex = ex[ex["sex"] == sex]
    if level == "Totals":
        ex = slice_population(ex, sex, ethnicity, ages or None)
        ex = ex.groupby(["state", "year", "sex", "ethnicity", "is_census"], as_index=False)["population"].sum()
    elif level == "By ethnicity":
        ex = ex[(ex["age"] == "overall") & (ex["ethnicity"] != "overall")]
    else:
        ex = ex[(ex["ethnicity"] == ethnicity) & (ex["age"] != "overall")]
        if ages:
            ex = ex[ex["age"].isin(ages)]
    ex = ex.drop(columns=[c for c in ("population_k",) if c in ex.columns]).sort_values(["year", "state"])
    if "ethnicity" in ex:
        ex["ethnicity"] = label_ethnicity(ex["ethnicity"])
    ex = ex.rename(columns={"is_census": "census_year"})
    st.dataframe(ex, hide_index=True, width="stretch", height=420,
                 column_config={"population": st.column_config.NumberColumn("population (persons)", format="localized"),
                                "year": st.column_config.NumberColumn(format="%d")})
    st.caption(f"{len(ex):,} rows")
    st.download_button("⬇️ Download CSV", ex.to_csv(index=False).encode("utf-8"),
                       file_name=f"malaysia_population_{yr_range[0]}_{yr_range[1]}.csv", mime="text/csv")

# --- About -------------------------------------------------------------------
with tab_about:
    st.markdown(f"""
**Population data** — Department of Statistics Malaysia (DOSM), OpenDOSM data catalogue, CC BY 4.0.
- National: `{DATASETS['malaysia']['url']}` ({nat_src})
- States: `{DATASETS['state']['url']}` ({state_src})
- Districts (2020+, loaded on demand): `{DATASETS['district']['url']}`

**Methodology notes (from DOSM)**
- 1970, 1980, 1991, 2000, 2010 and 2020 are adjusted census figures; all other years are intercensal mid-year estimates (cohort-component method).
- Values are published in thousands, rounded to 0.1; breakdowns may differ from totals by rounding. Totals here always use DOSM's own aggregate rows.
- Granularity changes over time: no ethnic breakdown for 1970–1979 (oldest age band 70+); 1980–1990 has Bumiputera / Chinese / Indian / Other (oldest band 80+); from 1991 Malay, Other Bumiputera, Other citizens, Non-citizens and 85+.
- W.P. Kuala Lumpur is published from 1980 (previously in Selangor), W.P. Labuan from 1991 (previously Sabah) and W.P. Putrajaya from 2010 (previously Selangor).

**Boundaries** — geoBoundaries gbOpen MYS ADM1 (simplified), derived from OpenStreetMap, ODbL 1.0. Joined to DOSM names via ISO 3166-2 codes (e.g. *Penang* → *Pulau Pinang*, *Malacca* → *Melaka*).
""")
