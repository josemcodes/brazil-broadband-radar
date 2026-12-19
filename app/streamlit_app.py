"""Radar de Conectividade: app em Streamlit.

Uso, a partir da raiz do projeto e com o venv ativo:
    streamlit run app/streamlit_app.py

Lê só os arquivos de data/gold/ (gerados por python -m src.build e
python -m src.malha). Não lê o banco DuckDB nem os dados brutos.

Modelo de execução do Streamlit: o script inteiro roda de novo, de cima a baixo,
a cada interação (mexer num controle, trocar o modo). Por isso a leitura dos
arquivos fica em funções com @st.cache_data: na primeira execução elas leem o
disco; nas seguintes, devolvem o resultado guardado na memória.
"""

import json
import math
import sys
import traceback
from functools import partial
from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
GOLD_PARQUET = ROOT / "data" / "gold" / "municipios.parquet"
GOLD_MALHA = ROOT / "data" / "gold" / "malha_municipios.geojson"  # gerado por python -m src.malha
GOLD_PESOS = ROOT / "data" / "gold" / "pesos_critic.json"         # gerado por python -m src.pesos

# Tamanho do quadro do mapa, para calcular o zoom que enquadra a área. A altura é a
# definida no layout; a largura é uma estimativa da coluna da direita numa tela comum
# (o Python não sabe a largura real da tela do navegador).
ALTURA_MAPA_PX = 520
LARGURA_MAPA_PX = 600

# Escala de cor do mapa: 4 faixas fixas de score, do lavanda claro (fraco) ao roxo
# profundo (ótimo). Quanto mais escuro o roxo, maior a oportunidade. Cores, nomes e
# limites escolhidos pelo José. Faixas, e não um degradê contínuo: cada cor tem um
# significado que se lê na legenda. As faixas não têm o mesmo tamanho: "Ótimo" (80 a
# 100) é seletivo de propósito (29 municípios no Expandir e 2 no Converter).
FAIXAS_MAPA = [  # (início, fim, cor, nome da faixa)
    (0, 35, "#E8DDF3", "Fraco"),
    (35, 60, "#A77ACB", "Regular"),
    (60, 80, "#7136A8", "Bom"),
    (80, 100, "#3D146B", "Ótimo"),
]
# No Plotly, uma escala em degraus repete cada cor no início e no fim da sua faixa
# (posições de 0 a 1 = score ÷ 100), sem transição entre uma faixa e a seguinte.
ESCALA_MAPA = [[pos / 100, cor] for ini, fim, cor, _ in FAIXAS_MAPA for pos in (ini, fim)]

# Pilar -> (coluna de percentil no arquivo gold, rótulo no app).
PILARES = {
    "demanda": ("p_demanda", "Demanda: domicílios urbanos"),
    "saturacao": ("p_saturacao", "Saturação: densidade baixa"),
    "renda": ("p_renda", "Poder aquisitivo: renda"),
    "concorrencia": ("p_concorrencia", "Concorrência: mercado pulverizado"),
    "conversao": ("p_espaco_conversao", "Espaço de conversão: Vivo com pouca participação"),
}
PILARES_POR_MODO = {
    "Expandir": ["demanda", "saturacao", "renda", "concorrencia"],
    "Converter": ["demanda", "saturacao", "renda", "concorrencia", "conversao"],
}
# Texto que aparece ao passar o mouse no ícone "?" de cada peso (parâmetro help).
AJUDA_PILAR = {
    "demanda": (
        "Tamanho do mercado: número de domicílios urbanos (Censo 2022). "
        "Mais domicílios = mais clientes possíveis = melhor."
    ),
    "saturacao": (
        "Quanto falta conectar: acessos de banda larga por 100 habitantes. "
        "Densidade baixa = mais gente sem internet fixa = melhor."
    ),
    "renda": (
        "Quem pode pagar: renda domiciliar per capita média (Censo 2022). "
        "Mais renda = melhor."
    ),
    "concorrencia": (
        "Quão dominado é o mercado: HHI, de 0 (muitos concorrentes pequenos) a 10.000 (monopólio). "
        "Mercado pulverizado (HHI baixo) = mais fácil entrar ou ganhar clientes = melhor."
    ),
    "conversao": (
        "Só no Converter: participação da Vivo nos acessos do município. "
        "Participação baixa = a rede já existe e há muitos clientes para conquistar = melhor."
    ),
}
DESCRICAO_MODO = {
    "Expandir": "Municípios onde a Vivo **não tem rede de fibra**: onde vale a pena chegar?",
    "Converter": "Municípios onde a Vivo **já tem rede de fibra**: onde dá para ganhar mais clientes?",
}


def versao_do_arquivo(caminho: Path) -> int | None:
    """Data de modificação do arquivo (em nanossegundos), ou None se ele não existir."""
    return caminho.stat().st_mtime_ns if caminho.exists() else None


# O argumento versao não é usado dentro da função: ele só entra na chave do cache.
# Sem ele, um servidor que já estava no ar continua devolvendo o Parquet antigo
# depois de um push com dados novos (o código da função não mudou, então o cache
# acha que o resultado é o mesmo). Foi o que derrubou o app no ar quando o gold
# ganhou a coluna alerta_mercado_com_fibra (KeyError). max_entries=2: a versão
# atual e, no máximo, a anterior ficam na memória.
@st.cache_data(max_entries=2)
def carregar_municipios(versao: int | None) -> pd.DataFrame:
    """Lê o arquivo gold do score. Fica em cache até o arquivo mudar."""
    return pd.read_parquet(GOLD_PARQUET)


@st.cache_data
def carregar_malha() -> dict:
    """Lê o GeoJSON dos municípios (~8 MB). Em cache, como o Parquet."""
    with open(GOLD_MALHA, encoding="utf-8") as arquivo:
        return json.load(arquivo)


