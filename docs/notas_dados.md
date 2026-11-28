# Notas sobre os dados

Caderno da Etapa 2 (Exploração). Registra o que foi **verificado** nos arquivos, o que foi **decidido** e o que ainda está **em aberto**.
Regra: só entram números vistos em saídas reais; hipóteses e propostas ficam marcadas como tal.

**Status (28/11/2026):** Etapas 2, 3 e 4 concluídas. Etapa 5: `src/checks.py` pronto (24 checagens passando + relatório de investigação); achados nos alertas 1, 9, 10 e 11 (seção 7). Decisões para o score (Etapa 6) na seção 1.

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
| **HHI: concorrente = grupo econômico, ou o CNPJ quando o grupo é `OUTROS`** | Contando `OUTROS` como um só, o HHI mediano (ago/2026, INTERNET) seria 9.214, e 5.496 dos 5.571 municípios passariam de 2.500: quase todo município pareceria um monopólio. Separando os CNPJs de `OUTROS`: mediana 4.165, 4.808 acima de 2.500. Ex.: Fernando Falcão/MA, com 99,7% dos acessos em `OUTROS` (Starlink 53,3%, Ziel 37,8%, ...): HHI 9.946 por grupo, 4.308 com CNPJ. | 28/11/2026 |
| **Renda no score = média (`renda_pc_media`)**; a mediana fica só na ficha | As duas ordenam os municípios quase igual (correlação 0,961), mas a mediana tem 1.149 valores distintos contra 5.468 da média: muitos empates, que achatam o percentil. Custo aceito: a média é puxada pelas famílias mais ricas. | 28/11/2026 |
| **Crescimento: ligação pela data (`mes_comp = mes_ref − 12 meses`), sem `LAG`** | O `LAG` conta linhas, não meses, e erraria em municípios com meses faltando. O valor bruto fica na tabela, junto com a base (`acessos_12m_antes`); é indicador só da ficha, e o aviso de "base pequena / variação extrema" fica para o app. | 28/11/2026 |
| **Domicílios sem banda larga = domicílios (Censo 2022) − acessos de Pessoa Física, mínimo 0** | Acessos de empresa não estão num domicílio; Pessoa Física é 90,1% dos acessos INTERNET em ago/2026. Aproximação: anos diferentes (2022 vs 2026) e domicílios com mais de um contrato. 376 municípios ficam no piso de 0 (ex.: Itajubá/MG, 35.997 acessos PF para 33.627 domicílios). | 28/11/2026 |
| **Município sem acessos declarados = 0 acessos, não NULL** | Pelo glossário, município ausente significa que nenhuma empresa declarou acessos. Também evita que um mês de referência errado zere os indicadores em silêncio (testado com `2026-08-15`: acessos 0 e domicílios sem banda larga = todos os domicílios). | 28/11/2026 |
| **Boa Esperança do Norte/MT: campos do Censo e crescimento ficam NULL** | O município não existe no Censo 2022 nem na Anatel 2025; nada é estimado. | 28/11/2026 |
| **População judicial: usar a estimativa do IBGE; `pop_judicial` só marca** | A planilha traz a estimativa do IBGE na coluna de população (seção 6). | 28/11/2026 |
| **Picos de um mês só em agosto/2026: não tratados no MVP** | Ainda não há regra de correção justificável. Efeito medido: São Miguel das Missões/RS tem a maior densidade do Brasil (154,0) por causa de um pico (alerta 1). Vira checagem na Etapa 5. | 28/11/2026 |
| **Datas da análise na tabela `parametros`** | `mes_ref` é digitado uma vez só e `mes_comp` é calculado a partir dele; o 02 e o 03 leem daí. | 28/11/2026 |

As decisões sobre fibra, tipo de produto e `TELEFONICA GLOBAL SOLUTIONS` são **decisões nossas, pela evidência dos dados**: o glossário da Anatel (2019) não define essas colunas e o dicionário de dados atual não foi encontrado (seção 8). Documentar assim no README.

