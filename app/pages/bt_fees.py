import streamlit as st
from pathlib import Path
import pandas as pd
import plotly.graph_objects as go
from core.runner import project_root_from_file, run_wrapper

ROOT = project_root_from_file(Path(__file__))
LEGACY = ROOT / "data" / "processed" / "Legacy"
OUT = LEGACY / "out_adj"

st.title("Stage 10 — Fees (v2)")

tag = st.text_input("TAG", value=st.session_state.get("tag_08", "adj")).strip()
st.session_state["tag_08"] = tag

fees_xlsx = OUT / f"10 - fees_diario_eco_{tag}.xlsx"

if st.button("Rodar Stage10 Fees", type="primary"):
    rc, out = run_wrapper(ROOT, "10_10_fees.py", args=[tag])
    st.code(out)

st.write(f"- fees xlsx: `{fees_xlsx}` {'✅' if fees_xlsx.exists() else '❌'}")

st.divider()

if fees_xlsx.exists():
    try:
        df = pd.read_excel(fees_xlsx)
        df.columns = [str(c).strip() for c in df.columns]
        if "date" in df.columns:
            df["date"] = pd.to_datetime(df["date"], errors="coerce")
            df = df[df["date"].notna()].sort_values("date").reset_index(drop=True)

        st.dataframe(df.tail(200), width="stretch", hide_index=True)

        strat = st.selectbox("Estratégia", ["lb", "ls_dn", "ls_rn"], index=0, key=f"fee_str_{tag}")
        cols = [c for c in df.columns if strat in c.lower() and ("cum" in c.lower() or "equity" in c.lower())]

        if not cols:
            st.info("Não encontrei colunas de equity/cum para essa estratégia.")
        else:
            fig = go.Figure()
            for c in cols[:10]:
                fig.add_trace(go.Scatter(x=df["date"], y=df[c], mode="lines", name=c))
            fig.update_layout(title=f"Fees layers — {strat}", xaxis_title="Data", yaxis_title="Cumulativo/Equity")
            st.plotly_chart(fig, use_container_width=True, key=f"fee_plot_{tag}_{strat}")

    except Exception as e:
        st.error(f"Falha ao ler fees xlsx: {type(e).__name__}: {e}")