# max_entries=64: guarda só os 64 recortes usados mais recentemente. Sem limite, cada
# município localizado criaria uma entrada nova, e num app público a memória do
# servidor cresceria sem parar. As combinações de modo e UF (no máximo 56) cabem.
@st.cache_data(max_entries=64)
def malha_e_enquadramento(codigos: tuple[str, ...]) -> tuple[dict, dict, float]:
    """Recorta a malha nos municípios pedidos e calcula o centro e o zoom do mapa.

    Mandar só os municípios que aparecem deixa o mapa mais leve: o navegador recebe
    o GeoJSON inteiro a cada atualização. O argumento é uma tupla (e não uma lista)
    porque o cache precisa de argumentos imutáveis para guardar o resultado: a mesma
    combinação de modo e UF não é recortada de novo.
    """
    alvo = set(codigos)
    features = [f for f in carregar_malha()["features"] if f["properties"]["cod_ibge"] in alvo]

    # Caixa que contém todos os contornos (menor e maior longitude e latitude).
    # Polygon tem uma lista de anéis; MultiPolygon, uma lista de polígonos.
    lons, lats = [], []
    for f in features:
        geometria = f["geometry"]
        poligonos = geometria["coordinates"] if geometria["type"] == "MultiPolygon" else [geometria["coordinates"]]
        for poligono in poligonos:
            for anel in poligono:
                for lon, lat in anel:
                    lons.append(lon)
                    lats.append(lat)
    centro = {"lon": (min(lons) + max(lons)) / 2, "lat": (min(lats) + max(lats)) / 2}
    # Zoom que faz a caixa caber no quadro do mapa. No mapa de fundo (MapLibre), o
    # mundo inteiro tem 512 px de largura no zoom 0 e dobra a cada nível: no zoom z,
    # 360° de longitude ocupam 512 × 2^z px. A latitude usa a projeção de Mercator, em
    # que o mundo inteiro tem 2π de altura (em radianos de Mercator).
    # Calcula o zoom que cabe na largura e o que cabe na altura e fica com o menor;
    # o −0,15 é uma folga para as bordas não encostarem no quadro.
    def mercator(lat: float) -> float:
        return math.log(math.tan(math.pi / 4 + math.radians(lat) / 2))

    largura_lon = max(max(lons) - min(lons), 0.01)
    altura_merc = max(mercator(max(lats)) - mercator(min(lats)), 0.0002)
    zoom_largura = math.log2(LARGURA_MAPA_PX * 360 / (512 * largura_lon))
    zoom_altura = math.log2(ALTURA_MAPA_PX * 2 * math.pi / (512 * altura_merc))
    zoom = min(zoom_largura, zoom_altura) - 0.15
    return {"type": "FeatureCollection", "features": features}, centro, zoom


def recalcular_score(df: pd.DataFrame, modo: str, pesos: dict[str, float]) -> pd.DataFrame:
    """Score com os pesos escolhidos: média ponderada dos percentis × 100.

    É a mesma fórmula do sql/03_score.sql; com pesos iguais, dá o score padrão
    (o src/checks.py confere a fórmula). Os percentis já estão no arquivo gold,
    calculados dentro de cada modo: o app só refaz a média.
    """
    d = df[df["modo"] == modo].copy()
    soma_pesos = sum(pesos.values())
    d["score_app"] = 100 * sum(peso * d[PILARES[p][0]] for p, peso in pesos.items()) / soma_pesos
    # Posição nacional dentro do modo (1 = melhor). method="min": empates dividem a
    # mesma posição, como o RANK do SQL.
    d["posicao_app"] = d["score_app"].rank(ascending=False, method="min").astype(int)
    return d.sort_values(["posicao_app", "nome_municipio"])


PESO_PADRAO = 1.0
PESO_MAXIMO = 5.0


def copiar_valor(origem: str, destino: str) -> None:
    """Callback: copia o valor de um controle para outro (controle deslizante <-> caixa).

    Cada pilar tem dois controles para o mesmo peso. O st.session_state guarda o
    valor de cada controle pela sua key; quando um muda, este callback roda ANTES
    da nova execução do script e iguala o outro, para os dois mostrarem o mesmo número.
    Mexer à mão num peso troca o conjunto para "Personalizados".
    """
    st.session_state[destino] = st.session_state[origem]
    st.session_state["conjunto_pesos"] = CONJUNTO_PERSONALIZADO


# Conjuntos de pesos que o usuário pode escolher na barra lateral.
CONJUNTO_IGUAIS = "Iguais (padrão)"
CONJUNTO_CRITIC = "Definidos pelos dados (CRITIC)"
CONJUNTO_PERSONALIZADO = "Personalizados"


@st.cache_data(max_entries=2)
def carregar_pesos_critic(versao: int | None) -> dict | None:
    """Lê os pesos CRITIC (gerados por python -m src.pesos). None se o arquivo não existir.

    versao só entra na chave do cache, como em carregar_municipios."""
    if not GOLD_PESOS.exists():
        return None
    with open(GOLD_PESOS, encoding="utf-8") as arquivo:
        return json.load(arquivo)


def pesos_do_conjunto(conjunto: str, modo: str) -> dict[str, float]:
    """Valores dos controles para um conjunto, na escala dos controles (iguais = 1,00 cada).

    Os pesos CRITIC somam 1 (ex.: 0,206 + 0,287 + 0,288 + 0,220). Multiplicados pelo
    número de pilares, ficam na mesma escala dos pesos iguais (0,82 / 1,15 / 1,15 / 0,88
    contra 1,00 cada), e o controle de 0 a 5 continua fazendo sentido. Os controles têm
    passo de 0,01, por isso o valor é arredondado: o peso efetivo pode diferir do JSON em
    até cerca de 0,1 ponto percentual.
    """
    pilares = PILARES_POR_MODO[modo]
    if conjunto == CONJUNTO_CRITIC:
        critic = carregar_pesos_critic(versao_do_arquivo(GOLD_PESOS))[modo]
        return {p: round(critic[p] * len(pilares), 2) for p in pilares}
    return {p: PESO_PADRAO for p in pilares}


def aplicar_pesos(valores: dict[str, float]) -> None:
    """Escreve os valores nos dois controles de cada pilar (deslizante e caixa)."""
    for p, valor in valores.items():
        st.session_state[f"peso_{p}"] = valor
        st.session_state[f"caixa_{p}"] = valor


INTERVALO_PADRAO = (1, 30)


def intervalo_da_barra(chave: str) -> None:
    """Callback: a barra de intervalo mudou; copia o início e o fim para as caixas."""
    inicio, fim = st.session_state[f"barra_{chave}"]
    st.session_state[f"de_{chave}"] = inicio
    st.session_state[f"ate_{chave}"] = fim


def intervalo_das_caixas(chave: str) -> None:
    """Callback: uma das caixas mudou; atualiza a barra. Se o início passar do fim, troca os dois."""
    inicio, fim = st.session_state[f"de_{chave}"], st.session_state[f"ate_{chave}"]
    if inicio > fim:
        inicio, fim = fim, inicio
        st.session_state[f"de_{chave}"], st.session_state[f"ate_{chave}"] = inicio, fim
    st.session_state[f"barra_{chave}"] = (inicio, fim)



TODAS_UFS = "Brasil (todas)"

