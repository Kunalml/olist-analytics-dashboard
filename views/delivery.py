"""Delivery & Reviews: on-time trend, effect of lateness on reviews, delivery time by state, worst sellers."""
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from common import (BLUE, GREY, RED, empty_guard, get_filters, how_to_read, kpis, load,
                    orders_view, seller_view, _apply)

st.title("Delivery & Reviews")
st.caption("On time = delivered date <= estimated date, compared at DATE level (a parcel arriving at "
           "15:00 on the promised day is on time). Population: delivered orders with a known delivery date. "
           "Orders are dated by purchase date.")

f = get_filters()
df = orders_view(f)
empty_guard(df)
k = kpis(df)
c1, c2, c3 = st.columns(3)
c1.metric("On-time delivery", f"{100 * k['on_time']:.2f}%")
c2.metric("Avg delivery time (days)", f"{k['avg_days']:.2f}")
late = df[df["status"] == "late"]
c3.metric("Avg days late (late orders)", f"{late['days_late_sum'].sum() / late['orders'].sum():.2f}")
how_to_read("computed over the filters on the left, from delivered orders only.")

# ---------------------------------------------------------------- rolling 30d
st.divider()
deliv = df[df["status"].isin(["on_time", "late"])]
daily = deliv.pivot_table(index="day", columns="status", values="orders", aggfunc="sum", fill_value=0)
daily = daily.reindex(pd.date_range(daily.index.min(), daily.index.max()), fill_value=0)
# Reindex to EVERY calendar day first, then roll 30 rows: rows == days now, so the
# window is exactly 30 calendar days (rolling over only days that have orders
# would stretch the window across gaps).
win = daily.rolling(30, min_periods=1).sum()
win["n"] = win["on_time"] + win["late"]
win["rate"] = win["on_time"] / win["n"]   # sum/sum, volume weighted
# Hide windows with fewer than 100 orders (the 2016 start-up months): a rate on a
# handful of orders is noise and would dominate the "lowest point".
win = win[win["n"] >= 100]
if win.empty:
    st.info("Fewer than 100 delivered orders in any 30-day window under these filters; widen them to see the trend.")
else:
    fig = go.Figure(go.Scatter(x=win.index, y=100 * win["rate"], mode="lines", line=dict(color=BLUE)))
    fig.update_layout(title="On-time delivery rate, rolling 30 days", yaxis_title="On-time orders (%)",
                      xaxis_title="Purchase date", margin=dict(t=50, b=10), height=380)
    st.plotly_chart(fig, use_container_width=True)
    low = win["rate"].idxmin()
    how_to_read(f"each point = share of orders bought in the previous 30 days that arrived on time (shown once the window has 100+ orders). "
                f"Lowest point in this selection: {100 * win['rate'].min():.2f}% on {low:%d %b %Y}. "
                "The final weeks look better than reality: slow parcels had not arrived yet.")

# ---------------------------------------------------------- reviews late/on time
st.divider()
left, right = st.columns(2)
rv = (deliv.groupby("status")[["review_sum", "review_n", "low_review_n"]].sum()
      .reindex(["on_time", "late"]))
rv["avg"] = rv["review_sum"] / rv["review_n"]
rv["low_share"] = rv["low_review_n"] / rv["review_n"]
names = {"on_time": "On time", "late": "Late"}
with left:
    fig = go.Figure(go.Bar(x=[names[i] for i in rv.index], y=rv["avg"], marker_color=[BLUE, RED],
                           text=rv["avg"].round(2), textposition="outside"))
    fig.update_layout(title="Average review score", yaxis=dict(title="Stars (1-5)", range=[0, 5]),
                      margin=dict(t=50, b=10), height=360)
    st.plotly_chart(fig, use_container_width=True)
    how_to_read("average stars given to delivered orders, split by whether they arrived late.")
with right:
    fig = go.Figure(go.Bar(x=[names[i] for i in rv.index], y=100 * rv["low_share"], marker_color=[BLUE, RED],
                           text=(100 * rv["low_share"]).round(1).astype(str) + "%", textposition="outside"))
    fig.update_layout(title="Share of 1-2 star reviews", yaxis=dict(title="% of reviews", range=[0, 100]),
                      margin=dict(t=50, b=10), height=360)
    st.plotly_chart(fig, use_container_width=True)
    how_to_read("share of reviews that are 1 or 2 stars. This is an association, not proof that lateness "
                "alone causes bad reviews.")

