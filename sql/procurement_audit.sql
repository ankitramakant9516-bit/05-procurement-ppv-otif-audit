-- Procurement Cost-Variance (PPV) & Supplier OTIF Risk Audit Queries (SQLite)
-- Positive PPV = unfavorable price variance (actual PO rate exceeds market benchmark).
-- In-Full tolerance follows standard 2% industrial weighbridge/count variance (accepted_qty >= 0.98 * ordered_qty).

-- @name: po_audit_lines
WITH po_base AS (
    SELECT
        po.po_id,
        po.po_date,
        po.year_month,
        po.supplier_id,
        s.supplier_name,
        s.state AS supplier_state,
        po.material_id,
        m.material_name,
        m.category,
        m.uom,
        po.ordered_qty,
        g.received_qty,
        g.accepted_qty,
        g.rejected_qty,
        po.po_unit_rate,
        mi.market_index_rate,
        po.promised_date,
        g.receipt_date,
        CAST(JULIANDAY(g.receipt_date) - JULIANDAY(po.promised_date) AS INTEGER) AS delay_days,
        ROUND(g.received_qty * po.po_unit_rate, 2) AS actual_spend,
        ROUND(g.received_qty * mi.market_index_rate, 2) AS benchmark_spend,
        ROUND((po.po_unit_rate - mi.market_index_rate) * g.received_qty, 2) AS ppv_inr,
        ROUND((po.po_unit_rate - mi.market_index_rate) / mi.market_index_rate, 6) AS ppv_pct,
        CASE WHEN g.receipt_date <= po.promised_date THEN 1 ELSE 0 END AS is_on_time,
        CASE WHEN g.accepted_qty >= po.ordered_qty * 0.98 THEN 1 ELSE 0 END AS is_in_full
    FROM purchase_orders po
    INNER JOIN grn_receipts g ON g.po_id = po.po_id
    INNER JOIN suppliers s ON s.supplier_id = po.supplier_id
    INNER JOIN materials m ON m.material_id = po.material_id
    INNER JOIN market_indices mi
        ON mi.material_id = po.material_id
        AND mi.year_month = po.year_month
)
SELECT
    *,
    (is_on_time * is_in_full) AS is_otif,
    CASE WHEN ppv_inr > 0 THEN ppv_inr ELSE 0.0 END AS unfavorable_ppv_inr
FROM po_base
ORDER BY po_date, po_id;

