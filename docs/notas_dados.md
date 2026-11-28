# Notas sobre os dados

Caderno da Etapa 2 (Exploração). Registra o que foi **verificado** nos arquivos, o que foi **decidido** e o que ainda está **em aberto**.
Regra: só entram números vistos em saídas reais; hipóteses e propostas ficam marcadas como tal.

**Status (28/11/2026):** Etapa 2 em andamento. `_2026_Colunas.csv` perfilado com o subagente `data-profiler` (números principais conferidos de novo na conversa principal). Faltam: `_2025_Colunas.csv`, JSON do SIDRA, população (`.xlsx`) e leitura do glossário.

---

## 1. Decisões

| Decisão | Motivo | Data |
|---|---|---|
| **Mês de referência = agosto de 2026** | Setembro está incompleto: 897 CNPJs com acessos em agosto não enviaram setembro (1.112.577 acessos), contra 632 CNPJs (486.463) que sumiram de julho para agosto. No mesmo período os grandes cresceram (Vivo +63.385, Starlink +57.213, Claro +27.295). Usar setembro deprimiria a densidade e inflaria a participação dos grandes, inclusive da Vivo. | 28/11/2026 |
| **Crescimento em 12 meses = agosto/2026 vs agosto/2025** | Consequência da decisão anterior. A verificar: se agosto/2025 está completo (perfil do `_2025_Colunas`). | 28/11/2026 |
| **Formato `_Colunas` + `UNPIVOT`** | Mesmo conteúdo do formato longo, ~7× menor em disco. | 27/11/2026 |

**Propostas a confirmar** (ainda não decididas):

- "Fibra" = `Meio de Acesso = 'Fibra'` (não `Tecnologia`). Confirmar no glossário. Ver alerta 1.
- HHI calculado por **CNPJ** quando `Grupo Econômico = 'OUTROS'` e por grupo nos demais. Decidir na Etapa 4. Ver seção 5.

---

## 2. Arquivos em `data/raw/`

Todos gerados por `python -m src.download` (baixa e extrai; idempotente).

| Arquivo | Origem | Tamanho (bytes) | Uso |
|---|---|---|---|
| `acessos_banda_larga_fixa.zip` | Anatel, dados abertos | 1.074.819.318 | Fonte dos CSVs abaixo (27 arquivos, ~8,9 GB descompactados) |
| `anatel/Acessos_Banda_Larga_Fixa_2025_Colunas.csv` | extraído do ZIP | 157.645.104 | Crescimento em 12 meses |
| `anatel/Acessos_Banda_Larga_Fixa_2026_Colunas.csv` | extraído do ZIP | 147.608.246 | Mês de referência |
| `anatel/Acessos_Banda_Larga_Fixa_Total.csv` | extraído do ZIP | 3.549 | Total Brasil por mês: validar somas |
| `anatel/Densidades.pdf` | extraído do ZIP | 139.962 | Documentação da densidade (não usamos a densidade da Anatel: ela é recalculada) |
| `Glossario.pdf` | Anatel | 40.359 | Glossário das colunas (de 2019; conferir se ainda bate com os CSVs) |
| `POP2026_20261029.xlsx` | IBGE, FTP | 291.627 | População 2026: denominador da densidade |
| `censo2022_t9922_domicilios_situacao.json` | SIDRA, tabela 9922 | 11.130.655 | Domicílios e moradores por situação (Total/Urbana/Rural) |
| `censo2022_t10295_renda_per_capita.json` | SIDRA, tabela 10295 | 6.964.561 | Renda domiciliar per capita média e mediana |

---

## 3. Formato dos CSVs da Anatel (`_2026_Colunas.csv`)

**956.898 linhas, 22 colunas** (13 descritivas + 9 de mês). UTF-8 com BOM, separador `;`, fim de linha `\r\n`, cabeçalho na 1ª linha.

**Leitura no DuckDB** (`read_csv` com auto-detecção):

- Separador, aspas e quebra de linha detectados corretamente.
- **O BOM é removido sozinho:** a primeira coluna vem como `CNPJ`, limpa. Acentos nos nomes também vêm certos.
- `CNPJ` vem como `VARCHAR` (certo: preserva o zero à esquerda; todos têm 14 dígitos).
- **Corrigir:** `Velocidade` vem como `VARCHAR` por causa da vírgula decimal → `decimal_separator=','` + tipo `DOUBLE`.
- **Corrigir:** `Código IBGE Município` vem como `BIGINT` → declarar `VARCHAR` (mesmo tipo das bases do IBGE; não perde dado, todos têm 7 dígitos).
- Colunas de mês vêm como `BIGINT` (certo). Ausência de envio aparece como **NULL**, nunca como zero; não há negativos.

