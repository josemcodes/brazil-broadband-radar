"""Radar de Conectividade: app em Streamlit.

Uso: streamlit run app/streamlit_app.py. Lê só os arquivos de data/gold/.
O script roda de novo a cada interação; as leituras de arquivo ficam em cache.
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

# Tamanho do quadro do mapa, para o cálculo do zoom (a largura é uma estimativa).
ALTURA_MAPA_PX = 520
LARGURA_MAPA_PX = 600

# Cores do mapa: 4 faixas fixas de score; mais escuro = maior oportunidade.
FAIXAS_MAPA = [  # (início, fim, cor, nome da faixa)
    (0, 35, "#E8DDF3", "Fraco"),
    (35, 60, "#A77ACB", "Regular"),
    (60, 80, "#7136A8", "Bom"),
    (80, 100, "#3D146B", "Ótimo"),
]
# Escala em degraus: cada cor repetida no início e no fim da sua faixa.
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
# Texto do ícone "?" de cada peso.
AJUDA_PILAR = {
    "demanda": (
        "Tamanho do mercado: número de domicílios urbanos (Censo 2022). "
        "Mais domicílios = mais clientes possíveis = melhor."
    ),
    "saturacao": (
        "Quanto falta conectar: acessos de banda larga por 100 habitantes. "
        "Densidade baixa = mais gente sem internet fixa = melhor. No Expandir, se os acessos caíram "
        "mais de 30% em 12 meses, vale a maior densidade entre hoje e 12 meses antes."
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


# versao só entra na chave do cache: arquivo novo, leitura nova. Sem ela, o servidor
# no ar continuaria com o Parquet antigo depois de um push com dados novos.
@st.cache_data(max_entries=2)
def carregar_municipios(versao: int | None) -> pd.DataFrame:
    """Lê o arquivo gold do score. Fica em cache até o arquivo mudar."""
    return pd.read_parquet(GOLD_PARQUET)


@st.cache_data
def carregar_malha() -> dict:
    """Lê o GeoJSON dos municípios (~8 MB). Em cache, como o Parquet."""
    with open(GOLD_MALHA, encoding="utf-8") as arquivo:
        return json.load(arquivo)


# max_entries: limita a memória (cada município localizado cria uma entrada).
@st.cache_data(max_entries=64)
def malha_e_enquadramento(codigos: tuple[str, ...]) -> tuple[dict, dict, float]:
    """Recorta a malha nos municípios pedidos e calcula o centro e o zoom do mapa."""
    alvo = set(codigos)
    features = [f for f in carregar_malha()["features"] if f["properties"]["cod_ibge"] in alvo]

    # Caixa que contém todos os contornos.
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
    # Zoom que faz a caixa caber no quadro (MapLibre: 512 px no zoom 0, dobra a cada
    # nível; latitude em Mercator). Fica com o menor entre largura e altura, com folga.
    def mercator(lat: float) -> float:
        return math.log(math.tan(math.pi / 4 + math.radians(lat) / 2))

    largura_lon = max(max(lons) - min(lons), 0.01)
    altura_merc = max(mercator(max(lats)) - mercator(min(lats)), 0.0002)
    zoom_largura = math.log2(LARGURA_MAPA_PX * 360 / (512 * largura_lon))
    zoom_altura = math.log2(ALTURA_MAPA_PX * 2 * math.pi / (512 * altura_merc))
    zoom = min(zoom_largura, zoom_altura) - 0.15
    return {"type": "FeatureCollection", "features": features}, centro, zoom


def no_ranking(df: pd.DataFrame, modo: str) -> pd.DataFrame:
    """Municípios do modo que têm score. No Expandir, os com sub-declaração ficam de fora."""
    return df[(df["modo"] == modo) & df["score"].notna()]


def recalcular_score(df: pd.DataFrame, modo: str, pesos: dict[str, float]) -> pd.DataFrame:
    """Score com os pesos escolhidos: média ponderada dos percentis × 100 (fórmula do 03_score.sql)."""
    d = no_ranking(df, modo).copy()
    soma_pesos = sum(pesos.values())
    d["score_app"] = 100 * sum(peso * d[PILARES[p][0]] for p, peso in pesos.items()) / soma_pesos
    # Posição no modo; method="min" empata como o RANK do SQL.
    d["posicao_app"] = d["score_app"].rank(ascending=False, method="min").astype(int)
    return d.sort_values(["posicao_app", "nome_municipio"])


PESO_PADRAO = 1.0
# Pesos recomendados do Expandir: 25%, 30%, 30% e 15% (os do 03_score.sql), na escala em
# que a média dos pesos é 1,00. No Converter, 1,00 em todos (20% por pilar).
PESOS_RECOMENDADOS = {
    "Expandir": {"demanda": 1.0, "saturacao": 1.2, "renda": 1.2, "concorrencia": 0.6},
}
PESO_MAXIMO = 5.0


def copiar_valor(origem: str, destino: str) -> None:
    """Callback: iguala os dois controles do mesmo peso e passa para "Personalizados"."""
    st.session_state[destino] = st.session_state[origem]
    st.session_state["conjunto_pesos"] = CONJUNTO_PERSONALIZADO


# Conjuntos de pesos da barra lateral.
CONJUNTO_PADRAO = "Recomendados (padrão)"
CONJUNTO_IGUAIS = "Iguais"
CONJUNTO_CRITIC = "Definidos pelos dados (CRITIC)"
CONJUNTO_PERSONALIZADO = "Personalizados"


@st.cache_data(max_entries=2)
def carregar_pesos_critic(versao: int | None) -> dict | None:
    """Lê os pesos CRITIC (python -m src.pesos). None se o arquivo não existir."""
    if not GOLD_PESOS.exists():
        return None
    with open(GOLD_PESOS, encoding="utf-8") as arquivo:
        return json.load(arquivo)


def pesos_do_conjunto(conjunto: str, modo: str) -> dict[str, float]:
    """Valores dos controles para um conjunto (a média dos pesos é 1,00).

    Os pesos CRITIC (que somam 1) são multiplicados pelo número de pilares.
    """
    pilares = PILARES_POR_MODO[modo]
    if conjunto == CONJUNTO_PADRAO and modo in PESOS_RECOMENDADOS:
        return PESOS_RECOMENDADOS[modo]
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

# Ficha: pilar -> (indicador, coluna, sentido, formato).
INDICADOR_DO_PILAR = {
    "demanda": ("Domicílios urbanos", "domicilios_urbanos", "maior é melhor", "{:,.0f}"),
    "saturacao": ("Densidade (acessos/100 hab.)", "densidade_score", "menor é melhor", "{:.1f}"),
    "renda": ("Renda per capita média (R$)", "renda_pc_media", "maior é melhor", "{:,.0f}"),
    "concorrencia": ("HHI (0 a 10.000)", "hhi", "menor é melhor", "{:,.0f}"),
    "conversao": ("Participação da Vivo", "part_vivo", "menor é melhor", "{:.1%}"),
}
# Alerta -> (ícone, título, explicação), igual na tabela, na legenda e na ficha.
EXPLICACAO_ALERTA = {
    "alerta_queda_12m": (
        "⚠️",
        "Queda forte em 12 meses",
        "Os acessos caíram mais de 30% em um ano. Pode ser real (um provedor fechou) ou um provedor "
        "que parou de declarar à Anatel. No Expandir, o score usa a maior densidade entre hoje e 12 meses "
        "antes, para a queda não virar ponto. No Converter, a densidade menor faz o município subir. "
        "Nos dois modos, confira antes de acreditar na oportunidade.",
    ),
    "alerta_provedor_sumido": (
        "🔎",
        "Provedor grande sumiu",
        "Um provedor com pelo menos 20% dos acessos do município não aparece nos dois últimos meses da "
        "conta, e nenhum outro ganhou volume parecido quando ele saiu. Ele pode ter parado de declarar, "
        "fechado ou vendido os clientes para mais de um provedor. Este alerta não muda o score: se o "
        "provedor ainda atende a cidade, a densidade real é maior, e a posição seria pior. Antes de agir, "
        "confira se ele continua vendendo lá.",
    ),
    "alerta_sub_declaracao": (
        "⚠️",
        "Possível sub-declaração",
        "Menos de 1 acesso por 100 habitantes ou, no Expandir, menos de 10% da mediana do estado. "
        "Provavelmente há provedores que não declaram à Anatel, e o espaço para crescer parece maior do "
        "que é. No Expandir, esses municípios ficam fora do ranking e do mapa.",
    ),
    "alerta_satelite_urbano": (
        "🛰️",
        "Satélite em área urbana",
        "Pelo menos 20% dos acessos são por satélite num município majoritariamente urbano. Sugere "
        "que a rede fixa não chega bem: possível demanda reprimida (uma oportunidade).",
    ),
    # Só no Expandir; não é falha de dado.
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

    Escrever na key de um controle só é permitido num callback.
    """
    st.session_state["modo"] = modo
    st.session_state["uf"] = TODAS_UFS


