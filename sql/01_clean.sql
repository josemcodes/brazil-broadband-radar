-- =============================================================================
-- 01_clean.sql: camada clean. Bases brutas -> tabelas com tipos corretos e chave
-- cod_ibge (texto, 7 dígitos). Rodado pelo src/build.py.
-- =============================================================================


-- -----------------------------------------------------------------------------
-- População 2026 (IBGE): uma linha por município
-- -----------------------------------------------------------------------------
CREATE OR REPLACE TABLE clean_populacao AS
SELECT
    "COD. UF" || lpad("COD. MUNIC", 5, '0')    AS cod_ibge,
    "NOME DO MUNICÍPIO"                         AS nome_municipio,
    "UF"                                        AS uf,
    CAST("POPULAÇÃO ESTIMADA" AS BIGINT)        AS populacao_2026,
    "Unnamed: 5" IS NOT NULL                    AS pop_judicial  -- só sinaliza; usa-se a estimativa
FROM raw_populacao
WHERE "COD. UF" IS NOT NULL;  -- descarta o rodapé da planilha


-- -----------------------------------------------------------------------------
-- Censo 2022, tabela 9922: domicílios e moradores por situação (urbana/rural)
-- -----------------------------------------------------------------------------
CREATE OR REPLACE TABLE clean_censo_domicilios AS
WITH bruto AS (
    SELECT
        D1C AS cod_ibge,
        D2C AS variavel,   -- 381 = domicílios; 382 = moradores
        D4C AS situacao,   -- 6795 = Total; 1 = Urbana; 2 = Rural
        -- No SIDRA, '-' é zero absoluto, não "sem dado".
        CASE WHEN V = '-' THEN 0 ELSE CAST(V AS BIGINT) END AS valor
    FROM read_json('data/raw/censo2022_t9922_domicilios_situacao.json')
    WHERE regexp_full_match(D1C, '[0-9]{7}')  -- o 1º objeto é cabeçalho
)
-- Pivô para uma linha por município (uma linha por combinação: o max só escolhe).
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
-- Censo 2022, tabela 10295: renda domiciliar per capita (média e mediana)
-- -----------------------------------------------------------------------------
CREATE OR REPLACE TABLE clean_censo_renda AS
WITH bruto AS (
    SELECT
        D1C AS cod_ibge,
        D2C AS variavel,   -- 13431 = média; 13534 = mediana
        CAST(V AS DOUBLE) AS valor
    FROM read_json('data/raw/censo2022_t10295_renda_per_capita.json')
    WHERE regexp_full_match(D1C, '[0-9]{7}')
      -- Só os totais de sexo, cor e idade: sem isso, o max pegaria a maior categoria.
      AND D4C = '6794' AND D5C = '95251' AND D6C = '95253'
)
SELECT
    cod_ibge,
    max(valor) FILTER (WHERE variavel = '13431') AS renda_pc_media,
    max(valor) FILTER (WHERE variavel = '13534') AS renda_pc_mediana
FROM bruto
GROUP BY cod_ibge;


-- -----------------------------------------------------------------------------
-- Anatel: acessos de banda larga fixa 2025 e 2026, uma linha por mês.
-- Sem chave única: sempre agregar com sum(acessos).
-- -----------------------------------------------------------------------------
CREATE OR REPLACE TABLE clean_acessos AS
WITH
-- Os arquivos _Colunas têm um mês por coluna; o UNPIVOT vira cada mês uma linha
-- (e descarta os NULL, meses não enviados).
acessos_2025 AS (
    UNPIVOT (
        -- Velocidade tem outliers absurdos: usa-se a Faixa de Velocidade.
        SELECT * EXCLUDE ("Município", "Velocidade")
        FROM read_csv('data/raw/anatel/Acessos_Banda_Larga_Fixa_2025_Colunas.csv',
                      delim = ';', header = true,
                      types = {'CNPJ': 'VARCHAR', 'Código IBGE Município': 'VARCHAR'})  -- zeros à esquerda
    )
    ON COLUMNS('^\d{4}-\d{2}$')
    INTO NAME mes VALUE acessos
),
acessos_2026 AS (
    UNPIVOT (
        SELECT * EXCLUDE ("Município", "Velocidade")
        FROM read_csv('data/raw/anatel/Acessos_Banda_Larga_Fixa_2026_Colunas.csv',
                      delim = ';', header = true,
                      types = {'CNPJ': 'VARCHAR', 'Código IBGE Município': 'VARCHAR'})
    )
    ON COLUMNS('^\d{4}-\d{2}$')
    INTO NAME mes VALUE acessos
),
acessos AS (  -- BY NAME: junta pelo nome da coluna, não pela posição
    SELECT * FROM acessos_2025
    UNION ALL BY NAME
    SELECT * FROM acessos_2026
)
SELECT
    "Código IBGE Município"           AS cod_ibge,
    "UF"                              AS uf,
    CAST(mes || '-01' AS DATE)        AS mes,
    "CNPJ"                            AS cnpj,
    "Empresa"                         AS empresa,
    "Grupo Econômico"                 AS grupo_economico,
    coalesce("Grupo Econômico" = 'TELEFONICA', false) AS is_vivo,
    "Porte da Prestadora"             AS porte_prestadora,
    "Tipo de Pessoa"                  AS tipo_pessoa,
    "Tipo de Produto"                 AS tipo_produto,
    "Meio de Acesso"                  AS meio_acesso,
    "Tecnologia"                      AS tecnologia,
    "Faixa de Velocidade"             AS faixa_velocidade,
    CAST(acessos AS BIGINT)           AS acessos  -- falha se vier algo que não é número
FROM acessos;


-- -----------------------------------------------------------------------------
-- Anatel: total Brasil por mês (valida as somas no checks.py)
-- -----------------------------------------------------------------------------
CREATE OR REPLACE TABLE clean_anatel_total AS
SELECT
    make_date("Ano", "Mês", 1)  AS mes,
    "Acessos"                   AS acessos
FROM read_csv('data/raw/anatel/Acessos_Banda_Larga_Fixa_Total.csv',
              delim = ';', header = true,
              types = {'Ano': 'INTEGER', 'Mês': 'INTEGER', 'Acessos': 'BIGINT'});
