"""Formatted multi-sheet Excel audit workbook generator using openpyxl."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import openpyxl
import pandas as pd
from openpyxl.chart import BarChart, Reference
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

NAVY_FILL = PatternFill("solid", fgColor="1B365D")
SUBHEADER_FILL = PatternFill("solid", fgColor="D9E2EC")
CRITICAL_FILL = PatternFill("solid", fgColor="FDE2E1")
WATCH_FILL = PatternFill("solid", fgColor="FFF4CE")
PREFERRED_FILL = PatternFill("solid", fgColor="DFF6DD")

HEADER_FONT = Font(name="Calibri", size=10, bold=True, color="FFFFFF")
TITLE_FONT = Font(name="Calibri", size=14, bold=True, color="1B365D")
BOLD_FONT = Font(name="Calibri", size=10, bold=True)
BODY_FONT = Font(name="Calibri", size=10)

THIN_BORDER = Border(
    left=Side(style="thin", color="CBD5E1"),
    right=Side(style="thin", color="CBD5E1"),
    top=Side(style="thin", color="CBD5E1"),
    bottom=Side(style="thin", color="CBD5E1"),
)

INR_FMT = "#,##0"
PCT_FMT = "0.0%"
DEC_FMT = "0.00"


def _autofit_columns(ws: openpyxl.worksheet.worksheet.Worksheet, max_width: int = 34) -> None:
    for col in ws.columns:
        col_letter = get_column_letter(col[0].column)
        longest = 0
        for cell in col:
            val = "" if cell.value is None else str(cell.value)
            longest = max(longest, len(val))
        ws.column_dimensions[col_letter].width = min(max_width, max(12, longest + 3))


def _write_table_sheet(
    wb: openpyxl.Workbook,
    title: str,
    df: pd.DataFrame,
    currency_cols: set[str] | None = None,
    pct_cols: set[str] | None = None,
    dec_cols: set[str] | None = None,
    tier_col: str | None = None,
) -> openpyxl.worksheet.worksheet.Worksheet:
    ws = wb.create_sheet(title=title)
    currency_cols = currency_cols or set()
    pct_cols = pct_cols or set()
    dec_cols = dec_cols or set()

    headers = list(df.columns)
    for col_idx, header in enumerate(headers, start=1):
        cell = ws.cell(row=1, column=col_idx, value=header.replace("_", " ").title())
        cell.font = HEADER_FONT
        cell.fill = NAVY_FILL
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = THIN_BORDER

    ws.row_dimensions[1].height = 24
    ws.freeze_panes = "A2"

    tier_idx = headers.index(tier_col) + 1 if tier_col and tier_col in headers else None

    for row_idx, record in enumerate(df.itertuples(index=False), start=2):
        for col_idx, (col_name, value) in enumerate(zip(headers, record), start=1):
            cell = ws.cell(row=row_idx, column=col_idx, value=None if pd.isna(value) else value)
            cell.font = BODY_FONT
            cell.border = THIN_BORDER

            if col_name in currency_cols:
                cell.number_format = INR_FMT
                cell.alignment = Alignment(horizontal="right")
            elif col_name in pct_cols:
                cell.number_format = PCT_FMT
                cell.alignment = Alignment(horizontal="right")
            elif col_name in dec_cols:
                cell.number_format = DEC_FMT
                cell.alignment = Alignment(horizontal="right")

            if tier_idx == col_idx:
                cell.alignment = Alignment(horizontal="center")
                if value == "Critical":
                    cell.fill = CRITICAL_FILL
                elif value == "Watch":
                    cell.fill = WATCH_FILL
                elif value == "Preferred":
                    cell.fill = PREFERRED_FILL

    _autofit_columns(ws)
    return ws


def build_excel_audit_workbook(
    tables: dict[str, pd.DataFrame],
    summary: dict[str, Any],
    output_path: Path,
) -> Path:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    wb = openpyxl.Workbook()

    ws_exec = wb.active
    ws_exec.title = "Executive Summary"
    ws_exec["A1"] = "Manufacturing Procurement PPV & Supplier OTIF Audit Report"
    ws_exec["A1"].font = TITLE_FONT
    ws_exec["A2"] = "Fiscal Window: FY25-26 (Apr 2025 - Mar 2026) | Currency: INR"
    ws_exec["A2"].font = Font(name="Calibri", size=10, italic=True, color="475569")

    kpi_rows = [
        ("Total Purchase Orders Audited", summary["total_pos"], "#,##0"),
        ("Total Actual Spend (INR)", summary["total_spend_inr"], INR_FMT),
        ("Market Benchmark Spend (INR)", summary["benchmark_spend_inr"], INR_FMT),
        ("Net Purchase Price Variance (INR)", summary["net_ppv_inr"], INR_FMT),
        ("Net PPV (% of Benchmark)", summary["net_ppv_pct"], PCT_FMT),
        ("Gross Unfavorable Leakage (INR)", summary["unfavorable_ppv_inr"], INR_FMT),
        ("Favorable Price Savings (INR)", summary["favorable_ppv_inr"], INR_FMT),
        ("Plant OTIF Performance", summary["plant_otif_pct"], PCT_FMT),
        ("Plant On-Time Delivery Rate", summary["plant_on_time_pct"], PCT_FMT),
        ("Plant In-Full Acceptance Rate", summary["plant_in_full_pct"], PCT_FMT),
        ("Average Delay When Late (Days)", summary["avg_late_days_when_late"], DEC_FMT),
        ("Critical-Tier Suppliers", summary["critical_supplier_count"], "#,##0"),
        ("Spend Exposed to Critical Suppliers", summary["critical_spend_share"], PCT_FMT),
        ("Top Leakage Material", summary["top_leakage_material"], "@"),
        ("Top-3 Materials Share of Unfavorable PPV", summary["top_3_sku_leakage_share"], PCT_FMT),
        ("Highest-Risk Supplier", summary["highest_risk_supplier"], "@"),
        ("Peak PPV Month", summary["peak_ppv_month"], "@"),
    ]

    ws_exec["A4"] = "Audit Metric"
    ws_exec["B4"] = "Value"
    for col in ("A4", "B4"):
        ws_exec[col].font = HEADER_FONT
        ws_exec[col].fill = NAVY_FILL
        ws_exec[col].border = THIN_BORDER

    for idx, (label, val, num_fmt) in enumerate(kpi_rows, start=5):
        c_label = ws_exec.cell(row=idx, column=1, value=label)
        c_val = ws_exec.cell(row=idx, column=2, value=val)
        row_font = BOLD_FONT if "Net Purchase" in label or "Plant OTIF" in label else BODY_FONT
        c_label.font = row_font
        c_val.font = row_font
        c_label.border = THIN_BORDER
        c_val.border = THIN_BORDER
        c_val.number_format = num_fmt
        c_val.alignment = Alignment(horizontal="right" if num_fmt != "@" else "left")

    ws_exec.column_dimensions["A"].width = 40
    ws_exec.column_dimensions["B"].width = 28

    _write_table_sheet(
        wb,
        "Supplier Risk Scorecard",
        tables["supplier_scorecard"],
        currency_cols={"total_spend_inr", "benchmark_spend_inr", "net_ppv_inr", "unfavorable_ppv_inr"},
        pct_cols={"net_ppv_pct", "on_time_pct", "in_full_pct", "otif_pct", "rejection_rate", "spend_share"},
        dec_cols={"avg_late_days", "composite_risk_score"},
        tier_col="risk_tier",
    )

    ws_pareto = _write_table_sheet(
        wb,
        "Material PPV Pareto",
        tables["sku_leakage_pareto"],
        currency_cols={"total_spend_inr", "net_ppv_inr", "unfavorable_ppv_inr"},
        pct_cols={"net_ppv_pct", "otif_pct", "leakage_share", "cumulative_leakage_share"},
    )
    pareto_chart = BarChart()
    pareto_chart.title = "Unfavorable PPV Leakage by Material (INR)"
    pareto_chart.y_axis.title = "INR"
    pareto_chart.style = 10
    n_rows = len(tables["sku_leakage_pareto"]) + 1
    data_ref = Reference(ws_pareto, min_col=9, min_row=1, max_row=n_rows)
    cats_ref = Reference(ws_pareto, min_col=2, min_row=2, max_row=n_rows)
    pareto_chart.add_data(data_ref, titles_from_data=True)
    pareto_chart.set_categories(cats_ref)
    pareto_chart.legend = None
    pareto_chart.width = 18
    pareto_chart.height = 10
    ws_pareto.add_chart(pareto_chart, f"B{n_rows + 3}")

    _write_table_sheet(
        wb,
        "Monthly PPV Trend",
        tables["monthly_ppv_trend"],
        currency_cols={
            "total_spend_inr",
            "benchmark_spend_inr",
            "net_ppv_inr",
            "unfavorable_ppv_inr",
            "mom_ppv_delta_inr",
            "cumulative_ytd_ppv_inr",
        },
        pct_cols={"net_ppv_pct", "otif_pct"},
    )

    _write_table_sheet(
        wb,
        "Lead Time Delay Dist",
        tables["lead_time_delay_buckets"],
        currency_cols={"spend_inr"},
        pct_cols={"po_share"},
    )

    po_lines = tables["po_audit_lines"]
    exceptions = (
        po_lines[po_lines["ppv_pct"] > 0.05]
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
                "ppv_pct",
                "delay_days",
                "is_otif",
            ]
        ]
    )
    _write_table_sheet(
        wb,
        "PO Exceptions (>5% PPV)",
        exceptions,
        currency_cols={"ppv_inr"},
        pct_cols={"ppv_pct"},
        dec_cols={"po_unit_rate", "market_index_rate"},
    )

    wb.save(output_path)
    return output_path
