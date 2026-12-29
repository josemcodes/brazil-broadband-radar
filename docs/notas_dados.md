# Notas sobre os dados

Caderno do projeto: o que foi **verificado** nos arquivos, o que foi **decidido** e o que ainda está **em aberto**.
Regra: só entram números vistos em saídas reais; hipóteses e propostas ficam marcadas como tal.

**Como ler.** O resumo abaixo e as seções 1 a 15 descrevem o projeto **como ele está hoje**. Os resultados e as decisões que foram trocados estão na seção 16, com a data e o motivo.

## Estado atual (29/12/2026)

MVP completo e no ar. O score usa os pesos e o tratamento de dado suspeito adotados em 29/12/2026.

| | Expandir | Converter |
|---|---|---|
| Quem entra | Vivo com menos de 100 acessos de fibra | Vivo com 100 ou mais acessos de fibra |
| Municípios | 5.114, dos quais 4.998 no ranking | 456, todos no ranking |
| Pesos | demanda 25%, saturação 30%, renda 30%, concorrência 15% | 20% em cada um dos 5 pilares |
| Possível sub-declaração | fora do ranking (116 municípios) | nenhum caso |
| Queda de mais de 30% em 12 meses | alerta (216), e a nota usa a maior densidade entre hoje e 12 meses antes | só alerta (3) |
| Provedor grande que sumiu dos dados | só alerta (74) | não se aplica |
| 1º colocado | Chapadão do Sul/MS (90,0) | Anápolis/GO (80,4) |

Um município fica sem score (Boa Esperança do Norte/MT, sem Censo 2022). Total: 5.571.

- **Dados:** mediana de jul a set/2026 da Anatel, na versão de 30/11/2026 (seção 2); Censo 2022; população 2026. A base passou por um checkup antes do uso (seção 7).
- **Checagens:** 44, todas passando.
- **Onde está cada assunto:** decisões na seção 1, origem de cada indicador na 9, resultados e sensibilidade na 12, app e mapa na 13, pesos CRITIC na 14, o porquê dos pesos do Expandir na 15, histórico na 16.

---

## 1. Decisões

| Decisão | Motivo | Data |
|---|---|---|
| **Mês de referência = agosto de 2026** | Setembro está incompleto: 897 CNPJs com acessos em agosto não enviaram setembro (1.112.577 acessos), contra 632 CNPJs (486.463) que sumiram de julho para agosto. No mesmo período os grandes cresceram (Vivo +63.385, Starlink +57.213, Claro +27.295). Usar setembro deprimiria a densidade e inflaria a participação dos grandes, inclusive da Vivo. *Na versão de 30/11/2026 setembro melhorou, mas ainda faltam 617 CNPJs (795.421 acessos), e outubro, o mês novo, está ainda mais incompleto: faltam 1.178 (2.464.804). A janela continua a mesma.* | 28/11/2026 |
| **Crescimento em 12 meses = agosto/2026 vs agosto/2025** | Consequência da decisão anterior. Agosto/2025 está completo (seção 4). *Atualizada pela decisão da mediana de 3 meses (abaixo): jul–set/2026 vs jul–set/2025.* | 28/11/2026 |
| **Formato `_Colunas` + `UNPIVOT`** | Mesmo conteúdo do formato longo, ~7× menor em disco. | 27/11/2026 |
| **Fibra = `Meio de Acesso = 'Fibra'`** | `Meio de Acesso` é o meio físico; `Tecnologia = FTTH` aparece até com Rádio e Cabo Coaxial (seção 7). Em 2020 a Anatel passou a separar meio de acesso e tecnologia na coleta. | 28/11/2026 |
| **Indicadores de banda larga só com `Tipo de Produto = 'INTERNET'`** | M2M (máquina a máquina), LINHA_DEDICADA (circuito corporativo) e OUTROS não são banda larga de domicílio; juntos são ~1,6% dos acessos. | 28/11/2026 |
| **`TELEFONICA GLOBAL SOLUTIONS` fica fora da Vivo** | 2.169 acessos (0,03% do grupo); a própria Anatel a classifica em `OUTROS`. | 28/11/2026 |
| **DuckDB fixado em 1.5.6 (voltando do 2.0.1)** | O MCP `mcp-server-motherduck` 1.1.1 exige `duckdb==1.5.6` e não lia o banco criado pelo 2.0.1. Voltamos o venv e o `requirements.txt` e recriamos o banco. Testado: o MCP conta 5.571 linhas em `clean_populacao`, e `python -m src.build` recria o banco com o MCP ligado (graças a `--ephemeral-connections`). Não atualizar o DuckDB sem conferir a versão que o MCP exige. | 28/11/2026 |
| **HHI: concorrente = grupo econômico, ou o CNPJ quando o grupo é `OUTROS`** | Contando `OUTROS` como um só, o HHI mediano (ago/2026, INTERNET) seria 9.214, e 5.496 dos 5.571 municípios passariam de 2.500: quase todo município pareceria um monopólio. Separando os CNPJs de `OUTROS`: mediana 4.165, 4.808 acima de 2.500. Ex.: Fernando Falcão/MA, com 99,7% dos acessos em `OUTROS` (Starlink 53,3%, Ziel 37,8%, ...): HHI 9.946 por grupo, 4.308 com CNPJ. | 28/11/2026 |
| **Renda no score = média (`renda_pc_media`)**; a mediana só entra na análise de sensibilidade | As duas ordenam os municípios quase igual (correlação 0,961), mas a mediana tem 1.149 valores distintos contra 5.468 da média: muitos empates, que achatam o percentil. Custo aceito: a média é puxada pelas famílias mais ricas. *Efeito medido hoje: trocar pela mediana quase não muda a ordem geral, mas troca 6 dos 20 primeiros do Expandir (seção 12).* | 28/11/2026 |
| **Crescimento: ligação pela data (`mes_comp = mes_ref − 12 meses`), sem `LAG`** | O `LAG` conta linhas, não meses, e erraria em municípios com meses faltando. O valor bruto fica na tabela, junto com a base (`acessos_12m_antes`); não é pilar do score. *Desde 29/12/2026, a queda de mais de 30% decide qual densidade entra na nota do Expandir (seção 15).* | 28/11/2026 |
| **Domicílios sem banda larga = domicílios (Censo 2022) − acessos de Pessoa Física, mínimo 0** | Acessos de empresa não estão num domicílio; Pessoa Física é 90,1% dos acessos INTERNET em ago/2026. Aproximação: anos diferentes (2022 vs 2026) e domicílios com mais de um contrato. Em agosto puro, 376 municípios ficavam no piso de 0; com a mediana de 3 meses, 367 (ex.: Itajubá/MG, 35.994 acessos PF para 33.627 domicílios). | 28/11/2026 |
| **Município sem acessos declarados = 0 acessos, não NULL** | Pelo glossário, município ausente significa que nenhuma empresa declarou acessos. Também evita que um mês de referência errado zere os indicadores em silêncio (testado com `2026-08-15`: acessos 0 e domicílios sem banda larga = todos os domicílios). | 28/11/2026 |
| **Boa Esperança do Norte/MT: campos do Censo e crescimento ficam NULL** | O município não existe no Censo 2022 nem na Anatel 2025; nada é estimado. | 28/11/2026 |
| **População judicial: usar a estimativa do IBGE; `pop_judicial` só marca** | A planilha traz a estimativa do IBGE na coluna de população (seção 6). | 28/11/2026 |
| ~~**Picos de um mês só em agosto/2026: não tratados no MVP**~~ | *Substituída pela mediana de 3 meses (abaixo).* Efeito que motivou a troca: São Miguel das Missões/RS tinha a maior densidade do Brasil (154,0) por causa de um pico (alerta 1). | 28/11/2026 |
| **Datas da análise na tabela `parametros`** | `mes_ref` é digitado uma vez só e `mes_comp` é calculado a partir dele; o 02 e o 03 leem daí. Com a mediana, `mes_ref` é o **centro** da janela de 3 meses. | 28/11/2026 |
| **Acessos = mediana de 3 meses por combinação de provedor e município, mês não enviado = 0** (janela jul–set/2026; comparação jul–set/2025; tabela `acessos_mediana`) | Na conferência do top 20, 4 dos 20 primeiros do Expandir eram **vales** de agosto (provedor que não enviou o mês: Tupi Paulista 3.418 / 1.142 / 3.806), e o score premia densidade baixa. Medido: 66 municípios com vale e 56 com pico em agosto; a mediana corrige 62 e 51; o total do Brasil quase não muda (57.783.589 em agosto contra 57.755.940). O "mês ausente = 0" é necessário: sem ele, um CNPJ que só aparece em agosto passa intacto (Marco/CE, 21.519 → 6.259 com a regra). Também explicou Tarrafas/CE (8.422 → 1.143). **Limites:** setembro/2026 incompleto faz a mediana virar "o menor de julho e agosto" para quem não enviou setembro (193.474 acessos descontados em 2026 contra 69.932 em 2025; no top 20, só Paraíso do Tocantins/TO com mais de 10%; na versão de 30/11/2026, o desconto de 2026 caiu para 136.308); acessos que mudam de fatia na janela podem tirar a soma da faixa mensal (519 municípios, 12 por mais de 5%, nenhum no top 20); quedas que duram a janela inteira passam (por isso o alerta de queda). | 28/11/2026 |
| **Converter = município com >= 100 acessos de fibra da Vivo; Expandir = os outros** | Fora das cidades com fibra, a Vivo aparece quase só com cabo metálico (ADSL legado): nos municípios com 1 a 99 acessos da Vivo, 16.827 dos ~16.880 eram cabo metálico (ago/2026). 1.071 municípios tinham só de 1 a 9 acessos da Vivo; usar "qualquer acesso" poria esses municípios no Converter como "as melhores oportunidades". Fibra da Vivo em 465 municípios; 456 com >= 100 (corte natural). | 28/11/2026 |
| **Pesos do Expandir: 25% demanda, 30% saturação, 30% renda, 15% concorrência** (antes, 25% em cada) | Peso igual não dá influência igual: com 25% em cada pilar, a concorrência decidia 40% da nota e a saturação, 7%. Conferido com 2.759 entradas reais de provedores. Detalhes na seção 15. | 29/12/2026 |
| **Converter continua com 20% por pilar** | A mesma conta sugeriu 20/24/24/12/20, mas o ganho ficou dentro da margem de erro (seção 15). | 29/12/2026 |
| **Possível sub-declaração sai do ranking do Expandir** (densidade < 1, ou < 10% da mediana do estado) | Densidade baixa por falta de declaração viraria ponto de saturação. São 116 municípios (130 na base de novembro). Antes, a regra era só densidade < 1 e só marcava. | 29/12/2026 |
| **Queda de mais de 30% em 12 meses: a nota do Expandir usa a maior densidade entre hoje e 12 meses antes** (`densidade_score`) | Um provedor que para de declarar derruba a densidade e faria o município subir. São Luís de Montes Belos/GO era o 1º, em parte por isso. | 29/12/2026 |
| **Alerta para provedor grande que some dos dados** (só no Expandir, sem mudar a nota) | Pitanga/PR está em 3º sem uma provedora que tinha 40% dos acessos, e a queda de 24% não aciona o alerta de queda. O José aprovou o alerta; a regra e os cortes estão na seção 15. | 29/12/2026 |
| **Base da Anatel atualizada para a versão de 30/11/2026** | O arquivo de novembro não existe mais na Anatel, e quem baixasse a base não chegaria aos números do projeto. O José aprovou com uma condição: um checkup completo antes. Nenhum critério de bloqueio foi atingido (seção 7). Pesos, cortes e janela não mudaram. | 29/12/2026 |

As decisões sobre fibra, tipo de produto e `TELEFONICA GLOBAL SOLUTIONS` são **decisões nossas, pela evidência dos dados**: o glossário da Anatel (2019) não define essas colunas e o dicionário de dados atual não foi encontrado (seção 8). Documentar assim no README.

**Decisões do score**, tomadas em 28/11/2026, antes de escrever o `03_score.sql`, e revistas em 29/12/2026. O texto original das que mudaram está na seção 16.

- **Um indicador por pilar, cada um medindo uma coisa só:** Demanda = `domicilios_urbanos` (tamanho do mercado); Saturação = densidade (quanto falta conectar; a coluna usada na nota é a `densidade_score`, seção 9); Poder aquisitivo = `renda_pc_media`; Concorrência = `hhi`. Resolve três problemas de uma vez:
  - *tamanho contado duas vezes:* `domicilios_urbanos` e `domicilios_sem_bl` são absolutos e crescem com o município; com os dois na Demanda, a cidade grande ganharia duas vezes;
  - *redundância:* `densidade` e `domicilios_sem_bl` medem quase a mesma coisa (falta de penetração), um peso dobrado que ninguém decidiu;
  - *piso em 0:* os municípios no piso de `domicilios_sem_bl` empatariam no menor percentil. Com o indicador fora do score, o empate deixa de importar.
