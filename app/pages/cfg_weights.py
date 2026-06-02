import streamlit as st
from pathlib import Path
import pandas as pd
import yaml
import plotly.graph_objects as go

from core.runner import project_root_from_file

ROOT = project_root_from_file(Path(__file__))
WEIGHTS_FILE = ROOT / "configs" / "weights.yaml"

# Default values (match current hardcoded values in stage_07_a_portfolio.py)
DEFAULT_CONFIG = {
    "vol_target": 0.08,
    "vol_target_enabled": True,
    "n_long": 18,
    "n_short": 8,
    "weights": {
        1: 0.060, 2: 0.055, 3: 0.050, 4: 0.045, 5: 0.040,
        6: 0.035, 7: 0.035, 8: 0.030, 9: 0.025, 10: 0.025,
        11: 0.025, 12: 0.025, 13: 0.025, 14: 0.020, 15: 0.020,
        16: 0.020, 17: 0.020, 18: 0.020,
        -1: -0.030, -2: -0.025, -3: -0.025, -4: -0.025,
        -5: -0.020, -6: -0.020, -7: -0.020, -8: -0.020,
    },
}


def load_config() -> dict:
    """Load weights config from YAML, or return defaults."""
    if WEIGHTS_FILE.exists():
        with open(WEIGHTS_FILE, "r") as f:
            cfg = yaml.safe_load(f)
        if cfg and "weights" in cfg:
            cfg["weights"] = {int(k): float(v) for k, v in cfg["weights"].items()}
            return cfg
    return DEFAULT_CONFIG.copy()


def save_config(cfg: dict):
    """Save weights config to YAML."""
    WEIGHTS_FILE.parent.mkdir(parents=True, exist_ok=True)
    with open(WEIGHTS_FILE, "w") as f:
        yaml.dump(cfg, f, default_flow_style=False, sort_keys=False)


def build_weights_table(n_long: int, n_short: int, weights: dict) -> pd.DataFrame:
    """Build a DataFrame for the editable table."""
    rows = []
    for r in range(1, n_long + 1):
        rows.append({"rank": r, "side": "LONG", "peso": weights.get(r, 0.020)})
    for r in range(1, n_short + 1):
        rows.append({"rank": -r, "side": "SHORT", "peso": weights.get(-r, -0.020)})
    return pd.DataFrame(rows)


def table_to_weights(df: pd.DataFrame) -> dict:
    """Convert table DataFrame back to weights dict."""
    return {int(row["rank"]): float(row["peso"]) for _, row in df.iterrows()}


# -----------------------------------------------
# UI
# -----------------------------------------------
st.title("Weight Editor")
st.caption(f"Config: {WEIGHTS_FILE}")

cfg = load_config()

# N Long / N Short / Vol Target
col1, col2, col3, col4 = st.columns([1, 1, 1, 1])
with col1:
    n_long = st.number_input("N Long", min_value=1, max_value=50, value=cfg["n_long"], step=1)
with col2:
    n_short = st.number_input("N Short", min_value=0, max_value=50, value=cfg["n_short"], step=1)
with col3:
    vol_target_enabled = st.toggle("Vol Targeting", value=cfg.get("vol_target_enabled", True))
with col4:
    vol_target = st.number_input("Vol Target", min_value=0.01, max_value=0.50, value=cfg["vol_target"], step=0.01, format="%.2f", disabled=not vol_target_enabled)

if not vol_target_enabled:
    st.info("Vol Targeting **desativado** — adj_vol_factor = 1.0 (pesos aplicados sem ajuste de volatilidade)")

st.divider()

# Build table
df_weights = build_weights_table(n_long, n_short, cfg["weights"])

st.subheader("Pesos por Rank")
st.caption("Edite a coluna 'peso' diretamente. Longs devem ser positivos, shorts negativos.")

edited_df = st.data_editor(
    df_weights,
    column_config={
        "rank": st.column_config.NumberColumn("Rank", disabled=True, format="%d"),
        "side": st.column_config.TextColumn("Side", disabled=True),
        "peso": st.column_config.NumberColumn("Peso", format="%.4f", min_value=-0.20, max_value=0.20, step=0.005),
    },
    hide_index=True,
    use_container_width=True,
    num_rows="fixed",
    key="weight_editor",
)

st.divider()

# -----------------------------------------------
# Preview / Validacao
# -----------------------------------------------
st.subheader("Preview")

longs = edited_df[edited_df["side"] == "LONG"]
shorts = edited_df[edited_df["side"] == "SHORT"]

sum_long = longs["peso"].sum()
sum_short = shorts["peso"].sum()
sum_total = sum_long + sum_short
cash = 1.0 - sum_long + abs(sum_short)  # shorts geram caixa

col_a, col_b, col_c, col_d = st.columns(4)
col_a.metric("Soma Long", f"{sum_long:.2%}")
col_b.metric("Soma Short", f"{sum_short:.2%}")
col_c.metric("Exposicao Liquida", f"{sum_total:.2%}")
col_d.metric("Cash (aprox)", f"{cash:.2%}")

# Warnings
if any(longs["peso"] <= 0):
    st.warning("Alguns pesos LONG estao <= 0. Pesos long devem ser positivos.")
if any(shorts["peso"] >= 0):
    st.warning("Alguns pesos SHORT estao >= 0. Pesos short devem ser negativos.")
if abs(sum_long) < 0.01:
    st.warning("Soma dos pesos long e muito pequena.")

# Chart
fig = go.Figure()
fig.add_trace(go.Bar(
    x=longs["rank"].astype(str),
    y=longs["peso"],
    name="LONG",
    marker_color="#22c55e",
))
if not shorts.empty:
    fig.add_trace(go.Bar(
        x=shorts["rank"].astype(str),
        y=shorts["peso"],
        name="SHORT",
        marker_color="#ef4444",
    ))
fig.update_layout(
    title="Curva de Pesos por Rank",
    xaxis_title="Rank",
    yaxis_title="Peso",
    yaxis_tickformat=".1%",
    height=350,
    barmode="relative",
)
st.plotly_chart(fig, use_container_width=True, key="weight_curve")

st.divider()

# -----------------------------------------------
# Actions
# -----------------------------------------------
col_save, col_restore = st.columns(2)

with col_save:
    if st.button("Salvar configuracao", type="primary"):
        new_weights = table_to_weights(edited_df)
        new_cfg = {
            "vol_target": float(vol_target),
            "vol_target_enabled": bool(vol_target_enabled),
            "n_long": int(n_long),
            "n_short": int(n_short),
            "weights": new_weights,
        }
        save_config(new_cfg)
        st.success(f"Salvo em: {WEIGHTS_FILE}")
        st.info("Rode o Full Pipeline (stages 07→12) para aplicar os novos pesos.")

with col_restore:
    if st.button("Restaurar padrao"):
        save_config(DEFAULT_CONFIG)
        # Clear data_editor state so it reloads from defaults
        for key in list(st.session_state.keys()):
            if "weight_editor" in str(key):
                del st.session_state[key]
        st.rerun()

# Show current YAML
if WEIGHTS_FILE.exists():
    with st.expander("Ver weights.yaml atual"):
        st.code(WEIGHTS_FILE.read_text(), language="yaml")
