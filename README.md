# Radar de Conectividade

**Estudo de caso, com dados públicos, sobre onde a banda larga fixa tem espaço para crescer nos municípios brasileiros.**

Dados da Anatel (acessos de banda larga fixa), do IBGE (Censo 2022 e estimativas de população) e do Ipea (malha municipal). A operadora escolhida como referência para o estudo é a Vivo.

**App no ar:** [brazil-broadband-radar.streamlit.app](https://brazil-broadband-radar.streamlit.app/)

![Visão geral do app: filtros e pesos na barra lateral, ranking do modo Expandir com os alertas e o Score Map](docs/img/app_visao_geral.png)

> **Summary (English).** A case study built only on public data (Anatel broadband accesses, IBGE census and population estimates, and the Ipea municipal map) that scores Brazil's municipalities (5,454 of 5,571 are ranked) by how much room fixed broadband has to grow. Vivo was chosen as the reference operator, which defines two decision modes: **Expand** (municipalities where Vivo has no fiber network) and **Convert** (where Vivo already has fiber but a low market share). Each municipality gets a transparent 0–100 score built from four pillars (demand, saturation, purchasing power and competition), converted to percentiles within its mode, with adjustable weights in a Streamlit app. A sensitivity analysis shows the overall order holds when a weight is doubled (Spearman 0.83–0.97), while the top 20 is less stable, so it should be read as a shortlist. Data-quality rules flag municipalities whose low broadband density may be a reporting artifact and, in Expand, keep the most suspicious ones out of the ranking. Built with DuckDB, SQL, Python and Streamlit, with every step reproducible from raw data. This is an independent case study with public data, not affiliated with Vivo or Telefônica Brasil.

---

## O problema

A pergunta do estudo é:

> **Em quais municípios a banda larga fixa e a fibra têm mais espaço para crescer?**

Para transformar essa pergunta numa decisão concreta, o estudo usa uma operadora como referência: **a Vivo**. A fibra da Vivo alcança 32,4 milhões de casas e tem 8,4 milhões de clientes, uma adesão de cerca de 26% (Telefônica Brasil, 3T26). Com essa referência, a pergunta ganha uma segunda parte: **onde uma operadora na situação da Vivo poderia agir?**

A resposta muda conforme a presença da operadora de referência no município, por isso o projeto tem **dois modos de decisão**:

| Modo | Municípios | Pergunta |
|---|---|---|
| **Expandir** | 5.114, onde a Vivo **não tem rede de fibra** (4.998 no ranking) | Onde vale a pena chegar? |
| **Converter** | 456, onde a Vivo **já tem rede de fibra** (100 ou mais acessos de fibra) | Onde dá para ganhar mais clientes com a rede que já existe? |

Um município (Boa Esperança do Norte/MT, criado em 2025) fica sem score, porque não existe no Censo 2022.

Tudo é feito com **dados públicos e agregados por município**: nenhum dado pessoal e nenhuma coleta em sites de operadoras.

---

## O que o app faz

- **Ranking** dos municípios do modo escolhido, com o score de 0 a 100 e os alertas de cada um.
- **Score Map** (mapa coroplético), ao lado do ranking, colorido pelo score em 4 faixas, fraco (0–35), regular (35–60), bom (60–80) e ótimo (80–100), do lavanda claro ao roxo profundo, com filtro por UF.
- **Pesos ajustáveis:** quatro conjuntos de pesos: **recomendados** (o padrão), **iguais**, **definidos pelos dados** (método CRITIC) ou **personalizados**, com cada pilar de 0 a 5 (com duas casas decimais). Ao mudar, ranking e mapa se refazem na hora.
- **Busca** em qualquer um dos 5.571 municípios. Se o município estiver no outro modo ou fora da UF filtrada, o app explica e leva até ele; se estiver fora do ranking, explica por quê. Clicar num município do ranking ou do mapa faz o mesmo que buscá-lo.
- **Ficha do município:** os indicadores e **de onde vem cada ponto do score**, pilar por pilar, com a mediana do modo para comparar.
- **Explicações no próprio app:** os modos, os pesos e as colunas do ranking têm um ícone "?" com o que cada um significa, e os alertas têm uma legenda.

![Ficha de São Gonçalo/RJ no modo Expandir: indicadores, de onde vem cada ponto do score e o resumo em texto](docs/img/app_ficha.png)

---

## Resultados

Janela de dados: mediana de julho a setembro de 2026 (Anatel), Censo 2022 e estimativa de população de 2026 (IBGE).

### Os 5 primeiros de cada modo

| | Expandir | Score | | Converter | Score |
|---|---|---|---|---|---|
| 1º | Chapadão do Sul/MS | 90,0 | | Anápolis/GO | 80,4 |
| 2º | Água Boa/MT | 86,2 | | Tubarão/SC ⚠️ | 80,3 |
| 3º | Pitanga/PR 🔎 | 84,7 | | Chapecó/SC | 77,8 |
| 4º | Sapezal/MT 🛰️ | 84,7 | | Jaboatão dos Guararapes/PE | 76,9 |
| 5º | Aparecida do Taboado/MS | 84,6 | | Criciúma/SC | 76,9 |

⚠️ queda de mais de 30% nos acessos em 12 meses (conferir antes de agir) · 🛰️ muito satélite em município urbano (possível demanda reprimida) · 🔎 provedor grande que sumiu dos dados (conferir se ele ainda atende)

**Pitanga pede conferência.** Uma provedora com cerca de 2 mil acessos não aparece nos dados desde julho de 2026. A queda em 12 meses (24%) não chega ao corte de 30% do alerta de queda, mas o de provedor sumido marca o município. O alerta não muda a nota. Se ela ainda atende a cidade, Pitanga ficaria perto do 24º lugar, e não em 3º.

- **Expandir:** cidades médias do agronegócio (MT, MS, GO e interior de SP), com renda alta, densidade baixa e mercado menos concentrado que o típico do modo (HHI mediano de 2.435 no top 20, contra 4.295 no Expandir).
- **Converter:** cidades grandes e médias onde a Vivo tem fibra, mas pouca participação (Anápolis 6,9%, Tubarão 4,5%).

### Por que o 1º colocado está lá

O score é a soma de pontos por pilar, e cada ponto pode ser explicado. **Anápolis/GO, 1º do Converter (score 80,4):**

| Pilar | Indicador | Anápolis | Mediana do Converter | Pontos |
|---|---|---|---|---|
| Demanda | Domicílios urbanos | 139.993 | 38.084 | 17,7 de 20 |
| Saturação | Densidade (acessos/100 hab.) | 17,3 | 34,1 | 19,1 de 20 |
| Poder aquisitivo | Renda per capita média | R$ 1.723 | R$ 1.734 | 9,8 de 20 |
| Concorrência | HHI | 1.318 | 2.320 | 18,7 de 20 |
| Espaço de conversão | Participação da Vivo | 6,9% | 12,3% | 15,2 de 20 |

Mercado grande, rede da Vivo já instalada, pouca participação e nenhum concorrente dominante: o retrato do que o modo Converter procura. A renda é mediana, compensada pelos outros quatro pilares.

**Chapadão do Sul/MS, 1º do Expandir (score 90,0)**, é bom em todos os pilares ao mesmo tempo (nenhum abaixo do percentil 0,83): 10.186 domicílios urbanos, 8,1 acessos por 100 habitantes, renda de R$ 2.091 e HHI de 2.542.

**Por que o score trata quedas bruscas.** Em **São Luís de Montes Belos/GO**, os acessos caíram 73% em 12 meses, e a densidade baixa pareceria espaço para crescer. Só que a queda aconteceu de um mês para o outro, em outubro de 2025, e quase o mesmo número de acessos apareceu nesse mês em duas cidades próximas (Firminópolis e Fazenda Nova): tudo indica uma mudança na declaração, não clientes perdidos. Por isso, o score usa a densidade de antes da queda (25,8 por 100 habitantes, e não 7,1), e o município fica em 85º.

### O ranking depende dos pesos?

A ordem geral depende pouco. O topo depende mais. Uma análise de sensibilidade (`python -m src.sensibilidade`) comparou o ranking padrão de cada modo com cenários de pesos iguais, de peso dobrado, sem um pilar e com a renda mediana no lugar da média:

- **Dobrar o peso de um pilar mantém a ordem geral** (Spearman de 0,83 a 0,97), mas troca de 3 a 9 nomes do top 20. O 1º do Expandir continua em 1º em todos esses cenários.
- **Com pesos iguais, 16 dos 20 primeiros do Expandir seriam os mesmos** (Spearman de 0,971). Parte dessa estabilidade vem dos próprios dados: renda e saturação puxam em sentidos opostos (correlação de −0,60), e o que um pilar soma o outro tira. Spearman alto, sozinho, não prova que os pesos estão certos.
- **Tirar um pilar renova o topo:** no Expandir, sobram de 1 a 11 dos 20 primeiros (Spearman de 0,73 a 0,93). Cada pilar traz uma informação que os outros não têm.
- **Renda média ou mediana quase não muda a ordem geral** (Spearman de 0,990 no Expandir e 0,983 no Converter), **mas muda o topo.** Com a mediana, 6 dos 20 primeiros do Expandir sairiam da lista (iriam para posições entre o 23º e o 48º lugar); no Converter, ficariam 15 dos 21 (são 21 por causa de um empate). O 1º do Expandir continuaria em 1º.
- **Os pesos definidos pelos dados (CRITIC) dão um ranking parecido** (Spearman de 0,983 e 0,986): no Expandir o 1º continua em 1º; no Converter, Tubarão passa Anápolis.

Por isso o top 20 deve ser lido como uma **lista de candidatos fortes**, não como uma ordem exata, e o app deixa cada pessoa ajustar os pesos às suas prioridades.

---

## Método

### Pipeline

Arquitetura em camadas, refeita do zero com um comando por etapa:

```
dados brutos (Anatel, IBGE)  ->  clean (SQL)  ->  indicadores (SQL)  ->  score (SQL)  ->  data/gold/  ->  app
     data/raw/                  01_clean.sql    02_indicadores.sql     03_score.sql    Parquet + GeoJSON
```

A limpeza, os indicadores e o score são **SQL no DuckDB**; o Python fica nas bordas (download, leitura da planilha do IBGE, malha do mapa e app). O app lê só os arquivos de `data/gold/`. Um script de checagens (`src/checks.py`, 44 regras) confere cada camada: chaves únicas, somas que batem com o total publicado pela Anatel, participações entre 0 e 1, o sentido de cada pilar do score e se o arquivo do app é idêntico à tabela do banco.

### Acessos: mediana de 3 meses

Os acessos de banda larga (só o produto `INTERNET`) vêm da Anatel por prestadora, município e mês. Um mês isolado traz ruído de envio: **picos** (um provedor que declara 10 vezes mais num mês só), **vales** (um provedor que não envia um mês) e o **último mês incompleto** (provedores pequenos enviam com atraso).

Por isso, para cada prestadora em cada município, o projeto usa a **mediana de três meses** (julho, agosto e setembro de 2026), contando o mês não enviado como zero. A mediana fica com o "valor do meio" e descarta o mês fora do padrão. Medido na versão da base de novembro de 2026: ela corrige 62 dos 66 vales e 51 dos 56 picos de agosto por município. O total do Brasil quase não muda: 58,0 milhões de acessos, com ou sem a mediana.

### Os dois modos

- **Converter:** municípios com **100 ou mais acessos de fibra da Vivo** (456). Fora das cidades com fibra, a Vivo aparece quase só com cabo metálico antigo (ADSL): em 1.072 municípios ela tem de 1 a 9 acessos. Usar "qualquer acesso da Vivo" poria esses municípios no Converter como as melhores oportunidades, sem rede de fibra para converter.
- **Expandir:** todos os outros.

### Indicadores: um por pilar

| Pilar | Indicador | Melhor quando | Fonte |
|---|---|---|---|
| Demanda | Domicílios urbanos | maior | Censo 2022 |
| Saturação | Densidade: acessos por 100 habitantes (no Expandir, com ajuste para quedas bruscas) | menor | Anatel + população 2026 |
| Poder aquisitivo | Renda domiciliar per capita média | maior | Censo 2022 |
| Concorrência | HHI (0 a 10.000) | menor | Anatel |
| Espaço de conversão (só Converter) | Participação da Vivo | menor | Anatel |

Cada pilar mede uma coisa só, para que o tamanho do município e a falta de internet não pesem em dobro. Algumas escolhas, com o motivo:

- **HHI por CNPJ dentro de "OUTROS".** A Anatel agrupa ~12 mil provedores independentes (inclusive a Starlink) num grupo econômico chamado "OUTROS". Contando-o como um concorrente só, quase todo município pareceria um monopólio (HHI mediano de 9.214 em agosto de 2026); separando os CNPJs, a mediana é 4.165.
- **Renda média, e não mediana.** As duas andam quase juntas (correlação de 0,96), mas a mediana tem muitos empates (395 municípios com exatamente R$ 1.212, o salário mínimo de 2022), e empates achatam o percentil. A escolha pesa no topo do Expandir (veja "O ranking depende dos pesos?").
- **Domicílios sem banda larga** (domicílios − acessos de pessoa física) aparece só na ficha, como "casas a conquistar": no score, ele repetiria o tamanho e a saturação.

### Score

1. Cada indicador vira **percentil** (de 0 a 1) **dentro do seu modo**, já no sentido em que 1 é a melhor oportunidade. O percentil põe reais, HHI e acessos por habitante na mesma escala e impede que valores extremos distorçam a nota. Dentro do modo porque a mediana de domicílios urbanos é 38.084 no Converter e 2.205 no Expandir.
2. **Score = média ponderada dos percentis × 100.** No Expandir, demanda 25%, saturação 30%, poder aquisitivo 30% e concorrência 15%; no Converter, 20% por pilar. O porquê está em "Como os pesos foram escolhidos". No app, os pesos são ajustáveis.
3. **Dado suspeito não vira ponto (só no Expandir).** Município com possível sub-declaração fica fora do ranking, e quem perdeu mais de 30% dos acessos em 12 meses entra com a maior densidade entre hoje e um ano antes. As regras estão em "Alertas".

### Como ler o score: um pilar forte compensa um fraco

O score é uma soma: um pilar forte compensa um fraco, e por isso dois municípios com a mesma nota podem ser oportunidades de tipos diferentes. Exemplo encontrado testando o app: **Abadia dos Dourados/MG** (Expandir, score 50,6).

- **Saturação: percentil 0,17, ou 5,2 de 30 pontos.** Quase todos já têm internet (31,3 acessos por 100 habitantes).
- **Concorrência: percentil 0,86, ou 12,9 de 15 pontos.** O mercado está espalhado entre provedores pequenos (HHI de 2.744).

A oportunidade existe, mas não é conectar casas novas: é **tirar clientes de provedores pequenos**. A soma junta os dois tipos num número só; a ficha do município mostra de onde veio cada ponto.

**Saturação e concorrência não se anulam.** O caso de Abadia não é regra: saturação e concorrência são quase independentes (correlação de −0,06 no Expandir e de 0,19 no Converter) e discordam muito (percentis a mais de 0,5 de distância) em 26,4% e 21,7% dos municípios, perto dos 25% esperados por acaso. O único par que puxa em sentidos opostos é **saturação × renda** (−0,60 nos dois modos): cidades mais ricas já são mais conectadas, e por isso é raro um município ter as duas notas altas.

### Como os pesos foram escolhidos

No Expandir, a ideia é que cada pilar faça diferença na nota, sem que um só decida quase tudo. Para isso, não basta olhar o peso: é preciso medir a **influência**, ou seja, quanto o pilar realmente separa um município do outro.

Pense em dois jurados que quase sempre dão notas opostas: a soma das duas mal muda de um candidato para outro, mesmo que elas tenham peso alto. É o que acontece, em parte, com renda e saturação: cidade mais rica costuma ser mais conectada (correlação de −0,60). Já a concorrência anda junto com a demanda e ganha força com ela.

| Pilar | Peso | Influência | Por que não mais? | Por que não menos? |
|---|---|---|---|---|
| Demanda | 25% | 40% | com 35%, passaria de 60% da nota, e o ranking viraria quase uma lista de cidades grandes | com 20%, a nota acompanha pior quantos clientes ganhou quem entrou no município |
| Saturação | 30% | 16% | com 35%, tirando da renda, a influência da renda cairia para 8% | com 25%, passando para a renda, a influência da saturação cairia para 1% |
| Poder aquisitivo | 30% | 24% | com 35%, tirando da saturação, a influência da saturação cairia para 1% | com 25%, passando para a saturação, a influência da renda cairia para 8% |
| Concorrência | 15% | 21% | com 20%, influenciaria 31%, mais que o dobro da saturação (12%) | com 10%, viraria o pilar mais fraco (12%) |

Influência = peso × covariância do pilar com o score ÷ variância do score; soma 100%. Para comparar: com 25% em cada pilar, a concorrência teria 40% da influência, e a saturação, só 8%.

**De onde veio o 15%.** O ponto de partida foi 25% em cada pilar. Depois, o peso saiu da concorrência de 2 em 2 pontos, metade para a saturação e metade para a renda, até o pilar mais fraco ficar o mais forte possível. Para o Brasil inteiro, a conta deu 13%. Refeita em 7 lotes de cerca de 730 municípios, deu 15% nos lotes separados por tamanho, 17% por localização e 13% nos sorteados (medianas). **15% é o meio do caminho**, e não um número que os dados apontaram sozinhos.

**A conferência com o que aconteceu.** Foram analisadas 2.759 entradas de provedores de fibra (sem contar a Vivo) em municípios do Expandir, de 2022 a 2025. A nota do município antes da entrada foi comparada com o número de clientes um ano depois dela:

- **25% em cada pilar:** correlação de 0,175.
- **Pesos adotados:** 0,192. O ganho é pequeno, mas se repete nos 7 lotes por tamanho, nos 7 por localização e em 97% dos sorteados.
- **Influência igual para todos (19/33/31/17):** 0,170. Foi a primeira proposta, e caiu aqui: equilibrada no papel, pior na prática.

**O que isso não prova:**

- **Os valores não são exatos.** Com a concorrência entre 13% e 17% (saturação e renda entre 31% e 29%), a ordem quase não muda (Spearman de 0,999), e 18 ou 19 dos 20 primeiros são os mesmos.
- **Correlação de 0,19 é fraca.** A nota ajuda a escolher onde olhar, mas não prevê quantos clientes alguém vai ganhar.
- **Mais clientes não é mais lucro.** Nas cidades grandes, quem entra ganha mais clientes, mas uma fatia menor das casas: por 100 domicílios, a correlação é negativa (−0,20). Não há dado público de receita ou custo.
- **O teste sozinho pediria outros pesos.** O total de clientes melhoraria com mais demanda e menos concorrência. Os 25% e os 15% ficaram porque o estudo não procura só cidade grande e quer saber também se o mercado já é dominado por poucos.

**No Converter, 20% em cada pilar.** A mesma conta sugeriu 20% para demanda, 24% para saturação, 24% para renda, 12% para concorrência e 20% para espaço de conversão. A nota ficaria mais equilibrada (o pilar mais fraco iria de 9% para 15% da influência), mas a correlação com os novos clientes de fibra da Vivo quase não muda (de 0,149 para 0,154, uma diferença dentro da margem de erro). Com só 456 municípios e sem ganho claro, ficou o mais simples.

O registro completo, com os outros pesos testados, está em `docs/notas_dados.md`, seção 15.

### Outros conjuntos de pesos

**Por que não um modelo para "aprender" os pesos (testado).** Ter muitos dados medidos não basta: um modelo aprende pesos comparando as entradas com um **resultado que aconteceu de verdade**. No preço de imóveis, por exemplo, cada casa vendida tem área, quartos e bairro (entradas) e o preço da venda (resultado), e o peso da área sai de quanto ela explica os preços. Aqui há entradas de sobra para 5.570 municípios, mas nenhum dado público diz "entrar neste município deu certo". E o score não pode fazer esse papel: ele é calculado com os pesos escolhidos, e um modelo treinado para prevê-lo só devolveria esses mesmos pesos.

Testei um resultado aproximado que existe nos dados públicos: o crescimento de 2025 para 2026, previsto a partir dos pilares de 2025, com validação cruzada.

| Alvo (por 100 domicílios) | R² | Leitura |
|---|---|---|
| Novos acessos (Expandir / Converter) | 0,02 / −0,01 | os pilares não preveem o crescimento |
| Novos acessos de fibra (Expandir) | 0,004 | idem |
| Novos acessos de fibra da Vivo (Converter) | 0,31 | há sinal, mas com o sentido invertido |

**O 0,31 vem em boa parte da geografia.** A Vivo cresceu muito mais em São Paulo do que no resto do país (2,7 contra 0,7 novos acessos de fibra por 100 domicílios, em média). Deixando estados inteiros fora do treino, o R² cai para cerca de 0,04: o modelo aprende onde fica São Paulo, não uma regra que valha para outros estados.

No único alvo com sinal, a Vivo cresceu **onde já era forte**: pesos aprendidos dele puniriam o espaço de conversão, ou seja, mediriam a estratégia passada da Vivo, não a oportunidade. Com dados públicos, não há alvo que justifique pesos aprendidos: os pesos só podem ser **escolhidos e testados** (análise de sensibilidade). Dentro de uma operadora, o resultado existe (adesão depois que a rede chegou, receita e custo por casa, cancelamento), e com esse histórico os pesos poderiam ser aprendidos, lembrando que um modelo mede o que andou junto com o sucesso no passado, o que não é necessariamente a causa dele.

**Pesos definidos pelos dados: CRITIC.** Sem alvo, o app oferece, como opção, pesos tirados da estrutura dos próprios dados (`src/pesos.py`): peso = desvio-padrão do indicador × soma de (1 − correlação com os outros). Pesa mais o pilar que **varia mais** entre os municípios e que **repete menos** os outros. Antes do cálculo, cada indicador é tratado conforme a sua distribuição: log nos domicílios urbanos (assimetria de 16, o maior município tem 164 vezes a mediana) e na renda; densidade, HHI e participação da Vivo ficam como estão.

| Pilar | Padrão Expandir | CRITIC Expandir | Padrão Converter | CRITIC Converter |
|---|---|---|---|---|
| Demanda | 25% | 20,6% | 20% | 18,1% |
| Saturação | 30% | 28,4% | 20% | 19,2% |
| Poder aquisitivo | 30% | 29,0% | 20% | 21,1% |
| Concorrência | 15% | 21,9% | 20% | 17,0% |
| Espaço de conversão | – | – | 20% | 24,6% |

O CRITIC e os pesos iguais são alternativas para comparar, e os pesos personalizados deixam cada pessoa testar as suas prioridades.

### Alertas

Marcam, não excluem, com uma exceção: a possível sub-declaração tira o município do ranking do Expandir. Os cortes foram escolhidos pela distribuição dos dados (não vêm de uma fonte oficial) e ficam em um lugar só no código:

| Alerta | Regra | Municípios | Leitura |
|---|---|---|---|
| ⚠️ Queda forte em 12 meses | acessos caíram mais de 30% | 219 | a densidade baixa pode ser um provedor que fechou ou parou de declarar; no Expandir, o score usa a maior densidade entre hoje e 12 meses antes |
| 🔎 Provedor grande sumiu (só Expandir) | quem tinha 20% ou mais dos acessos do município não aparece em agosto nem em setembro de 2026, e nenhum outro ganhou 80% ou mais desse volume na saída | 74 | pode ter parado de declarar, fechado ou vendido a carteira; se ainda atende, a densidade real é maior e o município deveria estar mais abaixo. Não muda o score |
| ⚠️ Possível sub-declaração | menos de 1 acesso por 100 habitantes ou, no Expandir, menos de 10% da mediana do estado | 116 | provedores que não declaram à Anatel; no Expandir, o município fica fora do ranking |
| 🛰️ Satélite em área urbana | satélite em 20% ou mais dos acessos e menos de 30% de domicílios rurais | 234 | a rede fixa não chega bem: possível demanda reprimida (oportunidade) |
| ℹ️ Mercado já com fibra (só Expandir) | fibra em 80% ou mais dos acessos e contratos de pessoa física para 80% ou mais dos domicílios do Censo 2022 | 737 | o score pode ser alto pelos outros pilares, mas crescer ali é tirar clientes de quem já tem fibra, não conectar quem não tem |

---

## Dados

| Fonte | O que foi usado | Período |
|---|---|---|
| [Anatel: acessos de banda larga fixa](https://www.gov.br/anatel/pt-br/dados/dados-abertos) | Acessos por prestadora, município, meio de acesso (fibra, satélite...) e tipo de pessoa | 2025 e 2026 (janelas de jul a set) |
| [IBGE: estimativas de população](https://www.ibge.gov.br/estatisticas/sociais/populacao/9103-estimativas-de-populacao.html) | População por município (denominador da densidade) | 2026 |
| IBGE: Censo 2022 (API do SIDRA, tabelas 9922 e 10295) | Domicílios por situação urbana/rural e renda domiciliar per capita | 2022 |
| [Ipea: geobr](https://github.com/ipeaGIT/geobr) | Malha municipal do mapa (simplificada) | 2025 |

A chave entre todas as bases é o **código IBGE do município (7 dígitos)**. As bases cruzam em 100%: 5.571 municípios.

---

## Stack

**Python 3.11, DuckDB (SQL), pandas, Streamlit e Plotly.** O DuckDB roda SQL direto sobre os CSVs da Anatel (o ZIP tem ~1 GB), sem servidor de banco de dados, e grava o resultado em Parquet, um formato compacto que o app abre rápido. Por isso a limpeza, os indicadores e o score são SQL: cada passo é uma consulta que dá para ler, revisar e refazer. O pandas fica só nas bordas (planilha do IBGE, pesos CRITIC e app). O Streamlit faz o app inteiro em Python, com publicação gratuita no Streamlit Community Cloud, e o Plotly desenha o mapa direto do GeoJSON; geobr e geopandas só geram a malha, uma vez, e não entram no app. As versões ficam fixas no `requirements.txt` (o DuckDB na 1.5.6, a mesma do servidor MCP usado para consultar o banco), para que tudo rode igual em outra máquina.

---

## Limitações

- **Acesso não é cobertura.** Os dados mostram contratos de banda larga, não onde a rede chega.
- **A densidade deste projeto é por 100 habitantes.** A densidade oficial da Anatel é por 100 domicílios: as duas não se comparam diretamente.
- **Os dados são declarados pelas prestadoras.** Há provedores que não declaram (116 municípios com densidade baixa demais) e quedas que podem ser falha de envio (219 municípios). Os dois casos fazem o município parecer uma oportunidade maior do que é, e por isso têm alerta e tratamento no score do Expandir. O tratamento tem limites: se a queda foi real, o município perde pontos que merecia, e os cortes (1 acesso, 10% da mediana, 30% de queda) são escolhas. Quando a queda é menor que 30%, mas uma provedora grande sumiu, há só um alerta (74 municípios, caso de Pitanga/PR): a nota não muda, e os dados não dizem se ela fechou ou parou de declarar.
- **Alguns provedores declaram na cidade errada.** Há trocas entre cidades de nome parecido e municípios com mais contratos do que casas, como Marco/CE (16.018 contratos de pessoa física para 7.594 domicílios). O erro faz o município parecer cheio e cair no ranking; nenhum dos 100 primeiros do Expandir está nessa situação.
- **A mediana de 3 meses tem limites.** O último mês da janela (setembro de 2026) está incompleto, e para quem não o enviou a mediana vira o menor valor entre julho e agosto (0,23% dos acessos de 2026). Quedas que duram a janela inteira não são corrigidas.
- **A Anatel revisa a base depois de publicar.** Os números daqui usam a versão de 30/11/2026 (arquivo publicado em 02/12/2026). Na troca da versão anterior por esta, 19 dos 20 primeiros do Expandir continuaram, mas Juína/MT foi do 3º para o 12º lugar, porque uma provedora enviou com atraso. Uma revisão futura pode mudar posições de novo.
- **Anos diferentes.** Domicílios e renda são do Censo 2022; acessos e população, de 2026. "Domicílios sem banda larga" é uma aproximação: em 367 municípios os acessos já passam dos domicílios de 2022, e o indicador fica em zero.
- **O município é uma média:** a sede urbana e a área rural se misturam.
- **O score é compensatório:** um ponto forte compensa um fraco, e o modelo não trata combinações (exemplo em "Como ler o score"). Uma média geométrica penalizaria o desequilíbrio; fica como próximo passo.
- **Os pesos e os cortes dos alertas são escolhas**, testadas pela análise de sensibilidade, não verdades.
- **A malha do mapa é simplificada** para caber no navegador: há pequenas frestas nas divisas, visíveis só com zoom.
- **Boa Esperança do Norte/MT** (criado em 2025) fica sem score, por não existir no Censo 2022.

---

## Como rodar

Requer Python 3.11 ou mais novo. Os arquivos que o app usa (`data/gold/`) já estão no repositório: para só abrir o app, bastam os passos 1 e 3.

**1. Ambiente**

```bash
git clone https://github.com/josemcodes/brazil-broadband-radar.git
cd brazil-broadband-radar
python -m venv .venv
.venv\Scripts\activate          # Windows (no Linux/macOS: source .venv/bin/activate)
pip install -r requirements.txt
```

**2. Refazer os dados do zero (opcional)**

```bash
python -m src.download          # baixa as bases para data/raw/ (o ZIP da Anatel tem ~1 GB)
python -m src.build             # roda os SQL no DuckDB e gera data/gold/municipios.parquet
python -m src.malha             # gera data/gold/malha_municipios.geojson (uma vez)
python -m src.pesos             # gera data/gold/pesos_critic.json (pesos definidos pelos dados)
python -m src.checks            # roda as 44 checagens de qualidade
python -m src.sensibilidade     # análise de sensibilidade e explicação do 1º colocado
```

**3. App**

```bash
streamlit run app/streamlit_app.py
```

---

## Próximos passos

- **Modelo de penetração esperada (V2):** prever quanta internet um município deveria ter, dada a renda, os domicílios, o % rural e a região, sem nenhuma variável da Vivo, e usar "previsto − real" como espaço para crescer, explicado com SHAP. Avaliar a tabela 9936 do Censo 2022 (domicílios com internet) como referência independente para separar sub-declaração de falta real de internet.
- **Média geométrica** como cenário da análise de sensibilidade, para medir o efeito de penalizar municípios desequilibrados.
- **Malha com topologia compartilhada**, sem frestas nas divisas.
- **V3:** previsão de crescimento em 12 meses, cobertura 4G/5G, análise por setor censitário e perguntas em linguagem natural que viram SQL.

---

## Estrutura do repositório

```
brazil-broadband-radar/
├── app/
│   ├── streamlit_app.py      # o app
│   └── requirements.txt      # só o que o app usa (o deploy instala este)
├── .streamlit/config.toml    # tema (escuro, com acento violeta); esconde do visitante os detalhes de erro e as opções de desenvolvedor
├── sql/
│   ├── 01_clean.sql          # limpeza das bases (camada clean)
│   ├── 02_indicadores.sql    # mediana de 3 meses e indicadores por município
│   └── 03_score.sql          # modos, percentis, score, alertas e exportação
├── src/
│   ├── download.py           # baixa as bases para data/raw/
│   ├── build.py              # roda os SQL no DuckDB e gera data/gold/
│   ├── malha.py              # malha municipal simplificada para o mapa
│   ├── pesos.py              # pesos definidos pelos dados (CRITIC)
│   ├── checks.py             # 44 checagens de qualidade
│   └── sensibilidade.py      # análise de sensibilidade do score
├── data/
│   ├── raw/                  # dados brutos (fora do Git)
│   └── gold/                 # municipios.parquet, malha_municipios.geojson e pesos_critic.json
├── docs/notas_dados.md       # caderno do projeto: estado atual, decisões, medidas e histórico
├── requirements.txt
└── CLAUDE.md                 # instruções do projeto para o assistente de IA
```

---

## Como usei IA no projeto

**O que é meu e o que é da IA.** Este projeto foi feito com auxílio de IA, tanto nas sugestões quanto na implementação. A ideia é minha: a pergunta de negócio, o desenho da pipeline (raw → clean → gold → app, com o processamento em SQL), a escolha das fontes (Anatel e IBGE) e o score por pilares com os modos Expandir e Converter. A IA sugeriu refinamentos de método, como a mediana de 3 meses e os pesos CRITIC, e eu decidia com base nos números. A maior parte do código foi escrita pela IA, mas com níveis diferentes de domínio meu. Em SQL, Python, pandas e estatística, que eu já conhecia, eu lia, questionava e testava cada parte. DuckDB(Apesar de no final das contas ser SQL) e Streamlit eu não conhecia.

A IA utilizada foi principalmente o **Claude Code**, usado como par de programação com uma regra central, escrita no arquivo de instruções do projeto (`CLAUDE.md`): **eu precisava entender cada linha, não só ter código funcionando.** Na prática:

- **Um arquivo por vez.** Antes de cada arquivo, a IA explicava o que ele faz e por quê; eu confirmava antes de seguir. Os arquivos maiores (SQL, checagens, app) foram escritos em partes, cada uma testada antes da próxima.
- **Inspecionar antes de assumir e nunca inventar números.** Nenhum nome de coluna, separador ou resultado foi presumido: cada número deste README saiu de uma consulta ao banco, registrada em `docs/notas_dados.md`.
- **As decisões foram minhas, com evidência.** As escolhas de método (HHI por CNPJ, renda média, mediana de 3 meses, regra dos modos, pesos) foram apresentadas com os números que as sustentavam, e eu decidia. Testei o score com municípios que conheço (Itajubá, Maria da Fé e São Paulo), e o uso do app gerou mudanças: a busca escondia as cidades do modo Converter, os alertas eram pouco claros e o score, compensatório, precisava de explicação.

**Dois subagentes, só de leitura** (configurados em `.claude/agents/`):

- **`data-profiler`:** perfilou cada base nova antes de qualquer código depender dela (Anatel, IBGE, malha municipal). Na malha, por exemplo, ele mediu que o código do município vem como número decimal e que, depois de convertido para texto de 7 dígitos, os 5.571 municípios cruzam 100% com os dados do score.
- **`sql-reviewer`:** revisou cada arquivo SQL depois de escrito. Ele aponta problemas e explica o porquê, sem reescrever; as correções eram discutidas e feitas comigo. Exemplos do que ele pegou: uma data de referência errada zeraria os indicadores em silêncio (virou uma checagem), um valor nulo receberia o melhor percentil do ranking, e o arquivo do app podia ficar desatualizado sem ninguém perceber.

**MCP do DuckDB, só de leitura:** permitiu à IA consultar o banco diretamente para validar resultados (contagens, distribuições, casos extremos), sem poder alterá-lo. Quem escreve no banco é sempre o `src/build.py`.

**Erros da IA que a revisão pegou.** A IA também erra, e alguns erros não dão mensagem nenhuma: o resultado só sai errado. Três exemplos deste projeto:

- **Mediana que deixava passar um pico.** A primeira versão da mediana de 3 meses ignorava os meses não enviados, e um provedor que só declarou em agosto passava com o valor inteiro. Pego na conferência dos resultados: em Marco/CE, a regra "mês não enviado = 0" levou os acessos de 21.519 para 6.259. A Anatel depois revisou os dados: na versão de 30/11/2026, usada hoje, julho aparece com 21.506 acessos, agosto deixou de ser um pico isolado e a mediana volta a 21.514. A regra estava certa para o dado da época. O número novo também é estranho (há mais contratos do que casas), e o caso mostra que a base muda depois de publicada.
- **Nulo que virava zero.** A função `greatest` do SQL ignora valores nulos, e um município sem dado do Censo apareceria com "0 domicílios sem banda larga" em vez de "sem dado". Pego numa consulta de teste e corrigido com uma condição explícita.
- **Código que só rodava numa versão mais nova do Python.** Duas vezes a IA escreveu um recurso do Python 3.12 num projeto que exige rodar no 3.11. Pego na revisão e reescrito de forma compatível. Um terceiro caso, no app, passou pela revisão: o app não abria no 3.11. Só apareceu numa auditoria posterior, ao compilar os arquivos nessa versão, e foi corrigido.

---

## Autor

**José Rezek**, estudante de Análise e Desenvolvimento de Sistemas, com foco em dados e IA aplicada.

<!-- Links de contato (LinkedIn etc.) a incluir -->

---

## Aviso

Este é um **estudo de caso independente, feito apenas com dados públicos** (Anatel, IBGE e Ipea), agregados por município. A Vivo foi escolhida como operadora de referência para dar um contexto de negócio às análises; o projeto **não tem vínculo com a Vivo nem com a Telefônica Brasil**, não usa dados internos de nenhuma empresa e não representa a posição ou a estratégia de nenhuma delas. Os resultados dependem das escolhas de método e das limitações descritas acima.
