import streamlit as st
from pathlib import Path
import pandas as pd
import numpy as np
import plotly.graph_objects as go
from core.runner import project_root_from_file, run_wrapper

ROOT = project_root_from_file(Path(__file__))
LEGACY = ROOT / "data" / "processed" / "Legacy"
OUT = LEGACY / "out_adj"

st.title("Stage 09 — NET Report")

tag = st.text_input("TAG", value=st.session_state.get("tag_08", "adj")).strip()
st.session_state["tag_08"] = tag

xlsx = OUT / f"stage09_report_net_{tag}.xlsx"
kpis = OUT / f"stage09_kpis_{tag}.txt"
png_eq = OUT / f"stage09_equities_net_{tag}.png"
png_cost = OUT / f"stage09_cost21d_{tag}.png"

c1, c2 = st.columns(2)
with c1:
    if st.button("Rodar Stage09", type="primary"):
        rc, out = run_wrapper(ROOT, "09_00_report_net.py", args=[tag])
        st.code(out)
with c2:
    st.write("Arquivos:")
    st.write(f"- {xlsx} {'✅' if xlsx.exists() else '❌'}")
    st.write(f"- {kpis} {'✅' if kpis.exists() else '❌'}")
    st.write(f"- {png_eq} {'✅' if png_eq.exists() else '❌'}")
    st.write(f"- {png_cost} {'✅' if png_cost.exists() else '❌'}")

st.divider()

if kpis.exists():
    st.subheader("KPIs (txt)")
    st.code(kpis.read_text(encoding="utf-8", errors="ignore"))

if png_eq.exists() and xlsx.exists():
    st.subheader("Equities NET")
    # Interactive Plotly chart instead of static PNG
    try:
        _eq_xlsx = OUT / f"stage09_report_net_{tag}.xlsx"
        _eq_df = pd.read_excel(_eq_xlsx, sheet_name=0)
        _eq_df.columns = [str(c).strip() for c in _eq_df.columns]

        # Try to load the daily data for equity curves
        _pnl_f = LEGACY / f"08 - 7 - Pnl diario_eco_{tag}.xlsx"
        if _pnl_f.exists():
            _pnl = pd.read_excel(_pnl_f)
            _pnl.columns = [str(c).strip() for c in _pnl.columns]
            _pnl["date"] = pd.to_datetime(_pnl["date"], errors="coerce")
            _pnl = _pnl[_pnl["date"].notna()].sort_values("date")

            _net_cols = {
                "base_ret_total_net": "Long Bias (NET)",
                "idx_target_ret_net": "Index Target (NET)",
                "ls_dn_ret_net": "LS Delta-Neutral (NET)",
                "ls_rn_ret_net": "LS Risk-Neutral (NET)",
            }

            fig_eq = go.Figure()
            for col, name in _net_cols.items():
                if col in _pnl.columns:
                    r = pd.to_numeric(_pnl[col], errors="coerce").fillna(0)
                    cum = (1 + r).cumprod() - 1
                    last_val = float(cum.iloc[-1])
                    fig_eq.add_trace(go.Scatter(
                        x=_pnl["date"], y=cum, mode="lines", name=name,
                        line=dict(width=2),
                    ))
                    # Label on last point
                    fig_eq.add_annotation(
                        x=_pnl["date"].iloc[-1], y=last_val,
                        text=f"<b>{last_val:.0%}</b>",
                        showarrow=False, yshift=-18,
                        font=dict(size=13),
                    )

            fig_eq.update_layout(
                title="Equity Curves (NET)",
                yaxis_tickformat=".0%",
                xaxis_title="",
                yaxis_title="Retorno acumulado",
                height=500,
                plot_bgcolor="white",
                xaxis=dict(showgrid=True, gridcolor="rgba(0,0,0,0.05)"),
                yaxis=dict(showgrid=True, gridcolor="rgba(0,0,0,0.1)"),
                legend=dict(orientation="h", y=-0.12),
            )
            st.plotly_chart(fig_eq, use_container_width=True, key=f"eq_net_{tag}")
        else:
            st.image(str(png_eq), use_container_width=True)
    except Exception:
        st.image(str(png_eq), use_container_width=True)
elif png_eq.exists():
    st.subheader("Equities NET")
    st.image(str(png_eq), use_container_width=True)

if png_cost.exists():
    st.subheader("Turnover 21d / Cost")
    st.image(str(png_cost), use_container_width=True)

if xlsx.exists():
    st.subheader("XLSX (preview)")
    try:
        df = pd.read_excel(xlsx, sheet_name=0)
        df.columns = [str(c).strip() for c in df.columns]

        _nr_skip = {"serie"}
        _nr_non_pct = {c for c in df.columns if "sharpe" in c.lower()}
        _nr_pct = [c for c in df.columns if c not in _nr_skip and c not in _nr_non_pct]
        _nr_fmt = {c: "{:.2%}" for c in _nr_pct}
        _nr_fmt.update({c: "{:.2f}" for c in _nr_non_pct if c in df.columns})

        def _nr_color(v):
            try:
                return "color: red" if float(v) < 0 else ""
            except (ValueError, TypeError):
                return ""

        st.dataframe(
            df.tail(200).style.format(_nr_fmt, na_rep="").map(_nr_color, subset=_nr_pct),
            width="stretch",
            hide_index=True,
        )
    except Exception as e:
        st.error(f"Falha ao ler XLSX: {type(e).__name__}: {e}")