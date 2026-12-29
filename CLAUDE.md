
## Objetivo

Responder, com dados públicos, a uma pergunta de negócio de uma operadora como a Vivo:

> Em quais municípios a banda larga fixa e a fibra têm mais espaço para crescer, e onde a Vivo pode agir?

Contexto: a fibra da Vivo alcança 32,4 mi de casas e tem 8,4 mi de clientes (take-up de ~26%, Telefônica Brasil 3T26).

O app tem **dois modos de decisão**, porque a presença da Vivo pesa de formas opostas em cada um (a concorrência não: HHI menor é melhor nos dois):

- **Expandir:** espaço para crescer, pouca presença da Vivo, mercado pouco dominado. São os municípios onde a Vivo **não tem rede de fibra** (mesmo que tenha algum cabo metálico legado).
- **Converter:** a Vivo já tem **rede de fibra** no município (>= 100 acessos de fibra da Vivo: 456 municípios), mas a participação ainda é baixa.

Cada município cai em um modo só (ou em "Sem dados", se faltar algum indicador do score).

## Stack

- Python 3.11+ (pandas 3.x e pyarrow 26 exigem 3.11 ou mais novo), `venv` + `requirements.txt`
- DuckDB fixado em **1.5.6**: o MCP (`mcp-server-motherduck` 1.1.1) exige essa versão, e o banco precisa ser escrito e lido pela mesma versão
- **DuckDB** (SQL) para ingestão, limpeza e indicadores; saída em **Parquet**
- **pandas** só nas bordas (entrada do IBGE, saída para o app)
- **Streamlit + Plotly** para o app; **geobr / geopandas** para a malha municipal
- Git pelo terminal, commits pequenos e frequentes (mensagens em inglês, no imperativo: `add download script`)

## Estrutura de pastas

```
radar-conectividade/
├── data/
│   ├── raw/          # ZIP e CSVs brutos (NUNCA vai para o Git)
│   └── gold/         # municipios.parquet, malha_municipios.geojson e pesos_critic.json
├── sql/
│   ├── 01_clean.sql
│   ├── 02_indicadores.sql
│   └── 03_score.sql
├── src/
│   ├── download.py   # baixa as bases para data/raw
│   ├── build.py      # roda os SQLs no DuckDB e gera data/gold
│   ├── malha.py      # baixa e simplifica a malha municipal para data/gold
│   ├── pesos.py      # pesos definidos pelos dados (CRITIC) para data/gold
│   ├── checks.py     # checagens de qualidade
│   └── sensibilidade.py  # análise de sensibilidade do score (só lê o gold)
├── app/
│   ├── streamlit_app.py
│   └── requirements.txt  # só as dependências do app (o Streamlit Cloud instala este)
├── .streamlit/
│   └── config.toml   # app no ar: tema escuro fixo com acento violeta; esconde detalhes de erro e opções de desenvolvedor
├── docs/
│   └── notas_dados.md    # estado atual, decisões, medidas e histórico (resultado trocado vai para a seção 16)
├── README.md         # em português, com resumo em inglês
├── requirements.txt
├── .gitignore
└── CLAUDE.md
```

Arquitetura em camadas: **raw → clean → gold → app**. Cada etapa deve poder ser refeita do zero com um comando.

## Fontes de dados

| Base | Uso | Onde |
|---|---|---|
| Anatel · Acessos de banda larga fixa (ZIP ~1 GB; inclui satélite/Starlink) | Densidade, % fibra, participação, HHI, crescimento, % via satélite | `https://www.anatel.gov.br/dadosabertos/paineis_de_dados/acessos/acessos_banda_larga_fixa.zip` · glossário: `https://www.anatel.gov.br/dadosabertos/PDA/Acessos/SCM/Glossario.pdf` · página: https://www.gov.br/anatel/pt-br/dados/dados-abertos |
| IBGE · Estimativas de população 2026 | Denominador da densidade (mesmo ano dos acessos da Anatel) | `https://ftp.ibge.gov.br/Estimativas_de_Populacao/Estimativas_2026/POP2026_20261029.xlsx` · página: https://www.ibge.gov.br/estatisticas/sociais/populacao/9103-estimativas-de-populacao.html |
| IBGE · Censo 2022 (domicílios, situação urbana/rural, rendimento domiciliar per capita) | Domicílios urbanos, % rural, poder aquisitivo | API do SIDRA: tabela **9922** (domicílios e moradores por situação Total/Urbana/Rural) e tabela **10295** (renda domiciliar per capita, média e mediana). URLs completas em `src/download.py` |
| Ipea · geobr | Malha municipal para o mapa (ano 2025, simplificada; `src/malha.py` gera `data/gold/malha_municipios.geojson`, que é o que o app lê) | https://github.com/ipeaGIT/geobr |

