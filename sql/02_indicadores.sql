-- =============================================================================
-- 02_indicadores.sql: indicadores por município (uma linha por município).
-- Acessos = mediana de 3 meses em torno do mês de referência.
-- Decisões: docs/notas_dados.md (seções 1, 9 e 10).
-- =============================================================================


-- -----------------------------------------------------------------------------
-- Parâmetros: mês de referência (centro da janela de 3 meses) e o de comparação,
-- 12 meses antes. O 02 e o 03 leem daqui.
-- -----------------------------------------------------------------------------
CREATE OR REPLACE TABLE parametros AS
SELECT
    mes_ref,
    CAST(mes_ref - INTERVAL 12 MONTH AS DATE) AS mes_comp
FROM (SELECT DATE '2026-08-01' AS mes_ref);   -- setembro/2026 entra na janela, mas está incompleto


-- -----------------------------------------------------------------------------
-- Acessos por provedor e município: mediana de 3 meses (tira picos e vales de
-- envio de um mês só). Mês não enviado conta como 0; sem isso, um provedor que só
-- aparece no mês central passaria intacto.
-- Limites: setembro/2026 incompleto faz a mediana virar "o menor de jul e ago";
-- a soma das medianas por fatia não é a mediana do total.
-- -----------------------------------------------------------------------------
CREATE OR REPLACE TABLE acessos_mediana AS
WITH
janelas AS (
    SELECT 'ref' AS periodo, mes_ref AS centro FROM parametros
    UNION ALL
    SELECT 'comp', mes_comp FROM parametros
),
-- Os 3 meses de cada combinação lado a lado. O grupo econômico entra na combinação
-- (muda com fusões): um CNPJ que troca de grupo fica com o grupo da maioria da janela.
por_mes AS (
    SELECT
        j.periodo,
        a.cod_ibge,
        a.cnpj,
        a.grupo_economico,
        a.is_vivo,
        a.tipo_pessoa,
        a.meio_acesso,
        coalesce(sum(a.acessos) FILTER (WHERE a.mes = CAST(j.centro - INTERVAL 1 MONTH AS DATE)), 0) AS m_anterior,
        coalesce(sum(a.acessos) FILTER (WHERE a.mes = j.centro), 0)                                  AS m_centro,
        coalesce(sum(a.acessos) FILTER (WHERE a.mes = CAST(j.centro + INTERVAL 1 MONTH AS DATE)), 0) AS m_seguinte
    FROM clean_acessos AS a
    JOIN janelas AS j
      ON a.mes BETWEEN CAST(j.centro - INTERVAL 1 MONTH AS DATE)
                   AND CAST(j.centro + INTERVAL 1 MONTH AS DATE)
    WHERE a.tipo_produto = 'INTERNET'   -- só banda larga
    GROUP BY ALL
)
SELECT
    periodo, cod_ibge, cnpj, grupo_economico, is_vivo, tipo_pessoa, meio_acesso,
    CAST(m_anterior AS BIGINT) AS m_anterior,  -- sum() de BIGINT devolve HUGEINT
    CAST(m_centro   AS BIGINT) AS m_centro,
    CAST(m_seguinte AS BIGINT) AS m_seguinte,
    -- Mediana de 3 números: greatest(least(a, b), least(greatest(a, b), c)).
    CAST(greatest(least(m_anterior, m_centro),
                  least(greatest(m_anterior, m_centro), m_seguinte)) AS BIGINT) AS acessos
FROM por_mes;


-- -----------------------------------------------------------------------------
-- Indicadores por município
-- -----------------------------------------------------------------------------
CREATE OR REPLACE TABLE indicadores AS
WITH
acessos_ref AS (  -- janela de referência, comum aos blocos 1 e 2
    SELECT *
    FROM acessos_mediana
    WHERE periodo = 'ref'
),