- **`domicilios_sem_bl` sai do score e vai para a ficha** ("casas a conquistar").
- **Os indicadores não se repetem.** Correlação de Spearman entre os municípios com score: em cada modo, a maior é entre densidade e renda (0,60 nos dois): cidades mais ricas são mais conectadas. Como no score os dois puxam em sentidos opostos (renda alta é bom, densidade alta é ruim), isso é uma tensão real entre pilares, não redundância. As outras ficam entre −0,29 e 0,19. No Converter, espaço de conversão × concorrência: 0,06 (a participação da Vivo não pesa duas vezes).
- **Renda média no score**, com uma proteção: a análise de sensibilidade compara o ranking com a média e com a mediana. A ordem geral quase não muda (Spearman de 0,990 no Expandir e 0,983 no Converter), mas o topo muda: ficam 14 dos 20 primeiros do Expandir e 15 dos 21 do Converter. A média continua pelo motivo da tabela acima (a mediana tem muitos empates).
- **Sub-declaração (alertas 9 e 11): fora do ranking do Expandir** desde 29/12/2026 (antes, só marcava). Densidade menor que 1, ou menor que 10% da mediana do estado: 116 municípios. Parte é real (renda, rede), parte deve ser provedor que não declara à Anatel, e os dados não separam as duas. A densidade é menor no Nordeste (mediana de 11,9, contra 23,5 no resto do país), e por isso o corte compara cada município com o seu estado. Referência independente para a V2: tabela 9936 do Censo (domicílios com Internet).
- **Cidades de praia: hipótese descartada como fator** (alerta 10).
- **Percentil calculado dentro de cada modo** (`PARTITION BY modo`): a mediana de domicílios urbanos é 38.084 no Converter e 2.205 no Expandir (só os que estão no ranking); misturar os dois distorceria a nota. Por isso o score de um modo não é comparável com o do outro.
- **Concorrência: HHI menor = melhor nos dois modos.** A presença da Vivo pesa de formas opostas nos dois modos (ausência no Expandir, presença com participação baixa no Converter), mas não houve bom motivo para inverter o HHI: mercado pulverizado é mais fácil tanto para entrar quanto para ganhar clientes.
- **Score = média ponderada dos percentis × 100.** Expandir: demanda 25%, saturação 30%, renda 30% e concorrência 15%, desde 29/12/2026 (seção 15). Converter: 20% por pilar, com o espaço de conversão = participação da Vivo menor é melhor. O app recalcula com outros pesos a partir dos percentis.
- **Município sem algum indicador fica 'Sem dados' e sem score** (só Boa Esperança do Norte).
- **Cinco alertas** (cortes na CTE `regras` do `03_score.sql`). Marcam, não excluem, menos a sub-declaração no Expandir. Os cortes foram escolhidos pela distribuição, não vêm de fonte oficial.
  - *Sub-declaração:* densidade < 1 ou, no Expandir, < 10% da mediana do estado. 116 municípios.
  - *Queda forte:* crescimento em 12 meses < −30%. 219 municípios.
  - *Provedor grande sumiu* (só no Expandir, desde 29/12/2026): 74 municípios. Regra na seção 15.
  - *Satélite urbano:* satélite >= 20% dos acessos e rural < 30% dos domicílios. 234 municípios. É **oportunidade** (demanda reprimida), não algo a evitar: no rural, o satélite é natural; no urbano, sugere falta de rede fixa.
  - *Mercado já com fibra* (só no Expandir, desde 19/12/2026): fibra >= 80% dos acessos e contratos de pessoa física >= 80% dos domicílios. 737 municípios.

A tabela de indicadores do CLAUDE.md segue estas decisões.

---

## 2. Arquivos em `data/raw/`

Todos gerados por `python -m src.download` (baixa e extrai; idempotente).

| Arquivo | Origem | Tamanho (bytes) | Uso |
|---|---|---|---|
| `acessos_banda_larga_fixa.zip` | Anatel, dados abertos | 1.087.144.449 | Fonte dos CSVs abaixo (27 arquivos, ~8,9 GB descompactados) |
| `anatel/Acessos_Banda_Larga_Fixa_2025_Colunas.csv` | extraído do ZIP | 157.645.104 | Crescimento em 12 meses |
| `anatel/Acessos_Banda_Larga_Fixa_2026_Colunas.csv` | extraído do ZIP | 154.723.800 | Mês de referência |
| `anatel/Acessos_Banda_Larga_Fixa_Total.csv` | extraído do ZIP | 3.567 | Total Brasil por mês: validar somas |
| `anatel/Densidades.pdf` | extraído do ZIP | 139.962 | Metadados da densidade da Anatel (seção 8) |
| `Glossario.pdf` | Anatel | 40.359 | Glossário de 2019 (seção 8) |
| `POP2026_20261029.xlsx` | IBGE, FTP | 291.627 | População 2026: denominador da densidade |
| `censo2022_t9922_domicilios_situacao.json` | SIDRA, tabela 9922 | 11.130.673 | Domicílios e moradores por situação (Total/Urbana/Rural) |
| `censo2022_t10295_renda_per_capita.json` | SIDRA, tabela 10295 | 6.964.567 | Renda domiciliar per capita média e mediana |

**Versão em uso.** O ZIP da Anatel foi publicado em 02/12/2026, e os arquivos de 2026 dentro dele são de 30/11/2026. SHA-256:

- ZIP: `90673aaefd9734fc87172f4cc553b67993ee6fd06d246267640e3140477ded73`
- CSV de 2026: `9b4fa86c68a73a3636e8204113efe2659649d4a154cfa13867e1862e774fa2f7`
- CSV de 2025: `3f44bdc612a241641d901dabfa7ba5cb05e941fd6487577a11177900dedb8e91` (julho de 2026, igual ao da versão anterior)

Para saber se o arquivo baixado é o mesmo, compare com `sha256sum` (Linux) ou `Get-FileHash` (Windows). Até 29/12/2026, o projeto usava a versão baixada em novembro. Os JSON do IBGE mudaram poucos bytes, mas os valores de população, domicílios e renda são idênticos nos 5.571 municípios.

---

## 3. Anatel: formato e perfil de 2026 (`_2026_Colunas.csv`)

Medido na versão de 30/11/2026. **992.287 linhas, 23 colunas** (13 descritivas + 10 de mês). UTF-8 com BOM, separador `;`, fim de linha `\r\n`, cabeçalho na 1ª linha.

**Leitura no DuckDB** (`read_csv` com auto-detecção):

- Separador, aspas e quebra de linha detectados corretamente.
- O BOM é removido sozinho: a primeira coluna vem como `CNPJ`, limpa. Acentos nos nomes também vêm certos.
- `CNPJ` vem como `VARCHAR` (certo: preserva o zero à esquerda; todos têm 14 dígitos).
- **Corrigir:** `Velocidade` vem como `VARCHAR` por causa da vírgula decimal → `decimal_separator=','` + tipo `DOUBLE`.
- **Corrigir:** `Código IBGE Município` vem como `BIGINT` → declarar `VARCHAR` (mesmo tipo das bases do IBGE).
- Colunas de mês vêm como `BIGINT` (certo). Ausência de envio aparece como **NULL**, nunca como zero; não há negativos.

**Colunas**, na ordem do cabeçalho: `CNPJ`, `Velocidade`, `Município`, `UF`, `Faixa de Velocidade`, `Tecnologia`, `Empresa`, `Porte da Prestadora`, `Tipo de Pessoa`, `Tipo de Produto`, `Código IBGE Município`, `Grupo Econômico`, `Meio de Acesso`, `2026-01` … `2026-10`.

**Valores distintos** (linhas / acessos em setembro de 2026):

| Coluna | Valores |
|---|---|
| `Tipo de Pessoa` | Pessoa Física 445.146 / 52.126.623 (88,7%); Pessoa Jurídica 547.141 / 6.657.274 |
| `Tipo de Produto` | INTERNET 857.492 / 57.844.553; LINHA_DEDICADA 105.815 / 461.987; M2M 5.733 / 396.265; OUTROS 23.247 / 81.092 |
| `Meio de Acesso` | Fibra 47.749.385; Cabo Coaxial 7.415.831; Rádio 1.896.126; Satélite 1.170.531; Cabo Metálico 552.024 |
| `Porte da Prestadora` | Pequeno Porte 809.488 / 34.852.052; Grande Porte 182.601 / 23.931.845; nulo 198 |
| `Faixa de Velocidade` | `> 34Mbps` 55.940.212 (95,2%); `2Mbps a 12Mbps` 1.123.358; `12Mbps a 34Mbps` 1.035.845; `512kbps a 2Mbps` 586.417; `0Kbps a 512Kbps` 98.065 (atenção: `kbps` minúsculo em uma faixa, `Kbps` em outra) |
| `Tecnologia` | 31 valores. Maiores: FTTH 45.523.980; HFC 7.322.293; ETHERNET 2.464.057; VSAT 1.163.779; Wi-Fi 909.369; FWA 660.073; FTTB 353.253 |

`Velocidade` está em **Mbps** (os mínimos e máximos de cada `Faixa de Velocidade` batem com essa unidade).

**Somas mensais vs. arquivo Total** (antes de qualquer filtro: o Total inclui todos os tipos de produto):

| Mês | Soma no `_Colunas` | Arquivo Total | Diferença | Mudou em relação a novembro |
|---|---|---|---|---|
| jan | 55.819.989 | 55.845.849 | −25.860 | não |
| fev | 56.429.992 | 56.456.202 | −26.210 | não |
| mar | 56.955.213 | 56.981.463 | −26.250 | não |
| abr | 57.390.270 | 57.390.270 | 0 | não |
| mai | 57.994.516 | 57.994.516 | 0 | não |
| jun | 58.491.663 | 58.491.663 | 0 | +60.054 |
| jul | 58.806.455 | 58.806.455 | 0 | +199.483 |
| **ago** | **58.935.827** | **58.935.827** | **0** | +234.337 |
| set | 58.783.897 | 58.783.897 | 0 | +539.975 |
| out | 57.120.817 | 57.120.817 | 0 | mês novo |

- Jan–mar ficam ~26 mil abaixo (0,05%): provavelmente revisão posterior (o glossário avisa que os dados podem ser corrigidos). O `checks.py` deve tolerar essa diferença.
- CNPJs com acessos > 0 por mês: jun 11.010; jul 11.049; ago 10.925; set 10.653; out 9.782.

---

## 4. Anatel: perfil de 2025 (`_2025_Colunas.csv`)

| Item | 2025 | 2026 |
|---|---|---|
| Formato, 13 colunas descritivas (nomes e ordem), tipos detectados | iguais | iguais |
| Colunas de mês | `2025-01` … `2025-12` | `2026-01` … `2026-10` |
| Linhas | 990.497 | 992.287 |
| Municípios | **5.570** (sem 5101837) | 5.571 (e 2 códigos inválidos em outubro, seção 7) |
| Somas iguais às do Total | 12 de 12 meses | abr–out |
| Linhas sem Empresa/Grupo/Porte | 0 | 198 |
| Códigos com mais de uma grafia de nome | 0 | 24 |

- O mesmo `read_csv` (com `decimal_separator=','` e os tipos da seção 3) funciona nos dois anos: dá para juntar 2025 e 2026 numa só tabela longa.
- **Agosto/2025 está completo:** é o mês de 2025 com mais CNPJs enviando (9.807) e a menor perda de acessos do ano. Soma: **54.790.127** (bate com o Total).
- **Crescimento Brasil ago/2025 → ago/2026:** 54.790.127 → 58.935.827 = **+7,57%**.
- **Vivo:** 7.805.507 (14,25%) → 8.543.692 (14,50%) = +9,46%; os mesmos 2 CNPJs; presente em 1.856 → 2.164 municípios.
- **Novembro/2025 teve queda do mesmo tipo de setembro/2026** (780 CNPJs sem envio, −0,73%; 305 voltaram em dezembro): o atraso de envio é um padrão recorrente.

---

## 5. Como as coisas aparecem no dado (Anatel)

- **Municípios:** 5.571 códigos em 2026, todos com 7 dígitos e sem nulos, iguais aos 5.571 da população 2026 do IBGE. Boa Esperança do Norte/MT (5101837) aparece em 2026 a partir de abril; **não existe em 2025 nem no Censo 2022**.
- **Grupo Telefônica (Vivo):** só a grafia `TELEFONICA`, com `Empresa = VIVO` em 2 CNPJs: 02558157000162 e 03199519000139. Setembro/2026: 8.607.073 (14,64%).
- **"OUTROS":** 24.112.697 acessos em setembro/2026 (41,0%), **12.539 CNPJs** e 11.704 nomes. Cada CNPJ tem um único nome: **o CNPJ é a chave confiável**. A **Starlink** está em `OUTROS` (CNPJ 40154884000153, 994.020 acessos em set/2026): tratar "OUTROS" como um concorrente único distorceria o HHI.
- **O grupo econômico vale por linha e por mês, não por CNPJ:** 8 CNPJs trocam de grupo dentro de 2025 (ex.: ZAAZ passa de OUTROS a SKY em ago/2025; SKY vira `SKY/ZAAZ` em 2026; a Sempre é absorvida pela BRASIL TECPAR; a DESKTOP passa ao grupo TELECOM AMERICAS em out/2026, fora da janela). Depois do `UNPIVOT`, usar o grupo da própria linha; nunca uma tabela fixa CNPJ → grupo.
- **A Oi trocou de CNPJ em mar/2025** (sempre no grupo OI): só afeta análises por CNPJ.
- **Satélite:** `Meio de Acesso = 'Satélite'`: 1.170.531 acessos (1,99%) em set/2026. Maiores: Starlink 994.020; Hughes 117.090; Claro 16.470; Telebras 13.294; Viasat 10.327.
- **Top 10 grupos em set/2026:** OUTROS 24.112.697; TELECOM AMERICAS 10.903.905; TELEFONICA 8.607.073; OI 3.482.496; BRISANET 1.589.411; BRASIL TECPAR 1.387.961; VERO 1.290.026; GIGA MAIS FIBRA 1.276.717; DESKTOP 1.195.706; TELECOM ITALIA 938.371.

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

## 7. Problemas conhecidos nos dados

Com o motivo de importar para a pipeline e o tratamento de cada um. Os exemplos vêm da base de novembro de 2026, menos onde a versão de 30/11 é citada; o checkup dela está no fim da seção. Os que mais mexem no score são o 1, o 9 e o 11; todos os três têm tratamento hoje.

