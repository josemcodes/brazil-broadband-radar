"""Análise de sensibilidade do score (Etapa 6).

Uso, a partir da raiz do projeto e com o venv ativo, depois do build:
    python -m src.sensibilidade

Pergunta: se as escolhas do score fossem outras (pesos, renda média ou mediana),
o ranking mudaria muito? Cada cenário muda UMA coisa em relação ao score padrão (pesos iguais)
e é comparado com ele por três medidas, em cada modo:
  - Spearman entre o ranking do cenário e o padrão (1 = mesma ordem);
  - quantos do top 20 padrão continuam no top 20;
  - em que posição fica o 1º colocado padrão.

Lê só o arquivo gold (o mesmo que o app vai ler). Não escreve nada: não faz
parte da pipeline e não muda o score padrão.
"""

import json
from pathlib import Path

import duckdb

from src.checks import imprimir_tabela  # mesma tabela de texto do checks.py

ROOT = Path(__file__).resolve().parents[1]
GOLD_PARQUET = ROOT / "data" / "gold" / "municipios.parquet"
GOLD_PESOS = ROOT / "data" / "gold" / "pesos_critic.json"  # gerado por python -m src.pesos (opcional)

# Pilar -> coluna de percentil no arquivo gold. 'conversao' só existe no Converter.
PILARES = {
    "demanda": "p_demanda",
    "saturacao": "p_saturacao",
    "renda": "p_renda",
    "concorrencia": "p_concorrencia",
    "conversao": "p_espaco_conversao",
}
PESOS_IGUAIS = {pilar: 1.0 for pilar in PILARES}


def montar_cenarios() -> list[tuple[str, dict[str, float], str]]:
    """Lista de (nome, pesos, coluna da renda). Cada cenário muda uma coisa só."""
    cenarios = [("padrão (pesos iguais)", PESOS_IGUAIS, "p_renda")]
    for pilar in PILARES:
        cenarios.append((f"peso 2x: {pilar}", {**PESOS_IGUAIS, pilar: 2.0}, "p_renda"))
    for pilar in PILARES:
        cenarios.append((f"sem: {pilar}", {**PESOS_IGUAIS, pilar: 0.0}, "p_renda"))
    cenarios.append(("renda mediana em vez de média", PESOS_IGUAIS, "p_renda_mediana"))
    return cenarios