# Para a ficha: pilar -> (indicador, coluna com o valor, sentido, formato).
INDICADOR_DO_PILAR = {
    "demanda": ("Domicílios urbanos", "domicilios_urbanos", "maior é melhor", "{:,.0f}"),
    "saturacao": ("Densidade (acessos/100 hab.)", "densidade", "menor é melhor", "{:.1f}"),
    "renda": ("Renda per capita média (R$)", "renda_pc_media", "maior é melhor", "{:,.0f}"),
    "concorrencia": ("HHI (0 a 10.000)", "hhi", "menor é melhor", "{:,.0f}"),
    "conversao": ("Participação da Vivo", "part_vivo", "menor é melhor", "{:.1%}"),
}
# Coluna do alerta -> (ícone, título curto, explicação). Usado na tabela, na legenda
# abaixo dela e na ficha, para o mesmo alerta ter sempre o mesmo nome.
EXPLICACAO_ALERTA = {
    "alerta_queda_12m": (
        "⚠️",
        "Queda forte em 12 meses",
        "Os acessos caíram mais de 30% em um ano. Pode ser real (um provedor fechou) ou um provedor "
        "que parou de declarar à Anatel. Nos dois casos a densidade cai e o município sobe no score: "
        "confira antes de acreditar na oportunidade.",
    ),
    "alerta_sub_declaracao": (
        "⚠️",
        "Possível sub-declaração",
        "Menos de 1 acesso por 100 habitantes. Provavelmente há provedores que não declaram à Anatel, "
        "e o espaço para crescer parece maior do que é.",
    ),
    "alerta_satelite_urbano": (
        "🛰️",
        "Satélite em área urbana",
        "Pelo menos 20% dos acessos são por satélite num município majoritariamente urbano. Sugere "
        "que a rede fixa não chega bem: possível demanda reprimida (uma oportunidade).",
    ),
    # Só no Expandir (03_score.sql). Não é falha de dado: é sobre o tipo de crescimento.
    "alerta_mercado_com_fibra": (
        "ℹ️",
        "Mercado já com fibra",
        "Há contratos de banda larga de pessoa física para pelo menos 8 em cada 10 domicílios (Censo "
        "2022) e pelo menos 80% dos acessos já são por fibra. O score pode ser alto pelos outros pilares, mas crescer aqui é tirar clientes "
        "de quem já tem rede moderna, não conectar quem ainda não tem.",
    ),
}


def br(texto: str) -> str:
    """Troca a notação americana pela brasileira: 11,926.5 -> 11.926,5."""
    return texto.replace(",", "_").replace(".", ",").replace("_", ".")


def ir_para(modo: str) -> None:
    """Callback dos botões da busca: troca o modo e limpa o filtro de UF.

    Escreve direto nas keys dos controles ("modo" e "uf"). Isso só é permitido num
    callback, que roda antes da nova execução: depois que o controle já foi
    desenhado na execução atual, o Streamlit não deixa mudar o valor dele.
    """
    st.session_state["modo"] = modo
    st.session_state["uf"] = TODAS_UFS


def localizar_clicado(chave: str, rotulos: list[str]) -> None:
    """Callback do clique numa célula do ranking ou num município do mapa.

    Faz o mesmo que escolher o município na busca: escreve o rótulo ("Nome/UF") na
    key "busca". Como em ir_para, isso só é permitido num callback. `chave` é a key
    da tabela ou do mapa, onde o Streamlit guarda o que foi clicado; `rotulos` são os
    rótulos na ordem das linhas da tabela ou dos municípios do mapa.
    """
    selecao = st.session_state[chave].selection
    if "points" in selecao:     # mapa: só a camada 0 (a dos municípios; a 1 é o contorno)
        posicoes = [p["point_index"] for p in selecao["points"] if p.get("curve_number") == 0]
    else:                       # tabela: a linha da célula clicada, em (linha, coluna)
        posicoes = [celula[0] for celula in selecao["cells"]]
    # Clicar de novo no que já estava marcado desmarca: a lista vem vazia e a busca fica como está.
    if posicoes:
        st.session_state["busca"] = rotulos[posicoes[0]]


# Para o resumo da ficha: o que cada pilar quer dizer quando é forte ou fraco.
# {valor} e {mediana} são trocados pelos números do município e do modo.
FRASE_PILAR = {
    "demanda": ("mercado grande ({valor} domicílios urbanos, contra {mediana} na mediana do modo)",
                "mercado pequeno ({valor} domicílios urbanos, contra {mediana} na mediana do modo)"),
    "saturacao": ("muita gente ainda sem internet fixa ({valor} acessos por 100 habitantes, contra {mediana})",
                  "mercado já bem conectado ({valor} acessos por 100 habitantes, contra {mediana})"),
    "renda": ("renda acima da maioria (R$ {valor} per capita, contra R$ {mediana})",
              "renda abaixo da maioria (R$ {valor} per capita, contra R$ {mediana})"),
    # Concorrência: o percentil só diz "menos concentrado que a maioria do modo", e não
    # "pulverizado": a mediana do Expandir é 4.308, e muita cidade "forte" aqui ainda é
    # dominada por duas prestadoras (São Lourenço do Oeste/SC: HHI 3.173, duas com 77%).
    # {equivalente} = 10.000 ÷ HHI: em quantas prestadoras do mesmo tamanho o mercado
    # estaria dividido para dar esse HHI (conta exata, sem corte externo).
    "concorrencia": ("mercado menos concentrado que a maioria do modo (HHI {valor}, contra {mediana}: "
                     "{equivalente})",
                     "mercado mais concentrado que a maioria do modo (HHI {valor}, contra {mediana}: "
                     "{equivalente})"),
    "conversao": ("a Vivo tem pouca participação ({valor}, contra {mediana}): muitos clientes a conquistar",
                  "a Vivo já tem boa parte do mercado ({valor}, contra {mediana})"),
}
FORTE, FRACO = 0.7, 0.3  # percentil a partir do qual um pilar conta como ponto forte / fraco