1. **Picos de um mês só em agosto/2026:** 80 combinações CNPJ × município com agosto acima de 3× o maior entre julho e setembro (157.369 acessos em 75 municípios). Ex.: Massa Telecom em São Miguel das Missões/RS (jul 948, ago 10.051, set 1.034). *Por que importa:* infla a densidade desses municípios, que entra no score. **Etapa 5 (`checks.py`, relatório):** com a definição do relatório (só INTERNET, CNPJ × município, agosto > 3× o maior vizinho e **os dois vizinhos enviados**), são 65 combinações em 64 municípios (34.771 acessos em agosto). Não reproduzi os números acima, da Etapa 2; a diferença deve vir da definição (recorte de produto e de vizinhos). Exigir os dois vizinhos é necessário: sem isso, 956 combinações viram "pico" só porque o provedor não enviou setembro (incompleto). Entre as 15 maiores densidades, só 3 são pico: São Miguel das Missões/RS (154,0 → 28,7 sem o excesso), Passagem/RN (123,6 → 21,7) e Vitorino/PR (80,6 → 28,8). **Etapa 6: tratado pela mediana de 3 meses** (seção 1). Na versão de 30/11, a mesma definição dá 81 combinações em 80 municípios (40.401 acessos em agosto), tratadas do mesmo jeito. A maior densidade do Brasil é a de São Sebastião do Tocantins/TO (92,8), sem pico, mas com 3,1 contratos de pessoa física por domicílio.
2. **Crescimento em 12 meses é ruidoso nos municípios pequenos:** 594 com mais de +100% e 146 com menos de −50% (ex.: Sapucaia/PA −98,7%, por um provedor que enviou ~12 mil acessos só de jul a nov/2025). *Por que importa:* o crescimento mede mais a irregularidade de envio que o mercado. Não é pilar do score, mas uma queda de mais de 30% muda a densidade que entra na nota do Expandir (seção 15). Na tabela `indicadores` de hoje (só INTERNET, mediana de 3 meses): 597 acima de +100% e 102 abaixo de −50%; mediana municipal +13,4% contra +8,4% no Brasil; extremo Porto do Mangue/RN, de 12 para 707 acessos (+5.792%).
3. **Fibra:** combinações sem sentido físico como FTTH + Rádio (139.718), FTTH + Cabo Coaxial (53.253), FTTH + Cabo Metálico (26.324). *Resolvido por decisão:* usar `Meio de Acesso`.
4. **`Velocidade` tem outliers absurdos** (até 27.783.203.125 Mbps em 2025). *Por que importa:* qualquer média de velocidade fica inválida. Usar `Faixa de Velocidade`.
5. **Nomes de município variam dentro do mesmo código** na Anatel 2026 (24 códigos). *Por que importa:* nunca agrupar por nome; usar o código e o nome do IBGE.
6. **198 linhas sem Empresa, Grupo e Porte** em 2026 (CNPJ 11159733000190, todos os meses nulos). *Por que importa:* viram `NULL` no grupo; remover na camada clean.
7. **CNPJs com o mesmo valor em meses seguidos** (562 em ago→set/2026; 352 em jul→ago/2025). Pode ser repetição do último envio. A verificar; afeta pouco.
8. **A combinação de colunas descritivas não é única** (1.658 repetidas em 2026). *Por que importa:* não usar essas colunas como chave; somar continua correto.
9. **Municípios com acessos quase nulos em ago/2026:** Vargem Alegre/MG tem 4 acessos para 5.768 habitantes (densidade 0,07, a menor do Brasil; 1 prestadora só); Vargem Alegre e Livramento/PB não têm nenhum acesso de Pessoa Física. *Por que importa:* aparecem com toda a demanda em aberto (ex.: Vargem Alegre com 2.207 domicílios sem banda larga) e podem subir no score sem motivo real. **Etapa 5 (relatório do `checks.py`):** os meses vizinhos mostram valores baixos e **estáveis** (Vargem Alegre jul/ago/set = 6/4/5; Passagem/PB 5/5/5; Ouro Velho/PB 7/7/7): não é falha de um mês, é provável **sub-declaração** (provedores que não declaram à Anatel). No Brasil, 95 municípios têm densidade < 1 e 547 < 5. **Etapa 6:** a mediana não muda esses casos (valor baixo e estável não é ruído); com ela, 91 municípios ficam com densidade < 1 e 540 com menos de 5. **Desde 29/12/2026:** a regra também compara com a mediana do estado, e tira do ranking do Expandir quem fica abaixo. Na versão de 30/11, são 82 municípios com densidade < 1, 511 com menos de 5 e 116 fora do ranking (seção 15).
10. **Densidades altas sem pico:** entre as 15 maiores há cidades de praia (Xangri-lá/RS 82,2; Capão da Canoa/RS 78,1; Bombinhas/SC 77,5; Imbé/RS 76,2). A hipótese das casas de veraneio (donos contados na população de outra cidade) foi **descartada como fator** (28/11/2026): as casas de veraneio costumam manter a internet o ano todo, então esses contratos são reais e o mercado de fato está atendido; a densidade alta descreve bem a situação. Fica, no máximo, como observação nas limitações do README. **Etapa 6:** Tarrafas/CE (111,9) era um CNPJ que só enviou agosto; com a mediana, vai a 15,2. Monte Carlo/SC (88,2) segue sem explicação, com os 3 meses estáveis (8.102 / 8.115 / 8.108): parece real.
11. **Queda a partir de agosto/2026:** 52 municípios têm agosto mais de 3× abaixo de julho, e setembro continua baixo (ex.: Pedro Régis/PB jul/ago/set = 296/4/4; Belém de Maria/PE 376/14/15; Anajatuba/MA 2.476/48/50). Não é um vale de um mês só: um provedor parou de enviar (ou saiu do mercado) a partir de agosto. *Por que importa:* derruba a densidade e o crescimento desses municípios; mesmo efeito de falso positivo do alerta 9. **Etapa 6:** os vales de UM mês (agosto baixo, setembro de volta: Tupi Paulista, Junqueirópolis) são tratados pela mediana. As quedas que duram a janela inteira passam, inclusive as de 2025 (São Luís de Montes Belos/GO: 9.185 → 1.489 em out/2025, e assim ficou). Para elas, o `alerta_queda_12m` (crescimento < −30%): 219 municípios, 216 deles no Expandir (256 e 253 na base de novembro: parte das quedas era envio atrasado). Pode ser real ou envio: os dados não separam. **Desde 29/12/2026:** no Expandir, a nota usa a maior densidade entre hoje e 12 meses antes (`densidade_score`), e São Luís de Montes Belos está em 85º, e não em 1º. Restam 2 com esse alerta entre os 20 primeiros: Auriflama (13º do Expandir) e Tubarão (2º do Converter, onde a regra não se aplica).

Fechado: ~~BOM no início do arquivo~~ (o DuckDB remove sozinho); ~~Anatel com 5.570 municípios~~ (em 2026 tem os mesmos 5.571 do IBGE).

### Checkup da base de 30/11/2026

Feito em 29/12/2026, a pedido do José, antes de trocar a base. Os critérios foram escritos antes de olhar os resultados. **Conclusão: usar, com os alertas que já existem.** Nenhum critério de bloqueio foi atingido.

| Pergunta | Resultado | Decisão |
|---|---|---|
| O arquivo está íntegro? | Mesmas colunas, sem linha repetida nem valor negativo; as somas de abril a outubro batem com o Total. Janeiro a maio de 2026 e todo o ano de 2025 não mudaram | usar |
| Códigos de município válidos? | Dois códigos que não existem no IBGE (4300001 e 4300002, 9 acessos da Starlink), só em outubro, fora da janela | usar |
| O IBGE mudou? | População, domicílios e renda idênticos | usar |
| Por que 3.071 municípios mudaram? | Envio atrasado que chegou: 3.018 subiram e 53 caíram. Nos 111 que mudaram mais de 20%, uma a três prestadoras explicam a diferença em 110 | usar |
| O ranking mudou muito? | Spearman com o anterior: 0,998 (Expandir) e 0,999 (Converter). Ficam 19 dos 20 e 21 dos 22 primeiros | usar |
| E se a janela fosse outra? | De junho a agosto, de agosto a outubro ou 5 meses: ficam 16 a 18 dos 20 primeiros do Expandir, com o mesmo 1º | usar |

**Dois casos explicados:**

- **Juína/MT, do 3º para o 12º: correção.** Pela diferença, faltavam agosto e setembro da Startnet. Agora tem 1.998 e 2.158 acessos, perto dos 2.106 de um ano antes. A densidade certa é 14,7, e não 10,6.
- **Marco/CE, de 6.259 para 21.514 acessos: irregularidade.** A Voo Telecom foi de 4.185 para 14.567 acessos de março para abril, numa cidade de 7.594 domicílios. Provavelmente declara ali clientes de outras cidades. O efeito é só tirar pontos de Marco (4.920º).

**Irregularidades que a base tem** (as de 2025 e do início de 2026 já estavam na de novembro, porque esses meses não mudaram):

- **Cidade trocada.** Prestadoras que lançam os acessos na cidade errada, muitas vezes a de nome vizinho na lista: Araçuaí e Araçaí, Anicuns e Anhanguera, Nazaré e Muritiba. A mediana corrige quando dura um mês só. Na janela, a Gnet saiu de Vera Cruz/BA e apareceu em Capim Grosso/BA. Vera Cruz tem o alerta de queda e fica em 112º.
- **Contratos demais.** 115 municípios têm mais de 1,2 contrato de pessoa física por domicílio (110 antes). Parte é cidade de praia, parte é erro. Eles perdem pontos, não ganham: o melhor do Expandir está em 345º. Sem os 115, os 20 primeiros do Expandir seriam os mesmos.
- **Prestadora que sumiu sem alerta.** Em 95 municípios do Expandir, uma prestadora com 20% ou mais dos acessos não enviou agosto nem setembro, e a queda total ficou abaixo de 30%. Se todas as prestadoras assim (3.246 casos no país, 517 mil acessos) ainda atendessem, 18 dos 20 primeiros e 98 dos 100 primeiros do Expandir continuariam. *Virou alerta no mesmo dia: a regra final separa as vendas e marca 74 municípios (seção 15).*

**O que escapava das regras no topo** (Pitanga, Aquidauana e Camapuã têm hoje o alerta de provedor sumido):

- **Pitanga/PR (3º).** A Paraná Web tinha 2.097 acessos em junho e não enviou mais nada, nem em outubro. A queda em 12 meses é de 24%, abaixo do corte de 30%. Com ela, a densidade iria de 9,1 para 15,0, e a cidade para o 24º lugar. A base de novembro já tinha o mesmo problema (4º).
- **Bonito/MS (8º), Aquidauana/MS (9º) e Camapuã/MS (18º)** também perderam uma prestadora em 2026. Com a maior densidade dos últimos 24 meses, continuariam entre os 100 primeiros (15º, 12º e 55º).
- **Itanhém/BA (95º)** voltou ao ranking por pouco: 1,14 acesso por 100 habitantes, contra o corte de 1. Tem o alerta de queda (−77%), e a nota já usa a densidade de um ano antes.

Critérios, scripts e tabelas do checkup ficaram fora do repositório. O que dá para refazer daqui são o `src/checks.py` e o `src/sensibilidade.py`.

---

## 8. Glossário e documentação da Anatel

- **`Glossario.pdf` (2019):** documento genérico de uma página. Lista as "consolidações" (empresa, faixa, grupo, município, tecnologia, UF, total), mas **não define as colunas atuais** (`Meio de Acesso`, `Tipo de Produto`, `Tipo de Pessoa`). Diz que os dados vêm das prestadoras e **podem ser corrigidos no futuro**, e que um município ausente significa que nenhuma empresa declarou acessos nele.
- **`Densidades.pdf`:** a densidade oficial da Anatel para banda larga fixa é **acessos por 100 domicílios**. A densidade deste projeto (CLAUDE.md) é **por 100 habitantes**: as duas não são comparáveis diretamente. Explicar no README.
- **Dicionário de dados atual:** não encontrado. A página de dados abertos da Anatel bloqueia leitura automática (verificação anti-robô) e o manual de coleta achado na busca era o de telefonia fixa (STFC). Uma notícia do Teletime (12/06/2020) registra que a Anatel passou a separar meio de acesso e tecnologia na coleta.

---

## 9. Mapa dos indicadores

Fonte e colunas de cada indicador do CLAUDE.md. Base da Anatel: **mediana de jul–set/2026** por combinação de provedor e município (tabela `acessos_mediana`; seção 1), `Tipo de Produto = 'INTERNET'`, salvo indicação. Onde a tabela abaixo diz "ago/2026" ou "ago/2025", leia "janela centrada em agosto".

| Indicador | Fonte | Colunas / cálculo |
|---|---|---|
| Domicílios urbanos | SIDRA 9922 | `D2C = '381'` e `D4C = '1'` |
| % rural | SIDRA 9922 | `v381` situação `2` ÷ situação `6795` |
| Domicílios sem banda larga | SIDRA 9922 + Anatel | `v381` situação `6795` − acessos (`Tipo de Pessoa = 'Pessoa Física'`), com mínimo 0 |
| Renda domiciliar per capita | SIDRA 10295 | `D2C = '13431'` (média, no score); `'13534'` (mediana, só na análise de sensibilidade) |
| HHI | Anatel | soma dos quadrados das participações (em %), por `Grupo Econômico`, ou por `CNPJ` quando o grupo é `OUTROS` |
| Nº de concorrentes / de prestadoras | Anatel | concorrentes na mesma definição do HHI / CNPJs distintos (informativo) |
| Densidade (`densidade`, na ficha) | Anatel + População 2026 | acessos ÷ `POPULAÇÃO ESTIMADA` × 100 |
| **Densidade usada na nota** (`densidade_score`) | Anatel 2025 + 2026, População 2026 | igual à `densidade`, menos no Expandir com queda de mais de 30% em 12 meses: a maior entre a de hoje e `100 × acessos_12m_antes ÷ população 2026` |
| Participação da Vivo | Anatel | acessos com `Grupo Econômico = 'TELEFONICA'` ÷ acessos totais |
| Provedor que sumiu (`provedor_sumido`, `acessos_provedor_sumido`) | Anatel 2025 + 2026 | `Empresa` e mediana dos acessos de out/2025 a jun/2026 de quem não aparece em ago e set/2026 (tabela `provedores_sumidos`) |
| % fibra | Anatel | acessos com `Meio de Acesso = 'Fibra'` ÷ acessos totais |
| % via satélite | Anatel | acessos com `Meio de Acesso = 'Satélite'` ÷ acessos totais |
| Crescimento 12 meses | Anatel 2025 + 2026 | acessos ago/2026 ÷ acessos ago/2025 − 1, ligados pela data (sem `LAG`) |

**Do indicador à nota (tabela `score`):**

| Pilar | Coluna usada | Percentil | Melhor quando | Expandir | Converter |
|---|---|---|---|---|---|
| Demanda | `domicilios_urbanos` | `p_demanda` | maior | 25% | 20% |
| Saturação | `densidade_score` | `p_saturacao` | menor | 30% | 20% |
| Poder aquisitivo | `renda_pc_media` | `p_renda` | maior | 30% | 20% |
| Concorrência | `hhi` | `p_concorrencia` | menor | 15% | 20% |
| Espaço de conversão | `part_vivo` | `p_espaco_conversao` | menor | – | 20% |

Os indicadores estão em `sql/02_indicadores.sql` (tabela `indicadores`, 5.571 linhas); a `densidade_score`, os percentis, o score e os alertas, em `sql/03_score.sql` (tabela `score`). Decisões nas seções 1 e 15. A coluna `acessos_vivo_fibra` (Vivo com `Meio de Acesso = 'Fibra'`) define o modo Converter no `sql/03_score.sql`.

Chave de todos os joins: código IBGE de 7 dígitos como texto (`cod_ibge`). Nomes de município: sempre da população 2026 do IBGE.

---

## 10. Checagens de qualidade

O `src/checks.py` tem **44 checagens, e todas passam** (última rodada: 29/12/2026). A lista fica como registro do porquê de cada uma. As primeiras vieram das revisões do `sql/01_clean.sql` e do `sql/02_indicadores.sql` pelo subagente `sql-reviewer` (28/11/2026). A de mês de referência errado foi testada: com `2026-08-15`, 3 checagens falham.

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

