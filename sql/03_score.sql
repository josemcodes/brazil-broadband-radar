-- =============================================================================
-- 03_score.sql: modo de cada município, score (0 a 100) e alertas.
--   Converter: a Vivo já tem rede de fibra (>= 100 acessos de fibra da Vivo)
--   Expandir:  todos os outros
-- Cada indicador vira percentil (0 a 1, 1 = melhor) dentro do seu modo.
-- Decisões: docs/notas_dados.md, seções 1 e 15 (pesos do Expandir e dado suspeito).
-- =============================================================================


CREATE OR REPLACE TABLE score AS
WITH
-- Cortes do modo e dos alertas, num lugar só.
regras AS (
    SELECT
        100  AS min_vivo_fibra_converter,       -- acessos de fibra da Vivo para entrar no Converter
        1.0  AS max_densidade_sub_declaracao,   -- alerta: menos de 1 acesso por 100 hab....
        0.10 AS min_parte_da_mediana_uf,        -- ... ou, no Expandir, menos de 10% da mediana do estado
        0.20 AS min_part_satelite_alerta,       -- alerta: satélite em >= 20% dos acessos...
        0.30 AS max_part_rural_urbano,          -- ... em município com < 30% de domicílios rurais
        -0.30 AS max_crescimento_queda,         -- alerta: acessos caíram mais de 30% em 12 meses
        0.80 AS min_part_fibra_mercado,         -- alerta: >= 80% dos acessos por fibra...
        0.80 AS min_pf_por_domicilio,           -- ... e contratos de PF para >= 80% dos domicílios
        0.20 AS min_parte_provedor_sumido,      -- alerta: sumiu quem tinha >= 20% dos acessos (contando os dele)...
        0.80 AS max_parte_reposta               -- ... e nenhum outro CNPJ ganhou >= 80% desse volume na saída
),

