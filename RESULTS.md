# Results: analytics dashboard

Every number below was read from the running app (screenshots in `figures/`) or produced by `prep_data.py` /
`verify_kpis.py` in this folder. The app was run headless (`streamlit run app.py --server.headless true --server.port 8599`)
and opened page by page in a browser; no exception appeared in the pages or in the server log.

## What the dashboard shows

| Page | Content | Filters that apply |
|---|---|---|
| Overview | 5 KPI cards for a chosen month (default Aug 2018) with change vs the previous month; whole-period totals; monthly revenue bars; monthly orders line | date, state, category |
| Delivery & Reviews | on-time %, avg delivery days, avg days late; rolling 30-day on-time line; avg review and share of 1-2 stars, late vs on time; median (p50) and p90 delivery days per state; top 10 sellers by late rate with a minimum-volume slider | date, state, category (category not on the state chart) |
| Sellers & Categories | cumulative (Pareto) curves of revenue and of late orders by seller; category table (orders, revenue, share, revenue/order, on-time %, avg review) with text search and sortable columns | date, state, category |
| Customer Value | RFM segment share of customers vs revenue plus table; CLV histogram (log axis); CLV concentration curve and top-10% share; at-risk list with P(alive) range slider and CSV download | none (different dataset) |

Data files the app reads (`app_data/`, all produced by `prep_data.py`): 

| File | Rows | Grain |
|---|---:|---|
| fact_daily | 15,280 | purchase day x customer state x delivery status |
| fact_daily_cat | 60,761 | same + product category |
| seller_daily | 90,406 | day x state x status x seller |
| seller_daily_cat | 92,849 | same + category |
| delivery_hist | 48,940 | day x state x whole delivery days (cap 60) |
| customers_clv | 5,852 | one UCI Online Retail customer |

Total 2.58 MB (target was < 25 MB). The raw Olist CSVs the script reads total 59.1 MB.

## KPI cross-check

"App" = value shown in the running app with default filters (full date range, all states, all categories).
"Reference" = `olist-sql/RESULTS.md` or `clv-rfm/RESULTS.md`, or `verify_kpis.py` (plain pandas on the raw CSVs).

| KPI | App | Reference | Source | Match |
|---|---|---|---|---|
| On-time delivery rate (Delivery page) | 93.23% | 93.227% (96,470 delivered orders) | olist-sql #12; verify_kpis | yes |
| Avg review, late vs on time | 2.27 vs 4.29 | 2.27 vs 4.29 | olist-sql #22; verify_kpis | yes |
| 1-2 star share, late vs on time | 62.4% vs 9.3% | 62.42% vs 9.27% | olist-sql #23 | yes |
| Avg delivery time / avg days late | 12.56 / 10.62 days | 12.56 / 10.62 | olist-sql #17 | yes |
| Lowest rolling 30-day on-time rate | 77.58% on 19 Mar 2018 | 77.58% on 2018-03-19 | olist-sql #18 | yes |
| Worst seller with 100+ delivered orders; eligible sellers | 19.0%; 210 | 19.02%; 210 | olist-sql #20 | yes |
| Sellers behind 50% / 80% of late orders | 98 (3.3%) / 398 (13.4%) of 2,970 | 98 (3.3%) / 398 (13.4%) of 2,970 | olist-sql #25 | yes |
| Slowest vs fastest state, median days (whole days) | AL 22, SP 7 (read from chart) | AL 22.3, SP 7.2 | olist-sql #21 | yes, rounded down |
| Non-canceled orders / revenue (Overview, whole period) | 98,207 / BRL 15,735,527 | 98,207 / 15,735,527 | verify_kpis (pandas on raw CSVs) | yes |
| AOV (whole period) | BRL 160.23 | 160.23 | verify_kpis | yes |
| Aug 2018 orders / revenue (Overview default month) | 6,421 / 996,974 | 6,421 / 996,974 | verify_kpis | yes |
| Category filter = health_beauty | 8,800 orders, BRL 1,437,666 (Overview, same as the category table row) | table row 8,800 / 1,437,666 | two views of the app agree | yes |
| Top 10% of customers' share of CLV | 57.5% | 57.5% | clv-rfm RESULTS | yes |
| Champions: share of revenue; of CLV | 69.8%; 69.2% | 69.8%; 69.2% | clv-rfm RESULTS | yes |
| At Risk: customers; share of historic revenue; CLV | 817; 9.6%; GBP 337,671 | 817; 9.6%; GBP 337,671 | clv-rfm RESULTS | yes |
| Total 12-month CLV; median | GBP 8,062,220; 503 | GBP 8,062,219; 503 | clv-rfm RESULTS | yes (rounding) |
| At Risk with P(alive) <= 0.5 | 227 customers | audience 227 (design 2) | clv-rfm RESULTS | yes |

One difference from the source write-up: clv-rfm RESULTS gives Champions as 25.1% of customers; the app shows
25.2% (1,472 / 5,852 = 25.15%, rounding).

## Design decisions

- **Pre-aggregate, do not query raw data at runtime.** All joins happen once in `prep_data.py` (DuckDB). The app reads
  2.6 MB, starts fast and fits free hosting. The cost: any new question needs a new column or table, then a rerun.
