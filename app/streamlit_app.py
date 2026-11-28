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
from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
GOLD_PARQUET = ROOT / "data" / "gold" / "municipios.parquet"
GOLD_MALHA = ROOT / "data" / "gold" / "malha_municipios.geojson"  # gerado por python -m src.malha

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
DESCRICAO_MODO = {
    "Expandir": "Municípios onde a Vivo **não tem rede de fibra**: onde vale a pena chegar?",
    "Converter": "Municípios onde a Vivo **já tem rede de fibra**: onde dá para ganhar mais clientes?",
}


@st.cache_data
def carregar_municipios() -> pd.DataFrame:
    """Lê o arquivo gold do score. Fica em cache: roda uma vez por sessão do servidor."""
    return pd.read_parquet(GOLD_PARQUET)


@st.cache_data
def carregar_malha() -> dict:
    """Lê o GeoJSON dos municípios (~8 MB). Em cache, como o Parquet."""
    with open(GOLD_MALHA, encoding="utf-8") as arquivo:
        return json.load(arquivo)


@st.cache_data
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
    # Zoom: cada nível a mais mostra metade da largura. 360° no zoom 0; o −0,6 é
    # uma folga para a caixa caber inteira na tela.
    extensao = max(max(lons) - min(lons), max(lats) - min(lats), 0.1)
    zoom = math.log2(360 / extensao) - 0.6
    return {"type": "FeatureCollection", "features": features}, centro, zoom


def recalcular_score(df: pd.DataFrame, modo: str, pesos: dict[str, float]) -> pd.DataFrame:
    """Score com os pesos escolhidos: média ponderada dos percentis × 100.

    É a mesma fórmula do sql/03_score.sql; com pesos iguais, dá o score oficial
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
    """
    st.session_state[destino] = st.session_state[origem]


def restaurar_pesos() -> None:
    """Callback do botão: volta todos os pesos para o padrão (pesos iguais = score oficial)."""
    for p in PILARES:
        st.session_state[f"peso_{p}"] = PESO_PADRAO
        st.session_state[f"caixa_{p}"] = PESO_PADRAO


TODAS_UFS = "Brasil (todas)"

