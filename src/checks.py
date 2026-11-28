"""Checagens de qualidade do banco (data/radar.duckdb).

Uso, a partir da raiz do projeto e com o venv ativo, depois do build:
    python -m src.checks

Só lê o banco (read_only=True): quem escreve é sempre o src/build.py.

Cada checagem é uma consulta SQL que devolve as linhas COM PROBLEMA:
zero linhas = passou. Assim, quando algo falha, a saída já mostra quais
municípios ou meses estão errados, e não só "falhou".

Todas as checagens rodam, mesmo depois de uma falha, e o resumo sai no fim.
O programa termina com código 1 se alguma falhou e 0 se todas passaram
(é a convenção que ferramentas automáticas usam para saber se deu certo).
"""

import os
import sys
from dataclasses import dataclass
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[1]
DB_PATH = ROOT / "data" / "radar.duckdb"
MAX_EXEMPLOS = 10  # quantas linhas com problema mostrar por checagem


@dataclass
class Checagem:
    """Uma regra que os dados nunca podem quebrar."""

    nome: str  # o que está sendo checado, numa linha
    porque: str  # o que dá errado na pipeline se a regra for quebrada
    sql: str  # consulta que devolve as linhas com problema (zero = passou)


# -----------------------------------------------------------------------------
# Camada clean (01_clean.sql). Origem: docs/notas_dados.md, seção 10.
# -----------------------------------------------------------------------------


