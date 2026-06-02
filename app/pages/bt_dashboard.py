import streamlit as st
from pathlib import Path
import pandas as pd
import numpy as np
import plotly.graph_objects as go

from core.runner import project_root_from_file, run_wrapper

ROOT = project_root_from_file(Path(__file__))
LEGACY = ROOT / "data" / "processed" / "Legacy"

st.title("Stage 08 — Dashboard")
st.caption(f"Legacy dir: {LEGACY}")

tag = st.text_input("TAG", value=st.session_state.get("tag_08", "adj")).strip()
st.session_state["tag_08"] = tag

# Paths (Stage 08_00)
f_ts = LEGACY / f"resultado_carteira_timeseries_{tag}.csv"
f_stats = LEGACY / f"resultado_carteira_stats_{tag}.csv"

# Paths (Stage 08_10)
f_pnl_xlsx = LEGACY / f"08 - 7 - Pnl diario_eco_{tag}.xlsx"
f_month_xlsx = LEGACY / f"8-1 - Monthly_Summaries_eco_{tag}.xlsx"

# 08e outputs (from timeseries)
f_08e_monthly = LEGACY / f"08e_resultado_carteira_stats_monthly_{tag}.csv"
f_08e_yearly = LEGACY / f"08e_resultado_carteira_stats_yearly_{tag}.csv"

# Auto-detect 08e-from-xlsx outputs for tag (can be multiple cum cols)
det_monthly_xlsx = sorted(LEGACY.glob(f"08e_resultado_carteira_stats_monthly_{tag}_*.csv"))
det_rolling_xlsx = sorted(LEGACY.glob(f"08e_resultado_carteira_stats_rolling_{tag}_*.csv"))

st.divider()

# ---------- Actions ----------
st.subheader("Executar (wrappers)")
c1, c2, c3, c4 = st.columns(4)

with c1:
    if st.button("Rodar 08_00", type="primary"):
        rc, out = run_wrapper(ROOT, "08_00_backtest_stats.py", args=[tag])
        st.code(out)

with c2:
    if st.button("Rodar 08_20 (timeseries)", type="primary"):
        rc, out = run_wrapper(ROOT, "08_20_periodic_stats_timeseries.py", args=[tag])
        st.code(out)

with c3:
    if st.button("Rodar 08_10 (strategies)", type="primary"):
        rc, out = run_wrapper(ROOT, "08_10_strategies.py", args=[tag])
        st.code(out)

with c4:
    cum_default = "base_ret_total_net_cum_global_net"
    cum_col = st.text_input("cum_col (08e-from-xlsx)", value=st.session_state.get("cum_col_08", cum_default))
    st.session_state["cum_col_08"] = cum_col
    if st.button("Rodar 08_30 (xlsx→stats)", type="primary"):
        rc, out = run_wrapper(ROOT, "08_30_periodic_stats_xlsx.py", args=[tag, cum_col, "rolling"])
        st.code(out)

st.divider()

# ---------- File status ----------
st.subheader("Arquivos detectados")

def _flag(p: Path) -> str:
    return "✅" if p.exists() else "❌"

st.write(f"- Timeseries (08_00): `{f_ts}` {_flag(f_ts)}")
st.write(f"- Stats (08_00): `{f_stats}` {_flag(f_stats)}")
st.write(f"- PnL diário (08_10): `{f_pnl_xlsx}` {_flag(f_pnl_xlsx)}")
st.write(f"- Monthly summaries (08_10): `{f_month_xlsx}` {_flag(f_month_xlsx)}")
st.write(f"- 08e monthly (timeseries): `{f_08e_monthly}` {_flag(f_08e_monthly)}")
st.write(f"- 08e yearly (timeseries): `{f_08e_yearly}` {_flag(f_08e_yearly)}")

if det_monthly_xlsx:
    st.write(f"- 08e monthly (from xlsx): {len(det_monthly_xlsx)} arquivo(s)")
if det_rolling_xlsx:
    st.write(f"- 08e rolling (from xlsx): {len(det_rolling_xlsx)} arquivo(s)")

st.divider()

