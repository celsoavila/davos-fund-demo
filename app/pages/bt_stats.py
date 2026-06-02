import streamlit as st
from pathlib import Path
import pandas as pd
import numpy as np
import plotly.graph_objects as go
from core.runner import project_root_from_file, run_wrapper

ROOT = project_root_from_file(Path(__file__))
LEGACY = ROOT / "data" / "processed" / "Legacy"

st.title("Stage 10 — Backtest Stats (EN)")

tag = st.text_input("TAG", value=st.session_state.get("tag_08", "adj")).strip()
st.session_state["tag_08"] = tag

f_ts = LEGACY / f"portfolio_timeseries_{tag}.csv"
f_stats = LEGACY / f"portfolio_stats_{tag}.csv"

if st.button("Rodar Stage10 Stats", type="primary"):
    rc, out = run_wrapper(ROOT, "10_00_backtest_stats_en.py", args=[tag])
    st.code(out)

st.write(f"- timeseries: `{f_ts}` {'✅' if f_ts.exists() else '❌'}")
st.write(f"- stats: `{f_stats}` {'✅' if f_stats.exists() else '❌'}")

st.divider()

if f_stats.exists():
    _st = pd.read_csv(f_stats)
    _st.columns = [str(c).strip() for c in _st.columns]
    row = _st.iloc[0] if len(_st) > 0 else pd.Series()

    def _get(col, default=0):
        return float(row.get(col, default)) if col in row.index else default

    # --- KPI Cards with color grouping ---
    st.subheader("Performance Summary")

    def _card(label, value, color):
        st.markdown(
            f"""<div style="background:{color}; border-radius:10px; padding:16px 12px; text-align:center; margin-bottom:8px;">
                <div style="font-size:13px; color:rgba(255,255,255,0.85); font-weight:500;">{label}</div>
                <div style="font-size:28px; font-weight:700; color:white; margin-top:4px;">{value}</div>
            </div>""",
            unsafe_allow_html=True,
        )

    # Row 1: Retorno
    st.markdown("**Retorno**")
    r1, r2, r3, r4 = st.columns(4)
    with r1: _card("Retorno Total", f"{_get('total_return_portfolio'):.0%}", "#e85d26")
    with r2: _card("CAGR Portfolio", f"{_get('cagr_portfolio'):.1%}", "#e85d26")
    with r3: _card("CAGR CDI", f"{_get('cagr_rf'):.1%}", "#f59e0b")
    with r4: _card("Retorno Total CDI", f"{_get('total_return_rf'):.0%}", "#f59e0b")

    # Row 2: Risco-Retorno
    st.markdown("**Risco-Retorno**")
    r5, r6, r7, r8 = st.columns(4)
    with r5: _card("Sharpe (excess)", f"{_get('sharpe_ratio_excess'):.2f}", "#16a34a")
    with r6: _card("Calmar", f"{_get('calmar_ratio_portfolio'):.1f}", "#16a34a")
    with r7: _card("Hit Rate", f"{_get('hit_ratio_portfolio'):.1%}", "#16a34a")
    with r8: _card("Vol Anual", f"{_get('annualized_vol_portfolio'):.1%}", "#0ea5e9")

    # Row 3: Risco
    st.markdown("**Risco**")
    r9, r10, r11, r12 = st.columns(4)
    with r9: _card("Max Drawdown", f"{_get('max_drawdown_portfolio'):.1%}", "#dc2626")
    with r10: _card("Pior Dia", f"{_get('worst_daily_return'):.2%}", "#dc2626")
    with r11: _card("Melhor Dia", f"{_get('best_daily_return'):.2%}", "#0ea5e9")
    with r12: _card("Pregoes / Anos", f"{int(_get('num_days')):,} / {_get('years_equivalent'):.1f}a", "#6366f1")

    # --- Collapsible raw table ---
    with st.expander("Ver tabela completa"):
        _st_skip = {"tag", "num_days"}
        _st_non_pct = {c for c in _st.columns if "sharpe" in c.lower() or "calmar" in c.lower() or "years" in c.lower()}
        _st_pct = [c for c in _st.columns if c not in _st_skip and c not in _st_non_pct]
        _st_fmt = {c: "{:.2%}" for c in _st_pct}
        _st_fmt.update({c: "{:.2f}" for c in _st_non_pct if c in _st.columns})

        def _st_color(v):
            try:
                return "color: red" if float(v) < 0 else ""
            except (ValueError, TypeError):
                return ""

        st.dataframe(
            _st.style.format(_st_fmt, na_rep="").map(_st_color, subset=_st_pct),
            width="stretch",
            hide_index=True,
        )

if f_ts.exists():
    st.subheader("Timeseries")
    df = pd.read_csv(f_ts)
    df.columns = [str(c).strip() for c in df.columns]
    if "date" in df.columns:
        df["date"] = pd.to_datetime(df["date"], errors="coerce")
        df = df[df["date"].notna()].sort_values("date").reset_index(drop=True)

    _ts_factor = {c for c in df.columns if "factor" in c.lower()}
    _ts_pct = [c for c in df.columns if c != "date" and c not in _ts_factor]
    _ts_fmt = {c: "{:.2%}" for c in _ts_pct}
    _ts_fmt.update({c: "{:.4f}" for c in _ts_factor})

    def _ts_color(v):
        try:
            return "color: red" if float(v) < 0 else ""
        except (ValueError, TypeError):
            return ""

    st.dataframe(
        df.tail(200).style.format(_ts_fmt, na_rep="").map(_ts_color, subset=_ts_pct),
        width="stretch",
        hide_index=True,
    )

    # tenta achar equity
    eq_col = None
    for c in ["equity_port", "equity", "equity_index", "portfolio_equity", "equity_factor"]:
        if c in df.columns:
            eq_col = c
            break

    if eq_col:
        s = pd.to_numeric(df[eq_col], errors="coerce").replace([np.inf, -np.inf], np.nan).ffill()
        peak = s.cummax()
        dd = s / peak - 1.0

        fig1 = go.Figure()
        fig1.add_trace(go.Scatter(x=df["date"], y=s, mode="lines", name=eq_col))
        fig1.update_layout(title=f"Equity — {eq_col}", xaxis_title="Data", yaxis_title="Equity")
        st.plotly_chart(fig1, use_container_width=True, key=f"st10_eq_{tag}")

        fig2 = go.Figure()
        fig2.add_trace(go.Scatter(x=df["date"], y=dd, mode="lines", name="drawdown"))
        fig2.update_layout(title="Drawdown", xaxis_title="Data", yaxis_title="DD")
        st.plotly_chart(fig2, use_container_width=True, key=f"st10_dd_{tag}")