- **Store counts and sums, never rates.** Every table holds orders, revenue, review sums, etc. The app adds the rows that
  pass the filters and divides at the end. Averaging stored rates would be wrong (a day with 3 orders would weigh like a day
  with 300) and could not be filtered correctly.
- **Reuse the reconciled order grain.** Children (items, payments, reviews) are reduced to one row per order before joining,
  one review per order (latest answered), late = date(delivered) > date(estimated). That is why on-time is 93.23% and not
  the naive 92.16% from olist-sql.
- **Mutually exclusive status** (`on_time`, `late`, `in_progress`, `canceled`) so counts add up and rates have a clear
  denominator. Canceled/unavailable orders are excluded from KPIs (never fulfilled); orders = 98,207 of 99,441 total.
- **Two table families for the category filter.** An order with items in 2 categories must appear in both in a category table,
  so summing over several categories double counts it. With no category filter the app uses the exact tables; only when the
  user picks categories does it switch to the category tables.
- **Revenue = item price + freight** (not payment value): it is summed at item level, so it splits exactly by category and
  seller. Payment value differs from items + freight in 303 orders (olist-sql #10).
- **Rolling 30-day** reindexes to every calendar day, then rolls 30 rows (so 30 days, not 30 order-days) and divides sums.
  Windows with under 100 orders are hidden.
- **Caching:** `st.cache_data` on the Parquet loader, so a click re-runs the script but not the disk read.
- **Folder `views/`, not `pages/`:** a `pages/` folder switches on Streamlit's automatic multipage mode, which conflicts with
  `st.navigation`.
- **Default month for KPIs** is the latest month with at least 30% of the busiest month's orders, because the last months of
  the data are truncated and a delta against a 16-order month is noise.

## Caveats

- Olist data ends 17 Oct 2018 and the last 1-2 months are incomplete: the orders line drops and the newest on-time rates look
  better than reality (slow parcels had not arrived yet).
- Seller counts are order-seller pairs: a late order with 2 sellers counts as late for each (6,547 pairs vs 6,534 late orders).
- With a category filter on several categories, an order spanning two of them is counted twice in order totals (revenue stays
  exact). Under no filter or a single category the numbers are exact.
- Delivery days by state use whole days (rounded down) from a histogram, so medians are up to 1 day below the exact value.
  The category filter does not apply to that chart (the histogram has no category column).
- Review and lateness: an association, not a causal estimate.
- Customer Value is a different company, currency (GBP) and period (2009-11) from the Olist pages, so the sidebar filters do not
  apply there. CLV is expected revenue, not profit, and P(alive) is only meaningful for repeat buyers (one-time buyers are
  excluded from the at-risk list: 10 of 817 At Risk customers).
- Tested in the browser at default filters on all four pages and with one category (health_beauty) on Overview. Other filter
  combinations were not clicked through. Python 3.14 was used locally; deploy on 3.12 is untested (no deploy was done).
- Screenshots in `figures/` are from the first run; later small edits (legend spacing, default date range, median label)
  were verified through page text, not re-photographed.

## CV bullets (draft)

- Built 4-page Streamlit dashboard on 99k Olist orders; pre-aggregated 59 MB of CSVs to 2.6 MB for free-tier hosting (113 chars)
- Reconciled dashboard KPIs to a pandas rebuild: on-time 93.23%, late-order reviews 2.27 vs 4.29 stars, 0 mismatches (114 chars)
- Segmented 5,852 retail customers by RFM and 12-month CLV; top 10% hold 57.5% of value, Champions 69.8% of revenue (113 chars)

(Character counts are in brackets; drop them when pasting.)

## Interview questions

1. **Why pre-aggregate instead of reading the raw CSVs in the app?**
   The raw files are 59 MB and need five joins; doing that on every rerun is slow and can exceed free-hosting memory.
   `prep_data.py` does it once and writes 2.6 MB of Parquet. Trade-off: the app can only answer questions the tables were
   built for, and new questions mean rerunning prep.

2. **Why does every aggregate table store counts and sums instead of rates?**
   Rates cannot be re-aggregated: after filtering to some states and dates, the right on-time rate is sum(on_time) /
   sum(delivered), not the mean of stored rates, which weights a 3-order day like a 300-order day. Sums add up under any filter.

3. **How does caching work here and what are its limits?**
   Streamlit reruns the whole script on every interaction. `st.cache_data` stores the function's return value keyed by its
   arguments, so the Parquet read happens once per server process. It is not shared across servers and does not refresh when
   the file changes until the app restarts. Filtering is done on the cached frame (cheap, tens of thousands of rows).

4. **Define on-time and say what population it uses.**
   Delivered date <= estimated date, compared as dates (the estimate has no time, so a 15:00 arrival on the promised day is
   on time), over orders with status delivered and a known delivery date (96,470). Computing it on a fanned-out join with
   timestamps gives 92.16%, which is wrong.

5. **A category filter makes the order count go up when I select two categories. Is that a bug?**
   It is a known grain effect: an order with items from both categories appears once per category, so the sum counts it
   twice. Revenue is still exact because it is summed at item level. With no filter the app uses tables at order grain, which
   are exact. A fully exact answer would need distinct order ids in the app (bigger data) or a pre-computed table per
   category combination.
