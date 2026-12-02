"""Static diagnostic plots saved by the headless CLI audit runner."""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

TIER_COLORS = {"Critical": "#C0392B", "Watch": "#D68910", "Preferred": "#1E8449"}


def generate_audit_charts(tables: dict[str, pd.DataFrame], output_dir: Path) -> list[Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    saved: list[Path] = []

    monthly = tables["monthly_ppv_trend"]
    fig, ax1 = plt.subplots(figsize=(10, 4.8))
    bars = ax1.bar(
        monthly["year_month"],
        monthly["net_ppv_inr"] / 1e5,
        color=["#C0392B" if v > 0 else "#1E8449" for v in monthly["net_ppv_inr"]],
        alpha=0.85,
        label="Monthly Net PPV (INR Lakhs)",
    )
    ax1.axhline(0, color="#334155", linewidth=0.9)
    ax1.set_ylabel("Monthly Net PPV (INR Lakhs)")
    ax1.tick_params(axis="x", rotation=40)

    ax2 = ax1.twinx()
    ax2.plot(
        monthly["year_month"],
        monthly["cumulative_ytd_ppv_inr"] / 1e5,
        color="#1B365D",
        marker="o",
        linewidth=2.0,
        label="Cumulative YTD PPV (INR Lakhs)",
    )
    ax2.set_ylabel("Cumulative YTD PPV (INR Lakhs)")
    ax1.set_title("Monthly Purchase Price Variance & Cumulative Cost Leakage (FY25-26)")
    ax1.grid(axis="y", linestyle="--", alpha=0.35)
    fig.tight_layout()
    p1 = output_dir / "monthly_ppv_trend.png"
    fig.savefig(p1, dpi=150)
    plt.close(fig)
    saved.append(p1)

    sc = tables["supplier_scorecard"]
    fig, ax = plt.subplots(figsize=(9.5, 5.4))
    for tier, grp in sc.groupby("risk_tier"):
        ax.scatter(
            grp["otif_pct"] * 100,
            grp["net_ppv_pct"] * 100,
            s=(grp["total_spend_inr"] / sc["total_spend_inr"].max()) * 650 + 60,
            c=TIER_COLORS.get(tier, "#475569"),
            alpha=0.82,
            edgecolors="#0F172A",
            linewidth=0.7,
            label=tier,
        )
    for row in sc.itertuples(index=False):
        if row.risk_tier == "Critical" or row.spend_share > 0.08:
            ax.annotate(
                row.supplier_id,
                (row.otif_pct * 100, row.net_ppv_pct * 100),
                xytext=(5, 4),
                textcoords="offset points",
                fontsize=8,
            )
    ax.axvline(80.0, color="#64748B", linestyle="--", linewidth=1.0)
    ax.axhline(3.0, color="#64748B", linestyle="--", linewidth=1.0)
    ax.set_xlabel("Supplier OTIF (%)")
    ax.set_ylabel("Net Purchase Price Variance (%)")
    ax.set_title("Supplier Risk Matrix: OTIF vs. Price Variance (Bubble Size = Spend)")
    ax.legend(title="Risk Tier")
    ax.grid(linestyle="--", alpha=0.35)
    fig.tight_layout()
    p2 = output_dir / "supplier_risk_matrix.png"
    fig.savefig(p2, dpi=150)
    plt.close(fig)
    saved.append(p2)

    pareto = tables["sku_leakage_pareto"]
    fig, ax1 = plt.subplots(figsize=(9.5, 4.8))
    ax1.bar(
        pareto["material_name"],
        pareto["unfavorable_ppv_inr"] / 1e5,
        color="#2B5B84",
        alpha=0.88,
    )
    ax1.set_ylabel("Gross Unfavorable PPV (INR Lakhs)")
    ax1.tick_params(axis="x", rotation=28)

    ax2 = ax1.twinx()
    ax2.plot(
        pareto["material_name"],
        pareto["cumulative_leakage_share"] * 100,
        color="#C0392B",
        marker="s",
        linewidth=2.0,
    )
    ax2.axhline(80.0, color="#64748B", linestyle=":", linewidth=1.0)
    ax2.set_ylim(0, 108)
    ax2.set_ylabel("Cumulative Leakage Share (%)")
    ax1.set_title("Raw-Material Cost Leakage Pareto")
    ax1.grid(axis="y", linestyle="--", alpha=0.35)
    fig.tight_layout()
    p3 = output_dir / "sku_leakage_pareto.png"
    fig.savefig(p3, dpi=150)
    plt.close(fig)
    saved.append(p3)

    return saved
