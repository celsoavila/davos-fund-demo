import streamlit as st
from pathlib import Path
import pandas as pd
import numpy as np
import plotly.graph_objects as go

from core.runner import project_root_from_file

ROOT = project_root_from_file(Path(__file__))
LEGACY = ROOT / "data" / "processed" / "Legacy"

st.title("Net Delta (Posicao Liquida)")
st.caption("Exposicao liquida de cada estrategia como % do AUM ao longo do tempo")

tag = st.text_input("TAG", value=st.session_state.get("tag_08", "adj")).strip()
st.session_state["tag_08"] = tag

f_pnl = LEGACY / f"08 - 7 - Pnl diario_eco_{tag}.xlsx"

if not f_pnl.exists():
    st.warning(f"Arquivo nao encontrado: {f_pnl.name}. Rode Stage 08_10 primeiro.")
    st.stop()


@st.cache_data(show_spinner="Carregando dados...")
def load_data(path: str) -> pd.DataFrame:
    df = pd.read_excel(path)
    df.columns = [str(c).strip() for c in df.columns]
    df["date"] = pd.to_datetime(df["date"], errors="coerce")
    df = df[df["date"].notna()].sort_values("date").reset_index(drop=True)
    return df


df = load_data(str(f_pnl))

# Compute net delta for each strategy
# Long Bias: net = 1 - cash_w (long exposure only)
# LS Delta-Neutral: net = (1 - cash_w) + ls_dn_idx_w (long + short hedge)
# LS Risk-Neutral: net = (1 - cash_w) + ls_rn_idx_w
# Index Target: idx_target_w

deltas = pd.DataFrame({"date": df["date"]})

if "base_cash_w" in df.columns:
    base_cash = pd.to_numeric(df["base_cash_w"], errors="coerce").fillna(0)
    long_exposure = 1.0 - base_cash
    deltas["Long Bias"] = long_exposure

    if "ls_dn_idx_w" in df.columns:
        ls_dn_w = pd.to_numeric(df["ls_dn_idx_w"], errors="coerce").fillna(0)
        deltas["LS Delta-Neutral"] = long_exposure + ls_dn_w

    if "ls_rn_idx_w" in df.columns:
        ls_rn_w = pd.to_numeric(df["ls_rn_idx_w"], errors="coerce").fillna(0)
        deltas["LS Risk-Neutral"] = long_exposure + ls_rn_w

if "idx_target_w" in df.columns:
    deltas["Index Target"] = pd.to_numeric(df["idx_target_w"], errors="coerce").fillna(0)

strat_cols = [c for c in deltas.columns if c != "date"]

if not strat_cols:
    st.error("Colunas de peso nao encontradas no arquivo.")
    st.stop()

st.divider()

# -----------------------------------------------
# 1. Main chart: Net Delta over time
# -----------------------------------------------
st.subheader("Net Delta ao longo do tempo")

colors = {
    "Long Bias": "#1a56db",
    "LS Delta-Neutral": "#16a34a",
    "LS Risk-Neutral": "#dc2626",
    "Index Target": "#f59e0b",
}

fig = go.Figure()
for col in strat_cols:
    y = deltas[col]
    last_val = float(y.iloc[-1])
    fig.add_trace(go.Scatter(
        x=deltas["date"], y=y, mode="lines", name=col,
        line=dict(width=2, color=colors.get(col)),
    ))
    # Label on last point
    fig.add_annotation(
        x=deltas["date"].iloc[-1], y=last_val,
        text=f"<b>{last_val:.1%}</b>",
        showarrow=False, xshift=45,
        font=dict(size=12, color=colors.get(col, "black")),
    )

# Zero line
fig.add_hline(y=0, line_dash="dot", line_color="gray", opacity=0.5)

fig.update_layout(
    yaxis_tickformat=".0%",
    xaxis_title="",
    yaxis_title="Net Delta (% AUM)",
    height=500,
    plot_bgcolor="white",
    xaxis=dict(showgrid=True, gridcolor="rgba(0,0,0,0.05)"),
    yaxis=dict(showgrid=True, gridcolor="rgba(0,0,0,0.1)", zeroline=True, zerolinecolor="rgba(0,0,0,0.3)", range=[-0.5, 1.0]),
    legend=dict(orientation="h", y=-0.12),
)
st.plotly_chart(fig, use_container_width=True, key="net_delta_main")

st.divider()

# -----------------------------------------------
# 2. Components: Long exposure + Short exposure
# -----------------------------------------------
st.subheader("Decomposicao: Long vs Short")

components = pd.DataFrame({"date": df["date"]})

if "base_cash_w" in df.columns:
    components["Long (% AUM)"] = long_exposure

if "ls_dn_idx_w" in df.columns:
    components["Short LS-DN (% AUM)"] = pd.to_numeric(df["ls_dn_idx_w"], errors="coerce").fillna(0)

if "ls_rn_idx_w" in df.columns:
    components["Short LS-RN (% AUM)"] = pd.to_numeric(df["ls_rn_idx_w"], errors="coerce").fillna(0)

if "base_cash_w" in df.columns:
    components["Cash (% AUM)"] = base_cash

comp_cols = [c for c in components.columns if c != "date"]

fig2 = go.Figure()
comp_colors = {
    "Long (% AUM)": "#1a56db",
    "Short LS-DN (% AUM)": "#dc2626",
    "Short LS-RN (% AUM)": "#f97316",
    "Cash (% AUM)": "#9ca3af",
}

for col in comp_cols:
    fig2.add_trace(go.Scatter(
        x=components["date"], y=components[col], mode="lines", name=col,
        line=dict(width=1.5, color=comp_colors.get(col)),
    ))

fig2.add_hline(y=0, line_dash="dot", line_color="gray", opacity=0.5)

fig2.update_layout(
    yaxis_tickformat=".0%",
    xaxis_title="",
    yaxis_title="% AUM",
    height=400,
    plot_bgcolor="white",
    xaxis=dict(showgrid=True, gridcolor="rgba(0,0,0,0.05)"),
    yaxis=dict(showgrid=True, gridcolor="rgba(0,0,0,0.1)"),
    legend=dict(orientation="h", y=-0.15),
)
st.plotly_chart(fig2, use_container_width=True, key="net_delta_components")

st.divider()

# -----------------------------------------------
# 3. Summary stats table
# -----------------------------------------------
st.subheader("Estatisticas do Net Delta")

stats_rows = []
for col in strat_cols:
    s = deltas[col].dropna()
    stats_rows.append({
        "Estrategia": col,
        "Media": s.mean(),
        "Mediana": s.median(),
        "Min": s.min(),
        "Max": s.max(),
        "Std": s.std(),
        "Atual": s.iloc[-1] if len(s) > 0 else np.nan,
    })

df_stats = pd.DataFrame(stats_rows).set_index("Estrategia")

st.dataframe(
    df_stats.style.format("{:.2%}"),
    use_container_width=True,
)
