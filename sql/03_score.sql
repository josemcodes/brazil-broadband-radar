-- =============================================================================
-- 03_score.sql: score de oportunidade, um para cada modo
-- Lê as tabelas indicadores e parametros (02_indicadores.sql). Cada município
-- cai em um modo:
--   Converter: a Vivo já tem rede de fibra (>= 100 acessos de fibra da Vivo)
--   Expandir:  todos os outros
-- Cada indicador vira percentil (0 a 1) DENTRO do seu modo, já no sentido em
-- que "1 = melhor oportunidade". Decisões: docs/notas_dados.md, seção 1.
-- Os números citados nos comentários são da janela jul-set/2026.
-- =============================================================================


CREATE OR REPLACE TABLE score AS
WITH
-- Regras do score num lugar só, à vista de quem lê.
regras AS (
    SELECT
        100  AS min_vivo_fibra_converter,       -- 465 municípios têm fibra da Vivo; 456 com >= 100
        1.0  AS max_densidade_sub_declaracao,   -- alerta: abaixo de 1 acesso por 100 hab. (91 municípios)
        0.20 AS min_part_satelite_alerta,       -- alerta de satélite: >= 20% dos acessos (mediana: 2,8%)
        0.30 AS max_part_rural_urbano,          -- "urbano": < 30% dos domicílios rurais (mediana: 28,6%;
                                                -- por isso pouco mais da metade conta como urbano: 2.904)
        -0.30 AS max_crescimento_queda,         -- alerta: acessos caíram mais de 30% em 12 meses
        0.80 AS min_part_fibra_mercado,         -- alerta de mercado com fibra: >= 80% dos acessos em fibra
                                                -- (mediana do Expandir: 87,9%; fibra sozinha quase não separa)
        0.80 AS min_pf_por_domicilio            -- ... e >= 8 contratos de Pessoa Física por 10 domicílios
                                                -- (mediana do Expandir: 4,7); só no Expandir: 730 municípios
),

-- Passo 1: em qual modo cada município entra. Município sem algum indicador do
-- score fica 'Sem dados' e sem score: uma nota calculada com menos pilares não
-- seria comparável às outras. Hoje é só Boa Esperança do Norte (sem Censo).
-- Atenção: um município com 0 acessos também cairia aqui, porque o HHI dele é
-- NULL (não há participações para somar). Com a mediana isso ficou mais provável
-- (um provedor pequeno que falta em 2 dos 3 meses vira 0). Hoje não existe nenhum
-- caso, e o checks.py garante que 'Sem dados' continue sendo só a exceção conhecida.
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

-- Passo 2: percentis. PERCENT_RANK() dá a posição relativa de 0 a 1:
-- (posição − 1) ÷ (total − 1). Empates recebem o mesmo valor, o da primeira
-- posição do bloco empatado (por isso, com empate no topo, o máximo fica abaixo
-- de 1). Atenção: PERCENT_RANK não devolve NULL para entrada NULL, ele a ordena
-- junto (no fim) e lhe dá percentil alto. Por isso o filtro de 'Sem dados' vem
-- antes, e o checks.py confere que nenhuma entrada do ranking é NULL.
-- PARTITION BY modo: o Converter compara seus municípios entre si, e o Expandir
-- também. Misturar os dois distorceria a nota: a mediana de domicílios urbanos é
-- 38.084 no Converter e 2.185 no Expandir.
-- O sentido vem do ORDER BY: quando "menor é melhor", ordena-se DESC, e assim o
-- menor valor fica na última posição e recebe percentil 1.
percentis AS (
    SELECT
        cod_ibge,
        modo,
        PERCENT_RANK() OVER (PARTITION BY modo ORDER BY domicilios_urbanos) AS p_demanda,       -- mais domicílios urbanos = melhor
        PERCENT_RANK() OVER (PARTITION BY modo ORDER BY densidade DESC)     AS p_saturacao,     -- menos densidade = melhor
        PERCENT_RANK() OVER (PARTITION BY modo ORDER BY renda_pc_media)     AS p_renda,         -- mais renda = melhor
        PERCENT_RANK() OVER (PARTITION BY modo ORDER BY hhi DESC)           AS p_concorrencia,  -- HHI menor = melhor
        -- Só no Converter: participação da Vivo menor = mais espaço para ganhar clientes.
        -- (Medido: correlação de Spearman de 0,06 com p_concorrencia no Converter;
        -- a participação da Vivo não pesa duas vezes.)
        CASE WHEN modo = 'Converter'
             THEN PERCENT_RANK() OVER (PARTITION BY modo ORDER BY part_vivo DESC)
        END                                                                 AS p_espaco_conversao
    FROM base
    WHERE modo <> 'Sem dados'
),

