# Manufacturing Raw-Material Procurement PPV & Supplier OTIF Risk Audit

SQL-backed procurement cost-variance (Purchase Price Variance) and supplier delivery-reliability (OTIF) audit system built for an industrial injection-moulding and precision-tooling manufacturing plant. The repository pairs a normalized SQLite procurement ledger with CTE/window-function analytics, automated `openpyxl` executive audit workbooks, diagnostic plots, and an interactive Streamlit + Plotly dashboard.

## Problem Context

Raw materials (tool steels, engineering polymers, brass hardware, hydraulics, and corrugated packaging) account for the bulk of manufacturing COGS. Without systematic comparison of invoiced PO rates against monthly commodity index benchmarks and Goods Receipt Note (GRN) delivery performance, two forms of operational leakage compound silently:

1. **Purchase Price Variance (PPV) leakage** from unbenchmarked supplier markups and Q3 peak-season spot-buy premiums.
2. **Schedule & quality disruption** from chronic late receipts, short fills, and incoming inspection rejections that inflate safety stock and stall presses.

## Data Model & Synthetic Ledger

All data is generated deterministically (`seed=42`) by [`data/generate_data.py`](data/generate_data.py) into CSV files and a normalized SQLite database (`data/procurement.db`) representing **FY25-26 (Apr 2025 - Mar 2026)** across **8 industrial raw materials** (`P20 Tool Steel`, `H13 Steel`, `Polypropylene Homopolymer`, `HDPE`, `ABS Resin`, `Brass Inserts`, `Hydraulic Oil`, `Corrugated Packaging`) and **18 regional suppliers**.

> Note: The underlying PO/GRN ledger and commodity index series are deterministic synthetic manufacturing records modeled on industrial Indian moulding procurement patterns.

Tables in `data/procurement.db`:
- `suppliers` (18 regional vendors across Gujarat, Maharashtra, Haryana, Punjab, Tamil Nadu, Uttar Pradesh)
- `materials` (8 SKUs across 5 categories with UOM and standard lead times)
- `market_indices` (96 material-month benchmark price points)
- `purchase_orders` (1,056 purchase orders with promised delivery dates and unit rates)
- `grn_receipts` (1,056 matched GRN receipts with received, accepted, and rejected quantities)

## Analytical Methodology (`sql/procurement_audit.sql`)

All core audit calculations execute directly in SQLite using CTEs and window functions (`LAG`, `RANK`, `SUM() OVER`):

- **Purchase Price Variance (PPV):**
  $$\text{PPV} = (\text{PO Unit Rate} - \text{Market Index Rate}) \times \text{Received Qty}$$
  Positive PPV indicates unfavorable cost leakage; negative PPV represents favorable price capture.
- **OTIF Compliance:**
  A receipt is On-Time if `receipt_date <= promised_date`, and In-Full if `accepted_qty >= 0.98 * ordered_qty` (standard 2% industrial weighbridge/count tolerance). `OTIF = On-Time AND In-Full`.
- **Composite Supplier Risk Score (0-100):**
  Weighted index combining OTIF shortfall (40%), net positive PPV vs. 10% ceiling (35%), average late days vs. 6-day ceiling (15%), and GRN rejection rate vs. 3% ceiling (10%). Suppliers are segmented into `Critical` (>= 55), `Watch` (30-54.9), and `Preferred` (< 30).
- **Window Analytics:** Monthly MoM PPV delta via `LAG`, running cumulative YTD cost leakage, and cumulative SKU leakage Pareto shares via bounded `SUM() OVER`.

## Verified Audit Findings (FY25-26 Run)

Computed directly by `python main.py`:

| Metric | Value |
| --- | --- |
| Purchase Orders Audited | 1,056 |
| Total Actual Spend | INR 299,316,419.14 (INR 29.93 Cr) |
| Market Benchmark Spend | INR 288,778,862.66 (INR 28.88 Cr) |
| Net Purchase Price Variance (PPV) | +INR 10,537,556.48 (+3.65% vs. index) |
| Gross Unfavorable Leakage | INR 11,800,116.88 |
| Favorable Price Capture | -INR 1,262,560.40 |
| Plant OTIF Performance | 62.31% (On-Time: 71.02% / In-Full: 85.61%) |
| Mean Delay on Late Shipments | 5.17 days |
| Critical-Tier Suppliers | 4 of 18 (33.79% of total spend) |
| Peak Monthly Net PPV | 2025-10 (INR 1,259,065.90) |

### Top Raw-Material Cost Leakage (Pareto)

The top 3 polymer resins drive **65.93%** of gross unfavorable PPV leakage:

| Rank | Material | Category | Unfavorable PPV (INR) | Leakage Share | Cumulative Share | OTIF |
| ---: | --- | --- | ---: | ---: | ---: | ---: |
| 1 | Polypropylene Homopolymer | Polymers | 2,826,613.88 | 23.95% | 23.95% | 44.6% |
| 2 | ABS Resin | Polymers | 2,489,894.36 | 21.10% | 45.06% | 59.1% |
| 3 | HDPE | Polymers | 2,463,785.32 | 20.88% | 65.93% | 61.2% |
| 4 | H13 Steel | Tooling Steel | 1,086,889.97 | 9.21% | 75.15% | 72.4% |
| 5 | P20 Tool Steel | Tooling Steel | 998,609.08 | 8.46% | 83.61% | 64.3% |

### Critical-Tier Suppliers Flagged for Re-Sourcing / Rate Renegotiation

| Rank | Supplier | Category | Total Spend (INR) | Net PPV % | OTIF | Risk Score |
| ---: | --- | --- | ---: | ---: | ---: | ---: |
| 1 | Panipat Petrochem Agencies | Polymers | 36,060,630.67 | +8.60% | 24.4% | 79.78 |
| 2 | Halol Polychem Traders | Polymers | 40,651,633.14 | +7.17% | 35.4% | 63.19 |
| 3 | Rajkot Precision Mould Steel | Tooling Steel | 14,521,484.82 | +8.00% | 45.6% | 62.28 |
| 4 | Faridabad Micro Inserts | Hardware | 9,902,605.42 | +6.81% | 34.6% | 61.22 |

## Repository Structure

```text
05-procurement-ppv-otif-audit/
├── data/
│   ├── generate_data.py          # Deterministic synthetic PO/GRN/index generator + SQLite builder
│   ├── procurement.db            # Built SQLite procurement ledger
│   └── *.csv                     # Exported relational source tables
├── sql/
│   └── procurement_audit.sql     # Named SQLite CTE & window-function audit queries
├── src/
│   ├── audit.py                  # SQL parser, query executor, KPI aggregator
│   ├── excel_report.py           # Formatted 6-sheet openpyxl workbook with embedded chart
│   └── charts.py                 # Static matplotlib diagnostic figures
├── tests/
│   └── test_audit.py             # Unit & accounting-identity tests (pytest)
├── outputs/                      # Generated Excel workbook, CSV summaries, JSON KPIs, PNG plots
├── main.py                       # Headless CLI audit runner
├── app.py                        # Streamlit + Plotly interactive audit dashboard
├── pyproject.toml
└── requirements.txt
```

## Quickstart

```bash
pip install -r requirements.txt

# 1. Run full audit pipeline (SQL queries, Excel workbook, CSVs, and charts)
python main.py

# 2. Launch interactive dashboard
streamlit run app.py

# 3. Run automated verification suite
pytest -q
```

## Author

Ankit Prajapati (`ankitramakant9516-bit`) - M.Tech, IIT Kanpur.
