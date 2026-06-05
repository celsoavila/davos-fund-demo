import streamlit as st
from pathlib import Path
import pandas as pd
import numpy as np
import plotly.graph_objects as go
import re

from core.runner import project_root_from_file

ROOT = project_root_from_file(Path(__file__))
PNL_DIR = ROOT / "data" / "processed" / "stage07" / "pnl"

st.title("Stage07 PnL por Ativo (T60)")
st.caption(f"Dir: {PNL_DIR}")

if not PNL_DIR.exists():
    st.error("Diretório stage07/pnl não encontrado.")
    st.stop()

# -----------------------------
# Helpers: encontrar arquivos por d0
# -----------------------------
DETAIL_RE = re.compile(r"^07d_detail_(\d{4}-\d{2}-\d{2})_to_(\d{4}-\d{2}-\d{2})\.parquet$", re.I)
BREAK_RE  = re.compile(r"^07d_breakdown_(\d{4}-\d{2}-\d{2})_to_(\d{4}-\d{2}-\d{2})\.parquet$", re.I)

def list_detail_files(pnl_dir: Path):
    items = []
    for p in pnl_dir.glob("07d_detail_*_to_*.parquet"):
        m = DETAIL_RE.match(p.name)
        if not m:
            continue
        d_prev, d0 = m.group(1), m.group(2)
        items.append((pd.Timestamp(d0), pd.Timestamp(d_prev), p))
    items.sort(key=lambda x: x[0])  # por d0
    return items

def find_breakdown_for_d0(pnl_dir: Path, d0: pd.Timestamp) -> Path | None:
    # procura qualquer breakdown *_to_<d0>.parquet
    pat = f"07d_breakdown_*_to_{d0.strftime('%Y-%m-%d')}.parquet"
    hits = sorted(pnl_dir.glob(pat))
    return hits[-1] if hits else None

@st.cache_data(show_spinner=False)
def load_detail(path: Path) -> pd.DataFrame:
    d = pd.read_parquet(path)
    d.columns = [str(c).strip() for c in d.columns]
    return d

@st.cache_data(show_spinner=False)
def load_breakdown(path: Path) -> pd.DataFrame:
    b = pd.read_parquet(path)
    b.columns = [str(c).strip() for c in b.columns]
    return b

def compute_pnl_ticker(detail: pd.DataFrame) -> pd.DataFrame:
    df = detail.copy()

    need = ["ticker", "A_i", "C_i", "D_i", "E_i", "G_i", "H_i"]
    miss = [c for c in need if c not in df.columns]
    if miss:
        raise ValueError(f"Detail não tem colunas necessárias: faltando {miss}. Colunas: {list(df.columns)}")

    df["ticker"] = df["ticker"].astype(str).str.strip()

    for c in ["A_i", "C_i", "D_i", "E_i", "G_i", "H_i"]:
        df[c] = pd.to_numeric(df[c], errors="coerce").fillna(0.0)

    # componentes
    df["mtm_A_minus_C"] = df["A_i"] - df["C_i"]
    df["trade_D_minus_E"] = df["D_i"] - df["E_i"]
    df["trading_cost_G"] = -df["G_i"]
    df["borrow_cost_H"] = -df["H_i"]

    df["pnl_ticker"] = df["mtm_A_minus_C"] + df["trade_D_minus_E"] + df["trading_cost_G"] + df["borrow_cost_H"]

    # algumas colunas úteis, se existirem
    for c in ["trade_notional_abs_i", "slippage_i", "mtm_prevbook_i", "q_prev_num", "q_order_num", "q_final", "px_prev", "px_d0", "px_exec"]:
        if c in df.columns:
            df[c] = pd.to_numeric(df[c], errors="coerce")

    return df

# -----------------------------
# Seleção do dia (d0)
# -----------------------------
items = list_detail_files(PNL_DIR)
if not items:
    st.error("Nenhum arquivo 07d_detail_* encontrado em stage07/pnl.")
    st.stop()

d0_list = [x[0] for x in items]
d0_strs = [d.strftime("%Y-%m-%d") for d in d0_list]

default_idx = len(d0_strs) - 1  # último dia disponível

col1, col2 = st.columns([2, 1])
with col1:
    pick = st.selectbox("Escolha D0 (data do PnL)", options=d0_strs, index=default_idx)
with col2:
    show_n = st.number_input("Top N", min_value=5, max_value=200, value=20, step=5)

d0 = pd.Timestamp(pick)
# acha o detail exato
match = [t for t in items if t[0] == d0]
if not match:
    st.error("Não encontrei arquivo detail para o d0 selecionado (inconsistência).")
    st.stop()

d_prev, detail_path = match[0][1], match[0][2]
st.write(f"Detail: `{detail_path.name}` | d_prev={d_prev.date()} → d0={d0.date()}")

# -----------------------------
# Load + compute pnl per ticker
# -----------------------------
try:
    detail_raw = load_detail(detail_path)
    df = compute_pnl_ticker(detail_raw)
except Exception as e:
    st.error(f"Erro ao carregar/calcular: {type(e).__name__}: {e}")
    st.stop()

# optional: sanity check vs breakdown
bpath = find_breakdown_for_d0(PNL_DIR, d0)
sum_tickers = float(df["pnl_ticker"].sum())

c1, c2, c3, c4 = st.columns(4)
with c1:
    st.metric("Tickers", f"{df['ticker'].nunique():,}")
with c2:
    st.metric("Σ pnl_ticker", f"{sum_tickers:,.2f}")
