# Notas sobre os dados

Caderno da Etapa 2 (Exploração). Registra o que foi **verificado** nos arquivos, o que foi **decidido** e o que ainda está **em aberto**.
Regra: só entram números vistos em saídas reais; hipóteses e propostas ficam marcadas como tal.

**Status (28/11/2026):** Etapa 2 concluída (todas as bases perfiladas; glossário lido; mapa dos indicadores na seção 9). Etapa 3 em andamento: camada clean (`sql/01_clean.sql`) pronta e revisada pelo `sql-reviewer`; pendências na seção 10.

---

## 1. Decisões

| Decisão | Motivo | Data |
|---|---|---|
| **Mês de referência = agosto de 2026** | Setembro está incompleto: 897 CNPJs com acessos em agosto não enviaram setembro (1.112.577 acessos), contra 632 CNPJs (486.463) que sumiram de julho para agosto. No mesmo período os grandes cresceram (Vivo +63.385, Starlink +57.213, Claro +27.295). Usar setembro deprimiria a densidade e inflaria a participação dos grandes, inclusive da Vivo. | 28/11/2026 |
| **Crescimento em 12 meses = agosto/2026 vs agosto/2025** | Consequência da decisão anterior. Agosto/2025 está completo (seção 4). | 28/11/2026 |
| **Formato `_Colunas` + `UNPIVOT`** | Mesmo conteúdo do formato longo, ~7× menor em disco. | 27/11/2026 |
| **Fibra = `Meio de Acesso = 'Fibra'`** | `Meio de Acesso` é o meio físico; `Tecnologia = FTTH` aparece até com Rádio e Cabo Coaxial (seção 7). Em 2020 a Anatel passou a separar meio de acesso e tecnologia na coleta. | 28/11/2026 |
| **Indicadores de banda larga só com `Tipo de Produto = 'INTERNET'`** | M2M (máquina a máquina), LINHA_DEDICADA (circuito corporativo) e OUTROS não são banda larga de domicílio; juntos são ~1,6% dos acessos. | 28/11/2026 |
| **`TELEFONICA GLOBAL SOLUTIONS` fica fora da Vivo** | 2.169 acessos (0,03% do grupo); a própria Anatel a classifica em `OUTROS`. | 28/11/2026 |
| **DuckDB fixado em 1.5.6 (voltando do 2.0.1)** | O MCP `mcp-server-motherduck` 1.1.1 exige `duckdb==1.5.6` e não lia o banco criado pelo 2.0.1. Voltamos o venv e o `requirements.txt` e recriamos o banco. Testado: o MCP conta 5.571 linhas em `clean_populacao`, e `python -m src.build` recria o banco com o MCP ligado (graças a `--ephemeral-connections`). Não atualizar o DuckDB sem conferir a versão que o MCP exige. | 28/11/2026 |

As decisões sobre fibra, tipo de produto e `TELEFONICA GLOBAL SOLUTIONS` são **decisões nossas, pela evidência dos dados**: o glossário da Anatel (2019) não define essas colunas e o dicionário de dados atual não foi encontrado (seção 8). Documentar assim no README.

**Propostas a confirmar** (ainda não decididas):

- HHI por **CNPJ** quando `Grupo Econômico = 'OUTROS'` e por grupo nos demais (Etapa 4).
- Renda per capita: média (`v13431`) ou mediana (`v13534`) no score (Etapa 4). A mediana tem muitos empates (seção 6).
- Regra para o crescimento em 12 meses em municípios pequenos ou com variação extrema (Etapa 4).
- Tratamento dos picos de um mês só em agosto/2026 (Etapa 3 ou 5).
- Boa Esperança do Norte/MT sem dados do Censo: deixar vazio e marcar, ou estimar (Etapa 4).
- 26 municípios com população judicial: usar a estimativa do IBGE e marcar com `pop_judicial` (Etapa 4).

---

## 2. Arquivos em `data/raw/`