# ------------------------------------------------------ delivery days by state
st.divider()
hist = _apply(load("delivery_hist"), f, use_cat=False)   # no category dimension in this table
if hist.empty:
    st.info("No delivered orders for the delivery-time chart.")
else:
    def pct_days(g: pd.DataFrame, q: float) -> float:
        """Weighted percentile from a histogram: first day-bin where the cumulative share reaches q."""
        g = g.groupby("days_bin")["orders"].sum().sort_index()
        return g.index[np.searchsorted(g.cumsum().values / g.sum(), q)]

    st_tbl = (hist.groupby("state")
              .apply(lambda g: pd.Series({"p50": pct_days(g, .5), "p90": pct_days(g, .9),
                                          "orders": g["orders"].sum()}), include_groups=False)
              .sort_values("p50"))
    fig = go.Figure()
    fig.add_bar(y=st_tbl.index, x=st_tbl["p50"], orientation="h", name="Median (p50)", marker_color=BLUE)
    fig.add_scatter(y=st_tbl.index, x=st_tbl["p90"], mode="markers", name="Slowest 10% start here (p90)",
                    marker=dict(color=RED, size=9, symbol="diamond"))
    fig.update_layout(title="Delivery time by customer state", xaxis_title="Days from purchase to delivery",
                      yaxis_title="State", height=max(400, 22 * len(st_tbl) + 120), margin=dict(t=90, b=10),
                      legend=dict(orientation="h", y=1.04))
    st.plotly_chart(fig, use_container_width=True)
    how_to_read("blue bar = half of the orders arrive within this many days; red diamond = 9 in 10 arrive within this many. "
                "Whole days (rounded down). Far-away northern states wait several times longer than Sao Paulo (SP). "
                "The category filter does not apply here.")

# ----------------------------------------------------------------- worst sellers
st.divider()
st.subheader("Worst sellers by late rate")
sv = seller_view(f)
sv = sv[sv["status"].isin(["on_time", "late"])]
min_n = st.slider("Minimum delivered orders per seller", 20, 300, 100, step=10,
                  help="A seller with 2 orders and 1 late has a 50% rate that means nothing. "
                       "Raising the minimum keeps only sellers with enough volume to trust the rate.")
sellers = (sv.groupby(["seller_id", "seller_state"])
           .apply(lambda g: pd.Series({"delivered_orders": g["pairs"].sum(),
                                       "late_orders": g.loc[g["status"] == "late", "pairs"].sum()}),
                  include_groups=False).reset_index())
sellers = sellers[sellers["delivered_orders"] >= min_n]
sellers["late_rate_pct"] = 100 * sellers["late_orders"] / sellers["delivered_orders"]
sellers["seller"] = sellers["seller_id"].str[:8]    # short id: enough to tell sellers apart
worst = sellers.sort_values("late_rate_pct", ascending=False).head(10)
if worst.empty:
    st.info("No seller has that many delivered orders under the current filters. Lower the minimum.")
else:
    fig = go.Figure(go.Bar(y=worst["seller"], x=worst["late_rate_pct"], orientation="h", marker_color=RED,
                           text=worst["late_rate_pct"].round(1).astype(str) + "%", textposition="outside"))
    fig.update_layout(title=f"Top 10 sellers by late rate ({len(sellers)} sellers with >= {min_n} orders)",
                      xaxis_title="Late orders (% of delivered)", yaxis=dict(autorange="reversed", title="Seller (id prefix)"),
                      margin=dict(t=50, b=10), height=420)
    st.plotly_chart(fig, use_container_width=True)
    how_to_read("each bar is a seller's share of delivered orders that arrived late. "
                "Orders with several sellers count as late for each of them (we cannot tell which parcel was late).")
    st.dataframe(worst[["seller", "seller_state", "delivered_orders", "late_orders", "late_rate_pct"]]
                 .rename(columns={"seller_state": "state"}),
                 hide_index=True, use_container_width=True,
                 column_config={"late_rate_pct": st.column_config.NumberColumn("late %", format="%.2f")})