def localizar_clicado(chave: str, rotulos: list[str]) -> None:
    """Callback do clique no ranking ou no mapa: localiza o município, como a busca."""
    selecao = st.session_state[chave].selection
    if "points" in selecao:     # mapa: só a camada 0 (a dos municípios; a 1 é o contorno)
        posicoes = [p["point_index"] for p in selecao["points"] if p.get("curve_number") == 0]
    else:                       # tabela: a linha da célula clicada, em (linha, coluna)
        posicoes = [celula[0] for celula in selecao["cells"]]
    # Desmarcar (lista vazia) não muda a busca.
    if posicoes:
        st.session_state["busca"] = rotulos[posicoes[0]]


# Resumo da ficha: frase de cada pilar quando é forte ou fraco.
FRASE_PILAR = {
    "demanda": ("mercado grande ({valor} domicílios urbanos, contra {mediana} na mediana do modo)",
                "mercado pequeno ({valor} domicílios urbanos, contra {mediana} na mediana do modo)"),
    "saturacao": ("muita gente ainda sem internet fixa ({valor} acessos por 100 habitantes, contra {mediana})",
                  "mercado já bem conectado ({valor} acessos por 100 habitantes, contra {mediana})"),
    "renda": ("renda acima da maioria (R$ {valor} per capita, contra R$ {mediana})",
              "renda abaixo da maioria (R$ {valor} per capita, contra R$ {mediana})"),
    # Concorrência é relativa ao modo; {equivalente} = 10.000 ÷ HHI prestadoras iguais.
    "concorrencia": ("mercado menos concentrado que a maioria do modo (HHI {valor}, contra {mediana}: "
                     "{equivalente})",
                     "mercado mais concentrado que a maioria do modo (HHI {valor}, contra {mediana}: "
                     "{equivalente})"),
    "conversao": ("a Vivo tem pouca participação ({valor}, contra {mediana}): muitos clientes a conquistar",
                  "a Vivo já tem boa parte do mercado ({valor}, contra {mediana})"),
}
FORTE, FRACO = 0.7, 0.3  # percentil a partir do qual um pilar conta como ponto forte / fraco


