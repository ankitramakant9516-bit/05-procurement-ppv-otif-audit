"""SQLite query loader and executive KPI aggregator for procurement audits."""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DB_PATH = PROJECT_ROOT / "data" / "procurement.db"
DEFAULT_SQL_PATH = PROJECT_ROOT / "sql" / "procurement_audit.sql"


def parse_named_queries(sql_path: Path = DEFAULT_SQL_PATH) -> dict[str, str]:
    """Split a SQL file annotated with `-- @name: <key>` blocks into executable queries."""
    queries: dict[str, list[str]] = {}
    current_name: str | None = None

    for line in sql_path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if stripped.startswith("-- @name:"):
            current_name = stripped.split(":", 1)[1].strip()
            queries[current_name] = []
        elif current_name is not None:
            queries[current_name].append(line)

    return {name: "\n".join(lines).strip() for name, lines in queries.items() if lines}


def run_procurement_audit(
    db_path: Path = DEFAULT_DB_PATH,
    sql_path: Path = DEFAULT_SQL_PATH,
) -> dict[str, pd.DataFrame]:
    queries = parse_named_queries(sql_path)
    results: dict[str, pd.DataFrame] = {}

    with sqlite3.connect(db_path) as conn:
        for name, sql in queries.items():
            results[name] = pd.read_sql_query(sql, conn)

    return results


def summarize_audit(tables: dict[str, pd.DataFrame]) -> dict[str, Any]:
    po_lines = tables["po_audit_lines"]
    scorecard = tables["supplier_scorecard"]
    sku_pareto = tables["sku_leakage_pareto"]
    monthly = tables["monthly_ppv_trend"]

    total_spend = float(po_lines["actual_spend"].sum())
    benchmark_spend = float(po_lines["benchmark_spend"].sum())
    net_ppv = float(po_lines["ppv_inr"].sum())
    unfavorable_ppv = float(po_lines["unfavorable_ppv_inr"].sum())
    favorable_ppv = float(po_lines.loc[po_lines["ppv_inr"] < 0, "ppv_inr"].sum())

    critical_suppliers = scorecard[scorecard["risk_tier"] == "Critical"]
    watch_suppliers = scorecard[scorecard["risk_tier"] == "Watch"]
    top_sku = sku_pareto.iloc[0]
    worst_supplier = scorecard.iloc[0]
    worst_month = monthly.loc[monthly["net_ppv_inr"].idxmax()]

    return {
        "total_pos": int(len(po_lines)),
        "supplier_count": int(len(scorecard)),
        "material_count": int(len(sku_pareto)),
        "total_spend_inr": round(total_spend, 2),
        "benchmark_spend_inr": round(benchmark_spend, 2),
        "net_ppv_inr": round(net_ppv, 2),
        "net_ppv_pct": round(net_ppv / benchmark_spend, 5) if benchmark_spend else 0.0,
        "unfavorable_ppv_inr": round(unfavorable_ppv, 2),
        "favorable_ppv_inr": round(favorable_ppv, 2),
        "plant_otif_pct": round(float(po_lines["is_otif"].mean()), 4),
        "plant_on_time_pct": round(float(po_lines["is_on_time"].mean()), 4),
        "plant_in_full_pct": round(float(po_lines["is_in_full"].mean()), 4),
        "avg_late_days_when_late": round(
            float(po_lines.loc[po_lines["delay_days"] > 0, "delay_days"].mean()), 2
        ),
        "critical_supplier_count": int(len(critical_suppliers)),
        "watch_supplier_count": int(len(watch_suppliers)),
        "critical_spend_share": round(float(critical_suppliers["spend_share"].sum()), 4),
        "top_leakage_material": str(top_sku["material_name"]),
        "top_leakage_material_ppv_inr": round(float(top_sku["unfavorable_ppv_inr"]), 2),
        "top_3_sku_leakage_share": round(float(sku_pareto.head(3)["leakage_share"].sum()), 4),
        "highest_risk_supplier": str(worst_supplier["supplier_name"]),
        "highest_risk_score": round(float(worst_supplier["composite_risk_score"]), 2),
        "peak_ppv_month": str(worst_month["year_month"]),
        "peak_month_net_ppv_inr": round(float(worst_month["net_ppv_inr"]), 2),
    }
