import streamlit as st
from pathlib import Path
import pandas as pd
import numpy as np
import plotly.graph_objects as go
import plotly.express as px

from core.runner import project_root_from_file

ROOT = project_root_from_file(Path(__file__))
LEGACY = ROOT / "data" / "processed" / "Legacy"

st.title("Asset Attribution")
st.caption(f"Fonte: {LEGACY}")

# -----------------------------
# Inputs
# -----------------------------
tag = st.text_input("TAG", value=st.session_state.get("tag_attr", "adj")).strip()
st.session_state["tag_attr"] = tag

# Detect available months
pattern = f"resultado_carteira_*_eco_{tag}.xlsx"
files = sorted(LEGACY.glob(pattern))

if not files:
    st.warning(f"Nenhum arquivo encontrado com padrao `{pattern}`.")
    st.stop()

# Extract YYYY-MM from filenames
def _month_from_file(f: Path) -> str:
    # resultado_carteira_YYYY_MM_eco_adj.xlsx
    parts = f.stem.split("_")
    # parts: ['resultado', 'carteira', 'YYYY', 'MM', 'eco', 'adj']
    return f"{parts[2]}-{parts[3]}"

available_months = [_month_from_file(f) for f in files]
file_map = dict(zip(available_months, files))

# Default: ultimos 12 meses
default_start_idx = max(0, len(available_months) - 12)

col1, col2 = st.columns(2)
with col1:
    start_month = st.selectbox("Mes inicio", available_months, index=default_start_idx)
with col2:
    end_month = st.selectbox("Mes fim", available_months, index=len(available_months) - 1)

if start_month > end_month:
    st.error("Mes inicio deve ser <= Mes fim.")
    st.stop()

selected_months = [m for m in available_months if start_month <= m <= end_month]
st.caption(f"{len(selected_months)} meses selecionados: {selected_months[0]} a {selected_months[-1]}")

st.divider()

# -----------------------------
# Load & cache data
# -----------------------------
COLS_NEEDED = [
    "date", "ticker", "ret_1d", "weight", "adj_weight",
    "daily_pnl", "adj_daily_pnl", "part_PnL", "adj_part_PnL",
    "ranking", "annualized_volatility",
    # GICS sectors
    "GICS_Utilities", "GICS_Industrials", "GICS_Financials",
    "GICS_Consumer_Discretionary", "GICS_Materials", "GICS_Energy",
    "GICS_Consumer_Staples", "GICS_Communication_Services",
    "GICS_Real_Estate", "GICS_Health_Care", "GICS_Information_Technology",
]


@st.cache_data(show_spinner=False)
def _load_single(path_str: str, cols: tuple) -> pd.DataFrame:
    """Load one Excel file with only needed columns."""
    try:
        df = pd.read_excel(path_str, sheet_name="Sheet1", engine="openpyxl")
        df.columns = [str(c).strip() for c in df.columns]
        keep = [c for c in cols if c in df.columns]
        return df[keep]
    except Exception:
        return pd.DataFrame()


def load_months(month_list: list, _tag: str) -> pd.DataFrame:
    frames = []
    bar = st.progress(0, text="Carregando arquivos...")
    n = len(month_list)
    for i, m in enumerate(month_list):
        bar.progress((i + 1) / n, text=f"Carregando {m} ({i+1}/{n})...")
        f = file_map.get(m)
        if f is None or not f.exists():
            continue
        part = _load_single(str(f), tuple(COLS_NEEDED))
        if not part.empty:
            frames.append(part)
    bar.empty()
    if not frames:
        return pd.DataFrame()
    out = pd.concat(frames, ignore_index=True)
    out["date"] = pd.to_datetime(out["date"], errors="coerce")
    return out


df = load_months(selected_months, tag)

if df.empty:
    st.warning("Sem dados para o periodo selecionado.")
    st.stop()

# Filter only active positions
if "adj_weight" in df.columns:
    df_active = df[df["adj_weight"].abs() > 1e-9].copy()
else:
    df_active = df[df["weight"].abs() > 1e-9].copy()

pnl_col = "adj_part_PnL" if "adj_part_PnL" in df.columns else "part_PnL"

# Detect GICS sector per ticker
gics_cols = [c for c in df_active.columns if c.startswith("GICS_")]


