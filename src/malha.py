"""Gera data/gold/malha_municipios.geojson, a malha simplificada que o mapa do app lê.

Uso: python -m src.malha (só precisa rodar uma vez). Baixa a malha 2025 do Ipea
(geobr), guarda só o código IBGE (nome e UF vêm do gold), converte para EPSG:4326
e simplifica os contornos para o arquivo caber no navegador.
"""

from pathlib import Path

import geobr
import geopandas as gpd

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw" / "malha_municipios_2025_geobr.gpkg"
SAIDA = ROOT / "data" / "gold" / "malha_municipios.geojson"

ANO = 2025          # a única com Boa Esperança do Norte (criado em 2025)
TOLERANCIA = 0.005  # simplificação, em graus (~500 m)
CASAS = 5           # casas decimais nas coordenadas (~1 metro)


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
    # code_muni vem como float: passa por inteiro, senão vira "1100015.0".
    codigos = malha["code_muni"].astype("Int64").astype(str)
    if not (codigos.str.fullmatch(r"\d{7}").all() and codigos.is_unique):
        raise ValueError("code_muni não virou um código único de 7 dígitos em todas as linhas")

    saida = gpd.GeoDataFrame({"cod_ibge": codigos}, geometry=malha.geometry, crs=malha.crs)
    saida = saida.to_crs(epsg=4326)

    # Cada município é simplificado sozinho: surgem pequenas frestas nas divisas.
    saida["geometry"] = saida.geometry.simplify(TOLERANCIA, preserve_topology=True)
    if saida.geometry.is_empty.any() or not saida.geometry.is_valid.all():
        raise ValueError("a simplificação deixou geometrias vazias ou inválidas")

    return saida.sort_values("cod_ibge").reset_index(drop=True)


def salvar(saida: gpd.GeoDataFrame) -> None:
    """Grava o GeoJSON com as coordenadas arredondadas e mostra o tamanho."""
    SAIDA.unlink(missing_ok=True)  # se algo falhar abaixo, não sobra um arquivo antigo
    saida.to_file(SAIDA, driver="GeoJSON", COORDINATE_PRECISION=CASAS)
    tamanho_mb = SAIDA.stat().st_size / 1024 / 1024
    n = f"{len(saida):,}".replace(",", ".")
    mb = f"{tamanho_mb:.1f}".replace(".", ",")
    print(f"[malha] {n} municípios gravados em {SAIDA.name} ({mb} MB)")


def main() -> None:
    salvar(preparar(baixar()))


if __name__ == "__main__":
    main()