**Decisões para a Etapa 6 (score)**, tomadas em 28/11/2026, antes de escrever o `03_score.sql`:

- **Um indicador por pilar, cada um medindo uma coisa só:** Demanda = `domicilios_urbanos` (tamanho do mercado); Saturação = `densidade` (quanto falta conectar); Poder aquisitivo = `renda_pc_media`; Concorrência = `hhi`. Resolve três problemas de uma vez:
  - *tamanho contado duas vezes:* `domicilios_urbanos` e `domicilios_sem_bl` são absolutos e crescem com o município; com os dois na Demanda, a cidade grande ganharia duas vezes;
  - *redundância:* `densidade` e `domicilios_sem_bl` medem quase a mesma coisa (falta de penetração), um peso dobrado que ninguém decidiu;
  - *piso em 0:* os 376 municípios no piso de `domicilios_sem_bl` empatariam no menor percentil. Com o indicador fora do score, o empate deixa de importar.
- **`domicilios_sem_bl` sai do score e vai para a ficha** ("casas a conquistar").
- **Conferir antes de fechar:** correlação de Spearman entre os quatro indicadores, para confirmar que não se repetem.
- **Renda média no score** (decisão da Etapa 4), com uma proteção: na análise de sensibilidade, comparar o ranking com a média e com a mediana (Spearman e top 20). Se mudar muito, trocar para a mediana.
- **Sub-declaração (alertas 9 e 11): marcar, não excluir.** 95 municípios têm densidade < 1 e 547 < 5; mediana de 11,8 no Nordeste contra 23,2 no resto do país. Parte é real (renda, rede), parte deve ser provedor que não declara à Anatel, e os dados não separam as duas. Esses municípios sobem no Expandir pelo motivo errado. No MVP: alerta "possível sub-declaração" no app e na ficha, como o alerta de satélite, e medir quantos caem no top 20 depois do score. Usar domicílios urbanos na Demanda já ajuda, porque a maioria são cidades muito pequenas. Referência independente para a V2: tabela 9936 do Censo (domicílios com Internet).
- **Cidades de praia: hipótese descartada como fator** (alerta 10).

A tabela de indicadores do CLAUDE.md já reflete os quatro pilares e o alerta de sub-declaração.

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

