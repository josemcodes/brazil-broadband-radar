# Notas sobre os dados

Caderno da Etapa 2 (Exploração). Registra o que foi **verificado** nos arquivos e o que ainda está **em aberto**.
Regra: só entram números vistos em saídas reais; hipóteses ficam marcadas como "a verificar".

**Status (28/11/2026):** Etapa 2 em andamento. Formato dos CSVs da Anatel inspecionado pelos primeiros bytes; perfil com o subagente `data-profiler` ainda pendente.

---

## 1. Arquivos em `data/raw/`

Todos gerados por `python -m src.download` (baixa e extrai; idempotente).

| Arquivo | Origem | Tamanho (bytes) | Uso |
|---|---|---|---|
| `acessos_banda_larga_fixa.zip` | Anatel, dados abertos | 1.074.819.318 | Fonte dos CSVs abaixo (27 arquivos, ~8,9 GB descompactados) |
| `anatel/Acessos_Banda_Larga_Fixa_2025_Colunas.csv` | extraído do ZIP | 157.645.104 | Crescimento em 12 meses (mesmo mês do ano anterior) |
| `anatel/Acessos_Banda_Larga_Fixa_2026_Colunas.csv` | extraído do ZIP | 147.608.246 | Mês de referência |
| `anatel/Acessos_Banda_Larga_Fixa_Total.csv` | extraído do ZIP | 3.549 | Total Brasil por mês: validar somas |
| `anatel/Densidades.pdf` | extraído do ZIP | 139.962 | Documentação da densidade (não usamos a densidade da Anatel: ela é recalculada) |
| `Glossario.pdf` | Anatel | 40.359 | Glossário das colunas (de 2019; conferir se ainda bate com os CSVs) |
| `POP2026_20261029.xlsx` | IBGE, FTP | 291.627 | População 2026: denominador da densidade |
| `censo2022_t9922_domicilios_situacao.json` | SIDRA, tabela 9922 | 11.130.655 | Domicílios e moradores por situação (Total/Urbana/Rural) |
| `censo2022_t10295_renda_per_capita.json` | SIDRA, tabela 10295 | 6.964.561 | Renda domiciliar per capita média e mediana |

No ZIP há, para cada período, dois formatos com o mesmo conteúdo: o "longo" (`..._2026.csv`, uma linha por mês, 926,8 MB em 2026) e o "largo" (`..._2026_Colunas.csv`, um mês por coluna, 147,6 MB). **Escolhemos o largo** e vamos transformá-lo em uma linha por mês com `UNPIVOT` no DuckDB.

---

## 2. Formato dos CSVs da Anatel

Verificado lendo os primeiros bytes de dentro do ZIP (`zipfile` + `readline`).

| Característica | Evidência | Como tratar na leitura |
|---|---|---|
| Encoding UTF-8 **com BOM** | arquivo começa com `\xef\xbb\xbf`; `ê` aparece como `\xc3\xaa` | Conferir se o nome da 1ª coluna vem limpo ou como `﻿CNPJ` |
| Separador `;` | cabeçalho e linhas | Informar o separador |
| Vírgula como separador decimal | `Velocidade = 30,000000` | Informar o separador decimal, ou converter |
| CNPJ com zero à esquerda | `02558157000162` | Ler como texto (`VARCHAR`) |
| Quebra de linha `\r\n` | fim das linhas | Sem impacto esperado |

**Colunas do `_2026_Colunas.csv`**, na ordem do cabeçalho: 13 descritivas e depois uma por mês.

1. `CNPJ`
2. `Velocidade`
3. `Município`
4. `UF`
5. `Faixa de Velocidade`
6. `Tecnologia`
7. `Empresa`
8. `Porte da Prestadora`
9. `Tipo de Pessoa`
10. `Tipo de Produto`
11. `Código IBGE Município`
12. `Grupo Econômico`
13. `Meio de Acesso`
14. `2026-01` … `2026-09` (acessos por mês)

A verificar: o `_2025_Colunas.csv` deve ter `2025-01` … `2025-12` e a mesma ordem de colunas (ainda não inspecionado).

**Valores já vistos** (em poucas linhas; a lista completa sai do perfil):

- `Tecnologia`: `ETHERNET`, `ADSL1`, `FTTH`
- `Meio de Acesso`: `Fibra`, `Cabo Metálico`
- `Faixa de Velocidade`: `0Kbps a 512Kbps`, `12Mbps a 34Mbps`, `> 34Mbps`
- `Velocidade`: `0,064000`, `30,000000`, `200,000000`, `6419,000000`. A unidade **provavelmente** é Mbps (`0,064` cai na faixa "0Kbps a 512Kbps"); a confirmar no glossário.
- `Porte da Prestadora`: `Pequeno Porte`, `Grande Porte`
- `Tipo de Pessoa`: `Pessoa Física`, `Pessoa Jurídica`
- `Tipo de Produto`: `INTERNET`, `LINHA_DEDICADA`
- `Grupo Econômico` / `Empresa`: `TELEFONICA` / `VIVO`; `TELECOM AMERICAS` / `CLARO`; `OUTROS` / `Ten Internet`; `ALGAR (CTBC TELECOM)` / `ALGAR (CTBC TELECOM)`