Todos gerados por `python -m src.download` (baixa e extrai; idempotente).

| Arquivo | Origem | Tamanho (bytes) | Uso |
|---|---|---|---|
| `acessos_banda_larga_fixa.zip` | Anatel, dados abertos | 1.074.819.318 | Fonte dos CSVs abaixo (27 arquivos, ~8,9 GB descompactados) |
| `anatel/Acessos_Banda_Larga_Fixa_2025_Colunas.csv` | extraído do ZIP | 157.645.104 | Crescimento em 12 meses |
| `anatel/Acessos_Banda_Larga_Fixa_2026_Colunas.csv` | extraído do ZIP | 147.608.246 | Mês de referência |
| `anatel/Acessos_Banda_Larga_Fixa_Total.csv` | extraído do ZIP | 3.549 | Total Brasil por mês: validar somas |
| `anatel/Densidades.pdf` | extraído do ZIP | 139.962 | Metadados da densidade da Anatel (seção 8) |
| `Glossario.pdf` | Anatel | 40.359 | Glossário de 2019 (seção 8) |
| `POP2026_20261029.xlsx` | IBGE, FTP | 291.627 | População 2026: denominador da densidade |
| `censo2022_t9922_domicilios_situacao.json` | SIDRA, tabela 9922 | 11.130.655 | Domicílios e moradores por situação (Total/Urbana/Rural) |
| `censo2022_t10295_renda_per_capita.json` | SIDRA, tabela 10295 | 6.964.561 | Renda domiciliar per capita média e mediana |

---

## 3. Anatel: formato e perfil de 2026 (`_2026_Colunas.csv`)

**956.898 linhas, 22 colunas** (13 descritivas + 9 de mês). UTF-8 com BOM, separador `;`, fim de linha `\r\n`, cabeçalho na 1ª linha.

**Leitura no DuckDB** (`read_csv` com auto-detecção):

- Separador, aspas e quebra de linha detectados corretamente.
- O BOM é removido sozinho: a primeira coluna vem como `CNPJ`, limpa. Acentos nos nomes também vêm certos.
- `CNPJ` vem como `VARCHAR` (certo: preserva o zero à esquerda; todos têm 14 dígitos).
- **Corrigir:** `Velocidade` vem como `VARCHAR` por causa da vírgula decimal → `decimal_separator=','` + tipo `DOUBLE`.
- **Corrigir:** `Código IBGE Município` vem como `BIGINT` → declarar `VARCHAR` (mesmo tipo das bases do IBGE).
- Colunas de mês vêm como `BIGINT` (certo). Ausência de envio aparece como **NULL**, nunca como zero; não há negativos.

**Colunas**, na ordem do cabeçalho: `CNPJ`, `Velocidade`, `Município`, `UF`, `Faixa de Velocidade`, `Tecnologia`, `Empresa`, `Porte da Prestadora`, `Tipo de Pessoa`, `Tipo de Produto`, `Código IBGE Município`, `Grupo Econômico`, `Meio de Acesso`, `2026-01` … `2026-09`.

**Valores distintos** (linhas / acessos em setembro de 2026):

| Coluna | Valores |
|---|---|
| `Tipo de Pessoa` | Pessoa Física 428.857 / 51.668.526 (88,7%); Pessoa Jurídica 528.041 / 6.575.396 |
| `Tipo de Produto` | INTERNET 828.769 / 57.311.669; LINHA_DEDICADA 104.257 / 459.916; M2M 5.707 / 391.679; OUTROS 18.165 / 80.658 |
| `Meio de Acesso` | Fibra 47.276.732; Cabo Coaxial 7.405.490; Rádio 1.856.850; Satélite 1.156.926; Cabo Metálico 547.924 |
| `Porte da Prestadora` | Pequeno Porte 780.167 / 34.312.077; Grande Porte 176.533 / 23.931.845; nulo 198 |
| `Faixa de Velocidade` | `> 34Mbps` 55.484.839 (95,3%); `2Mbps a 12Mbps` 1.087.162; `12Mbps a 34Mbps` 995.167; `512kbps a 2Mbps` 578.770; `0Kbps a 512Kbps` 97.984 (atenção: `kbps` minúsculo em uma faixa, `Kbps` em outra) |
| `Tecnologia` | 31 valores. Maiores: FTTH 45.133.748; HFC 7.313.586; ETHERNET 2.369.345; VSAT 1.150.462; Wi-Fi 884.221; FWA 659.351; FTTB 353.113 |

