import streamlit as st
from pathlib import Path
import datetime as dt
import pandas as pd
import numpy as np
import plotly.graph_objects as go

from core.runner import project_root_from_file, run_wrapper

ROOT = project_root_from_file(Path(__file__))
PNL_DIR = ROOT / "data" / "processed" / "stage07" / "pnl"
PNL_DIR_5D = ROOT / "data" / "processed" / "stage07" / "pnl_5d"

st.title("Stage 07 — Operacional (T60) — PnL timeseries")
st.caption(f"Dir 1d: {PNL_DIR}  |  Dir 5d: {PNL_DIR_5D}")

# -----------------------------
# Inputs
# -----------------------------
cTag, cRefresh = st.columns([3, 2])
with cTag:
    tag = st.text_input("TAG (T60)", value=st.session_state.get("tag_t60", "adj_T60")).strip()
    st.session_state["tag_t60"] = tag
with cRefresh:
    st.write("")  # spacer
    if st.button("🔄 Atualizar timeseries (consolida parquets)"):
        wrapper = "07_45_pnl_timeseries_5d.py" if tag.endswith("_5d") else "07_45_pnl_timeseries.py"
        rc, out = run_wrapper(ROOT, wrapper, args=[tag])
        st.code(out)
        st.cache_data.clear()

# resolve diretorio conforme TAG (5d => pnl_5d/)
_pnl_dir_active = PNL_DIR_5D if tag.endswith("_5d") else PNL_DIR
default_file = _pnl_dir_active / f"07d_timeseries_{tag}.csv"

available = sorted(_pnl_dir_active.glob("07d_timeseries_*.csv"))
available_names = [p.name for p in available]

colA, colB = st.columns([2, 1])
with colA:
    pick_name = st.selectbox(
        "Arquivo (auto-detect)",
        options=available_names if available_names else [default_file.name],
        index=(available_names.index(default_file.name) if default_file.name in available_names else 0),
    )
with colB:
    st.write("")

path = _pnl_dir_active / pick_name
st.write(f"Arquivo selecionado: `{path}` {'✅' if path.exists() else '❌'}")

if not path.exists():
    st.error("Arquivo não encontrado. Rode o Stage07f para gerar o timeseries.")
    st.stop()

# -----------------------------
# Load
# -----------------------------
@st.cache_data(show_spinner=False)
def load_csv(p: Path) -> pd.DataFrame:
    df = pd.read_csv(p)
    df.columns = [str(c).strip() for c in df.columns]

    # Compat: alguns CSVs vêm com d0/d_prev ao invés de date
    if "date" not in df.columns:
        if "d0" in df.columns:
            df = df.rename(columns={"d0": "date"})
        else:
            raise ValueError("CSV precisa ter coluna 'date' (ou 'd0' para fallback).")

    df["date"] = pd.to_datetime(df["date"], errors="coerce").dt.normalize()
    df = df[df["date"].notna()].copy()

    # normaliza numéricos
    for c in df.columns:
        if c == "date":
            continue
        df[c] = pd.to_numeric(df[c], errors="coerce")

    df = df.sort_values("date").reset_index(drop=True)
    return df

try:
    df = load_csv(path)
except Exception as e:
    st.error(f"Falha ao ler CSV: {type(e).__name__}: {e}")
    st.stop()

# -----------------------------
# Range filter
# -----------------------------
min_d = df["date"].min().date()
max_d = df["date"].max().date()

c1, c2, c3 = st.columns([1, 1, 2])
with c1:
    start = st.date_input("Start", value=min_d, min_value=min_d, max_value=max_d, key="t60_pnl_start")
with c2:
    end = st.date_input("End", value=max_d, min_value=min_d, max_value=max_d, key="t60_pnl_end")
with c3:
    st.caption(f"Range disponível: {min_d} → {max_d} | Linhas: {len(df):,}")

if start > end:
    st.error("Start não pode ser > End.")
    st.stop()

dff = df[(df["date"] >= pd.Timestamp(start)) & (df["date"] <= pd.Timestamp(end))].copy()
if dff.empty:
    st.warning("Sem linhas no range.")
    st.stop()

# -----------------------------
# View mode (R$ vs %)
# -----------------------------
st.subheader("Modo de visualização")
view_mode = st.radio(
    "Escolha a métrica",
    options=["R$ (pnl_total / pnl_excess_vs_cdi)", "% (pnl_total_pct / pnl_excess_pct)"],
    horizontal=True,
)

if view_mode.startswith("R$"):
    col_total = "pnl_total"
    col_excess = "pnl_excess_vs_cdi" if "pnl_excess_vs_cdi" in dff.columns else "pnl_excess"
    y_title = "PnL (R$)"
    cum_title = "PnL acumulado (R$)"
