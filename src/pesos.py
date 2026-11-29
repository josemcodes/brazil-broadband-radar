"""Pesos definidos pelos dados (método CRITIC): uma opção a mais de pesos no app.

Uso, a partir da raiz do projeto e com o venv ativo, depois do build:
    python -m src.pesos

Grava data/gold/pesos_critic.json, que o app oferece como alternativa aos pesos
iguais. Não muda o score padrão (pesos iguais): só propõe outros pesos para os mesmos percentis.

Por que CRITIC, e não um modelo treinado: não há, nos dados públicos, um alvo que diga
"aqui era uma boa oportunidade". O crescimento dos acessos de 2025 para 2026 não é
previsto pelos pilares (R² perto de zero), e o crescimento da fibra da Vivo mede onde a
Vivo já era forte, não onde há espaço (docs/notas_dados.md, seção 14). Sem alvo, o CRITIC
tira os pesos da estrutura dos próprios dados:

    peso = desvio-padrão do indicador × soma de (1 − correlação com cada um dos outros)

Pesa mais o indicador que VARIA mais (ajuda a separar os municípios) e que REPETE MENOS
os outros (traz informação nova).
"""

import json
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
GOLD_PARQUET = ROOT / "data" / "gold" / "municipios.parquet"
SAIDA = ROOT / "data" / "gold" / "pesos_critic.json"

# Pilar -> (coluna do indicador, transformação, sentido). Sentido +1 = maior é melhor.
# A transformação foi escolhida pela assimetria medida em cada indicador:
#   domicílios urbanos: assimetria 16 (o maior tem 164 vezes a mediana); com log, 0,34
#   renda: assimetria 0,84 a 1,36; com log, perto de 0
#   densidade, HHI e participação da Vivo: já bem comportados; o log piora a densidade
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
    """Deixa o indicador entre 0 e 1, no sentido "1 = melhor".

    O score usa percentis; aqui é diferente porque o CRITIC precisa da DISPERSÃO real
    dos valores (um percentil tem sempre a mesma dispersão). Por isso: log onde a escala
    é muito torta, corte nos percentis 1 e 99 (para um valor extremo não achatar os
    outros) e reescala para 0 a 1.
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
    correlacao = normalizados.corr()             # Pearson, entre os indicadores normalizados
    informacao = desvio * (1 - correlacao).sum()  # a diagonal soma 0 (1 − 1), só os outros contam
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