# Para a ficha: pilar -> (indicador, coluna com o valor, sentido, formato).
INDICADOR_DO_PILAR = {
    "demanda": ("Domicílios urbanos", "domicilios_urbanos", "maior é melhor", "{:,.0f}"),
    "saturacao": ("Densidade (acessos/100 hab.)", "densidade", "menor é melhor", "{:.1f}"),
    "renda": ("Renda per capita média (R$)", "renda_pc_media", "maior é melhor", "{:,.0f}"),
    "concorrencia": ("HHI (0 a 10.000)", "hhi", "menor é melhor", "{:,.0f}"),
    "conversao": ("Participação da Vivo", "part_vivo", "menor é melhor", "{:.1%}"),
}
EXPLICACAO_ALERTA = {
    "alerta_queda_12m": (
        "Queda forte em 12 meses",
        "Os acessos caíram mais de 30% em um ano. Pode ser real (um provedor fechou) ou um provedor "
        "que parou de declarar à Anatel. Nos dois casos a densidade cai e o município sobe no score: "
        "confira antes de acreditar na oportunidade.",
    ),
    "alerta_sub_declaracao": (
        "Possível sub-declaração",
        "Menos de 1 acesso por 100 habitantes. Provavelmente há provedores que não declaram à Anatel, "
        "e o espaço para crescer parece maior do que é.",
    ),
    "alerta_satelite_urbano": (
        "Satélite em área urbana",
        "Pelo menos 20% dos acessos são por satélite num município majoritariamente urbano. Sugere "
        "que a rede fixa não chega bem: possível demanda reprimida (uma oportunidade).",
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


def texto_alertas(linha: pd.Series) -> str:
    """Junta os alertas de um município numa frase curta para a tabela."""
    alertas = []
    if linha["alerta_queda_12m"]:
        alertas.append("queda > 30% em 12 meses")
    if linha["alerta_sub_declaracao"]:
        alertas.append("possível sub-declaração")
    if linha["alerta_satelite_urbano"]:
        alertas.append("satélite em área urbana")
    return "; ".join(alertas)


# -----------------------------------------------------------------------------
# Página
# -----------------------------------------------------------------------------
st.set_page_config(page_title="Radar de Conectividade", layout="wide")

if not GOLD_PARQUET.exists():
    st.error("Arquivo data/gold/municipios.parquet não encontrado. Rode antes: python -m src.build")
    st.stop()

municipios = carregar_municipios()
mes_ref = pd.Timestamp(municipios["mes_ref"].iloc[0])

# --- Barra lateral: modo, UF e pesos -----------------------------------------
with st.sidebar:
    st.header("Filtros")
    # key="modo" e key="uf": os botões da busca de município escrevem nessas keys.
    modo = st.radio("Modo de decisão", list(PILARES_POR_MODO), horizontal=True, key="modo")
    st.caption(DESCRICAO_MODO[modo])

    ufs = sorted(municipios["uf"].unique())
    uf = st.selectbox("UF", [TODAS_UFS] + ufs, key="uf")

    st.subheader("Peso de cada pilar")
    st.caption(
        "Arraste ou digite o peso (de 0 a 5, com 2 casas). Peso 0 tira o pilar do score. "
        "Com todos iguais, o score é o oficial."
    )
    pesos = {}
    for p in PILARES_POR_MODO[modo]:
        # Valor inicial pelo session_state (e não pelo argumento value=), porque o
        # mesmo peso é escrito por dois controles e pelo botão de restaurar.
        st.session_state.setdefault(f"peso_{p}", PESO_PADRAO)
        st.session_state.setdefault(f"caixa_{p}", PESO_PADRAO)
        st.slider(
            PILARES[p][1], min_value=0.0, max_value=PESO_MAXIMO, step=0.01,
            key=f"peso_{p}", on_change=copiar_valor, args=(f"peso_{p}", f"caixa_{p}"),
        )
        st.number_input(
            f"Peso exato: {PILARES[p][1]}", min_value=0.0, max_value=PESO_MAXIMO, step=0.01,
            format="%.2f", key=f"caixa_{p}", on_change=copiar_valor, args=(f"caixa_{p}", f"peso_{p}"),
            label_visibility="collapsed",   # o rótulo já aparece no controle de cima
        )
        pesos[p] = st.session_state[f"peso_{p}"]
    st.button("Restaurar pesos iguais", on_click=restaurar_pesos)

    top_n = st.slider("Quantos municípios no ranking", min_value=10, max_value=100, value=20, step=10)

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
    "Onde a banda larga fixa tem espaço para crescer, e onde a Vivo pode agir. "
    f"Dados públicos da Anatel (mediana de 3 meses em torno de {mes_ref:%m/%Y}) e do IBGE."
)
st.markdown(f"**Modo {modo}.** {DESCRICAO_MODO[modo]}")

peso_total = sum(pesos.values())
st.caption(
    "Peso efetivo: "
    + " · ".join(f"{PILARES[p][1].split(':')[0]} {peso / peso_total:.1%}" for p, peso in pesos.items())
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
        c1.metric("Posição no modo", f"{selecionado['posicao_app']}º de {(municipios['modo'] == modo).sum()}")
        c2.metric("Score", f"{selecionado['score_app']:.1f}".replace(".", ","))
        c3.metric("Alertas", texto_alertas(selecionado) or "nenhum")

# --- Ranking --------------------------------------------------------------------
st.subheader(f"Ranking: {modo}" + ("" if uf == TODAS_UFS else f" em {uf}"))
tabela = ranking.head(top_n).assign(alertas=lambda d: d.apply(texto_alertas, axis=1))
st.dataframe(
    tabela[["posicao_app", "nome_municipio", "uf", "score_app", "alertas"]],
    hide_index=True,
    width="stretch",  # ocupa a largura da página
    column_config={
        "posicao_app": st.column_config.NumberColumn("Posição no modo"),
        "nome_municipio": st.column_config.TextColumn("Município"),
        "uf": st.column_config.TextColumn("UF"),
        "score_app": st.column_config.ProgressColumn("Score", min_value=0, max_value=100, format="%.1f"),
        "alertas": st.column_config.TextColumn("Alertas (conferir antes de agir)"),
    },
)
st.caption(
    "Alertas marcam, não excluem. Queda forte ou sub-declaração: a densidade baixa pode ser "
    "falha de envio dos provedores. Satélite em área urbana: possível demanda reprimida."
)

# --- Mapa -----------------------------------------------------------------------
# Mostra só os municípios do modo (e da UF, se filtrada); os outros ficam sem cor.
# choropleth_map desenha com WebGL sobre um mapa de fundo (MapLibre), o que aguenta
# milhares de contornos melhor que o mapa em SVG (px.choropleth).
st.subheader("Mapa")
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
        color_continuous_scale="YlGnBu",
        hover_name="nome_municipio",
        hover_data={"uf": True, "posicao_app": True, "score_app": ":.1f", "cod_ibge": False},
        labels={"score_app": "Score", "posicao_app": "Posição no modo", "uf": "UF"},
        map_style="carto-positron",
        center=centro,
        zoom=zoom,
        opacity=0.85,
    )
    mapa.update_traces(marker_line_width=0)   # sem borda: com 5 mil municípios, a borda vira um borrão
    if selecionado is not None:
        # Segunda camada só com o município localizado: sem preenchimento (cor
        # transparente) e com borda vermelha grossa, desenhada por cima do mapa.
        mapa.add_trace(go.Choroplethmap(
            geojson=geo_sel, locations=[selecionado["cod_ibge"]], z=[1],
            featureidkey="properties.cod_ibge",
            colorscale=[[0, "rgba(0,0,0,0)"], [1, "rgba(0,0,0,0)"]], showscale=False,
            marker_line_width=3, marker_line_color="red", hoverinfo="skip",
        ))
    mapa.update_layout(margin=dict(l=0, r=0, t=0, b=0), height=520)
    st.plotly_chart(mapa, width="stretch")
else:
    st.info("Mapa indisponível: rode python -m src.malha para gerar data/gold/malha_municipios.geojson.")

# --- Ficha do município -----------------------------------------------------------
# Aparece quando um município do modo atual é localizado na busca. Mostra os
# indicadores e de onde vem cada ponto do score ("nada de caixa-preta").
if selecionado is not None:
    st.subheader(f"Ficha: {selecionado['nome_municipio']}/{selecionado['uf']}")

    # Indicadores, em duas linhas de 4 números.
    cresc = selecionado["crescimento_12m"]
    numeros = [
        ("População (2026)", br(f"{selecionado['populacao_2026']:,.0f}")),
        ("Acessos de banda larga", br(f"{selecionado['acessos']:,.0f}")),
        ("Densidade (acessos/100 hab.)", br(f"{selecionado['densidade']:.1f}")),
        ("Domicílios sem banda larga", br(f"{selecionado['domicilios_sem_bl']:,.0f}")),
        ("Fibra", br(f"{selecionado['part_fibra']:.1%}")),
        ("Via satélite", br(f"{selecionado['part_satelite']:.1%}")),
        ("Participação da Vivo", br(f"{selecionado['part_vivo']:.1%}")),
        ("Crescimento em 12 meses", "sem dado" if pd.isna(cresc) else br(f"{cresc:+.1%}")),
    ]
    for inicio in (0, 4):
        for coluna, (rotulo, valor) in zip(st.columns(4), numeros[inicio:inicio + 4]):
            coluna.metric(rotulo, valor)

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
                "Percentil (1 = melhor do modo)", min_value=0, max_value=1, format="%.2f"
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
        for titulo, texto in alertas:
            st.warning(f"**{titulo}.** {texto}")
    else:
        st.success("Nenhum alerta para este município.")
    st.caption("Os dados mostram contratos de banda larga (acessos), não onde a rede chega (cobertura).")
