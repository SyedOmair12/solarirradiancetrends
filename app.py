
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st


# 1. Page Configuration
st.set_page_config(
    page_title="SolarPulse AU | Home Solar & Savings",
    page_icon="☀️",
    layout="wide",
)


# 2. Clean, Modern Styling
st.markdown(
    """
    <style>
    .stApp {
        background-color: #f4f6f9;
    }

    .block-container {
        padding-top: 1.8rem;
        padding-bottom: 2.5rem;
        max-width: 1400px;
    }

    div[data-testid="stMetric"] {
        background-color: #ffffff;
        border: 1px solid #e2e8f0;
        border-top: 4px solid #0d9488;
        padding: 16px 20px;
        border-radius: 12px;
        box-shadow: 0 2px 6px rgba(15, 23, 42, 0.04);
    }

    div[data-testid="stVerticalBlockBorderWrapper"] {
        background-color: #ffffff;
        border-radius: 12px;
        border: 1px solid #e2e8f0;
        box-shadow: 0 2px 6px rgba(15, 23, 42, 0.04);
        padding: 4px;
    }

    .card-title {
        font-size: 1.15rem;
        font-weight: 800;
        color: #0f172a;
        letter-spacing: -0.01em;
        margin-bottom: 3px;
    }

    .card-subtitle {
        font-size: 0.86rem;
        color: #64748b;
        margin-bottom: 10px;
    }
    </style>
    """,
    unsafe_allow_html=True,
)


# 3. Load Data
@st.cache_data
def load_data() -> pd.DataFrame:
    csv_path = Path("CleanData/viewbank_2026_clean.csv")

    df = pd.read_csv(
        csv_path,
        parse_dates=["Date"],
    ).sort_values("Date")

    df["quarter"] = "Q" + df["Date"].dt.quarter.astype(str)
    df["day_of_week"] = df["Date"].dt.day_name()
    df["sky_condition"] = df["is_rainy_day"].map(
        {
            0: "Sunny / Dry",
            1: "Rainy",
        }
    )

    return df


df = load_data()


# 4. Sidebar Controls
st.sidebar.header("1. Your Home Setup")

system_kw = st.sidebar.select_slider(
    "Rooftop Solar Size (kW)",
    options=[3.3, 5.0, 6.6, 8.0, 10.0, 13.2],
    value=6.6,
    help="6.6 kW is the most popular rooftop solar size in Melbourne.",
)