**Etapa 6 (mediana e score)**. Com a mediana, as checagens de meses, soma, participações, "Vivo > 0" e "um grupo por CNPJ" passaram a olhar as janelas de 3 meses; as que eram "do mês de referência" acima valem para a janela.

- Os 6 meses das duas janelas existem com acessos; a `acessos_mediana` bate com uma mediana recalculada de outro jeito (`list_sort`), com `EXCEPT ALL` nos dois sentidos; chave única na `acessos_mediana`.
- Tabela `score`: chave e contagem; modo coerente com a regra (fibra da Vivo >= 100) e 'Sem dados' só em 5101837; sem score só 'Sem dados' e a sub-declaração do Expandir; nenhuma entrada do ranking NULL; percentis entre 0 e 1 e NULL só onde devem; **teste de sentido** (correlação de cada percentil com o seu indicador, positiva ou negativa conforme o pilar, por modo); score igual à média ponderada recalculada, com os pesos de cada modo; posição de 1 a N; alertas nunca NULL.
- Arquivo gold: o Parquet tem exatamente as mesmas linhas da tabela `score` (`EXCEPT ALL`), `cod_ibge` texto e `mes_ref` igual ao de `parametros`.
- Relatórios: densidades extremas com os 3 meses da janela; top 10 de cada modo com os alertas; alertas de risco no top 20 e no top 100; Expandir com a maior participação da Vivo; desde 29/12/2026, quem ficou fora do ranking, por estado.

**Acrescentadas depois da Etapa 6:**

- 38ª: a malha do mapa tem os mesmos municípios da tabela `score` (seção 13).
- 39ª: o JSON do CRITIC tem os pilares de cada modo, pesos > 0 e soma 1 (seção 14).
- 40ª (19/12/2026): o alerta de mercado com fibra só aparece no Expandir (seção 13).
- 41ª e 42ª (29/12/2026): a regra de sub-declaração e a `densidade_score` (seção 15).
- 43ª e 44ª (29/12/2026): a tabela `provedores_sumidos`, refeita por outro caminho, e a regra do alerta de provedor sumido (seção 15).

---

## 11. Próximos passos

Prints, deploy no Streamlit Community Cloud e link no README: feitos em 28 e 29/11/2026. O que resta:

- **Próxima janela:** outubro ainda está incompleto. Quando andar, a compra da Desktop pela Claro passa a juntar as duas no HHI; medido na janela atual, os 20 primeiros não mudam.
- **Pesos CRITIC:** decidir se o cálculo passa a usar os mesmos municípios e a mesma densidade da nota (seção 14). O efeito é pequeno.
- **Modelo de penetração esperada (V2):** fica para depois.
- **Média geométrica** como cenário da sensibilidade, e **malha com topologia compartilhada** (seção 13).

---

## 12. Score: resultados

Medido em 29/12/2026 no `data/gold/municipios.parquet`, janela jul a set/2026. Base da Anatel de 30/11/2026. Os resultados com a base de novembro e com pesos iguais estão na seção 16.

| Modo | Municípios | No ranking | Score mín. / máx. | Sub-declaração | Satélite urbano | Queda > 30% | Provedor sumiu | Já com fibra |
|---|---|---|---|---|---|---|---|---|
| Expandir | 5.114 | 4.998 | 9,2 / 90,0 | 116 (fora do ranking) | 234 | 216 | 74 | 737 |
| Converter | 456 | 456 | 13,8 / 80,4 | 0 | 0 | 3 | não se aplica | não se aplica |
| Sem dados | 1 (Boa Esperança do Norte) | – | – | – | – | – | – | – |

**Top 10 Expandir:** Chapadão do Sul/MS (90,0), Água Boa/MT (86,2), Pitanga/PR (84,7, provedor sumiu), Sapezal/MT (84,7, satélite urbano), Aparecida do Taboado/MS (84,6), Santa Fé do Sul/SP (82,7), Ivinhema/MS (82,6), Bonito/MS (82,5, satélite urbano), Aquidauana/MS (82,3, satélite urbano e provedor sumiu), Silvânia/GO (82,0, satélite urbano). Perfil: cidades médias do agro (MT, MS, GO, interior de SP), com renda alta e densidade baixa.

**Top 10 Converter:** Anápolis/GO (80,4), Tubarão/SC (80,3, queda −39%), Chapecó/SC (77,8), Jaboatão dos Guararapes/PE (76,9), Criciúma/SC (76,9), Fortaleza/CE (76,4), Recife/PE (76,2), Gravataí/RS (76,1), Salvador/BA (75,3), Olinda/PE (75,2). Perfil: cidades grandes e médias com fibra da Vivo e participação baixa (ex.: Fortaleza 8,0%, Anápolis 6,9%, Tubarão 4,5%).

**Alertas no topo do Expandir:** queda > 30%: 1 no top 20 (Auriflama/SP, 13º) e 5 no top 100. Provedor grande que sumiu: 3 no top 20 e 4 no top 100. Satélite urbano: 6 no top 20 e 20 no top 100. Mercado já com fibra: nenhum no top 100. **No Converter:** 1 queda no top 20 (Tubarão), a mesma no top 100.

**Municípios que o José conhece:** São Paulo (Converter, 247º de 456, score 48,5: maior mercado e renda alta, mas a Vivo já tem 44,8%), Itajubá (Converter, 354º, score 40,5: Vivo com 7,8%, mas densidade alta e mercado dominado pela G6) e Maria da Fé (Expandir, 1.652º de 4.998, score 55,7).

**O score de um modo não é comparável com o do outro:** cada um diz quão boa é a oportunidade entre as do mesmo tipo.

### Por que o 1º colocado está lá (`python -m src.sensibilidade`)

Pontos de um pilar = percentil × peso do pilar. As medianas são dos municípios no ranking.

**Expandir: Chapadão do Sul/MS (score 90,0)**

| Indicador | Valor | Mediana do Expandir | Percentil | Pontos |
|---|---|---|---|---|
| Domicílios urbanos | 10.186 | 2.205 | 0,91 | 22,8 de 25 |
| Densidade | 8,1 | 18,4 | 0,83 | 24,9 de 30 |
| Renda média | R$ 2.091 | R$ 1.127 | 0,96 | 28,8 de 30 |
| HHI | 2.542 | 4.295 | 0,90 | 13,5 de 15 |

É bom em todos os pilares ao mesmo tempo (nenhum abaixo de 0,83) e não tem alerta. Os acessos caíram 3% em 12 meses, longe do corte de 30%.

**Converter: Anápolis/GO (score 80,4)**

| Indicador | Valor | Mediana do Converter | Percentil | Pontos |
|---|---|---|---|---|
| Domicílios urbanos | 139.993 | 38.084 | 0,88 | 17,7 de 20 |
| Densidade | 17,3 | 34,1 | 0,95 | 19,1 de 20 |
| Renda média | R$ 1.723 | R$ 1.734 | 0,49 | 9,8 de 20 |
| HHI | 1.318 | 2.320 | 0,93 | 18,7 de 20 |
| Participação da Vivo | 6,9% | 12,3% | 0,76 | 15,2 de 20 |

Cidade grande com fibra da Vivo, metade da densidade típica do Converter, mercado pulverizado e Vivo com só 7%: o perfil de conversão. A renda é mediana (o único pilar fraco), compensada pelos outros quatro. Sem alertas.

### Análise de sensibilidade (`python -m src.sensibilidade`)

Cada cenário muda uma coisa só e é comparado com o score padrão de cada modo: Spearman entre os rankings (com posição média nos empates), quantos do top 20 padrão continuam e a posição do 1º colocado padrão. A linha "padrão" do script dá Spearman 1 e o top 20 inteiro: a fórmula do script reproduz a do `03_score.sql`.

| Cenário | Expandir: Spearman / top 20 / pos. do 1º | Converter: Spearman / top 20 / pos. do 1º |
|---|---|---|
| Pesos iguais | 0,971 / 16 de 20 / 1º | já é o padrão |
| Peso 2x: demanda | 0,945 / 17 de 20 / 1º | 0,948 / 15 de 21 / 1º |
| Peso 2x: saturação | 0,827 / 11 de 20 / 1º | 0,916 / 14 de 21 / 1º |
| Peso 2x: renda | 0,855 / 14 de 20 / 1º | 0,909 / 12 de 21 / 8º |
| Peso 2x: concorrência | 0,966 / 16 de 20 / 1º | 0,962 / 17 de 21 / 2º |
| Peso 2x: conversão | – | 0,928 / 15 de 21 / 4º |
| Sem: demanda | 0,774 / 4 de 20 / 5º | 0,876 / 13 de 21 / 3º |
| Sem: saturação | 0,757 / 2 de 20 / 31º | 0,883 / 9 de 21 / 22º |
| Sem: renda | 0,730 / 1 de 20 / 42º | 0,889 / 11 de 21 / 6º |
| Sem: concorrência | 0,930 / 11 de 20 / 1º | 0,877 / 14 de 21 / 3º |
| Sem: conversão | – | 0,868 / 11 de 21 / 5º |
| Renda mediana em vez de média | 0,990 / 14 de 20 / 1º | 0,983 / 15 de 21 / 2º |
| Pesos CRITIC | 0,983 / 18 de 20 / 1º | 0,986 / 17 de 21 / 2º |

(O top 20 do Converter tem 21 municípios por causa de um empate no score.)

**Conclusões:**

1. **A ordem geral aguenta mudanças de peso:** com um peso dobrado, o Spearman fica entre 0,83 e 0,97. Sem um pilar inteiro, cai para 0,73 a 0,93.
2. **O topo muda mais.** Com peso dobrado, saem de 3 a 9 dos 20 primeiros do Expandir, e o 1º continua em 1º. Sem demanda, saturação ou renda, ficam só 1 a 4: quem chega ao topo é bom em todos os pilares ao mesmo tempo.
3. **Renda média ou mediana:** a ordem geral quase não muda, mas 6 dos 20 primeiros do Expandir trocam. Saem Bonito, Camapuã, Santa Helena de Goiás, Piraí, Hidrolândia e Paraíso do Tocantins, que ficariam entre o 23º e o 48º lugar.
4. **Spearman alto, sozinho, não prova que os pesos estão certos.** Renda e saturação puxam em sentidos opostos, e parte da estabilidade vem daí (seção 15).
5. **O top 20 deve ser lido como lista de candidatos fortes, não como ordem exata.** Por isso o app tem pesos ajustáveis.

---

## 13. App e malha municipal

Como estão hoje. O diário das mudanças do app, de 28/11 a 19/12/2026, está na seção 16.

### Malha municipal (`src/malha.py` → `data/gold/malha_municipios.geojson`)

| Decisão | Motivo |
|---|---|
| **Malha do Ipea via geobr, ano 2025, `simplified=True`** | A mais recente disponível; é a única com Boa Esperança do Norte (5101837, criado em 2025). O geobr exige o ano; os anos vão até 2025. |
| **Guardar só o código, como texto de 7 dígitos** | O `code_muni` vem como `float64` (`1100015.0`): convertido por inteiro (`Int64` → `str`), os 5.571 códigos são únicos e **batem 100% com o `cod_ibge` do Parquet, nos dois sentidos** (perfil do `data-profiler`). Nome e UF vêm do Parquet: 30 nomes diferem entre as bases (29 só em maiúscula/minúscula, como `d'Oeste`; 1 de grafia: "Graccho Cardoso" na malha, "Gracho Cardoso" no IBGE 2026) e 505 linhas têm nome repetido entre UFs. |
| **EPSG:4326 + `simplify(0.005, preserve_topology=True)` + coordenadas com 5 casas** | O GeoJSON cru teria 51,1 MB. Medido: 0,005 → 12,6 MB (4 municípios mudam mais de 10% de área); com 5 casas decimais → **8,2 MB**; com 4 casas, 7,6 MB (ganho pequeno, mantidas as 5, ~1 m de precisão); 0,01 → ~4,5 MB, mas deforma 45 municípios em mais de 10% (Santa Cruz de Minas perde 49% da área). Nenhuma geometria nula, vazia ou inválida, nem depois do arredondamento. |

**Limite conhecido:** a simplificação trata cada município sozinho, sem olhar os vizinhos, e abre pequenas frestas e sobreposições nas divisas (~11,5 mil km² somados com 0,005, segundo o `data-profiler`). Invisível no mapa do Brasil; notável no zoom de uma UF. Corrigir exigiria uma biblioteca de topologia (dependência nova): fica para depois do MVP.

**Checagem:** o GeoJSON tem exatamente os municípios da tabela `score`, com o código gravado como texto. O código é lido como `JSON`, e não como `VARCHAR`, para a checagem ver o tipo gravado no arquivo. Testada com uma cópia quebrada de propósito (código numérico e um município apagado): falha e aponta os dois.

### App (`app/streamlit_app.py`)

Lê só `data/gold/` (Parquet, GeoJSON e JSON do CRITIC), com `@st.cache_data`: o Streamlit roda o script inteiro a cada interação, e o cache evita reler os arquivos. A data de modificação do arquivo entra na chave do cache: arquivo novo, leitura nova.

| Parte | O que faz e por quê |
|---|---|
| **Barra lateral** | Modo, UF, conjunto de pesos, peso de cada pilar e intervalo do ranking (padrão: 1º a 30º). Quatro conjuntos: **Recomendados (padrão)**, **Iguais**, **Definidos pelos dados (CRITIC)** e **Personalizados**. Os pesos vão de 0 a 5 com passo de 0,01; os recomendados do Expandir são 1,00 / 1,20 / 1,20 / 0,60, o mesmo que 25% / 30% / 30% / 15%. |
| **Score recalculado** | A mesma fórmula do `03_score.sql`, com os percentis do Parquet; com os pesos recomendados, reproduz o score do arquivo. O filtro de UF só escolhe quem aparece: score e posição continuam nacionais dentro do modo. |
| **Localizar município** | Lista os **5.571 municípios**, de qualquer modo. Município de outro modo ou de outra UF mostra o motivo e um botão que leva até ele; fora do ranking por sub-declaração, explica por quê; Boa Esperança do Norte mostra por que não tem score. Clicar no ranking ou no mapa faz o mesmo que buscar. |
| **Ranking** | Municípios do modo que têm score, com a nota em barra e os alertas em texto. |
| **Mapa** | Ao lado do ranking, só com os municípios que têm score. Quatro faixas fixas de cor. O município localizado ganha borda branca e zoom. |
| **Ficha** | Oito indicadores, os pontos de cada pilar (que acompanham os pesos escolhidos e somam o score), os alertas e um resumo por regras. No Expandir com queda forte, uma linha avisa que a nota usa a densidade de 12 meses antes. No alerta de provedor sumido, a ficha diz qual provedor é e quantos acessos tinha. |

