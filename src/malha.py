"""Gera a malha municipal simplificada que o mapa do app usa.

Uso, a partir da raiz do projeto e com o venv ativo:
    python -m src.malha

Roda uma vez (e de novo só se a malha precisar mudar). O app não baixa a malha:
ele lê o arquivo pronto em data/gold/malha_municipios.geojson.

Passos:
  1. Baixa a malha de 2025 do Ipea (geobr) para data/raw/, só se ainda não existir.
  2. Guarda só o código do município, como texto de 7 dígitos. Nome e UF vêm do
     arquivo gold do score: uma fonte só (30 nomes diferem entre as bases, ex.:
     "Graccho Cardoso" na malha e "Gracho Cardoso" no IBGE 2026).
  3. Converte para EPSG:4326 (longitude e latitude, o que o Plotly espera) e
     simplifica os contornos, para o arquivo caber no navegador.
  4. Salva como GeoJSON, com as coordenadas arredondadas.
Números da escolha da simplificação: docs/notas_dados.md.
"""

from pathlib import Path

import geobr
import geopandas as gpd

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw" / "malha_municipios_2025_geobr.gpkg"
SAIDA = ROOT / "data" / "gold" / "malha_municipios.geojson"

ANO = 2025          # a malha mais recente; é a que tem Boa Esperança do Norte (criado em 2025)
TOLERANCIA = 0.005  # em graus (~500 m): 51 MB -> ~12,6 MB; 4 municípios mudam > 10% de área
CASAS = 5           # casas decimais nas coordenadas: 5 casas ~ 1 metro (o original tinha ~15)


def baixar() -> gpd.GeoDataFrame:
    """Lê a malha de data/raw; baixa do Ipea só se o arquivo ainda não existir."""
    if RAW.exists():
        print(f"[malha] usando o arquivo já baixado: {RAW.name}")
        return gpd.read_file(RAW)
    print(f"[malha] baixando a malha municipal de {ANO} (geobr / Ipea)...")
    malha = geobr.read_municipality(year=ANO, code_muni="all", simplified=True)
    malha.to_file(RAW, driver="GPKG")
    return malha


def preparar(malha: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """Código como texto de 7 dígitos, EPSG:4326 e contornos simplificados."""
    # code_muni vem como float (1100015.0). astype(str) direto daria "1100015.0", e o
    # join com cod_ibge falharia sem erro. Por isso passa antes por inteiro (Int64).
    codigos = malha["code_muni"].astype("Int64").astype(str)
    if not (codigos.str.fullmatch(r"\d{7}").all() and codigos.is_unique):
        raise ValueError("code_muni não virou um código único de 7 dígitos em todas as linhas")

    saida = gpd.GeoDataFrame({"cod_ibge": codigos}, geometry=malha.geometry, crs=malha.crs)
    saida = saida.to_crs(epsg=4326)

    # simplify remove vértices dos contornos. preserve_topology=True impede que um
    # polígono se cruze ou desapareça. Limite conhecido: cada município é
    # simplificado sozinho, sem olhar os vizinhos, então surgem pequenas frestas e
    # sobreposições nas divisas (invisíveis no mapa do Brasil; notáveis no zoom de UF).
    saida["geometry"] = saida.geometry.simplify(TOLERANCIA, preserve_topology=True)
    if saida.geometry.is_empty.any() or not saida.geometry.is_valid.all():
        raise ValueError("a simplificação deixou geometrias vazias ou inválidas")

    return saida.sort_values("cod_ibge").reset_index(drop=True)


def salvar(saida: gpd.GeoDataFrame) -> None:
    """Grava o GeoJSON com as coordenadas arredondadas e mostra o tamanho."""
    SAIDA.unlink(missing_ok=True)  # se algo falhar abaixo, não sobra um arquivo antigo
    # COORDINATE_PRECISION é uma opção do driver GeoJSON (GDAL): arredonda na hora de
    # escrever, sem mexer nas geometrias em memória.
    saida.to_file(SAIDA, driver="GeoJSON", COORDINATE_PRECISION=CASAS)
    tamanho_mb = SAIDA.stat().st_size / 1024 / 1024
    # Números na notação brasileira (5.571 e 8,2), formatados à parte do texto.
    n = f"{len(saida):,}".replace(",", ".")
    mb = f"{tamanho_mb:.1f}".replace(".", ",")
    print(f"[malha] {n} municípios gravados em {SAIDA.name} ({mb} MB)")


def main() -> None:
    salvar(preparar(baixar()))


if __name__ == "__main__":
    main()