elec_rate = st.sidebar.slider(
    "Electricity Rate ($ / kWh)",
    min_value=0.15,
    max_value=0.55,
    value=0.30,
    step=0.01,
    help="Typical Victorian grid price is $0.28–$0.35 per kWh.",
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

quarters = ["Q1", "Q2", "Q3", "Q4"]

selected_quarters = st.sidebar.multiselect(
    "Quarter",
    options=quarters,
    default=quarters,
)

avail_months = (
    df[df["quarter"].isin(selected_quarters)]
    .sort_values("month_num")["month_name"]
    .unique()
    .tolist()
)

selected_months = st.sidebar.multiselect(
    "Month",
    options=avail_months,
    default=avail_months,
)


# 5. Calculate Dynamic Generation & Savings
df["power_generated_kwh"] = (
    df["solar_kwh_m2"] * system_kw * 0.80
).round(2)

df["money_saved_aud"] = (
    df["power_generated_kwh"] * elec_rate
).round(2)

df["grid_cost_without_solar"] = round(
    daily_home_use * elec_rate,
    2,
)

filtered_df = (
    df[
        (df["quarter"].isin(selected_quarters))
        & (df["month_name"].isin(selected_months))
    ]
    .copy()
    .sort_values("Date")
)

if filtered_df.empty:
    st.warning(
        "Please select at least one Quarter and Month on the left."
    )
    st.stop()

filtered_df["cumulative_savings"] = (
    filtered_df["money_saved_aud"].cumsum().round(2)
)

filtered_df["cumulative_grid_cost"] = (
    filtered_df["grid_cost_without_solar"].cumsum().round(2)
)


# 6. Clean Header Banner & 4 KPI Cards
banner_html = (
    '<div style="background: linear-gradient(90deg, #0f172a 0%, #1e293b 100%); '
    'padding: 24px 28px; border-radius: 14px; margin-bottom: 20px; color: #ffffff;">'
    f'<h1 style="margin: 0 0 6px 0; font-size: 1.75rem; font-weight: 800; color: #ffffff; letter-spacing: -0.02em;">'
    f'☀️ Viewbank Home Solar & Bill Savings ({system_kw} kW System)</h1>'
    '<p style="margin: 0; font-size: 0.98rem; color: #cbd5e1; font-weight: 400;">'
    'Adjust your roof size, power rate, and home usage on the left to see how much clean electricity and money solar saves you.'
    '</p></div>'
)
st.markdown(banner_html, unsafe_allow_html=True)


# KPI Calculations
total_saved = filtered_df["money_saved_aud"].sum()
total_kwh = filtered_df["power_generated_kwh"].sum()

avg_daily_kwh = filtered_df["power_generated_kwh"].mean()

self_powered_days = int(
    (filtered_df["power_generated_kwh"] >= daily_home_use).sum()
)


# KPI Display
total_saved = filtered_df["money_saved_aud"].sum()
total_kwh = filtered_df["power_generated_kwh"].sum()
avg_daily_kwh = filtered_df["power_generated_kwh"].mean()
self_powered_days = int((filtered_df["power_generated_kwh"] >= daily_home_use).sum())
best_month = filtered_df.groupby("month_name")["money_saved_aud"].sum().idxmax()
best_month_saved = filtered_df.groupby("month_name")["money_saved_aud"].sum().max()


def kpi_card(title: str, value: str, subtitle: str, accent: str, bg_tint: str, icon: str) -> str:
    return (
        f'<div style="background: #ffffff; border: 1px solid #e2e8f0; border-top: 5px solid {accent}; '
        'border-radius: 14px; padding: 18px 20px; box-shadow: 0 4px 12px rgba(15, 23, 42, 0.05);">'
        '<div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 8px;">'
        f'<span style="font-size: 0.85rem; font-weight: 700; color: #475569; text-transform: uppercase; letter-spacing: 0.03em;">{title}</span>'
        f'<span style="background: {bg_tint}; color: {accent}; font-size: 1.1rem; padding: 4px 9px; border-radius: 8px;">{icon}</span>'
        '</div>'
        f'<div style="font-size: 2.05rem; font-weight: 800; color: #0f172a; line-height: 1.15; margin-bottom: 8px;">{value}</div>'
        f'<div style="display: inline-block; background: {bg_tint}; color: {accent}; font-size: 0.82rem; font-weight: 700; padding: 3px 10px; border-radius: 999px;">{subtitle}</div>'
        '</div>'
    )


c1, c2, c3, c4 = st.columns(4, gap="medium")
with c1:
    st.markdown(
        kpi_card(
            "Total Estimated Savings",
            f"${total_saved:,.0f}",
            f"↑ ~${filtered_df['money_saved_aud'].mean():.2f} saved / day",
            accent="#0d9488",
            bg_tint="#ccfbf1",
            icon="💰",
        ),
        unsafe_allow_html=True,
    )
with c2:
    st.markdown(
        kpi_card(
            "Total Clean Power Made",
            f"{total_kwh:,.0f} kWh",
            f"⚡ {avg_daily_kwh:.1f} kWh avg / day",
            accent="#d97706",
            bg_tint="#fef3c7",
            icon="☀️",
        ),
        unsafe_allow_html=True,
    )
with c3:
    st.markdown(
        kpi_card(
            "100% Solar-Covered Days",
            f"{self_powered_days} / {len(filtered_df)} days",
            f"🏠 {(self_powered_days / len(filtered_df) * 100):.0f}% beat home use",
            accent="#2563eb",
            bg_tint="#dbeafe",
            icon="🔋",
        ),
        unsafe_allow_html=True,
    )
with c4:
    st.markdown(
        kpi_card(
            "Best Month for Savings",
            best_month,
            f"🏆 ${best_month_saved:,.0f} saved in {best_month}",
            accent="#7c3aed",
            bg_tint="#ede9fe",
            icon="📅",
        ),
        unsafe_allow_html=True,
    )


st.write("")


# Shared Plotly Layout & Clean Config
# Hides distracting floating toolbar
PLOT_CONFIG = {
    "displayModeBar": False,
}

BASE_LAYOUT = dict(
    template="plotly_white",
    paper_bgcolor="#ffffff",
    plot_bgcolor="#ffffff",
    height=350,
    margin=dict(
        t=55,
        b=30,
        l=45,
        r=20,
    ),
    font=dict(
        color="#334155",
        size=12,
    ),
    xaxis=dict(
        showgrid=False,
        linecolor="#cbd5e1",
        automargin=True,
    ),
    yaxis=dict(
        gridcolor="#f1f5f9",
        zerolinecolor="#cbd5e1",
        automargin=True,
    ),
)

TOP_LEGEND = dict(
    orientation="h",
    yanchor="bottom",
    y=1.05,
    xanchor="left",
    x=0,
    bgcolor="rgba(255,255,255,0.9)",
)


# 7. Row 1: Cumulative Bill Savings vs Grid Cost
#    + Solar Generation Trend

col_left, col_right = st.columns(2, gap="medium")


# Chart 1: Cumulative Bill Savings vs Grid Cost
with col_left:
    with st.container(border=True):

        st.markdown(
            '<div class="card-title">'
            '1. Cumulative Bill Savings vs. Grid Cost'
            '</div>'
            '<div class="card-subtitle">'
            'Compare what you would pay the grid against your '
            'growing solar savings.'
            '</div>',
            unsafe_allow_html=True,
        )

        fig_savings = go.Figure()

        # Grid Cost Without Solar
        fig_savings.add_trace(
            go.Scatter(
                x=filtered_df["Date"],
                y=filtered_df["cumulative_grid_cost"],
                mode="lines",
                name="Grid Cost Without Solar",
                line=dict(
                    color="#94a3b8",
                    width=2,
                    dash="dot",
                ),
                hovertemplate=(
                    "<b>%{x|%d %b %Y}</b><br>"
                    "Grid Cost: <b>$%{y:,.2f}</b>"
                    "<extra></extra>"
                ),
            )
        )

        # Money Saved With Solar
        fig_savings.add_trace(
            go.Scatter(
                x=filtered_df["Date"],
                y=filtered_df["cumulative_savings"],
                mode="lines",
                name="Money Saved With Solar",
                line=dict(
                    color="#0d9488",
                    width=3,
                ),
                fill="tozeroy",
                fillcolor="rgba(13, 148, 136, 0.12)",
                hovertemplate=(
                    "<b>%{x|%d %b %Y}</b><br>"
                    "Saved With Solar: <b>$%{y:,.2f}</b>"
                    "<extra></extra>"
                ),
            )
        )

        fig_savings.update_layout(
            **BASE_LAYOUT,
            yaxis_title="Cumulative ($ AUD)",
            legend=TOP_LEGEND,
        )

        st.plotly_chart(
            fig_savings,
            use_container_width=True,
            config=PLOT_CONFIG,
        )


# Chart 2: Solar Generation Trend vs Home Use
with col_right:
    with st.container(border=True):

        st.markdown(
            '<div class="card-title">'
            '2. Solar Generation Trend vs. Home Use'
            '</div>'
            '<div class="card-subtitle">'
            'See when your weekly solar output rises above your '
            'daily household needs.'
            '</div>',
            unsafe_allow_html=True,
        )

        filtered_df["weekly_avg_kwh"] = (
            filtered_df["power_generated_kwh"]
            .rolling(7, min_periods=1)
            .mean()
            .round(1)
        )

        fig_trend = go.Figure()

        # Solar Generated (7-Day Average)
        fig_trend.add_trace(
            go.Scatter(
                x=filtered_df["Date"],
                y=filtered_df["weekly_avg_kwh"],
                mode="lines",
                name="Solar Generated (7-Day Avg)",
                line=dict(
                    color="#d97706",
                    width=3,
                ),
                fill="tozeroy",
                fillcolor="rgba(217, 119, 6, 0.12)",
                hovertemplate=(
                    "<b>%{x|%d %b %Y}</b><br>"
                    "Solar Made: <b>%{y:.1f} kWh/day</b>"
                    "<extra></extra>"
                ),
            )
        )

        # Daily Home Usage Reference Line
        fig_trend.add_trace(
            go.Scatter(
                x=filtered_df["Date"],
                y=[daily_home_use] * len(filtered_df),
                mode="lines",
                name=f"Home Usage ({daily_home_use} kWh/day)",
                line=dict(
                    color="#3b82f6",
                    width=2.2,
                    dash="dash",
                ),
                hovertemplate=(
                    "<b>%{x|%d %b %Y}</b><br>"
                    "Home Use: <b>%{y:.1f} kWh/day</b>"
                    "<extra></extra>"
                ),
            )
        )

        fig_trend.update_layout(
            **BASE_LAYOUT,
            yaxis_title="Power (kWh / day)",
            legend=TOP_LEGEND,
        )

        st.plotly_chart(
            fig_trend,
            use_container_width=True,
            config=PLOT_CONFIG,
        )


st.write("")


# 8. Row 2: Monthly Power Made vs Home Usage
#    + Monthly Dollar Savings

col_b1, col_b2 = st.columns(2, gap="medium")


# Monthly Data Calculations
monthly_df = (
    filtered_df
    .groupby(
        ["month_num", "month_name"],
        as_index=False,
    )
    .agg(
        avg_solar_kwh=("power_generated_kwh", "mean"),
        monthly_savings=("money_saved_aud", "sum"),
    )
    .sort_values("month_num")
    .round(1)
)

monthly_df["home_use_kwh"] = daily_home_use


# Chart 3: Power Made vs Home Usage by Month
with col_b1:
    with st.container(border=True):

        st.markdown(
            '<div class="card-title">'
            '3. Power Made vs. Home Usage (by Month)'
            '</div>'
            '<div class="card-subtitle">'
            'When the amber bar beats the slate bar, your roof '
            'covers 100% of your daily power.'
            '</div>',
            unsafe_allow_html=True,
        )

        fig_compare = go.Figure()

        # Average Solar Generation
        fig_compare.add_trace(
            go.Bar(
                x=monthly_df["month_name"],
                y=monthly_df["avg_solar_kwh"],
                name="Solar Made (kWh/day)",
                marker_color="#d97706",
                text=monthly_df["avg_solar_kwh"].map(
                    lambda v: f"{v:.1f}"
                ),
                textposition="outside",
                cliponaxis=False,
            )
        )

        # Daily Home Usage
        fig_compare.add_trace(
            go.Bar(
                x=monthly_df["month_name"],
                y=monthly_df["home_use_kwh"],
                name="Home Used (kWh/day)",
                marker_color="#94a3b8",
                text=monthly_df["home_use_kwh"].map(
                    lambda v: f"{v:.0f}"
                ),
                textposition="outside",
                cliponaxis=False,
            )
        )

        y_max_compare = (
            max(
                monthly_df["avg_solar_kwh"].max(),
                daily_home_use,
            )
            * 1.28
        )

        fig_compare.update_layout(
            **BASE_LAYOUT,
            barmode="group",
            bargap=0.25,
            bargroupgap=0.10,
            yaxis_title="kWh per Day",
            yaxis_range=[0, y_max_compare],
            legend=TOP_LEGEND,
        )

        st.plotly_chart(
            fig_compare,
            use_container_width=True,
            config=PLOT_CONFIG,
        )


# Chart 4: Monthly Dollar Savings
with col_b2:
    with st.container(border=True):

        st.markdown(
            '<div class="card-title">'
            '4. Monthly Dollar Savings ($ AUD)'
            '</div>'
            '<div class="card-subtitle">'
            'Exact money saved on your electricity bill each month.'
            '</div>',
            unsafe_allow_html=True,
        )

        fig_monthly_dollars = go.Figure()

        fig_monthly_dollars.add_trace(
            go.Bar(
                x=monthly_df["month_name"],
                y=monthly_df["monthly_savings"],
                name="Monthly Savings",
                marker_color="#0d9488",
                text=monthly_df["monthly_savings"].map(
                    lambda v: f"${v:,.0f}"
                ),
                textposition="outside",
                cliponaxis=False,
                hovertemplate=(
                    "%{x}<br>"
                    "Saved: $%{y:,.2f}"
                    "<extra></extra>"
                ),
            )
        )

        fig_monthly_dollars.update_layout(
            **BASE_LAYOUT,
            showlegend=False,
            yaxis_title="Money Saved ($ AUD)",
            yaxis_range=[
                0,
                monthly_df["monthly_savings"].max() * 1.25,
            ],
        )

        st.plotly_chart(
            fig_monthly_dollars,
            use_container_width=True,
            config=PLOT_CONFIG,
        )
