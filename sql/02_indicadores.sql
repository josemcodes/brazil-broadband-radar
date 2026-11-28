-- =============================================================================
-- 02_indicadores.sql: camada de indicadores
-- Uma linha por município (esperado: 5.571), com os indicadores do CLAUDE.md.
-- Os acessos não são de um mês só: são a mediana de 3 meses em torno do mês de
-- referência (tabela acessos_mediana, abaixo). Lê as tabelas clean_* do 01_clean.sql.
-- Decisões por trás de cada cálculo: docs/notas_dados.md (seções 1, 9 e 10).
-- =============================================================================


-- -----------------------------------------------------------------------------
-- Parâmetros: as datas da análise num lugar só. O 02 e o 03 leem daqui; para
-- trocar o mês de referência, muda-se só esta tabela.
-- mes_ref é o CENTRO da janela de 3 meses (jul, ago e set/2026); mes_comp é o
-- centro da janela de comparação, 12 meses antes (jul, ago e set/2025).
-- -----------------------------------------------------------------------------
CREATE OR REPLACE TABLE parametros AS
SELECT
    mes_ref,
    -- 12 meses antes, calculado a partir de mes_ref (e não digitado) para nunca
    -- ficar fora de sincronia: a data aparece uma vez só, na subconsulta abaixo.
    CAST(mes_ref - INTERVAL 12 MONTH AS DATE) AS mes_comp
FROM (SELECT DATE '2026-08-01' AS mes_ref);   -- setembro/2026 entra na janela, mas está incompleto


-- -----------------------------------------------------------------------------
-- Acessos por provedor e município: mediana de 3 meses
--
-- Por quê: um mês só traz ruído de envio. Picos (São Miguel das Missões: 948,
-- 10.051, 1.034), vales (Tupi Paulista: 3.418, 1.142, 3.806) e o setembro
-- incompleto mexiam na densidade e no score. A mediana dos 3 meses, por
-- combinação de provedor e município, fica com o "valor do meio" e descarta o mês
-- fora do padrão. Testado: corrige 62 dos 66 vales e 51 dos 56 picos de agosto
-- por município; o total do Brasil quase não muda (docs/notas_dados.md, seção 1).
--
-- Mês não enviado conta como 0. Sem isso, um CNPJ que só aparece em agosto teria
-- a "mediana" de um valor só, ele mesmo, e o pico passaria intacto (Marco/CE).
-- Com o 0: só em agosto (0, x, 0) = 0; sem setembro (x, y, 0) = o menor de x e y;
-- sem agosto (x, 0, y) = o menor de x e y.
--
-- Limite conhecido: setembro/2026 está incompleto, então "sem setembro" é comum na
-- janela de referência e raro na de comparação (setembro/2025 está completo). Para
-- esses provedores a mediana vira "o menor de julho e agosto": corrige um pico em
-- agosto, mas deixa passar um vale em julho. Medido: 193.474 acessos descontados
-- assim em 2026 (0,33%) contra 69.932 em 2025 (0,13%); no top 20, só Paraíso do
-- Tocantins/TO tem mais de 10% descontado (18%).
--
-- Uma linha por período ('ref' e 'comp') e combinação das colunas que os
-- indicadores usam. Tabela, e não CTE, para o checks.py poder conferi-la.
-- -----------------------------------------------------------------------------
CREATE OR REPLACE TABLE acessos_mediana AS
WITH
janelas AS (
    SELECT 'ref' AS periodo, mes_ref AS centro FROM parametros
    UNION ALL
    SELECT 'comp', mes_comp FROM parametros
),
-- Os 3 meses de cada combinação lado a lado (mês anterior, centro, seguinte).
-- O grupo econômico faz parte da combinação porque vale por linha e mês. Se um
-- CNPJ troca de grupo no meio da janela, o grupo em que ele ficou 2 dos 3 meses
-- fica com o menor desses 2 valores e o outro fica com 0: na prática, o CNPJ vai
-- para o grupo da maioria da janela, e nunca é contado duas vezes.
-- Outro limite (caso de borda): a soma das medianas por fatia não é a mediana do
-- total. Se um provedor muda acessos de fatia no meio da janela (ex.: cabo para
-- fibra), a soma pode sair da faixa entre o menor e o maior total mensal. Medido:
-- 519 municípios fora da faixa, só 12 por mais de 5%, nenhum no top 20.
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
    WHERE a.tipo_produto = 'INTERNET'   -- os outros produtos não são banda larga de domicílio
    GROUP BY ALL
)
SELECT
    periodo, cod_ibge, cnpj, grupo_economico, is_vivo, tipo_pessoa, meio_acesso,
    -- CAST para BIGINT: sum() de BIGINT devolve HUGEINT (mesma convenção do bloco 1).
    CAST(m_anterior AS BIGINT) AS m_anterior,
    CAST(m_centro   AS BIGINT) AS m_centro,
    CAST(m_seguinte AS BIGINT) AS m_seguinte,
    -- Mediana de 3 números sem ordenar: o maior entre "o menor de a e b" e
    -- "o menor entre (o maior de a e b) e c". Ex.: (948, 10051, 1034) -> 1034.
    CAST(greatest(least(m_anterior, m_centro),
                  least(greatest(m_anterior, m_centro), m_seguinte)) AS BIGINT) AS acessos
