"""app.py - entry point. Run with:  streamlit run app.py

Streamlit re-runs this file on EVERY interaction, then runs the selected page.
So this file only does what must be true on every page: page config, the
shared sidebar filters and the navigation menu. Each page lives in views/.
(The folder is named views/, not pages/, on purpose: a pages/ folder triggers
Streamlit's older automatic multipage mode and would fight st.navigation.)
"""
import streamlit as st

from common import render_sidebar

st.set_page_config(page_title="Olist & Retail Analytics", page_icon=":bar_chart:", layout="wide")

pages = [
    st.Page("views/overview.py", title="Overview", icon=":material/dashboard:", default=True),
    st.Page("views/delivery.py", title="Delivery & Reviews", icon=":material/local_shipping:"),
    st.Page("views/sellers_categories.py", title="Sellers & Categories", icon=":material/storefront:"),
    st.Page("views/customer_value.py", title="Customer Value", icon=":material/groups:"),
]
render_sidebar()
st.navigation(pages).run()
