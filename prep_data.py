"""prep_data.py - build the small Parquet files the dashboard reads.

Run once on a machine that has the big raw CSVs:
    python prep_data.py

WHY this script exists: the raw Olist CSVs are ~100 MB and the app would have
to re-join five tables on every page load. Streamlit Community Cloud has
limited RAM and no access to my laptop's files. So all heavy work happens here,
once, and the app only reads a few small aggregated files from app_data/.

The order-level definitions are reused from olist-sql/sql/02_fact_orders.sql
(already reconciled against the source tables):
  * one row per order BEFORE joining (children are aggregated first), so
    nothing is multiplied by join fan-out;
  * review = the most recently answered review of the order;
  * late = date(delivered) > date(estimated), compared at DATE level;
  * "delivered" = status 'delivered' AND a known delivery date.
"""
from pathlib import Path

import duckdb
import pandas as pd

HERE = Path(__file__).parent
OLIST = HERE.parent / "olist-sql" / "data"
CLV_CSV = HERE.parent / "clv-rfm" / "outputs" / "customers_clv.csv"
OUT = HERE / "app_data"
OUT.mkdir(exist_ok=True)

con = duckdb.connect()  # in-memory; nothing is written except the final Parquet files


def csv(name: str) -> str:
    """Read a CSV with every column as text; we cast explicitly below.
    Why all_varchar: auto-detection can guess types differently per file
    version, explicit casts make the script predictable."""
    return f"read_csv('{(OLIST / name).as_posix()}', header=true, all_varchar=true)"


# --------------------------------------------------------------------------
# 1. Order-level fact table (one row per order) - same logic as 02_fact_orders
# --------------------------------------------------------------------------
con.execute(f"""
CREATE TABLE fact_orders AS
WITH items AS (          -- items -> 1 row per order
    SELECT order_id,
           SUM(CAST(price AS DOUBLE) + CAST(freight_value AS DOUBLE)) AS revenue
    FROM {csv('olist_order_items_dataset.csv')}
    GROUP BY order_id
),
review AS (              -- reviews -> 1 row per order (latest answered)
    SELECT order_id, CAST(review_score AS INTEGER) AS review_score
    FROM (SELECT *, ROW_NUMBER() OVER (
                 PARTITION BY order_id
                 ORDER BY CAST(review_answer_timestamp AS TIMESTAMP) DESC, review_id) AS rn
          FROM {csv('olist_order_reviews_dataset.csv')})
    WHERE rn = 1
),
base AS (
    SELECT o.order_id,
           c.customer_state AS state,
           CAST(o.order_purchase_timestamp AS TIMESTAMP)        AS purchased,
           CAST(o.order_delivered_customer_date AS TIMESTAMP)   AS delivered,
           CAST(o.order_estimated_delivery_date AS TIMESTAMP)   AS estimated,
           o.order_status
    FROM {csv('olist_orders_dataset.csv')} o
    LEFT JOIN {csv('olist_customers_dataset.csv')} c USING (customer_id)
)
SELECT b.order_id, b.state,
       CAST(b.purchased AS DATE) AS day,
       -- one mutually exclusive status per order; the app derives every
       -- rate from these counts, so they must not overlap
       CASE WHEN b.order_status IN ('canceled', 'unavailable') THEN 'canceled'
            WHEN b.order_status = 'delivered' AND b.delivered IS NOT NULL
                 AND CAST(b.delivered AS DATE) >  CAST(b.estimated AS DATE) THEN 'late'
            WHEN b.order_status = 'delivered' AND b.delivered IS NOT NULL THEN 'on_time'
            ELSE 'in_progress' END AS status,
       -- delivery time in days (fractional); NULL unless delivered
       CASE WHEN b.order_status = 'delivered' AND b.delivered IS NOT NULL
            THEN epoch(b.delivered - b.purchased) / 86400.0 END AS delivery_days,
       -- whole days after the estimated date; only used for late orders
       CASE WHEN b.order_status = 'delivered' AND b.delivered IS NOT NULL
            THEN date_diff('day', CAST(b.estimated AS DATE), CAST(b.delivered AS DATE)) END AS days_late,
       COALESCE(i.revenue, 0) AS revenue,
       r.review_score
FROM base b
LEFT JOIN items  i USING (order_id)
LEFT JOIN review r USING (order_id)
""")

