import streamlit as st
from pathlib import Path
import pandas as pd
import datetime as dt

from core.runner import project_root_from_file, run_wrapper

ROOT = project_root_from_file(Path(__file__))
BASE = ROOT / "reports" / "figures" / "treemap_positions" / "generate_list"

st.title("Prod Stage 02 — Stability / Churn")

tag = st.text_input("TAG", value=st.session_state.get("tag_08", "adj")).strip()
st.session_state["tag_08"] = tag

mode = st.selectbox("Modo", ["teorico", "t60"], index=0)

out_dir = BASE / f"{mode}_{tag}"

c1, c2 = st.columns([1, 2])
with c1:
    if st.button("Rodar Prod Stage02", type="primary"):
        rc, out = run_wrapper(ROOT, "P02_00_stability.py", args=[tag, mode])
        st.code(out)
with c2:
    st.write(f"Output dir: `{out_dir}`")
    st.write("✅" if out_dir.exists() else "❌ (rode o Stage02)")

st.divider()

def _load_csv(p: Path) -> pd.DataFrame | None:
    if not p.exists():
        return None
    try:
        return pd.read_csv(p)
    except Exception as e:
        st.error(f"Falha ao ler {p.name}: {type(e).__name__}: {e}")
        return None

# 1) global
st.subheader("Global stability")
p_global = out_dir / "stability_longshort_global.csv"
df_global = _load_csv(p_global)
if df_global is not None:
    st.dataframe(df_global, width="stretch", hide_index=True)
else:
    st.info(f"Não encontrei {p_global.name}")

# 2) transition matrices (3x3)
st.subheader("Transition matrix (3x3)")
# pega qualquer arquivo transition_matrix_3x3*.csv
tm_files = sorted(out_dir.glob("transition_matrix_3x3*.csv"))
if tm_files:
    pick = st.selectbox("Arquivo", [p.name for p in tm_files], index=0)
    df_tm = _load_csv(out_dir / pick)
    if df_tm is not None:
        st.dataframe(df_tm, width="stretch", hide_index=True)
else:
    st.info("Não encontrei transition_matrix_3x3*.csv")

# 3) buckets por |weight|
st.subheader("Stability by |weight| bucket")
p_bucket = out_dir / "stability_longshort_by_weight_bucket.csv"
df_bucket = _load_csv(p_bucket)
if df_bucket is not None:
    st.dataframe(df_bucket, width="stretch", hide_index=True)
else:
    st.info(f"Não encontrei {p_bucket.name}")

# 4) holding periods
st.subheader("Holding periods summary")
p_hold = out_dir / "holding_periods_summary.csv"
df_hold = _load_csv(p_hold)
if df_hold is not None:
    st.dataframe(df_hold, width="stretch", hide_index=True)
else:
    st.info(f"Não encontrei {p_hold.name}")

st.divider()
st.subheader("Arquivos no diretório")
if out_dir.exists():
    files = sorted(out_dir.glob("*.csv"))
    st.write(f"CSVs: {len(files)}")
    for p in files:
        st.write(p.name)