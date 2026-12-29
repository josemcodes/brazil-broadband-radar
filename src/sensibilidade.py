"""Análise de sensibilidade do score: o ranking muda muito com outras escolhas?

Uso: python -m src.sensibilidade, depois do build. Cada cenário muda uma coisa
(pesos, renda média ou mediana) e é comparado com o padrão por Spearman, top 20
mantido e posição do 1º colocado. Também explica o 1º de cada modo. Só lê o gold.
"""

import json
from pathlib import Path

import duckdb

from src.checks import imprimir_tabela

ROOT = Path(__file__).resolve().parents[1]
GOLD_PARQUET = ROOT / "data" / "gold" / "municipios.parquet"
GOLD_PESOS = ROOT / "data" / "gold" / "pesos_critic.json"  # opcional (python -m src.pesos)

# Pilar -> coluna de percentil no arquivo gold. 'conversao' só existe no Converter.
PILARES = {
    "demanda": "p_demanda",
    "saturacao": "p_saturacao",
    "renda": "p_renda",
    "concorrencia": "p_concorrencia",
    "conversao": "p_espaco_conversao",
}
PESOS_IGUAIS = {pilar: 1.0 for pilar in PILARES}
# Os mesmos pesos do 03_score.sql. No Converter, o padrão é 20% por pilar.
PESOS_PADRAO = {
    "Expandir": {"demanda": 0.25, "saturacao": 0.30, "renda": 0.30, "concorrencia": 0.15, "conversao": 0.0},
    "Converter": PESOS_IGUAIS,
}


def montar_cenarios(modo: str) -> list[tuple[str, dict[str, float], str]]:
    """Lista de (nome, pesos, coluna da renda) de um modo. Cada cenário muda uma coisa só."""
    padrao = PESOS_PADRAO[modo]
    pilares = [p for p in PILARES if modo == "Converter" or p != "conversao"]
    cenarios = [("padrão", padrao, "p_renda")]
    if padrao != PESOS_IGUAIS:
        cenarios.append(("pesos iguais", PESOS_IGUAIS, "p_renda"))
    for pilar in pilares:
        cenarios.append((f"peso 2x: {pilar}", {**padrao, pilar: 2 * padrao[pilar]}, "p_renda"))
    for pilar in pilares:
        cenarios.append((f"sem: {pilar}", {**padrao, pilar: 0.0}, "p_renda"))
    cenarios.append(("renda mediana em vez de média", padrao, "p_renda_mediana"))
    return cenarios


def expressao_score(pesos: dict[str, float], coluna_renda: str) -> str:
    """SQL do score de um cenário: média ponderada dos percentis × 100.

    'conversao' só entra no Converter (no Expandir, o CASE zera peso e percentil).
    """
    colunas = {**PILARES, "renda": coluna_renda}
    termos = [
        f"{pesos[p]} * {colunas[p]}" for p in ("demanda", "saturacao", "renda", "concorrencia")
    ]
    soma_pesos = sum(pesos[p] for p in ("demanda", "saturacao", "renda", "concorrencia"))
    conversao = f"CASE WHEN modo = 'Converter' THEN {pesos['conversao']} * {colunas['conversao']} ELSE 0 END"
    soma_conv = f"CASE WHEN modo = 'Converter' THEN {pesos['conversao']} ELSE 0 END"
    return f"100 * ({' + '.join(termos)} + {conversao}) / ({soma_pesos} + {soma_conv})"


def carregar(con: duckdb.DuckDBPyConnection) -> None:
    """Lê do gold os municípios com score e acrescenta o percentil da renda mediana."""
    con.execute(
        f"""
        CREATE TABLE base AS
        SELECT cod_ibge, nome_municipio, uf, modo, score, posicao_no_modo,
               p_demanda, p_saturacao, p_renda, p_concorrencia, p_espaco_conversao,
               domicilios_urbanos, densidade_score, renda_pc_media, hhi, part_vivo,
               crescimento_12m, alerta_sub_declaracao, alerta_queda_12m, alerta_satelite_urbano,
               alerta_mercado_com_fibra, alerta_provedor_sumido,
               PERCENT_RANK() OVER (PARTITION BY modo ORDER BY renda_pc_mediana) AS p_renda_mediana
        FROM read_parquet('{GOLD_PARQUET.as_posix()}')
        WHERE score IS NOT NULL
        """
    )


def comparar(con: duckdb.DuckDBPyConnection, expressao: str) -> list[tuple]:
    """Compara o ranking de um cenário com o padrão. Uma linha por modo."""
    # Spearman = Pearson sobre as posições; empates recebem a posição média do bloco.
    return con.execute(
        f"""
        WITH s AS (
            SELECT modo, posicao_no_modo AS pos_padrao, score AS score_padrao,
                   {expressao} AS score_cenario
            FROM base
        ),
        r AS (
            SELECT *,
                   rank() OVER (PARTITION BY modo ORDER BY score_padrao DESC)
                     + (count(*) OVER (PARTITION BY modo, score_padrao) - 1) / 2.0 AS r_padrao,
                   rank() OVER (PARTITION BY modo ORDER BY score_cenario DESC)
                     + (count(*) OVER (PARTITION BY modo, score_cenario) - 1) / 2.0 AS r_cenario,
                   rank() OVER (PARTITION BY modo ORDER BY score_cenario DESC) AS pos_cenario
            FROM s
        )
        SELECT modo,
               round(corr(r_padrao, r_cenario), 3)                                AS spearman,
               count(*) FILTER (WHERE pos_padrao <= 20 AND pos_cenario <= 20)     AS top20_mantidos,
               count(*) FILTER (WHERE pos_padrao <= 20)                           AS top20_padrao,
               min(pos_cenario) FILTER (WHERE pos_padrao = 1)                     AS pos_do_1o
        FROM r
        GROUP BY modo
        """
    ).fetchall()


