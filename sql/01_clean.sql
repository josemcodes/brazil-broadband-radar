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
WHERE "COD. UF" IS NOT NULL;  -- descarta o rodapé (linhas vazias, fonte e notas)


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
      -- Só a categoria Total de sexo (D4), cor ou raça (D5) e grupo de idade (D6).
      -- A URL do download já pede só os totais; o filtro aqui protege contra uma URL
      -- mudada, em que o max abaixo escolheria em silêncio a maior renda entre as categorias.
      AND D4C = '6794' AND D5C = '95251' AND D6C = '95253'
)
SELECT
    cod_ibge,
    max(valor) FILTER (WHERE variavel = '13431') AS renda_pc_media,
    max(valor) FILTER (WHERE variavel = '13534') AS renda_pc_mediana
FROM bruto
GROUP BY cod_ibge;


-- -----------------------------------------------------------------------------
-- Anatel: acessos de banda larga fixa, 2025 e 2026, em formato longo
-- SEM chave única: a mesma combinação de provedor, município, características e mês
-- pode aparecer em mais de uma linha. Sempre agregar com sum(acessos); nunca usar
-- essas colunas como chave de join. Guarda TODOS os tipos de produto: o filtro
-- 'INTERNET' é feito nos indicadores (02_indicadores.sql).
-- -----------------------------------------------------------------------------
CREATE OR REPLACE TABLE clean_acessos AS
WITH
-- Os arquivos _Colunas têm um mês por coluna ("2025-01", "2025-02", ...). O UNPIVOT
-- transforma essas colunas em linhas: o nome da coluna vira "mes" e o valor, "acessos".
-- COLUMNS('^\d{4}-\d{2}$') pega toda coluna cujo nome é 4 dígitos, hífen, 2 dígitos.
-- O UNPIVOT descarta os NULL (= provedor não enviou o mês), o que também remove as
-- 198 linhas de 2026 que têm todos os meses vazios.
acessos_2025 AS (
    UNPIVOT (
        -- Município: o nome oficial vem do IBGE. Velocidade: tem outliers absurdos;
        -- usamos a Faixa de Velocidade (docs/notas_dados.md, alerta 4).
        SELECT * EXCLUDE ("Município", "Velocidade")
        FROM read_csv('data/raw/anatel/Acessos_Banda_Larga_Fixa_2025_Colunas.csv',
                      delim = ';', header = true,
                      -- texto: CNPJ tem zero à esquerda; o código IBGE é texto em todas as bases
                      types = {'CNPJ': 'VARCHAR', 'Código IBGE Município': 'VARCHAR'})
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
-- BY NAME junta as colunas pelo nome, não pela posição: se a ordem das colunas mudar
-- em um dos arquivos, as colunas de texto não se misturam em silêncio.
acessos AS (
    SELECT * FROM acessos_2025
    UNION ALL BY NAME
    SELECT * FROM acessos_2026
)
SELECT
    "Código IBGE Município"           AS cod_ibge,
    "UF"                              AS uf,
    CAST(mes || '-01' AS DATE)        AS mes,         -- '2026-08' -> 2026-08-01
    "CNPJ"                            AS cnpj,
    "Empresa"                         AS empresa,
    "Grupo Econômico"                 AS grupo_economico,  -- vale por linha e mês (muda com fusões)
    coalesce("Grupo Econômico" = 'TELEFONICA', false) AS is_vivo,  -- Telefônica = Vivo; grupo NULL = false
    "Porte da Prestadora"             AS porte_prestadora,
    "Tipo de Pessoa"                  AS tipo_pessoa,
    "Tipo de Produto"                 AS tipo_produto,
    "Meio de Acesso"                  AS meio_acesso,      -- define fibra e satélite
    "Tecnologia"                      AS tecnologia,
    "Faixa de Velocidade"             AS faixa_velocidade,
    -- O tipo dos meses vem da auto-detecção do read_csv. O CAST garante BIGINT e,
    -- se vier algo que não é número, falha com erro em vez de virar NULL.
    CAST(acessos AS BIGINT)           AS acessos
FROM acessos;


-- -----------------------------------------------------------------------------
-- Anatel: total Brasil por mês (arquivo Total). Serve para validar as somas
-- da clean_acessos no checks.py.
-- -----------------------------------------------------------------------------
CREATE OR REPLACE TABLE clean_anatel_total AS
SELECT
    make_date("Ano", "Mês", 1)  AS mes,
    "Acessos"                   AS acessos
FROM read_csv('data/raw/anatel/Acessos_Banda_Larga_Fixa_Total.csv',
              delim = ';', header = true,
              -- tipos declarados: é a tabela usada para validar as outras
              types = {'Ano': 'INTEGER', 'Mês': 'INTEGER', 'Acessos': 'BIGINT'});
