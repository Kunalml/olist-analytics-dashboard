"""Customer Value: RFM segments and 12-month CLV for the UCI Online Retail II customers."""
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from common import BLUE, GREY, RED, how_to_read, load

st.title("Customer Value: UK online retailer")
st.caption("Different dataset from the other pages (UCI Online Retail II, Dec 2009 - Dec 2011, 5,852 identified customers, "
           "GBP), so the sidebar filters do not apply. CLV = expected revenue over the next 12 months from BG/NBD x "
           "Gamma-Gamma models (revenue, not profit).")

c = load("customers_clv")
top_n = int(np.ceil(0.10 * len(c)))
top10 = c.nlargest(top_n, "clv_12m")["clv_12m"].sum() / c["clv_12m"].sum()

m1, m2, m3, m4 = st.columns(4)
m1.metric("Customers", f"{len(c):,}")
m2.metric("Total 12-month CLV (GBP)", f"{c['clv_12m'].sum():,.0f}")
m3.metric("Median CLV (GBP)", f"{c['clv_12m'].median():,.0f}")
m4.metric("Top 10% customers' share of CLV", f"{100 * top10:.1f}%")
how_to_read("the top 10% of customers by predicted CLV hold this share of all predicted CLV. "
            "The median is far below the mean because a few customers are worth a lot.")

# ---------------------------------------------------------------- segments
st.divider()
seg = (c.groupby("rfm_segment")
       .agg(customers=("customer_id", "count"), revenue=("total_revenue", "sum"), clv=("clv_12m", "sum"))
       .assign(cust_share=lambda d: 100 * d["customers"] / d["customers"].sum(),
               rev_share=lambda d: 100 * d["revenue"] / d["revenue"].sum(),
               clv_share=lambda d: 100 * d["clv"] / d["clv"].sum())
       .sort_values("rev_share", ascending=False))
fig = go.Figure()
fig.add_bar(x=seg.index, y=seg["cust_share"], name="% of customers", marker_color=GREY)
fig.add_bar(x=seg.index, y=seg["rev_share"], name="% of historic revenue", marker_color=BLUE)
fig.update_layout(barmode="group", title="RFM segments: share of customers vs share of revenue",
                  yaxis_title="Share (%)", xaxis_title="RFM segment", height=400, margin=dict(t=50, b=10),
                  legend=dict(orientation="h", y=1.1))
st.plotly_chart(fig, use_container_width=True)
how_to_read("RFM = Recency, Frequency, Monetary value, each scored 1-5 and mapped to rule-based segments. "
            "When the blue bar is much taller than the grey bar, the segment earns more than its headcount "
            "(Champions: a quarter of customers, about 70% of revenue).")
st.dataframe(seg.reset_index()[["rfm_segment", "customers", "cust_share", "rev_share", "clv", "clv_share"]],
             hide_index=True, use_container_width=True,
             column_config={"rfm_segment": "Segment", "customers": "Customers",
                            "cust_share": st.column_config.NumberColumn("% customers", format="%.1f"),
                            "rev_share": st.column_config.NumberColumn("% revenue", format="%.1f"),
                            "clv": st.column_config.NumberColumn("12m CLV (GBP)", format="%.0f"),
                            "clv_share": st.column_config.NumberColumn("% of CLV", format="%.1f")})

# --------------------------------------------------------------- CLV shape
st.divider()
left, right = st.columns(2)
with left:
    pos = c[c["clv_12m"] > 0]["clv_12m"]
    # log10 x-axis: CLV spans 3 orders of magnitude, a linear axis would squash everyone into one bar.
    fig = go.Figure(go.Histogram(x=np.log10(pos), nbinsx=40, marker_color=BLUE))
    ticks = [1, 10, 100, 1000, 10000, 100000]
    fig.update_layout(title="Distribution of 12-month CLV", xaxis=dict(
        title="CLV per customer (GBP, log scale)", tickvals=np.log10(ticks), ticktext=[f"{t:,}" for t in ticks]),
        yaxis_title="Customers (count)", height=380, margin=dict(t=50, b=10))
    med = c["clv_12m"].median()
    fig.add_vline(x=np.log10(med), line_dash="dash", line_color=RED, annotation_text=f"median {med:,.0f}")
    st.plotly_chart(fig, use_container_width=True)
    how_to_read("each bar counts customers whose predicted CLV falls in that range. Most customers are worth a few "
                "hundred pounds; a thin tail is worth thousands.")
with right:
    v = np.sort(c["clv_12m"].to_numpy())[::-1]
    cum = np.r_[0, np.cumsum(v) / v.sum()]
    x = 100 * np.arange(0, len(v) + 1) / len(v)
    fig = go.Figure(go.Scatter(x=x, y=100 * cum, mode="lines", line=dict(color=BLUE)))
    fig.add_vline(x=10, line_dash="dot", line_color=GREY)
    fig.add_annotation(x=10, y=100 * top10, text=f"top 10% = {100 * top10:.1f}%", showarrow=True, ax=60, ay=30)
    fig.update_layout(title="Concentration of CLV", xaxis_title="Customers, highest CLV first (%)",
                      yaxis_title="Cumulative share of CLV (%)", height=380, margin=dict(t=50, b=10))
    st.plotly_chart(fig, use_container_width=True)
    how_to_read("the further the curve bows above the diagonal, the more a few customers matter. "
                "The dotted line marks the top 10% of customers.")

# ------------------------------------------------------------ at-risk list
st.divider()
st.subheader("At-risk customers: who to contact first")
risk = c[c["rfm_segment"] == "At Risk"]
valid = risk[risk["p_alive_valid"]]
st.write(
    f"'At Risk' = good customers who have not bought for a while. {len(risk)} customers, "
    f"{len(valid)} of them have repeat purchases. P(alive) = model probability that the customer is still active "
    "(not churned). It is only defined for repeat buyers: for one-time buyers the model returns 1 by construction, "
    "so they are left out of this list."
)
lo, hi = st.slider("P(alive) range", 0.0, 1.0, (0.0, 0.5), step=0.05,
                   help="Low P(alive) = probably gone, a voucher may be worth it. High P(alive) = probably "
                        "still around, a free reminder is enough.")
sel = valid[(valid["p_alive"] >= lo) & (valid["p_alive"] <= hi)].sort_values("clv_12m", ascending=False)
st.metric("Customers in range", f"{len(sel):,}", help=f"Their total 12-month CLV: GBP {sel['clv_12m'].sum():,.0f}")
st.caption(f"Total 12-month CLV of these customers: GBP {sel['clv_12m'].sum():,.0f}")
st.dataframe(sel[["customer_id", "p_alive", "clv_12m", "recency_days", "n_invoices", "total_revenue"]].head(200),
             hide_index=True, use_container_width=True, height=380,
             column_config={"customer_id": "Customer", "p_alive": st.column_config.NumberColumn("P(alive)", format="%.2f"),
                            "clv_12m": st.column_config.NumberColumn("12m CLV (GBP)", format="%.0f"),
                            "recency_days": "Days since last order", "n_invoices": "Orders",
                            "total_revenue": st.column_config.NumberColumn("Past revenue (GBP)", format="%.0f")})
how_to_read("sorted by CLV, so the top rows are the most valuable customers to win back (first 200 shown; "
            "the download has all). Recency = days between the customer's last order and 10 Dec 2011.")
st.download_button("Download list (CSV)", sel.to_csv(index=False).encode(), "at_risk_customers.csv", "text/csv")