def resumo_municipio(linha: pd.Series, modo: str, pesos: dict[str, float], do_modo: pd.DataFrame) -> str:
    """Escreve, com regras fixas, um resumo do score do município em linguagem simples.

    Não usa IA: monta frases a partir dos percentis. Pilar com percentil >= 0,7 é ponto
    forte (melhor que 70% do modo); <= 0,3, ponto fraco. Pilares com peso 0 ficam de fora.
    """
    n_modo = len(do_modo)
    posicao = linha["posicao_app"]
    metade_de_cima = posicao <= n_modo / 2
    # "Entre os X% melhores" só faz sentido na metade de cima; na de baixo, o último
    # colocado apareceria como "entre os 100% melhores". Lá, conta-se a partir do fim.
    if metade_de_cima:
        faixa = f"está entre os **{math.ceil(100 * posicao / n_modo)}% melhores**"
    else:
        faixa = f"está entre os **{math.ceil(100 * (n_modo - posicao + 1) / n_modo)}% piores**"
    score_txt = br(format(linha["score_app"], ".1f"))
    partes = [f"**Score {score_txt}**, {posicao}º de {n_modo} no modo {modo}: {faixa}."]

    fortes, fracos = [], []
    for p, peso in pesos.items():
        if peso == 0:
            continue
        _, coluna, _, fmt = INDICADOR_DO_PILAR[p]
        valores = {"valor": br(fmt.format(linha[coluna])), "mediana": br(fmt.format(do_modo[coluna].median()))}
        if p == "concorrencia":
            n_iguais = math.floor(10_000 / linha["hhi"] + 0.5)
            valores["equivalente"] = (
                "praticamente uma prestadora só" if n_iguais <= 1
                else f"como se {n_iguais} prestadoras do mesmo tamanho dividissem o mercado"
            )
        percentil = linha[PILARES[p][0]]
        if percentil >= FORTE:
            fortes.append(FRASE_PILAR[p][0].format(**valores))
        elif percentil <= FRACO:
            fracos.append(FRASE_PILAR[p][1].format(**valores))
    if fortes:
        partes.append("**A favor:** " + "; ".join(fortes) + ".")
    if fracos:
        partes.append("**Contra:** " + "; ".join(fracos) + ".")
    if not fortes and not fracos:
        partes.append("Nenhum pilar se destaca: o município fica perto do meio do modo em todos.")

    # Tipo de oportunidade, pela saturação: o pilar que diz se há casas a conectar.
    # Só na metade de cima do modo: no fim do ranking, falar em "a oportunidade é..."
    # sugeriria uma oportunidade que o score diz que não é forte.
    p_sat = linha["p_saturacao"]
    usa_saturacao = pesos.get("saturacao", 0) > 0
    if usa_saturacao and metade_de_cima and p_sat <= FRACO:
        partes.append("**Leitura:** com o mercado já bem conectado, a oportunidade é mais de "
                      "**ganhar clientes de outras prestadoras** do que de conectar casas novas.")
    elif usa_saturacao and metade_de_cima and p_sat >= FORTE:
        partes.append("**Leitura:** há muitas casas ainda sem internet fixa: a oportunidade é de "
                      "**conectar quem ainda não tem**.")
    elif usa_saturacao and not metade_de_cima and p_sat >= FORTE:
        partes.append("**Leitura:** há muitas casas ainda sem internet fixa, mas os outros pilares "
                      "deixam o município na metade de baixo do modo.")
    elif not metade_de_cima:
        partes.append("**Leitura:** o município está na metade de baixo do modo: não é uma das "
                      "oportunidades fortes com os pesos atuais.")

    if texto_alertas(linha):
        partes.append("Confira os alertas acima antes de agir.")
    return "\n\n".join(partes)


def texto_alertas(linha: pd.Series) -> str:
    """Junta os alertas de um município numa frase curta para a tabela."""
    # Mesmos títulos e ícones da ficha, do README e da legenda abaixo da tabela.
    return "; ".join(
        f"{icone} {titulo}"
        for coluna, (icone, titulo, _) in EXPLICACAO_ALERTA.items()
        if linha[coluna]
    )


# -----------------------------------------------------------------------------
# Página
# -----------------------------------------------------------------------------
st.set_page_config(page_title="Radar de Conectividade", layout="wide")


