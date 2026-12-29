"""Checagens de qualidade do banco (data/radar.duckdb), só leitura.

Uso: python -m src.checks, depois do build. Cada checagem é uma consulta que devolve
as linhas com problema (zero linhas = passou). Todas rodam; sai com código 1 se
alguma falhou.
"""

import os
import sys
from dataclasses import dataclass
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[1]
DB_PATH = ROOT / "data" / "radar.duckdb"
MAX_EXEMPLOS = 10  # linhas com problema mostradas por checagem


@dataclass
class Checagem:
    """Uma regra que os dados nunca podem quebrar."""

    nome: str
    porque: str  # o que dá errado se a regra for quebrada
    sql: str  # devolve as linhas com problema (zero = passou)


# -----------------------------------------------------------------------------
# Camada clean (01_clean.sql)
# -----------------------------------------------------------------------------


def checar_codigo_ibge(tabela: str) -> Checagem:
    """Monta a mesma checagem de chave para cada tabela do IBGE."""
    return Checagem(
        nome=f"{tabela}: cod_ibge único, sem nulos e com 7 dígitos",
        porque="é a chave de todos os joins; duplicado multiplica linhas, inválido some do join",
        # regexp_full_match(NULL) dá NULL: sem o 'IS NULL', um código nulo passaria.
        sql=f"""
            SELECT cod_ibge, count(*) AS linhas
            FROM {tabela}
            GROUP BY cod_ibge
            HAVING count(*) > 1
                OR cod_ibge IS NULL
                OR NOT regexp_full_match(cod_ibge, '[0-9]{{7}}')
        """,
    )


CHECAGENS_CLEAN = [
    checar_codigo_ibge("clean_populacao"),
    checar_codigo_ibge("clean_censo_domicilios"),
    checar_codigo_ibge("clean_censo_renda"),
    Checagem(
        nome="clean_populacao: população > 0 em todos os municípios",
        porque="é o denominador da densidade",
        sql="""
            SELECT cod_ibge, nome_municipio, populacao_2026
            FROM clean_populacao
            WHERE populacao_2026 IS NULL OR populacao_2026 <= 0
        """,
    ),
    Checagem(
        nome="SIDRA 9922 bruto: 6 linhas por município (2 variáveis x 3 situações)",
        porque="o max(...) FILTER do pivô esconderia uma linha duplicada em silêncio",
        sql="""
            SELECT D1C AS cod_ibge, count(*) AS linhas
            FROM read_json('data/raw/censo2022_t9922_domicilios_situacao.json')
            WHERE regexp_full_match(D1C, '[0-9]{7}')
            GROUP BY D1C
            HAVING count(*) <> 6
        """,
    ),
    Checagem(
        nome="SIDRA 10295 bruto: 2 linhas por município (média e mediana)",
        porque="o max(...) FILTER do pivô esconderia uma linha duplicada em silêncio",
        # Mesmos filtros do 01_clean.sql.
        sql="""
            SELECT D1C AS cod_ibge, count(*) AS linhas
            FROM read_json('data/raw/censo2022_t10295_renda_per_capita.json')
            WHERE regexp_full_match(D1C, '[0-9]{7}')
              AND D4C = '6794' AND D5C = '95251' AND D6C = '95253'
            GROUP BY D1C
            HAVING count(*) <> 2
        """,
    ),
    Checagem(
        nome="clean_acessos: nenhum grupo_economico nulo",
        porque="no HHI, todas as linhas sem grupo virariam um único 'concorrente NULL'",
        sql="""
            SELECT cnpj, mes, count(*) AS linhas, sum(acessos) AS acessos
            FROM clean_acessos
            WHERE grupo_economico IS NULL
            GROUP BY cnpj, mes
        """,
    ),
    Checagem(
        nome="acessos_mediana: Vivo com acessos INTERNET > 0 na janela de referência",
        porque="sem Vivo, o modo Converter e a participação da Vivo perdem o sentido",
        # Parte de parametros (LEFT JOIN): sem linha da Vivo, devolve 0 e falha.
        sql="""
            SELECT p.mes_ref, coalesce(sum(m.acessos), 0) AS acessos_vivo
            FROM parametros AS p
            LEFT JOIN acessos_mediana AS m
                   ON m.periodo = 'ref' AND m.is_vivo
            GROUP BY p.mes_ref
            HAVING coalesce(sum(m.acessos), 0) <= 0
        """,
    ),
    Checagem(
        nome="clean_anatel_total: uma linha por mês",
        porque="é a referência para validar as somas mensais",
        sql="""
            SELECT mes, count(*) AS linhas
            FROM clean_anatel_total
            GROUP BY mes
            HAVING count(*) > 1
        """,
    ),
    Checagem(
        nome="clean_acessos: soma mensal = arquivo Total da Anatel",
        porque="prova que o UNPIVOT e a leitura dos CSVs não perderam nem duplicaram acessos",
        # Diferença 0, exceto jan-mar/2026 (~26 mil abaixo do Total; notas, seção 3).
        sql="""
            WITH somas AS (
                SELECT mes, sum(acessos) AS soma_clean
                FROM clean_acessos
                GROUP BY mes
            )
            SELECT s.mes, t.acessos AS total_anatel, s.soma_clean,
                   s.soma_clean - t.acessos AS diferenca
            FROM somas AS s
            LEFT JOIN clean_anatel_total AS t USING (mes)
            WHERE t.acessos IS NULL   -- mês sem linha no Total
               OR CASE WHEN s.mes BETWEEN DATE '2026-01-01' AND DATE '2026-03-01'
                       THEN abs(s.soma_clean - t.acessos) > 30000
                       ELSE s.soma_clean <> t.acessos
                  END
            ORDER BY s.mes
        """,
    ),
]


# -----------------------------------------------------------------------------
# Tabela indicadores (02_indicadores.sql)
# -----------------------------------------------------------------------------

# Boa Esperança do Norte/MT (criado em 2025): sem Censo 2022 nem Anatel 2025.
MUNICIPIOS_SEM_CENSO = "'5101837'"

