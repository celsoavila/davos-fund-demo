import streamlit as st
from pathlib import Path

st.set_page_config(page_title="Davos - Fundo de Fatores", layout="wide")

PAGES_DIR = Path(__file__).parent / "pages"


def p(filename: str, title: str, icon: str | None = None) -> st.Page:
    return st.Page(str(PAGES_DIR / filename), title=title, icon=icon)


nav = st.navigation(
    {
        "": [
            p("home.py", "Home", ":material/home:"),
        ],
        "Config": [
            p("cfg_weights.py", "Weight Editor", ":material/tune:"),
        ],
        "Backtest & Performance": [
            p("bt_dashboard.py",  "Backtest Dashboard", ":material/trending_up:"),
            p("bt_net_report.py", "NET Report",         ":material/payments:"),
            p("bt_stats.py",     "Backtest Stats",      ":material/analytics:"),
            p("bt_fees.py",      "Fee Analysis",        ":material/attach_money:"),
            p("bt_breakdown.py", "Annual Breakdown",    ":material/calendar_month:"),
            p("bt_attribution.py", "Asset Attribution",  ":material/assignment_ind:"),
            p("bt_strategies.py",  "Strategy Comparison", ":material/compare_arrows:"),
        ],
        "T60 Operations": [
            p("t60_pnl_timeseries.py", "PnL Timeseries",  ":material/show_chart:"),
            p("t60_pnl_per_asset.py",  "PnL per Asset",   ":material/search:"),
        ],
        "Visualizacao": [
            p("viz_treemaps.py",   "Treemaps",          ":material/map:"),
            p("viz_net_delta.py",  "Net Delta",         ":material/swap_vert:"),
            p("viz_stability.py",  "Stability / Churn", ":material/sync:"),
        ],
    },
)

nav.run()