# --------------------------------------------------------------------------
# 2. Item-level helper: category + seller per (order, seller, category)
# --------------------------------------------------------------------------
con.execute(f"""
CREATE TABLE order_parts AS     -- grain: (order, seller, category); revenue summed
SELECT i.order_id, i.seller_id, s.seller_state,
       COALESCE(t.product_category_name_english, p.product_category_name, 'unknown') AS category,
       SUM(CAST(i.price AS DOUBLE) + CAST(i.freight_value AS DOUBLE)) AS revenue
FROM {csv('olist_order_items_dataset.csv')} i
LEFT JOIN {csv('olist_products_dataset.csv')} p USING (product_id)
LEFT JOIN {csv('product_category_name_translation.csv')} t USING (product_category_name)
LEFT JOIN {csv('olist_sellers_dataset.csv')} s USING (seller_id)
GROUP BY ALL
""")

# Shared aggregate columns. Everything is a SUM or COUNT so the app can add
# rows together after filtering and then divide (a rate = sum / sum, never an
# average of rates).
AGG = """
    COUNT(*)                                   AS orders,
    SUM(revenue)                               AS revenue,
    SUM(delivery_days)                         AS delivery_days_sum,
    SUM(CASE WHEN status = 'late' THEN days_late END) AS days_late_sum,
    COUNT(review_score)                        AS review_n,
    COALESCE(SUM(review_score), 0)             AS review_sum,
    COUNT(*) FILTER (WHERE review_score <= 2)  AS low_review_n
"""

tables = {}

# A. day x state x status: powers Overview + Delivery & Reviews (exact)
tables["fact_daily"] = f"""
    SELECT day, state, status, {AGG} FROM fact_orders GROUP BY ALL"""

# B. same plus category: used only when the user filters categories.
#    An order with items from 2 categories appears once per category.
tables["fact_daily_cat"] = f"""
    SELECT f.day, f.state, f.status, c.category,
           COUNT(*) AS orders, SUM(c.revenue) AS revenue,
           SUM(f.delivery_days) AS delivery_days_sum,
           SUM(CASE WHEN f.status = 'late' THEN f.days_late END) AS days_late_sum,
           COUNT(f.review_score) AS review_n,
           COALESCE(SUM(f.review_score), 0) AS review_sum,
           COUNT(*) FILTER (WHERE f.review_score <= 2) AS low_review_n
    FROM fact_orders f
    JOIN (SELECT order_id, category, SUM(revenue) AS revenue
          FROM order_parts GROUP BY ALL) c USING (order_id)
    GROUP BY ALL"""

# C. day x state x status x seller: seller Pareto / worst sellers (pairs)
tables["seller_daily"] = """
    SELECT f.day, f.state, f.status, p.seller_id, p.seller_state,
           COUNT(*) AS pairs, SUM(p.revenue) AS revenue
    FROM fact_orders f
    JOIN (SELECT order_id, seller_id, seller_state, SUM(revenue) AS revenue
          FROM order_parts GROUP BY ALL) p USING (order_id)
    GROUP BY ALL"""

# D. same as C plus category (used when categories are filtered)
tables["seller_daily_cat"] = """
    SELECT f.day, f.state, f.status, p.seller_id, p.seller_state, p.category,
           COUNT(*) AS pairs, SUM(p.revenue) AS revenue
    FROM fact_orders f JOIN order_parts p USING (order_id)
    GROUP BY ALL"""

# E. delivery-time histogram: whole days, capped at 60 ("60+")
tables["delivery_hist"] = """
    SELECT day, state, CAST(LEAST(FLOOR(delivery_days), 60) AS INTEGER) AS days_bin,
           COUNT(*) AS orders
    FROM fact_orders WHERE delivery_days IS NOT NULL GROUP BY ALL"""

for name, sql in tables.items():
    df = con.execute(sql).df()
    # sort + zstd = small files; sorting groups equal values so they compress well
    df = df.sort_values(list(df.columns[:3])).reset_index(drop=True)
    df.to_parquet(OUT / f"{name}.parquet", compression="zstd", index=False)
    print(f"{name:18s} {len(df):>8,d} rows")

# --------------------------------------------------------------------------
# 3. Customer value (UCI Online Retail) - keep only the columns the app uses
# --------------------------------------------------------------------------
cols = ["customer_id", "rfm_segment", "clv_12m", "p_alive", "repeat_purchase_days",
        "recency_days", "n_invoices", "total_revenue"]
clv = pd.read_csv(CLV_CSV, usecols=cols)
# p_alive of a one-time buyer is 1 by construction of BG/NBD (see clv-rfm RESULTS
# caveat 7), so blank it out here; the app then cannot misuse it by accident.
clv["p_alive_valid"] = clv["repeat_purchase_days"] > 0
clv.loc[~clv["p_alive_valid"], "p_alive"] = float("nan")
clv.to_parquet(OUT / "customers_clv.parquet", compression="zstd", index=False)
print(f"customers_clv      {len(clv):>8,d} rows")

total = sum(p.stat().st_size for p in OUT.glob("*.parquet"))
print(f"\napp_data total: {total / 1e6:.2f} MB")
