-- =============================================================================
-- 01_clean.sql: camada clean
-- Transforma as bases brutas (data/raw/ e a tabela raw_populacao, carregada pelo
-- build.py) em tabelas limpas, com tipos corretos e chave cod_ibge (texto, 7 dígitos).
-- Rodado pelo src/build.py. Detalhes das bases em docs/notas_dados.md.
-- =============================================================================


-- -----------------------------------------------------------------------------
-- População 2026 (IBGE): uma linha por município (esperado: 5.571)
-- -----------------------------------------------------------------------------
CREATE OR REPLACE TABLE clean_populacao AS
SELECT
    -- O código vem dividido: UF (2 dígitos) + município (5). O lpad é um cinto de
    -- segurança: completa com zeros à esquerda se algum código vier curto.
    "COD. UF" || lpad("COD. MUNIC", 5, '0')    AS cod_ibge,
    "NOME DO MUNICÍPIO"                         AS nome_municipio,
    "UF"                                        AS uf,
    CAST("POPULAÇÃO ESTIMADA" AS BIGINT)        AS populacao_2026,
    -- A 6ª coluna da planilha marca, com (1) a (26), os municípios com população
    -- judicial. A população usada é a estimativa do IBGE; este flag só sinaliza.
    "Unnamed: 5" IS NOT NULL                    AS pop_judicial
FROM raw_populacao
WHERE "COD. UF" IS NOT NULL;  -- descarta as 30 linhas de rodapé (fonte e notas)


-- -----------------------------------------------------------------------------
-- Censo 2022, tabela 9922 (SIDRA): domicílios e moradores por situação
-- Uma linha por município (esperado: 5.570; Boa Esperança do Norte não existia)
-- -----------------------------------------------------------------------------
CREATE OR REPLACE TABLE clean_censo_domicilios AS
WITH bruto AS (
    SELECT
        D1C AS cod_ibge,
        D2C AS variavel,   -- 381 = domicílios particulares permanentes ocupados; 382 = moradores
        D4C AS situacao,   -- 6795 = Total; 1 = Urbana; 2 = Rural
        -- No SIDRA, '-' é zero absoluto (não "sem dado"): vira 0, nunca NULL.
        CASE WHEN V = '-' THEN 0 ELSE CAST(V AS BIGINT) END AS valor
    FROM read_json('data/raw/censo2022_t9922_domicilios_situacao.json')
    -- O primeiro objeto do JSON é um cabeçalho com descrições, não um dado.
    WHERE regexp_full_match(D1C, '[0-9]{7}')
)
-- Pivô: de uma linha por medida para uma linha por município. Há exatamente uma
-- linha por (município, variável, situação), então o max só "escolhe" esse valor.
SELECT
    cod_ibge,
    max(valor) FILTER (WHERE variavel = '381' AND situacao = '6795') AS domicilios_total,
    max(valor) FILTER (WHERE variavel = '381' AND situacao = '1')    AS domicilios_urbanos,
    max(valor) FILTER (WHERE variavel = '381' AND situacao = '2')    AS domicilios_rurais,
    max(valor) FILTER (WHERE variavel = '382' AND situacao = '6795') AS moradores_total,
    max(valor) FILTER (WHERE variavel = '382' AND situacao = '1')    AS moradores_urbanos,
    max(valor) FILTER (WHERE variavel = '382' AND situacao = '2')    AS moradores_rurais
FROM bruto
GROUP BY cod_ibge;


-- -----------------------------------------------------------------------------
-- Censo 2022, tabela 10295 (SIDRA): renda domiciliar per capita (R$ nominais de 2022)
-- Uma linha por município (esperado: 5.570)
-- -----------------------------------------------------------------------------
CREATE OR REPLACE TABLE clean_censo_renda AS
WITH bruto AS (
    SELECT
        D1C AS cod_ibge,
        D2C AS variavel,   -- 13431 = média; 13534 = mediana
        CAST(V AS DOUBLE) AS valor
    FROM read_json('data/raw/censo2022_t10295_renda_per_capita.json')
    WHERE regexp_full_match(D1C, '[0-9]{7}')
)
SELECT
    cod_ibge,
    max(valor) FILTER (WHERE variavel = '13431') AS renda_pc_media,
    max(valor) FILTER (WHERE variavel = '13534') AS renda_pc_mediana
FROM bruto
GROUP BY cod_ibge;