# Explicação do 1º colocado: (pilar, indicador, coluna, sentido, formato).
EXPLICACAO = [
    ("demanda", "domicílios urbanos", "domicilios_urbanos", "maior é melhor", "{:,.0f}"),
    ("saturacao", "densidade (acessos/100 hab.)", "densidade_score", "menor é melhor", "{:.1f}"),
    ("renda", "renda per capita média (R$)", "renda_pc_media", "maior é melhor", "{:,.0f}"),
    ("concorrencia", "HHI (0 a 10.000)", "hhi", "menor é melhor", "{:,.0f}"),
    ("conversao", "participação da Vivo (%)", "part_vivo", "menor é melhor", "{:.1%}"),
]


def br(texto: str) -> str:
    """Troca a notação americana pela brasileira: 11,926.5 -> 11.926,5."""
    return texto.replace(",", "_").replace(".", ",").replace("_", ".")


def explicar_primeiro(con: duckdb.DuckDBPyConnection, modo: str) -> None:
    """Mostra, pilar por pilar, valor, mediana do modo, percentil e pontos do 1º colocado."""
    pilares = [e for e in EXPLICACAO if modo == "Converter" or e[0] != "conversao"]
    pesos = {pilar: PESOS_PADRAO[modo][pilar] for pilar, *_ in pilares}
    soma_pesos = sum(pesos.values())

    primeiro = con.execute(
        "SELECT * FROM base WHERE modo = ? AND posicao_no_modo = 1 LIMIT 1", [modo]
    ).fetchone()
    colunas = [d[0] for d in con.description]
    linha = dict(zip(colunas, primeiro))

    score = br(f"{linha['score']:.1f}")
    print(f"-- {modo}: 1º colocado = {linha['nome_municipio']}/{linha['uf']} (score {score})")
    tabela = []
    for pilar, indicador, coluna, sentido, fmt in pilares:
        mediana = con.execute(
            f"SELECT median({coluna}) FROM base WHERE modo = ?", [modo]
        ).fetchone()[0]
        percentil = linha[PILARES[pilar]]
        maximo = 100 * pesos[pilar] / soma_pesos
        tabela.append((
            indicador,
            br(fmt.format(linha[coluna])),
            br(fmt.format(mediana)),
            sentido,
            br(f"{percentil:.2f}"),
            br(f"{percentil * maximo:.1f} de {maximo:.0f}"),
        ))
    imprimir_tabela(["indicador", "valor", "mediana_do_modo", "sentido", "percentil", "pontos"], tabela)

    alertas = [nome for nome, chave in (("sub-declaração", "alerta_sub_declaracao"),
                                        ("queda forte em 12 meses", "alerta_queda_12m"),
                                        ("provedor grande sumiu", "alerta_provedor_sumido"),
                                        ("satélite urbano", "alerta_satelite_urbano"),
                                        ("mercado já com fibra", "alerta_mercado_com_fibra")) if linha[chave]]
    cresc = linha["crescimento_12m"]
    print(f"    crescimento em 12 meses: {cresc:+.0%}" if cresc is not None else "    crescimento: sem dado")
    print(f"    alertas: {', '.join(alertas) if alertas else 'nenhum'}")


def main() -> None:
    if not GOLD_PARQUET.exists():
        print(f"[erro] arquivo gold não encontrado em {GOLD_PARQUET}. Rode antes: python -m src.build")
        raise SystemExit(1)

    con = duckdb.connect()  # em memória: nada é gravado
    carregar(con)

    resultados: dict[str, list[tuple]] = {"Expandir": [], "Converter": []}
    critic = json.loads(GOLD_PESOS.read_text(encoding="utf-8")) if GOLD_PESOS.exists() else {}
    # Os pesos são diferentes em cada modo, então cada modo usa só a sua linha da comparação.
    for modo, linhas in resultados.items():
        cenarios = montar_cenarios(modo)
        if modo in critic:
            cenarios.append(("pesos CRITIC (dados)", {"conversao": 0.0, **critic[modo]}, "p_renda"))
        for nome, pesos, coluna_renda in cenarios:
            for m, spearman, mantidos, top20, pos_1o in comparar(con, expressao_score(pesos, coluna_renda)):
                if m == modo:
                    linhas.append((nome, spearman, f"{mantidos} de {top20}", pos_1o))

    print("== Análise de sensibilidade: cada cenário comparado com o score padrão ==")
    print("   padrão do Expandir: demanda 25%, saturação 30%, renda 30%, concorrência 15%;")
    print("   padrão do Converter: 20% em cada pilar")
    print("   spearman: 1 = mesma ordem; top20: quantos do top 20 padrão continuam;")
    print("   pos_do_1o: posição do 1º colocado padrão no cenário")
    for modo in ("Expandir", "Converter"):
        print()
        print(f"-- {modo}")
        imprimir_tabela(["cenario", "spearman", "top20", "pos_do_1o"], resultados[modo])

    print()
    print("== Por que o 1º colocado de cada modo está lá ==")
    print("   Percentil: posição relativa dentro do modo, de 0 a 1, já no sentido '1 = melhor'.")
    print("   Por isso pilares com unidades diferentes (R$, HHI, acessos/100 hab.) podem ser somados.")
    print("   O sentido dos 4 pilares é o mesmo nos dois modos; o que muda é a presença da Vivo:")
    print("   ela define o modo (fibra da Vivo) e, no Converter, vira o 5º pilar.")
    for modo in ("Expandir", "Converter"):
        print()
        explicar_primeiro(con, modo)


if __name__ == "__main__":
    main()
