"""Baixa as bases brutas para data/raw/ e extrai do ZIP da Anatel os arquivos usados.

Uso: python -m src.download. Não baixa de novo o que já existe: para atualizar,
apague o arquivo (no caso da Anatel, o ZIP e a pasta data/raw/anatel/).
"""

import shutil
import zipfile
from pathlib import Path

import requests

RAW_DIR = Path(__file__).resolve().parents[1] / "data" / "raw"
CHUNK_SIZE = 1024 * 1024  # 1 MB

# (nome do arquivo em data/raw, URL de origem)
FONTES = [
    (
        "acessos_banda_larga_fixa.zip",
        "https://www.anatel.gov.br/dadosabertos/paineis_de_dados/acessos/acessos_banda_larga_fixa.zip",
    ),
    (
        "Glossario.pdf",
        "https://www.anatel.gov.br/dadosabertos/PDA/Acessos/SCM/Glossario.pdf",
    ),
    # IBGE: população 2026, mesmo ano dos acessos.
    (
        "POP2026_20261029.xlsx",
        "https://ftp.ibge.gov.br/Estimativas_de_Populacao/Estimativas_2026/POP2026_20261029.xlsx",
    ),
    # Censo 2022, API do SIDRA (t = tabela, n6 = municípios, v = variáveis, cN = classificação).
    # 9922: domicílios e moradores por situação Total/Urbana/Rural.
    (
        "censo2022_t9922_domicilios_situacao.json",
        "https://apisidra.ibge.gov.br/values/t/9922/n6/all/v/381,382/p/2022/c1/all",
    ),
    # 10295: renda per capita média e mediana, só os totais de sexo, cor e idade.
    (
        "censo2022_t10295_renda_per_capita.json",
        "https://apisidra.ibge.gov.br/values/t/10295/n6/all/v/13431,13534/p/2022/c2/6794/c86/95251/c58/95253",
    ),
]

# Arquivos extraídos do ZIP da Anatel (o DuckDB não lê CSV dentro de ZIP).
# 2025 entra pelo crescimento em 12 meses; o Total valida as somas.
ANATEL_ZIP = RAW_DIR / "acessos_banda_larga_fixa.zip"
ANATEL_DIR = RAW_DIR / "anatel"
ARQUIVOS_ANATEL = [
    "Acessos_Banda_Larga_Fixa_2025_Colunas.csv",
    "Acessos_Banda_Larga_Fixa_2026_Colunas.csv",
    "Acessos_Banda_Larga_Fixa_Total.csv",
    "Densidades.pdf",
]


def formatar_tamanho(n_bytes: int) -> str:
    """Tamanho em KB ou MB."""
    if n_bytes < 1e6:
        return f"{n_bytes / 1e3:,.1f} KB"
    return f"{n_bytes / 1e6:,.1f} MB"


def baixar(url: str, destino: Path) -> None:
    """Baixa `url` para `destino` em pedaços, sem baixar de novo o que já existe."""
    if destino.exists():
        print(f"[pula] {destino.name} já existe")
        return

    # Grava em .part e só renomeia no fim: download interrompido não deixa arquivo quebrado.
    temporario = destino.with_name(destino.name + ".part")
    print(f"[baixa] {destino.name}")

    with requests.get(url, stream=True, timeout=60) as resposta:
        resposta.raise_for_status()
        total = int(resposta.headers.get("Content-Length", 0))  # 0 = tamanho desconhecido
        baixado = 0

        with open(temporario, "wb") as arquivo:
            for pedaco in resposta.iter_content(chunk_size=CHUNK_SIZE):
                arquivo.write(pedaco)
                baixado += len(pedaco)
                if total:
                    progresso = f"  {baixado / total:6.1%}  {formatar_tamanho(baixado)} de {formatar_tamanho(total)}"
                else:
                    progresso = f"  {formatar_tamanho(baixado)}"
                print(progresso.ljust(50), end="\r")  # ljust apaga restos da linha anterior

    print()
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

            temporario = destino.with_name(nome + ".part")  # mesma proteção do download
            print(f"[extrai] {nome}")
            with z.open(nome) as origem, open(temporario, "wb") as arquivo:
                shutil.copyfileobj(origem, arquivo, CHUNK_SIZE)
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