**Faixas do mapa hoje** (0–35 fraco, 35–60 regular, 60–80 bom, 80–100 ótimo): no Expandir, 530 / 3.433 / 1.019 / 16 municípios; no Converter, 51 / 302 / 101 / 2. O score é uma média de percentis, e por isso a maioria fica no meio.

**Alerta de mercado já com fibra** (só no Expandir): 737 municípios, todos no ranking, nenhum no top 100. O mais bem colocado é Francisco Beltrão/PR (145º), e 113 têm score "bom" ou "ótimo". Exemplo que originou o alerta: São Lourenço do Oeste/SC, 486º, score 65,6, com 95,1% de fibra e 88 contratos de pessoa física por 100 domicílios. O porquê dos cortes está na seção 16.

**Densidade na ficha:** a de hoje, por 100 habitantes, com a leitura por casa embaixo ("≈ 2 em cada 10 casas"), que conta só contratos de pessoa física. Trocar habitantes por domicílios quase não mudaria a ordem (Spearman de 0,986 no Expandir).

### O score é compensatório

O score soma os pilares: um ponto forte compensa um ponto fraco, e o modelo não trata combinações. Exemplo que o José achou testando o app: Abadia dos Dourados/MG (2.433º, score 50,6) tem percentil 0,17 em saturação (densidade 31,3; 5,2 de 30 pontos) e 0,86 em concorrência (HHI 2.744; 12,9 de 15 pontos). É uma oportunidade de **tomar mercado de provedores pequenos**, não de conectar casas novas, e a soma junta os dois tipos num número; a ficha mostra a diferença.

Medido nos 5.454 municípios com score: saturação × concorrência têm correlação de −0,06 (Expandir) e 0,19 (Converter), e discordam muito (percentis a mais de 0,5 de distância) em 26,4% e 21,7% dos municípios, perto dos 25% esperados se fossem independentes. **Não se anulam de forma sistemática.** O par que se anula de verdade é saturação × renda (−0,60 nos dois modos; discordam muito em 42% e 44%), já registrado na seção 1 como tensão real.

Alternativa não adotada: média geométrica, que penaliza o desequilíbrio. Pode virar um cenário do `src/sensibilidade.py` no futuro.

---

## 14. Pesos definidos pelos dados (CRITIC)

Opção do app com pesos tirados da estrutura dos próprios dados (pedido do José, 28/11/2026). **Não é o padrão:** o padrão são os pesos recomendados (seção 15). Implementado em `src/pesos.py` → `data/gold/pesos_critic.json`. O CRITIC também não é referência do que é certo: embute escolhas técnicas, mede estrutura e não importância para o negócio, e mudaria a cada atualização dos dados.

### Natureza de cada indicador (Expandir / Converter)

| Indicador | Escala | Assimetria | Máx ÷ mediana | Tratamento para os pesos |
|---|---|---|---|---|
| Domicílios urbanos | 81 a 4,3 milhões | 16,0 / 12,0 | 164× / 113× | log (assimetria 0,34 / 0,75) |
| Densidade | 0,07 a 93 | 0,83 / 0,49 | 5× / 2× | nenhuma (o log piora: −0,96 / −0,88) |
| Renda per capita média | R$ 289 a 4.300 | 0,84 / 1,36 | 3× / 2,5× | log (0,05 / 0,24) |
| HHI | 595 a 10.000 | 0,75 / 1,17 | 2,3× / 2,9× | nenhuma |
| Participação da Vivo | só Converter, 0,7% a 55% | – / 1,14 | – / 4,4× | nenhuma (no Expandir, 70% são zero) |

Depois do tratamento: corte nos percentis 1 e 99 e reescala para 0–1 no sentido "1 = melhor". O score continua usando os percentis; o tratamento serve só para o cálculo dos pesos, porque o CRITIC precisa da dispersão real dos valores (um percentil tem sempre a mesma dispersão).

### Por que não um modelo treinado (testado)

Teste de 28/11/2026; não depende dos pesos do score. Alvo = o que aconteceu de 2025 para 2026; entrada = os pilares de 2025 (densidade, HHI e participação da Vivo de jul–set/2025, mais Censo), para evitar vazamento; sem os municípios com alerta de queda ou sub-declaração; alvo cortado nos percentis 1 e 99; regressão linear sobre os percentis; R² por validação cruzada em 5 partes.

| Modo | Alvo (por 100 domicílios) | R² | Leitura |
|---|---|---|---|
| Expandir | novos acessos | 0,020 | os pilares não preveem o crescimento |
| Expandir | novos acessos de fibra | 0,004 | idem |
| Converter | novos acessos | −0,014 | idem |
| Converter | novos acessos de fibra da Vivo | 0,305 | há sinal, mas com o sentido invertido |

No único alvo com sinal, a Vivo cresceu onde já era forte (correlação de −0,52 com o espaço de conversão; −0,22 com a saturação). Pesos aprendidos dele puniriam o espaço de conversão, o oposto da pergunta do modo Converter: o alvo mede a estratégia passada da Vivo, não a oportunidade. **Conclusão: com dados públicos, não há alvo que justifique pesos aprendidos.** O lugar de um modelo treinado continua sendo a V2 (penetração esperada). Ressalva: boa parte do 0,305 vem da diferença entre São Paulo e o resto do país (seção 15).

### CRITIC e a alternativa rejeitada

CRITIC: peso = desvio-padrão do indicador normalizado × soma de (1 − correlação com os outros), reescalado para somar 1. Pesa mais quem varia mais e repete menos os outros. Correlação forte só entre densidade e renda (−0,58 / −0,55), por isso as duas ganham peso.

| Pilar | Padrão Expandir | CRITIC Expandir | Entropia Expandir | Padrão Converter | CRITIC Converter | Entropia Converter |
|---|---|---|---|---|---|---|
| Demanda | 25% | 20,6% | 27,7% | 20% | 18,1% | 33,2% |
| Saturação | 30% | 28,4% | 16,4% | 20% | 19,2% | 13,1% |
| Renda | 30% | 29,0% | 34,0% | 20% | 21,1% | 24,7% |
| Concorrência | 15% | 21,9% | 21,9% | 20% | 17,0% | 12,4% |
| Espaço de conversão | – | – | – | 20% | 24,6% | 16,5% |

Comparado com o padrão de hoje (`src/sensibilidade.py`), o CRITIC dá Spearman de 0,983 no Expandir (18 dos 20 primeiros continuam, e o 1º também) e 0,986 no Converter (17 de 21; Tubarão passa Anápolis). A Entropia (peso pela desigualdade da distribuição) foi rejeitada: é muito sensível à transformação e muda mais o ranking (Spearman de 0,924 e 0,900; ficam 12 de 20 e 13 de 21; novo 1º do Converter: Goiânia). Os pesos da Entropia são os calculados em 28/11/2026.

**Com que municípios o CRITIC é calculado.** O `src/pesos.py` usa todos os municípios de cada modo, inclusive os 116 fora do ranking, e a `densidade` de hoje, não a `densidade_score`. Só com os municípios do ranking e com a `densidade_score`, os pesos do Expandir seriam 20,6% / 28,1% / 29,2% / 22,1%, no lugar de 20,6% / 28,4% / 29,0% / 21,9%: Spearman de 0,9999 entre os dois rankings e 19 dos 20 primeiros em comum. O Converter não mudaria. Como mudaria uma opção do app, fica como decisão em aberto (seção 11).

No app, os pesos CRITIC entram multiplicados pelo número de pilares (escala em que a média dos pesos é 1,00: no Expandir, 0,83 / 1,14 / 1,16 / 0,88) e arredondados para o passo de 0,01 dos controles; o peso efetivo pode diferir do JSON em até ~0,1 ponto percentual. Checagem: o JSON tem os pilares de cada modo, pesos > 0 e soma 1.

---

## 15. Pesos do Expandir e dado suspeito (29/12/2026)

Resultado da auditoria do score. Vale só para o **Expandir**; o Converter não mudou em nada (percentis, score e posições idênticos). Os resultados com estes pesos estão na seção 12; os de antes, na seção 16.

### O que mudou

| Regra | Antes | Agora |
|---|---|---|
| Pesos do Expandir | 25% em cada pilar | demanda 25%, saturação 30%, renda 30%, concorrência 15% |
| Possível sub-declaração | menos de 1 acesso por 100 hab.; só alerta (91 municípios) | também menos de 10% da mediana da densidade do estado; fora do ranking (116 municípios) |
| Queda de mais de 30% em 12 meses | só alerta | alerta, e o score usa a maior densidade entre hoje e 12 meses antes, as duas com a população de 2026 (`densidade_score`) |
| Converter | 20% em cada pilar | igual |

### Por que esses pesos

Peso igual não é influência igual. Influência = peso × covariância do pilar com o score ÷ variância do score (soma 100%):

| Pilar | Pesos iguais | 25/30/30/15 |
|---|---|---|
| Demanda | 37% | 40% |
| Saturação | 8% | 16% |
| Renda | 15% | 24% |
| Concorrência | 40% | 21% |

As duas colunas usam a base de 30/11/2026. Na de novembro, com o mesmo tratamento, seriam 37% / 7% / 16% / 40% e 40% / 15% / 24% / 21%.

Renda e saturação se anulam em parte (correlação de −0,60 entre os percentis). A concorrência anda junto com a demanda e com a renda, e por isso pesava mais do que o seu 25%.
Os pesos continuam sendo uma escolha apoiada em testes. Não há dado público que diga onde entrar deu certo (seção 14).

### Como os valores foram escolhidos

**Regra.** Começa em 25% por pilar e tira peso da concorrência de 2 em 2 pontos, metade para a saturação e metade para a renda, até a menor influência entre os pilares ficar a maior possível. Resultado (mediana dos lotes de cerca de 730 municípios):

| Onde | Peso da concorrência |
|---|---|
| Brasil inteiro | 13% |
| 7 lotes por tamanho da cidade | 15% |
| 7 lotes por localização (código IBGE) | 17% |
| 798 lotes sorteados | 13% |

O 15% é o meio entre 13% e 17%: arredondamento, não medida. (Na escolha, com a base de novembro e sem o tratamento do dado suspeito, os lotes por tamanho davam 17%.)

**Conferência com entradas reais.** 2.759 entradas de provedores (sem a Vivo) em municípios do Expandir, de 2022 a 2025. Entrada = provedor sem acessos no município num ano e com 20 ou mais acessos de fibra de pessoa física no ano seguinte (até metade dos domicílios urbanos), que já declarava em outro lugar do país e que não parece compra de outro provedor. A nota usa os pilares do ano anterior à entrada; o resultado é o número de acessos de fibra um ano depois dela. A correlação é com a posição do resultado, dentro de cada ano.

| Pesos (dem./sat./renda/conc.) | Influência | Clientes | Por 100 domicílios | Top 20 em comum |
|---|---|---|---|---|
| **25/30/30/15 (adotado)** | 40/16/24/21 | 0,192 | −0,203 | 20 |
| 25/25/25/25 | 37/8/15/40 | 0,175 | −0,235 | 16 |
| 25/29/29/17 | 39/14/22/25 | 0,189 | −0,211 | 19 |
| 25/31/31/13 | 40/18/26/17 | 0,195 | −0,194 | 18 |
| 25/27,5/27,5/20 | 39/12/19/31 | 0,184 | −0,221 | 18 |
| 25/32,5/32,5/10 | 39/21/28/12 | 0,199 | −0,180 | 15 |
| 20/32,5/32,5/15 | 28/22/30/21 | 0,174 | −0,159 | 17 |
| 35/25/25/15 | 61/7/14/18 | 0,216 | −0,270 | 18 |
| 25/35/25/15 | 38/34/8/20 | 0,196 | −0,182 | 16 |
| 25/25/35/15 | 37/1/41/20 | 0,181 | −0,215 | 16 |
| 19/33/31/17 (influência igual) | 26/25/24/25 | 0,168 | −0,155 | 16 |

A influência e o top 20 usam o gold atual; as correlações usam o painel de 2021 a 2026 da auditoria, que já foi montado com a base de 30/11/2026, sem o tratamento do dado suspeito. A última linha está arredondada; com os pesos exatos (19,3/33,1/30,6/17,0), a correlação é 0,170. Foi a primeira proposta, descartada por acompanhar os clientes pior que os pesos iguais.

Ganho do adotado sobre 25% em cada pilar: 0,017 (intervalo de 95%, sorteando estados: 0,008 a 0,027). Aparece nos 7 lotes por tamanho, nos 7 por localização e em 777 dos 798 sorteados (97%). O total de clientes, sozinho, pediria mais demanda e menos concorrência; por 100 domicílios, pediria o contrário na demanda. O 25% da demanda é o meio-termo.

### Por que não no Converter

A mesma regra deu 20/24/24/12/20. O pilar mais fraco iria de 9% para 15% da influência, mas a correlação com os novos clientes de fibra da Vivo em 12 meses quase não muda: 0,149 para 0,154 (diferença de 0,006, intervalo de −0,010 a 0,024, que inclui zero). Em lotes sorteados, o ganho aparece em 69%. São só 456 municípios. Fica 20% por pilar.

### Por que a mediana do estado

O corte de 1 acesso por 100 habitantes deixa passar município com 2 acessos por 100 num estado em que o normal é 22. A mediana é a dos municípios do Expandir de cada estado, no `03_score.sql`. A regra ideal compara com a densidade esperada para a renda e o tamanho de cada lugar, e isso depende do modelo da V2. Limite conhecido: municípios como Alto Taquari/MT (2,1 acessos por 100, 43º) e Chapadão do Céu/GO (2,0, 45º) ficam no ranking, porque estão pouco acima do corte do estado.

### Efeito (comparação com os pesos iguais, sem o tratamento)

Medido com a base de novembro, para isolar o efeito da regra. As contagens de hoje estão na seção 12.

- Expandir com score: 4.984 municípios (eram 5.114).
- 16 dos 20 primeiros continuam no top 20. Saem São Luís de Montes Belos (1º para 88º), Corumbá (7º para 70º), São Gonçalo (20º para 29º) e Paraíso do Tocantins (17º para 21º).
- Dos 253 municípios do Expandir com queda forte, 204 continuam no ranking, com a densidade de antes da queda; os outros 49 já saem por sub-declaração.
- No top 100, 5 municípios têm alerta de queda.

### Alerta de provedor que sumiu (só no Expandir)

O alerta de queda olha o total do município. Uma provedora pode sumir e o total cair menos de 30%, porque as outras cresceram: a densidade fica baixa demais, e nada avisa. É o caso de Pitanga/PR.