**Colunas**, na ordem do cabeçalho: `CNPJ`, `Velocidade`, `Município`, `UF`, `Faixa de Velocidade`, `Tecnologia`, `Empresa`, `Porte da Prestadora`, `Tipo de Pessoa`, `Tipo de Produto`, `Código IBGE Município`, `Grupo Econômico`, `Meio de Acesso`, `2026-01` … `2026-09`.

**Valores distintos** (linhas / acessos em setembro de 2026; os números de agosto ainda não foram tabulados):

| Coluna | Valores |
|---|---|
| `Tipo de Pessoa` | Pessoa Física 428.857 / 51.668.526 (88,7%); Pessoa Jurídica 528.041 / 6.575.396 |
| `Tipo de Produto` | INTERNET 828.769 / 57.311.669; LINHA_DEDICADA 104.257 / 459.916; M2M 5.707 / 391.679; OUTROS 18.165 / 80.658 |
| `Meio de Acesso` | Fibra 47.276.732; Cabo Coaxial 7.405.490; Rádio 1.856.850; Satélite 1.156.926; Cabo Metálico 547.924 |
| `Porte da Prestadora` | Pequeno Porte 780.167 / 34.312.077; Grande Porte 176.533 / 23.931.845; nulo 198 |
| `Faixa de Velocidade` | `> 34Mbps` 55.484.839 (95,3%); `2Mbps a 12Mbps` 1.087.162; `12Mbps a 34Mbps` 995.167; `512kbps a 2Mbps` 578.770; `0Kbps a 512Kbps` 97.984 (atenção: `kbps` minúsculo em uma faixa, `Kbps` em outra) |
| `Tecnologia` | 31 valores. Maiores: FTTH 45.133.748; HFC 7.313.586; ETHERNET 2.369.345; VSAT 1.150.462; Wi-Fi 884.221; FWA 659.351; FTTB 353.113 |

`Velocidade` está em **Mbps** (os mínimos e máximos de cada `Faixa de Velocidade` batem com essa unidade).

---

## 4. Somas mensais e mês de referência

`Acessos_Banda_Larga_Fixa_Total.csv` tem as colunas `Ano;Mês;Acessos`. Comparação com a soma de cada mês no `_2026_Colunas.csv` (antes de qualquer filtro: o Total inclui todos os tipos de produto):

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

- De abril a setembro as somas batem exatamente. Jan–mar ficam ~26 mil abaixo (0,05%); causa não identificada, provavelmente revisão de dados. O `checks.py` deve tolerar essa diferença.
- CNPJs com acessos > 0 por mês: jun 10.962; jul 10.850; ago 10.610; set 10.054. A queda em setembro é falta de envio de provedores pequenos (ver decisão na seção 1). Agosto tem um sinal mais fraco do mesmo atraso (240 CNPJs a menos que julho), dentro da rotatividade normal de envio.

---

## 5. Como as coisas aparecem no dado

- **Municípios:** 5.571 códigos distintos, todos com 7 dígitos, sem nulos, todos com acesso em setembro, inclusive Boa Esperança do Norte/MT (5101837). **A Anatel tem os mesmos 5.571 municípios do IBGE** (o CLAUDE.md dizia "pode ter 5.570": não se confirmou). O Censo 2022 não terá Boa Esperança do Norte.
- **Grupo Telefônica (Vivo):** só a grafia `TELEFONICA`, com `Empresa = VIVO` em 2 CNPJs: 02558157000162 (8.605.595) e 03199519000139 (1.478). Total em setembro: **8.607.073 (14,78%)**.
  - Em aberto: `TELEFONICA GLOBAL SOLUTIONS BRASIL LTDA` (CNPJ 14314117000154, 2.169 acessos) está em `OUTROS`. Pode ser empresa do grupo; decidir se entra na Vivo.
- **"OUTROS":** 23.595.743 acessos em setembro (40,5%), **12.388 CNPJs** e 11.572 nomes. Há nomes que só diferem por maiúsculas (ex.: `Fornet Telecom` / `FORNET TELECOM`), mas são CNPJs diferentes; cada CNPJ tem um único nome. **O CNPJ é a chave confiável.** A Starlink está em `OUTROS` (CNPJ 40154884000153, 994.020 acessos): tratar "OUTROS" como um concorrente único distorceria o HHI.
- **Top 10 grupos em setembro:** OUTROS 23.595.743; TELECOM AMERICAS 10.903.905; TELEFONICA 8.607.073; OI 3.482.496; BRISANET 1.589.411; BRASIL TECPAR 1.387.961; VERO 1.290.026; GIGA MAIS FIBRA 1.276.717; DESKTOP 1.195.706; TELECOM ITALIA 938.371.
- **Satélite:** `Meio de Acesso = 'Satélite'`: **1.156.926 acessos (1,99%)** em setembro (por `Tecnologia` VSAT + DTH seriam 1.152.752). Maiores: Starlink 994.020; Hughes 117.090; Claro 16.470; Viasat 10.327.