if gics_cols:
    # Vectorized sector detection: find column with value 1 for each row
    gics_df = df_active[gics_cols].fillna(0)
    sector_labels = [g.replace("GICS_", "").replace("_", " ") for g in gics_cols]
    # idxmax across columns, then map to clean name
    sector_idx = gics_df.values.argmax(axis=1)
    has_any = gics_df.values.max(axis=1) > 0
    df_active["sector"] = pd.Series(
        [sector_labels[i] if has_any[j] else "Outro" for j, i in enumerate(sector_idx)],
        index=df_active.index,
    )
    sector_map = (
        df_active.groupby("ticker")["sector"]
        .agg(lambda x: x.value_counts().index[0])
    )
else:
    sector_map = pd.Series(dtype=str)

# -----------------------------
# 1. Top / Bottom Contributors
# -----------------------------
st.subheader("Top / Bottom Contributors")

agg = (
    df_active.groupby("ticker")
    .agg(
        pnl_total=(pnl_col, "sum"),
        pnl_mean=(pnl_col, "mean"),
        days_in_port=("date", "count"),
        avg_weight=("adj_weight" if "adj_weight" in df_active.columns else "weight", "mean"),
    )
    .reset_index()
)

total_days = df_active["date"].nunique()
agg["pct_days"] = (agg["days_in_port"] / total_days * 100).round(1)

if not sector_map.empty:
    agg["sector"] = agg["ticker"].map(sector_map).fillna("Outro")
else:
    agg["sector"] = "N/A"

# Remove tickers with zero PnL (blacklisted or never active)
agg = agg[agg["pnl_total"].abs() > 1e-9]
agg = agg.sort_values("pnl_total", ascending=False).reset_index(drop=True)

n_show = st.slider("Quantos ativos mostrar (top + bottom)", 5, 50, 20)

top = agg.head(n_show)
bottom = agg.tail(n_show).iloc[::-1]

col_top, col_bot = st.columns(2)

fmt_cols = {
    "pnl_total": "%.4f",
    "pnl_mean": "%.6f",
    "avg_weight": "%.4f",
}

_attr_pct_cols = ["pnl_total", "pnl_mean", "avg_weight"]
_attr_fmt = {c: "{:.2%}" for c in _attr_pct_cols}
_attr_fmt["pct_days"] = "{:.1f}"

def _attr_color(v):
    try:
        return "color: red" if float(v) < 0 else ""
    except (ValueError, TypeError):
        return ""

_display_cols = ["ticker", "sector", "pnl_total", "pnl_mean", "pct_days", "avg_weight"]

with col_top:
    st.markdown("**Top contributors**")
    st.dataframe(
        top[_display_cols].style.format(_attr_fmt, na_rep="").map(_attr_color, subset=_attr_pct_cols),
        hide_index=True,
    )

with col_bot:
    st.markdown("**Bottom contributors**")
    st.dataframe(
        bottom[_display_cols].style.format(_attr_fmt, na_rep="").map(_attr_color, subset=_attr_pct_cols),
        hide_index=True,
    )

st.divider()

# -----------------------------
# 2. Contribuicao por Setor
# -----------------------------
if not sector_map.empty:
    st.subheader("Contribuicao por Setor")

    sector_agg = (
        agg.groupby("sector")
        .agg(pnl_total=("pnl_total", "sum"), n_tickers=("ticker", "count"))
        .sort_values("pnl_total")
        .reset_index()
    )

    colors = ["#ef4444" if v < 0 else "#22c55e" for v in sector_agg["pnl_total"]]

    fig_sector = go.Figure()
    fig_sector.add_trace(
        go.Bar(
            y=sector_agg["sector"],
            x=sector_agg["pnl_total"],
            orientation="h",
            marker_color=colors,
            text=sector_agg["n_tickers"].apply(lambda x: f"{x} ativos"),
            textposition="auto",
        )
    )
    fig_sector.update_layout(
        title="PnL por Setor (GICS)",
        xaxis_title="PnL total (contribuicao)",
        yaxis_title="",
        height=400,
    )
    st.plotly_chart(fig_sector, use_container_width=True, key="sector_bar")

    st.divider()

# -----------------------------
# 3. Retorno acumulado top/bottom
# -----------------------------
st.subheader("PnL Acumulado — Top & Bottom ativos")

n_lines = st.slider("Quantos ativos no grafico", 3, 20, 10, key="n_lines")
top_tickers = agg.head(n_lines)["ticker"].tolist()
bottom_tickers = agg.tail(n_lines)["ticker"].tolist()

plot_tickers = top_tickers + bottom_tickers
df_plot = df_active[df_active["ticker"].isin(plot_tickers)].copy()
df_plot = df_plot.sort_values(["ticker", "date"])
df_plot["cum_pnl"] = df_plot.groupby("ticker")[pnl_col].cumsum()

