import json
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

# 1. Page Configuration
#Sets the page title, icon, and layout for the Streamlit app.
st.set_page_config(
    page_title="SolarPulse AU | Home Solar & Savings",
    page_icon="☀️",
    layout="wide",
)

# 2. Modern Light Theme Styling
st.markdown(
    """
    <style>
    div[data-testid="stHorizontalBlock"] > div[data-testid="column"] {
        display: flex;
        flex-direction: column;
    }
    div[data-testid="stHorizontalBlock"] > div[data-testid="column"] > div,
    div[data-testid="stHorizontalBlock"] > div[data-testid="column"] > div > div[data-testid="stMarkdownContainer"] {
        height: 100%;
        display: flex;
        flex-direction: column;
    }
    .kpi-card {
    background: #ffffff;
    border: 1px solid #e2e8f0;
    border-radius: 14px;
    padding: 16px 18px;
    box-shadow: 0 4px 12px rgba(15, 23, 42, 0.05);
    height: 100%;
    min-height: 184px;
    min-width: 0;
    overflow: hidden;
    box-sizing: border-box;
    display: flex;
    flex-direction: column;
    justify-content: space-between;
}
    .kpi-top {
    display: flex;
    justify-content: space-between;
    align-items: stretch;
    gap: 8px;
    min-height: 54px;
    margin-bottom: 8px;
}
.kpi-title {
    font-size: 0.78rem;
    font-weight: 700;
    color: #475569;
    text-transform: uppercase;
    letter-spacing: 0.03em;
    line-height: 1.25;
    overflow-wrap: anywhere;
}
.kpi-icon {
    font-size: 1rem;
    padding: 4px 8px;
    border-radius: 8px;
    flex-shrink: 0;
}
.kpi-value {
    font-size: clamp(1.1rem, 1.35vw, 1.65rem);
    font-weight: 800;
    color: #0f172a;
    line-height: 1.15;
    white-space: nowrap;
    margin-bottom: 10px;
}
.kpi-pill {
    align-self: flex-start;
    max-width: 100%;
    font-size: 0.76rem;
    font-weight: 700;
    padding: 4px 9px;
    border-radius: 12px;
    line-height: 1.25;
    white-space: normal;
    overflow-wrap: anywhere;
}

    </style>
    """,
    unsafe_allow_html=True,
)

BASE_DIR = Path(__file__).resolve().parent
CONFIG_PATH = BASE_DIR / "config" / "regions.json"
CLEAN_DIR = BASE_DIR / "CleanData"
PANEL_CSV_PATH = CLEAN_DIR / "regions_clean.csv"


# 3. Config & CSV Data Loaders (CSV-only)
@st.cache_data
def load_regions_config() -> dict:
    fallback = {
        "viewbank": {
            "region_id": "viewbank",
            "region_name": "Viewbank",
            "station_id": "086068",
            "default_capacity_kw": 6.6,
        }
    }
    if not CONFIG_PATH.exists():
        return fallback
    raw = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    regions = raw.get("regions", raw)
    if not isinstance(regions, dict):
        return fallback
    enabled = {
        rid: cfg
        for rid, cfg in regions.items()
        if isinstance(cfg, dict) and cfg.get("enabled", True)
    }
    return enabled or fallback


@st.cache_data
def load_data() -> pd.DataFrame:
    if PANEL_CSV_PATH.exists():
        df = pd.read_csv(PANEL_CSV_PATH, parse_dates=["Date"])
    else:
        region_files = [
            p
            for p in sorted(CLEAN_DIR.glob("*_clean.csv"))
            if p.name != "regions_clean.csv"
        ]
        if not region_files:
            raise FileNotFoundError(
                f"No cleaned CSV found in {CLEAN_DIR}. Run DataIngestion.ipynb first."
            )
        frames = []
        for csv_path in region_files:
            part = pd.read_csv(csv_path, parse_dates=["Date"])
            if "region_id" not in part.columns:
                part["region_id"] = csv_path.stem.replace("_clean", "")
            frames.append(part)
        df = pd.concat(frames, ignore_index=True)

    if "region_id" not in df.columns:
        df["region_id"] = "viewbank"

    df = df.sort_values(["region_id", "Date"]).reset_index(drop=True)
    df["year"] = df["Date"].dt.year
    df["quarter"] = "Q" + df["Date"].dt.quarter.astype(str)
    df["month_num"] = df["Date"].dt.month
    df["month_name"] = df["Date"].dt.strftime("%b")
    df["day_of_week"] = df["Date"].dt.day_name()
    df["sky_condition"] = df["is_rainy_day"].map({0: "Sunny / Dry", 1: "Rainy"})
    return df


