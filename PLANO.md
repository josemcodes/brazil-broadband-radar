# Plano do MVP: Radar de Conectividade Brasil

Prazo: **MVP no ar até 13/12/2026** (inscrição na Gupy até 14/12; o prazo oficial é 16/12).
Ritmo: cerca de 10–12 h por semana, ~25 h no total.
Regra geral: uma etapa por vez, um arquivo por vez, commit ao fim de cada etapa. Marque `[x]` ao concluir.

---

## Semana 1 (27/11 a 6/12): dados e pipeline

### Etapa 0: Preparação (1–2 h)
- [x] Python 3.11+ instalado (`python --version`)
- [x] `uv` instalado (necessário para o MCP do DuckDB mais tarde)
- [x] Git configurado (`git config --global user.name` / `user.email`)
- [x] Pasta `radar-conectividade/` com `CLAUDE.md`, `PLANO.md` e `.claude/agents/`
- [x] `venv` criado e ativado; interpretador selecionado no VS Code
- [x] `requirements.txt` com o mínimo para começar: `duckdb`, `pandas`, `pyarrow`, `requests` (o resto entra quando cada etapa precisar)
- [x] `.gitignore` com `data/raw/`, `.venv/`, `*.duckdb`, `__pycache__/`
- [x] `git init`, repositório público no GitHub, primeiro commit e push pelo terminal

**Pronto quando:** `python -c "import duckdb; print(duckdb.__version__)"` funciona no venv e o repositório aparece no GitHub.
**Aprender:** o que é um venv, para que serve o `.gitignore`, o ciclo `add → commit → push`.

### Etapa 1: Download (2 h)
- [x] `src/download.py` baixa o ZIP de banda larga fixa da Anatel e o glossário para `data/raw/`
- [x] Baixa a planilha de estimativas de população 2026 do IBGE
- [x] Tabelas do Censo 2022 (domicílios, urbano/rural, renda): localizar no SIDRA; se não der para baixar por script, baixar manualmente e anotar o número da tabela no CLAUDE.md (o README copia na Etapa 8)
- [x] O script não baixa de novo o que já existe (idempotente) e mostra o progresso

**Pronto quando:** `python -m src.download` deixa todos os arquivos em `data/raw/`.
**Aprender:** `requests` com download em partes (stream), `pathlib`, por que scripts idempotentes são úteis.

### Etapa 2: Exploração (2–3 h)
- [ ] Chamar o `data-profiler` nos CSVs da Anatel e nas tabelas do IBGE
- [ ] Ler o glossário da Anatel
- [ ] Anotar em `docs/notas_dados.md`: colunas que vamos usar, mês de referência (último mês disponível), como a tecnologia "satélite" e o grupo Telefônica aparecem, problemas encontrados

**Pronto quando:** você sabe responder, sem olhar, quais colunas formam cada indicador.
**Aprender:** `DESCRIBE`, `SUMMARIZE` e `read_csv` do DuckDB; ler documentação de base pública.

### Etapa 3: Camada clean (3–4 h)
- [ ] `src/build.py` cria `data/radar.duckdb` e roda os arquivos SQL em ordem
- [ ] `sql/01_clean.sql`: tipos corrigidos, código IBGE com 7 dígitos, grupos econômicos padronizados (Telefônica = Vivo), tecnologias agrupadas (fibra, cabo, satélite, outros), tabelas do IBGE limpas
- [ ] Chamar o `sql-reviewer` e discutir o que ele apontar
- [ ] Instalar o MCP do DuckDB (comando no CLAUDE.md)

**Pronto quando:** `python -m src.build` recria o banco do zero sem erro.
**Aprender:** CTEs, `CREATE OR REPLACE TABLE`, conectar Python ao DuckDB.

### Etapa 4: Indicadores (3–4 h)
- [ ] `sql/02_indicadores.sql`, uma linha por município no mês de referência:
  - acessos totais, densidade (acessos ÷ população × 100), % fibra, % satélite
  - participação da Vivo, número de prestadoras, HHI
  - crescimento em 12 meses (`LAG`)
  - do IBGE: população, domicílios, domicílios urbanos, % rural, renda domiciliar per capita
  - domicílios sem banda larga (domicílios − acessos, mínimo 0)
- [ ] Chamar o `sql-reviewer`

**Pronto quando:** dá para consultar qualquer município e os números fazem sentido (testar com 3 municípios que você conhece).
**Aprender:** window functions (`LAG`, `SUM() OVER`), joins pelo código IBGE, por que a granularidade importa.

### Etapa 5: Checagens de qualidade (1–2 h)
- [ ] `src/checks.py`: contagem de municípios (e lista dos que não cruzaram), chave sem nulos e única, participações entre 0 e 1 somando ~1, densidades sem negativos e extremos investigados

**Pronto quando:** `python -m src.checks` passa, ou falha com uma mensagem que explica o problema.
**Aprender:** testar dados, não só código.

---

## Semana 2 (7/12 a 13/12): score, app e entrega

### Etapa 6: Score (2–3 h)
- [ ] `sql/03_score.sql`: indicadores em percentil (`PERCENT_RANK`), pesos iguais entre os pilares, um score para cada modo (Expandir e Converter), alerta "urbano + muito satélite"
- [ ] Exportar `data/gold/municipios.parquet`
- [ ] Se sobrar tempo: análise de sensibilidade (Spearman entre rankings com pesos diferentes); se não, fica para janeiro

**Pronto quando:** o top 20 de cada modo existe e você consegue explicar por que o 1º colocado está lá.
**Aprender:** normalização por percentil, por que o sentido do indicador muda conforme o modo.

### Etapa 7: App em Streamlit (4–5 h)
- [ ] `requirements.txt` ganha `streamlit`, `plotly`, `geopandas`, `geobr`
- [ ] Malha municipal simplificada salva em `data/gold/` (o app não deve baixar a malha toda vez)
- [ ] `app/streamlit_app.py`: leitura do Parquet com cache, barra lateral (UF, modo, pesos por pilar), mapa coroplético, ranking, ficha do município com % via satélite e alerta

**Pronto quando:** `streamlit run app/streamlit_app.py` funciona e a mudança de modo ou de pesos atualiza mapa e ranking.
**Aprender:** modelo de execução do Streamlit (o script roda de novo a cada interação), `st.cache_data`.

### Etapa 8: README e deploy (2–3 h)
- [ ] README em inglês com resumo em português: problema, dados, método, resultados, limitações, como rodar, "Como usei IA no projeto"
- [ ] Prints ou GIF do app
- [ ] Deploy no Streamlit Community Cloud; link no topo do README
- [ ] Repositório fixado no perfil do GitHub

**Pronto quando:** alguém que nunca viu o projeto entende o que ele faz em 2 minutos e abre o app pelo link.

### Etapa 9: Candidatura (até 14/12)
- [ ] Ajustar os bullets do projeto no currículo para descrever só o que está pronto
- [ ] Link do app e do repositório no currículo e no LinkedIn
- [ ] Inscrição na Gupy (Expert, se ADS for aceito; Start em São Paulo)
- [ ] Post no LinkedIn com um insight e um gráfico do projeto

---

## Depois do MVP (janeiro em diante)
- V2: modelo de penetração esperada com SHAP (sem variáveis da Vivo), clusters, fichas escritas por LLM, análise de sensibilidade completa
- V3: previsão de crescimento em 12 meses, cobertura 4G/5G, análise por setor censitário, perguntas em linguagem natural que viram SQL