-- @name: supplier_scorecard
WITH po_metrics AS (
    SELECT
        po.supplier_id,
        s.supplier_name,
        s.state AS supplier_state,
        s.category_focus,
        g.received_qty * po.po_unit_rate AS actual_spend,
        g.received_qty * mi.market_index_rate AS benchmark_spend,
        (po.po_unit_rate - mi.market_index_rate) * g.received_qty AS ppv_inr,
        MAX(0.0, (po.po_unit_rate - mi.market_index_rate) * g.received_qty) AS unfavorable_ppv_inr,
        CAST(JULIANDAY(g.receipt_date) - JULIANDAY(po.promised_date) AS REAL) AS delay_days,
        CASE WHEN g.receipt_date <= po.promised_date THEN 1.0 ELSE 0.0 END AS is_on_time,
        CASE WHEN g.accepted_qty >= po.ordered_qty * 0.98 THEN 1.0 ELSE 0.0 END AS is_in_full,
        g.rejected_qty,
        g.received_qty
    FROM purchase_orders po
    INNER JOIN grn_receipts g ON g.po_id = po.po_id
    INNER JOIN suppliers s ON s.supplier_id = po.supplier_id
    INNER JOIN market_indices mi
        ON mi.material_id = po.material_id
        AND mi.year_month = po.year_month
),
agg AS (
    SELECT
        supplier_id,
        supplier_name,
        supplier_state,
        category_focus,
        COUNT(*) AS po_count,
        ROUND(SUM(actual_spend), 2) AS total_spend_inr,
        ROUND(SUM(benchmark_spend), 2) AS benchmark_spend_inr,
        ROUND(SUM(ppv_inr), 2) AS net_ppv_inr,
        ROUND(SUM(unfavorable_ppv_inr), 2) AS unfavorable_ppv_inr,
        ROUND(SUM(ppv_inr) / NULLIF(SUM(benchmark_spend), 0), 6) AS net_ppv_pct,
        ROUND(AVG(is_on_time), 4) AS on_time_pct,
        ROUND(AVG(is_in_full), 4) AS in_full_pct,
        ROUND(AVG(is_on_time * is_in_full), 4) AS otif_pct,
        ROUND(AVG(CASE WHEN delay_days > 0 THEN delay_days ELSE 0.0 END), 2) AS avg_late_days,
        CAST(MAX(delay_days) AS INTEGER) AS max_delay_days,
        ROUND(SUM(rejected_qty) * 1.0 / NULLIF(SUM(received_qty), 0), 5) AS rejection_rate
    FROM po_metrics
    GROUP BY supplier_id, supplier_name, supplier_state, category_focus
),
scored AS (
    SELECT
        *,
        ROUND(total_spend_inr / SUM(total_spend_inr) OVER (), 5) AS spend_share,
        -- Composite Risk Score (0-100): 40% OTIF shortfall + 35% unfavorable price premium + 15% delay + 10% quality rejection
        ROUND(
            MIN(100.0,
                40.0 * (1.0 - otif_pct)
                + 35.0 * MIN(1.0, MAX(0.0, net_ppv_pct) / 0.10)
                + 15.0 * MIN(1.0, avg_late_days / 6.0)
                + 10.0 * MIN(1.0, rejection_rate / 0.03)
            ),
            2
        ) AS composite_risk_score
    FROM agg
)
SELECT
    *,
    RANK() OVER (ORDER BY composite_risk_score DESC) AS risk_rank,
    CASE
        WHEN composite_risk_score >= 55.0 THEN 'Critical'
        WHEN composite_risk_score >= 30.0 THEN 'Watch'
        ELSE 'Preferred'
    END AS risk_tier
FROM scored
ORDER BY composite_risk_score DESC, total_spend_inr DESC;

-- @name: monthly_ppv_trend
WITH monthly AS (
    SELECT
        po.year_month,
        COUNT(*) AS po_count,
        ROUND(SUM(g.received_qty * po.po_unit_rate), 2) AS total_spend_inr,
        ROUND(SUM(g.received_qty * mi.market_index_rate), 2) AS benchmark_spend_inr,
        ROUND(SUM((po.po_unit_rate - mi.market_index_rate) * g.received_qty), 2) AS net_ppv_inr,
        ROUND(SUM(MAX(0.0, (po.po_unit_rate - mi.market_index_rate) * g.received_qty)), 2) AS unfavorable_ppv_inr,
        ROUND(
            AVG(
                CASE
                    WHEN g.receipt_date <= po.promised_date
                     AND g.accepted_qty >= po.ordered_qty * 0.98 THEN 1.0
                    ELSE 0.0
                END
            ),
            4
        ) AS otif_pct
    FROM purchase_orders po
    INNER JOIN grn_receipts g ON g.po_id = po.po_id
    INNER JOIN market_indices mi
        ON mi.material_id = po.material_id
        AND mi.year_month = po.year_month
    GROUP BY po.year_month
)
SELECT
    year_month,
    po_count,
    total_spend_inr,
    benchmark_spend_inr,
    net_ppv_inr,
    unfavorable_ppv_inr,
    ROUND(net_ppv_inr / NULLIF(benchmark_spend_inr, 0), 5) AS net_ppv_pct,
    otif_pct,
    ROUND(net_ppv_inr - LAG(net_ppv_inr) OVER (ORDER BY year_month), 2) AS mom_ppv_delta_inr,
    ROUND(
        SUM(net_ppv_inr) OVER (
            ORDER BY year_month
            ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
        ),
        2
    ) AS cumulative_ytd_ppv_inr
