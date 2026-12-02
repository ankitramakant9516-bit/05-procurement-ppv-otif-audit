"""Deterministic synthetic ledger generator for industrial procurement PPV & OTIF audits."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import numpy as np
import pandas as pd

DATA_DIR = Path(__file__).resolve().parent
DB_PATH = DATA_DIR / "procurement.db"

MATERIALS = [
    ("RM-01", "P20 Tool Steel", "Tooling Steel", "kg", 312.0, 220, 950, 14),
    ("RM-02", "H13 Steel", "Tooling Steel", "kg", 488.0, 140, 620, 18),
    ("RM-03", "Polypropylene Homopolymer", "Polymers", "kg", 108.5, 1800, 6500, 7),
    ("RM-04", "HDPE", "Polymers", "kg", 113.0, 1500, 5800, 7),
    ("RM-05", "ABS Resin", "Polymers", "kg", 179.0, 1100, 4200, 9),
    ("RM-06", "Brass Inserts", "Hardware", "pcs", 4.25, 18000, 75000, 10),
    ("RM-07", "Hydraulic Oil", "Consumables", "litre", 246.0, 200, 900, 5),
    ("RM-08", "Corrugated Packaging", "Packaging", "box", 38.5, 1200, 5500, 4),
]

# Tuple: (id, name, state, category_focus, price_bias, late_prob, mean_delay_if_late, short_prob, reject_rate)
SUPPLIERS = [
    ("SUP-01", "Kalyani Alloy Steels", "Maharashtra", "Tooling Steel", 0.012, 0.14, 2.5, 0.04, 0.006),
    ("SUP-02", "Rajkot Precision Mould Steel", "Gujarat", "Tooling Steel", 0.074, 0.44, 7.2, 0.16, 0.024),
    ("SUP-03", "Ludhiana Forge & Die Supply", "Punjab", "Tooling Steel", 0.058, 0.38, 6.0, 0.14, 0.019),
    ("SUP-04", "Chakan Special Steels", "Maharashtra", "Tooling Steel", -0.008, 0.10, 2.0, 0.03, 0.005),
    ("SUP-05", "Hazira Polymer Distributors", "Gujarat", "Polymers", -0.005, 0.12, 1.8, 0.04, 0.004),
    ("SUP-06", "Halol Polychem Traders", "Gujarat", "Polymers", 0.068, 0.41, 6.5, 0.17, 0.021),
    ("SUP-07", "Bhiwandi Resin Logistics", "Maharashtra", "Polymers", 0.034, 0.28, 4.4, 0.10, 0.012),
    ("SUP-08", "Panipat Petrochem Agencies", "Haryana", "Polymers", 0.082, 0.48, 8.1, 0.21, 0.028),
    ("SUP-09", "Vadodara Thermoplast Corp", "Gujarat", "Polymers", 0.004, 0.15, 2.4, 0.05, 0.007),
    ("SUP-10", "Jamnagar Brass Turnings", "Gujarat", "Hardware", -0.010, 0.11, 2.2, 0.05, 0.008),
    ("SUP-11", "Pune Precision Fasteners", "Maharashtra", "Hardware", 0.026, 0.23, 3.8, 0.09, 0.013),
    ("SUP-12", "Faridabad Micro Inserts", "Haryana", "Hardware", 0.061, 0.39, 5.8, 0.18, 0.026),
    ("SUP-13", "Thane Industrial Lubes", "Maharashtra", "Consumables", 0.005, 0.13, 1.9, 0.03, 0.003),
    ("SUP-14", "Manesar HydroFluids", "Haryana", "Consumables", 0.049, 0.34, 5.1, 0.12, 0.011),
    ("SUP-15", "Hosur Tribology Solutions", "Tamil Nadu", "Consumables", -0.004, 0.16, 2.5, 0.04, 0.004),
    ("SUP-16", "Vapi Kraft Corrugators", "Gujarat", "Packaging", -0.006, 0.12, 1.6, 0.04, 0.005),
    ("SUP-17", "Noida PackTech Boxes", "Uttar Pradesh", "Packaging", 0.044, 0.31, 4.7, 0.13, 0.016),
    ("SUP-18", "Sriperumbudur Cartons", "Tamil Nadu", "Packaging", 0.019, 0.21, 3.2, 0.07, 0.009),
]


def _build_market_indices(rng: np.random.Generator, months: list[str]) -> pd.DataFrame:
    rows = []
    for mat_id, _, category, _, base_rate, *_ in MATERIALS:
        # Steel and polymers follow distinct commodity drift & seasonality
        if category == "Tooling Steel":
            drift = np.linspace(0.0, 0.055, len(months))
            seasonal = 0.018 * np.sin(np.linspace(0, 2 * np.pi, len(months)))
        elif category == "Polymers":
            drift = np.linspace(0.0, 0.035, len(months))
            seasonal = 0.032 * np.cos(np.linspace(0, 2.4 * np.pi, len(months)))
        else:
            drift = np.linspace(0.0, 0.022, len(months))
            seasonal = 0.010 * np.sin(np.linspace(0, 2 * np.pi, len(months)))

        noise = rng.normal(0.0, 0.012, size=len(months))
        for idx, ym in enumerate(months):
            index_rate = round(base_rate * (1.0 + drift[idx] + seasonal[idx] + noise[idx]), 2)
            rows.append(
                {
                    "material_id": mat_id,
                    "year_month": ym,
                    "market_index_rate": index_rate,
                }
            )
    return pd.DataFrame(rows)


def generate_dataset(seed: int = 42, output_dir: Path = DATA_DIR) -> Path:
    rng = np.random.default_rng(seed)
    output_dir.mkdir(parents=True, exist_ok=True)

    materials_df = pd.DataFrame(
        MATERIALS,
        columns=[
            "material_id",
            "material_name",
            "category",
            "uom",
            "base_rate_inr",
            "min_order_qty",
            "max_order_qty",
            "std_lead_days",
        ],
    )
    suppliers_df = pd.DataFrame(
        SUPPLIERS,
        columns=[
            "supplier_id",
            "supplier_name",
            "state",
            "category_focus",
            "price_bias",
            "late_prob",
            "mean_delay_if_late",
            "short_prob",
            "reject_rate",
        ],
    )

    months = pd.period_range("2025-04", "2026-03", freq="M").strftime("%Y-%m").tolist()
    market_df = _build_market_indices(rng, months)
    index_lookup = market_df.set_index(["material_id", "year_month"])["market_index_rate"].to_dict()

    suppliers_by_cat = {
        cat: grp.to_dict("records") for cat, grp in suppliers_df.groupby("category_focus")
    }

    po_rows = []
    grn_rows = []
    po_counter = 1001

    for m_idx, ym in enumerate(months):
        month_start = pd.Timestamp(f"{ym}-01")
        days_in_month = month_start.days_in_month
        # Peak festival / Q3 industrial ramp increases order volume & delay pressure in Oct-Dec
        seasonal_load = 1.18 if ym in ("2025-10", "2025-11", "2025-12") else 1.0

        for mat in materials_df.to_dict("records"):
            cat_suppliers = suppliers_by_cat[mat["category"]]
            n_orders = int(round(rng.integers(9, 13) * seasonal_load))
            for _ in range(n_orders):
                sup = cat_suppliers[int(rng.integers(0, len(cat_suppliers)))]
                po_day = int(rng.integers(0, days_in_month))
                po_date = month_start + pd.Timedelta(days=po_day)
                lead_days = max(2, int(mat["std_lead_days"] + rng.integers(-1, 3)))
                promised_date = po_date + pd.Timedelta(days=lead_days)

                ordered_qty = int(rng.integers(mat["min_order_qty"], mat["max_order_qty"] + 1))
                # Round order quantities to practical industrial lot sizes
                lot = 1000 if mat["uom"] == "pcs" else (50 if mat["uom"] in ("kg", "box") else 20)
                ordered_qty = max(lot, int(round(ordered_qty / lot) * lot))

                benchmark_rate = index_lookup[(mat["material_id"], ym)]
                # Occasional urgent spot-buy premium for high-bias suppliers during peak months
                spot_shock = 0.035 if (seasonal_load > 1.0 and rng.random() < 0.20) else 0.0
                rate_mult = 1.0 + sup["price_bias"] + spot_shock + rng.normal(0.0, 0.022)
                po_unit_rate = round(max(benchmark_rate * 0.85, benchmark_rate * rate_mult), 2)

                late_prob = min(0.85, sup["late_prob"] * (1.15 if seasonal_load > 1.0 else 1.0))
                if rng.random() < late_prob:
                    delay_days = max(1, int(round(rng.exponential(sup["mean_delay_if_late"]))))
                else:
                    delay_days = int(rng.choice([-2, -1, 0, 0, 0]))
                receipt_date = promised_date + pd.Timedelta(days=delay_days)

                if rng.random() < sup["short_prob"]:
                    fill_ratio = float(rng.uniform(0.84, 0.96))
                else:
                    fill_ratio = float(rng.uniform(0.995, 1.012))
                received_qty = max(1, int(round(ordered_qty * fill_ratio)))

                # Quality inspection rejection at GRN
                defect_frac = max(0.0, float(rng.normal(sup["reject_rate"] * 0.65, sup["reject_rate"] * 0.30)))
                rejected_qty = int(round(received_qty * min(0.12, defect_frac)))
                accepted_qty = max(0, received_qty - rejected_qty)

                po_id = f"PO-{po_counter:05d}"
                grn_id = f"GRN-{po_counter:05d}"
                po_counter += 1

                po_rows.append(
                    {
                        "po_id": po_id,
                        "po_date": po_date.strftime("%Y-%m-%d"),
                        "year_month": ym,
                        "supplier_id": sup["supplier_id"],
                        "material_id": mat["material_id"],
                        "ordered_qty": ordered_qty,
                        "po_unit_rate": po_unit_rate,
                        "promised_date": promised_date.strftime("%Y-%m-%d"),
                    }
                )
                grn_rows.append(
                    {
                        "grn_id": grn_id,
                        "po_id": po_id,
                        "receipt_date": receipt_date.strftime("%Y-%m-%d"),
                        "received_qty": received_qty,
                        "accepted_qty": accepted_qty,
                        "rejected_qty": rejected_qty,
                    }
                )

    po_df = pd.DataFrame(po_rows)
    grn_df = pd.DataFrame(grn_rows)

    suppliers_public = suppliers_df[["supplier_id", "supplier_name", "state", "category_focus"]]
    materials_public = materials_df[["material_id", "material_name", "category", "uom", "std_lead_days"]]

    suppliers_public.to_csv(output_dir / "suppliers.csv", index=False)
    materials_public.to_csv(output_dir / "materials.csv", index=False)
    market_df.to_csv(output_dir / "market_indices.csv", index=False)
    po_df.to_csv(output_dir / "purchase_orders.csv", index=False)
    grn_df.to_csv(output_dir / "grn_receipts.csv", index=False)

    db_path = output_dir / "procurement.db"
    if db_path.exists():
        db_path.unlink()

    with sqlite3.connect(db_path) as conn:
        conn.executescript(
            """
            CREATE TABLE suppliers (
                supplier_id TEXT PRIMARY KEY,
                supplier_name TEXT NOT NULL,
                state TEXT NOT NULL,
                category_focus TEXT NOT NULL
            );
            CREATE TABLE materials (
                material_id TEXT PRIMARY KEY,
                material_name TEXT NOT NULL,
                category TEXT NOT NULL,
                uom TEXT NOT NULL,
                std_lead_days INTEGER NOT NULL
            );
            CREATE TABLE market_indices (
                material_id TEXT NOT NULL,
                year_month TEXT NOT NULL,
                market_index_rate REAL NOT NULL,
                PRIMARY KEY (material_id, year_month),
                FOREIGN KEY (material_id) REFERENCES materials(material_id)
            );
            CREATE TABLE purchase_orders (
                po_id TEXT PRIMARY KEY,
                po_date TEXT NOT NULL,
                year_month TEXT NOT NULL,
                supplier_id TEXT NOT NULL,
                material_id TEXT NOT NULL,
                ordered_qty INTEGER NOT NULL,
                po_unit_rate REAL NOT NULL,
                promised_date TEXT NOT NULL,
                FOREIGN KEY (supplier_id) REFERENCES suppliers(supplier_id),
                FOREIGN KEY (material_id) REFERENCES materials(material_id)
            );
            CREATE TABLE grn_receipts (
                grn_id TEXT PRIMARY KEY,
                po_id TEXT NOT NULL UNIQUE,
                receipt_date TEXT NOT NULL,
                received_qty INTEGER NOT NULL,
                accepted_qty INTEGER NOT NULL,
                rejected_qty INTEGER NOT NULL,
                FOREIGN KEY (po_id) REFERENCES purchase_orders(po_id)
            );
            CREATE INDEX idx_po_month ON purchase_orders(year_month);
            CREATE INDEX idx_po_supplier ON purchase_orders(supplier_id);
            CREATE INDEX idx_po_material ON purchase_orders(material_id);
            CREATE INDEX idx_grn_po ON grn_receipts(po_id);
            """
        )
        suppliers_public.to_sql("suppliers", conn, if_exists="append", index=False)
        materials_public.to_sql("materials", conn, if_exists="append", index=False)
        market_df.to_sql("market_indices", conn, if_exists="append", index=False)
        po_df.to_sql("purchase_orders", conn, if_exists="append", index=False)
        grn_df.to_sql("grn_receipts", conn, if_exists="append", index=False)

    return db_path


if __name__ == "__main__":
    path = generate_dataset()
    print(f"Generated procurement ledger database at {path}")