# ---------- 08_00 timeseries ----------
if f_ts.exists():
    st.subheader("08_00 — Timeseries")
    st.caption("PnL **bruto** (pnl = adj_daily_pnl + pnl_cash). Sem custo de turnover, sem fees de adm/performance.")
    df_ts = pd.read_csv(f_ts)
    df_ts.columns = [str(c).strip() for c in df_ts.columns]
    if "date" in df_ts.columns:
        df_ts["date"] = pd.to_datetime(df_ts["date"], errors="coerce")
        df_ts = df_ts[df_ts["date"].notna()].sort_values("date").reset_index(drop=True)

    # Format: pct columns in %, factor columns as-is, negatives in red
    _factor_cols = {"carteira_factor", "cdi_factor_cum", "excesso_factor"}
    _pct_cols = [c for c in df_ts.columns if c not in _factor_cols and c != "date"]

    def _color_neg(v):
        try:
            return "color: red" if float(v) < 0 else ""
        except (ValueError, TypeError):
            return ""

    _fmt = {c: "{:.2%}" for c in _pct_cols}
    _fmt.update({c: "{:.4f}" for c in _factor_cols if c in df_ts.columns})

    st.dataframe(
        df_ts.tail(200).style.format(_fmt, na_rep="").map(_color_neg, subset=_pct_cols),
        width="stretch",
        hide_index=True,
    )

    # Equity plot
    fig_eq = go.Figure()
    if "carteira_factor" in df_ts.columns:
        fig_eq.add_trace(go.Scatter(x=df_ts["date"], y=df_ts["carteira_factor"], mode="lines", name="carteira_factor"))
    if "cdi_factor_cum" in df_ts.columns:
        fig_eq.add_trace(go.Scatter(x=df_ts["date"], y=df_ts["cdi_factor_cum"], mode="lines", name="cdi_factor_cum"))
    if "excesso_factor" in df_ts.columns:
        fig_eq.add_trace(go.Scatter(x=df_ts["date"], y=df_ts["excesso_factor"], mode="lines", name="excesso_factor"))

    fig_eq.update_layout(title="Equity (08_00)", xaxis_title="Data", yaxis_title="Fator")
    st.plotly_chart(fig_eq, use_container_width=True, key=f"eq_0800_{tag}")

    # Drawdown carteira_factor
    if "carteira_factor" in df_ts.columns:
        s = pd.to_numeric(df_ts["carteira_factor"], errors="coerce").replace([np.inf, -np.inf], np.nan)
        s = s.ffill()
        if s.notna().any():
            peak = s.cummax()
            dd = s / peak - 1.0
            fig_dd = go.Figure()
            fig_dd.add_trace(go.Scatter(x=df_ts["date"], y=dd, mode="lines", name="drawdown"))
            fig_dd.update_layout(title="Drawdown (08_00 carteira_factor)", xaxis_title="Data", yaxis_title="DD", yaxis_tickformat=".1%")
            st.plotly_chart(fig_dd, use_container_width=True, key=f"dd_0800_{tag}")

    # Histogram (pnl / ret_excesso)
    for col in ["pnl", "ret_excesso"]:
        if col in df_ts.columns:
            x = pd.to_numeric(df_ts[col], errors="coerce").dropna()
            if not x.empty:
                fig_h = go.Figure()
                fig_h.add_trace(go.Histogram(x=x, nbinsx=80, name=col))
                fig_h.update_layout(title=f"Distribuição — {col} (08_00)", xaxis_title=col, yaxis_title="freq")
                st.plotly_chart(fig_h, use_container_width=True, key=f"hist_0800_{tag}_{col}")
            break

# ---------- 08_00 stats ----------
if f_stats.exists():
    st.subheader("08_00 — Stats")
    df_stats = pd.read_csv(f_stats)

    _stats_pct = ["cagr_carteira", "cagr_cdi", "ret_total_carteira", "ret_total_cdi",
                  "vol_anu_carteira", "vol_anu_excesso", "max_drawdown_carteira", "max_drawdown_cdi",
                  "hit_ratio_carteira", "melhor_dia_ret", "pior_dia_ret"]
    _stats_pct_present = [c for c in _stats_pct if c in df_stats.columns]
    _stats_fmt = {c: "{:.2%}" for c in _stats_pct_present}
    _stats_fmt.update({c: "{:.2f}" for c in ["sharpe_excesso", "calmar_carteira"] if c in df_stats.columns})

    def _stats_color(v):
        try:
            return "color: red" if float(v) < 0 else ""
        except (ValueError, TypeError):
            return ""

    st.dataframe(
        df_stats.style.format(_stats_fmt, na_rep="").map(_stats_color, subset=_stats_pct_present),
        width="stretch",
        hide_index=True,
    )