with c3:
    st.metric("d_prev", str(d_prev.date()))
with c4:
    st.metric("d0", str(d0.date()))

if bpath and bpath.exists():
    try:
        b = load_breakdown(bpath)
        pnl_total = float(pd.to_numeric(b.get("pnl_total", pd.Series([np.nan])), errors="coerce").iloc[0])
        st.caption(f"Breakdown encontrado: `{bpath.name}` | pnl_total={pnl_total:,.2f} | diff (tickers - total)={(sum_tickers - pnl_total):,.2f}")
        # Obs: pode haver diferença se pnl_total incluir componentes agregados que não estão por ticker (ex.: CDI/cash).
    except Exception:
        st.caption(f"Breakdown encontrado: `{bpath.name}` (falha ao ler pnl_total).")
else:
    st.caption("Breakdown não encontrado para este d0 (ok).")

st.divider()

# -----------------------------
# Top / Bottom contributors
# -----------------------------
st.subheader("Top / Bottom contributors (pnl_ticker)")

df_sorted = df.sort_values("pnl_ticker", ascending=False).reset_index(drop=True)
topn = df_sorted.head(int(show_n)).copy()
botn = df_sorted.tail(int(show_n)).sort_values("pnl_ticker", ascending=True).copy()

tab1, tab2 = st.tabs([f"Top {show_n}", f"Bottom {show_n}"])

def bar_plot(dd: pd.DataFrame, title: str):
    fig = go.Figure()
    fig.add_trace(go.Bar(
        x=dd["pnl_ticker"],
        y=dd["ticker"],
        orientation="h",
        name="pnl_ticker",
        hovertemplate=(
            "ticker=%{y}<br>"
            "pnl=%{x:.2f}<extra></extra>"
        )
    ))
    fig.update_layout(
        title=title,
        xaxis_title="PnL por ticker (R$)",
        yaxis_title="Ticker",
        height=600
    )
    st.plotly_chart(fig, use_container_width=True)

with tab1:
    bar_plot(topn.sort_values("pnl_ticker", ascending=True), f"Top {show_n} — contribuições (pnl_ticker)")
    st.dataframe(topn, width="stretch", hide_index=True)

with tab2:
    bar_plot(botn, f"Bottom {show_n} — contribuições (pnl_ticker)")
    st.dataframe(botn, width="stretch", hide_index=True)

st.divider()

# -----------------------------
# Component breakdown (A-C, D-E, -G, -H)
# -----------------------------
st.subheader("Abertura por componente (por ticker)")

# seleção por ticker
tickers = sorted(df["ticker"].unique().tolist())
pick_tk = st.selectbox("Ticker (drill-down)", options=tickers, index=0)

row = df.loc[df["ticker"] == pick_tk].copy()
if row.empty:
    st.info("Ticker não encontrado (inesperado).")
else:
    r = row.iloc[0].to_dict()
    comp = pd.DataFrame([
        {"component": "MTM (A - C)", "value": float(r.get("mtm_A_minus_C", 0.0))},
        {"component": "Trades (D - E)", "value": float(r.get("trade_D_minus_E", 0.0))},
        {"component": "Trading cost (-G)", "value": float(r.get("trading_cost_G", 0.0))},
        {"component": "Borrow cost (-H)", "value": float(r.get("borrow_cost_H", 0.0))},
        {"component": "Total pnl_ticker", "value": float(r.get("pnl_ticker", 0.0))},
    ])

    st.write(f"**{pick_tk}** | pnl_ticker = **{float(r.get('pnl_ticker',0.0)):,.2f}**")

    figc = go.Figure()
    figc.add_trace(go.Bar(x=comp["component"], y=comp["value"]))
    figc.update_layout(
        title=f"Abertura — {pick_tk} ({d_prev.date()} → {d0.date()})",
        xaxis_title="Componente",
        yaxis_title="R$",
    )
    st.plotly_chart(figc, use_container_width=True)

    # mostra campos úteis
    show_cols = [c for c in [
        "ticker","q_prev","q_order","q_final","px_prev","px_d0","px_exec",
        "A_i","C_i","D_i","E_i","G_i","H_i",
        "mtm_A_minus_C","trade_D_minus_E","trading_cost_G","borrow_cost_H","pnl_ticker",
        "trade_notional_abs_i","slippage_i","mtm_prevbook_i",
        "px_prev_missing_before_carry","px_d0_missing_before_carry","px_prev_missing_after","px_d0_missing_after"
    ] if c in row.columns]

    st.dataframe(row[show_cols], width="stretch", hide_index=True)

st.divider()

# -----------------------------
# Export
# -----------------------------
st.subheader("Export")
export_cols = [c for c in [
    "ticker",
    "mtm_A_minus_C","trade_D_minus_E","trading_cost_G","borrow_cost_H",
    "pnl_ticker",
    "trade_notional_abs_i","q_prev_num","q_order_num","q_final",
    "px_prev_num","px_d0_num","px_exec",
] if c in df.columns]

export_df = df[export_cols].copy() if export_cols else df.copy()
export_df.insert(0, "d_prev", d_prev.strftime("%Y-%m-%d"))
export_df.insert(1, "d0", d0.strftime("%Y-%m-%d"))

st.download_button(
    "Baixar CSV (pnl por ticker do dia)",
    data=export_df.to_csv(index=False, encoding="utf-8"),
    file_name=f"stage07_pnl_by_ticker_{d_prev.strftime('%Y-%m-%d')}_to_{d0.strftime('%Y-%m-%d')}.csv",
    mime="text/csv",
)