`Velocidade` está em **Mbps** (os mínimos e máximos de cada `Faixa de Velocidade` batem com essa unidade).

**Somas mensais vs. arquivo Total** (antes de qualquer filtro: o Total inclui todos os tipos de produto):

| Mês | Soma no `_Colunas` | Arquivo Total | Diferença |
|---|---|---|---|
| jan | 55.819.989 | 55.845.849 | −25.860 |
| fev | 56.429.992 | 56.456.202 | −26.210 |
| mar | 56.955.213 | 56.981.463 | −26.250 |
| abr | 57.390.270 | 57.390.270 | 0 |
| mai | 57.994.516 | 57.994.516 | 0 |
| jun | 58.431.609 | 58.431.609 | 0 |
| jul | 58.606.972 | 58.606.972 | 0 |
| **ago** | **58.701.490** | **58.701.490** | **0** |
| set | 58.243.922 | 58.243.922 | 0 |

- Jan–mar ficam ~26 mil abaixo (0,05%): provavelmente revisão posterior (o glossário avisa que os dados podem ser corrigidos). O `checks.py` deve tolerar essa diferença.
- CNPJs com acessos > 0 por mês: jun 10.962; jul 10.850; ago 10.610; set 10.054.

---

## 4. Anatel: perfil de 2025 (`_2025_Colunas.csv`)

| Item | 2025 | 2026 |
|---|---|---|
| Formato, 13 colunas descritivas (nomes e ordem), tipos detectados | iguais | iguais |
| Colunas de mês | `2025-01` … `2025-12` | `2026-01` … `2026-09` |
| Linhas | 990.497 | 956.898 |
| Municípios | **5.570** (sem 5101837) | 5.571 |
| Somas iguais às do Total | 12 de 12 meses | abr–set |
| Linhas sem Empresa/Grupo/Porte | 0 | 198 |
| Códigos com mais de uma grafia de nome | 0 | 24 |

- O mesmo `read_csv` (com `decimal_separator=','` e os tipos da seção 3) funciona nos dois anos: dá para juntar 2025 e 2026 numa só tabela longa.
- **Agosto/2025 está completo:** é o mês de 2025 com mais CNPJs enviando (9.807) e a menor perda de acessos do ano. Soma: **54.790.127** (bate com o Total).
- **Crescimento Brasil ago/2025 → ago/2026:** 54.790.127 → 58.701.490 = **+7,14%**.
- **Vivo:** 7.805.507 (14,25%) → 8.543.692 (14,55%) = +9,46%; os mesmos 2 CNPJs; presente em 1.856 → 2.164 municípios.
- **Novembro/2025 teve queda do mesmo tipo de setembro/2026** (780 CNPJs sem envio, −0,73%; 305 voltaram em dezembro): o atraso de envio é um padrão recorrente.

---

## 5. Como as coisas aparecem no dado (Anatel)