CHECAGENS_INDICADORES = [
    Checagem(
        nome="parametros: exatamente 1 linha",
        porque="o CROSS JOIN com parametros multiplicaria todas as linhas se houvesse mais de uma",
        sql="""
            SELECT count(*) AS linhas
            FROM parametros
            HAVING count(*) <> 1
        """,
    ),
    Checagem(
        nome="parametros: os 6 meses das duas janelas têm acessos INTERNET em clean_acessos",
        porque="uma data errada (ex.: 2026-08-15) ou um mês que falta não dá erro: só zera a mediana em silêncio",
        # Sem o mês seguinte, a mediana viraria "o menor dos outros dois" sem aviso.
        sql="""
            WITH centros AS (
                SELECT 'ref' AS periodo, mes_ref AS centro FROM parametros
                UNION ALL
                SELECT 'comp', mes_comp FROM parametros
            ),
            meses AS (
                SELECT periodo, CAST(centro + INTERVAL (d) MONTH AS DATE) AS mes
                FROM centros, (SELECT unnest([-1, 0, 1]) AS d)
            )
            SELECT m.periodo, m.mes, coalesce(sum(a.acessos), 0) AS acessos
            FROM meses AS m
            LEFT JOIN clean_acessos AS a
                   ON a.mes = m.mes AND a.tipo_produto = 'INTERNET'
            GROUP BY m.periodo, m.mes
            HAVING coalesce(sum(a.acessos), 0) <= 0
        """,
    ),
    Checagem(
        nome="acessos_mediana: confere com uma mediana recalculada a partir de clean_acessos",
        porque="é a base de todos os indicadores; um mês trocado ou uma combinação perdida mudaria tudo",
        # Recalcula a mediana ordenando os 3 meses e compara nos dois sentidos
        # (EXCEPT ALL conta linhas duplicadas).
        sql="""
            WITH centros AS (
                SELECT 'ref' AS periodo, mes_ref AS centro FROM parametros
                UNION ALL
                SELECT 'comp', mes_comp FROM parametros
            ),
            por_mes AS (
                SELECT c.periodo, a.cod_ibge, a.cnpj, a.grupo_economico, a.is_vivo,
                       a.tipo_pessoa, a.meio_acesso,
                       datediff('month', c.centro, a.mes) AS d,   -- -1, 0 ou 1
                       sum(a.acessos) AS acessos
                FROM clean_acessos AS a
                JOIN centros AS c
                  ON abs(datediff('month', c.centro, a.mes)) <= 1
                WHERE a.tipo_produto = 'INTERNET'
                GROUP BY ALL
            ),
            recalculada AS (
                SELECT periodo, cod_ibge, cnpj, grupo_economico, is_vivo, tipo_pessoa, meio_acesso,
                       list_sort([
                           coalesce(sum(acessos) FILTER (WHERE d = -1), 0),
                           coalesce(sum(acessos) FILTER (WHERE d = 0), 0),
                           coalesce(sum(acessos) FILTER (WHERE d = 1), 0)
                       ])[2] AS acessos
                FROM por_mes
                GROUP BY ALL
            ),
            no_banco AS (
                SELECT periodo, cod_ibge, cnpj, grupo_economico, is_vivo, tipo_pessoa, meio_acesso, acessos
                FROM acessos_mediana
            )
            (SELECT 'só no banco' AS onde, * FROM (SELECT * FROM no_banco EXCEPT ALL SELECT * FROM recalculada))
            UNION ALL
            (SELECT 'só recalculada' AS onde, * FROM (SELECT * FROM recalculada EXCEPT ALL SELECT * FROM no_banco))
        """,
    ),
    Checagem(
        nome="acessos_mediana: uma linha por combinação (chave única)",
        porque="uma combinação repetida somaria os acessos duas vezes em todos os indicadores",
        sql="""
            SELECT periodo, cod_ibge, cnpj, grupo_economico, is_vivo, tipo_pessoa, meio_acesso,
                   count(*) AS linhas
            FROM acessos_mediana
            GROUP BY ALL
            HAVING count(*) > 1
        """,
    ),
    checar_codigo_ibge("indicadores"),
    Checagem(
        nome="indicadores: um município para cada município da população 2026 (5.571)",
        porque="o CLAUDE.md pede a contagem de municípios; um join errado perderia ou duplicaria linhas",
        sql="""
            SELECT *
            FROM (
                SELECT (SELECT count(*) FROM indicadores)     AS em_indicadores,
                       (SELECT count(*) FROM clean_populacao) AS em_populacao
            )
            WHERE em_indicadores <> em_populacao
        """,
    ),
    Checagem(
        nome="indicadores: soma dos acessos = soma da mediana da janela de referência",
        porque="prova que nenhum join perdeu ou duplicou acessos entre acessos_mediana e indicadores",
        # IS DISTINCT FROM: NULL vs 0 conta como diferente (com '<>' daria NULL).
        sql="""
            WITH esperado AS (
                SELECT sum(acessos) AS acessos FROM acessos_mediana WHERE periodo = 'ref'
            ),
            obtido AS (
                SELECT sum(acessos) AS acessos FROM indicadores
            )
            SELECT esperado.acessos AS em_acessos_mediana, obtido.acessos AS em_indicadores
            FROM esperado, obtido
            WHERE esperado.acessos IS DISTINCT FROM obtido.acessos
        """,
    ),
    Checagem(
        nome="indicadores: acessos não nulo em todos os municípios",
        porque="município sem acessos declarados deve valer 0; NULL vira '0 domicílios sem banda larga'",
        sql="""
            SELECT cod_ibge, nome_municipio, uf
            FROM indicadores
            WHERE acessos IS NULL
        """,
    ),
    Checagem(
        nome="indicadores: só Boa Esperança do Norte sem Censo e sem crescimento",
        porque="qualquer outro município sem esses dados é um join que falhou",
        # Pega outro município com nulo e também a exceção com dados preenchidos.
        sql=f"""
            SELECT cod_ibge, nome_municipio, uf, domicilios_total, renda_pc_media, crescimento_12m
            FROM indicadores
            WHERE (cod_ibge IN ({MUNICIPIOS_SEM_CENSO})) <> (
                   domicilios_total IS NULL OR domicilios_urbanos IS NULL
                OR part_rural IS NULL OR domicilios_sem_bl IS NULL
                OR renda_pc_media IS NULL OR renda_pc_mediana IS NULL
                OR acessos_12m_antes IS NULL OR crescimento_12m IS NULL
            )
        """,
    ),
    Checagem(
        nome="indicadores: fatias de acessos <= total e densidade >= 0",
        porque="uma fatia maior que o total indica soma duplicada; densidade negativa é impossível",
        # Fibra + satélite cabem no total; a fibra da Vivo cabe na Vivo e na fibra.
        sql="""
            SELECT cod_ibge, nome_municipio, acessos, acessos_pf, acessos_vivo, acessos_vivo_fibra,
                   acessos_fibra, acessos_satelite, densidade
            FROM indicadores
            WHERE acessos < 0
               OR acessos_pf > acessos
               OR acessos_vivo > acessos
               OR acessos_vivo_fibra > acessos_vivo
               OR acessos_vivo_fibra > acessos_fibra
               OR acessos_fibra + acessos_satelite > acessos
               OR densidade < 0
        """,
    ),
    Checagem(
        nome="indicadores: participações e % rural entre 0 e 1",
        porque="o score e o app tratam esses campos como frações",
        # NULL passa aqui (NOT BETWEEN dá NULL); os nulos indevidos são checados acima.
        sql="""
            SELECT cod_ibge, nome_municipio, part_fibra, part_satelite, part_vivo, part_rural
            FROM indicadores
            WHERE part_fibra    NOT BETWEEN 0 AND 1
               OR part_satelite NOT BETWEEN 0 AND 1
               OR part_vivo     NOT BETWEEN 0 AND 1
               OR part_rural    NOT BETWEEN 0 AND 1
        """,
    ),
    Checagem(
        nome="indicadores: domicílios sem banda larga entre 0 e o total de domicílios",
        porque="aparece na ficha (casas a conquistar); fora disso, o piso em 0 ou o CASE falharam",
        sql="""
            SELECT cod_ibge, nome_municipio, domicilios_total, acessos_pf, domicilios_sem_bl
            FROM indicadores
            WHERE domicilios_sem_bl < 0
               OR domicilios_sem_bl > domicilios_total
               OR (domicilios_sem_bl IS NULL) <> (domicilios_total IS NULL)
        """,
    ),
    Checagem(
        nome="indicadores: HHI entre 0 e 10.000 e >= 10.000 / n_concorrentes",
        porque="fora disso, as participações ou a definição de concorrente estão erradas",
        # Tolerância para o arredondamento do DOUBLE; HHI nulo só sem acessos.
        sql="""
            SELECT cod_ibge, nome_municipio, acessos, n_concorrentes, hhi
            FROM indicadores
            WHERE (hhi IS NULL) <> (acessos = 0)
               OR hhi < 0
               OR hhi > 10000 + 1e-6
               OR hhi < 10000.0 / n_concorrentes - 1e-6
        """,
    ),
    Checagem(
        nome="participações de mercado: entre 0 e 1 e somando 1 em cada município",
        porque="o CLAUDE.md pede esta checagem; uma participação fora de 0-1 indica acessos negativos",
        # Recalcula as participações com a mesma definição de concorrente do 02
        # (se uma mudar, a outra muda junto).
        sql="""
            WITH concorrentes AS (
                SELECT cod_ibge,
                       CASE WHEN grupo_economico = 'OUTROS' THEN 'CNPJ ' || cnpj
                            ELSE grupo_economico
                       END AS concorrente,
                       sum(acessos) AS acessos
                FROM acessos_mediana
                WHERE periodo = 'ref'
                GROUP BY ALL
            ),
            participacoes AS (
                SELECT cod_ibge,
                       acessos / NULLIF(sum(acessos) OVER (PARTITION BY cod_ibge), 0) AS part
                FROM concorrentes
            )
            SELECT cod_ibge, count(*) AS concorrentes, sum(part) AS soma,
                   min(part) AS menor, max(part) AS maior
            FROM participacoes
            GROUP BY cod_ibge
            HAVING abs(sum(part) - 1) > 1e-9 OR min(part) < 0 OR max(part) > 1
        """,
    ),
    Checagem(
        nome="clean_acessos: cada CNPJ em um só grupo econômico em cada mês das duas janelas",
        porque="um CNPJ em dois grupos no mesmo mês entraria nas duas medianas e seria contado duas vezes",
        # Trocar de grupo entre meses é permitido (fusões); dois grupos no mesmo mês, não.
        sql="""
            WITH centros AS (
                SELECT mes_ref AS centro FROM parametros
                UNION ALL
                SELECT mes_comp FROM parametros
            )
            SELECT a.cnpj, a.mes, count(DISTINCT a.grupo_economico) AS grupos,
                   string_agg(DISTINCT a.grupo_economico, ' | ') AS quais
            FROM clean_acessos AS a
            JOIN centros AS c ON abs(datediff('month', c.centro, a.mes)) <= 1
            GROUP BY a.cnpj, a.mes
            HAVING count(DISTINCT a.grupo_economico) > 1
        """,
    ),
    Checagem(
        nome="provedores_sumidos: confere com um recálculo mês a mês a partir de clean_acessos",
        porque="é a base do alerta de provedor sumido; um mês trocado acusaria provedor que ainda declara",
        # Outro caminho: grade completa de 13 meses (d = meses até o mês de referência), com 0
        # onde não houve envio, e a mediana pronta do DuckDB.
        sql="""
            WITH pares AS (
                SELECT a.cod_ibge, a.cnpj, datediff('month', p.mes_ref, a.mes) AS d, sum(a.acessos) AS acessos
                FROM clean_acessos AS a, parametros AS p
                WHERE a.tipo_produto = 'INTERNET' AND a.acessos > 0
                  AND datediff('month', p.mes_ref, a.mes) BETWEEN -11 AND 1
                GROUP BY ALL
            ),
            grade AS (
                SELECT c.cod_ibge, c.cnpj, g.d, coalesce(q.acessos, 0) AS acessos
                FROM (SELECT DISTINCT cod_ibge, cnpj FROM pares) AS c
                CROSS JOIN (SELECT unnest(range(-11, 2)) AS d) AS g
                LEFT JOIN pares AS q USING (cod_ibge, cnpj, d)
            ),
            sumidos AS (
                SELECT cod_ibge, cnpj,
                       median(acessos) FILTER (WHERE d BETWEEN -10 AND -2) AS antes,
                       max(d) FILTER (WHERE acessos > 0)                   AS ultimo
                FROM grade
                GROUP BY cod_ibge, cnpj
                HAVING sum(acessos) FILTER (WHERE d >= 0) = 0
                   AND median(acessos) FILTER (WHERE d BETWEEN -10 AND -2) > 0
            ),
            hoje AS (
                SELECT cod_ibge, cnpj, sum(acessos) AS acessos
                FROM acessos_mediana WHERE periodo = 'ref' GROUP BY cod_ibge, cnpj
            ),
            saltos AS (
                SELECT s.cod_ibge, s.cnpj,
                       least(any_value(h.acessos),
                             max(o.acessos) FILTER (WHERE o.d IN (s.ultimo + 1, s.ultimo + 2)))
                       - min(o.acessos) FILTER (WHERE o.d IN (s.ultimo - 1, s.ultimo)) AS salto
                FROM sumidos AS s
                JOIN grade AS o ON o.cod_ibge = s.cod_ibge AND o.cnpj <> s.cnpj
                JOIN hoje  AS h ON h.cod_ibge = o.cod_ibge AND h.cnpj = o.cnpj
                GROUP BY s.cod_ibge, s.cnpj, o.cnpj
            ),
            recalculada AS (
                SELECT s.cod_ibge, s.cnpj, CAST(s.antes AS BIGINT) AS acessos_antes,
                       CAST(greatest(coalesce(max(t.salto), 0), 0) AS BIGINT) AS maior_salto_outro
                FROM sumidos AS s
                LEFT JOIN saltos AS t USING (cod_ibge, cnpj)
                GROUP BY ALL
            ),
            no_banco AS (
                SELECT cod_ibge, cnpj, acessos_antes, maior_salto_outro FROM provedores_sumidos
            )
            (SELECT 'só no banco' AS onde, * FROM (SELECT * FROM no_banco EXCEPT ALL SELECT * FROM recalculada))
            UNION ALL
            (SELECT 'só recalculada' AS onde, * FROM (SELECT * FROM recalculada EXCEPT ALL SELECT * FROM no_banco))
        """,
    ),
    Checagem(
        nome="indicadores: renda per capita > 0",
        porque="renda zero ou negativa é impossível e distorceria o pilar de poder aquisitivo",
        sql="""
            SELECT cod_ibge, nome_municipio, renda_pc_media, renda_pc_mediana
            FROM indicadores
            WHERE renda_pc_media <= 0 OR renda_pc_mediana <= 0
        """,
    ),
]


