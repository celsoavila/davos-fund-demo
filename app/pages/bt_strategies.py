import streamlit as st
from pathlib import Path
import pandas as pd
import numpy as np
import plotly.graph_objects as go

from core.runner import project_root_from_file

ROOT = project_root_from_file(Path(__file__))
LEGACY = ROOT / "data" / "processed" / "Legacy"

st.title("Comparativo de Estrategias")
st.caption(
    "Retornos sao **NET de custo de turnover** (colunas `base_ret_total_net`, `ls_dn_ret_net`, "
    "`ls_rn_ret_net`). Fees de administração / performance **não** entram aqui — ver páginas "
    "**Fee Analysis** e **NET Report**."
)

# Auto-discover TAGs disponiveis em LEGACY/08 - 7 - Pnl diario_eco_{tag}.xlsx
import re
_PAT = re.compile(r"^08 - 7 - Pnl diario_eco_(.+)\.xlsx$")
tags_disponiveis = sorted({m.group(1) for f in LEGACY.glob("08 - 7 - Pnl diario_eco_*.xlsx")
                          if (m := _PAT.match(f.name))})

if not tags_disponiveis:
    st.warning("Nenhum arquivo Stage 08 encontrado em " + str(LEGACY))
    st.stop()

# Selectbox + free text fallback
default_tag = st.session_state.get("tag_08", "adj")
default_idx = tags_disponiveis.index(default_tag) if default_tag in tags_disponiveis else 0

cT1, cT2 = st.columns([2, 3])
with cT1:
    tag = st.selectbox("TAG", options=tags_disponiveis, index=default_idx, key="tag_08_sel")
with cT2:
    # Modo comparativo: opcao de carregar segunda TAG lado a lado
    other_tags = [t for t in tags_disponiveis if t != tag]
    compare_tag = st.selectbox(
        "Comparar com TAG (opcional)",
        options=["(nenhum)"] + other_tags,
        index=0,
        key="tag_08_cmp",
    )
st.session_state["tag_08"] = tag

# Load daily PnL xlsx
f_pnl = LEGACY / f"08 - 7 - Pnl diario_eco_{tag}.xlsx"

if not f_pnl.exists():
    st.warning(f"Arquivo nao encontrado: {f_pnl.name}. Rode Stage 08_10 primeiro.")
    st.stop()


@st.cache_data(show_spinner="Carregando dados...")
def load_pnl(path: str) -> pd.DataFrame:
    df = pd.read_excel(path)
    df.columns = [str(c).strip() for c in df.columns]
    df["date"] = pd.to_datetime(df["date"], errors="coerce")
    df = df[df["date"].notna()].sort_values("date").reset_index(drop=True)
    return df


df = load_pnl(str(f_pnl))

# Strategy definitions
STRATEGIES = {
    "Long Bias (NET)": "base_ret_total_net",
    "LS Delta-Neutral (NET)": "ls_dn_ret_net",
    "LS Risk-Neutral (NET)": "ls_rn_ret_net",
    "CDI": "cdi_ret",
    "IBOV": "ibov_ret",
}

# Filter available strategies
available = {k: v for k, v in STRATEGIES.items() if v in df.columns}

if not available:
    st.error("Nenhuma coluna de retorno encontrada.")
    st.stop()

# -----------------------------------------------
# Date window selector
# -----------------------------------------------
st.subheader("Janela de analise")

min_date = df["date"].min().date()
max_date = df["date"].max().date()

col1, col2, col3 = st.columns([1, 1, 2])
with col1:
    start_date = st.date_input("Inicio", value=min_date, min_value=min_date, max_value=max_date)
with col2:
    end_date = st.date_input("Fim", value=max_date, min_value=min_date, max_value=max_date)