# ---------- 08_10 daily pnl xlsx (equity + rolling sharpe recalculado) ----------
if f_pnl_xlsx.exists():
    st.subheader("08_10 — PnL diário (XLSX)")
    st.caption(
        "Colunas sem sufixo (`base_ret_total`, `ls_dn_ret`, ...) são **brutas**. "
        "Colunas com `_net` já descontam **custo de turnover** (G). "
        "Fees de administração / performance **não** são aplicados aqui — ver páginas "
        "**Fee Analysis** (bt_fees) e **NET Report** (bt_net_report)."
    )

    try:
        dfx = pd.read_excel(f_pnl_xlsx)
        dfx.columns = [str(c).strip() for c in dfx.columns]
        if "date" in dfx.columns:
            dfx["date"] = pd.to_datetime(dfx["date"], errors="coerce")
            dfx = dfx[dfx["date"].notna()].sort_values("date").reset_index(drop=True)

        # Format 08_10 table: ret/cum columns in %, negatives in red
        _x_skip = {"date", "month", "custo_turnover", "custo_turnover_cum"}
        _x_weight_cols = {c for c in dfx.columns if "_w" in c and "rv" not in c}
        _x_rv_cols = {c for c in dfx.columns if "_rv_" in c}
        _x_pct_cols = [c for c in dfx.columns if c not in _x_skip and c not in _x_weight_cols and c not in _x_rv_cols]
        _x_fmt = {c: "{:.2%}" for c in _x_pct_cols}
        _x_fmt.update({c: "{:.4f}" for c in _x_weight_cols | _x_rv_cols if c in dfx.columns})
        _x_fmt.update({c: "{:.6f}" for c in ["custo_turnover", "custo_turnover_cum"] if c in dfx.columns})

        def _x_color(v):
            try:
                return "color: red" if float(v) < 0 else ""
            except (ValueError, TypeError):
                return ""

        st.dataframe(
            dfx.tail(200).style.format(_x_fmt, na_rep="").map(_x_color, subset=_x_pct_cols),
            width="stretch",
            hide_index=True,
        )

        cum_cols = [c for c in dfx.columns if "cum" in c.lower()]
        default = "base_ret_total_net_cum_global_net"
        if cum_cols:
            sel = st.selectbox(
                "Coluna cumulativa para plot (08_10)",
                options=cum_cols,
                index=cum_cols.index(default) if default in cum_cols else 0,
                key=f"sel_cum_{tag}",
            )
            y_vals = pd.to_numeric(dfx[sel], errors="coerce")
            last_date = dfx["date"].iloc[-1]
            last_val = float(y_vals.iloc[-1])
            last_date_str = pd.Timestamp(last_date).strftime("%d/%m/%Y")

            fig2 = go.Figure()
            fig2.add_trace(go.Scatter(
                x=dfx["date"], y=y_vals, mode="lines", name=sel,
                line=dict(color="#1a56db", width=2.5),
                fill="tozeroy", fillcolor="rgba(26, 86, 219, 0.08)",
            ))
            # Last point marker
            fig2.add_trace(go.Scatter(
                x=[last_date], y=[last_val], mode="markers",
                marker=dict(size=10, color="#1a56db", line=dict(width=2, color="white")),
                showlegend=False,
            ))
            # Label below the last point
            fig2.add_annotation(
                x=last_date, y=last_val,
                text=f"<b>{last_val:.0%}</b>",
                showarrow=False,
                yshift=-25,
                font=dict(size=22, color="#1a56db"),
            )
            # label dinamico: detecta se a coluna escolhida e NET (de turnover) ou bruta
            _is_net = "_net" in sel.lower()
            _scope = "NET de turnover" if _is_net else "BRUTO (sem custos)"
            _title = f"Rentabilidade acumulada — {sel}  •  {_scope}"
            fig2.update_layout(
                title=dict(
                    text=_title,
                    font=dict(size=18),
                ),
                xaxis_title="",
                yaxis_title="",
                yaxis_tickformat=".0%",
                height=500,
                plot_bgcolor="white",
                xaxis=dict(showgrid=True, gridcolor="rgba(0,0,0,0.05)", gridwidth=1),
                yaxis=dict(showgrid=True, gridcolor="rgba(0,0,0,0.1)", gridwidth=1, zeroline=True, zerolinecolor="rgba(0,0,0,0.2)"),
                margin=dict(t=60, b=40),
                showlegend=False,
            )
            st.plotly_chart(fig2, use_container_width=True, key=f"eq_0810_{tag}_{sel}")
        else:
            st.info("Não achei colunas *cum* neste XLSX.")

        # =========================
        # DIAGNÓSTICO: rolling Sharpe (NET vs CDI) + componentes
        # =========================
        need = {"date", "base_ret_total_net", "cdi_ret"}
        if need.issubset(set(dfx.columns)):
            ret_net = pd.to_numeric(dfx["base_ret_total_net"], errors="coerce").fillna(0.0)
            ret_cdi = pd.to_numeric(dfx["cdi_ret"], errors="coerce").fillna(0.0)
            excess = ret_net - ret_cdi

            st.subheader("Diagnóstico — Rolling Sharpe (NET vs CDI)")

            w = st.selectbox("Janela (pregões)", [63, 126, 252], index=0, key=f"diag_w_{tag}")
            std_floor = st.number_input("Std floor", value=1e-6, format="%.8f", key=f"diag_std_{tag}")

            # rolling mean/std do excesso
            roll_mean = excess.rolling(w, min_periods=w).mean()
            roll_std = excess.rolling(w, min_periods=w).std(ddof=0)
            roll_std = roll_std.where(roll_std > float(std_floor))

            roll_sh = (roll_mean / roll_std) * np.sqrt(252.0)

            diag = pd.DataFrame({
                "date": dfx["date"],
                "ret_net": ret_net,
                "ret_cdi": ret_cdi,
                "excess": excess,
                "roll_mean_excess": roll_mean,
                "roll_std_excess": roll_std,
                "roll_sharpe": roll_sh,
            }).dropna(subset=["date"]).sort_values("date")

            # 1) Rolling Sharpe
            tmp = diag.dropna(subset=["roll_sharpe"])
            figS = go.Figure()
            figS.add_trace(go.Scatter(x=tmp["date"], y=tmp["roll_sharpe"], mode="lines", name="rolling_sharpe"))
            figS.update_layout(title=f"Rolling Sharpe (NET vs CDI) — janela {w}", xaxis_title="Data", yaxis_title="Sharpe")
            st.plotly_chart(figS, use_container_width=True, key=f"diag_sh_{tag}_{w}")

            st.caption(
                f"Sharpe rolling: n={len(tmp)} | "
                f"min={tmp['roll_sharpe'].min():.2f} | med={tmp['roll_sharpe'].median():.2f} | max={tmp['roll_sharpe'].max():.2f}"
            )

            # 2) Componentes: mean e std (para ver se o problema é vol ~0 ou retorno)
            figC = go.Figure()
            tmp2 = diag.dropna(subset=["roll_mean_excess", "roll_std_excess"])
            figC.add_trace(go.Scatter(x=tmp2["date"], y=tmp2["roll_mean_excess"], mode="lines", name="roll_mean_excess"))
            figC.add_trace(go.Scatter(x=tmp2["date"], y=tmp2["roll_std_excess"], mode="lines", name="roll_std_excess"))
            figC.update_layout(title=f"Componentes do Sharpe — janela {w}", xaxis_title="Data", yaxis_title="valor")
            st.plotly_chart(figC, use_container_width=True, key=f"diag_comp_{tag}_{w}")

            # 3) Tabela curta — ret columns in %, sharpe as-is
            _diag_pct = ["ret_net", "ret_cdi", "excess", "roll_mean_excess", "roll_std_excess"]
            _diag_fmt = {c: "{:.2%}" for c in _diag_pct}
            _diag_fmt["roll_sharpe"] = "{:.2f}"

            def _diag_color(v):
                try:
                    return "color: red" if float(v) < 0 else ""
                except (ValueError, TypeError):
                    return ""

            st.dataframe(
                diag.tail(200).style.format(_diag_fmt, na_rep="").map(_diag_color, subset=_diag_pct),
                width="stretch",
                hide_index=True,
            )

        else:
            st.warning(f"XLSX 08_10 não tem colunas necessárias: {sorted(list(need))}. Colunas atuais: {list(dfx.columns)[:30]} ...")
    except Exception as e:
        st.error(f"Falha ao ler XLSX: {type(e).__name__}: {e}")