- **Municípios:** 5.571 códigos em 2026, todos com 7 dígitos e sem nulos, iguais aos 5.571 da população 2026 do IBGE. Boa Esperança do Norte/MT (5101837) aparece em 2026 a partir de abril; **não existe em 2025 nem no Censo 2022**.
- **Grupo Telefônica (Vivo):** só a grafia `TELEFONICA`, com `Empresa = VIVO` em 2 CNPJs: 02558157000162 e 03199519000139. Setembro/2026: 8.607.073 (14,78%).
- **"OUTROS":** 23.595.743 acessos em setembro/2026 (40,5%), **12.388 CNPJs** e 11.572 nomes. Cada CNPJ tem um único nome: **o CNPJ é a chave confiável**. A **Starlink** está em `OUTROS` (CNPJ 40154884000153, 994.020 acessos em set/2026): tratar "OUTROS" como um concorrente único distorceria o HHI.
- **O grupo econômico vale por linha e por mês, não por CNPJ:** 8 CNPJs trocam de grupo dentro de 2025 (ex.: ZAAZ passa de OUTROS a SKY em ago/2025; SKY vira `SKY/ZAAZ` em 2026; a Sempre é absorvida pela BRASIL TECPAR). Depois do `UNPIVOT`, usar o grupo da própria linha; nunca uma tabela fixa CNPJ → grupo.
- **A Oi trocou de CNPJ em mar/2025** (sempre no grupo OI): só afeta análises por CNPJ.
- **Satélite:** `Meio de Acesso = 'Satélite'`: 1.156.926 acessos (1,99%) em set/2026. Maiores: Starlink 994.020; Hughes 117.090; Claro 16.470; Viasat 10.327.
- **Top 10 grupos em set/2026:** OUTROS 23.595.743; TELECOM AMERICAS 10.903.905; TELEFONICA 8.607.073; OI 3.482.496; BRISANET 1.589.411; BRASIL TECPAR 1.387.961; VERO 1.290.026; GIGA MAIS FIBRA 1.276.717; DESKTOP 1.195.706; TELECOM ITALIA 938.371.

---

## 6. IBGE

### SIDRA (tabelas 9922 e 10295)

- `read_json` lê o array e detecta todas as colunas como `VARCHAR`. **O primeiro objeto (cabeçalho com descrições) vira uma linha**: filtrar com `regexp_full_match(D1C, '[0-9]{7}')`.
- Formato longo: uma linha por medida. **Pivotar para uma linha por município antes do join**, senão o join com a Anatel multiplica as linhas.
- Campos: `V` = valor como texto (ponto decimal); `D1C` = código do município; `D1N` = nome no formato **`"São Paulo - SP"`** (com hífen; a nota anterior dizia "(SP)" por engano); `D2C` = variável; `D4C` = situação (9922) ou sexo (10295).
- **5.570 municípios** em cada tabela, os mesmos códigos; só 5101837 (Boa Esperança do Norte) está na Anatel e falta no Censo.
- Estrutura completa e sem duplicatas: 9922 = 5.570 × 2 variáveis × 3 situações; 10295 = 5.570 × 2.
- **`V = '-'` em 64 linhas** (32 municípios 100% urbanos, ex. Salvador, BH, Curitiba, na situação Rural). No SIDRA, `-` é **zero absoluto**: converter para 0, nunca para NULL. Não há outros símbolos.
- **9922:** Urbana + Rural = Total em todos os municípios. Brasil: **72.456.368 domicílios** (64.007.173 urbanos; 11,66% rurais) e 202.083.020 moradores (2,79 por domicílio).
- **10295:** unidade R$ nominais de 2022. Média > mediana em todos os municípios. A mediana se concentra em valores redondos (R$ 1.212, o salário mínimo de 2022, em 395 municípios): muitos empates no percentil.

### População 2026 (`POP2026_20261029.xlsx`)