def desenhar_pagina() -> None:
    """Desenha a página inteira (menos o rodapé). Roda dentro do try/except logo abaixo."""
    if not GOLD_PARQUET.exists():
        st.error("Arquivo data/gold/municipios.parquet não encontrado. Rode antes: python -m src.build")
        st.stop()

    municipios = carregar_municipios(versao_do_arquivo(GOLD_PARQUET))
    mes_ref = pd.Timestamp(municipios["mes_ref"].iloc[0])

    # --- Barra lateral: modo, UF e pesos -----------------------------------------
    with st.sidebar:
        st.header("Filtros")
        # key="modo" e key="uf": os botões da busca de município escrevem nessas keys.
        modo = st.radio(
            "Modo de decisão", list(PILARES_POR_MODO), horizontal=True, key="modo",
            help=(
                "**Expandir:** municípios onde a Vivo ainda não tem rede de fibra. Mostra onde vale a pena "
                "construir rede e chegar: muitos domicílios, pouca gente conectada, renda e mercado pouco dominado.\n\n"
                "**Converter:** municípios onde a Vivo já tem rede de fibra (100 ou mais acessos de fibra). "
                "Mostra onde dá para ganhar mais clientes com a rede que já existe: além dos mesmos critérios, "
                "pesa a participação da Vivo (quanto menor, mais espaço).\n\n"
                "Cada município está em um modo só, e o score de um modo não se compara com o do outro."
            ),
        )
        st.caption(DESCRICAO_MODO[modo])

        ufs = sorted(municipios["uf"].unique())
        uf = st.selectbox("UF", [TODAS_UFS] + ufs, key="uf")

        st.subheader("Peso de cada pilar")

        # Conjunto de pesos: iguais (o padrão), CRITIC (definidos pelos dados) ou
        # personalizados (o que o usuário ajustar). Se o JSON do CRITIC não existir, a
        # opção some e um aviso explica como gerá-lo.
        tem_critic = carregar_pesos_critic(versao_do_arquivo(GOLD_PESOS)) is not None
        conjuntos = [CONJUNTO_IGUAIS] + ([CONJUNTO_CRITIC] if tem_critic else []) + [CONJUNTO_PERSONALIZADO]
        st.session_state.setdefault("conjunto_pesos", CONJUNTO_IGUAIS)
        if st.session_state["conjunto_pesos"] not in conjuntos:   # ex.: o JSON sumiu depois de escolhido
            st.session_state["conjunto_pesos"] = CONJUNTO_IGUAIS
        conjunto = st.radio(
            "Conjunto de pesos", conjuntos, key="conjunto_pesos",
            help=(
                "**Iguais (padrão):** todos os pilares pesam o mesmo. É o ponto de partida neutro, "
                "sem supor que um pilar importa mais, e a base de comparação do README e da análise "
                "de sensibilidade.\n\n"
                "**Definidos pelos dados (CRITIC):** uma ponderação **estrutural**, calculada só a "
                "partir de como os indicadores se distribuem entre os municípios. Pesa mais o pilar "
                "que combina duas coisas: **dispersão** (varia mais, então ajuda a separar os "
                "municípios) e **não redundância** (repete pouco os outros pilares, então traz "
                "informação nova).\n\n"
                "**Não é um modelo preditivo:** não prevê demanda, crescimento nem conversão de "
                "clientes, e não diz qual pilar \"importa mais\" para o negócio. Não há, nos dados "
                "públicos, um resultado observado que permita treinar um modelo assim.\n\n"
                "**Personalizados:** mexer em qualquer peso abaixo leva para cá."
            ),
        )
        if not tem_critic:
            st.caption("Pesos CRITIC indisponíveis: rode python -m src.pesos.")

        # Iguais e CRITIC definem os controles. Isto roda ANTES de os controles serem
        # desenhados, então pode escrever no session_state; e roda a cada execução, para
        # que, ao trocar de modo, os controles recebam os pesos daquele modo.
        if conjunto != CONJUNTO_PERSONALIZADO:
            aplicar_pesos(pesos_do_conjunto(conjunto, modo))

        st.caption(
            "Arraste ou digite o peso (de 0 a 5, com 2 casas). Peso 0 tira o pilar do score."
        )
        pesos = {}
        for p in PILARES_POR_MODO[modo]:
            # Valor inicial pelo session_state (e não pelo argumento value=), porque o
            # mesmo peso é escrito por dois controles e pelo seletor de conjunto.
            st.session_state.setdefault(f"peso_{p}", PESO_PADRAO)
            st.session_state.setdefault(f"caixa_{p}", PESO_PADRAO)
            st.slider(
                PILARES[p][1], min_value=0.0, max_value=PESO_MAXIMO, step=0.01,
                key=f"peso_{p}", on_change=copiar_valor, args=(f"peso_{p}", f"caixa_{p}"),
                help=AJUDA_PILAR[p],   # ícone "?" ao lado do nome: o texto aparece ao passar o mouse
            )
            st.number_input(
                f"Peso exato: {PILARES[p][1]}", min_value=0.0, max_value=PESO_MAXIMO, step=0.01,
                format="%.2f", key=f"caixa_{p}", on_change=copiar_valor, args=(f"caixa_{p}", f"peso_{p}"),
                label_visibility="collapsed",   # o rótulo já aparece no controle de cima
            )
            pesos[p] = st.session_state[f"peso_{p}"]

        # Intervalo do ranking: uma barra com duas pontas (início e fim) e, embaixo, duas
        # caixas para digitar. O máximo é o número de municípios da lista atual (modo e UF),
        # por isso cada combinação de modo e UF tem as suas keys: trocar para uma lista menor
        # não deixa um valor antigo fora do limite.
        st.subheader("Intervalo do ranking")
        n_lista = int(((municipios["modo"] == modo) & ((municipios["uf"] == uf) | (uf == TODAS_UFS))).sum())
        chave = f"{modo}_{uf}"
        if n_lista <= 1:
            intervalo = (1, max(n_lista, 1))   # com 1 município só, a barra não tem o que escolher
        else:
            padrao = (INTERVALO_PADRAO[0], min(INTERVALO_PADRAO[1], n_lista))
            st.session_state.setdefault(f"barra_{chave}", padrao)
            st.session_state.setdefault(f"de_{chave}", padrao[0])
            st.session_state.setdefault(f"ate_{chave}", padrao[1])
            st.slider(
                "Posições na lista", min_value=1, max_value=n_lista, key=f"barra_{chave}",
                on_change=intervalo_da_barra, args=(chave,),
                help="Arraste as duas pontas para escolher do 1º ao último da lista. Para um "
                "intervalo exato, digite nas caixas abaixo.",
            )
            st.caption("Defina seu intervalo")
            caixa_de, caixa_ate = st.columns(2)
            caixa_de.number_input(
                "De", min_value=1, max_value=n_lista, step=1, key=f"de_{chave}",
                on_change=intervalo_das_caixas, args=(chave,),
            )
            caixa_ate.number_input(
                "Até", min_value=1, max_value=n_lista, step=1, key=f"ate_{chave}",
                on_change=intervalo_das_caixas, args=(chave,),
            )
            intervalo = st.session_state[f"barra_{chave}"]

    if sum(pesos.values()) == 0:
        st.warning("Todos os pesos estão em 0: escolha pelo menos um pilar.")
        st.stop()

    ranking = recalcular_score(municipios, modo, pesos)
    if uf != TODAS_UFS:
        # O score e a posição continuam nacionais (comparando com todo o modo);
        # o filtro só escolhe quais municípios aparecem.
        ranking = ranking[ranking["uf"] == uf]

    # --- Cabeçalho ----------------------------------------------------------------
    st.title("Radar de Conectividade")
    st.markdown(
        "Estudo de caso, com dados públicos, sobre onde a banda larga fixa tem espaço para crescer "
        "nos municípios brasileiros. Operadora de referência: Vivo. "
        f"Dados da Anatel (mediana de 3 meses em torno de {mes_ref:%m/%Y}), do IBGE e do Ipea."
    )
    # Selos com o contexto da tela (modo, UF e data dos dados), lado a lado. A frase do modo
    # continua logo abaixo: no celular a barra lateral fica fechada, e ela é a explicação.
    with st.container(horizontal=True, gap="xsmall"):
        st.badge(f"Modo {modo}", icon=":material/radar:", color="violet")
        st.badge("Brasil (todas as UFs)" if uf == TODAS_UFS else f"UF: {uf}", icon=":material/location_on:", color="gray")
        st.badge(f"Anatel {mes_ref:%m/%Y}", icon=":material/calendar_month:", color="gray")
    st.markdown(DESCRICAO_MODO[modo])

    peso_total = sum(pesos.values())
    st.caption(
        f"Pesos: {conjunto}. Peso efetivo: "
        + " · ".join(f"{PILARES[p][1].split(':')[0]} {br(f'{peso / peso_total:.1%}')}" for p, peso in pesos.items())
        + ". O score vai de 0 a 100 e só compara municípios do mesmo modo."
    )

    # --- Localizar município --------------------------------------------------------
    # O selectbox do Streamlit aceita digitar para filtrar a lista. As opções são TODOS
    # os 5.571 municípios, de qualquer modo: 263 das 338 cidades com 100 mil habitantes
    # ou mais estão no Converter, e listar só o modo atual esconderia quase todas as
    # cidades grandes de quem está no Expandir. O rótulo leva a UF porque há nomes
    # repetidos entre estados (ex.: há um Bom Jesus em 5 UFs: PB, PI, RN, RS e SC).
    # key="busca": a escolha continua valendo depois que um botão troca o modo.
    rotulos = (municipios["nome_municipio"] + "/" + municipios["uf"]).tolist()
    codigo_por_rotulo = dict(zip(rotulos, municipios["cod_ibge"]))
    escolha = st.selectbox(
        "Localizar município", sorted(rotulos), index=None, key="busca",
        placeholder="Digite o nome do município para ver a posição dele e localizá-lo no mapa",
    )
    selecionado = None
    if escolha is not None:
        municipio = municipios[municipios["cod_ibge"] == codigo_por_rotulo[escolha]].iloc[0]
        if municipio["modo"] == "Sem dados":
            st.info(
                f"{escolha} não tem score: faltam dados do Censo 2022 (o município foi criado em 2025), "
                "então não há domicílios nem renda para calcular os pilares."
            )
        elif municipio["modo"] != modo:
            motivo = "a Vivo tem rede de fibra lá" if municipio["modo"] == "Converter" else "a Vivo não tem rede de fibra lá"
            st.info(f"{escolha} está no modo **{municipio['modo']}** ({motivo}).")
            st.button(f"Ver no modo {municipio['modo']}", on_click=ir_para, args=(municipio["modo"],))
        elif uf != TODAS_UFS and municipio["uf"] != uf:
            st.info(f"{escolha} fica fora da UF filtrada ({uf}).")
            st.button("Ver no Brasil todo", on_click=ir_para, args=(modo,))
        else:
            selecionado = ranking[ranking["cod_ibge"] == municipio["cod_ibge"]].iloc[0]
            c1, c2, c3 = st.columns(3)
            # border=True: cada número num cartão com borda, como os indicadores da ficha.
            c1.metric("Posição no modo", f"{selecionado['posicao_app']}º de {(municipios['modo'] == modo).sum()}", border=True)
            c2.metric("Score", f"{selecionado['score_app']:.1f}".replace(".", ","), border=True)
            c3.metric("Alertas", texto_alertas(selecionado) or "Nenhum", border=True)

    # --- Ranking e mapa, lado a lado ------------------------------------------------------
    # Em telas largas, o ranking fica à esquerda e o mapa à direita, ocupando a largura que
    # sobrava ao lado da tabela. Em telas estreitas (celular), o Streamlit empilha as colunas.
    ALTURA_BLOCO = ALTURA_MAPA_PX  # mesma altura para a tabela e o mapa, para os dois ficarem alinhados
    ALTURA_LEGENDA_PX = 72        # faixa embaixo do mapa para a legenda das cores
    # Alinhamento: as duas colunas têm a mesma sequência no topo (título e, logo abaixo, a
    # tabela ou o mapa, com a mesma altura). Qualquer texto extra entre o título e a tabela
    # empurraria a tabela para baixo do mapa; por isso a frase "Mostrando..." fica embaixo.

    # Algumas UFs não têm nenhum município num modo (ex.: AC no Converter). Sem esta
    # parada, a tabela sairia vazia e o mapa quebraria ao calcular o enquadramento.
    if ranking.empty:
        st.info(f"Nenhum município de {uf} está no modo {modo}. Troque o modo ou a UF.")
        st.stop()
    coluna_ranking, coluna_mapa = st.columns([1.15, 1], gap="medium")

    # Cada coluna recebe um cartão com borda (container(border=True)), e o conteúdo é
    # desenhado dentro dele. Os dois cartões têm a mesma estrutura, então o alinhamento
    # entre a tabela e o mapa continua.
    with coluna_ranking.container(border=True):
        st.subheader(f":material/leaderboard: Ranking: {modo}" + ("" if uf == TODAS_UFS else f" em {uf}"))
        # Linhas do intervalo escolhido. iloc conta a partir de 0: do 1º ao 30º = linhas 0 a 29.
        # O intervalo é da lista mostrada: no Brasil, coincide com a posição no modo; com
        # filtro de UF, é a ordem dentro da UF (a coluna Posição continua nacional).
        tabela = ranking.iloc[intervalo[0] - 1:intervalo[1]].assign(
            alertas=lambda d: d.apply(texto_alertas, axis=1)
        )
        # Clicar numa linha localiza o município, como a busca. A key muda com o que está
        # na tela (modo, UF, intervalo e município localizado): assim a marcação do clique
        # some quando a tabela muda, em vez de ficar numa linha que já não é a mesma.
        chave_tabela = f"tabela_{modo}_{uf}_{intervalo[0]}_{intervalo[1]}_{escolha}"
        rotulos_tabela = (tabela["nome_municipio"] + "/" + tabela["uf"]).tolist()
        st.dataframe(
            tabela[["posicao_app", "nome_municipio", "uf", "score_app", "alertas"]],
            hide_index=True,
            height=ALTURA_BLOCO,
            key=chave_tabela,
            # partial: o st.dataframe não tem args, então os argumentos vão "presos" ao callback.
            on_select=partial(localizar_clicado, chave_tabela, rotulos_tabela),
            # Clique numa célula, e não numa linha: a seleção de linha do Streamlit põe uma
            # coluna de caixas de marcar, que dá a impressão de que se pode escolher vários.
            # Qualquer célula da linha serve (nome, posição, score...): vale a linha clicada.
            selection_mode="single-cell",
            # Se o município localizado está entre as linhas mostradas, o nome dele já vem marcado.
            selection_default=(
                {"selection": {"cells": [(rotulos_tabela.index(escolha), "nome_municipio")]}}
                if escolha in rotulos_tabela else None
            ),
            # Larguras em pixels por coluna (~800 px no total). A tabela ocupa a largura da
            # coluna; o que sobra é dividido igualmente entre as colunas da tabela (regra do
            # Streamlit), mas, ao lado do mapa, sobra pouco.
            width="stretch",
            column_config={
                # help: texto que aparece ao passar o mouse no nome da coluna.
                "posicao_app": st.column_config.NumberColumn(
                    "Posição", width=70,
                    help="Posição entre todos os municípios do modo no Brasil (1 = melhor), mesmo com o filtro de UF.",
                ),
                "nome_municipio": st.column_config.TextColumn("Município", width=200),
                "uf": st.column_config.TextColumn("UF", width=50),
                "score_app": st.column_config.ProgressColumn(
                    "Score", min_value=0, max_value=100, format="%.1f", width=220,
                    # "primary": todas as barras na cor de destaque do tema (violeta, no
                    # .streamlit/config.toml). O comprimento da barra já mostra o score.
                    color="primary",
                    help="De 0 a 100: média ponderada da posição do município em cada pilar, entre os "
                    "municípios do mesmo modo. Localize um município para ver de onde vem cada ponto.",
                ),
                "alertas": st.column_config.TextColumn(
                    "Alertas (conferir antes de agir)", width=260,
                    help="⚠️ Queda forte em 12 meses e ⚠️ Possível sub-declaração: a densidade baixa pode ser "
                    "falha de envio dos provedores. 🛰️ Satélite em área urbana: possível demanda reprimida. "
                    "ℹ️ Mercado já com fibra: crescer aqui é tirar clientes de concorrentes. "
                    "Explicação completa logo abaixo da tabela.",
                ),
            },
        )
        st.caption(f"Mostrando do {intervalo[0]}º ao {intervalo[1]}º de {len(ranking)} municípios da lista.")
        # Legenda dos alertas: fechada por padrão, para não ocupar espaço de quem já sabe.
        with st.expander("O que significam os alertas?"):
            for icone, titulo, texto in EXPLICACAO_ALERTA.values():
                st.markdown(f"{icone} **{titulo}.** {texto}")
            st.caption("Os alertas marcam, não excluem: o município continua no ranking.")

    with coluna_mapa.container(border=True):
        # Mostra só os municípios do modo (e da UF, se filtrada); os outros ficam sem cor.
        # choropleth_map desenha com WebGL sobre um mapa de fundo (MapLibre), o que aguenta
        # milhares de contornos melhor que o mapa em SVG (px.choropleth).
        # "Score Map" (nome escolhido pelo José): é um mapa coroplético (cada município pintado pelo seu
        # score), e não um heatmap, que costuma indicar manchas de densidade de pontos.
        st.subheader(":material/map: Score Map", help=(
            "Cada município é pintado pela faixa de score do modo escolhido: quanto mais escuro o "
            "roxo, maior a oportunidade (0–35 fraco, 35–60 regular, 60–80 bom, 80–100 ótimo). Só aparecem os municípios do modo (e da UF, se filtrada). Passe o mouse "
            "para ver o nome, a posição e o score."
        ))
        if GOLD_MALHA.exists():
            geo, centro, zoom = malha_e_enquadramento(tuple(ranking["cod_ibge"]))
            if selecionado is not None:
                # Centraliza no município localizado. O limite de zoom 9 evita aproximar
                # demais nos municípios muito pequenos e perder a referência dos vizinhos.
                geo_sel, centro, zoom = malha_e_enquadramento((selecionado["cod_ibge"],))
                zoom = min(zoom, 9)
            mapa = px.choropleth_map(
                ranking,
                geojson=geo,
                locations="cod_ibge",
                featureidkey="properties.cod_ibge",   # onde fica o código em cada feature do GeoJSON
                color="score_app",
                range_color=(0, 100),                 # escala fixa: a cor de um score não muda com o filtro
                color_continuous_scale=ESCALA_MAPA,
                hover_name="nome_municipio",
                hover_data={"uf": True, "posicao_app": True, "score_app": ":.1f", "cod_ibge": False},
                labels={"score_app": "Score", "posicao_app": "Posição no modo", "uf": "UF"},
                map_style="carto-darkmatter",         # mapa de fundo escuro, no tom do app
                center=centro,
                zoom=zoom,
                opacity=1,                            # cores exatas das faixas, sem o fundo escuro misturado
            )
            mapa.update_traces(marker_line_width=0)   # sem borda: com 5 mil municípios, a borda vira um borrão
            if selecionado is not None:
                # Segunda camada só com o município localizado: sem preenchimento (cor
                # transparente) e com borda branca grossa, desenhada por cima do mapa. Branco
                # porque é a cor que mais contrasta com o fundo escuro e com os tons de violeta.
                mapa.add_trace(go.Choroplethmap(
                    geojson=geo_sel, locations=[selecionado["cod_ibge"]], z=[1],
                    featureidkey="properties.cod_ibge",
                    colorscale=[[0, "rgba(0,0,0,0)"], [1, "rgba(0,0,0,0)"]], showscale=False,
                    marker_line_width=3, marker_line_color="white", hoverinfo="skip",
                ))
            mapa.update_layout(
                # A legenda fica numa faixa embaixo do mapa (margem inferior). A área do mapa
                # continua com ALTURA_BLOCO, a altura usada no cálculo do zoom.
                margin=dict(l=0, r=0, t=0, b=ALTURA_LEGENDA_PX), height=ALTURA_BLOCO + ALTURA_LEGENDA_PX,
                paper_bgcolor="rgba(0,0,0,0)",   # fundo transparente: o quadro fica com a cor do cartão
                # Legenda horizontal, na largura do mapa: ao lado, ela tirava metade do quadro
                # em telas estreitas. Cada faixa mostra o nome e o intervalo, em duas linhas,
                # no meio da faixa; texto claro, para ler no fundo escuro.
                coloraxis_colorbar=dict(
                    orientation="h", x=0.5, xanchor="center", y=0, yanchor="top", ypad=8,
                    len=1, thickness=12, outlinewidth=0,
                    title=dict(text="Score", side="top", font=dict(color="#E6E6EE")),
                    tickfont=dict(color="#9A9AAE", size=11),
                    tickvals=[(ini + fim) / 2 for ini, fim, _, _ in FAIXAS_MAPA],
                    ticktext=[f"{nome}<br>{ini}–{fim}" for ini, fim, _, nome in FAIXAS_MAPA],
                ),
            )
            # Clicar num município do mapa localiza ele, como a busca (mesmo callback da
            # tabela). Só o clique em um ponto ("points"): sem seleção por caixa ou laço,
            # e arrastar continua movendo o mapa. Key com o município localizado pelo
            # mesmo motivo da tabela.
            chave_mapa = f"mapa_{modo}_{uf}_{escolha}"
            rotulos_mapa = (ranking["nome_municipio"] + "/" + ranking["uf"]).tolist()
            st.plotly_chart(
                mapa, width="stretch", key=chave_mapa, selection_mode="points",
                on_select=partial(localizar_clicado, chave_mapa, rotulos_mapa),
            )
        else:
            st.info("Mapa indisponível: rode python -m src.malha para gerar data/gold/malha_municipios.geojson.")

    # --- Ficha do município -----------------------------------------------------------
    # Aparece quando um município do modo atual é localizado na busca. Mostra os
    # indicadores e de onde vem cada ponto do score ("nada de caixa-preta").
    if selecionado is not None:
        # Toda a ficha num cartão com borda, como o ranking e o mapa.
        with st.container(border=True):
            st.subheader(f"Ficha: {selecionado['nome_municipio']}/{selecionado['uf']}")

            # Indicadores, em duas linhas de 4 números.
            cresc = selecionado["crescimento_12m"]
            # Leitura por domicílio, só para ajudar quem lê: um contrato de banda larga atende
            # a casa toda, e "7,9 por 100 habitantes" parece "7,9% das pessoas". O score
            # continua usando a densidade por habitante (população e acessos do mesmo ano;
            # os domicílios são do Censo 2022, então esta conta sai um pouco alta).
            # Só contratos de Pessoa Física: empresa não é casa, e assim a linha bate com o
            # card "Domicílios sem banda larga" (domicílios − acessos de PF). Com o total,
            # São Lourenço do Oeste/SC dava "10 em cada 10 casas" e 1.059 casas sem banda larga.
            # Texto curto na linha de baixo do card (cabe num notebook); a conta vai no "?".
            ajuda_densidade = (
                "**Número de contratos de banda larga fixa para cada 100 habitantes** "
                "(acessos ÷ população × 100). Não é a parte das pessoas com internet: um "
                "contrato costuma atender a casa toda."
            )
            por_100_dom = selecionado["acessos_pf"] / selecionado["domicilios_total"] * 100
            if pd.isna(por_100_dom):
                leitura_dom = None
            else:
                ajuda_densidade += (
                    "\n\nA linha de baixo olha as casas: "
                    f"{br(f'{selecionado['acessos_pf']:,.0f}')} contratos de pessoa física ÷ "
                    f"{br(f'{selecionado['domicilios_total']:,.0f}')} domicílios (Censo 2022) × 100 = "
                    f"{br(f'{por_100_dom:.1f}')} contratos para cada 100 domicílios."
                )
                # "X em cada 10 casas" acompanha a conta do "?" (40,5 por 100 -> 4 em cada 10).
                # "1 em cada N" arredondava mal: 40,5 virava "1 em cada 2", que seriam 50.
                if por_100_dom >= 100:
                    leitura_dom = "mais de 1 contrato por casa"
                elif por_100_dom < 5:
                    leitura_dom = "menos de 1 em cada 10 casas"
                else:
                    # floor(x + 0,5): arredonda 0,5 para cima (o :.0f do Python levaria 0,5 a 0).
                    leitura_dom = f"≈ {math.floor(por_100_dom / 10 + 0.5)} em cada 10 casas"
                ajuda_densidade += f" Ou seja, {leitura_dom.removeprefix('≈ ')}."
                contratos_empresa = selecionado["acessos"] - selecionado["acessos_pf"]
                if contratos_empresa > 0:
                    ajuda_densidade += (
                        f" Os {br(f'{contratos_empresa:,.0f}')} contratos de empresas ficam de fora "
                        "dessa conta: empresa não é casa."
                    )
            # (rótulo, valor, texto do ícone "?" (None = sem ícone), linha de baixo (None = sem))
            numeros = [
                ("População (2026)", br(f"{selecionado['populacao_2026']:,.0f}"), None, None),
                ("Acessos de banda larga", br(f"{selecionado['acessos']:,.0f}"), None, None),
                ("Densidade (acessos/100 hab.)", br(f"{selecionado['densidade']:.1f}"),
                 ajuda_densidade, leitura_dom),
                ("Domicílios sem banda larga", br(f"{selecionado['domicilios_sem_bl']:,.0f}"), None, None),
                ("Fibra", br(f"{selecionado['part_fibra']:.1%}"),
                 "Parte dos acessos de banda larga do município que chega por fibra óptica, somando todas as "
                 "prestadoras (não só a Vivo). O resto chega por cabo coaxial, rádio, satélite ou cabo metálico.",
                 None),
                ("Via satélite", br(f"{selecionado['part_satelite']:.1%}"), None, None),
                ("Participação da Vivo", br(f"{selecionado['part_vivo']:.1%}"), None, None),
                ("Crescimento em 12 meses", "sem dado" if pd.isna(cresc) else br(f"{cresc:+.1%}"), None, None),
            ]
            for inicio in (0, 4):
                for coluna, (rotulo, valor, ajuda, embaixo) in zip(st.columns(4), numeros[inicio:inicio + 4]):
                    # A linha de baixo usa o "delta" do st.metric, em cinza e sem seta: aqui não
                    # é uma variação, só uma leitura complementar do número.
                    # height="stretch": os cards de uma linha ficam da mesma altura, mesmo com a
                    # linha de baixo em só um deles.
                    coluna.metric(rotulo, valor, delta=embaixo, delta_color="off", delta_arrow="off",
                                  help=ajuda, border=True, height="stretch")

            # Decomposição do score: cada pilar soma (peso ÷ soma dos pesos) × percentil × 100.
            # Com pesos iguais no Expandir, cada pilar vale até 25 pontos; no Converter, até 20.
            st.markdown("**De onde vem o score**")
            do_modo = municipios[municipios["modo"] == modo]
            linhas = []
            for p, peso in pesos.items():
                indicador, coluna, sentido, fmt = INDICADOR_DO_PILAR[p]
                percentil = selecionado[PILARES[p][0]]
                maximo = 100 * peso / peso_total
                linhas.append({
                    "Pilar": PILARES[p][1].split(":")[0],
                    "Indicador": indicador,
                    "Valor": br(fmt.format(selecionado[coluna])),
                    "Mediana do modo": br(fmt.format(do_modo[coluna].median())),
                    "Sentido": sentido,
                    "Percentil": percentil,
                    "Pontos": f"{br(f'{percentil * maximo:.1f}')} de {br(f'{maximo:.1f}')}",
                })
            st.dataframe(
                pd.DataFrame(linhas),
                hide_index=True,
                width="stretch",
                column_config={
                    "Percentil": st.column_config.ProgressColumn(
                        "Percentil (1 = melhor do modo)", min_value=0, max_value=1, format="%.2f",
                        color="primary",  # violeta do tema, como as barras de score do ranking
                    ),
                },
            )
            score_txt = br(f"{selecionado['score_app']:.1f}")  # fora do f-string abaixo: compatível com Python 3.11
            st.caption(
                f"Score = soma dos pontos = {score_txt}. "
                "Percentil: posição entre os municípios do mesmo modo, de 0 a 1, já no sentido em que 1 é a "
                "melhor oportunidade; por isso pilares com unidades diferentes podem ser somados."
            )

            # Alertas, cada um com o que ele quer dizer.
            alertas = [EXPLICACAO_ALERTA[a] for a in EXPLICACAO_ALERTA if selecionado[a]]
            if alertas:
                for icone, titulo, texto in alertas:
                    # ℹ️ é aviso de estratégia, não de dado suspeito: caixa azul, e não amarela.
                    caixa = st.info if icone == "ℹ️" else st.warning
                    caixa(f"**{titulo}.** {texto}", icon=icone)
            else:
                st.success("Nenhum alerta para este município.")

            # Resumo em linguagem simples, montado por regras a partir dos percentis (sem IA).
            st.markdown("**O que o score quer dizer**")
            st.markdown(resumo_municipio(selecionado, modo, pesos, do_modo))
            st.caption(
                "Resumo automático: pilar com percentil de 0,7 ou mais conta como ponto a favor; de 0,3 ou "
                "menos, como ponto contra. Os dados mostram contratos de banda larga (acessos), não onde a "
                "rede chega (cobertura)."
            )