with col3:
    # Quick presets
    preset = st.selectbox("Preset", ["Custom", "YTD", "1 Ano", "2 Anos", "3 Anos", "Tudo"], index=5)

    if preset == "YTD":
        start_date = pd.Timestamp(f"{max_date.year}-01-01").date()
    elif preset == "1 Ano":
        start_date = (pd.Timestamp(max_date) - pd.DateOffset(years=1)).date()
    elif preset == "2 Anos":
        start_date = (pd.Timestamp(max_date) - pd.DateOffset(years=2)).date()
    elif preset == "3 Anos":
        start_date = (pd.Timestamp(max_date) - pd.DateOffset(years=3)).date()
    elif preset == "Tudo":
        start_date = min_date

# Filter data
mask = (df["date"].dt.date >= start_date) & (df["date"].dt.date <= end_date)
dfw = df[mask].copy().reset_index(drop=True)

n_days = len(dfw)
st.caption(f"{n_days} pregoes | {start_date} a {end_date}")

if n_days < 2:
    st.warning("Janela muito curta. Selecione pelo menos 2 pregoes.")
    st.stop()

st.divider()

# -----------------------------------------------
# Compute stats for each strategy
# -----------------------------------------------
ANNUAL_DAYS = 252


def compute_stats(returns: pd.Series, rf: pd.Series = None) -> dict:
    r = returns.dropna()
    n = len(r)
    if n == 0:
        return {k: np.nan for k in ["total_return", "cagr", "vol_anu", "sharpe", "max_dd", "calmar", "hit_rate", "best_day", "worst_day"]}

    # Cumulative
    cum = (1 + r).cumprod()
    total_ret = float(cum.iloc[-1] - 1)

    # CAGR
    years = n / ANNUAL_DAYS
    cagr = float((cum.iloc[-1]) ** (1 / years) - 1) if years > 0 and cum.iloc[-1] > 0 else np.nan

    # Volatility
    vol = float(r.std(ddof=1) * np.sqrt(ANNUAL_DAYS))

    # Sharpe (vs rf or vs 0)
    if rf is not None and len(rf) == len(r):
        excess = r.values - rf.values
    else:
        excess = r.values
    ex_mean = float(np.mean(excess))
    ex_std = float(np.std(excess, ddof=1))
    sharpe = float((ex_mean / ex_std) * np.sqrt(ANNUAL_DAYS)) if ex_std > 1e-10 else np.nan

    # Max Drawdown
    peak = cum.cummax()
    dd = cum / peak - 1
    max_dd = float(dd.min())

    # Calmar
    calmar = float(cagr / abs(max_dd)) if abs(max_dd) > 1e-10 else np.nan

    # Hit rate
    hit = float((r > 0).mean())

    return {
        "total_return": total_ret,
        "cagr": cagr,
        "vol_anu": vol,
        "sharpe": sharpe,
        "max_dd": max_dd,
        "calmar": calmar,
        "hit_rate": hit,
        "best_day": float(r.max()),
        "worst_day": float(r.min()),
    }


# Compute stats for all strategies
rf_col = "cdi_ret" if "cdi_ret" in dfw.columns else None
rf_series = pd.to_numeric(dfw[rf_col], errors="coerce").fillna(0) if rf_col else None

rows = []
for name, col in available.items():
    ret = pd.to_numeric(dfw[col], errors="coerce").fillna(0)
    # Don't subtract rf for CDI itself
    rf_for_sharpe = rf_series if name != "CDI" else None
    stats = compute_stats(ret, rf=rf_for_sharpe)
    stats["strategy"] = name
    rows.append(stats)

df_stats = pd.DataFrame(rows).set_index("strategy")

# -----------------------------------------------
# 1. Stats table
# -----------------------------------------------
st.subheader("Estatisticas comparativas")

st.dataframe(
    df_stats.style.format({
        "total_return": "{:.2%}",
        "cagr": "{:.2%}",
        "vol_anu": "{:.2%}",
        "sharpe": "{:.2f}",
        "max_dd": "{:.2%}",
        "calmar": "{:.2f}",
        "hit_rate": "{:.1%}",
        "best_day": "{:.2%}",
        "worst_day": "{:.2%}",
    }),
    use_container_width=True,
)