else:
    col_total = "pnl_total_pct"
    col_excess = "pnl_excess_pct"
    y_title = "PnL (%)"
    cum_title = "PnL acumulado (%)"

def _get_series(name: str) -> pd.Series:
    if name not in dff.columns:
        return pd.Series(index=dff.index, dtype=float)
    return pd.to_numeric(dff[name], errors="coerce").replace([np.inf, -np.inf], np.nan)

s_total = _get_series(col_total)
s_excess = _get_series(col_excess)

# -----------------------------
# KPIs
# -----------------------------
st.subheader("KPIs")

c1, c2, c3, c4 = st.columns(4)
with c1:
    st.metric("Dias", f"{dff['date'].nunique():,}")
with c2:
    if s_total.notna().any():
        st.metric(f"{col_total} (soma)", f"{float(s_total.fillna(0).sum()):,.4f}" if view_mode.startswith("%") else f"{float(s_total.fillna(0).sum()):,.2f}")
    else:
        st.metric(f"{col_total} (soma)", "—")
with c3:
    if s_excess.notna().any():
        st.metric(f"{col_excess} (soma)", f"{float(s_excess.fillna(0).sum()):,.4f}" if view_mode.startswith("%") else f"{float(s_excess.fillna(0).sum()):,.2f}")
    else:
        st.metric(f"{col_excess} (soma)", "—")
with c4:
    st.metric("Último dia", str(dff["date"].max().date()))

st.divider()

# -----------------------------
# Charts: daily
# -----------------------------
st.subheader("Série diária")

fig = go.Figure()
if s_total.notna().any():
    fig.add_trace(go.Scatter(x=dff["date"], y=s_total, mode="lines", name=col_total))
if s_excess.notna().any():
    fig.add_trace(go.Scatter(x=dff["date"], y=s_excess, mode="lines", name=col_excess))

fig.update_layout(
    title=f"PnL diário — {view_mode}",
    xaxis_title="Data",
    yaxis_title=y_title,
)

st.plotly_chart(fig, use_container_width=True, key=f"pnl_daily_{pick_name}_{view_mode}_{start}_{end}")

# -----------------------------
# Charts: cumulative
# -----------------------------
st.subheader("Acumulado")

fig2 = go.Figure()

if view_mode.startswith("R$"):
    # cum sum
    if s_total.notna().any():
        fig2.add_trace(go.Scatter(x=dff["date"], y=s_total.fillna(0).cumsum(), mode="lines", name=f"cum_{col_total}"))
    if s_excess.notna().any():
        fig2.add_trace(go.Scatter(x=dff["date"], y=s_excess.fillna(0).cumsum(), mode="lines", name=f"cum_{col_excess}"))
else:
    # cumprod em % (pnl_pct é retorno em decimal)
    if s_total.notna().any():
        eq = (1.0 + s_total.fillna(0)).cumprod() - 1.0
        fig2.add_trace(go.Scatter(x=dff["date"], y=eq, mode="lines", name=f"cum_{col_total}"))
    if s_excess.notna().any():
        eqe = (1.0 + s_excess.fillna(0)).cumprod() - 1.0
        fig2.add_trace(go.Scatter(x=dff["date"], y=eqe, mode="lines", name=f"cum_{col_excess}"))

fig2.update_layout(
    title=f"{cum_title} — {view_mode}",
    xaxis_title="Data",
    yaxis_title=cum_title,
)

st.plotly_chart(fig2, use_container_width=True, key=f"pnl_cum_{pick_name}_{view_mode}_{start}_{end}")

# -----------------------------
# Table
# -----------------------------
st.divider()
st.subheader("Tabela (últimas linhas)")

preferred = [c for c in ["date", "d_prev", "price_col", col_total, col_excess, "traded_notional_abs", "G_trading_cost", "H_borrow_cost"] if c in dff.columns]

# inclui também as colunas A..I se existirem
maybe_parts = [c for c in dff.columns if len(c) == 1 and c.upper() in list("ABCDEFGHI")]
cols = preferred + [c for c in maybe_parts if c not in preferred]

# resto (para não “sumir” nada)
rest = [c for c in dff.columns if c not in cols]
cols = cols + rest

st.dataframe(dff[cols].tail(200), width="stretch", hide_index=True)


# -----------------------------
# Diagnostics (quality checks)
# -----------------------------
st.divider()
st.subheader("Diagnóstico (qualidade do insumo)")

def _col_exists(c: str) -> bool:
    return c in dff.columns

def _series(c: str) -> pd.Series:
    if c not in dff.columns:
        return pd.Series(index=dff.index, dtype=float)
    return pd.to_numeric(dff[c], errors="coerce")