Chave de junção entre todas as bases: **código IBGE do município (7 dígitos)**.

Se um link mudar, procure o arquivo atual na página de dados abertos da fonte e atualize esta tabela.

## Problemas conhecidos nos dados (tratar e documentar no README)

- O campo de densidade da Anatel diz "por 100 domicílios", mas os números batem com "por 100 habitantes": **recalcular a densidade** com a população do IBGE. A densidade deste projeto é **por 100 habitantes**; a oficial da Anatel é por 100 domicílios (`Densidades.pdf`). Não comparar as duas diretamente e explicar isso no README.
- Parte da série de densidade vem sem código IBGE: usar sempre o código dos arquivos de acessos.
- "OUTROS" é um valor de `Grupo Econômico` que reúne ~12 mil CNPJs (40% dos acessos), **inclusive a Starlink**: nunca tratá-lo como um concorrente único. Cada linha mantém o CNPJ real, que é a chave confiável. No HHI, cada CNPJ dentro de "OUTROS" é um concorrente.
- Acesso ≠ cobertura: os dados mostram contratos, não onde a rede chega.
- Boa Esperança do Norte/MT (5101837, criado em 2025) está na população 2026 e na Anatel 2026 (5.571 municípios nas duas, 100% de cruzamento), mas **não existe no Censo 2022 nem na Anatel 2025**: fica sem domicílios, renda e crescimento.
- O último mês publicado pela Anatel costuma estar **incompleto** (provedores pequenos enviam com atraso), e meses isolados têm picos e vales de envio. Os acessos são a **mediana de 3 meses** por provedor e município, em torno do mês de referência registrado em `docs/notas_dados.md` (janela jul–set/2026, centro agosto; mês não enviado = 0), não automaticamente o último mês disponível.
- A Anatel **revisa a base** depois de publicar. Versão em uso: 30/11/2026 (hash na seção 2 das notas). Antes de trocar de versão, fazer um checkup como o da seção 7.
- Alguns provedores **declaram na cidade errada** ou param de declarar. Provedor grande que some do Expandir com queda total menor que 30% tem alerta próprio, sem efeito no score (ex.: Pitanga/PR).
- O município é uma média: sede urbana e área rural se misturam.

| Pilar | Indicador | Cálculo |
|---|---|---|
| Demanda | Domicílios urbanos | Censo 2022 |
| Saturação | Densidade (`densidade_score`) | acessos ÷ população × 100; no Expandir com queda de mais de 30%, a maior entre hoje e 12 meses antes |
| Poder aquisitivo | Renda domiciliar per capita (média) | Censo 2022 (não usar PIB per capita como renda) |
| Concorrência | HHI | soma dos quadrados das participações (em %) por município, 0–10.000 |
| Espaço de conversão (só no Converter) | Participação da Vivo | acessos do grupo Telefônica ÷ acessos totais |
| Apoio (ficha) | Domicílios sem banda larga | domicílios − acessos de Pessoa Física (piso em 0) |
| Apoio (ficha) | % via satélite | acessos de satélite ÷ acessos totais |
| Apoio (ficha e alerta de queda) | Crescimento 12 meses | variação de acessos entre o mês de referência e 12 meses antes, ligados pela data (sem `LAG`) |

Alertas na ficha:

- **Município urbano + % via satélite alta = possível demanda reprimida.**
- **Densidade muito baixa = possível sub-declaração** (provedores que não declaram à Anatel). No Expandir, tira o município do ranking: menos de 1 acesso por 100 habitantes ou menos de 10% da mediana do estado.
- **Queda forte em 12 meses = conferir antes de acreditar na oportunidade** (provedor que fechou ou que parou de declarar; a densidade cai). No Expandir, o score usa a maior densidade entre hoje e 12 meses antes (`densidade_score`).
- **Provedor grande sumiu = conferir se ele ainda atende** (só no Expandir, sem alerta de queda): tinha >= 20% dos acessos, não aparece nos 2 últimos meses da janela, e nenhum outro CNPJ ganhou >= 80% desse volume na saída (seria venda ou troca de CNPJ). Não muda o score.
- **Mercado já com fibra = crescer aqui é tirar clientes de concorrentes** (só no Expandir: >= 80% dos acessos por fibra e contratos de Pessoa Física para >= 80% dos domicílios; o score pode ser alto pelos outros pilares).

Os alertas marcam, não excluem, menos a sub-declaração no Expandir; os cortes ficam na CTE `regras` do `sql/03_score.sql`.

## Score

