"""Interactive Streamlit Procurement PPV & Supplier OTIF Audit Dashboard."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from data.generate_data import DB_PATH, generate_dataset
from src.audit import run_procurement_audit, summarize_audit
from src.excel_report import build_excel_audit_workbook

st.set_page_config(
    page_title="Procurement PPV & Supplier OTIF Audit",
    layout="wide",
)


@st.cache_data(show_spinner=False)
def load_audit_data() -> tuple[dict[str, pd.DataFrame], dict]:
    if not DB_PATH.exists():
        generate_dataset()
    tables = run_procurement_audit(db_path=DB_PATH)
    summary = summarize_audit(tables)
    return tables, summary


@st.cache_data(show_spinner=False)
def get_excel_bytes() -> bytes:
    tables, summary = load_audit_data()
    tmp_path = Path(__file__).resolve().parent / "outputs" / "weekly_procurement_audit.xlsx"
    build_excel_audit_workbook(tables, summary, tmp_path)
    return tmp_path.read_bytes()


tables, summary = load_audit_data()
po_lines = tables["po_audit_lines"]
scorecard = tables["supplier_scorecard"]
monthly = tables["monthly_ppv_trend"]
pareto = tables["sku_leakage_pareto"]
delay_dist = tables["lead_time_delay_buckets"]

st.title("Manufacturing Procurement PPV & Supplier OTIF Risk Audit")
st.caption("FY25-26 Raw-Material Spend Audit | SQLite Analytical Layer + Executive Risk Scorecard")

st.sidebar.header("Audit Filters")
categories = sorted(po_lines["category"].unique().tolist())
selected_cats = st.sidebar.multiselect("Material Category", categories, default=categories)

months = sorted(po_lines["year_month"].unique().tolist())
month_range = st.sidebar.select_slider(
    "Fiscal Month Range",
    options=months,
    value=(months[0], months[-1]),
)

tiers = ["Critical", "Watch", "Preferred"]
selected_tiers = st.sidebar.multiselect("Supplier Risk Tier", tiers, default=tiers)

st.sidebar.download_button(
    label="Download Weekly Excel Audit (.xlsx)",
    data=get_excel_bytes(),
    file_name="weekly_procurement_audit.xlsx",
    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
)

tier_map = scorecard.set_index("supplier_id")["risk_tier"].to_dict()
filtered_po = po_lines[
    po_lines["category"].isin(selected_cats)
    & (po_lines["year_month"] >= month_range[0])
    & (po_lines["year_month"] <= month_range[1])
    & (po_lines["supplier_id"].map(tier_map).isin(selected_tiers))
]

filt_spend = float(filtered_po["actual_spend"].sum())
filt_bench = float(filtered_po["benchmark_spend"].sum())
filt_ppv = float(filtered_po["ppv_inr"].sum())
filt_unfav = float(filtered_po["unfavorable_ppv_inr"].sum())
filt_otif = float(filtered_po["is_otif"].mean()) if len(filtered_po) else 0.0

c1, c2, c3, c4, c5 = st.columns(5)
c1.metric("Audited Spend", f"INR {filt_spend / 1e7:.2f} Cr")
c2.metric(
    "Net PPV",
    f"INR {filt_ppv / 1e5:.2f} L",
    delta=f"{(filt_ppv / filt_bench * 100) if filt_bench else 0:.2f}% vs index",
    delta_color="inverse",
)
c3.metric("Gross Unfavorable Leakage", f"INR {filt_unfav / 1e5:.2f} L")
c4.metric("Plant OTIF", f"{filt_otif * 100:.1f}%")
c5.metric("Audited POs", f"{len(filtered_po):,}")

tab1, tab2, tab3 = st.tabs(
    ["PPV Leakage & Trend", "Supplier Risk Matrix", "Delay Distribution & Exceptions"]
)

with tab1:
    col_left, col_right = st.columns(2)

    m_filt = (
        filtered_po.groupby("year_month", as_index=False)
        .agg(
            net_ppv_inr=("ppv_inr", "sum"),
            unfavorable_ppv_inr=("unfavorable_ppv_inr", "sum"),
            otif_pct=("is_otif", "mean"),
        )
        .sort_values("year_month")
    )
    m_filt["cum_ppv_inr"] = m_filt["net_ppv_inr"].cumsum()

    fig_trend = go.Figure()
    fig_trend.add_bar(
        x=m_filt["year_month"],
        y=m_filt["net_ppv_inr"] / 1e5,
        name="Monthly Net PPV (INR Lakhs)",
        marker_color=["#C0392B" if x > 0 else "#1E8449" for x in m_filt["net_ppv_inr"]],
    )
    fig_trend.add_scatter(
        x=m_filt["year_month"],
        y=m_filt["cum_ppv_inr"] / 1e5,
        name="Cumulative YTD PPV (INR Lakhs)",
        yaxis="y2",
        mode="lines+markers",
        line=dict(color="#1B365D", width=2.5),
    )
    fig_trend.update_layout(
        title="Monthly Net PPV & Cumulative YTD Leakage",
        yaxis=dict(title="Monthly PPV (INR Lakhs)"),
        yaxis2=dict(title="Cumulative PPV (INR Lakhs)", overlaying="y", side="right"),
        legend=dict(orientation="h", y=-0.22),
        height=430,
    )
    col_left.plotly_chart(fig_trend, use_container_width=True)

    sku_filt = (
        filtered_po.groupby(["material_name", "category"], as_index=False)
        .agg(
            unfavorable_ppv_inr=("unfavorable_ppv_inr", "sum"),
            actual_spend=("actual_spend", "sum"),
        )
        .sort_values("unfavorable_ppv_inr", ascending=False)
    )
    total_u = sku_filt["unfavorable_ppv_inr"].sum()
    sku_filt["cum_share"] = (
        sku_filt["unfavorable_ppv_inr"].cumsum() / total_u * 100 if total_u > 0 else 0.0
    )

    fig_pareto = go.Figure()
    fig_pareto.add_bar(
        x=sku_filt["material_name"],
        y=sku_filt["unfavorable_ppv_inr"] / 1e5,
        name="Unfavorable PPV (INR Lakhs)",
        marker_color="#2B5B84",
    )
    fig_pareto.add_scatter(
        x=sku_filt["material_name"],
        y=sku_filt["cum_share"],
        name="Cumulative Share (%)",
        yaxis="y2",
        mode="lines+markers",
        line=dict(color="#C0392B", width=2.2),
    )
    fig_pareto.update_layout(
        title="Cost-Leakage Pareto by Raw Material",
        yaxis=dict(title="Unfavorable PPV (INR Lakhs)"),
        yaxis2=dict(title="Cumulative %", overlaying="y", side="right", range=[0, 108]),
        legend=dict(orientation="h", y=-0.25),
        height=430,
    )
    col_right.plotly_chart(fig_pareto, use_container_width=True)

with tab2:
    sc_filt = scorecard[
        scorecard["category_focus"].isin(selected_cats)
        & scorecard["risk_tier"].isin(selected_tiers)
    ].copy()
    sc_filt["otif_display"] = sc_filt["otif_pct"] * 100
    sc_filt["ppv_display"] = sc_filt["net_ppv_pct"] * 100

    fig_scatter = px.scatter(
        sc_filt,
        x="otif_display",
        y="ppv_display",
        size="total_spend_inr",
        color="risk_tier",
        color_discrete_map={"Critical": "#C0392B", "Watch": "#D68910", "Preferred": "#1E8449"},
        hover_name="supplier_name",
        hover_data={
            "supplier_id": True,
            "category_focus": True,
            "composite_risk_score": ":.1f",
            "avg_late_days": ":.2f",
            "total_spend_inr": ":,.0f",
        },
        labels={
            "otif_display": "OTIF Performance (%)",
            "ppv_display": "Net Price Variance vs. Index (%)",
        },
        title="Supplier Risk Matrix (Bubble Size = Annual Spend)",
        height=460,
    )
    fig_scatter.add_vline(x=80, line_dash="dash", line_color="#64748B")
    fig_scatter.add_hline(y=3, line_dash="dash", line_color="#64748B")
    st.plotly_chart(fig_scatter, use_container_width=True)

    st.subheader("Supplier Risk Scorecard")
    st.dataframe(sc_filt, use_container_width=True, hide_index=True)

with tab3:
    col_a, col_b = st.columns([1, 1.4])
    fig_delay = px.bar(
        delay_dist,
        x="delay_bucket",
        y="po_count",
        text=delay_dist["po_share"].map(lambda x: f"{x * 100:.1f}%"),
        title="Plant Lead-Time Delay Distribution (All FY25-26 POs)",
        labels={"delay_bucket": "Receipt Delay Bucket", "po_count": "PO Count"},
        color="delay_bucket",
        color_discrete_sequence=["#1E8449", "#F1C40F", "#E67E22", "#D35400", "#C0392B"],
    )
    fig_delay.update_layout(showlegend=False, height=400)
    col_a.plotly_chart(fig_delay, use_container_width=True)

    exc = (
        filtered_po[filtered_po["ppv_pct"] > 0.05]
        .sort_values("ppv_inr", ascending=False)
        [
            [
                "po_id",
                "po_date",
                "supplier_name",
                "material_name",
                "received_qty",
                "po_unit_rate",
                "market_index_rate",
                "ppv_inr",
                "delay_days",
            ]
        ]
        .head(40)
    )
    col_b.subheader("High-Variance PO Exceptions (> +5% vs. Market Index)")
    col_b.dataframe(exc, use_container_width=True, hide_index=True, height=360)