regions_cfg = load_regions_config()
df = load_data()

# 4. Sidebar Controls
st.sidebar.header("1. Region & Home Setup")

available_regions = [
    rid for rid in regions_cfg.keys() if rid in set(df["region_id"].unique())
]
if not available_regions:
    available_regions = sorted(df["region_id"].unique().tolist())

selected_region = st.sidebar.selectbox(
    "Region",
    options=available_regions,
    format_func=lambda rid: regions_cfg.get(rid, {}).get("region_name", rid),
)
region_meta = regions_cfg.get(selected_region, {})
region_display_name = region_meta.get("region_name", selected_region)

capacity_options = [3.3, 5.0, 6.6, 8.0, 10.0, 13.2]
default_kw = float(region_meta.get("default_capacity_kw", 6.6))
if default_kw not in capacity_options:
    default_kw = 6.6

system_kw = st.sidebar.select_slider(
    "Rooftop Solar Size (kW)",
    options=capacity_options,
    value=default_kw,
    help="6.6 kW is the most popular rooftop solar size in Melbourne.",
)

elec_rate = st.sidebar.slider(
    "Electricity Rate ($ / kWh)",
    min_value=0.15,
    max_value=0.55,
    value=0.30,
    step=0.01,
    help="Typical Victorian grid price is $0.28-$0.35 per kWh.",
)

daily_home_use = st.sidebar.slider(
    "Daily Home Power Use (kWh)",
    min_value=8,
    max_value=35,
    value=16,
    help="An average Melbourne household uses ~16 kWh per day.",
)

st.sidebar.divider()
st.sidebar.header("2. Filter Dates")

region_df = df[df["region_id"] == selected_region].copy()

years = sorted(region_df["year"].dropna().unique().astype(int).tolist())
latest_year = [years[-1]] if years else []
selected_years = st.sidebar.multiselect(
    "Year",
    options=years,
    default=latest_year,
)

quarters = ["Q1", "Q2", "Q3", "Q4"]
selected_quarters = st.sidebar.multiselect(
    "Quarter",
    options=quarters,
    default=quarters,
)

year_scoped_df = (
    region_df[region_df["year"].isin(selected_years)].copy()
    if selected_years
    else region_df.copy()
)

avail_months = (
    year_scoped_df[year_scoped_df["quarter"].isin(selected_quarters)]
    .sort_values("month_num")["month_name"]
    .unique()
    .tolist()
)

selected_months = st.sidebar.multiselect(
    "Month",
    options=avail_months,
    default=avail_months,
)

# Filter into a copy before computing derived columns (never mutating cached df)
filtered_df = (
    year_scoped_df[
        (year_scoped_df["quarter"].isin(selected_quarters))
        & (year_scoped_df["month_name"].isin(selected_months))
    ]
    .copy()
    .sort_values("Date")
)

if filtered_df.empty:
    st.warning("Please select at least one Year, Quarter, and Month on the left.")
    st.stop()

if "solar_kwh_pred" in filtered_df.columns:
    filtered_df["power_generated_kwh"] = (
        filtered_df["solar_kwh_pred"].clip(lower=0).round(2)
    )
else:
    filtered_df["power_generated_kwh"] = (
        filtered_df["solar_kwh_m2"] * system_kw * 0.80
    ).round(2)

if "usage_kwh_pred" in filtered_df.columns:
    filtered_df["home_use_kwh"] = filtered_df["usage_kwh_pred"].clip(lower=0).round(2)
else:
    filtered_df["home_use_kwh"] = float(daily_home_use)

filtered_df["money_saved_aud"] = (filtered_df["power_generated_kwh"] * elec_rate).round(2)
filtered_df["grid_cost_without_solar"] = (
    filtered_df["home_use_kwh"] * elec_rate
).round(2)
filtered_df["cumulative_savings"] = filtered_df["money_saved_aud"].cumsum().round(2)
filtered_df["cumulative_grid_cost"] = (
    filtered_df["grid_cost_without_solar"].cumsum().round(2)
)

# 5. Top Header Banner
banner_html = (
    '<div style="background: linear-gradient(90deg, #0f172a 0%, #1e293b 100%); '
    'padding: 24px 28px; border-radius: 14px; margin-bottom: 20px; color: #ffffff;">'
    f'<h1 style="margin: 0 0 6px 0; font-size: 1.75rem; font-weight: 800; color: #ffffff; letter-spacing: -0.02em;">'
    f"☀️ {region_display_name} Home Solar & Bill Savings ({system_kw} kW System)</h1>"
    '<p style="margin: 0; font-size: 0.98rem; color: #cbd5e1; font-weight: 400;">'
    "Adjust your roof size, power rate, and home usage on the left to see how much clean electricity and money solar saves you."
    "</p></div>"
)