# -----------------------------------------------------------------------------
# Tabela score e arquivo gold (03_score.sql)
# -----------------------------------------------------------------------------

# Mesmos cortes da CTE regras do 03_score.sql.
MIN_VIVO_FIBRA_CONVERTER = 100
MAX_DENSIDADE_SUB_DECLARACAO = 1.0
MIN_PARTE_DA_MEDIANA_UF = 0.10
MAX_CRESCIMENTO_QUEDA = -0.30
MIN_PARTE_PROVEDOR_SUMIDO = 0.20
MAX_PARTE_REPOSTA = 0.80
GOLD_PARQUET = "data/gold/municipios.parquet"
GOLD_MALHA = "data/gold/malha_municipios.geojson"  # gerado por python -m src.malha
GOLD_PESOS = "data/gold/pesos_critic.json"         # gerado por python -m src.pesos

# Pilares de cada modo, como VALUES do SQL.
PILARES_ESPERADOS = {
    "Expandir": ["demanda", "saturacao", "renda", "concorrencia"],
    "Converter": ["demanda", "saturacao", "renda", "concorrencia", "conversao"],
}
VALORES_PILARES_ESPERADOS = ", ".join(
    f"('{modo}', '{pilar}')" for modo, pilares in PILARES_ESPERADOS.items() for pilar in pilares
)