# -----------------------------------------------
# 1b. Comparativo entre TAGs (se compare_tag selecionado)
# -----------------------------------------------
df_cmp = None
if compare_tag and compare_tag != "(nenhum)":
    f_pnl_cmp = LEGACY / f"08 - 7 - Pnl diario_eco_{compare_tag}.xlsx"
    if not f_pnl_cmp.exists():
        st.warning(f"Comparativo: arquivo nao encontrado para TAG {compare_tag}.")
    else:
        df_cmp_full = load_pnl(str(f_pnl_cmp))
        mask_c = (df_cmp_full["date"].dt.date >= start_date) & (df_cmp_full["date"].dt.date <= end_date)
        df_cmp = df_cmp_full[mask_c].copy().reset_index(drop=True)

        st.subheader(f"Comparativo: {tag} vs {compare_tag}")

        rf_col_cmp = "cdi_ret" if "cdi_ret" in df_cmp.columns else None
        rf_series_cmp = pd.to_numeric(df_cmp[rf_col_cmp], errors="coerce").fillna(0) if rf_col_cmp else None
        available_cmp = {k: v for k, v in STRATEGIES.items() if v in df_cmp.columns}

        rows_cmp = []
        for strat_name, strat_col in available.items():
            if strat_col not in available_cmp.values():
                continue
            ret_a = pd.to_numeric(dfw[strat_col], errors="coerce").fillna(0)
            ret_b = pd.to_numeric(df_cmp[strat_col], errors="coerce").fillna(0)
            sa = compute_stats(ret_a, rf=rf_series if strat_name != "CDI" else None)
            sb = compute_stats(ret_b, rf=rf_series_cmp if strat_name != "CDI" else None)
            rows_cmp.append({
                "strategy": strat_name,
                f"CAGR ({tag})":      sa["cagr"],
                f"CAGR ({compare_tag})":   sb["cagr"],
                f"Sharpe ({tag})":    sa["sharpe"],
                f"Sharpe ({compare_tag})": sb["sharpe"],
                f"MaxDD ({tag})":     sa["max_dd"],
                f"MaxDD ({compare_tag})":  sb["max_dd"],
            })
        df_cmp_stats = pd.DataFrame(rows_cmp).set_index("strategy")
        st.dataframe(
            df_cmp_stats.style.format({
                f"CAGR ({tag})": "{:.2%}",
                f"CAGR ({compare_tag})": "{:.2%}",
                f"Sharpe ({tag})": "{:.2f}",
                f"Sharpe ({compare_tag})": "{:.2f}",
                f"MaxDD ({tag})": "{:.2%}",
                f"MaxDD ({compare_tag})": "{:.2%}",
            }),
            use_container_width=True,
        )

        # Equity comparativo — grid com TODAS as estrategias (subplots)
        from plotly.subplots import make_subplots
        compare_strats = [k for k in available.keys() if k not in ("CDI", "IBOV")
                          and STRATEGIES[k] in df_cmp.columns]

        if compare_strats:
            st.write("**Equity acumulada por estrategia (todas)**")

            n = len(compare_strats)
            ncols = 2
            nrows = (n + ncols - 1) // ncols
            fig_grid = make_subplots(
                rows=nrows, cols=ncols,
                subplot_titles=compare_strats,
                shared_xaxes=False,
                vertical_spacing=0.12,
                horizontal_spacing=0.08,
            )

            for i, strat_name in enumerate(compare_strats):
                r, c = (i // ncols) + 1, (i % ncols) + 1
                col = STRATEGIES[strat_name]
                ret_a = pd.to_numeric(dfw[col], errors="coerce").fillna(0)
                ret_b = pd.to_numeric(df_cmp[col], errors="coerce").fillna(0)
                cum_a = (1 + ret_a).cumprod() - 1
                cum_b = (1 + ret_b).cumprod() - 1

                fig_grid.add_trace(
                    go.Scatter(x=dfw["date"], y=cum_a, mode="lines", name=tag,
                               line=dict(color="#1a56db"), legendgroup=tag,
                               showlegend=(i == 0)),
                    row=r, col=c,
                )
                fig_grid.add_trace(
                    go.Scatter(x=df_cmp["date"], y=cum_b, mode="lines", name=compare_tag,
                               line=dict(color="#e85d26"), legendgroup=compare_tag,
                               showlegend=(i == 0)),
                    row=r, col=c,
                )
                fig_grid.update_yaxes(tickformat=".0%", row=r, col=c)

            fig_grid.update_layout(
                height=320 * nrows,
                title_text=f"Equity acumulada: {tag} vs {compare_tag}",
                legend=dict(orientation="h", y=-0.05),
            )
            st.plotly_chart(fig_grid, use_container_width=True, key="eq_cmp_grid")

st.divider()

# -----------------------------------------------
# 2. Equity curves
# -----------------------------------------------
st.subheader("Equity Curves (acumulado)")

fig_eq = go.Figure()
for name, col in available.items():
    ret = pd.to_numeric(dfw[col], errors="coerce").fillna(0)
    cum = (1 + ret).cumprod() - 1
    fig_eq.add_trace(go.Scatter(x=dfw["date"], y=cum, mode="lines", name=name))

fig_eq.update_layout(
    yaxis_tickformat=".0%",
    xaxis_title="Data",
    yaxis_title="Retorno acumulado",
    height=450,
    legend=dict(orientation="h", y=-0.15),
)
st.plotly_chart(fig_eq, use_container_width=True, key="equity_curves")

st.divider()

# -----------------------------------------------
# 3. Drawdown comparison
# -----------------------------------------------
st.subheader("Drawdown")

fig_dd = go.Figure()
for name, col in available.items():
    ret = pd.to_numeric(dfw[col], errors="coerce").fillna(0)
    cum = (1 + ret).cumprod()
    peak = cum.cummax()
    dd = cum / peak - 1
    fig_dd.add_trace(go.Scatter(x=dfw["date"], y=dd, mode="lines", name=name))

fig_dd.update_layout(
    yaxis_tickformat=".1%",
    xaxis_title="Data",
    yaxis_title="Drawdown",
    height=400,
    legend=dict(orientation="h", y=-0.15),
)
st.plotly_chart(fig_dd, use_container_width=True, key="drawdown_curves")

st.divider()

# -----------------------------------------------
# 4. Rolling Sharpe
# -----------------------------------------------
st.subheader("Rolling Sharpe")

window = st.selectbox("Janela (pregoes)", [63, 126, 252], index=0, key="roll_window")

fig_sh = go.Figure()
for name, col in available.items():
    if name == "CDI":
        continue
    ret = pd.to_numeric(dfw[col], errors="coerce").fillna(0)
    if rf_series is not None:
        excess = ret.values - rf_series.values
    else:
        excess = ret.values
    excess = pd.Series(excess)
    roll_mean = excess.rolling(window, min_periods=window).mean()
    roll_std = excess.rolling(window, min_periods=window).std(ddof=1)
    roll_sh = (roll_mean / roll_std.where(roll_std > 1e-10)) * np.sqrt(ANNUAL_DAYS)
    fig_sh.add_trace(go.Scatter(x=dfw["date"], y=roll_sh, mode="lines", name=name))

fig_sh.update_layout(
    xaxis_title="Data",
    yaxis_title="Sharpe",
    height=400,
    legend=dict(orientation="h", y=-0.15),
)
st.plotly_chart(fig_sh, use_container_width=True, key="rolling_sharpe")

st.divider()

# -----------------------------------------------
# 5. Monthly returns heatmap per strategy
# -----------------------------------------------
st.subheader("Retornos mensais por estrategia")

strat_sel = st.selectbox("Estrategia", list(available.keys()), index=0, key="month_strat")
col_sel = available[strat_sel]

dfw_m = dfw.copy()
dfw_m["year"] = dfw_m["date"].dt.year
dfw_m["month"] = dfw_m["date"].dt.month
ret_m = pd.to_numeric(dfw_m[col_sel], errors="coerce").fillna(0)
dfw_m["ret"] = ret_m

monthly = dfw_m.groupby(["year", "month"])["ret"].apply(lambda x: (1 + x).prod() - 1).reset_index()
pivot = monthly.pivot(index="year", columns="month", values="ret").fillna(0)
pivot.columns = ["Jan", "Fev", "Mar", "Abr", "Mai", "Jun", "Jul", "Ago", "Set", "Out", "Nov", "Dez"][:len(pivot.columns)]

# Add annual total
pivot["Ano"] = pivot.apply(lambda row: (1 + row).prod() - 1, axis=1)

fig_heat = go.Figure(
    data=go.Heatmap(
        z=pivot.values,
        x=pivot.columns.tolist(),
        y=pivot.index.astype(str).tolist(),
        colorscale="RdYlGn",
        zmid=0,
        text=np.vectorize(lambda x: f"{x:.1%}")(pivot.values),
        texttemplate="%{text}",
        textfont=dict(size=11),
    )
)
fig_heat.update_layout(
    title=f"Retornos mensais — {strat_sel}",
    height=max(250, len(pivot) * 40),
)
st.plotly_chart(fig_heat, use_container_width=True, key="monthly_heatmap")

st.divider()

# -----------------------------------------------
# 6. Bar chart: annual returns side by side
# -----------------------------------------------
st.subheader("Retornos anuais — todas as estrategias")

dfw_a = dfw.copy()
dfw_a["year"] = dfw_a["date"].dt.year

fig_bar = go.Figure()
for name, col in available.items():
    ret = pd.to_numeric(dfw_a[col], errors="coerce").fillna(0)
    annual = dfw_a.assign(ret=ret).groupby("year")["ret"].apply(lambda x: (1 + x).prod() - 1)
    fig_bar.add_trace(go.Bar(x=annual.index.astype(str), y=annual.values, name=name))

fig_bar.update_layout(
    barmode="group",
    yaxis_tickformat=".0%",
    xaxis_title="Ano",
    yaxis_title="Retorno anual",
    height=400,
    legend=dict(orientation="h", y=-0.15),
)
st.plotly_chart(fig_bar, use_container_width=True, key="annual_bars")

st.divider()

# -----------------------------------------------
# 7. Individual Strategy Dashboards (tabs)
# -----------------------------------------------
st.subheader("Dashboard Individual por Estrategia")

# Only portfolio strategies (not CDI/IBOV benchmarks)
PORTFOLIO_STRATS = {k: v for k, v in available.items() if k not in ("CDI", "IBOV")}

def _card(label, value, color):
    st.markdown(
        f"""<div style="background:{color}; border-radius:10px; padding:14px 10px; text-align:center; margin-bottom:6px;">
            <div style="font-size:12px; color:rgba(255,255,255,0.85); font-weight:500;">{label}</div>
            <div style="font-size:24px; font-weight:700; color:white; margin-top:2px;">{value}</div>
        </div>""",
        unsafe_allow_html=True,
    )

tabs = st.tabs(list(PORTFOLIO_STRATS.keys()))

for tab, (strat_name, strat_col) in zip(tabs, PORTFOLIO_STRATS.items()):
    with tab:
        ret = pd.to_numeric(dfw[strat_col], errors="coerce").fillna(0)
        rf_for = rf_series if strat_name != "CDI" else None
        s = compute_stats(ret, rf=rf_for)

        # KPI Cards
        c1, c2, c3, c4, c5 = st.columns(5)
        with c1: _card("Retorno Total", f"{s['total_return']:.0%}", "#e85d26")
        with c2: _card("CAGR", f"{s['cagr']:.1%}", "#e85d26")
        with c3: _card("Sharpe", f"{s['sharpe']:.2f}", "#16a34a")
        with c4: _card("Vol Anual", f"{s['vol_anu']:.1%}", "#0ea5e9")
        with c5: _card("Max DD", f"{s['max_dd']:.1%}", "#dc2626")

        c6, c7, c8, c9, c10 = st.columns(5)
        with c6: _card("Hit Rate", f"{s['hit_rate']:.1%}", "#16a34a")
        with c7: _card("Calmar", f"{s['calmar']:.1f}" if np.isfinite(s['calmar']) else "N/A", "#16a34a")
        with c8: _card("Melhor Dia", f"{s['best_day']:.2%}", "#0ea5e9")
        with c9: _card("Pior Dia", f"{s['worst_day']:.2%}", "#dc2626")
        with c10: _card("Pregoes", f"{n_days:,}", "#6366f1")

        st.markdown("---")

        # Equity curve with label
        cum = (1 + ret).cumprod() - 1
        last_val = float(cum.iloc[-1])
        fig_e = go.Figure()
        fig_e.add_trace(go.Scatter(
            x=dfw["date"], y=cum, mode="lines", name=strat_name,
            line=dict(color="#1a56db", width=2.5),
            fill="tozeroy", fillcolor="rgba(26, 86, 219, 0.08)",
        ))
        fig_e.add_trace(go.Scatter(
            x=[dfw["date"].iloc[-1]], y=[last_val], mode="markers",
            marker=dict(size=10, color="#1a56db", line=dict(width=2, color="white")),
            showlegend=False,
        ))
        fig_e.add_annotation(
            x=dfw["date"].iloc[-1], y=last_val,
            text=f"<b>{last_val:.0%}</b>", showarrow=False, yshift=-25,
            font=dict(size=20, color="#1a56db"),
        )
        fig_e.update_layout(
            title=f"Retorno Acumulado — {strat_name}",
            yaxis_tickformat=".0%", height=400,
            plot_bgcolor="white", showlegend=False,
            xaxis=dict(showgrid=True, gridcolor="rgba(0,0,0,0.05)"),
            yaxis=dict(showgrid=True, gridcolor="rgba(0,0,0,0.1)"),
        )
        st.plotly_chart(fig_e, use_container_width=True, key=f"eq_ind_{strat_col}")

        # Drawdown
        cum_f = (1 + ret).cumprod()
        peak = cum_f.cummax()
        dd = cum_f / peak - 1
        fig_d = go.Figure()
        fig_d.add_trace(go.Scatter(x=dfw["date"], y=dd, mode="lines", name="Drawdown",
                                   line=dict(color="#dc2626"), fill="tozeroy", fillcolor="rgba(220,38,38,0.1)"))
        fig_d.update_layout(title=f"Drawdown — {strat_name}", yaxis_tickformat=".1%", height=300,
                           plot_bgcolor="white",
                           xaxis=dict(showgrid=True, gridcolor="rgba(0,0,0,0.05)"),
                           yaxis=dict(showgrid=True, gridcolor="rgba(0,0,0,0.1)"))
        st.plotly_chart(fig_d, use_container_width=True, key=f"dd_ind_{strat_col}")

        # Monthly heatmap
        dfw_mi = dfw.copy()
        dfw_mi["year"] = dfw_mi["date"].dt.year
        dfw_mi["month"] = dfw_mi["date"].dt.month
        dfw_mi["ret"] = ret.values
        monthly_i = dfw_mi.groupby(["year", "month"])["ret"].apply(lambda x: (1 + x).prod() - 1).reset_index()
        pivot_i = monthly_i.pivot(index="year", columns="month", values="ret").fillna(0)
        month_names = ["Jan", "Fev", "Mar", "Abr", "Mai", "Jun", "Jul", "Ago", "Set", "Out", "Nov", "Dez"]
        pivot_i.columns = month_names[:len(pivot_i.columns)]
        pivot_i["Ano"] = pivot_i.apply(lambda row: (1 + row).prod() - 1, axis=1)

        fig_hi = go.Figure(data=go.Heatmap(
            z=pivot_i.values, x=pivot_i.columns.tolist(), y=pivot_i.index.astype(str).tolist(),
            colorscale="RdYlGn", zmid=0,
            text=np.vectorize(lambda x: f"{x:.1%}")(pivot_i.values),
            texttemplate="%{text}", textfont=dict(size=11),
        ))
        fig_hi.update_layout(title=f"Retornos Mensais — {strat_name}", height=max(250, len(pivot_i) * 40))
        st.plotly_chart(fig_hi, use_container_width=True, key=f"heat_ind_{strat_col}")