-- Bloco 1: acessos por município, nas fatias que os indicadores usam.
-- Parte da população (LEFT JOIN): município sem acesso declarado fica com 0, não NULL.
acessos_mun AS (
    SELECT
        pop.cod_ibge,
        CAST(coalesce(sum(r.acessos), 0) AS BIGINT)                                            AS acessos,
        CAST(coalesce(sum(r.acessos) FILTER (WHERE r.tipo_pessoa = 'Pessoa Física'), 0) AS BIGINT) AS acessos_pf,
        CAST(coalesce(sum(r.acessos) FILTER (WHERE r.meio_acesso = 'Fibra'), 0) AS BIGINT)       AS acessos_fibra,
        CAST(coalesce(sum(r.acessos) FILTER (WHERE r.meio_acesso = 'Satélite'), 0) AS BIGINT)    AS acessos_satelite,
        CAST(coalesce(sum(r.acessos) FILTER (WHERE r.is_vivo), 0) AS BIGINT)                     AS acessos_vivo,
        -- Fibra da Vivo: o sinal de rede que define o modo Converter.
        CAST(coalesce(sum(r.acessos) FILTER (WHERE r.is_vivo AND r.meio_acesso = 'Fibra'), 0) AS BIGINT) AS acessos_vivo_fibra,
        -- CNPJs distintos (informativo); o número coerente com o HHI é n_concorrentes.
        count(DISTINCT r.cnpj) FILTER (WHERE r.acessos > 0)                                   AS n_prestadoras
    FROM clean_populacao AS pop
    LEFT JOIN acessos_ref AS r USING (cod_ibge)
    GROUP BY pop.cod_ibge
),

-- Bloco 2: concorrência (HHI).
-- Passo 1: concorrente = grupo econômico, exceto em 'OUTROS' (~12 mil provedores,
-- inclusive a Starlink), onde cada CNPJ é um concorrente.
concorrentes AS (
    SELECT
        cod_ibge,
        CASE WHEN grupo_economico = 'OUTROS' THEN 'CNPJ ' || cnpj
             ELSE grupo_economico
        END                AS concorrente,
        sum(acessos)       AS acessos
    FROM acessos_ref
    GROUP BY ALL
),
-- Passo 2: participação de cada concorrente, em % (0 a 100).
participacoes AS (
    SELECT
        cod_ibge,
        100.0 * acessos / NULLIF(sum(acessos) OVER (PARTITION BY cod_ibge), 0) AS part_pct
    FROM concorrentes
),
-- Passo 3: HHI = soma dos quadrados das participações (0 a 10.000). Cada soma de DOUBLE
-- arredonda um pouco, e o DuckDB soma em paralelo, em ordem que varia: sem o round, as
-- últimas casas podiam mudar a cada build, e o Parquet também.
concorrencia AS (
    SELECT
        cod_ibge,
        round(sum(part_pct * part_pct), 6)     AS hhi,
        count(*) FILTER (WHERE part_pct > 0)   AS n_concorrentes
    FROM participacoes
    GROUP BY cod_ibge
),

-- Bloco 3: acessos 12 meses antes, ligados pela data (não por LAG). Sem coalesce:
-- município sem base de comparação fica NULL, e não 0 (crescimento infinito).
acessos_comp AS (
    SELECT
        cod_ibge,
        CAST(sum(acessos) AS BIGINT) AS acessos_12m_antes
    FROM acessos_mediana
    WHERE periodo = 'comp'
    GROUP BY cod_ibge
)

-- Base: clean_populacao, a única com todos os municípios.
SELECT
    pop.cod_ibge,
    pop.nome_municipio,
    pop.uf,
    pop.populacao_2026,
    pop.pop_judicial,
    am.acessos,
    am.acessos_pf,
    am.acessos_fibra,
    am.acessos_satelite,
    am.acessos_vivo,
    am.acessos_vivo_fibra,
    -- NULLIF(x, 0): divisão por zero vira NULL, não erro.
    100.0 * am.acessos / NULLIF(pop.populacao_2026, 0)  AS densidade,      -- por 100 habitantes
    am.acessos_fibra    / NULLIF(am.acessos, 0)         AS part_fibra,     -- 0 a 1
    am.acessos_satelite / NULLIF(am.acessos, 0)         AS part_satelite,  -- 0 a 1
    am.acessos_vivo     / NULLIF(am.acessos, 0)         AS part_vivo,      -- 0 a 1
    am.n_prestadoras,
    co.n_concorrentes,
    co.hhi,                                                                -- 0 a 10.000
    ac.acessos_12m_antes,
    am.acessos / NULLIF(ac.acessos_12m_antes, 0) - 1    AS crescimento_12m,  -- ficha e alerta de queda (03_score.sql)
    -- Censo 2022 (NULL para Boa Esperança do Norte, criado em 2025).
    dom.domicilios_total,
    dom.domicilios_urbanos,
    dom.domicilios_rurais / NULLIF(dom.domicilios_total, 0) AS part_rural,  -- 0 a 1
    ren.renda_pc_media,     -- vai para o score
    ren.renda_pc_mediana,   -- só para a análise de sensibilidade
    -- Domicílios (2022) − acessos de Pessoa Física (2026), com piso 0. O CASE evita
    -- que greatest(NULL, 0) transforme "sem dado" em 0.
    CASE WHEN dom.domicilios_total IS NULL THEN NULL
         ELSE greatest(dom.domicilios_total - am.acessos_pf, 0)
    END                                                  AS domicilios_sem_bl