# Sem score de propósito: 'Sem dados' e, no Expandir, a possível sub-declaração.
FORA_DO_RANKING = "(modo = 'Sem dados' OR (modo = 'Expandir' AND alerta_sub_declaracao))"

CHECAGENS_SCORE = [
    checar_codigo_ibge("score"),
    Checagem(
        nome="score: um município para cada município da população 2026",
        porque="um join errado no 03 perderia ou duplicaria linhas",
        sql="""
            SELECT *
            FROM (
                SELECT (SELECT count(*) FROM score)           AS em_score,
                       (SELECT count(*) FROM clean_populacao) AS em_populacao
            )
            WHERE em_score <> em_populacao
        """,
    ),
    Checagem(
        nome="score: modo coerente com a regra (fibra da Vivo) e 'Sem dados' só na exceção conhecida",
        porque="um município no modo errado é comparado com os municípios errados",
        sql=f"""
            SELECT cod_ibge, nome_municipio, modo, acessos_vivo_fibra
            FROM score
            WHERE modo IS NULL
               OR modo NOT IN ('Expandir', 'Converter', 'Sem dados')
               OR (modo = 'Sem dados') <> (cod_ibge IN ({MUNICIPIOS_SEM_CENSO}))
               OR (modo <> 'Sem dados'
                   AND (modo = 'Converter') <> (acessos_vivo_fibra >= {MIN_VIVO_FIBRA_CONVERTER}))
        """,
    ),
    Checagem(
        nome="score: nenhuma entrada do ranking é NULL",
        porque="o PERCENT_RANK não devolve NULL para entrada NULL: ele daria percentil alto a ela",
        sql="""
            SELECT cod_ibge, nome_municipio, modo, domicilios_urbanos, densidade, renda_pc_media, hhi, part_vivo
            FROM score
            WHERE modo <> 'Sem dados'
              AND (domicilios_urbanos IS NULL OR densidade IS NULL OR renda_pc_media IS NULL
                   OR hhi IS NULL OR (modo = 'Converter' AND part_vivo IS NULL))
        """,
    ),
    Checagem(
        nome="score: percentis entre 0 e 1, NULL só onde devem ser",
        porque="o score é a média ponderada dos percentis; um percentil fora de 0-1 ou faltando muda a nota",
        sql=f"""
            SELECT cod_ibge, nome_municipio, modo, p_demanda, p_saturacao, p_renda,
                   p_concorrencia, p_espaco_conversao
            FROM score
            WHERE (p_demanda IS NULL OR p_saturacao IS NULL OR p_renda IS NULL OR p_concorrencia IS NULL)
                  <> {FORA_DO_RANKING}
               OR (p_espaco_conversao IS NULL) <> (modo <> 'Converter')
               OR p_demanda NOT BETWEEN 0 AND 1 OR p_saturacao NOT BETWEEN 0 AND 1
               OR p_renda NOT BETWEEN 0 AND 1 OR p_concorrencia NOT BETWEEN 0 AND 1
               OR p_espaco_conversao NOT BETWEEN 0 AND 1
        """,
    ),
    Checagem(
        nome="score: sentido de cada percentil (teste de correlação, por modo)",
        porque="um DESC trocado inverte o pilar (ex.: densidade alta viraria 'melhor') sem erro nenhum",
        # "Maior é melhor" -> correlação positiva com o indicador; "menor" -> negativa.
        sql="""
            WITH c AS (
                SELECT modo,
                       corr(p_demanda, domicilios_urbanos)  AS demanda,
                       corr(p_renda, renda_pc_media)        AS renda,
                       corr(p_saturacao, densidade_score)   AS saturacao,
                       corr(p_concorrencia, hhi)            AS concorrencia,
                       corr(p_espaco_conversao, part_vivo)  AS conversao
                FROM score
                WHERE modo <> 'Sem dados'
                GROUP BY modo
            )
            SELECT modo, demanda, renda, saturacao, concorrencia, conversao
            FROM c
            WHERE NOT (demanda > 0 AND renda > 0 AND saturacao < 0 AND concorrencia < 0)
               OR (modo = 'Converter' AND NOT conversao < 0)
        """,
    ),
    Checagem(
        nome="score: entre 0 e 100 e igual à média ponderada recalculada dos percentis",
        porque="o app repete esta fórmula com outros pesos; se ela divergir aqui, diverge lá",
        sql=f"""
            SELECT cod_ibge, nome_municipio, modo, score
            FROM score
            WHERE (score IS NULL) <> {FORA_DO_RANKING}
               OR score NOT BETWEEN 0 AND 100
               OR abs(score - 100 * CASE modo
                       WHEN 'Expandir'  THEN 0.25 * p_demanda + 0.30 * p_saturacao + 0.30 * p_renda
                                              + 0.15 * p_concorrencia
                       WHEN 'Converter' THEN (p_demanda + p_saturacao + p_renda + p_concorrencia
                                              + p_espaco_conversao) / 5
                  END) > 1e-9
        """,
    ),
    Checagem(
        nome="score: posição de 1 a N em cada modo, e cada modo com mais de 1 município",
        porque="com 1 município só, o PERCENT_RANK daria 0 a ele; posições fora de 1..N indicam erro no RANK",
        sql="""
            SELECT modo, count(score) AS com_score, min(posicao_no_modo) AS primeira,
                   max(posicao_no_modo) AS ultima, count(posicao_no_modo) AS com_posicao
            FROM score
            GROUP BY modo
            HAVING (modo <> 'Sem dados' AND (count(score) < 2 OR min(posicao_no_modo) <> 1
                                             OR max(posicao_no_modo) > count(score)
                                             OR count(posicao_no_modo) <> count(score)))
                OR (modo = 'Sem dados' AND count(posicao_no_modo) > 0)
        """,
    ),
    Checagem(
        nome="score: sub-declaração segue a regra (e só ela tira município do Expandir)",
        porque="um corte errado tiraria do ranking municípios bons ou deixaria dado falso no topo",
        sql=f"""
            WITH m AS (
                SELECT *, median(densidade) OVER (PARTITION BY modo, uf) AS mediana_uf FROM score
            )
            SELECT cod_ibge, nome_municipio, uf, modo, densidade, mediana_uf, alerta_sub_declaracao
            FROM m
            WHERE modo <> 'Sem dados'
              AND alerta_sub_declaracao IS DISTINCT FROM (
                    densidade < {MAX_DENSIDADE_SUB_DECLARACAO}
                    OR (modo = 'Expandir' AND densidade < {MIN_PARTE_DA_MEDIANA_UF} * mediana_uf))
        """,
    ),
    Checagem(
        nome="score: densidade_score só difere da densidade no Expandir com queda forte, e nunca é menor",
        porque="é a densidade que entra na nota; trocada fora da regra, mudaria pontos sem ninguém ver",
        # 100 × acessos antes ÷ população = a densidade de 12 meses antes.
        sql=f"""
            SELECT cod_ibge, nome_municipio, modo, densidade, densidade_score, crescimento_12m
            FROM score
            WHERE modo <> 'Sem dados'
              AND (densidade_score IS NULL
                   OR abs(densidade_score - CASE
                        WHEN modo = 'Expandir' AND crescimento_12m < {MAX_CRESCIMENTO_QUEDA}
                            THEN greatest(densidade, 100.0 * acessos_12m_antes / populacao_2026)
                        ELSE densidade
                      END) > 1e-9)
        """,
    ),
    Checagem(
        nome="score: alertas nunca NULL",
        porque="um NULL quebraria um filtro simples no app (df[df['alerta_...']])",
        sql="""
            SELECT cod_ibge, nome_municipio, alerta_sub_declaracao, alerta_satelite_urbano, alerta_queda_12m,
                   alerta_mercado_com_fibra, alerta_provedor_sumido
            FROM score
            WHERE alerta_sub_declaracao IS NULL OR alerta_satelite_urbano IS NULL OR alerta_queda_12m IS NULL
               OR alerta_mercado_com_fibra IS NULL OR alerta_provedor_sumido IS NULL
        """,
    ),
    Checagem(
        nome="score: alerta de mercado com fibra só no Expandir",
        porque="no Converter, disputar clientes com a rede que já existe é o objetivo do modo",
        sql="""
            SELECT cod_ibge, nome_municipio, modo
            FROM score
            WHERE alerta_mercado_com_fibra AND modo <> 'Expandir'
        """,
    ),
    Checagem(
        nome="score: alerta de provedor sumido segue a regra e vem com o nome e o tamanho de quem sumiu",
        porque="um corte errado acusaria uma venda, ou repetiria o aviso onde já há alerta de queda",
        sql=f"""
            SELECT s.cod_ibge, s.nome_municipio, s.modo, s.alerta_provedor_sumido, s.provedor_sumido,
                   s.acessos_provedor_sumido
            FROM score AS s
            WHERE s.alerta_provedor_sumido IS DISTINCT FROM (
                    s.modo = 'Expandir' AND s.score IS NOT NULL AND NOT s.alerta_queda_12m
                    AND EXISTS (
                        SELECT 1 FROM provedores_sumidos AS v
                        WHERE v.cod_ibge = s.cod_ibge
                          AND v.acessos_antes / (s.acessos + v.acessos_antes) >= {MIN_PARTE_PROVEDOR_SUMIDO}
                          AND v.maior_salto_outro / v.acessos_antes < {MAX_PARTE_REPOSTA}))
               OR (s.provedor_sumido IS NOT NULL) <> s.alerta_provedor_sumido
               OR (s.acessos_provedor_sumido IS NOT NULL) <> s.alerta_provedor_sumido
        """,
    ),
    Checagem(
        nome="gold: o Parquet tem exatamente as mesmas linhas da tabela score",
        porque="é o arquivo que o app lê; pega um Parquet desatualizado ou parcial",
        # EXCEPT ALL nos dois sentidos (conta linhas duplicadas).
        sql=f"""
            (SELECT 'só no Parquet' AS onde, cod_ibge, nome_municipio, score
             FROM (SELECT * FROM read_parquet('{GOLD_PARQUET}') EXCEPT ALL SELECT * FROM score))
            UNION ALL
            (SELECT 'só na tabela score' AS onde, cod_ibge, nome_municipio, score
             FROM (SELECT * FROM score EXCEPT ALL SELECT * FROM read_parquet('{GOLD_PARQUET}')))
        """,
    ),
    Checagem(
        nome="gold: cod_ibge continua texto e mes_ref é o de parametros",
        porque="código numérico perde o zero à esquerda; mes_ref errado engana quem abre o arquivo",
        sql=f"""
            SELECT typeof(g.cod_ibge) AS tipo_cod_ibge, g.mes_ref, p.mes_ref AS mes_ref_parametros
            FROM read_parquet('{GOLD_PARQUET}') AS g
            CROSS JOIN parametros AS p
            WHERE typeof(g.cod_ibge) <> 'VARCHAR' OR g.mes_ref IS DISTINCT FROM p.mes_ref
            LIMIT 5
        """,
    ),
    Checagem(
        nome="gold: a malha do mapa tem exatamente os municípios da tabela score, com código em texto",
        porque="município sem contorno some do mapa; código numérico na malha não casa com cod_ibge",
        # Lê só o código de cada feature, como JSON, para ver o tipo gravado no arquivo.
        sql=f"""
            WITH malha AS (
                SELECT f.properties.cod_ibge AS cod_json
                FROM (
                    SELECT unnest(features) AS f
                    FROM read_json('{GOLD_MALHA}',
                                   columns = {{'features': 'STRUCT(properties STRUCT(cod_ibge JSON))[]'}},
                                   maximum_object_size = 67108864)
                )
            ),
            codigos AS (
                SELECT cod_json ->> '$' AS cod_ibge, json_type(cod_json) AS tipo FROM malha
            )
            (SELECT 'tipo não é texto' AS problema, cod_ibge FROM codigos WHERE tipo <> 'VARCHAR')
            UNION ALL
            (SELECT 'só na malha', cod_ibge
             FROM (SELECT cod_ibge FROM codigos EXCEPT ALL SELECT cod_ibge FROM score))
            UNION ALL
            (SELECT 'só na tabela score', cod_ibge
             FROM (SELECT cod_ibge FROM score EXCEPT ALL SELECT cod_ibge FROM codigos))
        """,
    ),
    Checagem(
        nome="gold: pesos CRITIC com os pilares de cada modo, todos > 0 e somando 1",
        porque="o app oferece esses pesos como opção; pilar faltando ou soma diferente de 1 mudaria o score",
        # Arquivo ausente: a consulta não roda e conta como falha.
        sql=f"""
            WITH arquivo AS (SELECT content::JSON AS j FROM read_text('{GOLD_PESOS}')),
            esperado AS (
                SELECT * FROM (VALUES {VALORES_PILARES_ESPERADOS}) AS v(modo, pilar)
            ),
            lido AS (
                SELECT m.modo, unnest(json_keys(a.j -> m.modo)) AS pilar, a.j
                FROM arquivo AS a, (VALUES ('Expandir'), ('Converter')) AS m(modo)
            ),
            pesos AS (
                SELECT modo, pilar,
                       CAST(json_extract_string(j, '$.' || modo || '.' || pilar) AS DOUBLE) AS peso
                FROM lido
            )
            (SELECT 'pilar faltando' AS problema, modo, pilar, NULL AS valor
             FROM (SELECT modo, pilar FROM esperado EXCEPT SELECT modo, pilar FROM pesos))
            UNION ALL
            (SELECT 'pilar a mais', modo, pilar, NULL
             FROM (SELECT modo, pilar FROM pesos EXCEPT SELECT modo, pilar FROM esperado))
            UNION ALL
            (SELECT 'peso nulo ou <= 0', modo, pilar, peso FROM pesos WHERE peso IS NULL OR peso <= 0)
            UNION ALL
            (SELECT 'soma diferente de 1', modo, NULL, sum(peso)
             FROM pesos GROUP BY modo HAVING abs(sum(peso) - 1) > 1e-9)
        """,
    ),
]