-- Passo 3: score de 0 a 100 = média dos percentis × 100, com pesos iguais entre
-- os pilares (4 × 25% no Expandir; 5 × 20% no Converter). Sem caixa-preta: cada
-- ponto do score vem de um percentil que está na mesma linha. O app recalcula
-- o score com os pesos que o usuário escolher, a partir desses mesmos percentis.
-- A fórmula é escolhida pela coluna modo, e não por "o percentil é NULL": assim
-- um percentil faltando no Converter não troca a fórmula em silêncio.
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

-- Resultado: todos os indicadores (para a ficha) + janela, modo, percentis,
-- score, posição no modo e alertas. Uma linha por município (5.571).
SELECT
    b.* EXCLUDE (modo),
    p.mes_ref,          -- centro da janela de 3 meses: quem abre o Parquet sabe de quando é
    b.modo,
    s.p_demanda,
    s.p_saturacao,
    s.p_renda,
    s.p_concorrencia,
    s.p_espaco_conversao,
    s.score,
    -- Posição dentro do modo (1 = melhor). RANK dá a mesma posição a empates.
    -- Município 'Sem dados' tem score NULL e fica sem posição.
    CASE WHEN s.score IS NOT NULL
         THEN RANK() OVER (PARTITION BY b.modo ORDER BY s.score DESC)
    END AS posicao_no_modo,
    -- Alertas da ficha (CLAUDE.md): os 3 primeiros apontam dado a conferir, o último
    -- é sobre o mercado. Marcam, não excluem. coalesce(.., FALSE): município sem o dado (ex.: sem % rural) não recebe alerta, e a coluna nunca
    -- fica NULL (um NULL quebraria um filtro simples no app).
    coalesce(b.densidade < r.max_densidade_sub_declaracao, FALSE)     AS alerta_sub_declaracao,
    coalesce(b.part_satelite >= r.min_part_satelite_alerta
             AND b.part_rural < r.max_part_rural_urbano, FALSE)       AS alerta_satelite_urbano,
    -- Queda forte em 12 meses: a mediana trata vales de UM mês, mas uma queda que
    -- dura a janela inteira passa. Pode ser real (provedor que fechou) ou de envio
    -- (provedor que parou de declarar); nos dois casos a densidade cai e o
    -- município sobe no score. Ex.: São Luís de Montes Belos/GO, 9.179 -> 2.506.
    coalesce(b.crescimento_12m < r.max_crescimento_queda, FALSE)      AS alerta_queda_12m,
    -- Mercado já com fibra: os contratos de Pessoa Física equivalem a >= 80% dos
    -- domicílios do Censo 2022 (o mesmo que domicilios_sem_bl <= 20% dos domicílios,
    -- então alerta e ficha não se contradizem) e a rede dos concorrentes já é
    -- moderna. Não é falha de dado: é aviso de que crescer ali é tirar clientes de
    -- quem já tem fibra, e não conectar quem não tem. O score não vê isso (a fibra
    -- dos concorrentes não é pilar, e a saturação é só 1 de 4).
    -- Limite: contratos de 2026 sobre domicílios de 2022 (e contrato de PF não é
    -- casa: veraneio, dois contratos na mesma casa) inflam a razão. Ajustando os
    -- domicílios pelo crescimento da população até 2026, seriam 631 e não 730.
    -- Só no Expandir: no Converter, disputar clientes com a rede que já existe é o
    -- próprio objetivo do modo. Ex.: São Lourenço do Oeste/SC, 95% de fibra e 8,8
    -- contratos de PF por 10 domicílios, score 67,6 ("bom").
    coalesce(b.modo = 'Expandir'
             AND b.part_fibra >= r.min_part_fibra_mercado
             AND b.acessos_pf / NULLIF(b.domicilios_total, 0) >= r.min_pf_por_domicilio, FALSE)
                                                                      AS alerta_mercado_com_fibra
FROM base AS b
CROSS JOIN regras AS r
CROSS JOIN parametros AS p
LEFT JOIN scores AS s USING (cod_ibge);


-- -----------------------------------------------------------------------------
-- Camada gold: exporta a tabela score para o arquivo que o app lê.
-- Parquet guarda os tipos (texto continua texto: o zero à esquerda do código não
-- se perde) e é pequeno, por isso vai para o Git. ORDER BY deixa o arquivo sempre
-- na mesma ordem, e um diff no Git mostra só o que mudou de fato.
-- A pasta data/gold/ é criada pelo build.py (o COPY não cria pastas), que também
-- apaga o arquivo antigo antes de começar: se algo falhar antes daqui, não sobra
-- um Parquet velho com cara de novo.
-- -----------------------------------------------------------------------------
COPY (SELECT * FROM score ORDER BY cod_ibge)
TO 'data/gold/municipios.parquet' (FORMAT parquet);