fig_cum = go.Figure()
for tk in top_tickers:
    sub = df_plot[df_plot["ticker"] == tk]
    fig_cum.add_trace(go.Scatter(x=sub["date"], y=sub["cum_pnl"], mode="lines", name=tk, line=dict(width=2)))

for tk in bottom_tickers:
    sub = df_plot[df_plot["ticker"] == tk]
    fig_cum.add_trace(go.Scatter(x=sub["date"], y=sub["cum_pnl"], mode="lines", name=tk, line=dict(width=1, dash="dot")))

fig_cum.update_layout(
    title=f"PnL acumulado — Top {n_lines} (solido) & Bottom {n_lines} (pontilhado)",
    xaxis_title="Data",
    yaxis_title="PnL acumulado",
    height=500,
    legend=dict(font=dict(size=10)),
)
st.plotly_chart(fig_cum, use_container_width=True, key="cum_pnl_chart")

st.divider()

# -----------------------------
# 4. Hit Rate por Ticker
# -----------------------------
st.subheader("Hit Rate por Ticker")

hit = (
    df_active.groupby("ticker")
    .apply(
        lambda g: pd.Series({
            "total_days": len(g),
            "positive_days": (g[pnl_col] > 0).sum(),
            "hit_rate": (g[pnl_col] > 0).mean() * 100,
            "avg_pnl": g[pnl_col].mean(),
            "pnl_total": g[pnl_col].sum(),
        }),
        include_groups=False,
    )
    .reset_index()
)

if not sector_map.empty:
    hit["sector"] = hit["ticker"].map(sector_map).fillna("Outro")

# Filter tickers with minimum presence
min_days = st.number_input("Minimo de dias no portfolio", min_value=1, value=20, step=5)
hit_filtered = hit[hit["total_days"] >= min_days].sort_values("hit_rate", ascending=False).reset_index(drop=True)

_hit_pct = ["avg_pnl", "pnl_total"]
_hit_fmt = {c: "{:.2%}" for c in _hit_pct}
_hit_fmt["hit_rate"] = "{:.1f}"
_hit_fmt["total_days"] = "{:.0f}"
_hit_fmt["positive_days"] = "{:.0f}"

def _hit_color(v):
    try:
        return "color: red" if float(v) < 0 else ""
    except (ValueError, TypeError):
        return ""

st.dataframe(
    hit_filtered.style.format(_hit_fmt, na_rep="").map(_hit_color, subset=_hit_pct),
    hide_index=True,
)

st.divider()

# -----------------------------
# 5. Heatmap Mensal (ticker x mes)
# -----------------------------
st.subheader("Heatmap — PnL mensal por ativo")

st.caption("Top N ativos por PnL absoluto total")
n_heat = st.slider("Ativos no heatmap", 10, 50, 20, key="n_heat")

# Exclude tickers with zero total PnL (e.g. blacklisted assets)
agg_nonzero = agg[agg["pnl_total"].abs() > 1e-9]
top_abs = agg_nonzero.reindex(agg_nonzero["pnl_total"].abs().sort_values(ascending=False).index).head(n_heat)["ticker"].tolist()

df_heat = df_active[df_active["ticker"].isin(top_abs)].copy()
df_heat["month"] = df_heat["date"].dt.to_period("M").astype(str)

pivot = df_heat.pivot_table(index="ticker", columns="month", values=pnl_col, aggfunc="sum").fillna(0)

# Sort by total PnL
pivot["_total"] = pivot.sum(axis=1)
pivot = pivot.sort_values("_total", ascending=False).drop(columns="_total")

_heat_text = np.vectorize(lambda x: f"{x:.2%}")(pivot.values)

fig_heat = go.Figure(
    data=go.Heatmap(
        z=pivot.values,
        x=pivot.columns.tolist(),
        y=pivot.index.tolist(),
        colorscale="RdYlGn",
        zmid=0,
        text=_heat_text,
        texttemplate="%{text}",
        textfont=dict(size=9),
    )
)
fig_heat.update_layout(
    title=f"PnL mensal — Top {n_heat} ativos (por impacto absoluto)",
    xaxis_title="Mes",
    yaxis_title="Ticker",
    height=max(400, n_heat * 25),
)
st.plotly_chart(fig_heat, use_container_width=True, key="heatmap")

# -----------------------------
# 6. Download consolidado
# -----------------------------
st.divider()
st.subheader("Download")

csv = agg.to_csv(index=False).encode("utf-8")
st.download_button(
    "Baixar tabela completa (CSV)",
    data=csv,
    file_name=f"asset_attribution_{tag}_{start_month}_to_{end_month}.csv",
    mime="text/csv",
)
