import streamlit as st
from pathlib import Path
import datetime as dt
from streamlit import components

from core.runner import project_root_from_file, run_wrapper

ROOT = project_root_from_file(Path(__file__))
FIG = ROOT / "reports" / "figures"

st.title("Prod Stage 01 — Treemaps")

tag = st.text_input("TAG", value=st.session_state.get("tag_08", "adj")).strip()
st.session_state["tag_08"] = tag

st.subheader("1) Generate List (base)")
mode = st.selectbox("Modo (Generate_List)", ["teorico", "t60"], index=0)
last_n = st.number_input("Últimos N dias", min_value=1, max_value=250, value=1, step=1)

if mode == "teorico":
    month = st.text_input("Month (YYYY-MM) opcional", value="2026-03")
    args = [mode, tag, month, str(int(last_n))]
else:
    trade_date = st.date_input("Trade date (T60)", value=st.session_state.get("trade_date_date", dt.date(2026, 3, 20)))
    st.session_state["trade_date_date"] = trade_date
    args = [mode, tag, trade_date.strftime("%Y-%m-%d"), str(int(last_n))]

if st.button("Rodar Generate_List", type="primary"):
    rc, out = run_wrapper(ROOT, "P01_00_generate_list.py", args=args)
    st.code(out)

st.divider()
st.subheader("2) Treemap histórico (sem setor)")
c1, c2, c3 = st.columns(3)
with c1:
    start_ym = st.text_input("Start YM (YYYY-MM)", value="")
with c2:
    end_ym = st.text_input("End YM (YYYY-MM)", value="")
with c3:
    if st.button("Rodar Treemap Hist", type="primary"):
        a = [tag]
        if start_ym.strip():
            a.append(start_ym.strip())
        if end_ym.strip():
            a.append(end_ym.strip())
        rc, out = run_wrapper(ROOT, "P01_10_treemap_hist.py", args=a)
        st.code(out)

st.divider()
st.subheader("3) Treemap com setor (histórico)")
grouping = st.selectbox("Grouping", ["gics", "industry", "icb"], index=0, key="grp_hist")
lastn2 = st.number_input("Last N (hist sectors)", min_value=1, max_value=250, value=1, step=1, key="lastn_hist")
if st.button("Rodar Treemap Sectors (Hist)", type="primary"):
    rc, out = run_wrapper(ROOT, "P01_20_treemap_sectors.py", args=[tag, grouping, str(int(lastn2))])
    st.code(out)

st.divider()
st.subheader("4) Treemap T60 com setor")
grouping2 = st.selectbox("Grouping (T60)", ["gics", "industry", "icb"], index=0, key="grp_t60")
lastn3 = st.number_input("Last N (T60)", min_value=1, max_value=250, value=1, step=1, key="lastn_t60")
if st.button("Rodar Treemap Sectors (T60)", type="primary"):
    rc, out = run_wrapper(ROOT, "P01_30_treemap_t60_sectors.py", args=[tag, grouping2, str(int(lastn3))])
    st.code(out)

import re
import pandas as pd

st.divider()
st.subheader("Outputs — escolher data (Treemaps)")

if not FIG.exists():
    st.info("Sem reports/figures ainda.")
    st.stop()

# ------------- helpers -------------
def _extract_date_from_name(name: str) -> str | None:
    # aceita YYYY-MM-DD
    m = re.search(r"(20\d{2}-\d{2}-\d{2})", name)
    if m:
        return m.group(1)
    # aceita YYYY_MM_DD
    m = re.search(r"(20\d{2}_\d{2}_\d{2})", name)
    if m:
        return m.group(1).replace("_", "-")
    return None

def _extract_grouping(name: str) -> str | None:
    low = name.lower()
    for g in ["gics", "industry", "icb"]:
        if g in low:
            return g
    return None

def _extract_kind(name: str) -> str:
    low = name.lower()
    if "treemap_t60" in low or "treemap_t60_" in low:
        return "T60"
    if "treemap_" in low:
        return "Hist"
    return "Other"

# ------------- scan files -------------
all_png = list(FIG.glob("**/*.png"))
all_html = list(FIG.glob("**/*.html"))