# -----------------------------------------------------------------------------
# Relatório de investigação: só informa, nunca falha (casos conhecidos, municípios
# que não cruzaram entre as bases, topo de cada modo com os alertas).
# -----------------------------------------------------------------------------


@dataclass
class Relatorio:
    """Uma lista para olhar, não uma regra."""

    nome: str
    como_ler: str  # o que cada coluna quer dizer / o que procurar
    sql: str


RELATORIOS = [
    Relatorio(
        nome="Municípios que não cruzaram entre as bases",
        como_ler=(
            "esperado: só Boa Esperança do Norte (5101837), sem Censo e sem Anatel na janela "
            "de comparação; 'falta' na Anatel = soma das medianas da janela igual a 0"
        ),
        # concat_ws pula os NULL: só sobram as bases que faltam. A 2ª parte lista
        # códigos que a Anatel tem e a população 2026 não.
        sql="""
            WITH ref AS (
                SELECT cod_ibge FROM acessos_mediana
                WHERE periodo = 'ref' GROUP BY cod_ibge HAVING sum(acessos) > 0
            ),
            comp AS (
                SELECT cod_ibge FROM acessos_mediana
                WHERE periodo = 'comp' GROUP BY cod_ibge HAVING sum(acessos) > 0
            ),
            faltas AS (
                SELECT pop.cod_ibge, pop.nome_municipio, pop.uf,
                       concat_ws(', ',
                           CASE WHEN d.cod_ibge IS NULL THEN 'Censo domicílios' END,
                           CASE WHEN r.cod_ibge IS NULL THEN 'Censo renda' END,
                           CASE WHEN ref.cod_ibge IS NULL THEN 'Anatel janela ref' END,
                           CASE WHEN comp.cod_ibge IS NULL THEN 'Anatel janela comp' END
                       ) AS falta_em
                FROM clean_populacao AS pop
                LEFT JOIN clean_censo_domicilios AS d USING (cod_ibge)
                LEFT JOIN clean_censo_renda      AS r USING (cod_ibge)
                LEFT JOIN ref  USING (cod_ibge)
                LEFT JOIN comp USING (cod_ibge)
            )
            SELECT cod_ibge, nome_municipio, uf, falta_em
            FROM faltas
            WHERE falta_em <> ''
            UNION ALL
            SELECT DISTINCT a.cod_ibge, NULL, a.uf, 'população 2026 (código só na Anatel)'
            FROM clean_acessos AS a
            WHERE NOT EXISTS (SELECT 1 FROM clean_populacao AS pop WHERE pop.cod_ibge = a.cod_ibge)
        """,
    ),
    Relatorio(
        nome="Densidades mais altas e mais baixas (alertas 1, 9 e 11)",
        como_ler=(
            "mes_anterior/mes_centro/mes_seguinte = soma de cada mês da janela; acessos = soma das "
            "medianas. Se mes_centro destoa e acessos não, a mediana tratou um pico ou vale. "
            "Valor baixo e estável nos 3 meses sugere sub-declaração."
        ),
        sql="""
            WITH meses AS (
                SELECT cod_ibge,
                       sum(m_anterior) AS mes_anterior,
                       sum(m_centro)   AS mes_centro,
                       sum(m_seguinte) AS mes_seguinte
                FROM acessos_mediana
                WHERE periodo = 'ref'
                GROUP BY cod_ibge
            ),
            ordenado AS (
                SELECT i.cod_ibge, i.nome_municipio, i.uf, i.populacao_2026,
                       m.mes_anterior, m.mes_centro, m.mes_seguinte, i.acessos,
                       round(i.densidade, 2) AS densidade, i.acessos_pf,
                       row_number() OVER (ORDER BY i.densidade DESC) AS pos_alta,
                       row_number() OVER (ORDER BY i.densidade)      AS pos_baixa
                FROM indicadores AS i
                LEFT JOIN meses AS m USING (cod_ibge)
            )
            SELECT CASE WHEN pos_alta <= 10 THEN 'alta' ELSE 'baixa' END AS ponta,
                   cod_ibge, nome_municipio, uf, populacao_2026,
                   mes_anterior, mes_centro, mes_seguinte, acessos, densidade, acessos_pf
            FROM ordenado
            WHERE pos_alta <= 10 OR pos_baixa <= 10
            ORDER BY densidade DESC
        """,
    ),
    Relatorio(
        nome="Top 10 de cada modo, com os alertas",
        como_ler=(
            "sub = possível sub-declaração; queda = acessos caíram > 30% em 12 meses (conferir antes "
            "de acreditar na oportunidade); sat = satélite em município urbano (possível demanda reprimida); "
            "fibra = mercado já com fibra (crescer é tirar clientes de quem já tem rede); "
            "sumiu = provedor grande fora dos 2 últimos meses (conferir se ainda atende)"
        ),
        sql="""
            SELECT modo, posicao_no_modo AS pos, nome_municipio, uf, round(score, 1) AS score,
                   round(100 * crescimento_12m) AS cresc_pct,
                   alerta_sub_declaracao AS sub, alerta_queda_12m AS queda, alerta_satelite_urbano AS sat,
                   alerta_mercado_com_fibra AS fibra, alerta_provedor_sumido AS sumiu
            FROM score
            WHERE modo <> 'Sem dados' AND posicao_no_modo <= 10
            ORDER BY modo DESC, posicao_no_modo
        """,
    ),
    Relatorio(
        nome="Alertas de risco no topo de cada modo",
        como_ler="quantos dos 20 e dos 100 primeiros têm alerta de sub-declaração ou de queda em 12 meses",
        sql="""
            SELECT modo,
                   count(*) FILTER (WHERE posicao_no_modo <= 20 AND alerta_sub_declaracao) AS sub_top20,
                   count(*) FILTER (WHERE posicao_no_modo <= 20 AND alerta_queda_12m)      AS queda_top20,
                   count(*) FILTER (WHERE posicao_no_modo <= 100 AND alerta_sub_declaracao) AS sub_top100,
                   count(*) FILTER (WHERE posicao_no_modo <= 100 AND alerta_queda_12m)      AS queda_top100
            FROM score
            WHERE modo <> 'Sem dados'
            GROUP BY modo
            ORDER BY modo DESC
        """,
    ),
    Relatorio(
        nome="Expandir: fora do ranking por possível sub-declaração, por estado",
        como_ler=(
            "abaixo_de_1 = menos de 1 acesso por 100 habitantes; so_pela_mediana = 1 ou mais, "
            "mas menos de 10% da mediana do estado"
        ),
        sql=f"""
            SELECT uf, count(*) AS fora,
                   count(*) FILTER (WHERE densidade < {MAX_DENSIDADE_SUB_DECLARACAO})  AS abaixo_de_1,
                   count(*) FILTER (WHERE densidade >= {MAX_DENSIDADE_SUB_DECLARACAO}) AS so_pela_mediana
            FROM score
            WHERE modo = 'Expandir' AND score IS NULL
            GROUP BY uf
            ORDER BY fora DESC, uf
        """,
    ),
    Relatorio(
        nome="Expandir: municípios com maior participação da Vivo",
        como_ler=(
            "a Vivo tem acessos aqui, mas menos de 100 de fibra (quase sempre cabo metálico legado); "
            "o Expandir não mede presença da Vivo, então eles concorrem como os outros"
        ),
        sql="""
            SELECT nome_municipio, uf, posicao_no_modo AS pos, round(100 * part_vivo, 1) AS pct_vivo,
                   acessos_vivo, acessos_vivo_fibra
            FROM score
            WHERE modo = 'Expandir'
            ORDER BY part_vivo DESC
            LIMIT 10
        """,
    ),
]


