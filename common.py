"""common.py - data loading, global filters and small helpers shared by all pages.

Keeping this in one module means every page asks the SAME functions for
filtered data, so a KPI cannot silently differ between two pages.
"""
from dataclasses import dataclass
from pathlib import Path

import pandas as pd
import plotly.io as pio
import streamlit as st

DATA = Path(__file__).parent / "app_data"

# One house style for all charts: white background, two meaningful colours.
BLUE = "#2a6fb0"    # neutral / "good" series
RED = "#d1495b"     # late / at-risk series
GREY = "#8a8f98"
pio.templates.default = "plotly_white"


# --------------------------------------------------------------------------
# Loading. st.cache_data keeps the DataFrame in memory across reruns and
# sessions: Streamlit re-executes the whole script on every click, so without
# caching each click would re-read Parquet from disk. The cache key is the
# function arguments (here: just the name), so it never goes stale unless the
# file changes and the app is restarted.
# --------------------------------------------------------------------------
@st.cache_data(show_spinner=False)
def load(name: str) -> pd.DataFrame:
    df = pd.read_parquet(DATA / f"{name}.parquet")
    if "day" in df.columns:
        df["day"] = pd.to_datetime(df["day"])
    return df


@st.cache_data(show_spinner=False)
def filter_options() -> dict:
    """Values for the sidebar widgets (computed from the data, not hard-coded)."""
    daily = load("fact_daily")
    return {
        "min_day": daily["day"].min().date(),
        "max_day": daily["day"].max().date(),
        "states": sorted(daily["state"].dropna().unique()),
        "categories": sorted(load("fact_daily_cat")["category"].unique()),
    }


@dataclass(frozen=True)
class Filters:
    start: pd.Timestamp
    end: pd.Timestamp
    states: tuple      # empty tuple = all states
    categories: tuple  # empty tuple = all categories


def render_sidebar() -> None:
    """Draw the global filters. Called once from app.py (which runs before
    every page), widget keys store the choice in st.session_state so it
    survives page switches."""
    opt = filter_options()
    st.sidebar.header("Filters")
    # Default = the whole dataset, so the headline numbers equal the reconciled
    # numbers in olist-sql/RESULTS.md. Narrow it to explore.
    st.sidebar.date_input(
        "Purchase date range", key="dates",
        value=(opt["min_day"], opt["max_day"]),
        min_value=opt["min_day"], max_value=opt["max_day"],
    )
    st.sidebar.multiselect("Customer state (empty = all)", opt["states"], key="states")
    st.sidebar.multiselect("Product category (empty = all)", opt["categories"], key="cats")
    st.sidebar.caption(
        "Date and state apply to every Olist page; category applies to all of them "
        "except the delivery-days-by-state chart. The Customer Value page uses a "
        "different dataset (UK retailer) and ignores these filters."
    )


def get_filters() -> Filters:
    dates = st.session_state.get("dates")
    opt = filter_options()
    # While the user is mid-selection date_input returns a 1-tuple; treat as full range.
    if not dates or len(dates) != 2:
        dates = (opt["min_day"], opt["max_day"])
    return Filters(pd.Timestamp(dates[0]), pd.Timestamp(dates[1]),
                   tuple(st.session_state.get("states", ())),
                   tuple(st.session_state.get("cats", ())))


# --------------------------------------------------------------------------
# Filtered views of the aggregate tables.
# Two table families exist: without category (exact) and with category.
# If the user picks no category we use the exact one; otherwise the category
# one. Why: an order with items in 2 categories has to appear once per
# category in the category table, so summing it over many categories would
# count that order twice. Without a category filter we avoid that completely.
# --------------------------------------------------------------------------
def _apply(df: pd.DataFrame, f: Filters, use_cat: bool) -> pd.DataFrame:
    m = (df["day"] >= f.start) & (df["day"] <= f.end)
    if f.states:
        m &= df["state"].isin(f.states)
    if use_cat and f.categories:
        m &= df["category"].isin(f.categories)
    return df[m]


def orders_view(f: Filters, keep_category: bool = False) -> pd.DataFrame:
    """Order-level aggregates (day x state x status [x category])."""
    name = "fact_daily_cat" if (f.categories or keep_category) else "fact_daily"
    return _apply(load(name), f, use_cat=True)


def seller_view(f: Filters) -> pd.DataFrame:
    """Order-seller pair aggregates (day x state x status x seller)."""
    name = "seller_daily_cat" if f.categories else "seller_daily"
    return _apply(load(name), f, use_cat=True)


# --------------------------------------------------------------------------
# KPI maths. Every rate is sum / sum on the raw counts, never an average of
# already-computed rates (a day with 3 orders must not weigh like a day with 300).
# --------------------------------------------------------------------------
def kpis(df: pd.DataFrame) -> dict:
    """KPIs of a filtered slice. Canceled/unavailable orders are excluded from
    orders, revenue and reviews (they were never fulfilled)."""
    d = df[df["status"] != "canceled"]
    delivered = d.loc[d["status"].isin(["on_time", "late"])]
    orders = d["orders"].sum()
    n_del = delivered["orders"].sum()
    return {
        "orders": orders,
        "revenue": d["revenue"].sum(),
        "aov": d["revenue"].sum() / orders if orders else float("nan"),
        "on_time": (delivered.loc[delivered["status"] == "on_time", "orders"].sum() / n_del
                    if n_del else float("nan")),
        "review": d["review_sum"].sum() / d["review_n"].sum() if d["review_n"].sum() else float("nan"),
        "delivered": n_del,
        "avg_days": delivered["delivery_days_sum"].sum() / n_del if n_del else float("nan"),
    }


def fmt_pct(x: float) -> str:
    return "n/a" if pd.isna(x) else f"{100 * x:.2f}%"


def how_to_read(text: str) -> None:
    """The one-line 'how to read this' under each chart."""
    st.caption(f"How to read: {text}")


def empty_guard(df: pd.DataFrame) -> None:
    """Stop the page cleanly if filters leave no rows (avoids chart errors)."""
    if df.empty:
        st.warning("No orders match the current filters. Widen the date range or clear a filter.")
        st.stop()