- Cada indicador vira **percentil** (0–1) **dentro do seu modo**, para que outliers não distorçam e para que o Converter (cidades maiores) não seja comparado com o Expandir. O score de um modo não é comparável com o do outro.
- Sentido: mais domicílios urbanos, menos densidade, mais renda e HHI menor são melhores nos dois modos. No Converter entra um quinto pilar, o **espaço de conversão** (participação da Vivo menor é melhor). A presença da Vivo pesa de forma oposta nos dois modos porque define quem está em cada um.
- Score = média ponderada dos percentis × 100. **Expandir: demanda 25%, saturação 30%, renda 30%, concorrência 15%. Converter: 20% por pilar.** O porquê está em `docs/notas_dados.md`, seção 15. Os pesos do Expandir aparecem em 4 lugares, que mudam juntos: `sql/03_score.sql`, `src/checks.py`, `src/sensibilidade.py` e `app/streamlit_app.py`.
- **Análise de sensibilidade** (`src/sensibilidade.py`): compara o ranking padrão com outros pesos (Spearman, top 20 mantido, posição do 1º). Spearman alto não prova que os pesos estão certos.
- O app oferece também **pesos iguais**, **definidos pelos dados (método CRITIC**, `src/pesos.py`: pesa mais o pilar que varia mais e repete menos os outros) e personalizados. Não há alvo público para "aprender" pesos com um modelo: o teste está em `docs/notas_dados.md`, seção 14.
- Nada de caixa-preta no MVP: cada ponto do score precisa ser explicável.

## Checagens de qualidade (src/checks.py)

- Número de municípios na gold (≈ 5.570/5.571) e lista dos que não cruzaram entre bases
- Código IBGE sem nulos e único na gold
- Participações de mercado entre 0 e 1 e somando ~1 por município
- Densidades plausíveis (sem negativos; investigar valores extremos)
- Score igual à média ponderada com os pesos de cada modo, sub-declaração do Expandir fora do ranking e `densidade_score` seguindo a regra
- São 44 no total; a lista com o porquê está em `docs/notas_dados.md`, seção 10

## Escopo

**MVP:** pipeline completa, indicadores, score com dois modos, app (mapa coroplético, filtro por UF, seletor de modo, pesos ajustáveis, ranking, ficha do município), README, deploy no Streamlit Community Cloud.

**Fora do MVP:**
- V2: modelo de penetração esperada. Target: acessos por 100 habitantes. Features: renda, domicílios, % rural, densidade demográfica, região. **Nenhuma variável da Vivo nas features.** Espaço para crescer = previsto − real, explicado com SHAP. Clusters e fichas escritas por LLM. Avaliar a tabela 9936 do Censo 2022 (domicílios com conexão à Internet) como medida de demanda. O SIDRA não publica quartis nem Gini da renda per capita por município.
- V3: previsão de crescimento em 12 meses, cobertura 4G/5G, análise por setor censitário, perguntas em linguagem natural que viram SQL.

**Subagentes** (em `.claude/agents/`):

- `data-profiler`: chamar quando uma base nova for baixada ou carregada pela primeira vez. Somente leitura; devolve um relatório curto de colunas, nulos, chaves e alertas.
- `sql-reviewer`: chamar depois de criar ou alterar qualquer arquivo em `sql/`. Somente leitura; aponta problemas e explica o porquê, sem reescrever o arquivo. As correções são discutidas e feitas com o José na conversa principal.

**MCP DuckDB** (`mcp-server-motherduck`, somente leitura por padrão): instalar depois que `data/radar.duckdb` existir, para o Claude consultar o banco diretamente ao explorar e validar dados. Quem escreve no banco é sempre o `src/build.py`.

```
claude mcp add duckdb --transport stdio -- uvx mcp-server-motherduck --db-path /caminho/absoluto/data/radar.duckdb
```

## Não fazer
- Não commitar nada de `data/raw/` nem arquivos grandes.
- Não coletar dados de sites de operadoras (scraping): termos de uso e manutenção.
- Não usar dados pessoais: tudo é público e agregado por município (LGPD).
- Não apresentar resultados ilustrativos como reais.

## Comandos (atualizar conforme o projeto evolui)

```
python -m src.download          # baixa as bases para data/raw
python -m src.build             # gera data/gold/municipios.parquet
python -m src.malha             # gera data/gold/malha_municipios.geojson (só precisa rodar uma vez)
python -m src.pesos             # gera data/gold/pesos_critic.json (rodar de novo depois do build)
python -m src.checks            # roda as checagens de qualidade
python -m src.sensibilidade     # análise de sensibilidade do score e explicação do 1º colocado
streamlit run app/streamlit_app.py
```