FROM monthly
ORDER BY year_month;

-- @name: sku_leakage_pareto
WITH sku_agg AS (
    SELECT
        m.material_id,
        m.material_name,
        m.category,
        m.uom,
        COUNT(*) AS po_count,
        SUM(g.received_qty) AS total_received_qty,
        ROUND(SUM(g.received_qty * po.po_unit_rate), 2) AS total_spend_inr,
        ROUND(SUM((po.po_unit_rate - mi.market_index_rate) * g.received_qty), 2) AS net_ppv_inr,
        ROUND(SUM(MAX(0.0, (po.po_unit_rate - mi.market_index_rate) * g.received_qty)), 2) AS unfavorable_ppv_inr,
        ROUND(
            SUM((po.po_unit_rate - mi.market_index_rate) * g.received_qty)
            / NULLIF(SUM(g.received_qty * mi.market_index_rate), 0),
            5
        ) AS net_ppv_pct,
        ROUND(
            AVG(
                CASE
                    WHEN g.receipt_date <= po.promised_date
                     AND g.accepted_qty >= po.ordered_qty * 0.98 THEN 1.0
                    ELSE 0.0
                END
            ),
            4
        ) AS otif_pct
    FROM purchase_orders po
    INNER JOIN grn_receipts g ON g.po_id = po.po_id
    INNER JOIN materials m ON m.material_id = po.material_id
    INNER JOIN market_indices mi
        ON mi.material_id = po.material_id
        AND mi.year_month = po.year_month
    GROUP BY m.material_id, m.material_name, m.category, m.uom
)
SELECT
    *,
    RANK() OVER (ORDER BY unfavorable_ppv_inr DESC) AS leakage_rank,
    ROUND(
        unfavorable_ppv_inr / NULLIF(SUM(unfavorable_ppv_inr) OVER (), 0),
        5
    ) AS leakage_share,
    ROUND(
        SUM(unfavorable_ppv_inr) OVER (
            ORDER BY unfavorable_ppv_inr DESC, material_id ASC
            ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
        ) / NULLIF(SUM(unfavorable_ppv_inr) OVER (), 0),
        5
    ) AS cumulative_leakage_share
FROM sku_agg
ORDER BY unfavorable_ppv_inr DESC, material_id ASC;

-- @name: lead_time_delay_buckets
WITH delays AS (
    SELECT
        po.po_id,
        g.received_qty * po.po_unit_rate AS actual_spend,
        CAST(JULIANDAY(g.receipt_date) - JULIANDAY(po.promised_date) AS INTEGER) AS delay_days
    FROM purchase_orders po
    INNER JOIN grn_receipts g ON g.po_id = po.po_id
),
bucketed AS (
    SELECT
        CASE
            WHEN delay_days <= 0 THEN 'On-Time / Early'
            WHEN delay_days BETWEEN 1 AND 3 THEN '1-3 Days Late'
            WHEN delay_days BETWEEN 4 AND 7 THEN '4-7 Days Late'
            WHEN delay_days BETWEEN 8 AND 14 THEN '8-14 Days Late'
            ELSE '>14 Days Late'
        END AS delay_bucket,
        CASE
            WHEN delay_days <= 0 THEN 1
            WHEN delay_days BETWEEN 1 AND 3 THEN 2
            WHEN delay_days BETWEEN 4 AND 7 THEN 3
            WHEN delay_days BETWEEN 8 AND 14 THEN 4
            ELSE 5
        END AS sort_order,
        actual_spend
    FROM delays
)
SELECT
    delay_bucket,
    COUNT(*) AS po_count,
    ROUND(COUNT(*) * 1.0 / SUM(COUNT(*)) OVER (), 4) AS po_share,
    ROUND(SUM(actual_spend), 2) AS spend_inr
FROM bucketed
GROUP BY delay_bucket, sort_order
ORDER BY sort_order;
