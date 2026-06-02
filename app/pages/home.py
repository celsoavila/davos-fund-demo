import streamlit as st
from pathlib import Path

from core.runner import project_root_from_file

ROOT = project_root_from_file(Path(__file__))

st.title("Pipeline Inicial")
st.caption(f"Root: {ROOT}")

st.markdown("## Fluxo do Pipeline")

import streamlit.components.v1 as components

_MERMAID_HTML = """
<!DOCTYPE html>
<html>
<head>
  <script src="https://cdn.jsdelivr.net/npm/mermaid@11/dist/mermaid.min.js"></script>
  <style>
    body { margin: 0; padding: 0; background: transparent; }
    .mermaid { text-align: center; }
    .mermaid svg { max-width: 100% !important; height: auto !important; }
  </style>
</head>
<body>
  <div class="mermaid">
  graph LR
      A["1. Dados"] --> B["2. Dataset"]
      B --> C["3. Modelo NN"]
      C --> D["4. Predicao"]
      D --> E["5. Portfolio"]
      E --> F["6. Backtest"]
      F --> G["7. Visualizacao"]
      G --> H["8. Analytics"]
      E --> I["9. T60 Operacional"]
  </div>
  <script>
    mermaid.initialize({
      startOnLoad: true,
      theme: 'neutral',
      flowchart: { useMaxWidth: false, htmlLabels: true }
    });
    mermaid.run().then(() => {
      const svg = document.querySelector('.mermaid svg');
      if (svg) {
        svg.removeAttribute('height');
        svg.style.width = '100%';
        svg.style.height = 'auto';
      }
    });
  </script>
</body>
</html>
"""
components.html(_MERMAID_HTML, height=150)

st.markdown("""
**Resumo:** A partir de precos de mercado, indicadores economicos e fatores de empresas,
o pipeline trata os dados, treina um modelo de rede neural, gera predicoes e constroi
portfolios otimizados diariamente. A performance e avaliada via backtest, e o modulo T60
operacionaliza o rebalanceamento diario (T-60 min antes do fechamento).
""")

st.divider()

c1, c2, c3 = st.columns(3)

with c1:
    st.subheader("Config & Execucao")
    st.markdown("""
    - **Checklist** — Validacao de pre-requisitos
    - **Pipeline Runner** — Executar stages
    - **Artifacts** — Navegar outputs gerados
    - **Blacklist** — Gestao de exclusoes
    - **Glossario** — Referencia de fatores
    """)

with c2:
    st.subheader("Backtest & Performance")
    st.markdown("""
    - **Dashboard** — Timeseries, stats, rolling Sharpe
    - **NET Report** — Retorno liquido
    - **Stats** — Estatisticas detalhadas
    - **Fees** — Impacto de custos
    - **Breakdown** — Decomposicao anual + investor net
    """)

with c3:
    st.subheader("T60 Operations")
    st.markdown("""
    - **Console** — Workflow de templates T60
    - **Daily Monitor** — Monitoramento de execucao
    - **PnL Timeseries** — Serie de PnL operacional
    - **PnL per Asset** — Drill-down por ativo
    - **Audit** — Auditoria blacklist/backfill
    - **Editor** — Edicao de precos/dividendos/splits
    """)

st.divider()

c4, c5, c6 = st.columns(3)

with c4:
    st.subheader("Dados & Modelo")
    st.markdown("- **Test Set Distribution** — Analise da moda do retorno previsto")

with c5:
    st.subheader("Visualizacao")
    st.markdown("""
    - **Treemaps** — Composicao de posicoes
    - **Stability / Churn** — Turnover e estabilidade
    """)

with c6:
    st.subheader("Model Analytics")
    st.markdown("""
    - **SHAP** — Importancia de features
    - **Factor Premia** — Analise de premios
    - **Factor Exposure** — Exposicao a fatores
    """)