def resumo_municipio(linha: pd.Series, modo: str, pesos: dict[str, float], do_modo: pd.DataFrame) -> str:
    """Resumo do score em linguagem simples, por regras fixas (sem IA).

    Percentil >= 0,7 é ponto forte; <= 0,3, ponto fraco; pilares com peso 0 ficam de fora.
    """
    n_modo = len(do_modo)
    posicao = linha["posicao_app"]
    metade_de_cima = posicao <= n_modo / 2
    # Metade de baixo conta a partir do fim ("entre os X% piores").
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

    # Tipo de oportunidade, pela saturação (só na metade de cima do modo).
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
                      "oportunidades fortes com os pesos escolhidos.")

    if texto_alertas(linha):
        partes.append("Confira os alertas acima antes de agir.")
    return "\n\n".join(partes)


def texto_alertas(linha: pd.Series) -> str:
    """Junta os alertas de um município numa frase curta para a tabela."""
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
        return

    municipios = carregar_municipios(versao_do_arquivo(GOLD_PARQUET))
    mes_ref = pd.Timestamp(municipios["mes_ref"].iloc[0])

    # --- Barra lateral: modo, UF e pesos -----------------------------------------
    with st.sidebar:
        st.header("Filtros")
        # Os botões da busca escrevem nas keys "modo" e "uf".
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

        # Conjunto de pesos (sem o JSON do CRITIC, a opção some).
        tem_critic = carregar_pesos_critic(versao_do_arquivo(GOLD_PESOS)) is not None
        conjuntos = [CONJUNTO_PADRAO, CONJUNTO_IGUAIS] + ([CONJUNTO_CRITIC] if tem_critic else []) + [CONJUNTO_PERSONALIZADO]
        st.session_state.setdefault("conjunto_pesos", CONJUNTO_PADRAO)
        if st.session_state["conjunto_pesos"] not in conjuntos:   # ex.: o JSON sumiu depois de escolhido
            st.session_state["conjunto_pesos"] = CONJUNTO_PADRAO
        conjunto = st.radio(
            "Conjunto de pesos", conjuntos, key="conjunto_pesos",
            help=(
                "**Recomendados (padrão):** os pesos que o estudo adota.\n\n"
                "- **Expandir:** demanda 25%, saturação 30%, poder aquisitivo 30% e concorrência 15%. "
                "Saturação e renda pesam mais porque uma anula parte da outra: cidade mais rica costuma "
                "ser mais conectada. A concorrência pesa menos porque anda junto com a demanda: cidade "
                "maior costuma ter o mercado mais dividido.\n"
                "- **Converter:** 20% em cada um dos cinco pilares.\n\n"
                "**Iguais:** o mesmo peso em todos os pilares, para comparar. No Converter, dá o mesmo "
                "resultado que os recomendados.\n\n"
                "**Definidos pelos dados (CRITIC):** uma ponderação **estrutural**, calculada só a "
                "partir de como os indicadores se distribuem entre os municípios. Pesa mais o pilar "
                "que combina duas coisas: **dispersão** (varia mais, então ajuda a separar os "
                "municípios) e **não redundância** (repete pouco os outros pilares, então traz "
                "informação nova).\n\n"
                "**Personalizados:** mexer em qualquer peso abaixo leva para cá. O que vale é a proporção "
                "entre os pesos: 1,00 / 1,20 / 1,20 / 0,60 é o mesmo que 25% / 30% / 30% / 15%.\n\n"
                "**Nenhum conjunto é um modelo preditivo:** eles não preveem demanda, crescimento nem "
                "conversão de clientes, e não medem o que dá lucro. Não há, nos dados públicos, um "
                "resultado observado que permita treinar um modelo assim."
            ),
        )
        if not tem_critic:
            st.caption("Pesos CRITIC indisponíveis: rode python -m src.pesos.")

        # Recomendados, iguais e CRITIC escrevem nos controles antes de eles serem desenhados.
        if conjunto != CONJUNTO_PERSONALIZADO:
            aplicar_pesos(pesos_do_conjunto(conjunto, modo))

        st.caption(
            "Arraste ou digite o peso (de 0 a 5, com 2 casas). Peso 0 tira o pilar do score."
        )
        pesos = {}
        for p in PILARES_POR_MODO[modo]:
            # Valor pelo session_state: o peso é escrito por dois controles e pelo conjunto.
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

        # Intervalo do ranking: barra e duas caixas, com keys por modo e UF (o máximo muda).
        st.subheader("Intervalo do ranking")
        do_modo = no_ranking(municipios, modo)
        n_lista = len(do_modo) if uf == TODAS_UFS else int((do_modo["uf"] == uf).sum())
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
        return

    ranking = recalcular_score(municipios, modo, pesos)
    if uf != TODAS_UFS:
        # O filtro de UF só escolhe o que aparece; score e posição continuam nacionais.
        ranking = ranking[ranking["uf"] == uf]

    # --- Cabeçalho ----------------------------------------------------------------
    st.title("Radar de Conectividade")
    st.markdown(
        "Estudo de caso, com dados públicos, sobre onde a banda larga fixa tem espaço para crescer "
        "nos municípios brasileiros. Operadora de referência: Vivo. "
        f"Dados da Anatel (mediana de 3 meses em torno de {mes_ref:%m/%Y}), do IBGE e do Ipea."
    )
    # Selos de contexto (modo, UF e data dos dados).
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
    # Todos os municípios, de qualquer modo; o rótulo leva a UF (há nomes repetidos).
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
        elif pd.isna(municipio["score"]):
            densidade = br(f"{municipio['densidade']:.1f}")
            st.warning(
                f"**{escolha} está fora do ranking.** São só {densidade} acessos "
                "por 100 habitantes, tão pouco que deve haver provedores sem declarar à Anatel. Com esse "
                "dado, o espaço para crescer pareceria maior do que é. Ficam de fora os municípios com menos "
                "de 1 acesso por 100 habitantes ou menos de 10% da mediana do estado.",
                icon="⚠️",
            )
        else:
            selecionado = ranking[ranking["cod_ibge"] == municipio["cod_ibge"]].iloc[0]
            c1, c2, c3 = st.columns(3)
            c1.metric("Posição no modo", f"{selecionado['posicao_app']}º de {len(do_modo)}", border=True)
            c2.metric("Score", f"{selecionado['score_app']:.1f}".replace(".", ","), border=True)
            c3.metric("Alertas", texto_alertas(selecionado) or "Nenhum", border=True)

    # --- Ranking e mapa, lado a lado ------------------------------------------------------
    ALTURA_BLOCO = ALTURA_MAPA_PX  # mesma altura para a tabela e o mapa, para os dois ficarem alinhados
    ALTURA_LEGENDA_PX = 72        # faixa embaixo do mapa para a legenda das cores
    # Tabela e mapa com a mesma altura e nada entre o título e eles, para alinharem.

    # UF sem município no modo (ex.: AC no Converter): para aqui.
    if ranking.empty:
        st.info(f"Nenhum município de {uf} está no modo {modo}. Troque o modo ou a UF.")
        return
    coluna_ranking, coluna_mapa = st.columns([1.15, 1], gap="medium")

    with coluna_ranking.container(border=True):
        st.subheader(f":material/leaderboard: Ranking: {modo}" + ("" if uf == TODAS_UFS else f" em {uf}"))
        # Linhas do intervalo escolhido (ordem da lista mostrada).
        tabela = ranking.iloc[intervalo[0] - 1:intervalo[1]].assign(
            alertas=lambda d: d.apply(texto_alertas, axis=1)
        )
        # Clique localiza o município. A key muda com a tela, para a marcação não ficar velha.
        chave_tabela = f"tabela_{modo}_{uf}_{intervalo[0]}_{intervalo[1]}_{escolha}"
        rotulos_tabela = (tabela["nome_municipio"] + "/" + tabela["uf"]).tolist()
        st.dataframe(
            tabela[["posicao_app", "nome_municipio", "uf", "score_app", "alertas"]],
            hide_index=True,
            height=ALTURA_BLOCO,
            key=chave_tabela,
            # partial: o st.dataframe não aceita args.
            on_select=partial(localizar_clicado, chave_tabela, rotulos_tabela),
            # Célula, e não linha: a seleção de linha põe caixas de marcar (parece múltipla).
            selection_mode="single-cell",
            selection_default=(
                {"selection": {"cells": [(rotulos_tabela.index(escolha), "nome_municipio")]}}
                if escolha in rotulos_tabela else None
            ),
            width="stretch",
            column_config={
                "posicao_app": st.column_config.NumberColumn(
                    "Posição", width=70,
                    help="Posição entre os municípios do modo com score, no Brasil todo (1 = melhor), mesmo com o filtro de UF.",
                ),
                "nome_municipio": st.column_config.TextColumn("Município", width=200),
                "uf": st.column_config.TextColumn("UF", width=50),
                "score_app": st.column_config.ProgressColumn(
                    "Score", min_value=0, max_value=100, format="%.1f", width=220,
                    color="primary",
                    help="De 0 a 100: média ponderada da posição do município em cada pilar, entre os "
                    "municípios do mesmo modo. Localize um município para ver de onde vem cada ponto.",
                ),
                "alertas": st.column_config.TextColumn(
                    "Alertas (conferir antes de agir)", width=260,
                    help="⚠️ Queda forte em 12 meses: a densidade baixa pode ser falha de envio dos "
                    "provedores; no Expandir, o score já desconta isso. 🔎 Provedor grande sumiu dos dados: a "
                    "densidade real pode ser maior, e o score não desconta isso. 🛰️ Satélite em área urbana: possível demanda reprimida. "
                    "ℹ️ Mercado já com fibra: crescer aqui é tirar clientes de concorrentes. "
                    "Explicação completa logo abaixo da tabela.",
                ),
            },
        )
        st.caption(f"Mostrando do {intervalo[0]}º ao {intervalo[1]}º de {len(ranking)} municípios da lista.")
        with st.expander("O que significam os alertas?"):
            for icone, titulo, texto in EXPLICACAO_ALERTA.values():
                st.markdown(f"{icone} **{titulo}.** {texto}")
            st.caption(
                "Os alertas marcam, não excluem. A exceção é a possível sub-declaração no Expandir, "
                "que tira o município do ranking."
            )

    with coluna_mapa.container(border=True):
        # Só os municípios do modo (e da UF); choropleth_map (WebGL) aguenta milhares de contornos.
        st.subheader(":material/map: Score Map", help=(
            "Cada município é pintado pela faixa de score do modo escolhido: quanto mais escuro o "
            "roxo, maior a oportunidade (0–35 fraco, 35–60 regular, 60–80 bom, 80–100 ótimo). Só aparecem os municípios do modo que têm score (e da UF, se filtrada). Passe o mouse "
            "para ver o nome, a posição e o score."
        ))
        if GOLD_MALHA.exists():
            geo, centro, zoom = malha_e_enquadramento(tuple(ranking["cod_ibge"]))
            if selecionado is not None:
                # Centraliza no município localizado (zoom máximo 9).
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
                # Segunda camada: contorno branco do município localizado.
                mapa.add_trace(go.Choroplethmap(
                    geojson=geo_sel, locations=[selecionado["cod_ibge"]], z=[1],
                    featureidkey="properties.cod_ibge",
                    colorscale=[[0, "rgba(0,0,0,0)"], [1, "rgba(0,0,0,0)"]], showscale=False,
                    marker_line_width=3, marker_line_color="white", hoverinfo="skip",
                ))
            mapa.update_layout(
                # Legenda numa faixa embaixo; a área do mapa continua com ALTURA_BLOCO.
                margin=dict(l=0, r=0, t=0, b=ALTURA_LEGENDA_PX), height=ALTURA_BLOCO + ALTURA_LEGENDA_PX,
                paper_bgcolor="rgba(0,0,0,0)",   # fundo transparente: o quadro fica com a cor do cartão
                # Legenda horizontal: nome e intervalo no meio de cada faixa.
                coloraxis_colorbar=dict(
                    orientation="h", x=0.5, xanchor="center", y=0, yanchor="top", ypad=8,
                    len=1, thickness=12, outlinewidth=0,
                    title=dict(text="Score", side="top", font=dict(color="#E6E6EE")),
                    tickfont=dict(color="#9A9AAE", size=11),
                    tickvals=[(ini + fim) / 2 for ini, fim, _, _ in FAIXAS_MAPA],
                    ticktext=[f"{nome}<br>{ini}–{fim}" for ini, fim, _, nome in FAIXAS_MAPA],
                ),
            )
            # Clique localiza o município (só "points": arrastar continua movendo o mapa).
            chave_mapa = f"mapa_{modo}_{uf}_{escolha}"
            rotulos_mapa = (ranking["nome_municipio"] + "/" + ranking["uf"]).tolist()
            st.plotly_chart(
                mapa, width="stretch", key=chave_mapa, selection_mode="points",
                on_select=partial(localizar_clicado, chave_mapa, rotulos_mapa),
            )
        else:
            st.info("Mapa indisponível: rode python -m src.malha para gerar data/gold/malha_municipios.geojson.")

    # --- Ficha do município -----------------------------------------------------------
    # Indicadores e de onde vem cada ponto do score do município localizado.
    if selecionado is not None:
        with st.container(border=True):
            st.subheader(f"Ficha: {selecionado['nome_municipio']}/{selecionado['uf']}")

            cresc = selecionado["crescimento_12m"]
            # Leitura por casa, só na ficha (o score usa a densidade por habitante). Só
            # contratos de Pessoa Física, para bater com "Domicílios sem banda larga".
            ajuda_densidade = (
                "**Número de contratos de banda larga fixa para cada 100 habitantes** "
                "(acessos ÷ população × 100). Não é a parte das pessoas com internet: um "
                "contrato costuma atender a casa toda."
            )
            por_100_dom = selecionado["acessos_pf"] / selecionado["domicilios_total"] * 100
            if pd.isna(por_100_dom):
                leitura_dom = None
            else:
                contratos = br(f"{selecionado['acessos_pf']:,.0f}")
                domicilios = br(f"{selecionado['domicilios_total']:,.0f}")
                ajuda_densidade += (
                    "\n\nA linha de baixo olha as casas: "
                    f"{contratos} contratos de pessoa física ÷ "
                    f"{domicilios} domicílios (Censo 2022) × 100 = "
                    f"{br(f'{por_100_dom:.1f}')} contratos para cada 100 domicílios."
                )
                if por_100_dom >= 100:
                    leitura_dom = "mais de 1 contrato por casa"
                elif por_100_dom < 5:
                    leitura_dom = "menos de 1 em cada 10 casas"
                else:
                    # floor(x + 0,5): arredonda 0,5 para cima.
                    leitura_dom = f"≈ {math.floor(por_100_dom / 10 + 0.5)} em cada 10 casas"
                ajuda_densidade += f" Ou seja, {leitura_dom.removeprefix('≈ ')}."
                contratos_empresa = selecionado["acessos"] - selecionado["acessos_pf"]
                if contratos_empresa > 0:
                    ajuda_densidade += (
                        f" Os {br(f'{contratos_empresa:,.0f}')} contratos de empresas ficam de fora "
                        "dessa conta: empresa não é casa."
                    )
            # (rótulo, valor, texto do "?", linha de baixo); None = sem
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
                    # Linha de baixo no "delta", cinza e sem seta (não é variação).
                    coluna.metric(rotulo, valor, delta=embaixo, delta_color="off", delta_arrow="off",
                                  help=ajuda, border=True, height="stretch")

            # Pontos de cada pilar = (peso ÷ soma dos pesos) × percentil × 100.
            st.markdown("**De onde vem o score**")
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
            if selecionado["densidade_score"] > selecionado["densidade"]:
                antes, atual = (br(f"{selecionado[c]:.1f}") for c in ("densidade_score", "densidade"))
                st.caption(
                    f"A densidade no score é a de 12 meses antes ({antes}), "
                    f"e não a atual ({atual}): os acessos caíram mais de 30%, "
                    "e a queda pode ser falha de declaração."
                )

            alertas = [a for a in EXPLICACAO_ALERTA if selecionado[a]]
            if alertas:
                for a in alertas:
                    icone, titulo, texto = EXPLICACAO_ALERTA[a]
                    if a == "alerta_provedor_sumido":
                        tinha = br(f"{selecionado['acessos_provedor_sumido']:,.0f}")
                        texto += f" Quem sumiu: **{selecionado['provedor_sumido']}**, que tinha cerca de {tinha} acessos."
                    # ℹ️ (estratégia, não dado suspeito) em azul.
                    caixa = st.info if icone == "ℹ️" else st.warning
                    caixa(f"**{titulo}.** {texto}", icon=icone)
            else:
                st.success("Nenhum alerta para este município.")

            st.markdown("**O que o score quer dizer**")
            st.markdown(resumo_municipio(selecionado, modo, pesos, do_modo))
            st.caption(
                "Resumo automático: pilar com percentil de 0,7 ou mais conta como ponto a favor; de 0,3 ou "
                "menos, como ponto contra. Os dados mostram contratos de banda larga (acessos), não onde a "
                "rede chega (cobertura)."
            )


# Erro inesperado: o visitante vê só o aviso; o traceback vai para o log do servidor.
# As paradas antecipadas usam return (e não st.stop()), para o rodapé sempre aparecer.
# O rerun do Streamlit não é capturado aqui (herda de BaseException).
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
st.divider()
st.caption(
    "Estudo de caso independente, feito apenas com dados públicos (Anatel, IBGE e Ipea), agregados "
    "por município. A Vivo é a operadora de referência do estudo; o projeto não tem vínculo com a Vivo "
    "nem com a Telefônica Brasil e não usa dados internos de nenhuma empresa."
)