**A regra** (tabela `provedores_sumidos` no `02_indicadores.sql`, cortes na CTE `regras` do `03_score.sql`):

| Parte da regra | Valor | Por quê |
|---|---|---|
| Quando sumiu | nenhum acesso em ago nem em set/2026 | um mês só é atraso de envio comum. Com os dois em zero, a mediana de jul a set dá zero e a provedora sai da densidade |
| Tamanho antes | mediana de out/2025 a jun/2026, com mês não enviado = 0 | são os 9 meses entre as duas janelas. Um mês de pico não conta, e quem declarou menos de 5 meses fica de fora |
| Grande | 20% ou mais dos acessos, contando os dela | nos marcados, a volta da provedora faria o município perder 412 posições (mediana). Na faixa de 15% a 20%, seriam 261 |
| Não foi venda | nenhum outro CNPJ ganhou 80% ou mais do volume dela na saída | nenhum caso fica entre 80% e 90%: dali para cima, alguém absorveu quase tudo |
| Sem repetir | fora de quem tem alerta de queda ou está fora do ranking | os dois já avisam que a densidade está baixa demais, e a nota já trata disso |

**Como a venda é separada.** Para cada outro CNPJ do município, o salto é a diferença entre os 2 meses até a saída (o menor) e os 2 seguintes (o maior), limitada ao que ele tem na mediana de hoje. O limite importa: se os clientes foram para um CNPJ que ainda não entra na conta, a densidade continua baixa, e o alerta fica. Exemplo: em Cambira/PR, a Ligga trocou de CNPJ em maio (531 acessos saíram e 534 entraram).

**Resultado:** 124 municípios perderam uma provedora grande assim. Em 50 há sinal de venda ou troca de CNPJ, e **74 ficam com o alerta**: 3 no top 20 (Pitanga 3º, Aquidauana 9º e Camapuã 18º) e 4 no top 100 (mais Iranduba/AM, 98º). Se a provedora ainda atende, cada um iria para 24º, 12º, 50º e 210º.

| Se o corte fosse outro | Marcados | No top 100 |
|---|---|---|
| Grande = 15% / 25% / 30% | 109 / 50 / 35 | 7 / 4 / 3 |
| Venda = 50% / 70% / 90% | 67 / 72 / 74 | 4 / 4 / 4 |

**Limites:**

- Os dados não dizem se a provedora fechou, parou de declarar ou vendeu os clientes para mais de uma empresa. Em 33 dos 74 o total do município até cresceu em 12 meses. Por isso o alerta só marca.
- O corte de 20% deixa Bonito/MS (8º) de fora por pouco: a M2 Fibra Ótica tinha 19,97%. Com ela, Bonito iria para 12º.
- O salto pode ser coincidência: outra provedora que chegou no mesmo mês, com volume parecido, tira o alerta.
- No Converter, a mesma regra marcaria 2 municípios, Formosa/GO (299º) e Três Pontas/MG (377º). Ficou só no Expandir.

O score, as posições e os percentis são idênticos aos de antes do alerta nos 5.571 municípios.

### Duas correções de leitura

- **R² de 0,31 da fibra da Vivo (seção 14).** Vem em boa parte da diferença entre São Paulo e o resto do país. Com estados inteiros fora do treino, cai para cerca de 0,04.
- **Marco/CE (seção 1).** Na revisão da Anatel de 30/11/2026, julho aparece com 21.506 acessos e agosto com 21.519: agosto deixou de ser um pico isolado, e a mediana volta a 21.514. É o valor em uso hoje, e também é estranho: 16.018 contratos de pessoa física para 7.594 domicílios (seção 7).

Checagens novas (41ª e 42ª): a regra de sub-declaração e a `densidade_score`. As de percentil, score e posição passaram a aceitar município do Expandir fora do ranking.

---

## 16. Histórico

O que foi trocado, com a data e o motivo. Os textos abaixo da linha do tempo são os originais: os números, os nomes de botões e as posições valem para a data de cada um, **não para o projeto de hoje**.

### Linha do tempo

| Data | O que mudou | Motivo | Hoje |
|---|---|---|---|
| 28/11/2026 | Score com pesos iguais, alertas que só marcam | sem evidência de que um pilar importasse mais | seções 12 e 15 |
| 28/11/2026 | Pesos CRITIC como opção no app | pedido do José: uma alternativa vinda dos dados | seção 14 |
| 29/11/2026 | App no ar e tema escuro fixo | publicar o MVP | seção 13 |
| 19/12/2026 | Visual de painel, clique no ranking e no mapa, alerta de mercado com fibra, leitura por casa | uso do app pelo José | seção 13 |
| 29/12/2026 | Pesos do Expandir em 25/30/30/15, sub-declaração fora do ranking, `densidade_score` | auditoria: a concorrência decidia 40% da nota e a saturação, 7%; o 1º colocado vinha de uma queda suspeita | seção 15 |
| 29/12/2026 | Base da Anatel de novembro trocada pela de 30/11/2026 | o arquivo antigo saiu do ar, e o novo traz envios atrasados | seções 2, 7 e 12 |
| 29/12/2026 | Alerta de provedor grande que sumiu dos dados | Pitanga/PR em 3º sem aviso nenhum | seção 15 |
| 29/12/2026 | Estas notas reorganizadas: estado atual primeiro, histórico aqui | os resultados antigos apareciam como se fossem os de hoje | – |

### Status e próximos passos (até 28/11/2026)

**Status (28/11/2026):** Etapas 2 a 6 concluídas. Etapa 6: score pronto (`sql/03_score.sql`, `data/gold/municipios.parquet`), com os acessos como **mediana de 3 meses** (seção 1); resultados, explicação dos 1º colocados e análise de sensibilidade na seção 12. Etapa 7: app pronto (`app/streamlit_app.py`) e malha municipal em `data/gold/malha_municipios.geojson` (seção 13). Etapa 8 em andamento: README escrito; pesos definidos pelos dados (CRITIC) como opção no app (seção 14). `src/checks.py` com 39 checagens passando.

1. Etapa 8: prints do app no README, deploy no Streamlit Community Cloud, link no README, marcar no PLANO e commit.
2. Etapa 8 (registro): README (em português, com resumo em inglês: decisão do José em 28/11/2026) e deploy no Streamlit Community Cloud. O README deve explicar as limitações registradas aqui: densidade por habitante ≠ densidade oficial da Anatel, acesso ≠ cobertura, mediana de 3 meses e seus limites, alertas, score compensatório, frestas da malha simplificada.

### Decisões do score que mudaram (de 28/11 a 29/12/2026)

Trocadas em 29/12/2026, com o porquê na seção 15. A da renda média continua valendo; mudou só a leitura do resultado (seção 12):

- **Renda média no score** (decisão da Etapa 4), com uma proteção: na análise de sensibilidade, comparar o ranking com a média e com a mediana (Spearman e top 20). Se mudar muito, trocar para a mediana.
- **Sub-declaração (alertas 9 e 11): marcar, não excluir.** Com a mediana, 91 municípios têm densidade < 1 (em agosto puro eram 95; 547 abaixo de 5); mediana de 11,8 no Nordeste contra 23,2 no resto do país. Parte é real (renda, rede), parte deve ser provedor que não declara à Anatel, e os dados não separam as duas. Esses municípios sobem no Expandir pelo motivo errado. No MVP: alerta "possível sub-declaração" no app e na ficha, como o alerta de satélite, e medir quantos caem no top 20 depois do score. Usar domicílios urbanos na Demanda já ajuda, porque a maioria são cidades muito pequenas. Referência independente para a V2: tabela 9936 do Censo (domicílios com Internet).
- **Score = média dos percentis × 100**, pesos iguais (4 × 25% no Expandir; 5 × 20% no Converter, com o espaço de conversão = participação da Vivo menor é melhor). O app recalcula com outros pesos a partir dos percentis.
- **Três alertas, que marcam e não excluem** (cortes na CTE `regras` do `03_score.sql`): sub-declaração = densidade < 1; satélite urbano = satélite >= 20% dos acessos e rural < 30% dos domicílios (mediana de satélite: 2,8%; de rural: 28,6%); queda forte = crescimento em 12 meses < −30%. Os cortes são de bom senso, escolhidos pela distribuição, não de fonte oficial. O satélite alto em município urbano é **oportunidade** (demanda reprimida), não algo a evitar: no rural, o satélite é natural; no urbano, sugere falta de rede fixa.

### Alertas 9 e 11 da seção 7, texto original

9. **Municípios com acessos quase nulos em ago/2026:** Vargem Alegre/MG tem 4 acessos para 5.768 habitantes (densidade 0,07, a menor do Brasil; 1 prestadora só); Vargem Alegre e Livramento/PB não têm nenhum acesso de Pessoa Física. *Por que importa:* aparecem com toda a demanda em aberto (ex.: Vargem Alegre com 2.207 domicílios sem banda larga) e podem subir no score sem motivo real. **Etapa 5 (relatório do `checks.py`):** os meses vizinhos mostram valores baixos e **estáveis** (Vargem Alegre jul/ago/set = 6/4/5; Passagem/PB 5/5/5; Ouro Velho/PB 7/7/7): não é falha de um mês, é provável **sub-declaração** (provedores que não declaram à Anatel). No Brasil, 95 municípios têm densidade < 1 e 547 < 5. Consequência para o score: seção 1, questões para a Etapa 6. **Etapa 6:** a mediana não muda esses casos (valor baixo e estável não é ruído); com ela, 91 municípios ficam com densidade < 1 e recebem o `alerta_sub_declaracao`. Nenhum está no top 20 de nenhum modo; 3 estão no top 100 do Expandir.

11. **Queda a partir de agosto/2026:** 52 municípios têm agosto mais de 3× abaixo de julho, e setembro continua baixo (ex.: Pedro Régis/PB jul/ago/set = 296/4/4; Belém de Maria/PE 376/14/15; Anajatuba/MA 2.476/48/50). Não é um vale de um mês só: um provedor parou de enviar (ou saiu do mercado) a partir de agosto. *Por que importa:* derruba a densidade e o crescimento desses municípios; mesmo efeito de falso positivo do alerta 9. **Etapa 6:** os vales de UM mês (agosto baixo, setembro de volta: Tupi Paulista, Junqueirópolis) são tratados pela mediana. As quedas que duram a janela inteira passam, inclusive as de 2025 (São Luís de Montes Belos/GO: 9.185 → 1.489 em out/2025, e assim ficou). Para elas, o `alerta_queda_12m` (crescimento < −30%): 256 municípios; 4 nos top 20 (São Luís de Montes Belos, 1º do Expandir; Corumbá, 7º; Auriflama, 10º; Tubarão, 2º do Converter). Pode ser real ou envio: os dados não separam.

### Score com pesos iguais (28/11/2026)

Pesos trocados em 29/12/2026 (seção 15). A parte do Converter continua valendo, porque ele não mudou.

| Modo | Municípios | Score mín. / máx. | Sub-declaração | Satélite urbano | Queda > 30% |
|---|---|---|---|---|---|
| Converter | 456 | 13,9 / 80,4 | 0 | 0 | 3 |
| Expandir | 5.114 | 11,9 / 90,7 | 91 | 234 | 253 |
| Sem dados | 1 (Boa Esperança do Norte) | — | — | — | — |

**Top 10 Expandir:** São Luís de Montes Belos/GO (queda −73%), Chapadão do Sul/MS, Juína/MT, Sapezal/MT (satélite urbano), Água Boa/MT, Pitanga/PR, Corumbá/MS (queda −44%), Aparecida do Taboado/MS, Santa Fé do Sul/SP, Auriflama/SP (queda −38%). Perfil: cidades médias do agro (MT, MS, GO, interior de SP), com renda alta e densidade baixa.

**Top 10 Converter:** Anápolis/GO, Tubarão/SC (queda −39%), Chapecó/SC, Criciúma/SC, Jaboatão dos Guararapes/PE, Fortaleza/CE, Gravataí/RS, Recife/PE, Salvador/BA, Goiânia/GO. Perfil: cidades grandes e médias com fibra da Vivo e participação baixa (ex.: Fortaleza 8,0%, Anápolis 7,0%, Tubarão 4,5%).

**Alertas de risco no topo:** sub-declaração 0 no top 20 dos dois modos (3 no top 100 do Expandir); queda > 30%: 3 no top 20 do Expandir (18 no top 100) e 1 no top 20 do Converter.

**Municípios conferidos pelo José:** São Paulo (Converter, 245º de 456, score 48,5: maior mercado e renda alta, mas a Vivo já tem 44,8%), Itajubá (Converter, 354º, score 40,5: Vivo com 7,8%, mas densidade alta e mercado dominado pela G6) e Maria da Fé (Expandir, 2.100º de 5.114, score 53,3).

**O score de um modo não é comparável com o do outro:** cada um diz quão boa é a oportunidade entre as do mesmo tipo.

#### Por que o 1º colocado está lá (`python -m src.sensibilidade`)

Com pesos iguais, cada pilar vale 25 pontos no Expandir (100 ÷ 4) e 20 no Converter (100 ÷ 5); os pontos de um pilar = percentil × esse valor.

**Expandir: São Luís de Montes Belos/GO (score 90,7)**

| Indicador | Valor | Mediana do Expandir | Percentil | Pontos |
|---|---|---|---|---|
| Domicílios urbanos | 11.926 | 2.184 | 0,93 | 23,3 de 25 |
| Densidade | 7,1 | 17,4 | 0,83 | 20,8 de 25 |
| Renda média | R$ 1.874 | R$ 1.119 | 0,93 | 23,3 de 25 |
| HHI | 2.351 | 4.308 | 0,93 | 23,2 de 25 |

É bom em todos os pilares ao mesmo tempo (nenhum abaixo de 0,83). **Mas tem o alerta de queda (−73%)**: a densidade baixa pode ser um provedor que parou de declarar desde out/2025. Leitura completa: "lidera em todos os pilares, mas um deles precisa ser conferido antes de agir".

**Converter: Anápolis/GO (score 80,4)**

| Indicador | Valor | Mediana do Converter | Percentil | Pontos |
|---|---|---|---|---|
| Domicílios urbanos | 139.993 | 38.084 | 0,88 | 17,7 de 20 |
| Densidade | 17,2 | 34,1 | 0,95 | 19,1 de 20 |
| Renda média | R$ 1.723 | R$ 1.734 | 0,49 | 9,8 de 20 |
| HHI | 1.340 | 2.336 | 0,93 | 18,7 de 20 |
| Participação da Vivo | 7,0% | 12,3% | 0,76 | 15,2 de 20 |