st.markdown(banner_html, unsafe_allow_html=True)

from KPICards import KpiCards

kpi_cards = KpiCards()

c1, c2, c3, c4, c5 = st.columns(5, gap="medium")

with c1:
    st.markdown(
        kpi_cards.render_html(kpi_cards.total_savings_card(filtered_df)),
        unsafe_allow_html=True,
    )
with c2:
    st.markdown(
        kpi_cards.render_html(kpi_cards.total_power_card(filtered_df)),
        unsafe_allow_html=True,
    )
with c3:
    st.markdown(
        kpi_cards.render_html(kpi_cards.solar_covered_days_card(filtered_df)),
        unsafe_allow_html=True,
    )
with c4:
    st.markdown(
        kpi_cards.render_html(kpi_cards.best_month_card(filtered_df)),
        unsafe_allow_html=True,
    )
with c5:
    st.markdown(
        kpi_cards.render_html(kpi_cards.grid_offset_card(filtered_df)),
        unsafe_allow_html=True,
    )




st.write("")

# Shared Plotly Layout & Legend Settings
PLOT_CONFIG = {"displayModeBar": False}

BASE_LAYOUT = dict(
    template="plotly_white",
    paper_bgcolor="#ffffff",
    plot_bgcolor="#ffffff",
    height=350,
    margin=dict(t=55, b=30, l=45, r=20),
    font=dict(color="#334155", size=12),
    xaxis=dict(showgrid=False, linecolor="#cbd5e1", automargin=True),
    yaxis=dict(gridcolor="#f1f5f9", zerolinecolor="#cbd5e1", automargin=True),
    hoverlabel=dict(
        bgcolor="#0f172a",
        bordercolor="#334155",
        font=dict(color="#f8fafc", size=13),
    ),
)

TOP_LEGEND = dict(
    orientation="h",
    yanchor="bottom",
    y=1.05,
    xanchor="left",
    x=0,
)

# 7. Row 1: Cumulative Bill Savings vs Grid Cost + Solar Generation Trend
col_left, col_right = st.columns(2, gap="medium")

with col_left:
    with st.container(border=True):
        st.markdown(
            '<div class="card-title">1. Cumulative Bill Savings vs. Grid Cost</div>'
            '<div class="card-subtitle">Compare what you would pay the grid against your growing solar savings.</div>',
            unsafe_allow_html=True,
        )

        fig_savings = go.Figure()

        fig_savings.add_trace(
            go.Scatter(
                x=filtered_df["Date"],
                y=filtered_df["cumulative_grid_cost"],
                mode="lines",
                name="Grid Cost Without Solar",
                line=dict(color="#94a3b8", width=2, dash="dot"),
                hovertemplate="Grid Cost: <b>$%{y:,.2f}</b><extra></extra>",
            )
        )

        fig_savings.add_trace(
            go.Scatter(
                x=filtered_df["Date"],
                y=filtered_df["cumulative_savings"],
                mode="lines",
                name="Money Saved With Solar",
                line=dict(color="#0d9488", width=3),
                fill="tozeroy",
                fillcolor="rgba(13, 148, 136, 0.12)",
                hovertemplate="Saved With Solar: <b>$%{y:,.2f}</b><extra></extra>",
            )
        )

        fig_savings.update_layout(
            **BASE_LAYOUT,
            hovermode="x unified",
            yaxis_title="Cumulative ($ AUD)",
            legend=TOP_LEGEND,
        )

        st.plotly_chart(
            fig_savings,
            use_container_width=True,
            config=PLOT_CONFIG,
        )