FROM clean_populacao AS pop
LEFT JOIN acessos_mun            AS am  USING (cod_ibge)
LEFT JOIN concorrencia           AS co  USING (cod_ibge)
LEFT JOIN acessos_comp           AS ac  USING (cod_ibge)
LEFT JOIN clean_censo_domicilios AS dom USING (cod_ibge)
LEFT JOIN clean_censo_renda      AS ren USING (cod_ibge);


-- -----------------------------------------------------------------------------
-- Provedores que sumiram: declaravam no município nos 9 meses entre as duas janelas e
-- não aparecem nos 2 últimos meses da janela de referência. Uma linha por município e
-- provedor; os cortes do alerta ficam no 03_score.sql (notas, seção 15).
-- -----------------------------------------------------------------------------
CREATE OR REPLACE TABLE provedores_sumidos AS
WITH
por_mes AS (
    SELECT cod_ibge, cnpj, mes,
           arg_max(empresa, acessos)    AS empresa,
           CAST(sum(acessos) AS BIGINT) AS acessos
    FROM clean_acessos
    WHERE tipo_produto = 'INTERNET' AND acessos > 0
    GROUP BY cod_ibge, cnpj, mes
),
-- Tamanho antes de sumir: mediana dos 9 meses, com mês não enviado = 0 (os meses que
-- faltam completam a lista com zeros). Quem declarou menos de 5 meses fica com 0.
sumidos AS (
    SELECT
        m.cod_ibge,
        m.cnpj,
        arg_max(m.empresa, m.mes)  AS empresa,
        max(m.mes)                 AS ultimo_mes,
        list_sort(list_resize(
            coalesce(list(m.acessos) FILTER (WHERE m.mes >  p.mes_comp + INTERVAL 1 MONTH
                                               AND m.mes <  p.mes_ref  - INTERVAL 1 MONTH), []),
            9, 0))[5]              AS acessos_antes
    FROM por_mes AS m
    CROSS JOIN parametros AS p
    WHERE m.mes <= p.mes_ref + INTERVAL 1 MONTH
    GROUP BY m.cod_ibge, m.cnpj, p.mes_ref
    HAVING max(m.mes) < p.mes_ref
),
-- Venda ou troca de CNPJ: os clientes reaparecem em outro CNPJ do município quando o
-- provedor some. O salto compara os 2 meses até a saída com os 2 seguintes, e só vale até
-- o que entra na conta de hoje (a mediana da janela).
hoje AS (
    SELECT cod_ibge, cnpj, sum(acessos) AS acessos
    FROM acessos_mediana
    WHERE periodo = 'ref'
    GROUP BY cod_ibge, cnpj
),
saltos AS (
    SELECT
        s.cod_ibge,
        s.cnpj,
        o.cnpj AS outro_cnpj,
        least(any_value(h.acessos),
              greatest(coalesce(max(o.acessos) FILTER (WHERE o.mes = s.ultimo_mes + INTERVAL 1 MONTH), 0),
                       coalesce(max(o.acessos) FILTER (WHERE o.mes = s.ultimo_mes + INTERVAL 2 MONTH), 0)))
      - least(coalesce(max(o.acessos) FILTER (WHERE o.mes = s.ultimo_mes - INTERVAL 1 MONTH), 0),
              coalesce(max(o.acessos) FILTER (WHERE o.mes = s.ultimo_mes), 0)) AS salto
    FROM sumidos AS s
    JOIN por_mes AS o ON o.cod_ibge = s.cod_ibge AND o.cnpj <> s.cnpj
    JOIN hoje    AS h ON h.cod_ibge = o.cod_ibge AND h.cnpj = o.cnpj
    WHERE s.acessos_antes > 0
    GROUP BY s.cod_ibge, s.cnpj, o.cnpj
)
SELECT
    s.cod_ibge,
    s.cnpj,
    s.empresa,
    s.ultimo_mes,
    CAST(s.acessos_antes AS BIGINT)                         AS acessos_antes,
    CAST(greatest(coalesce(max(t.salto), 0), 0) AS BIGINT)  AS maior_salto_outro
FROM sumidos AS s
LEFT JOIN saltos AS t USING (cod_ibge, cnpj)
WHERE s.acessos_antes > 0
GROUP BY ALL;
