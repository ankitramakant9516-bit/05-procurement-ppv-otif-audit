"""Unit and integration tests for the Procurement PPV & OTIF Audit system."""

from __future__ import annotations

from pathlib import Path

import openpyxl
import pandas as pd
import pytest

from data.generate_data import generate_dataset
from src.audit import run_procurement_audit, summarize_audit
from src.excel_report import build_excel_audit_workbook


@pytest.fixture(scope="module")
def audit_fixture(tmp_path_factory: pytest.TempPathFactory):
    data_dir = tmp_path_factory.mktemp("proc_data")
    db_path = generate_dataset(seed=42, output_dir=data_dir)
    tables = run_procurement_audit(db_path=db_path)
    summary = summarize_audit(tables)
    return data_dir, db_path, tables, summary


def test_ledger_dimensions(audit_fixture) -> None:
    _, _, tables, summary = audit_fixture
    assert summary["supplier_count"] == 18
    assert summary["material_count"] == 8
    assert summary["total_pos"] >= 900
    assert len(tables["monthly_ppv_trend"]) == 12


def test_ppv_formula_matches_independent_calculation(audit_fixture) -> None:
    _, _, tables, _ = audit_fixture
    po = tables["po_audit_lines"]
    expected_ppv = ((po["po_unit_rate"] - po["market_index_rate"]) * po["received_qty"]).round(2)
    pd.testing.assert_series_equal(po["ppv_inr"], expected_ppv, check_names=False)


def test_otif_tolerance_rule(audit_fixture) -> None:
    _, _, tables, _ = audit_fixture
    po = tables["po_audit_lines"]
    expected_on_time = (po["receipt_date"] <= po["promised_date"]).astype(int)
    expected_in_full = (po["accepted_qty"] >= po["ordered_qty"] * 0.98).astype(int)
    expected_otif = expected_on_time * expected_in_full
    assert (po["is_on_time"] == expected_on_time).all()
    assert (po["is_in_full"] == expected_in_full).all()
    assert (po["is_otif"] == expected_otif).all()


def test_window_functions_cumulative_identities(audit_fixture) -> None:
    _, _, tables, summary = audit_fixture
    monthly = tables["monthly_ppv_trend"]
    pareto = tables["sku_leakage_pareto"]
    scorecard = tables["supplier_scorecard"]

    assert monthly["cumulative_ytd_ppv_inr"].iloc[-1] == pytest.approx(summary["net_ppv_inr"], abs=1.0)
    assert pd.isna(monthly["mom_ppv_delta_inr"].iloc[0])
    assert pareto["cumulative_leakage_share"].iloc[-1] == pytest.approx(1.0, abs=1e-4)
    assert scorecard["spend_share"].sum() == pytest.approx(1.0, abs=1e-3)
    assert (scorecard["composite_risk_score"] >= 0).all()
    assert (scorecard["composite_risk_score"] <= 100).all()


def test_excel_report_generation(audit_fixture, tmp_path: Path) -> None:
    _, _, tables, summary = audit_fixture
    out_xlsx = build_excel_audit_workbook(tables, summary, tmp_path / "audit.xlsx")
    assert out_xlsx.exists()
    wb = openpyxl.load_workbook(out_xlsx)
    expected_sheets = {
        "Executive Summary",
        "Supplier Risk Scorecard",
        "Material PPV Pareto",
        "Monthly PPV Trend",
        "Lead Time Delay Dist",
        "PO Exceptions (>5% PPV)",
    }
    assert expected_sheets.issubset(set(wb.sheetnames))