- Lida com pandas + openpyxl. Data de referência: **1º de julho de 2026**.
- Aba `MUNICÍPIOS`: título na 1ª linha, **cabeçalho na 2ª** (`header=1`). Colunas: `UF`, `COD. UF`, `COD. MUNIC`, `NOME DO MUNICÍPIO`, `POPULAÇÃO ESTIMADA` e uma 6ª coluna sem nome com marcas de nota.
- **O código vem dividido** (`COD. UF` com 2 dígitos + `COD. MUNIC` com 5) e **`COD. MUNIC` tem tipo misto**: texto quando começa com zero (`'00015'`), número nos demais. Ler as duas colunas como texto (`dtype=str`) antes de concatenar; senão `'00015'` vira `15` e o município some do join.
- **30 linhas de rodapé** (fonte e notas) depois do último município: filtrar `COD. UF` não nulo.
- **5.571 municípios**, códigos únicos de 7 dígitos, **100% de cruzamento com a Anatel** nos dois sentidos. Soma: **214.211.951** (bate com a linha Brasil da aba `BRASIL E UFS`). Mínimo 857 (Serra da Saudade/MG); máximo 11.911.337 (São Paulo).
- **26 municípios com população judicial** (23 no AM, 1 no PA, 2 no MA), marcados na 6ª coluna. A coluna de população traz a **estimativa do IBGE**, não o valor judicial (ex.: Tefé/AM 81.046 estimados vs. 156.216 judiciais).
- 27 códigos têm nome diferente na Anatel e no IBGE (ex.: Assú/Açu): o nome oficial vem do IBGE.

---

## 7. Alertas em aberto

Do mais importante para o menos importante, com o motivo de importar para a pipeline.

1. **Picos de um mês só em agosto/2026:** 80 combinações CNPJ × município com agosto acima de 3× o maior entre julho e setembro (157.369 acessos em 75 municípios). Ex.: Massa Telecom em São Miguel das Missões/RS (jul 948, ago 10.051, set 1.034). *Por que importa:* infla a densidade desses municípios, que entra no score.
2. **Crescimento em 12 meses é ruidoso nos municípios pequenos:** 594 com mais de +100% e 146 com menos de −50% (ex.: Sapucaia/PA −98,7%, por um provedor que enviou ~12 mil acessos só de jul a nov/2025). *Por que importa:* o crescimento mede mais a irregularidade de envio que o mercado. É indicador de apoio (ficha), não entra no score, mas a ficha não pode mostrar variações absurdas sem aviso.
3. **Fibra:** combinações sem sentido físico como FTTH + Rádio (139.718), FTTH + Cabo Coaxial (53.253), FTTH + Cabo Metálico (26.324). *Resolvido por decisão:* usar `Meio de Acesso`.
4. **`Velocidade` tem outliers absurdos** (até 27.783.203.125 Mbps em 2025). *Por que importa:* qualquer média de velocidade fica inválida. Usar `Faixa de Velocidade`.
5. **Nomes de município variam dentro do mesmo código** na Anatel 2026 (24 códigos). *Por que importa:* nunca agrupar por nome; usar o código e o nome do IBGE.
6. **198 linhas sem Empresa, Grupo e Porte** em 2026 (CNPJ 11159733000190, todos os meses nulos). *Por que importa:* viram `NULL` no grupo; remover na camada clean.
7. **CNPJs com o mesmo valor em meses seguidos** (562 em ago→set/2026; 352 em jul→ago/2025). Pode ser repetição do último envio. A verificar; afeta pouco.
8. **A combinação de colunas descritivas não é única** (1.658 repetidas em 2026). *Por que importa:* não usar essas colunas como chave; somar continua correto.

Fechado: ~~BOM no início do arquivo~~ (o DuckDB remove sozinho); ~~Anatel com 5.570 municípios~~ (em 2026 tem os mesmos 5.571 do IBGE).

---

## 8. Glossário e documentação da Anatel

- **`Glossario.pdf` (2019):** documento genérico de uma página. Lista as "consolidações" (empresa, faixa, grupo, município, tecnologia, UF, total), mas **não define as colunas atuais** (`Meio de Acesso`, `Tipo de Produto`, `Tipo de Pessoa`). Diz que os dados vêm das prestadoras e **podem ser corrigidos no futuro**, e que um município ausente significa que nenhuma empresa declarou acessos nele.
- **`Densidades.pdf`:** a densidade oficial da Anatel para banda larga fixa é **acessos por 100 domicílios**. A densidade deste projeto (CLAUDE.md) é **por 100 habitantes**: as duas não são comparáveis diretamente. Explicar no README.
- **Dicionário de dados atual:** não encontrado. A página de dados abertos da Anatel bloqueia leitura automática (verificação anti-robô) e o manual de coleta achado na busca era o de telefonia fixa (STFC). Uma notícia do Teletime (12/06/2020) registra que a Anatel passou a separar meio de acesso e tecnologia na coleta.