# -----------------------------------------------------------------------------
# Execução
# -----------------------------------------------------------------------------


def rodar_checagens(con: duckdb.DuckDBPyConnection, checagens: list[Checagem]) -> int:
    """Roda cada checagem, mostra o resultado e devolve quantas falharam."""
    falhas = 0
    for c in checagens:
        # Consulta que nem roda conta como falha; as outras continuam.
        try:
            cursor = con.execute(c.sql)
            linhas = cursor.fetchall()
        except duckdb.Error as erro:
            falhas += 1
            print(f"[FALHA] {c.nome}")
            print(f"        Por que importa: {c.porque}")
            print(f"        A consulta não rodou: {erro}")
            continue
        if not linhas:
            print(f"[ok]    {c.nome}")
            continue

        falhas += 1
        colunas = [d[0] for d in cursor.description]
        print(f"[FALHA] {c.nome}")
        print(f"        Por que importa: {c.porque}")
        print(f"        {len(linhas)} linha(s) com problema. Exemplos:")
        for linha in linhas[:MAX_EXEMPLOS]:
            pares = ", ".join(f"{col}={val}" for col, val in zip(colunas, linha))
            print(f"          {pares}")
    return falhas


def imprimir_tabela(colunas: list[str], linhas: list[tuple]) -> None:
    """Imprime linhas como uma tabela de texto simples, com colunas alinhadas."""
    textos = [["-" if v is None else str(v) for v in linha] for linha in linhas]
    larguras = [max([len(col)] + [len(t[i]) for t in textos]) for i, col in enumerate(colunas)]
    print("    " + "  ".join(col.ljust(w) for col, w in zip(colunas, larguras)))
    for t in textos:
        print("    " + "  ".join(v.ljust(w) for v, w in zip(t, larguras)))


