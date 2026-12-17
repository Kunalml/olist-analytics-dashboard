"""Sellers & Categories: concentration (Pareto) of revenue and late orders, category table."""
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from common import BLUE, GREY, RED, empty_guard, get_filters, how_to_read, orders_view, seller_view

st.title("Sellers & Categories")
f = get_filters()
sv = seller_view(f)
empty_guard(sv)

# ------------------------------------------------------------------- Pareto
st.subheader("How concentrated are revenue and late orders?")


def pareto(values: pd.Series, title: str, color: str, unit: str):
    """Cumulative share of `values` when sellers are ranked from biggest to smallest.
    x-axis is the share of sellers so the two charts are directly comparable."""
    v = values.sort_values(ascending=False).to_numpy()
    cum = np.cumsum(v) / v.sum()
    x = 100 * np.arange(1, len(v) + 1) / len(v)
    n50 = int(np.searchsorted(cum, .5) + 1)
    n80 = int(np.searchsorted(cum, .8) + 1)
    fig = go.Figure(go.Scatter(x=np.r_[0, x], y=np.r_[0, 100 * cum], mode="lines", line=dict(color=color)))
    fig.add_hline(y=80, line_dash="dot", line_color=GREY)
    fig.add_hline(y=50, line_dash="dot", line_color=GREY)
    fig.update_layout(title=title, xaxis_title="Sellers, ranked biggest first (% of sellers)",
                      yaxis_title=f"Cumulative share of {unit} (%)", margin=dict(t=50, b=10), height=380)
    return fig, n50, n80, len(v)


# Revenue is summed over every non-canceled order a seller took part in.
rev = sv[sv["status"] != "canceled"].groupby("seller_id")["revenue"].sum()
rev = rev[rev > 0]
# Late orders: only sellers that have delivered orders are in the denominator,
# so "x% of sellers" means "x% of sellers who could have been late".
dl = sv[sv["status"].isin(["on_time", "late"])]
late = dl[dl["status"] == "late"].groupby("seller_id")["pairs"].sum()
late = late.reindex(dl["seller_id"].unique(), fill_value=0)

left, right = st.columns(2)
with left:
    fig, n50, n80, n = pareto(rev, "Pareto of revenue by seller", BLUE, "revenue")
    st.plotly_chart(fig, use_container_width=True)
    how_to_read(f"the curve shows how much revenue the top sellers bring. Here {n50} sellers ({100*n50/n:.1f}%) "
                f"make 50% of revenue and {n80} ({100*n80/n:.1f}%) make 80%, out of {n:,} sellers. "
                "The dotted lines mark 50% and 80%.")
with right:
    if late.sum() == 0:
        st.info("No late orders under the current filters.")
    else:
        fig, n50, n80, n = pareto(late, "Pareto of late orders by seller", RED, "late orders")
        st.plotly_chart(fig, use_container_width=True)
        how_to_read(f"{n50} sellers ({100*n50/n:.1f}%) cause 50% of late orders and {n80} ({100*n80/n:.1f}%) cause 80%, "
                    f"out of {n:,} sellers with delivered orders. Counts are order-seller pairs "
                    "(a late order with 2 sellers counts for both).")

# ------------------------------------------------------------ category table
st.divider()
st.subheader("Category performance")
cat = orders_view(f, keep_category=True)
cat = cat[cat["status"] != "canceled"]
if cat.empty:
    st.info("No orders match the current filters.")
    st.stop()


def agg(g: pd.DataFrame) -> pd.Series:
    d = g[g["status"].isin(["on_time", "late"])]
    return pd.Series({
        "orders": g["orders"].sum(),
        "revenue": g["revenue"].sum(),
        "on_time_pct": 100 * d.loc[d["status"] == "on_time", "orders"].sum() / d["orders"].sum() if d["orders"].sum() else np.nan,
        "avg_review": g["review_sum"].sum() / g["review_n"].sum() if g["review_n"].sum() else np.nan,
    })


tbl = cat.groupby("category").apply(agg, include_groups=False).reset_index()
tbl["avg_order_value"] = tbl["revenue"] / tbl["orders"]
tbl["revenue_share_pct"] = 100 * tbl["revenue"] / tbl["revenue"].sum()
tbl = tbl.sort_values("revenue", ascending=False)

q = st.text_input("Search category", placeholder="e.g. bed, health, toys")
shown = tbl[tbl["category"].str.contains(q.strip(), case=False, regex=False)] if q.strip() else tbl
st.dataframe(
    shown[["category", "orders", "revenue", "revenue_share_pct", "avg_order_value", "on_time_pct", "avg_review"]],
    hide_index=True, use_container_width=True, height=420,
    column_config={
        "category": "Category",
        "orders": st.column_config.NumberColumn("Orders", format="%d"),
        "revenue": st.column_config.NumberColumn("Revenue (BRL)", format="%.0f"),
        "revenue_share_pct": st.column_config.NumberColumn("Revenue share %", format="%.1f"),
        "avg_order_value": st.column_config.NumberColumn("Revenue / order (BRL)", format="%.2f"),
        "on_time_pct": st.column_config.NumberColumn("On time %", format="%.1f"),
        "avg_review": st.column_config.NumberColumn("Avg review", format="%.2f"),
    })
how_to_read("click a column header to sort. An order with items from 2 categories is counted in both, "
            "so category orders add up to slightly more than total orders; revenue adds up exactly. "
            "Revenue / order is revenue of that category's items divided by orders containing it.")
