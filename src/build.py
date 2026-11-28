"""Constrói o banco DuckDB do projeto (data/radar.duckdb) a partir de data/raw/.

Uso, a partir da raiz do projeto e com o venv ativo:
    python -m src.build

O banco é recriado do zero a cada execução: ele é sempre o resultado dos arquivos
brutos + código, nunca de edições manuais. Este é o único programa que escreve no banco.
"""

import os
from pathlib import Path

import duckdb
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DB_PATH = ROOT / "data" / "radar.duckdb"
SQL_DIR = ROOT / "sql"
GOLD_DIR = ROOT / "data" / "gold"  # saída para o app (o 03_score.sql grava aqui)
GOLD_PARQUET = GOLD_DIR / "municipios.parquet"
POP_XLSX = ROOT / "data" / "raw" / "POP2026_20261029.xlsx"


def carregar_populacao(con: duckdb.DuckDBPyConnection) -> None:
    """Lê a planilha de população com o pandas e grava como tabela crua `raw_populacao`.

    O DuckDB não lê .xlsx sem extensão, então o pandas faz só a leitura (a "borda").
    A limpeza (rodapé, código de 7 dígitos) fica no SQL, junto com a das outras bases.
    """
    df = pd.read_excel(
        POP_XLSX,
        sheet_name="MUNICÍPIOS",
        header=1,  # a 1ª linha é um título; o cabeçalho está na 2ª
        dtype={"COD. UF": str, "COD. MUNIC": str},  # texto, para não perder o zero de '00015'
    )
    con.register("df_populacao", df)  # deixa o DataFrame visível para o SQL
    con.execute("CREATE TABLE raw_populacao AS SELECT * FROM df_populacao")
    con.unregister("df_populacao")


def rodar_sql(con: duckdb.DuckDBPyConnection) -> None:
    """Roda os arquivos de sql/ em ordem alfabética (01_, 02_, ...)."""
    arquivos = sorted(SQL_DIR.glob("*.sql"))
    if not arquivos:
        print("[aviso] nenhum arquivo .sql em sql/ ainda")
    for arquivo in arquivos:
        print(f"[sql] {arquivo.name}")
        try:
            con.execute(arquivo.read_text(encoding="utf-8"))
        except duckdb.Error:
            print(f"[erro] falha ao rodar {arquivo.name}")
            raise  # repassa o erro original do DuckDB, com a mensagem completa


def mostrar_resumo(con: duckdb.DuckDBPyConnection) -> None:
    """Lista as tabelas do banco com o número de linhas: checagem visual rápida."""
    tabelas = con.execute(
        "SELECT table_name FROM information_schema.tables "
        "WHERE table_schema = 'main' ORDER BY table_name"
    ).fetchall()
    print("Tabelas no banco:")
    for (nome,) in tabelas:
        linhas = con.execute(f'SELECT count(*) FROM "{nome}"').fetchall()[0][0]
        print(f"  {nome}: {linhas:,} linhas")


def main() -> None:
    # Os SQL citam caminhos relativos ('data/raw/...'): eles partem da raiz do projeto.
    os.chdir(ROOT)

    # Recria do zero. O .wal é um arquivo temporário que o DuckDB pode deixar ao lado do banco.
    DB_PATH.unlink(missing_ok=True)
    DB_PATH.with_name(DB_PATH.name + ".wal").unlink(missing_ok=True)

    # O COPY do 03_score.sql não cria pastas. exist_ok=True: se já existe, segue.
    GOLD_DIR.mkdir(parents=True, exist_ok=True)
    # Apaga o Parquet antigo junto com o banco: se algum SQL falhar antes do COPY,
    # não sobra um arquivo velho com cara de novo (e ele iria para o Git).
    GOLD_PARQUET.unlink(missing_ok=True)

    with duckdb.connect(str(DB_PATH)) as con:
        carregar_populacao(con)
        rodar_sql(con)
        mostrar_resumo(con)
    print(f"Pronto. Banco em {DB_PATH}")
    print(f"       Gold em {GOLD_PARQUET}")


if __name__ == "__main__":
    main()