def mostrar_relatorios(con: duckdb.DuckDBPyConnection, relatorios: list[Relatorio]) -> None:
    """Roda cada relatório e imprime o resultado. Nunca conta como falha."""
    for r in relatorios:
        cursor = con.execute(r.sql)
        linhas = cursor.fetchall()
        print(f"-- {r.nome} ({len(linhas)} linha(s))")
        print(f"   Como ler: {r.como_ler}")
        if linhas:
            imprimir_tabela([d[0] for d in cursor.description], linhas)
        print()


def main() -> None:
    os.chdir(ROOT)  # os SQL usam caminhos relativos à raiz

    if not DB_PATH.exists():
        print(f"[erro] banco não encontrado em {DB_PATH}. Rode antes: python -m src.build")
        sys.exit(1)

    with duckdb.connect(str(DB_PATH), read_only=True) as con:
        print("== Camada clean ==")
        falhas = rodar_checagens(con, CHECAGENS_CLEAN)
        print()
        print("== Tabela indicadores ==")
        falhas += rodar_checagens(con, CHECAGENS_INDICADORES)
        print()
        print("== Tabela score e arquivo gold ==")
        falhas += rodar_checagens(con, CHECAGENS_SCORE)
        total = len(CHECAGENS_CLEAN) + len(CHECAGENS_INDICADORES) + len(CHECAGENS_SCORE)

        print()
        print("== Relatório de investigação (só informa; não conta como falha) ==")
        print()
        mostrar_relatorios(con, RELATORIOS)

    if falhas:
        print(f"Resultado: {falhas} de {total} checagens falharam.")
        sys.exit(1)
    print(f"Resultado: todas as {total} checagens passaram.")


if __name__ == "__main__":
    main()
