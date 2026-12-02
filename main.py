"""Headless CLI runner for the Procurement PPV & Supplier OTIF Audit pipeline."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from data.generate_data import DB_PATH, generate_dataset
from src.audit import run_procurement_audit, summarize_audit
from src.charts import generate_audit_charts
from src.excel_report import build_excel_audit_workbook

OUTPUT_DIR = Path(__file__).resolve().parent / "outputs"


def run_pipeline(rebuild_data: bool = False) -> dict:
    if rebuild_data or not DB_PATH.exists():
        generate_dataset()

    tables = run_procurement_audit(db_path=DB_PATH)
    summary = summarize_audit(tables)

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    tables["supplier_scorecard"].to_csv(OUTPUT_DIR / "supplier_scorecard.csv", index=False)
    tables["sku_leakage_pareto"].to_csv(OUTPUT_DIR / "sku_leakage_pareto.csv", index=False)
    tables["monthly_ppv_trend"].to_csv(OUTPUT_DIR / "monthly_ppv_trend.csv", index=False)
    tables["lead_time_delay_buckets"].to_csv(OUTPUT_DIR / "lead_time_delay_buckets.csv", index=False)

    (OUTPUT_DIR / "audit_summary.json").write_text(
        json.dumps(summary, indent=2), encoding="utf-8"
    )
    excel_path = build_excel_audit_workbook(
        tables, summary, OUTPUT_DIR / "weekly_procurement_audit.xlsx"
    )
    chart_paths = generate_audit_charts(tables, OUTPUT_DIR)

    print("=== Manufacturing Procurement PPV & OTIF Audit Summary ===")
    print(f"POs Audited                : {summary['total_pos']:,}")
    print(f"Total Actual Spend         : INR {summary['total_spend_inr']:,.2f}")
    print(f"Market Benchmark Spend     : INR {summary['benchmark_spend_inr']:,.2f}")
    print(
        f"Net PPV                    : INR {summary['net_ppv_inr']:,.2f} "
        f"({summary['net_ppv_pct'] * 100:+.2f}%)"
    )
    print(f"Gross Unfavorable Leakage  : INR {summary['unfavorable_ppv_inr']:,.2f}")
    print(f"Plant OTIF                 : {summary['plant_otif_pct'] * 100:.2f}%")
    print(
        f"  On-Time / In-Full        : {summary['plant_on_time_pct'] * 100:.2f}% / "
        f"{summary['plant_in_full_pct'] * 100:.2f}%"
    )
    print(
        f"Critical Suppliers         : {summary['critical_supplier_count']} "
        f"({summary['critical_spend_share'] * 100:.1f}% of spend)"
    )
    print(
        f"Top Leakage Material       : {summary['top_leakage_material']} "
        f"(INR {summary['top_leakage_material_ppv_inr']:,.2f})"
    )
    print(
        f"Highest-Risk Supplier      : {summary['highest_risk_supplier']} "
        f"(Score {summary['highest_risk_score']:.2f}/100)"
    )
    print(f"Excel Workbook             : {excel_path}")
    print(f"Charts Saved               : {len(chart_paths)} figures under {OUTPUT_DIR}")
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description="Run procurement PPV & OTIF audit.")
    parser.add_argument("--rebuild", action="store_true", help="Regenerate synthetic SQLite ledger.")
    args = parser.parse_args()
    run_pipeline(rebuild_data=args.rebuild)


if __name__ == "__main__":
    main()
