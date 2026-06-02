import streamlit as st
from pathlib import Path
import pandas as pd
from core.runner import project_root_from_file, run_wrapper

ROOT = project_root_from_file(Path(__file__))
FIG = ROOT / "reports" / "figures"
LEGACY = ROOT / "data" / "processed" / "Legacy"

st.title("Stage 12 — Annual Breakdown")

tag = st.text_input("TAG", value=st.session_state.get("tag_08", "adj")).strip()
st.session_state["tag_08"] = tag

if st.button("Rodar Stage12", type="primary"):
    rc, out = run_wrapper(ROOT, "12_00_annual_breakdown.py", args=[tag])
    st.code(out)

files = [
    (FIG / f"12 - Long Bias_Breakdown_{tag}.csv", FIG / f"12 - Long Bias_Breakdown_{tag}.png"),
    (FIG / f"12 - Long-Short Delta-Neutral_Breakdown_{tag}.csv", FIG / f"12 - Long-Short Delta-Neutral_Breakdown_{tag}.png"),
    (FIG / f"12 - Long-Short Risk-Neutral_Breakdown_{tag}.csv", FIG / f"12 - Long-Short Risk-Neutral_Breakdown_{tag}.png"),
]

for csv_path, png_path in files:
    st.subheader(csv_path.stem)
    st.write(f"- CSV: `{csv_path}` {'✅' if csv_path.exists() else '❌'}")
    st.write(f"- PNG: `{png_path}` {'✅' if png_path.exists() else '❌'}")

    if png_path.exists():
        st.image(str(png_path), use_container_width=True)
    if csv_path.exists():
        _bd = pd.read_csv(csv_path)
        _bd.columns = [str(c).strip() for c in _bd.columns]
        _bd_skip = {"year", "check_top_equals_total"}
        _bd_pct = [c for c in _bd.columns if c not in _bd_skip]
        _bd_fmt = {c: "{:.2%}" for c in _bd_pct}

        def _bd_color(v):
            try:
                return "color: red" if float(v) < 0 else ""
            except (ValueError, TypeError):
                return ""

        st.dataframe(
            _bd.style.format(_bd_fmt, na_rep="").map(_bd_color, subset=_bd_pct),
            width="stretch",
            hide_index=True,
        )

st.divider()
st.subheader("Stage12b — Investor Net Timeseries")

f_inv = LEGACY / f"12b_investor_net_timeseries_{tag}.csv"
st.write(f"- `{f_inv}` {'✅' if f_inv.exists() else '❌'}")

if st.button("Rodar 12b", type="primary"):
    rc, out = run_wrapper(ROOT, "12_10_investor_net_ts.py", args=[tag])
    st.code(out)

if f_inv.exists():
    _inv = pd.read_csv(f_inv)
    _inv.columns = [str(c).strip() for c in _inv.columns]
    _inv_skip = {"date"}
    _inv_pct = [c for c in _inv.columns if c not in _inv_skip]
    _inv_fmt = {c: "{:.2%}" for c in _inv_pct}

    def _inv_color(v):
        try:
            return "color: red" if float(v) < 0 else ""
        except (ValueError, TypeError):
            return ""

    st.dataframe(
        _inv.tail(200).style.format(_inv_fmt, na_rep="").map(_inv_color, subset=_inv_pct),
        width="stretch",
        hide_index=True,
    )