1. **Picos de um mês só em agosto/2026:** 80 combinações CNPJ × município com agosto acima de 3× o maior entre julho e setembro (157.369 acessos em 75 municípios). Ex.: Massa Telecom em São Miguel das Missões/RS (jul 948, ago 10.051, set 1.034). *Por que importa:* infla a densidade desses municípios, que entra no score. **Etapa 5 (`checks.py`, relatório):** com a definição do relatório (só INTERNET, CNPJ × município, agosto > 3× o maior vizinho e **os dois vizinhos enviados**), são 65 combinações em 64 municípios (34.771 acessos em agosto). Não reproduzi os números acima, da Etapa 2; a diferença deve vir da definição (recorte de produto e de vizinhos). Exigir os dois vizinhos é necessário: sem isso, 956 combinações viram "pico" só porque o provedor não enviou setembro (incompleto). Entre as 15 maiores densidades, só 3 são pico: São Miguel das Missões/RS (154,0 → 28,7 sem o excesso), Passagem/RN (123,6 → 21,7) e Vitorino/PR (80,6 → 28,8).
2. **Crescimento em 12 meses é ruidoso nos municípios pequenos:** 594 com mais de +100% e 146 com menos de −50% (ex.: Sapucaia/PA −98,7%, por um provedor que enviou ~12 mil acessos só de jul a nov/2025). *Por que importa:* o crescimento mede mais a irregularidade de envio que o mercado. É indicador de apoio (ficha), não entra no score, mas a ficha não pode mostrar variações absurdas sem aviso. Na tabela `indicadores` (só INTERNET): 620 acima de +100% e 154 abaixo de −50%; mediana municipal +12,9% contra +7,97% no Brasil; extremo Porto do Mangue/RN, de 12 para 706 acessos (+5.783%).
3. **Fibra:** combinações sem sentido físico como FTTH + Rádio (139.718), FTTH + Cabo Coaxial (53.253), FTTH + Cabo Metálico (26.324). *Resolvido por decisão:* usar `Meio de Acesso`.
4. **`Velocidade` tem outliers absurdos** (até 27.783.203.125 Mbps em 2025). *Por que importa:* qualquer média de velocidade fica inválida. Usar `Faixa de Velocidade`.
5. **Nomes de município variam dentro do mesmo código** na Anatel 2026 (24 códigos). *Por que importa:* nunca agrupar por nome; usar o código e o nome do IBGE.
6. **198 linhas sem Empresa, Grupo e Porte** em 2026 (CNPJ 11159733000190, todos os meses nulos). *Por que importa:* viram `NULL` no grupo; remover na camada clean.
7. **CNPJs com o mesmo valor em meses seguidos** (562 em ago→set/2026; 352 em jul→ago/2025). Pode ser repetição do último envio. A verificar; afeta pouco.
8. **A combinação de colunas descritivas não é única** (1.658 repetidas em 2026). *Por que importa:* não usar essas colunas como chave; somar continua correto.
9. **Municípios com acessos quase nulos em ago/2026:** Vargem Alegre/MG tem 4 acessos para 5.768 habitantes (densidade 0,07, a menor do Brasil; 1 prestadora só); Vargem Alegre e Livramento/PB não têm nenhum acesso de Pessoa Física. *Por que importa:* aparecem com toda a demanda em aberto (ex.: Vargem Alegre com 2.207 domicílios sem banda larga) e podem subir no score sem motivo real. **Etapa 5 (relatório do `checks.py`):** os meses vizinhos mostram valores baixos e **estáveis** (Vargem Alegre jul/ago/set = 6/4/5; Passagem/PB 5/5/5; Ouro Velho/PB 7/7/7): não é falha de um mês, é provável **sub-declaração** (provedores que não declaram à Anatel). No Brasil, 95 municípios têm densidade < 1 e 547 < 5. Consequência para o score: seção 1, questões para a Etapa 6.
10. **Densidades altas sem pico:** entre as 15 maiores há cidades de praia (Xangri-lá/RS 82,2; Capão da Canoa/RS 78,1; Bombinhas/SC 77,5; Imbé/RS 76,2). A hipótese das casas de veraneio (donos contados na população de outra cidade) foi **descartada como fator** (28/11/2026): as casas de veraneio costumam manter a internet o ano todo, então esses contratos são reais e o mercado de fato está atendido; a densidade alta descreve bem a situação. Fica, no máximo, como observação nas limitações do README. Sem explicação ainda: Tarrafas/CE (111,9) e Monte Carlo/SC (88,2), sem pico.
11. **Queda a partir de agosto/2026:** 52 municípios têm agosto mais de 3× abaixo de julho, e setembro continua baixo (ex.: Pedro Régis/PB jul/ago/set = 296/4/4; Belém de Maria/PE 376/14/15; Anajatuba/MA 2.476/48/50). Não é um vale de um mês só: um provedor parou de enviar (ou saiu do mercado) a partir de agosto. *Por que importa:* derruba a densidade e o crescimento desses municípios; mesmo efeito de falso positivo do alerta 9. Não tratado no MVP.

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
| Domicílios sem banda larga | SIDRA 9922 + Anatel | `v381` situação `6795` − acessos (`Tipo de Pessoa = 'Pessoa Física'`), com mínimo 0 |
| Renda domiciliar per capita | SIDRA 10295 | `D2C = '13431'` (média, no score); `'13534'` (mediana, só na ficha) |
| HHI | Anatel | soma dos quadrados das participações (em %), por `Grupo Econômico`, ou por `CNPJ` quando o grupo é `OUTROS` |
| Nº de concorrentes / de prestadoras | Anatel | concorrentes na mesma definição do HHI / CNPJs distintos (informativo) |
| Densidade | Anatel + População 2026 | acessos ÷ `POPULAÇÃO ESTIMADA` × 100 |
| Participação da Vivo | Anatel | acessos com `Grupo Econômico = 'TELEFONICA'` ÷ acessos totais |
| % fibra | Anatel | acessos com `Meio de Acesso = 'Fibra'` ÷ acessos totais |
| % via satélite | Anatel | acessos com `Meio de Acesso = 'Satélite'` ÷ acessos totais |
| Crescimento 12 meses | Anatel 2025 + 2026 | acessos ago/2026 ÷ acessos ago/2025 − 1, ligados pela data (sem `LAG`) |