FROM por_mes;


-- -----------------------------------------------------------------------------
-- Indicadores por município
-- -----------------------------------------------------------------------------
CREATE OR REPLACE TABLE indicadores AS
WITH
-- Recorte comum aos blocos 1 e 2: a mediana da janela de referência. Fica num
-- lugar só para os dois blocos nunca usarem recortes diferentes.
acessos_ref AS (
    SELECT *
    FROM acessos_mediana
    WHERE periodo = 'ref'
),

-- Bloco 1: acessos por município, já separados nas fatias que os indicadores
-- usam. Parte da clean_populacao (LEFT JOIN) para que TODO município tenha uma
-- linha aqui: um município sem nenhum acesso declarado fica com acessos = 0, e
-- não NULL (pelo glossário da Anatel, ausência = ninguém declarou acessos). Sem
-- isso, um mês de referência errado zeraria a tabela em silêncio, e o greatest()
-- lá embaixo transformaria "sem acessos" em "0 domicílios sem banda larga".
-- O FILTER soma só as linhas que passam na condição; quando nenhuma passa
-- (ex.: município sem Vivo), a soma é NULL, por isso o coalesce(.., 0).
-- O CAST volta para BIGINT, porque sum() de BIGINT devolve HUGEINT.
acessos_mun AS (
    SELECT
        pop.cod_ibge,
        CAST(coalesce(sum(r.acessos), 0) AS BIGINT)                                            AS acessos,
        CAST(coalesce(sum(r.acessos) FILTER (WHERE r.tipo_pessoa = 'Pessoa Física'), 0) AS BIGINT) AS acessos_pf,
        CAST(coalesce(sum(r.acessos) FILTER (WHERE r.meio_acesso = 'Fibra'), 0) AS BIGINT)       AS acessos_fibra,
        CAST(coalesce(sum(r.acessos) FILTER (WHERE r.meio_acesso = 'Satélite'), 0) AS BIGINT)    AS acessos_satelite,
        CAST(coalesce(sum(r.acessos) FILTER (WHERE r.is_vivo), 0) AS BIGINT)                     AS acessos_vivo,
        -- Fibra da Vivo: é o "sinal de rede" do modo Converter (03_score.sql). Fora das
        -- cidades com fibra, a Vivo aparece quase só com cabo metálico (ADSL legado).
        CAST(coalesce(sum(r.acessos) FILTER (WHERE r.is_vivo AND r.meio_acesso = 'Fibra'), 0) AS BIGINT) AS acessos_vivo_fibra,
        -- Prestadoras = CNPJs distintos com acesso no município (CNPJ é a prestadora).
        -- Informativo: um grupo com vários CNPJs conta várias vezes aqui. O número
        -- coerente com o HHI é n_concorrentes (bloco 2).
        count(DISTINCT r.cnpj) FILTER (WHERE r.acessos > 0)                                   AS n_prestadoras
    FROM clean_populacao AS pop
    LEFT JOIN acessos_ref AS r USING (cod_ibge)
    GROUP BY pop.cod_ibge
),

-- Bloco 2: concorrência (HHI), em três passos.
-- Passo 1: quem é o concorrente. É o grupo econômico, exceto em 'OUTROS', que
-- reúne ~12 mil provedores independentes (inclusive a Starlink): lá, cada CNPJ
-- é um concorrente. Contando "OUTROS" como um só, quase todo município pareceria
-- um monopólio (comparação em docs/notas_dados.md, seção 1). O prefixo 'CNPJ '
-- impede que um CNPJ se confunda com o nome de um grupo.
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
-- Passo 2: participação de cada concorrente, em % (0 a 100). O sum(..) OVER
-- (PARTITION BY cod_ibge) é uma window function: devolve o total do município
-- em cada linha, sem agrupar. Ela não pode ficar dentro de outro sum(), por isso
-- o HHI é calculado num passo separado.
participacoes AS (
    SELECT
        cod_ibge,
        100.0 * acessos / NULLIF(sum(acessos) OVER (PARTITION BY cod_ibge), 0) AS part_pct
    FROM concorrentes
),
-- Passo 3: HHI = soma dos quadrados das participações (0 a 10.000).
-- Ex.: dois concorrentes com 50% cada: 50² + 50² = 5.000.
-- n_concorrentes usa a mesma definição de concorrente do HHI, então os dois
-- conversam: o HHI nunca é menor que 10.000 ÷ n_concorrentes.
concorrencia AS (
    SELECT
        cod_ibge,
        sum(part_pct * part_pct)               AS hhi,
        count(*) FILTER (WHERE part_pct > 0)   AS n_concorrentes
    FROM participacoes
    GROUP BY cod_ibge
),