-- Passo 1: modo de cada município. Sem algum indicador do score = 'Sem dados'
-- (hoje só Boa Esperança do Norte). Município com 0 acessos também cairia aqui (HHI NULL).
com_modo AS (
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

-- Passo 2: dado suspeito. A densidade baixa por falha de declaração não pode virar ponto.
-- alerta_sub_declaracao: no Expandir, tira o município do ranking (passo 3).
-- densidade_score: no Expandir, quem caiu mais de 30% usa a maior densidade entre hoje e
-- 12 meses antes (as duas com a população de 2026). Nos outros casos, é a própria densidade.
base AS (
    SELECT
        m.*,
        coalesce(m.densidade < r.max_densidade_sub_declaracao
                 OR (m.modo = 'Expandir'
                     AND m.densidade < r.min_parte_da_mediana_uf
                                       * median(m.densidade) OVER (PARTITION BY m.modo, m.uf)), FALSE)
                                                                      AS alerta_sub_declaracao,
        coalesce(m.crescimento_12m < r.max_crescimento_queda, FALSE)  AS alerta_queda_12m,
        CASE WHEN m.modo = 'Expandir' AND m.crescimento_12m < r.max_crescimento_queda
             THEN greatest(m.densidade, 100.0 * m.acessos_12m_antes / m.populacao_2026)
             ELSE m.densidade
        END                                                           AS densidade_score
    FROM com_modo AS m
    CROSS JOIN regras AS r
),

-- Provedor grande que sumiu dos dados, sem sinal de venda. Só no ranking do Expandir e sem
-- alerta de queda, que já avisa sobre densidade baixa demais. Não entra na nota.
provedor_sumido AS (
    SELECT
        b.cod_ibge,
        arg_max(v.empresa, v.acessos_antes) AS provedor_sumido,
        max(v.acessos_antes)                AS acessos_provedor_sumido
    FROM base AS b
    CROSS JOIN regras AS r
    JOIN provedores_sumidos AS v USING (cod_ibge)
    WHERE b.modo = 'Expandir'
      AND NOT b.alerta_sub_declaracao
      AND NOT b.alerta_queda_12m
      AND v.acessos_antes     >= r.min_parte_provedor_sumido * (b.acessos + v.acessos_antes)
      AND v.maior_salto_outro <  r.max_parte_reposta * v.acessos_antes
    GROUP BY b.cod_ibge
),

-- Passo 3: percentis dentro de cada modo, só entre quem está no ranking. PERCENT_RANK dá
-- percentil alto a NULL, por isso 'Sem dados' sai antes. "Menor é melhor" usa ORDER BY ... DESC.
percentis AS (
    SELECT
        cod_ibge,
        modo,
        PERCENT_RANK() OVER (PARTITION BY modo ORDER BY domicilios_urbanos) AS p_demanda,       -- mais domicílios urbanos = melhor
        PERCENT_RANK() OVER (PARTITION BY modo ORDER BY densidade_score DESC) AS p_saturacao,   -- menos densidade = melhor
        PERCENT_RANK() OVER (PARTITION BY modo ORDER BY renda_pc_media)     AS p_renda,         -- mais renda = melhor
        PERCENT_RANK() OVER (PARTITION BY modo ORDER BY hhi DESC)           AS p_concorrencia,  -- HHI menor = melhor
        -- Só no Converter: participação da Vivo menor = mais espaço para ganhar clientes.
        CASE WHEN modo = 'Converter'
             THEN PERCENT_RANK() OVER (PARTITION BY modo ORDER BY part_vivo DESC)
        END                                                                 AS p_espaco_conversao
    FROM base
    WHERE modo <> 'Sem dados'
      AND NOT (modo = 'Expandir' AND alerta_sub_declaracao)
),

-- Passo 4: score = média ponderada dos percentis × 100. Expandir: 25/30/30/15 (notas,
-- seção 15). Converter: 20% por pilar. A fórmula vem da coluna modo, para um percentil
-- NULL não trocá-la em silêncio.
scores AS (
    SELECT
        cod_ibge,
        p_demanda, p_saturacao, p_renda, p_concorrencia, p_espaco_conversao,
        100 * CASE modo
            WHEN 'Expandir'
                THEN 0.25 * p_demanda + 0.30 * p_saturacao + 0.30 * p_renda + 0.15 * p_concorrencia
            WHEN 'Converter'
                THEN (p_demanda + p_saturacao + p_renda + p_concorrencia + p_espaco_conversao) / 5
        END AS score
    FROM percentis
)

-- Resultado: indicadores, modo, percentis, score, posição e alertas.
SELECT
    b.* EXCLUDE (modo, alerta_sub_declaracao, alerta_queda_12m, densidade_score),
    p.mes_ref,
    b.modo,
    s.p_demanda,
    s.p_saturacao,
    s.p_renda,
    s.p_concorrencia,
    s.p_espaco_conversao,
    s.score,
    CASE WHEN s.score IS NOT NULL
         THEN RANK() OVER (PARTITION BY b.modo ORDER BY s.score DESC NULLS LAST)
    END AS posicao_no_modo,
    -- Alertas: marcam, não excluem, menos a sub-declaração no Expandir (sem score nem
    -- posição). coalesce(.., FALSE) para a coluna nunca ser NULL.
    b.alerta_sub_declaracao,
    coalesce(b.part_satelite >= r.min_part_satelite_alerta
             AND b.part_rural < r.max_part_rural_urbano, FALSE)       AS alerta_satelite_urbano,
    -- Queda que dura a janela inteira passa pela mediana: provedor que fechou ou parou de declarar.
    b.alerta_queda_12m,
    -- Mercado já com fibra: crescer ali é tirar clientes de quem já tem rede. Só no
    -- Expandir (no Converter, disputar clientes é o objetivo do modo).
    coalesce(b.modo = 'Expandir'
             AND b.part_fibra >= r.min_part_fibra_mercado
             AND b.acessos_pf / NULLIF(b.domicilios_total, 0) >= r.min_pf_por_domicilio, FALSE)
                                                                      AS alerta_mercado_com_fibra,
    b.densidade_score,
    -- Quem sumiu e quantos acessos tinha, para a ficha dizer o que conferir (NULL sem o alerta).
    v.cod_ibge IS NOT NULL                                            AS alerta_provedor_sumido,
    v.provedor_sumido,
    v.acessos_provedor_sumido
FROM base AS b
CROSS JOIN regras AS r
CROSS JOIN parametros AS p
LEFT JOIN scores AS s USING (cod_ibge)
LEFT JOIN provedor_sumido AS v USING (cod_ibge);


-- -----------------------------------------------------------------------------
-- Camada gold: exporta o score para o Parquet que o app lê (a pasta é criada
-- pelo build.py). ORDER BY: arquivo sempre na mesma ordem, diff limpo no Git.
-- -----------------------------------------------------------------------------
COPY (SELECT * FROM score ORDER BY cod_ibge)
TO 'data/gold/municipios.parquet' (FORMAT parquet);