def checar_codigo_ibge(tabela: str) -> Checagem:
    """Monta a mesma checagem de chave para cada tabela do IBGE."""
    return Checagem(
        nome=f"{tabela}: cod_ibge único, sem nulos e com 7 dígitos",
        porque="é a chave de todos os joins; duplicado multiplica linhas, inválido some do join",
        # 'OR cod_ibge IS NULL' é necessário: regexp_full_match(NULL, ...) dá NULL,
        # e um HAVING NULL é tratado como falso; sem isso, um código nulo passaria.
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
        # Mesmos filtros do 01_clean.sql: só as categorias Total de sexo, cor e idade.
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
        nome="clean_acessos: Vivo com acessos > 0 no mês de referência",
        porque="sem Vivo, o modo Converter e a participação da Vivo perdem o sentido",
        # Parte de parametros com LEFT JOIN: se não houver nenhuma linha da Vivo,
        # a consulta ainda devolve o mês, com acessos 0, e a checagem falha.
        sql="""
            SELECT p.mes_ref, coalesce(sum(a.acessos), 0) AS acessos_vivo
            FROM parametros AS p
            LEFT JOIN clean_acessos AS a
                   ON a.mes = p.mes_ref AND a.is_vivo
            GROUP BY p.mes_ref
            HAVING coalesce(sum(a.acessos), 0) <= 0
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
        # Diferença tem que ser 0, com uma exceção conhecida e explícita: jan-mar/2026
        # ficam ~26 mil abaixo do Total (revisão posterior da Anatel; notas, seção 3).
        # Uma tolerância genérica (ex.: 0,1% em todo mês) esconderia problemas novos.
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
# Tabela indicadores (02_indicadores.sql). Origem: revisão do sql-reviewer,
# docs/notas_dados.md, seção 10, e as checagens pedidas no CLAUDE.md.
# -----------------------------------------------------------------------------

# Exceção conhecida e explícita: Boa Esperança do Norte/MT foi criado em 2025, não
# existe no Censo 2022 nem na Anatel 2025. Se um dia passar a ter esses dados, a
# checagem abaixo falha e avisa que a exceção ficou desatualizada.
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
        nome="parametros: mes_ref e mes_comp têm acessos INTERNET em clean_acessos",
        porque="uma data errada (ex.: 2026-08-15) não dá erro: só zera os acessos em silêncio",
        sql="""
            WITH meses AS (
                SELECT mes_ref AS mes, 'mes_ref' AS papel FROM parametros
                UNION ALL
                SELECT mes_comp, 'mes_comp' FROM parametros
            )
            SELECT m.papel, m.mes, coalesce(sum(a.acessos), 0) AS acessos
            FROM meses AS m
            LEFT JOIN clean_acessos AS a
                   ON a.mes = m.mes AND a.tipo_produto = 'INTERNET'
            GROUP BY m.papel, m.mes
            HAVING coalesce(sum(a.acessos), 0) <= 0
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
        nome="indicadores: soma dos acessos = soma INTERNET do mês de referência em clean_acessos",
        porque="prova que nenhum join perdeu ou duplicou acessos",
        # IS DISTINCT FROM compara tratando NULL como valor: NULL vs 0 conta como
        # diferente. Com '<>', NULL <> 0 dá NULL, e a linha não apareceria.
        sql="""
            WITH esperado AS (
                SELECT sum(a.acessos) AS acessos
                FROM clean_acessos AS a
                JOIN parametros AS p ON a.mes = p.mes_ref
                WHERE a.tipo_produto = 'INTERNET'
            ),
            obtido AS (
                SELECT sum(acessos) AS acessos FROM indicadores
            )
            SELECT esperado.acessos AS em_clean_acessos, obtido.acessos AS em_indicadores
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
        # A comparação '(é a exceção) <> (tem algum campo nulo)' pega os dois erros:
        # outro município com campo nulo, ou a exceção com dados preenchidos.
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
        # Fibra e satélite são meios de acesso diferentes: somados, também cabem no total.
        sql="""
            SELECT cod_ibge, nome_municipio, acessos, acessos_pf, acessos_vivo,
                   acessos_fibra, acessos_satelite, densidade
            FROM indicadores
            WHERE acessos < 0
               OR acessos_pf > acessos
               OR acessos_vivo > acessos
               OR acessos_fibra + acessos_satelite > acessos
               OR densidade < 0
        """,
    ),
    Checagem(
        nome="indicadores: participações e % rural entre 0 e 1",
        porque="o score e o app tratam esses campos como frações",
        # NULL é permitido (sem acessos ou sem Censo): 'NULL NOT BETWEEN ...' dá NULL,
        # e o WHERE descarta a linha. Quem cuida dos NULL indevidos são as checagens acima.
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
        porque="é o indicador de demanda; fora disso, o piso em 0 ou o CASE falharam",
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
        # Tolerância de 0,000001: o DOUBLE arredonda, e um monopólio pode dar
        # 10000,0000000001. HHI nulo só é aceito em município sem acessos.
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
        # A tabela indicadores guarda só o HHI, então as participações são recalculadas
        # aqui, com a MESMA definição de concorrente do 02_indicadores.sql (se uma mudar,
        # a outra tem que mudar junto). Honestidade: a soma = 1 é garantida pela própria
        # conta (cada parte ÷ total); o que esta checagem pega de fato são valores fora de 0-1.
        sql="""
            WITH concorrentes AS (
                SELECT a.cod_ibge,
                       CASE WHEN a.grupo_economico = 'OUTROS' THEN 'CNPJ ' || a.cnpj
                            ELSE a.grupo_economico
                       END AS concorrente,
                       sum(a.acessos) AS acessos
                FROM clean_acessos AS a
                JOIN parametros AS p ON a.mes = p.mes_ref
                WHERE a.tipo_produto = 'INTERNET'
                GROUP BY ALL
            ),
            participacoes AS (
                SELECT cod_ibge,
                       acessos / sum(acessos) OVER (PARTITION BY cod_ibge) AS part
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
        nome="clean_acessos: cada CNPJ em um só grupo econômico no mês de referência",
        porque="um CNPJ em dois grupos no mesmo mês seria contado como dois concorrentes no HHI",
        sql="""
            SELECT a.cnpj, count(DISTINCT a.grupo_economico) AS grupos,
                   string_agg(DISTINCT a.grupo_economico, ' | ') AS quais
            FROM clean_acessos AS a
            JOIN parametros AS p ON a.mes = p.mes_ref
            GROUP BY a.cnpj
            HAVING count(DISTINCT a.grupo_economico) > 1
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
# Relatório de investigação: NÃO faz o programa falhar. Lista casos conhecidos
# e aceitos que precisam ser olhados (docs/notas_dados.md, alertas 1 e 9), e os
# municípios que não cruzaram entre as bases (pedido do CLAUDE.md).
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
        como_ler="esperado: só Boa Esperança do Norte (5101837), sem Censo e sem Anatel em mes_comp",
        # concat_ws junta os textos com ', ' e pula os NULL: só sobram as bases que faltam.
        # Segunda parte: códigos que a Anatel tem e a população 2026 não (NOT EXISTS).
        sql="""
            WITH ref AS (
                SELECT DISTINCT a.cod_ibge FROM clean_acessos AS a
                JOIN parametros AS p ON a.mes = p.mes_ref WHERE a.tipo_produto = 'INTERNET'
            ),
            comp AS (
                SELECT DISTINCT a.cod_ibge FROM clean_acessos AS a
                JOIN parametros AS p ON a.mes = p.mes_comp WHERE a.tipo_produto = 'INTERNET'
            ),
            faltas AS (
                SELECT pop.cod_ibge, pop.nome_municipio, pop.uf,
                       concat_ws(', ',
                           CASE WHEN d.cod_ibge IS NULL THEN 'Censo domicílios' END,
                           CASE WHEN r.cod_ibge IS NULL THEN 'Censo renda' END,
                           CASE WHEN ref.cod_ibge IS NULL THEN 'Anatel mes_ref' END,
                           CASE WHEN comp.cod_ibge IS NULL THEN 'Anatel mes_comp' END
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
        nome="Densidades mais altas (alerta 1: picos de um mês só)",
        como_ler=(
            "excesso_pico = acessos que passam do maior vizinho (mês anterior ou seguinte), "
            "somados nos CNPJs com mes_ref > 3x esse vizinho; densidade_sem_pico tira esse excesso"
        ),
        # Pico = CNPJ x município com mes_ref acima de 3x o maior entre o mês anterior e
        # o seguinte, e com os DOIS vizinhos enviados. Exigir os vizinhos evita confundir
        # pico com o atraso de envio de setembro (CNPJ sem setembro não é pico).
        sql="""
            WITH p AS (
                SELECT mes_ref,
                       CAST(mes_ref - INTERVAL 1 MONTH AS DATE) AS mes_ant,
                       CAST(mes_ref + INTERVAL 1 MONTH AS DATE) AS mes_seg
                FROM parametros
            ),
            por_cnpj AS (
                SELECT a.cod_ibge, a.cnpj,
                       sum(a.acessos) FILTER (WHERE a.mes = p.mes_ant) AS ant,
                       sum(a.acessos) FILTER (WHERE a.mes = p.mes_ref) AS ref,
                       sum(a.acessos) FILTER (WHERE a.mes = p.mes_seg) AS seg
                FROM clean_acessos AS a
                CROSS JOIN p
                WHERE a.tipo_produto = 'INTERNET'
                  AND a.mes IN (p.mes_ant, p.mes_ref, p.mes_seg)
                GROUP BY a.cod_ibge, a.cnpj
            ),
            picos AS (
                SELECT cod_ibge, sum(ref - greatest(ant, seg)) AS excesso_pico
                FROM por_cnpj
                WHERE ant IS NOT NULL AND seg IS NOT NULL
                  AND ref > 3 * greatest(ant, seg)
                GROUP BY cod_ibge
            )
            SELECT i.cod_ibge, i.nome_municipio, i.uf, i.populacao_2026, i.acessos,
                   round(i.densidade, 1) AS densidade,
                   coalesce(pc.excesso_pico, 0) AS excesso_pico,
                   round(100.0 * (i.acessos - coalesce(pc.excesso_pico, 0))
                         / i.populacao_2026, 1) AS densidade_sem_pico
            FROM indicadores AS i
            LEFT JOIN picos AS pc USING (cod_ibge)
            ORDER BY i.densidade DESC
            LIMIT 15
        """,
    ),
    Relatorio(
        nome="Densidades mais baixas e municípios sem acessos de Pessoa Física (alerta 9)",
        como_ler=(
            "compare os meses vizinhos: valor baixo e estável sugere sub-declaração; "
            "queda brusca em mes_ref (vs. mes_ant) sugere um provedor que não enviou o mês"
        ),
        sql="""
            WITH p AS (
                SELECT CAST(mes_ref - INTERVAL 1 MONTH AS DATE) AS mes_ant,
                       CAST(mes_ref + INTERVAL 1 MONTH AS DATE) AS mes_seg
                FROM parametros
            ),
            vizinhos AS (
                SELECT a.cod_ibge,
                       sum(a.acessos) FILTER (WHERE a.mes = p.mes_ant) AS acessos_mes_ant,
                       sum(a.acessos) FILTER (WHERE a.mes = p.mes_seg) AS acessos_mes_seg
                FROM clean_acessos AS a
                CROSS JOIN p
                WHERE a.tipo_produto = 'INTERNET'
                  AND a.mes IN (p.mes_ant, p.mes_seg)
                GROUP BY a.cod_ibge
            )
            SELECT i.cod_ibge, i.nome_municipio, i.uf, i.populacao_2026,
                   round(i.densidade, 2) AS densidade,
                   i.acessos_12m_antes, v.acessos_mes_ant, i.acessos AS acessos_mes_ref,
                   v.acessos_mes_seg, i.acessos_pf, i.n_prestadoras
            FROM indicadores AS i
            LEFT JOIN vizinhos AS v USING (cod_ibge)
            ORDER BY (i.acessos_pf = 0) DESC, i.densidade   -- sem PF primeiro, depois as menores
            LIMIT 15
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
        cursor = con.execute(c.sql)
        linhas = cursor.fetchall()
        if not linhas:
            print(f"[ok]    {c.nome}")
            continue

        falhas += 1
        colunas = [d[0] for d in cursor.description]  # nomes das colunas do resultado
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
    # Largura de cada coluna = o maior texto dela, contando o cabeçalho.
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
    # Os SQL citam caminhos relativos ('data/raw/...'): eles partem da raiz do projeto.
    os.chdir(ROOT)

    if not DB_PATH.exists():
        print(f"[erro] banco não encontrado em {DB_PATH}. Rode antes: python -m src.build")
        sys.exit(1)

    with duckdb.connect(str(DB_PATH), read_only=True) as con:
        print("== Camada clean ==")
        falhas = rodar_checagens(con, CHECAGENS_CLEAN)
        print()
        print("== Tabela indicadores ==")
        falhas += rodar_checagens(con, CHECAGENS_INDICADORES)
        total = len(CHECAGENS_CLEAN) + len(CHECAGENS_INDICADORES)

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
