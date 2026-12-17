"""Overview: headline KPIs for one month (with month-over-month change) and trends."""
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from common import BLUE, RED, empty_guard, get_filters, how_to_read, kpis, orders_view

st.title("Overview: Olist marketplace")
st.caption("Brazilian e-commerce marketplace, orders placed Sep 2016 - Oct 2018. "
           "Canceled/unavailable orders are excluded from every number on this page.")

f = get_filters()
df = orders_view(f)
empty_guard(df)
df = df.assign(month=df["day"].dt.to_period("M").dt.to_timestamp())

# --- Month picker. Default = latest month with real volume (>= 30% of the busiest
# month), because the last months of the dataset are truncated and a delta against
# a 16-order month is noise.
by_month = df[df["status"] != "canceled"].groupby("month")["orders"].sum()
months = list(by_month.index)
full = by_month[by_month >= 0.3 * by_month.max()]   # relative, so it also works under a category filter
default_month = full.index[-1] if len(full) else months[-1]
label = lambda m: m.strftime("%b %Y")
chosen = st.selectbox("KPI month", months, index=months.index(default_month),
                      format_func=label, help="Delta compares with the previous calendar month.")
prev = chosen - pd.DateOffset(months=1)

cur = kpis(df[df["month"] == chosen])
old = kpis(df[df["month"] == prev]) if prev in months else None


def delta(key, pct=False, unit=""):
    """Relative change for volumes, percentage-point change for rates."""
    if old is None or pd.isna(old[key]) or old[key] == 0:
        return None
    if pct:  # rates: show the difference in percentage points
        return f"{100 * (cur[key] - old[key]):+.2f} pp"
    return f"{100 * (cur[key] / old[key] - 1):+.1f}%"


c1, c2, c3, c4, c5 = st.columns(5)
c1.metric("Orders", f"{cur['orders']:,.0f}", delta("orders"))
c2.metric("Revenue (BRL)", f"{cur['revenue']:,.0f}", delta("revenue"))
c3.metric("Avg order value (BRL)", f"{cur['aov']:,.2f}", delta("aov"))
c4.metric("On-time delivery", f"{100 * cur['on_time']:.2f}%", delta("on_time", pct=True))
c5.metric("Avg review (1-5)", f"{cur['review']:.2f}", None if old is None else f"{round(cur['review'] - old['review'], 2) + 0.0:+.2f}")
how_to_read(f"numbers are for {label(chosen)}; the small arrow compares with {label(prev)} "
            "(percent change for orders, revenue and AOV; percentage points for on-time; stars for reviews). "
            "Revenue = item price + freight; AOV = revenue / orders.")

tot = kpis(df)
st.markdown(
    f"**Whole selected period:** {tot['orders']:,.0f} orders, BRL {tot['revenue']:,.0f} revenue, "
    f"AOV BRL {tot['aov']:,.2f}, on-time {100 * tot['on_time']:.2f}%, avg review {tot['review']:.2f}."
)

# --- Trends
st.divider()
monthly = (df[df["status"] != "canceled"].groupby("month")[["orders", "revenue"]].sum().reset_index())
left, right = st.columns(2)
with left:
    fig = go.Figure(go.Bar(x=monthly["month"], y=monthly["revenue"], marker_color=BLUE))
    fig.update_layout(title="Monthly revenue", yaxis_title="Revenue (BRL)", xaxis_title="Purchase month",
                      margin=dict(t=50, b=10), height=360)
    st.plotly_chart(fig, use_container_width=True)
    how_to_read("each bar is one purchase month; height = item price + freight of non-canceled orders.")
with right:
    fig = go.Figure(go.Scatter(x=monthly["month"], y=monthly["orders"], mode="lines+markers",
                               line=dict(color=BLUE)))
    fig.update_layout(title="Monthly orders", yaxis_title="Orders (count)", xaxis_title="Purchase month",
                      margin=dict(t=50, b=10), height=360)
    st.plotly_chart(fig, use_container_width=True)
    how_to_read("one point per month; the spike is Nov 2017 (Black Friday). "
                "The last 1-2 months of the dataset are incomplete, so the line drops there.")
