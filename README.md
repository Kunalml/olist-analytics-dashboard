# Olist & Retail Analytics dashboard (Streamlit)

Four-page dashboard over two datasets I analysed earlier:

| Page | Data | Shows |
|---|---|---|
| Overview | Olist marketplace (99k orders, 2016-18) | orders, revenue, AOV, on-time %, review score with month-over-month change; monthly trends |
| Delivery & Reviews | Olist | rolling 30-day on-time rate, review score late vs on time, delivery days by state, worst sellers |
| Sellers & Categories | Olist | Pareto of revenue and of late orders, searchable category table |
| Customer Value | UCI Online Retail II (5,852 customers) | RFM segments, CLV distribution, top-10% share, at-risk list with P(alive) filter |

## Folder

```
app.py                  entry point: page config, sidebar filters, navigation
common.py               loading (cached), filters, KPI maths shared by all pages
views/                  one file per page (not "pages/": see the note in app.py)
prep_data.py            raw CSVs -> small Parquet files in app_data/ (run once, locally)
verify_kpis.py          independent pandas recomputation of the headline KPIs
app_data/               6 Parquet files, 2.6 MB total: the ONLY thing the app reads
requirements.txt        runtime dependencies (pinned)
RESULTS.md              what the dashboard shows, KPI cross-check, design notes
figures/                screenshots of each page
```

## Run locally

```bash
pip install -r requirements.txt
streamlit run app.py
```

The app needs only `app_data/`. To rebuild `app_data/` from the raw data (needs the Olist CSVs in
`../olist-sql/data/` and `../clv-rfm/outputs/customers_clv.csv`, and `pip install duckdb`):

```bash
python prep_data.py
python verify_kpis.py      # optional: independent check of the headline numbers
```

## Deploy on Streamlit Community Cloud (free)

1. Put this folder in a GitHub repository (public repo is simplest). Commit `app_data/` too: it is small
   (2.6 MB). Do NOT commit the raw Olist CSVs (the app does not need them).
2. Go to https://share.streamlit.io and sign in with GitHub.
3. Click "Create app" -> pick the repository and branch.
4. Main file path: `app.py` (if the folder is a subfolder of the repo, use `analytics-dashboard/app.py`).
5. Advanced settings -> choose Python 3.12 (the pinned versions in `requirements.txt` support it).
   Then click Deploy.
6. First build takes a few minutes. After that every `git push` redeploys automatically.

`requirements.txt` is read from the same folder as the main file (or the repo root). `duckdb` is not in it
because only `prep_data.py` uses it.

## Data sources

- Olist Brazilian E-Commerce (Kaggle `olistbr/brazilian-ecommerce`).
- UCI Online Retail II, processed in the `clv-rfm` project.