with col_right:
    with st.container(border=True):
        st.markdown(
            '<div class="card-title">2. Solar Generation Trend vs. Home Use</div>'
            '<div class="card-subtitle">See when your weekly solar output rises above your daily household needs.</div>',
            unsafe_allow_html=True,
        )

        filtered_df["weekly_avg_kwh"] = (
            filtered_df["power_generated_kwh"]
            .rolling(7, min_periods=1)
            .mean()
            .round(1)
        )

        fig_trend = go.Figure()

        fig_trend.add_trace(
            go.Scatter(
                x=filtered_df["Date"],
                y=filtered_df["weekly_avg_kwh"],
                mode="lines",
                name="Solar Generated (7-Day Avg)",
                line=dict(color="#d97706", width=3),
                fill="tozeroy",
                fillcolor="rgba(217, 119, 6, 0.12)",
                hovertemplate="Solar Made: %{y:.1f} kWh/day",
            )
        )

        fig_trend.add_trace(
            go.Scatter(
                x=filtered_df["Date"],
                y=filtered_df["home_use_kwh"],
                mode="lines",
                name="Home Usage (kWh/day)",
                line=dict(color="#3b82f6", width=2.2, dash="dash"),
                hovertemplate="Home Use: %{y:.1f} kWh/day",
            )
        )

        fig_trend.update_layout(
            **BASE_LAYOUT,
            hovermode="x unified",
            yaxis_title="Power (kWh / day)",
            legend=TOP_LEGEND,
        )

        st.plotly_chart(
            fig_trend,
            use_container_width=True,
            config=PLOT_CONFIG,
        )

st.write("")

# 8. Row 2: Monthly Power Made vs Home Usage + Monthly Dollar Savings
col_b1, col_b2 = st.columns(2, gap="medium")

monthly_df = (
    filtered_df.groupby(["month_num", "month_name"], as_index=False)
    .agg(
        avg_solar_kwh=("power_generated_kwh", "mean"),
        avg_home_use_kwh=("home_use_kwh", "mean"),
        monthly_savings=("money_saved_aud", "sum"),
    )
    .sort_values("month_num")
    .round(1)
)

with col_b1:
    with st.container(border=True):
        st.markdown(
            '<div class="card-title">3. Power Made vs. Home Usage (by Month)</div>'
            '<div class="card-subtitle">When the amber bar beats the slate bar, your roof covers 100% of your daily power.</div>',
            unsafe_allow_html=True,
        )

        fig_compare = go.Figure()

        fig_compare.add_trace(
            go.Bar(
                x=monthly_df["month_name"],
                y=monthly_df["avg_solar_kwh"],
                name="Solar Made (kWh/day)",
                marker_color="#d97706",
                text=monthly_df["avg_solar_kwh"].map(lambda v: f"{v:.1f}"),
                textposition="outside",
                cliponaxis=False,
                hovertemplate="Solar Made: %{y:.1f} kWh/day",
            )
        )

        fig_compare.add_trace(
            go.Bar(
                x=monthly_df["month_name"],
                y=monthly_df["avg_home_use_kwh"],
                name="Home Used (kWh/day)",
                marker_color="#94a3b8",
                text=monthly_df["avg_home_use_kwh"].map(lambda v: f"{v:.0f}"),
                textposition="outside",
                cliponaxis=False,
                hovertemplate="Home Used: %{y:.1f} kWh/day",
            )
        )

        max_bar_kwh = max(
            float(monthly_df["avg_solar_kwh"].max()) if not monthly_df.empty else 0.0,
            float(monthly_df["avg_home_use_kwh"].max()) if not monthly_df.empty else 0.0,
            1.0,
        )

        fig_compare.update_layout(
            **BASE_LAYOUT,
            barmode="group",
            bargap=0.25,
            bargroupgap=0.10,
            hovermode="x unified",
            yaxis_title="kWh per Day",
            yaxis_range=[0, max_bar_kwh * 1.28],
            legend=TOP_LEGEND,
        )

        st.plotly_chart(
            fig_compare,
            use_container_width=True,
            config=PLOT_CONFIG,
        )

with col_b2:
    with st.container(border=True):
        st.markdown(
            '<div class="card-title">4. Monthly Dollar Savings ($ AUD)</div>'
            '<div class="card-subtitle">Exact money saved on your electricity bill each month.</div>',
            unsafe_allow_html=True,
        )

        fig_monthly_dollars = go.Figure()

        fig_monthly_dollars.add_trace(
            go.Bar(
                x=monthly_df["month_name"],
                y=monthly_df["monthly_savings"],
                name="Monthly Savings",
                marker_color="#0d9488",
                text=monthly_df["monthly_savings"].map(lambda v: f"${v:,.0f}"),
                textposition="outside",
                cliponaxis=False,
                hovertemplate="Saved: $%{y:,.2f}",
            )
        )

        max_savings = max(
            float(monthly_df["monthly_savings"].max()) if not monthly_df.empty else 0.0,
            1.0,
        )

        fig_monthly_dollars.update_layout(
            **BASE_LAYOUT,
            showlegend=False,
            hovermode="x unified",
            yaxis_title="Money Saved ($ AUD)",
            yaxis_range=[0, max_savings * 1.25],
        )

        st.plotly_chart(
            fig_monthly_dollars,
            use_container_width=True,
            config=PLOT_CONFIG,
        )