def expressao_score(pesos: dict[str, float], coluna_renda: str) -> str:
    """Monta o SQL do score de um cenário: média ponderada dos percentis × 100.

    O pilar 'conversao' só entra no Converter: no Expandir, peso e percentil dele
    valem 0 (o CASE), e a divisão usa só a soma dos pesos dos 4 pilares.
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
    """Lê o arquivo gold e acrescenta o percentil da renda mediana (só para o cenário dela)."""
    con.execute(
        f"""
        CREATE TABLE base AS
        SELECT cod_ibge, nome_municipio, uf, modo, score, posicao_no_modo,
               p_demanda, p_saturacao, p_renda, p_concorrencia, p_espaco_conversao,
               -- valores brutos, para explicar o 1º colocado
               domicilios_urbanos, densidade, renda_pc_media, hhi, part_vivo,
               crescimento_12m, alerta_sub_declaracao, alerta_queda_12m, alerta_satelite_urbano,
               alerta_mercado_com_fibra,
               -- Mesmo cálculo do 03_score.sql (dentro do modo, maior = melhor),
               -- mas com a mediana da renda.
               PERCENT_RANK() OVER (PARTITION BY modo ORDER BY renda_pc_mediana) AS p_renda_mediana
        FROM read_parquet('{GOLD_PARQUET.as_posix()}')
        WHERE modo <> 'Sem dados'
        """
    )


def comparar(con: duckdb.DuckDBPyConnection, expressao: str) -> list[tuple]:
    """Compara o ranking de um cenário com o padrão (pesos iguais). Uma linha por modo."""
    # Spearman = correlação de Pearson calculada sobre as POSIÇÕES. Com empates, a
    # definição usa a posição média do bloco empatado: rank() dá a primeira posição
    # do bloco; somando (tamanho do bloco − 1) / 2, chega-se à média.
    # Ex.: 3 empatados nas posições 4, 5 e 6 recebem 4 + (3 − 1) / 2 = 5.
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


# Para a explicação do 1º colocado: pilar -> (indicador, coluna, sentido, formato).
EXPLICACAO = [
    ("demanda", "domicílios urbanos", "domicilios_urbanos", "maior é melhor", "{:,.0f}"),
    ("saturacao", "densidade (acessos/100 hab.)", "densidade", "menor é melhor", "{:.1f}"),
    ("renda", "renda per capita média (R$)", "renda_pc_media", "maior é melhor", "{:,.0f}"),
    ("concorrencia", "HHI (0 a 10.000)", "hhi", "menor é melhor", "{:,.0f}"),
    ("conversao", "participação da Vivo (%)", "part_vivo", "menor é melhor", "{:.1%}"),
]


def br(texto: str) -> str:
    """Troca a notação americana pela brasileira: 11,926.5 -> 11.926,5."""
    return texto.replace(",", "_").replace(".", ",").replace("_", ".")


def explicar_primeiro(con: duckdb.DuckDBPyConnection, modo: str) -> None:
    """Mostra, pilar por pilar, por que o 1º colocado do modo está lá.

    Para cada pilar: o valor do indicador, a mediana do modo (para comparar), o
    percentil (0 a 1, já no sentido "1 = melhor") e quantos pontos ele soma no
    score. Com pesos iguais, cada pilar vale 100 ÷ número de pilares: um percentil
    de 0,9 no Expandir (4 pilares) soma 0,9 × 25 = 22,5 pontos.
    """
    pilares = [e for e in EXPLICACAO if modo == "Converter" or e[0] != "conversao"]
    pontos_por_pilar = 100 / len(pilares)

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
        tabela.append((
            indicador,
            br(fmt.format(linha[coluna])),
            br(fmt.format(mediana)),
            sentido,
            br(f"{percentil:.2f}"),
            br(f"{percentil * pontos_por_pilar:.1f} de {pontos_por_pilar:.0f}"),
        ))
    imprimir_tabela(["indicador", "valor", "mediana_do_modo", "sentido", "percentil", "pontos"], tabela)

    alertas = [nome for nome, chave in (("sub-declaração", "alerta_sub_declaracao"),
                                        ("queda forte em 12 meses", "alerta_queda_12m"),
                                        ("satélite urbano", "alerta_satelite_urbano"),
                                        ("mercado já com fibra", "alerta_mercado_com_fibra")) if linha[chave]]
    cresc = linha["crescimento_12m"]
    print(f"    crescimento em 12 meses: {cresc:+.0%}" if cresc is not None else "    crescimento: sem dado")
    print(f"    alertas: {', '.join(alertas) if alertas else 'nenhum'}")


def main() -> None:
    if not GOLD_PARQUET.exists():
        print(f"[erro] arquivo gold não encontrado em {GOLD_PARQUET}. Rode antes: python -m src.build")
        raise SystemExit(1)

    con = duckdb.connect()  # banco em memória: nada é gravado
    carregar(con)

    resultados: dict[str, list[tuple]] = {"Expandir": [], "Converter": []}
    for nome, pesos, coluna_renda in montar_cenarios():
        for modo, spearman, mantidos, top20, pos_1o in comparar(con, expressao_score(pesos, coluna_renda)):
            # O pilar 'conversao' não existe no Expandir: cenários sobre ele não mudam nada lá.
            if modo == "Expandir" and "conversao" in nome:
                continue
            resultados[modo].append((nome, spearman, f"{mantidos} de {top20}", pos_1o))

    # Cenário com os pesos definidos pelos dados (python -m src.pesos). Os pesos CRITIC
    # são diferentes em cada modo, então cada modo tem a sua expressão, e de cada
    # comparação só se aproveita a linha do próprio modo.
    if GOLD_PESOS.exists():
        critic = json.loads(GOLD_PESOS.read_text(encoding="utf-8"))
        for modo in ("Expandir", "Converter"):
            pesos = {"conversao": 0.0, **critic[modo]}   # no Expandir, 'conversao' não entra
            for m, spearman, mantidos, top20, pos_1o in comparar(con, expressao_score(pesos, "p_renda")):
                if m == modo:
                    resultados[modo].append(
                        ("pesos CRITIC (dados)", spearman, f"{mantidos} de {top20}", pos_1o)
                    )

    print("== Análise de sensibilidade: cada cenário comparado com o score padrão (pesos iguais) ==")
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