Cidade grande com fibra da Vivo, metade da densidade típica do Converter, mercado pulverizado e Vivo com só 7%: o perfil de conversão. A renda é mediana (o único pilar fraco), compensada pelos outros quatro. Sem alertas.

#### Análise de sensibilidade (`python -m src.sensibilidade`)

Cada cenário muda uma coisa só e é comparado com o score padrão (pesos iguais): Spearman entre os rankings (com posição média nos empates), quantos do top 20 padrão continuam e a posição do 1º colocado padrão. A linha "padrão" do script dá Spearman 1 e o top 20 inteiro: a fórmula do script reproduz a do `03_score.sql`.

| Cenário | Expandir: Spearman / top 20 / pos. do 1º | Converter: Spearman / top 20 / pos. do 1º |
|---|---|---|
| Peso 2x: demanda | 0,95 / 16 de 20 / 1º | 0,948 / 15 de 22 / 1º |
| Peso 2x: saturação | 0,88 / 11 de 20 / 1º | 0,915 / 15 de 22 / 1º |
| Peso 2x: renda | 0,899 / 14 de 20 / 1º | 0,909 / 13 de 22 / 8º |
| Peso 2x: concorrência | 0,961 / 18 de 20 / 1º | 0,962 / 18 de 22 / 2º |
| Peso 2x: conversão | — | 0,927 / 16 de 22 / 4º |
| Sem: demanda | 0,829 / 3 de 20 / 6º | 0,875 / 14 de 22 / 3º |
| Sem: saturação | 0,858 / 3 de 20 / 31º | 0,883 / 10 de 22 / 22º |
| Sem: renda | 0,845 / 2 de 20 / 10º | 0,888 / 11 de 22 / 6º |
| Sem: concorrência | 0,833 / 10 de 20 / 1º | 0,876 / 13 de 22 / 3º |
| Sem: conversão | — | 0,868 / 11 de 22 / 5º |
| Renda mediana em vez de média | 0,994 / 14 de 20 / 2º | 0,983 / 15 de 22 / 2º |

(O top 20 do Converter tem 22 municípios por causa de empates no score.)

**Conclusões:**

1. **A ordem geral é robusta:** Spearman entre 0,83 e 0,99 em todos os cenários.
2. **Dobrar um peso mexe pouco; tirar um pilar renova o topo.** Com peso dobrado, o 1º do Expandir continua em 1º em todos os cenários. Sem um pilar, só 2 ou 3 do top 20 do Expandir continuam: o top 20 é a ponta de 5.114 municípios (0,4%), e quem chega lá é bom em todos os pilares ao mesmo tempo.
3. **Renda média ou mediana quase não importa** (0,994 e 0,983): a escolha da Etapa 4 fica justificada com dados.
4. **O top 20 deve ser lido como lista de candidatos fortes, não como ordem exata**: ele depende de quais pilares a pessoa considera importantes. Por isso o app terá pesos ajustáveis.

#### Por que pesos iguais, e não um modelo

Pesos iguais são uma escolha consciente: sem evidência de que um pilar importa mais, qualquer outro número seria uma suposição mais difícil de defender. Treinar um modelo para achar "o peso ideal" exigiria um gabarito do que é uma boa oportunidade (ex.: adesão da Vivo depois de lançar fibra em cada município), que é dado interno da Vivo. O crescimento dos acessos não serve de gabarito (é ruidoso, como mostram os alertas 2 e 11, e "cresceu" não é "boa oportunidade"); métodos sem gabarito, como PCA, dão peso pela variância, não pelo valor de negócio. Peso é decisão de estratégia: o app deixa o usuário escolher, e a análise acima mostra as consequências. O modelo entra na V2 (CLAUDE.md), no lugar certo: penetração esperada a partir de renda, domicílios, % rural e região, com gabarito público (a densidade real dos outros municípios), e espaço para crescer = previsto − real.

### Diário do app (28/11 a 19/12/2026)

As decisões de visual, clique, cache, mensagem de erro e alerta de fibra continuam valendo. Mudaram em 29/12/2026: os conjuntos de pesos, o botão "Restaurar pesos iguais" (que não existe mais), quem aparece no ranking e no mapa, e por isso as posições, os scores e as contagens por faixa.

#### App (`app/streamlit_app.py`)

Lê só `data/gold/` (Parquet e GeoJSON), com `@st.cache_data`: o Streamlit roda o script inteiro a cada interação, e o cache evita reler os arquivos. Testado sem navegador com o `AppTest` do Streamlit e conferido pelo José no navegador.

| Parte | O que faz e por quê |
|---|---|
| **Barra lateral** | Modo, UF, peso de cada pilar e tamanho do ranking. Os pesos vão de 0 a 5 com passo de 0,01, por um controle deslizante e uma caixa de digitar sincronizados (`session_state` + `on_change`); botão "Restaurar pesos iguais" (= score oficial). |
| **Score recalculado** | A mesma fórmula do `03_score.sql`, com os percentis do Parquet; com pesos iguais, reproduz o score oficial (top 5 conferido). O filtro de UF só escolhe quem aparece: score e posição continuam nacionais dentro do modo. |
| **Localizar município** | Lista os **5.571 municípios**, de qualquer modo. Antes listava só o modo atual, e Brasília e Uberlândia não apareciam no Expandir: 263 das 338 cidades com 100 mil habitantes ou mais estão no Converter. Município de outro modo ou de outra UF mostra o motivo e um botão que leva até ele; Boa Esperança do Norte mostra por que não tem score. |
| **Ranking** | Top N do modo, com o score em barra e os alertas em texto. |
| **Mapa** | Abaixo do ranking (pedido do José). Só os municípios do modo e da UF, escala de cor fixa (0 a 100), `choropleth_map` (WebGL). O município localizado ganha borda vermelha e zoom. Tamanho enviado ao navegador: 6,8 MB no Expandir do Brasil inteiro, 0,8 MB no Converter, 0,1 MB numa UF; o José achou a velocidade boa. |
| **Ficha** | Oito indicadores, a decomposição do score pilar por pilar (valor, mediana do modo, percentil e pontos, que acompanham os pesos escolhidos e somam o score) e os alertas com uma explicação cada. |

**Modo escuro:** é o tema **fixo** do app (`[theme] base = "dark"` em `.streamlit/config.toml`), para todo visitante ver o app como nos prints do README. Testado na 1.67 com o sistema em modo claro: o app abre escuro, mas o Streamlit tira do menu ⋮ os botões System / Light / Dark sempre que um tema é definido no arquivo. Não existe a opção "padrão escuro com troca livre" (as seções `[theme.light]` e `[theme.dark]` só mudam as cores de cada tema). O José preferiu o escuro fixo a seguir o sistema. *(Até 19/12/2026, o fundo do mapa ficou claro de propósito: a escala YlGnBu terminava em azul-marinho, que sumiria num fundo escuro. Com a escala em faixas de roxo, o mapa passou para o fundo escuro; ver "Visual no estilo de painel", abaixo.)*

#### O score é compensatório

O score soma os pilares: um ponto forte compensa um ponto fraco, e o modelo não trata combinações. Exemplo que o José achou testando o app: Abadia dos Dourados/MG tem saturação 0,16 (densidade 31,3) e concorrência 0,86 (HHI 2.744). É uma oportunidade de **tomar mercado de provedores pequenos**, não de conectar casas novas, e a soma junta os dois tipos num número; a ficha mostra a diferença.

Medido nos 5.570 municípios com score: saturação × concorrência têm correlação de −0,05 (Expandir) e 0,18 (Converter), e discordam muito (percentis a mais de 0,5 de distância) em 26,5% e 21,3% dos municípios, perto dos ~25% esperados se fossem independentes. **Não se anulam de forma sistemática.** O par que se anula de verdade é saturação × renda (−0,59 / −0,60; discordam muito em ~42%), já registrado na seção 1 como tensão real.

Alternativa não adotada: média geométrica, que penaliza o desequilíbrio. Pode virar um cenário do `src/sensibilidade.py` no futuro.

#### Melhorias no app depois da Etapa 7 (pedidas pelo José ao usar o app)

- **Explicações:** ícone "?" no modo, nos pesos, nas colunas do ranking, no título do mapa e na "Fibra" da ficha; alertas com o mesmo nome e ícone em todo lugar (⚠️ / 🛰️) e uma legenda "O que significam os alertas?".
- **Layout:** ranking e mapa lado a lado, com a mesma altura; colunas Posição e UF estreitas; zoom do mapa recalculado para o quadro (largura em px e altura na projeção de Mercator); título "Mapa de oportunidades" (é um mapa coroplético, não um heatmap; renomeado para "Score Map" a pedido do José em 19/12/2026).
- **Intervalo do ranking:** barra com duas pontas (padrão 1º a 30º) e caixas De / Até; cada combinação de modo e UF guarda o seu intervalo.
- **Barras:** score e percentis com `color="auto"` (verde acima da metade da escala, vermelho abaixo). *Trocado pelo violeta do tema em 19/12/2026 (abaixo).*
- **Ficha:** resumo "O que o score quer dizer", montado por regras (pilar com percentil ≥ 0,7 a favor, ≤ 0,3 contra; leitura do tipo de oportunidade pela saturação). Testado nos 5.570 municípios: corrigidos o "entre os 100% melhores" do último colocado (na metade de baixo, conta-se a partir do fim) e a leitura de oportunidade no fim do ranking (só na metade de cima).
- **Correção de erro:** AC e mais uma UF não têm município no Converter; a tabela ficava vazia e o mapa quebrava. Agora o app avisa e para.
- **Estudo de caso:** cabeçalho e rodapé apresentam o projeto como estudo de caso com dados públicos, com a Vivo como operadora de referência e sem vínculo com ela (mesmo tom do README).

#### Visual no estilo de painel (19/12/2026)

O José pediu um visual mais próximo de um painel moderno, a partir de uma imagem de referência (fundo quase preto, um único acento violeta, cartões com borda fina). Regra: **não quebrar o app**. Por isso, só recursos nativos do Streamlit 1.67, sem CSS injetado nas classes internas (que mudam entre versões).

| Parte | O que mudou |
|---|---|
| **Tema** (`.streamlit/config.toml`) | Violeta `#8B5CF6` como cor de destaque, fundo `#0B0B10`, bordas `#262630`, cantos de 0,75 rem, fonte Inter (Google Fonts, com a sem serifa do sistema como reserva) e barra lateral um tom abaixo. |
| **Cabeçalho** | Selos (`st.badge`) com o modo, a UF e a data dos dados. A frase do modo continua no corpo da página: no celular a barra lateral fica fechada. |
| **Cartões** | Ranking, mapa e ficha em `st.container(border=True)`; indicadores da ficha e da busca com `st.metric(border=True)`. |
| **Barras** | Score e percentil com `color="primary"` (violeta), no lugar do verde/vermelho. Decisão do José: um único acento, como na referência; o comprimento da barra já mostra o valor. |
| **Mapa** | Fundo escuro (`carto-darkmatter`) e **4 faixas fixas de score**, com as cores escolhidas pelo José: 0–35 fraco (`#E8DDF3`, lavanda), 35–60 regular (`#A77ACB`), 60–80 bom (`#7136A8`) e 80–100 ótimo (`#3D146B`, roxo profundo); nomes e limites também do José; quanto mais escuro o roxo, maior a oportunidade. A legenda mostra o nome de cada faixa, e a opacidade é 100% para as cores saírem exatas. O município localizado ganha borda branca (antes vermelha). Versões anteriores, recusadas pelo José: um degradê do roxo escuro ao lavanda quase branco (o lavanda no melhor score parecia um tom fraco) e um degradê do cinza apagado ao violeta vivo (ainda não eram as cores que ele queria). Como o score é uma média de percentis, a maioria fica no meio: no Expandir, 676 fracos / 3.218 regulares / 1.191 bons / 29 ótimos (de 5.114); no Converter, 50 / 302 / 102 / 2 (de 456; o maior score é 80,4). "Ótimo" marca só os casos que se destacam de fato. (A primeira versão tinha faixas iguais de 25 pontos, com os nomes "Muito baixo / Baixo / Bom / Muito alto"; o José trocou por uma escala só de qualidade e ajustou os limites.) |

Opção oferecida e recusada pelo José: uma linha de indicadores-resumo no topo (KPIs), como na referência; preferiu só reestilizar o que já existia.

**Clique no ranking e no mapa (19/12/2026, pedido do José):** clicar numa célula da tabela (qualquer coluna da linha) ou num município do mapa localiza o município, como a busca. Os dois usam o `on_select` do Streamlit com um callback (`localizar_clicado`) que escreve o rótulo "Nome/UF" na key `busca`; como no `ir_para`, só um callback pode mudar um controle já desenhado. A tabela usa a seleção de **célula** (`single-cell`), e o nome do município localizado já vem marcado (`selection_default`). A primeira versão usava a seleção de linha, que acrescenta uma coluna de caixas de marcar; o José apontou que as caixas sugerem que dá para escolher vários municípios, e a seleção de célula não mostra caixa nenhuma. No mapa, só a camada dos municípios conta (a do contorno branco é ignorada), e só o clique em um ponto (`selection_mode="points"`): arrastar continua movendo o mapa. A key da tabela e do mapa inclui o município localizado, para a marcação não ficar presa numa linha que já mudou. Testado no navegador: o clique no nome de Sapezal e na posição de Chapadão do Sul (tabela) e em Brasnorte (mapa, vizinho de Sapezal) abriu a ficha de cada um. O `AppTest` não simula cliques nesses componentes; ele confere que o resto continua funcionando.

**Densidade lida por domicílio, na ficha (19/12/2026):** o José estranhou Chapadão do Sul com densidade 7,9: um contrato atende a casa toda, e "7,9 por 100 habitantes" parece "7,9% das pessoas". O número está certo (contratos ÷ moradores), mas o rótulo confunde. O card da densidade ganhou uma linha de baixo, "≈ 3 em cada 10 casas" (acessos ÷ domicílios do Censo 2022; desde a nota seguinte, só os de pessoa física), e um "?" que destaca o que é o número (contratos de banda larga fixa para cada 100 habitantes) e mostra a conta por casa com os números do município. A primeira versão dizia "1 em cada N casas", que arredondava mal (40,5 por 100 domicílios virava "1 em cada 2", que seriam 50); "X em cada 10" acompanha a conta. Valores (Chapadão do Sul: 25,7 acessos por 100 domicílios, com 3,25 pessoas por domicílio; no Brasil, 27,0 por 100 habitantes e 79,7 por 100 domicílios). **O score não muda:** continua com a densidade por habitante (população e acessos do mesmo ano; os domicílios são de 2022, o que deixa a conta por domicílio um pouco alta). A ordem dos municípios quase não muda entre as duas contas: Spearman de 0,987 no Expandir e 0,962 no Converter, porque o número de pessoas por domicílio varia pouco (2,5 a 3,6 em 90% dos municípios do Expandir). Os cards da ficha passaram a ter a mesma altura em cada linha (`height="stretch"`).