# ---------- 08e monthly (from timeseries) ----------
if f_08e_monthly.exists():
    st.subheader("08e — Monthly (from timeseries)")
    dfm = pd.read_csv(f_08e_monthly)

    # Format: pct columns, non-pct columns
    _m_skip = {"period", "start_date", "end_date", "n_days"}
    _m_non_pct = {"calmar_carteira", "sharpe_excess"}
    _m_pct = [c for c in dfm.columns if c not in _m_skip and c not in _m_non_pct]
    _m_fmt = {c: "{:.2%}" for c in _m_pct}
    _m_fmt.update({c: "{:.2f}" for c in _m_non_pct if c in dfm.columns})
    _m_fmt.update({"n_days": "{:.0f}"})

    def _m_color(v):
        try:
            return "color: red" if float(v) < 0 else ""
        except (ValueError, TypeError):
            return ""

    st.dataframe(
        dfm.style.format(_m_fmt, na_rep="").map(_m_color, subset=_m_pct),
        width="stretch",
        hide_index=True,
    )

    if "period" in dfm.columns and "ret_total" in dfm.columns:
        y = pd.to_numeric(dfm["ret_total"], errors="coerce").fillna(0.0)
        colors = ["#ef4444" if v < 0 else "#22c55e" for v in y]
        figm = go.Figure()
        figm.add_trace(go.Bar(x=dfm["period"].astype(str), y=y, name="ret_total", marker_color=colors))
        figm.update_layout(title="Retorno mensal (08e timeseries)", xaxis_title="Mes", yaxis_title="Retorno", yaxis_tickformat=".1%")
        st.plotly_chart(figm, use_container_width=True, key=f"bar_month_08e_{tag}")