---

## 3. Mês de referência

`Acessos_Banda_Larga_Fixa_Total.csv` tem as colunas `Ano;Mês;Acessos` e vem do mês mais recente para o mais antigo:

| Ano | Mês | Acessos (Brasil) |
|---|---|---|
| 2026 | 9 | 58.243.922 |
| 2026 | 8 | 58.701.490 |
| 2026 | 7 | 58.606.972 |
| 2026 | 6 | 58.431.609 |

- O último mês disponível é **setembro de 2026**.
- **Alerta:** de agosto para setembro o total cai 457.568 acessos (−0,8%), depois de meses de alta. Pode ser queda real ou mês ainda incompleto (prestadoras que enviam com atraso). **Em aberto**: decide se o mês de referência é setembro ou agosto.

---

## 4. Como as coisas aparecem no dado

- **Grupo Telefônica (Vivo):** `Grupo Econômico = TELEFONICA`, `Empresa = VIVO`. A verificar: se há outras grafias ou outras empresas no grupo.
- **"OUTROS":** é um valor de `Grupo Econômico`, mas cada linha mantém a **empresa e o CNPJ reais** (ex.: `OUTROS` / `Ten Internet` / `03989716000151`). Ou seja, é possível calcular o HHI por empresa dentro de "Outros", em vez de tratar o grupo como um concorrente único. Decidir na Etapa 4.
- **Satélite:** **ainda não visto.** Procurar nos valores distintos de `Tecnologia` e `Meio de Acesso`.

---

## 5. Alertas em aberto

Do mais importante para o menos importante, com o motivo de importar para a pipeline.

1. **Tecnologia × Meio de Acesso parecem se contradizer.** Há linha com `Tecnologia = FTTH` (fibra até a casa) e `Meio de Acesso = Cabo Metálico`, e outra com `ETHERNET` e `Fibra`. *Por que importa:* o indicador "% fibra" depende de qual coluna define fibra. Ler o glossário e cruzar as duas colunas no perfil antes de decidir.
2. **Queda em setembro de 2026** (seção 3). *Por que importa:* um mês incompleto distorceria densidade, participação e crescimento de todos os municípios.
3. **`Tipo de Produto`: `INTERNET` e `LINHA_DEDICADA`.** *Por que importa:* linha dedicada costuma ser circuito corporativo; talvez não deva contar como banda larga de domicílio.
4. **`Tipo de Pessoa`: Física e Jurídica.** *Por que importa:* permite separar acessos residenciais para o indicador "domicílios sem banda larga", que hoje mistura acessos de empresas (ver dúvidas da Etapa 0).
5. **BOM no início do arquivo.** *Por que importa:* pode sujar o nome da primeira coluna (`CNPJ`) e quebrar consultas que usam esse nome.

---

## 6. IBGE

**JSON do SIDRA** (verificado com São Paulo, código 3550308):

- É uma lista de objetos. O **primeiro objeto é um cabeçalho** com a descrição de cada campo, não um dado: precisa ser descartado na leitura.
- Campos: `V` = valor (vem como **texto**, com ponto decimal, ex. `"2713.36"`); `D1C` = código IBGE do município (7 dígitos); `D1N` = nome do município com UF, ex. `"São Paulo (SP)"`; `D2C` = código da variável; `D3C` = ano.
- Tabela 9922: `D4C` = situação do domicílio (`6795` = Total, `1` = Urbana, `2` = Rural); variáveis `381` (domicílios particulares permanentes ocupados) e `382` (moradores).
- Tabela 10295: variáveis `13431` (renda per capita média) e `13534` (mediana); `D4`–`D6` = sexo, cor ou raça e grupo de idade, todos fixados em "Total".
- A verificar: como o SIDRA marca valores ausentes ou suprimidos (símbolos no lugar de número) e se os 5.570 municípios do Censo 2022 estão todos presentes.

**`POP2026_20261029.xlsx`:** **ainda não inspecionado.** Ler com o DuckDB exige a extensão `excel` (baixada da internet na primeira vez): perguntar antes de instalar.

---

## 7. Próximos passos da Etapa 2

1. Rodar o `data-profiler` em: `anatel/..._2026_Colunas.csv`, `anatel/..._2025_Colunas.csv`, `anatel/..._Total.csv` e nos dois JSON do SIDRA.
2. Decidir sobre a extensão `excel` do DuckDB e perfilar o `POP2026_20261029.xlsx`.
3. Ler o `Glossario.pdf` e o `Densidades.pdf` e resolver os alertas 1 e 3.
4. Validação: a soma da coluna `2026-09` do `_Colunas` deve bater com 58.243.922 (arquivo Total).
5. Fechar a etapa respondendo, para cada indicador do CLAUDE.md, quais colunas o formam.