---

## 9. Mapa dos indicadores

Fonte e colunas de cada indicador do CLAUDE.md. Base da Anatel: **agosto/2026**, `Tipo de Produto = 'INTERNET'`, salvo indicação.

| Indicador | Fonte | Colunas / cálculo |
|---|---|---|
| Domicílios urbanos | SIDRA 9922 | `D2C = '381'` e `D4C = '1'` |
| % rural | SIDRA 9922 | `v381` situação `2` ÷ situação `6795` |
| Domicílios sem banda larga | SIDRA 9922 + Anatel | `v381` situação `6795` − acessos (`Tipo de Pessoa = 'Pessoa Física'`*), com mínimo 0 |
| Renda domiciliar per capita | SIDRA 10295 | `D2C = '13431'` (média) ou `'13534'` (mediana)* |
| HHI | Anatel | soma dos quadrados das participações (em %), por `Grupo Econômico`, ou por `CNPJ` quando o grupo é `OUTROS`* |
| Densidade | Anatel + População 2026 | acessos ÷ `POPULAÇÃO ESTIMADA` × 100 |
| Participação da Vivo | Anatel | acessos com `Grupo Econômico = 'TELEFONICA'` ÷ acessos totais |
| % fibra | Anatel | acessos com `Meio de Acesso = 'Fibra'` ÷ acessos totais |
| % via satélite | Anatel | acessos com `Meio de Acesso = 'Satélite'` ÷ acessos totais |
| Crescimento 12 meses | Anatel 2025 + 2026 | acessos ago/2026 ÷ acessos ago/2025 − 1* |

\* Proposta ainda não decidida (seção 1).

Chave de todos os joins: código IBGE de 7 dígitos como texto (`cod_ibge`). Nomes de município: sempre da população 2026 do IBGE.

---

## 10. Pendências para as próximas etapas

Vindas da revisão do `sql/01_clean.sql` pelo subagente `sql-reviewer` (28/11/2026).

**`src/checks.py` (Etapa 5):**

- `cod_ibge` único e com 7 dígitos em `clean_populacao`, `clean_censo_domicilios` e `clean_censo_renda`.
- `populacao_2026` > 0 em todos os municípios (é o denominador da densidade).
- 6 linhas por município na tabela 9922 e 2 na 10295 antes do pivô (protege contra duplicatas que o `max(...) FILTER` esconderia).
- Nenhum `grupo_economico` NULL em `clean_acessos`.
- Vivo (`is_vivo`) com acessos > 0 em agosto/2026.
- Uma linha por mês em `clean_anatel_total`.
- Somas mensais de `clean_acessos` = `clean_anatel_total`, com tolerância para a diferença conhecida de jan–mar/2026 (seção 3).

**Etapa 4 (indicadores):**

- Guardar o mês de referência (2026-08-01) e o de comparação (2025-08-01) num lugar só (ex.: uma tabela de parâmetros), em vez de repetir as datas.
- Usar `NULLIF(denominador, 0)` nas divisões.
- Crescimento em 12 meses: juntar por `mes - INTERVAL 12 MONTH` em vez de `LAG(12)`. O `LAG` conta linhas, não meses, e erraria em municípios com meses faltando (ex.: Boa Esperança do Norte, que só aparece a partir de abril/2026). O CLAUDE.md fala em `LAG`: decidir na Etapa 4.

---

## 11. Próximos passos

1. Etapa 3: instalar o MCP do DuckDB e fechar a etapa (PLANO e commit). A camada clean está pronta e revisada.
2. Etapa 4: `sql/02_indicadores.sql` a partir do mapa da seção 9 e das pendências da seção 10.