# ---------- 08e monthly/rolling (from xlsx-derived csvs) ----------
if det_monthly_xlsx:
    st.subheader("08e — Monthly (from stage08 xlsx)")
    pick = st.selectbox("Arquivo monthly (xlsx-derived)", options=[p.name for p in det_monthly_xlsx], index=0, key=f"pick_m_{tag}")
    dfm2 = pd.read_csv(LEGACY / pick)

    _m2_skip = {"period", "start_date", "end_date", "n_days"}
    _m2_non_pct = {c for c in dfm2.columns if "calmar" in c.lower() or "sharpe" in c.lower()}
    _m2_pct = [c for c in dfm2.columns if c not in _m2_skip and c not in _m2_non_pct]
    _m2_fmt = {c: "{:.2%}" for c in _m2_pct}
    _m2_fmt.update({c: "{:.2f}" for c in _m2_non_pct if c in dfm2.columns})

    def _m2_color(v):
        try:
            return "color: red" if float(v) < 0 else ""
        except (ValueError, TypeError):
            return ""

    st.dataframe(
        dfm2.style.format(_m2_fmt, na_rep="").map(_m2_color, subset=_m2_pct),
        width="stretch",
        hide_index=True,
    )

if det_rolling_xlsx:
    st.subheader("08e — Rolling (from stage08 xlsx)")
    pick = st.selectbox("Arquivo rolling (xlsx-derived)", options=[p.name for p in det_rolling_xlsx], index=0, key=f"pick_r_{tag}")
    dfr = pd.read_csv(LEGACY / pick, na_values=["None", "none"])
    st.dataframe(dfr.tail(200), width="stretch", hide_index=True)
    # Plot do rolling sharpe (xlsx-derived) — agora que o CSV está consistente
    sh_cols = [c for c in dfr.columns if "sharpe" in c.lower()]
    if "date" in dfr.columns and sh_cols:
        dfr["date"] = pd.to_datetime(dfr["date"], errors="coerce")
        dfr = dfr[dfr["date"].notna()].sort_values("date")

        col_sh = st.selectbox(
            "Coluna rolling sharpe (xlsx-derived) para plot",
            options=sh_cols,
            index=0,
            key=f"pick_sh_{tag}_{pick}",
        )

        y = pd.to_numeric(dfr[col_sh], errors="coerce").replace([np.inf, -np.inf], np.nan)
        tmp = pd.DataFrame({"date": dfr["date"], "y": y}).dropna()

        fig_roll = go.Figure()
        fig_roll.add_trace(go.Scatter(x=tmp["date"], y=tmp["y"], mode="lines", name=col_sh))
        fig_roll.update_layout(title=f"Rolling Sharpe (xlsx-derived) — {col_sh}", xaxis_title="Data", yaxis_title="Sharpe")
        st.plotly_chart(fig_roll, use_container_width=True, key=f"roll_plot_{tag}_{pick}_{col_sh}")

        st.caption(f"{col_sh}: n={len(tmp)} | min={tmp['y'].min():.2f} | med={tmp['y'].median():.2f} | max={tmp['y'].max():.2f}")
    else:
        st.info("Sem colunas de sharpe ou sem coluna date no arquivo rolling.")

        
    st.info("Obs: o rolling xlsx-derived pode conter valores instáveis. Use o Rolling Sharpe (NET) recalculado acima.")