Implementado em `sql/02_indicadores.sql` (tabela `indicadores`, 5.571 linhas). Decisões na seção 1.

Chave de todos os joins: código IBGE de 7 dígitos como texto (`cod_ibge`). Nomes de município: sempre da população 2026 do IBGE.

---

## 10. Pendências para as próximas etapas

Vindas das revisões do `sql/01_clean.sql` e do `sql/02_indicadores.sql` pelo subagente `sql-reviewer` (28/11/2026). **Todas as checagens abaixo estão implementadas em `src/checks.py` (Etapa 5) e passam**; a lista fica como registro do porquê de cada uma. A de mês de referência errado foi testada: com `2026-08-15`, 3 checagens falham.

**`src/checks.py` (Etapa 5), camada clean:**

- `cod_ibge` único e com 7 dígitos em `clean_populacao`, `clean_censo_domicilios` e `clean_censo_renda`.
- `populacao_2026` > 0 em todos os municípios (é o denominador da densidade).
- 6 linhas por município na tabela 9922 e 2 na 10295 antes do pivô (protege contra duplicatas que o `max(...) FILTER` esconderia).
- Nenhum `grupo_economico` NULL em `clean_acessos`.
- Vivo (`is_vivo`) com acessos > 0 em agosto/2026.
- Uma linha por mês em `clean_anatel_total`.
- Somas mensais de `clean_acessos` = `clean_anatel_total`, com tolerância para a diferença conhecida de jan–mar/2026 (seção 3).

**`src/checks.py` (Etapa 5), tabela `indicadores`:**

- `parametros` com exatamente 1 linha (o `CROSS JOIN` multiplicaria as linhas se tivesse mais).
- `mes_ref` e `mes_comp` existem em `clean_acessos` com `tipo_produto = 'INTERNET'` e soma de acessos > 0.
- `sum(indicadores.acessos)` = soma de INTERNET no `mes_ref` em `clean_acessos`: prova que nenhum join perdeu ou duplicou acessos. É a checagem que pega um mês de referência errado (com `2026-08-15`, a tabela sai com 5.571 linhas, códigos únicos e acessos = 0).
- `acessos` não nulo nos 5.571 municípios.
- Exatamente 1 município com os campos do Censo NULL e 1 com `crescimento_12m` NULL, os dois iguais a 5101837.
- Coerência: `acessos_pf`, `acessos_vivo`, `acessos_fibra` e `acessos_satelite` ≤ `acessos`; `domicilios_sem_bl` entre 0 e `domicilios_total`.
- `hhi` entre 0 e 10.000 (com tolerância de arredondamento do DOUBLE) e `hhi ≥ 10.000 ÷ n_concorrentes`.
- Participações de mercado somando ~1 por município (recalcular a partir de `clean_acessos`, porque a tabela não guarda a participação de cada concorrente).
- Nenhum CNPJ com mais de um `grupo_economico` no `mes_ref`.
- `part_rural` entre 0 e 1; `renda_pc_media` > 0.
- Listar as densidades extremas para investigar: no topo, os picos de agosto (alerta 1, ex.: São Miguel das Missões/RS); embaixo, os quase sem acessos (alerta 9).

---

## 11. Próximos passos

1. Etapa 6: escrever o `sql/03_score.sql` com os quatro pilares decididos (seção 1).
