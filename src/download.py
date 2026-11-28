"""Baixa as bases brutas do projeto para data/raw/ (camada raw).

Uso, a partir da raiz do projeto e com o venv ativo:
    python -m src.download

O script é idempotente: arquivos que já existem em data/raw/ não são baixados de novo.
Para forçar um novo download, apague o arquivo em data/raw/ e rode outra vez.
"""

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
                    print(f"  {baixado / total:6.1%}  {formatar_tamanho(baixado)} de {formatar_tamanho(total)}", end="\r")
                else:
                    print(f"  {formatar_tamanho(baixado)}", end="\r")

    print()  # sai da linha de progresso
    temporario.replace(destino)
    print(f"[ok] {destino.name} ({formatar_tamanho(baixado)})")


def main() -> None:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    for nome, url in FONTES:
        baixar(url, RAW_DIR / nome)
    print(f"Pronto. Arquivos em {RAW_DIR}")


if __name__ == "__main__":
    main()
