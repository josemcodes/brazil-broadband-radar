"""Baixa as bases brutas do projeto para data/raw/ (camada raw).

Uso, a partir da raiz do projeto e com o venv ativo:
    python -m src.download

Depois dos downloads, extrai do ZIP da Anatel só os arquivos usados pela pipeline
para data/raw/anatel/ (o DuckDB não lê CSV de dentro de um ZIP).

O script é idempotente: arquivos que já existem não são baixados nem extraídos de novo.
Para forçar um novo download, apague o arquivo em data/raw/ e rode outra vez.
Para atualizar a Anatel (o ZIP muda todo mês), apague o ZIP e a pasta data/raw/anatel/.
"""

import shutil
import zipfile
from pathlib import Path

import requests

# Pasta de destino, montada a partir da localização deste arquivo, e não da pasta
# onde o terminal está: src/download.py -> parents[0] = src/, parents[1] = raiz.
RAW_DIR = Path(__file__).resolve().parents[1] / "data" / "raw"

# Tamanho de cada pedaço lido durante o download: 1 MB.
CHUNK_SIZE = 1024 * 1024

# Cada fonte é um par (nome do arquivo em data/raw, URL de origem).
FONTES = [
    (
        "acessos_banda_larga_fixa.zip",
        "https://www.anatel.gov.br/dadosabertos/paineis_de_dados/acessos/acessos_banda_larga_fixa.zip",
    ),
    (
        "Glossario.pdf",
        "https://www.anatel.gov.br/dadosabertos/PDA/Acessos/SCM/Glossario.pdf",
    ),
    # IBGE: estimativa de população 2026 (mesmo ano dos acessos da Anatel).
    (
        "POP2026_20261029.xlsx",
        "https://ftp.ibge.gov.br/Estimativas_de_Populacao/Estimativas_2026/POP2026_20261029.xlsx",
    ),
    # Censo 2022 via API do SIDRA. Cada /letra/valor da URL é um filtro:
    # t = tabela, n6 = municípios, v = variáveis, p = período, cN = classificação N.
    # Tabela 9922: domicílios (v381) e moradores (v382), por situação Total/Urbana/Rural (c1).
    (
        "censo2022_t9922_domicilios_situacao.json",
        "https://apisidra.ibge.gov.br/values/t/9922/n6/all/v/381,382/p/2022/c1/all",
    ),
    # Tabela 10295: renda domiciliar per capita média (v13431) e mediana (v13534),
    # só a categoria Total de sexo (c2), cor ou raça (c86) e grupo de idade (c58).
    (
        "censo2022_t10295_renda_per_capita.json",
        "https://apisidra.ibge.gov.br/values/t/10295/n6/all/v/13431,13534/p/2022/c2/6794/c86/95251/c58/95253",
    ),
]

# Arquivos extraídos do ZIP da Anatel. Formato "_Colunas": uma coluna por mês
# (o DuckDB transforma em uma linha por mês com UNPIVOT). 2025 entra por causa do
# crescimento em 12 meses; o Total serve para validar as somas.
ANATEL_ZIP = RAW_DIR / "acessos_banda_larga_fixa.zip"
ANATEL_DIR = RAW_DIR / "anatel"
ARQUIVOS_ANATEL = [
    "Acessos_Banda_Larga_Fixa_2025_Colunas.csv",
    "Acessos_Banda_Larga_Fixa_2026_Colunas.csv",
    "Acessos_Banda_Larga_Fixa_Total.csv",
    "Densidades.pdf",
]


def formatar_tamanho(n_bytes: int) -> str:
    """Mostra o tamanho em KB ou em MB, conforme a ordem de grandeza."""
    if n_bytes < 1e6:
        return f"{n_bytes / 1e3:,.1f} KB"
    return f"{n_bytes / 1e6:,.1f} MB"


def baixar(url: str, destino: Path) -> None:
    """Baixa `url` para `destino` em pedaços, sem baixar de novo o que já existe."""
    if destino.exists():
        print(f"[pula] {destino.name} já existe")
        return

    # Baixa primeiro para "nome.part" e só renomeia no final. Se o download cair
    # no meio, sobra um .part, e não um arquivo quebrado com o nome definitivo.
    temporario = destino.with_name(destino.name + ".part")
    print(f"[baixa] {destino.name}")

    with requests.get(url, stream=True, timeout=60) as resposta:
        resposta.raise_for_status()  # para aqui se o servidor responder com erro (404, 500...)
        total = int(resposta.headers.get("Content-Length", 0))  # 0 se o servidor não informar
        baixado = 0

        with open(temporario, "wb") as arquivo:
            for pedaco in resposta.iter_content(chunk_size=CHUNK_SIZE):
                arquivo.write(pedaco)
                baixado += len(pedaco)
                if total:
                    progresso = f"  {baixado / total:6.1%}  {formatar_tamanho(baixado)} de {formatar_tamanho(total)}"
                else:
                    progresso = f"  {formatar_tamanho(baixado)}"
                # O \r volta ao início da linha, mas não apaga o texto anterior: o ljust
                # completa com espaços para cobrir restos de uma linha mais longa.
                print(progresso.ljust(50), end="\r")

    print()  # sai da linha de progresso
    temporario.replace(destino)
    print(f"[ok] {destino.name} ({formatar_tamanho(baixado)})")


def extrair(zip_path: Path, nomes: list[str], destino_dir: Path) -> None:
    """Extrai de `zip_path` só os arquivos em `nomes`, sem extrair de novo o que já existe."""
    destino_dir.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_path) as z:
        for nome in nomes:
            destino = destino_dir / nome
            if destino.exists():
                print(f"[pula] {nome} já extraído")
                continue

            # Mesma proteção do download: grava em .part e só renomeia no final.
            temporario = destino.with_name(nome + ".part")
            print(f"[extrai] {nome}")
            with z.open(nome) as origem, open(temporario, "wb") as arquivo:
                shutil.copyfileobj(origem, arquivo, CHUNK_SIZE)  # copia em pedaços de 1 MB
            temporario.replace(destino)
            print(f"[ok] {nome} ({formatar_tamanho(destino.stat().st_size)})")


def main() -> None:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    for nome, url in FONTES:
        baixar(url, RAW_DIR / nome)
    extrair(ANATEL_ZIP, ARQUIVOS_ANATEL, ANATEL_DIR)
    print(f"Pronto. Arquivos em {RAW_DIR}")


if __name__ == "__main__":
    main()
