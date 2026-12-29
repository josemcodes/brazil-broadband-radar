"""Pesos definidos pelos dados (CRITIC), gravados em data/gold/pesos_critic.json.

Uso: python -m src.pesos, depois do build. Não muda o score padrão
(Expandir: 25/30/30/15; Converter: 20% por pilar).
peso = desvio-padrão × soma de (1 − correlação com os outros): pesa mais o pilar
que varia mais e repete menos os outros. Usa todos os municípios de cada modo, inclusive
os fora do ranking, e a densidade de hoje. Por que não um modelo: notas, seção 14.
"""

import json
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
GOLD_PARQUET = ROOT / "data" / "gold" / "municipios.parquet"
SAIDA = ROOT / "data" / "gold" / "pesos_critic.json"

# Pilar -> (coluna, transformação, sentido). Sentido +1 = maior é melhor; log nos
# indicadores muito assimétricos.
PILARES = {
    "demanda": ("domicilios_urbanos", "log", +1),
    "saturacao": ("densidade", "nenhuma", -1),
    "renda": ("renda_pc_media", "log", +1),
    "concorrencia": ("hhi", "nenhuma", -1),
    "conversao": ("part_vivo", "nenhuma", -1),
}
PILARES_POR_MODO = {
    "Expandir": ["demanda", "saturacao", "renda", "concorrencia"],
    "Converter": ["demanda", "saturacao", "renda", "concorrencia", "conversao"],
}


def normalizar(valores: pd.Series, transformacao: str, sentido: int) -> pd.Series:
    """Reescala para 0 a 1 ("1 = melhor"), com corte nos percentis 1 e 99.

    Não usa percentis: o CRITIC precisa da dispersão real dos valores.
    """
    x = valores.astype(float)
    if transformacao == "log":
        x = np.log(x)
    baixo, alto = x.quantile([0.01, 0.99])
    x = x.clip(baixo, alto)
    z = (x - baixo) / (alto - baixo)
    return z if sentido > 0 else 1 - z


def critic(normalizados: pd.DataFrame) -> pd.Series:
    """Pesos CRITIC: desvio-padrão × soma de (1 − correlação), reescalados para somar 1."""
    desvio = normalizados.std()
    correlacao = normalizados.corr()
    informacao = desvio * (1 - correlacao).sum()  # a diagonal soma 0
    return informacao / informacao.sum()


def main() -> None:
    if not GOLD_PARQUET.exists():
        print(f"[erro] arquivo gold não encontrado em {GOLD_PARQUET}. Rode antes: python -m src.build")
        raise SystemExit(1)

    municipios = pd.read_parquet(GOLD_PARQUET)
    saida = {"metodo": "CRITIC", "mes_ref": str(pd.Timestamp(municipios["mes_ref"].iloc[0]).date())}

    for modo, pilares in PILARES_POR_MODO.items():
        do_modo = municipios[municipios["modo"] == modo]
        normalizados = pd.DataFrame({
            p: normalizar(do_modo[PILARES[p][0]], PILARES[p][1], PILARES[p][2]) for p in pilares
        })
        pesos = critic(normalizados)
        saida[modo] = {p: float(pesos[p]) for p in pilares}

        print(f"-- {modo} ({len(do_modo)} municípios)")
        for p in pilares:
            print(f"   {p:13} {pesos[p]:6.1%}  (iguais: {1 / len(pilares):.1%})".replace(".", ","))

    SAIDA.write_text(json.dumps(saida, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"[pesos] gravado em {SAIDA.name}")


if __name__ == "__main__":
    main()