# Flags/contadores comuns no seu CSV
cdi_r = _series("cdi_daily_r")
used_yf = _series("used_yahoo_fallback")  # pode vir como 0/1
miss_prev = _series("missing_px_prev_n")
miss_d0 = _series("missing_px_d0_n")
filled_prev_from_d0 = _series("filled_prev_from_d0_n")
filled_d0_from_prev = _series("filled_d0_from_prev_n")
n_prices = _series("n_tickers_prices")
traded_abs = _series("traded_notional_abs")

# Converte used_yahoo_fallback em bool se for numérico
used_yf_bool = None
if _col_exists("used_yahoo_fallback"):
    used_yf_bool = dff["used_yahoo_fallback"].astype(str).str.lower().isin(["1", "true", "yes"])

# KPIs
k1, k2, k3, k4 = st.columns(4)

with k1:
    if cdi_r.notna().any():
        st.metric("Dias CDI=0", f"{int((cdi_r.fillna(0) == 0).sum()):,}")
    else:
        st.metric("Dias CDI=0", "—")

with k2:
    if used_yf_bool is not None:
        st.metric("Dias Yahoo fallback", f"{int(used_yf_bool.sum()):,}")
    else:
        st.metric("Dias Yahoo fallback", "—")

with k3:
    if miss_d0.notna().any():
        st.metric("missing_px_d0_n (máx)", f"{int(miss_d0.fillna(0).max()):,}")
    else:
        st.metric("missing_px_d0_n (máx)", "—")

with k4:
    if miss_prev.notna().any():
        st.metric("missing_px_prev_n (máx)", f"{int(miss_prev.fillna(0).max()):,}")
    else:
        st.metric("missing_px_prev_n (máx)", "—")

# Gráfico de missing (se existir)
if _col_exists("missing_px_d0_n") or _col_exists("missing_px_prev_n"):
    st.subheader("Missing prices por dia")
    figm = go.Figure()
    if _col_exists("missing_px_d0_n"):
        figm.add_trace(go.Scatter(x=dff["date"], y=miss_d0.fillna(0), mode="lines", name="missing_px_d0_n"))
    if _col_exists("missing_px_prev_n"):
        figm.add_trace(go.Scatter(x=dff["date"], y=miss_prev.fillna(0), mode="lines", name="missing_px_prev_n"))
    figm.update_layout(
        title="Missing prices (D0 / D-1)",
        xaxis_title="Data (d0)",
        yaxis_title="Qtd tickers",
    )
    st.plotly_chart(figm, use_container_width=True, key=f"diag_missing_{pick_name}_{view_mode}_{start}_{end}")

# Tabelas rápidas de “piores dias”
st.subheader("Dias críticos (top)")
top_n = 10

diag_cols = ["date"]
for c in ["d_prev","pnl_total","pnl_total_pct","traded_notional_abs","missing_px_d0_n","missing_px_prev_n","filled_prev_from_d0_n","filled_d0_from_prev_n","n_tickers_prices","used_yahoo_fallback"]:
    if c in dff.columns:
        diag_cols.append(c)

diag = dff[diag_cols].copy()

tabs = st.tabs(["Maior |PnL|", "Maior notional", "Mais missing D0", "Mais missing D-1"])

with tabs[0]:
    if "pnl_total" in diag.columns:
        tmp = diag.copy()
        tmp["abs_pnl"] = pd.to_numeric(tmp["pnl_total"], errors="coerce").abs()
        st.dataframe(tmp.sort_values("abs_pnl", ascending=False).head(top_n), width="stretch", hide_index=True)
    else:
        st.info("Sem coluna pnl_total.")

with tabs[1]:
    if "traded_notional_abs" in diag.columns:
        st.dataframe(diag.sort_values("traded_notional_abs", ascending=False).head(top_n), width="stretch", hide_index=True)
    else:
        st.info("Sem coluna traded_notional_abs.")

with tabs[2]:
    if "missing_px_d0_n" in diag.columns:
        st.dataframe(diag.sort_values("missing_px_d0_n", ascending=False).head(top_n), width="stretch", hide_index=True)
    else:
        st.info("Sem coluna missing_px_d0_n.")

with tabs[3]:
    if "missing_px_prev_n" in diag.columns:
        st.dataframe(diag.sort_values("missing_px_prev_n", ascending=False).head(top_n), width="stretch", hide_index=True)
    else:
        st.info("Sem coluna missing_px_prev_n.")

st.download_button(
    "Baixar CSV filtrado",
    data=dff.to_csv(index=False, encoding="utf-8"),
    file_name=f"{path.stem}_{start}_{end}.csv",
    mime="text/csv",
)