**Mercado já com fibra e linha por casa só com pessoa física (19/12/2026):** o José estranhou São Lourenço do Oeste/SC: densidade 33,7 (o dobro da mediana do Expandir, 17,4, e igual à mediana de SC, 33,5), 95,1% de fibra, a Vivo com 0 acessos e mesmo assim score 67,6 ("bom", 500º). Conferido:

- **A Vivo nunca esteve lá.** Nenhuma linha do grupo TELEFONICA, dos CNPJs da Vivo ou de empresa com "VIVO", "TELEF" ou "GVT" no nome em nenhum mês de 2007 a set/2026 (os 20 arquivos anuais do ZIP). Os 9 vizinhos também não têm Vivo; em SC, 229 dos 295 municípios não têm nenhum acesso da Vivo, e os 25 com rede de fibra ficam quase todos no litoral e no norte. A cidade é atendida por 23 prestadoras regionais (Ampernet 3.685 e Vero 3.173 de 8.866). O dado está certo, e o motivo da ausência os dados não mostram.
- **Por que "bom":** o pilar de saturação já dá só 2,9 de 25 pontos, mas os outros três compensam (demanda 21,4, renda 24,2 e concorrência 19,1: o HHI de 3.173 é concentrado, mas menos que a mediana do Expandir, 4.308). A fibra dos concorrentes não é pilar. O score responde "mercado atraente sem a Vivo", não "casas sem internet".
- **Decisão: alerta, sem mudar o score.** `alerta_mercado_com_fibra`, só no Expandir (no Converter, disputar clientes é o objetivo do modo): fibra >= 80% dos acessos **e** contratos de PF >= 80% dos domicílios do Censo 2022 (o mesmo que domicílios sem banda larga <= 20%). A fibra sozinha quase não separa (mediana do Expandir: 87,9%); os contratos de PF por domicílio, sim (mediana 0,47). Resultado: 730 de 5.114 municípios; nenhum no top 20, 1 no top 100 (Francisco Beltrão/PR, 90º) e 154 com score "bom" ou "ótimo"; mais em SP (148), MG (144) e SC (127). Caixa azul (ℹ️) na ficha, e não amarela: não é dado suspeito. **Limite** (apontado pelo `sql-reviewer`): contratos de 2026 sobre domicílios de 2022, e contrato de PF não é casa (veraneio, dois contratos na mesma casa), inflam a razão; ajustando os domicílios pelo crescimento da população, seriam 631 em vez de 730 (São Lourenço continuaria: 0,83). Mantido o Censo, que é o mesmo denominador do card "Domicílios sem banda larga".
- **A linha "X em cada 10 casas" passou a contar só pessoa física.** Com todos os contratos, São Lourenço mostrava "≈ 10 em cada 10 casas" (98,6 por 100 domicílios, contando 934 contratos de empresas) ao lado de 1.059 domicílios sem banda larga. Com PF: 7.932 ÷ 8.991 = 88,2, "≈ 9 em cada 10 casas", coerente com o card vizinho. O "?" diz quantos contratos de empresas ficaram de fora. Chapadão do Sul passou de "≈ 3" (25,7 com todos os contratos) para "≈ 2 em cada 10 casas" (2.330 de PF ÷ 10.889 = 21,4). 181 municípios mostravam "10 em cada 10" sem chegar a 100.
- **Resumo da ficha: concorrência sem "pulverizado".** O "A favor" chamava São Lourenço de "mercado pulverizado, sem concorrente dominante", com Ampernet e Vero somando 77% dos acessos. O percentil do HHI (0,76) só diz "menos concentrado que a maioria do modo" (mediana do Expandir: 4.308). A frase passou a ser relativa ("menos/mais concentrado que a maioria do modo") e traz 10.000 ÷ HHI, o número de prestadoras do mesmo tamanho que dariam esse HHI (São Lourenço: "como se 3 prestadoras do mesmo tamanho dividissem o mercado"; Vargem Alegre/MG, HHI 10.000: "praticamente uma prestadora só"). É conta exata, sem corte de fonte externa.
- **Cache do app ligado à versão do arquivo.** O push com a coluna nova derrubou o app no ar (KeyError): o `@st.cache_data` continuou devolvendo o Parquet antigo, porque o código da função de leitura não mudou. A leitura do Parquet e a dos pesos CRITIC passaram a receber a data de modificação do arquivo, que entra na chave do cache: arquivo novo, leitura nova.
- **Mensagem própria para erro inesperado.** Na queda acima, o Streamlit Cloud mostrou o traceback inteiro (caminhos de pasta e trechos de código) para qualquer visitante, mesmo com `showErrorDetails = "type"` no `config.toml`. A página (menos o rodapé) passou para a função `desenhar_pagina()`, chamada dentro de um `try/except Exception`: o visitante vê só "Algo deu errado ao montar esta parte do app..." com o link do GitHub, o que já tinha sido desenhado (título, filtros) continua na tela, e o traceback vai para o log do servidor (Manage app → Logs). `st.stop()` e o recarregar da página não são capturados: as exceções de controle do Streamlit herdam de `BaseException`. Testado com um Parquet sem a coluna nova (o mesmo KeyError): nenhuma exceção exposta, mensagem própria, título e rodapé na tela.

Testes: o `AppTest` percorreu 13 situações depois de cada passo (os dois modos, pesos CRITIC, peso manual virando "Personalizados", todos os pesos em zero, AC sem municípios no Converter, filtro de UF, intervalo, busca no mesmo modo e no outro, botão de troca de modo e município sem dados), sem nenhuma falha; o visual foi conferido no navegador.

### CRITIC comparado com os pesos iguais (28/11/2026)

Pedido do José (28/11/2026): uma opção no app com pesos definidos pelos dados, em vez de só pesos iguais ou escolhidos à mão. Implementado em `src/pesos.py` → `data/gold/pesos_critic.json`; no app, o seletor "Conjunto de pesos: Iguais (padrão) / Definidos pelos dados (CRITIC) / Personalizados". O rótulo era "Iguais (oficial)"; virou "padrão" por decisão do José: os pesos iguais são o ponto de partida neutro e a base de comparação, não "o certo", e o CRITIC também não é referência (embute mais escolhas técnicas, mede estrutura e não importância para o negócio, e mudaria a cada atualização dos dados).

No `src/sensibilidade.py`, o cenário "pesos CRITIC (dados)" dá Spearman de 0,989 no Expandir (top 20: 16 mantidos; o 1º continua em 1º) e 0,986 no Converter (18 de 22 mantidos; Anápolis vai para 2º e Tubarão para 1º). A Entropia (peso pela desigualdade da distribuição) foi rejeitada: é muito sensível à transformação e mudou mais o ranking (Spearman 0,94 / 0,90; novo 1º do Converter: Goiânia).

### Resultados com a base de novembro (29/12/2026, antes da troca)

Mesmas regras e mesmos pesos de hoje; só a base da Anatel é a anterior.

| Modo | Municípios | No ranking | Score mín. / máx. | Sub-declaração | Satélite urbano | Queda > 30% | Já com fibra |
|---|---|---|---|---|---|---|---|
| Expandir | 5.114 | 4.984 | 9,3 / 89,8 | 130 (fora do ranking) | 234 | 253 | 730 |
| Converter | 456 | 456 | 13,9 / 80,4 | 0 | 0 | 3 | não se aplica |
| Sem dados | 1 (Boa Esperança do Norte) | – | – | – | – | – | – |

**Top 10 Expandir:** Chapadão do Sul/MS (89,8), Água Boa/MT (86,2), Juína/MT (85,4), Pitanga/PR (84,7), Sapezal/MT (84,6, satélite urbano), Aparecida do Taboado/MS (84,6), Santa Fé do Sul/SP (82,6), Ivinhema/MS (82,5), Bonito/MS (82,5, satélite urbano), Aquidauana/MS (82,3, satélite urbano). Perfil: cidades médias do agro (MT, MS, GO, interior de SP), com renda alta e densidade baixa.

**Top 10 Converter:** Anápolis/GO (80,4), Tubarão/SC (80,3, queda −39%), Chapecó/SC (77,9), Criciúma/SC (76,9), Jaboatão dos Guararapes/PE (76,7), Fortaleza/CE (76,4), Gravataí/RS (76,1), Recife/PE (75,6), Salvador/BA (75,3), Goiânia/GO (75,1). Perfil: cidades grandes e médias com fibra da Vivo e participação baixa (ex.: Fortaleza 8,0%, Anápolis 7,0%, Tubarão 4,5%).

**Alertas no topo do Expandir:** queda > 30%: 1 no top 20 (Auriflama/SP, 13º) e 5 no top 100. Satélite urbano: 6 no top 20 e 20 no top 100. Mercado já com fibra: nenhum no top 100. **No Converter:** 1 queda no top 20 (Tubarão), a mesma no top 100.

**Municípios que o José conhece:** São Paulo (Converter, 245º de 456, score 48,5: maior mercado e renda alta, mas a Vivo já tem 44,8%), Itajubá (Converter, 354º, score 40,5: Vivo com 7,8%, mas densidade alta e mercado dominado pela G6) e Maria da Fé (Expandir, 1.644º de 4.984, score 55,7).

**O score de um modo não é comparável com o do outro:** cada um diz quão boa é a oportunidade entre as do mesmo tipo.

#### Por que o 1º colocado está lá (`python -m src.sensibilidade`)

Pontos de um pilar = percentil × peso do pilar. As medianas são dos municípios no ranking.

**Expandir: Chapadão do Sul/MS (score 89,8)**

| Indicador | Valor | Mediana do Expandir | Percentil | Pontos |
|---|---|---|---|---|
| Domicílios urbanos | 10.186 | 2.207 | 0,91 | 22,8 de 25 |
| Densidade | 7,9 | 18,3 | 0,83 | 25,0 de 30 |
| Renda média | R$ 2.091 | R$ 1.129 | 0,96 | 28,8 de 30 |
| HHI | 2.644 | 4.337 | 0,88 | 13,2 de 15 |

É bom em todos os pilares ao mesmo tempo (nenhum abaixo de 0,83) e não tem alerta. Os acessos caíram 5% em 12 meses, longe do corte de 30%.

**Converter: Anápolis/GO (score 80,4)**

| Indicador | Valor | Mediana do Converter | Percentil | Pontos |
|---|---|---|---|---|
| Domicílios urbanos | 139.993 | 38.084 | 0,88 | 17,7 de 20 |
| Densidade | 17,2 | 34,1 | 0,95 | 19,1 de 20 |
| Renda média | R$ 1.723 | R$ 1.734 | 0,49 | 9,8 de 20 |
| HHI | 1.340 | 2.336 | 0,93 | 18,7 de 20 |
| Participação da Vivo | 7,0% | 12,3% | 0,76 | 15,2 de 20 |

Cidade grande com fibra da Vivo, metade da densidade típica do Converter, mercado pulverizado e Vivo com só 7%: o perfil de conversão. A renda é mediana (o único pilar fraco), compensada pelos outros quatro. Sem alertas.

#### Análise de sensibilidade (`python -m src.sensibilidade`)

Cada cenário muda uma coisa só e é comparado com o score padrão de cada modo: Spearman entre os rankings (com posição média nos empates), quantos do top 20 padrão continuam e a posição do 1º colocado padrão. A linha "padrão" do script dá Spearman 1 e o top 20 inteiro: a fórmula do script reproduz a do `03_score.sql`.

| Cenário | Expandir: Spearman / top 20 / pos. do 1º | Converter: Spearman / top 20 / pos. do 1º |
|---|---|---|
| Pesos iguais | 0,971 / 16 de 20 / 1º | já é o padrão |
| Peso 2x: demanda | 0,945 / 16 de 20 / 1º | 0,948 / 15 de 22 / 1º |
| Peso 2x: saturação | 0,824 / 12 de 20 / 1º | 0,915 / 15 de 22 / 1º |
| Peso 2x: renda | 0,855 / 13 de 20 / 1º | 0,909 / 13 de 22 / 8º |
| Peso 2x: concorrência | 0,966 / 16 de 20 / 1º | 0,962 / 18 de 22 / 2º |
| Peso 2x: conversão | – | 0,927 / 16 de 22 / 4º |
| Sem: demanda | 0,773 / 4 de 20 / 5º | 0,875 / 14 de 22 / 3º |
| Sem: saturação | 0,758 / 2 de 20 / 34º | 0,883 / 10 de 22 / 22º |
| Sem: renda | 0,728 / 1 de 20 / 44º | 0,888 / 11 de 22 / 6º |
| Sem: concorrência | 0,930 / 11 de 20 / 1º | 0,876 / 13 de 22 / 3º |
| Sem: conversão | – | 0,868 / 11 de 22 / 5º |
| Renda mediana em vez de média | 0,990 / 14 de 20 / 1º | 0,983 / 15 de 22 / 2º |
| Pesos CRITIC | 0,983 / 17 de 20 / 1º | 0,986 / 18 de 22 / 2º |

(O top 20 do Converter tem 22 municípios por causa de empates no score.)

**Conclusões:**

1. **A ordem geral aguenta mudanças de peso:** com um peso dobrado, o Spearman fica entre 0,82 e 0,97. Sem um pilar inteiro, cai para 0,73 a 0,93.
2. **O topo muda mais.** Com peso dobrado, saem de 4 a 8 dos 20 primeiros do Expandir, e o 1º continua em 1º. Sem demanda, saturação ou renda, ficam só 1 a 4: quem chega ao topo é bom em todos os pilares ao mesmo tempo.
3. **Renda média ou mediana:** a ordem geral quase não muda, mas 6 dos 20 primeiros do Expandir trocam. Saem Bonito, Pilar do Sul, Camapuã, Santa Helena de Goiás, Piraí e Hidrolândia, que ficariam entre o 23º e o 49º lugar.
4. **Spearman alto, sozinho, não prova que os pesos estão certos.** Renda e saturação puxam em sentidos opostos, e parte da estabilidade vem daí (seção 15).
5. **O top 20 deve ser lido como lista de candidatos fortes, não como ordem exata.** Por isso o app tem pesos ajustáveis.

#### Somas mensais da versão de novembro

956.898 linhas, até setembro de 2026.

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
