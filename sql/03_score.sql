-- =============================================================================
-- 03_score.sql: modo de cada município, score (0 a 100) e alertas.
--   Converter: a Vivo já tem rede de fibra (>= 100 acessos de fibra da Vivo)
--   Expandir:  todos os outros
-- Cada indicador vira percentil (0 a 1, 1 = melhor) dentro do seu modo.
-- Decisões: docs/notas_dados.md, seção 1.
-- =============================================================================


CREATE OR REPLACE TABLE score AS
WITH
-- Cortes do modo e dos alertas, num lugar só.
regras AS (
    SELECT
        100  AS min_vivo_fibra_converter,       -- acessos de fibra da Vivo para entrar no Converter
        1.0  AS max_densidade_sub_declaracao,   -- alerta: menos de 1 acesso por 100 hab.
        0.20 AS min_part_satelite_alerta,       -- alerta: satélite em >= 20% dos acessos...
        0.30 AS max_part_rural_urbano,          -- ... em município com < 30% de domicílios rurais
        -0.30 AS max_crescimento_queda,         -- alerta: acessos caíram mais de 30% em 12 meses
        0.80 AS min_part_fibra_mercado,         -- alerta: >= 80% dos acessos por fibra...
        0.80 AS min_pf_por_domicilio            -- ... e contratos de PF para >= 80% dos domicílios
),

-- Passo 1: modo de cada município. Sem algum indicador do score = 'Sem dados'
-- (hoje só Boa Esperança do Norte). Município com 0 acessos também cairia aqui (HHI NULL).
base AS (
    SELECT
        i.*,
        CASE
            WHEN i.domicilios_urbanos IS NULL OR i.densidade IS NULL
              OR i.renda_pc_media     IS NULL OR i.hhi       IS NULL THEN 'Sem dados'
            WHEN i.acessos_vivo_fibra >= r.min_vivo_fibra_converter  THEN 'Converter'
            ELSE 'Expandir'
        END AS modo
    FROM indicadores AS i
    CROSS JOIN regras AS r
),

-- Passo 2: percentis dentro de cada modo. PERCENT_RANK dá percentil alto a NULL,
-- por isso 'Sem dados' sai antes. "Menor é melhor" usa ORDER BY ... DESC.
percentis AS (
    SELECT
        cod_ibge,
        modo,
        PERCENT_RANK() OVER (PARTITION BY modo ORDER BY domicilios_urbanos) AS p_demanda,       -- mais domicílios urbanos = melhor
        PERCENT_RANK() OVER (PARTITION BY modo ORDER BY densidade DESC)     AS p_saturacao,     -- menos densidade = melhor
        PERCENT_RANK() OVER (PARTITION BY modo ORDER BY renda_pc_media)     AS p_renda,         -- mais renda = melhor
        PERCENT_RANK() OVER (PARTITION BY modo ORDER BY hhi DESC)           AS p_concorrencia,  -- HHI menor = melhor
        -- Só no Converter: participação da Vivo menor = mais espaço para ganhar clientes.
        CASE WHEN modo = 'Converter'
             THEN PERCENT_RANK() OVER (PARTITION BY modo ORDER BY part_vivo DESC)
        END                                                                 AS p_espaco_conversao
    FROM base
    WHERE modo <> 'Sem dados'
),

-- Passo 3: score = média dos percentis × 100 (pesos iguais). A fórmula vem da
-- coluna modo, para um percentil NULL não trocá-la em silêncio.
scores AS (
    SELECT
        cod_ibge,
        p_demanda, p_saturacao, p_renda, p_concorrencia, p_espaco_conversao,
        100 * CASE modo
            WHEN 'Expandir'
                THEN (p_demanda + p_saturacao + p_renda + p_concorrencia) / 4
            WHEN 'Converter'
                THEN (p_demanda + p_saturacao + p_renda + p_concorrencia + p_espaco_conversao) / 5
        END AS score
    FROM percentis
)

-- Resultado: indicadores, modo, percentis, score, posição e alertas.
SELECT
    b.* EXCLUDE (modo),
    p.mes_ref,
    b.modo,
    s.p_demanda,
    s.p_saturacao,
    s.p_renda,
    s.p_concorrencia,
    s.p_espaco_conversao,
    s.score,
    CASE WHEN s.score IS NOT NULL
         THEN RANK() OVER (PARTITION BY b.modo ORDER BY s.score DESC)
    END AS posicao_no_modo,
    -- Alertas: marcam, não excluem. coalesce(.., FALSE) para a coluna nunca ser NULL.
    coalesce(b.densidade < r.max_densidade_sub_declaracao, FALSE)     AS alerta_sub_declaracao,
    coalesce(b.part_satelite >= r.min_part_satelite_alerta
             AND b.part_rural < r.max_part_rural_urbano, FALSE)       AS alerta_satelite_urbano,
    -- Queda que dura a janela inteira passa pela mediana: provedor que fechou ou parou de declarar.
    coalesce(b.crescimento_12m < r.max_crescimento_queda, FALSE)      AS alerta_queda_12m,
    -- Mercado já com fibra: crescer ali é tirar clientes de quem já tem rede. Só no
    -- Expandir (no Converter, disputar clientes é o objetivo do modo).
    coalesce(b.modo = 'Expandir'
             AND b.part_fibra >= r.min_part_fibra_mercado
             AND b.acessos_pf / NULLIF(b.domicilios_total, 0) >= r.min_pf_por_domicilio, FALSE)
                                                                      AS alerta_mercado_com_fibra
FROM base AS b
CROSS JOIN regras AS r
CROSS JOIN parametros AS p
LEFT JOIN scores AS s USING (cod_ibge);


-- -----------------------------------------------------------------------------
-- Camada gold: exporta o score para o Parquet que o app lê (a pasta é criada
-- pelo build.py). ORDER BY: arquivo sempre na mesma ordem, diff limpo no Git.
-- -----------------------------------------------------------------------------
COPY (SELECT * FROM score ORDER BY cod_ibge)
TO 'data/gold/municipios.parquet' (FORMAT parquet);