rows = []
for p in all_png + all_html:
    d = _extract_date_from_name(p.name)
    g = _extract_grouping(p.name)
    kind = _extract_kind(p.name)
    if kind in ("T60", "Hist"):  # focar treemaps
        rows.append({
            "kind": kind,
            "grouping": g or "n/a",
            "date": d,
            "ext": p.suffix.lower(),
            "path": p,
            "mtime": p.stat().st_mtime,
        })

df = pd.DataFrame(rows)
if df.empty:
    st.warning("Não encontrei treemaps (png/html) em reports/figures ainda.")
    st.stop()

# remove sem data (caso algum html antigo)
df = df[df["date"].notna()].copy()
df["date"] = pd.to_datetime(df["date"], errors="coerce")
df = df[df["date"].notna()].copy()
df["date_str"] = df["date"].dt.strftime("%Y-%m-%d")

# ------------- selectors -------------
c1, c2, c3 = st.columns([1, 1, 2])
with c1:
    pick_kind = st.selectbox("Tipo", options=sorted(df["kind"].unique()), index=0)
with c2:
    # agrupa por grouping quando existir (T60/hist setorial)
    group_opts = sorted(df.loc[df["kind"] == pick_kind, "grouping"].unique())
    pick_group = st.selectbox("Grouping", options=group_opts, index=0)
with c3:
    import pandas as pd

    dates = sorted(df.loc[(df["kind"] == pick_kind) & (df["grouping"] == pick_group), "date_str"].unique())
    dates_dt = [pd.to_datetime(x).date() for x in dates]

    min_d = min(dates_dt)
    max_d = max(dates_dt)

    # chave por combinação (kind/grouping) pra lembrar corretamente
    state_key = f"treemap_pick_date__{pick_kind}__{pick_group}"

    # default: última data disponível, ou a salva no session_state (se ainda estiver no range)
    default_d = st.session_state.get(state_key, max_d)
    if not isinstance(default_d, dt.date):
        default_d = max_d
    default_d = min(max(default_d, min_d), max_d)

    pick_date_dt = st.date_input(
        "Data",
        value=default_d,
        min_value=min_d,
        max_value=max_d,
        key=f"{state_key}__widget",
    )

    # se a data escolhida não existir, cai para a mais próxima disponível
    if pick_date_dt not in set(dates_dt):
        nearest = min(dates_dt, key=lambda d: abs((d - pick_date_dt).days))
        st.warning(f"Não encontrei arquivos para {pick_date_dt}. Usando a data mais próxima disponível: {nearest}.")
        pick_date_dt = nearest

    # persiste no session_state (a escolhida/ajustada)
    st.session_state[state_key] = pick_date_dt

    pick_date = pd.Timestamp(pick_date_dt).strftime("%Y-%m-%d")

sub = df[(df["kind"] == pick_kind) & (df["grouping"] == pick_group) & (df["date_str"] == pick_date)].copy()
sub = sub.sort_values("ext")

st.caption(f"Encontrados: {len(sub)} arquivo(s) para {pick_kind}/{pick_group} em {pick_date}")

# ------------- display -------------
# PNG primeiro
pngs = sub[sub["ext"] == ".png"]["path"].tolist()
htmls = sub[sub["ext"] == ".html"]["path"].tolist()

if pngs:
    st.write("PNG(s):")
    for p in pngs:
        st.caption(str(p))
        st.image(str(p), use_container_width=True)
else:
    st.info("Nenhum PNG para esta data (talvez rodou sem export-png).")

if htmls:
    st.write("HTML(s):")
    pick_html = st.selectbox("Escolha HTML", options=[p.name for p in htmls], index=0)
    html_path = next(p for p in htmls if p.name == pick_html)
    st.caption(str(html_path))
    html_txt = html_path.read_text(encoding="utf-8", errors="ignore")
    components.v1.html(html_txt, height=700, scrolling=True)
else:
    st.info("Nenhum HTML para esta data.")

st.divider()
st.subheader("Fallback: arquivos mais recentes (debug)")

pngs_recent = sorted(all_png, key=lambda p: p.stat().st_mtime, reverse=True)[:8]
if pngs_recent:
    for p in pngs_recent:
        st.caption(str(p))