# Mensagem própria para erro inesperado, no lugar da tela padrão do Streamlit (que, no
# Streamlit Cloud, mostrava o traceback com caminhos e trechos de código mesmo com
# showErrorDetails = "type" no config.toml). O visitante vê só o aviso; o erro completo
# vai para o log do servidor (Manage app -> Logs no Streamlit Cloud).
# st.stop() e o recarregar da página não são capturados aqui: as exceções de controle
# do Streamlit herdam de BaseException, e não de Exception.
try:
    desenhar_pagina()
except Exception:
    print("Erro inesperado ao montar a página do app:", file=sys.stderr)
    traceback.print_exc()
    st.error(
        "**Algo deu errado ao montar esta parte do app.** Tente recarregar a página. Se o erro "
        "continuar, ele já foi registrado e será corrigido; enquanto isso, o código e a metodologia "
        "estão no [GitHub](https://github.com/josemcodes/brazil-broadband-radar).",
        icon=":material/error:",
    )

# --- Rodapé ---------------------------------------------------------------------------
# O mesmo aviso do fim do README: é um estudo de caso com dados públicos.
st.divider()
st.caption(
    "Estudo de caso independente, feito apenas com dados públicos (Anatel, IBGE e Ipea), agregados "
    "por município. A Vivo é a operadora de referência do estudo; o projeto não tem vínculo com a Vivo "
    "nem com a Telefônica Brasil e não usa dados internos de nenhuma empresa."
)
