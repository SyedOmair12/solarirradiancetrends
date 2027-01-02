from dataclasses import dataclass
import pandas as pd
import streamlit as st


@dataclass(frozen=True)
class KpiCardData:
    title: str
    value: str
    subtitle: str
    accent: str
    bg_tint: str
    icon: str


class KpiCards:
    

    def total_savings_card(self, df: pd.DataFrame) -> KpiCardData:
        total_saved = df["money_saved_aud"].sum()
        avg_daily_saved = df["money_saved_aud"].mean()
        return KpiCardData(
            title="Total Estimated Savings",
            value=f"${total_saved:,.0f}",
            subtitle=f"↑ ~${avg_daily_saved:.2f} saved / day",
            accent="#0d9488",
            bg_tint="#ccfbf1",
            icon="💰",
        )

    def total_power_card(self, df: pd.DataFrame) -> KpiCardData:
        total_kwh = df["power_generated_kwh"].sum()
        avg_daily_kwh = df["power_generated_kwh"].mean()
        return KpiCardData(
            title="Total Clean Power Made",
            value=f"{total_kwh:,.0f} kWh",
            subtitle=f"⚡ {avg_daily_kwh:.1f} kWh avg / day",
            accent="#d97706",
            bg_tint="#fef3c7",
            icon="☀️",
        )

    def solar_covered_days_card(self, df: pd.DataFrame) -> KpiCardData:
        covered_days = int((df["power_generated_kwh"] >= df["home_use_kwh"]).sum())
        pct = (covered_days / len(df) * 100) if len(df) else 0.0
        return KpiCardData(
            title="100% Solar-Covered Days",
            value=f"{covered_days}/{len(df)} days",
            subtitle=f"🏠 {pct:.0f}% beat home use",
            accent="#2563eb",
            bg_tint="#dbeafe",
            icon="🔋",
        )

    def best_month_card(self, df: pd.DataFrame) -> KpiCardData:
        monthly_savings = df.groupby("month_name")["money_saved_aud"].sum()
        best_month = str(monthly_savings.idxmax())
        best_month_saved = monthly_savings.max()
        return KpiCardData(
            title="Best Month for Savings",
            value=best_month,
            subtitle=f"🏆 ${best_month_saved:,.0f} saved in {best_month}",
            accent="#7c3aed",
            bg_tint="#ede9fe",
            icon="📅",
        )

    def grid_offset_card(self, df: pd.DataFrame) -> KpiCardData:
            total_solar_kwh = df["power_generated_kwh"].sum()
            total_home_kwh = df["home_use_kwh"].sum()
            offset_pct = (total_solar_kwh / total_home_kwh * 100) if total_home_kwh else 0.0
            net_delta_kwh = total_solar_kwh - total_home_kwh
            delta_label = (
                f"+{net_delta_kwh:,.0f} kWh surplus"
                if net_delta_kwh >= 0
                else f"{net_delta_kwh:,.0f} kWh from grid"
        )
            return KpiCardData(
            title="Grid Offset %",
            value=f"{offset_pct:.0f}%",
            subtitle=f"⚡ {delta_label}",
            accent="#0891b2",
            bg_tint="#cffafe",
            icon="🔌",
        )

    def render_html(self, card: KpiCardData) -> str:
        return (
        f'<div class="kpi-card" style="border-top: 5px solid {card.accent};">'
        f'  <div class="kpi-top">'
        f'    <span class="kpi-title">{card.title}</span>'
        f'    <span class="kpi-icon" style="background:{card.bg_tint};color:{card.accent};">{card.icon}</span>'
        f'  </div>'
        f'  <div class="kpi-value">{card.value}</div>'
        f'  <div class="kpi-pill" style="background:{card.bg_tint};color:{card.accent};">{card.subtitle}</div>'
        f'</div>'
    )


   

    def render(self, card_name: str, df: pd.DataFrame) -> None:
        builder = getattr(self, card_name)
        card: KpiCardData = builder(df)
        st.markdown(self.render_html(card), unsafe_allow_html=True)