-- Bloco 3: acessos 12 meses antes, para o crescimento: a mediana da janela de
-- comparação (jul, ago e set/2025), com a mesma regra da referência. Liga pela
-- data (a janela vem de mes_comp), não por LAG: o LAG pega "a linha anterior",
-- que só é o mês certo se não faltar nenhum mês no meio. Aqui não há coalesce:
-- município sem linha na janela de comparação (Boa Esperança do Norte, criado em
-- 2025) fica NULL = "sem base para comparar", e não 0, que daria crescimento infinito.
acessos_comp AS (
    SELECT
        cod_ibge,
        CAST(sum(acessos) AS BIGINT) AS acessos_12m_antes
    FROM acessos_mediana
    WHERE periodo = 'comp'
    GROUP BY cod_ibge
)

-- Bloco 4 (dados do IBGE) não precisa de CTE: clean_censo_domicilios e
-- clean_censo_renda já têm uma linha por município e entram direto no JOIN abaixo.

-- A base é a clean_populacao, a única com os 5.571 municípios. LEFT JOIN: um
-- município sem linha em acessos_mun continua na tabela, em vez de sumir.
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
    -- Divisões: NULLIF(x, 0) troca 0 por NULL, e dividir por NULL dá NULL em vez
    -- de erro. No DuckDB, '/' entre inteiros devolve DOUBLE (número com casas
    -- decimais: 0,54, não 0). Atenção: no PostgreSQL, 5 / 2 = 2.
    -- Os picos e vales de um mês só (docs/notas_dados.md, alertas 1 e 11) são
    -- tratados pela mediana de 3 meses (tabela acessos_mediana), com os limites
    -- descritos lá: setembro/2026 incompleto e acessos que mudam de fatia.
    100.0 * am.acessos / NULLIF(pop.populacao_2026, 0)  AS densidade,      -- por 100 habitantes
    am.acessos_fibra    / NULLIF(am.acessos, 0)         AS part_fibra,     -- 0 a 1
    am.acessos_satelite / NULLIF(am.acessos, 0)         AS part_satelite,  -- 0 a 1
    am.acessos_vivo     / NULLIF(am.acessos, 0)         AS part_vivo,      -- 0 a 1
    am.n_prestadoras,
    co.n_concorrentes,
    co.hhi,                                                                -- 0 a 10.000
    ac.acessos_12m_antes,
    -- Variação em 12 meses (0,10 = +10%). Indicador só da ficha, fora do score:
    -- em municípios pequenos ele ainda mede muito a irregularidade de envio dos
    -- provedores (mesmo com a mediana, uma queda que dura 3 meses passa).
    -- Guardamos a base (acessos_12m_antes) para o app poder avisar.
    am.acessos / NULLIF(ac.acessos_12m_antes, 0) - 1    AS crescimento_12m,
    -- Bloco 4: Censo 2022. Boa Esperança do Norte (criado em 2025) fica NULL em
    -- tudo daqui para baixo: não existe no Censo, e não estimamos.
    dom.domicilios_total,
    dom.domicilios_urbanos,
    dom.domicilios_rurais / NULLIF(dom.domicilios_total, 0) AS part_rural,  -- 0 a 1
    ren.renda_pc_media,     -- vai para o score (mais valores distintos, menos empates)
    ren.renda_pc_mediana,   -- só para a ficha
    -- Domicílios sem banda larga = domicílios (2022) − acessos de Pessoa Física
    -- (2026), com mínimo 0. Aproximação: os anos são diferentes e um domicílio
    -- pode ter mais de um contrato. O CASE é necessário porque o greatest() do
    -- DuckDB ignora NULL: greatest(NULL, 0) dá 0, e Boa Esperança do Norte
    -- apareceria com "0 domicílios sem banda larga" em vez de "sem dado".
    CASE WHEN dom.domicilios_total IS NULL THEN NULL
         ELSE greatest(dom.domicilios_total - am.acessos_pf, 0)
    END                                                  AS domicilios_sem_bl
FROM clean_populacao AS pop
LEFT JOIN acessos_mun            AS am  USING (cod_ibge)
LEFT JOIN concorrencia           AS co  USING (cod_ibge)
LEFT JOIN acessos_comp           AS ac  USING (cod_ibge)
LEFT JOIN clean_censo_domicilios AS dom USING (cod_ibge)
LEFT JOIN clean_censo_renda      AS ren USING (cod_ibge);