---

## 6. Alertas em aberto

Do mais importante para o menos importante, com o motivo de importar para a pipeline.

1. **Qual coluna define "fibra".** `Meio de Acesso = Fibra` soma 47.276.732 (81,2%); `Tecnologia = FTTH` soma 45.133.748 (45.486.861 com FTTB). Há combinações sem sentido físico: FTTH + Rádio (139.718), FTTH + Cabo Coaxial (53.253), FTTH + Cabo Metálico (26.324), FTTH + Satélite (584). ETHERNET + Fibra (1.647.502) e Wi-Fi + Fibra (336.276) são plausíveis (tecnologia de entrega sobre meio de fibra). *Por que importa:* o "% fibra" muda ~2 p.p. conforme a escolha. Proposta: usar `Meio de Acesso`; confirmar no glossário.
2. **`Tipo de Produto` vai além de banda larga residencial:** M2M, LINHA_DEDICADA e OUTROS somam ~932 mil acessos. *Por que importa:* inflam a densidade e o indicador "domicílios sem banda larga". Decidir o filtro na Etapa 3, depois do glossário.
3. **`Tipo de Pessoa`:** PF 88,7% dos acessos. *Por que importa:* "domicílios sem banda larga" deveria comparar domicílios com acessos residenciais (PF), não com o total.
4. **`Velocidade` tem outliers absurdos:** máximo de 2.451.171.875 Mbps; 7.484 linhas acima de 10 Gbps (38.690 acessos). *Por que importa:* qualquer média de velocidade fica inválida. Usar `Faixa de Velocidade`.
5. **Nomes de município variam dentro do mesmo código:** 24 códigos com mais de uma grafia (ex.: Florínea/Florínia, Dona Eusébia/Euzébia); 5.320 nomes para 5.571 códigos. *Por que importa:* nunca agrupar por nome; usar o código e o nome do IBGE.
6. **198 linhas sem Empresa, Grupo e Porte**, todas do CNPJ 11159733000190 e com todos os meses nulos. *Por que importa:* inofensivas na soma, mas viram `NULL` no grupo; remover na camada clean.
7. **562 CNPJs com mais de 1.000 acessos têm setembro idêntico a agosto.** Pode ser repetição do último envio. A verificar (afeta pouco, já que usamos agosto).
8. **A combinação de colunas descritivas não é única** (1.658 combinações repetidas). *Por que importa:* não usar essas colunas como chave; somar continua correto.

Fechado: ~~BOM no início do arquivo~~ (o DuckDB remove sozinho).

---

## 7. IBGE

**JSON do SIDRA** (verificado com São Paulo, código 3550308; perfil completo pendente):

- É uma lista de objetos. O **primeiro objeto é um cabeçalho** com a descrição de cada campo, não um dado: descartar na leitura.
- Campos: `V` = valor (vem como **texto**, com ponto decimal, ex. `"2713.36"`); `D1C` = código IBGE do município (7 dígitos); `D1N` = nome com UF, ex. `"São Paulo (SP)"`; `D2C` = código da variável; `D3C` = ano.
- Tabela 9922: `D4C` = situação do domicílio (`6795` = Total, `1` = Urbana, `2` = Rural); variáveis `381` (domicílios particulares permanentes ocupados) e `382` (moradores).
- Tabela 10295: variáveis `13431` (renda per capita média) e `13534` (mediana); `D4`–`D6` = sexo, cor ou raça e grupo de idade, todos fixados em "Total".
- A verificar: como o SIDRA marca valores ausentes ou suprimidos e se os 5.570 municípios do Censo 2022 estão todos presentes.

**`POP2026_20261029.xlsx`:** **ainda não inspecionado.** Ler com o DuckDB exige a extensão `excel` (baixada da internet na primeira vez): perguntar antes de instalar.

---

## 8. Próximos passos da Etapa 2

1. Perfilar o `_2025_Colunas.csv`: mesmas colunas e tipos? Agosto/2025 completo? Somas batem com o Total?
2. Perfilar os dois JSON do SIDRA.
3. Decidir sobre a extensão `excel` do DuckDB e perfilar o `POP2026_20261029.xlsx`.
4. Ler o `Glossario.pdf` e o `Densidades.pdf`: resolver os alertas 1 e 2 e o caso `TELEFONICA GLOBAL SOLUTIONS`.
5. Fechar a etapa respondendo, para cada indicador do CLAUDE.md, quais colunas o formam.
