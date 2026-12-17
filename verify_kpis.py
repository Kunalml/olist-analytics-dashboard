"""verify_kpis.py - independent check of the dashboard numbers.

Recomputes headline KPIs straight from the raw CSVs with plain pandas (a different
code path from prep_data.py's DuckDB SQL) and from app_data/ (what the app shows).
Run:  python verify_kpis.py
"""
from pathlib import Path

import pandas as pd

RAW = Path(__file__).parent.parent / "olist-sql" / "data"
o = pd.read_csv(RAW / "olist_orders_dataset.csv",
                parse_dates=["order_purchase_timestamp", "order_delivered_customer_date", "order_estimated_delivery_date"])
it = pd.read_csv(RAW / "olist_order_items_dataset.csv")
rv = pd.read_csv(RAW / "olist_order_reviews_dataset.csv", parse_dates=["review_answer_timestamp"])
rv = rv.sort_values(["review_answer_timestamp", "review_id"], ascending=[False, True]).drop_duplicates("order_id")

rev = (it["price"] + it["freight_value"]).groupby(it["order_id"]).sum().rename("revenue")
o = o.join(rev, on="order_id").merge(rv[["order_id", "review_score"]], on="order_id", how="left")
o["revenue"] = o["revenue"].fillna(0)
ok = o[~o["order_status"].isin(["canceled", "unavailable"])]
dl = ok[(ok["order_status"] == "delivered") & ok["order_delivered_customer_date"].notna()].copy()
dl["late"] = dl["order_delivered_customer_date"].dt.normalize() > dl["order_estimated_delivery_date"].dt.normalize()
dl["days"] = (dl["order_delivered_customer_date"] - dl["order_purchase_timestamp"]).dt.total_seconds() / 86400

print("all orders                 ", len(o))
print("non-canceled orders        ", len(ok))
print("revenue (price+freight)    ", round(ok["revenue"].sum()))
print("AOV                        ", round(ok["revenue"].sum() / len(ok), 2))
print("on-time %                  ", round(100 * (~dl["late"]).mean(), 3), "of", len(dl))
print("avg delivery days          ", round(dl["days"].mean(), 2))
print("avg review (non-canceled)  ", round(ok["review_score"].mean(), 3))
print("avg review late / on time  ", round(dl[dl.late]["review_score"].mean(), 2), "/", round(dl[~dl.late]["review_score"].mean(), 2))
aug = ok[(ok["order_purchase_timestamp"] >= "2018-08-01") & (ok["order_purchase_timestamp"] < "2018-09-01")]
print("Aug 2018 orders / revenue  ", len(aug), round(aug["revenue"].sum()))

# the same from app_data (what the app reads)
d = pd.read_parquet(Path(__file__).parent / "app_data" / "fact_daily.parquet")
n = d[d.status != "canceled"]
print("--- app_data ---")
print("non-canceled orders        ", n.orders.sum(), "| revenue", round(n.revenue.sum()))
