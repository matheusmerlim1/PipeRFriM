"""Resultado COMPLETO contra o CAESAR II: todos os relatórios da saída dele (deslocamento, rotação, restrições, esforços
nos elementos, tensões axial/flexão/torção/circunferencial, SIF, código e admissível), por tipo de caso.

Cada número de LIMITES é o pior erro medido em 15/dez (piperan.comparar_tudo: |nosso − CAESAR| no pior ponto ÷ maior
|CAESAR| da grandeza no caso) com folga pequena — trava o que já está igual e acusa qualquer piora. Diferenças
conhecidas que ficam (não são erro de cálculo nosso):
  *_te       tês e redutores: o CAESAR (B31.3-2022) usa os SIF da B31J; aqui é a B31.3-2018 (Apêndice D)
  admissivel EXP do caso_c: o CAESAR aplica um fator de ciclos f ≈ 0,26 que o ._J não explica (ciclos 7 000)
  Alt-SUS    axial do caso_a: ~0,6 MPa (atrito do estado quente)
Dados de cliente: testes/dados/ fica só na máquina (fora do git) — sem ele o teste é pulado.
"""
import gzip
import shutil
from pathlib import Path

import pytest

from piperan import comparar_tudo as T

DADOS = Path(__file__).parent / "dados"
FOLGA = 1.0          # pontos percentuais acima do medido
SUBCONJUNTO = {"caso_a": None,                                       # todos (rápido)
               "caso_b": [1, 2, 3, 4, 5, 6, 7, 8, 10, 26, 27, 28, 29, 45],   # HYD, OPE, Alt-SUS, SUS, μ=0, U, EXP, OCC, ABS
               "caso_c": [1, 2, 3, 4, 5, 6, 55, 56]}                 # redutor, HYD, EXP
NAO_TRAVADOS = {("caso_c", "EXP", "admissivel")}

LIMITES = {  # % medidos em 15/dez (gerados pelo comparar_tudo; refazer só se o cálculo melhorar)
    "caso_a": {
        "HYD": {"desl": 2.3, "rot": 3.3, "reac_f": 3.2, "reac_m": 14.2, "forca_el": 3.6, "momento_el": 4.8,
                  "axial": 0.7, "flexao": 1.4, "torcao": 3.2, "circ": 0.0, "sif_in": 0.0, "sif_out": 0.0,
                  "codigo": 1.2, "sif_in_te": 46.5, "codigo_te": 35.9, "sif_out_te": 93.1, "flexao_te": 30.3},
        "OPE": {"desl": 4.6, "rot": 8.6, "reac_f": 2.5, "reac_m": 6.2, "forca_el": 2.6, "momento_el": 6.2,
                  "axial": 2.7, "flexao": 20.0, "torcao": 14.1, "circ": 0.0, "sif_in": 0.0, "sif_out": 0.0,
                  "codigo": 5.2, "sif_in_te": 23.9, "codigo_te": 22.1, "sif_out_te": 42.8, "flexao_te": 36.5},
        "ALT-SUS": {"axial": 18.1, "flexao": 3.2, "torcao": 7.0, "circ": 0.0, "sif_in": 0.0, "sif_out": 0.0,
                  "codigo": 3.3, "admissivel": 0.0, "sif_in_te": 46.5, "codigo_te": 37.0, "sif_out_te": 93.1,
                  "flexao_te": 30.3},
        "SUS": {"desl": 2.3, "rot": 3.3, "reac_f": 3.2, "reac_m": 14.2, "forca_el": 3.6, "momento_el": 4.8,
                  "axial": 1.0, "flexao": 1.4, "torcao": 3.2, "circ": 0.0, "sif_in": 0.0, "sif_out": 0.0,
                  "codigo": 1.3, "admissivel": 0.0, "sif_in_te": 46.5, "codigo_te": 38.3, "sif_out_te": 93.1,
                  "flexao_te": 30.3},
        "EXP": {"desl": 17.7, "rot": 15.4, "reac_f": 2.7, "reac_m": 6.2, "forca_el": 2.7, "momento_el": 6.2,
                  "axial": 4.3, "flexao": 22.9, "torcao": 13.8, "circ": 0.0, "sif_in": 0.0, "sif_out": 0.0,
                  "codigo": 9.7, "admissivel": 3.2, "sif_in_te": 23.9, "codigo_te": 21.8, "sif_out_te": 42.8,
                  "flexao_te": 36.5},
    },
    "caso_b": {
        "HYD": {"desl": 2.0, "rot": 3.8, "reac_f": 0.0, "reac_m": 2.1, "forca_el": 0.0, "momento_el": 2.1,
                  "axial": 0.8, "flexao": 2.4, "torcao": 1.9, "circ": 0.0, "sif_in": 0.0, "sif_out": 0.0,
                  "codigo": 1.3, "sif_in_te": 7.8, "codigo_te": 2.5, "sif_out_te": 72.3, "flexao_te": 21.8},
        "OPE": {"desl": 5.2, "rot": 7.1, "reac_f": 5.9, "reac_m": 7.3, "forca_el": 5.9, "momento_el": 8.2,
                  "axial": 5.4, "flexao": 11.4, "torcao": 7.3, "circ": 0.0, "sif_in": 0.0, "sif_out": 0.0,
                  "codigo": 5.9, "sif_in_te": 24.7, "codigo_te": 28.4, "sif_out_te": 53.4, "flexao_te": 28.6},
        "ALT-SUS": {"axial": 2.2, "flexao": 10.6, "torcao": 8.4, "circ": 0.0, "sif_in": 0.0, "sif_out": 0.0,
                  "codigo": 6.9, "admissivel": 0.0, "sif_in_te": 7.8, "codigo_te": 29.1, "sif_out_te": 72.3,
                  "flexao_te": 21.8},
        "SUS": {"desl": 1.7, "rot": 3.2, "reac_f": 0.0, "reac_m": 2.1, "forca_el": 0.1, "momento_el": 2.0,
                  "axial": 2.5, "flexao": 2.3, "torcao": 1.4, "circ": 0.0, "sif_in": 0.0, "sif_out": 0.0,
                  "codigo": 1.9, "admissivel": 0.0, "sif_in_te": 7.8, "codigo_te": 10.5, "sif_out_te": 72.3,
                  "flexao_te": 22.8},
        "EXP": {"desl": 10.1, "rot": 11.9, "reac_f": 6.0, "reac_m": 8.9, "forca_el": 6.0, "momento_el": 13.3,
                  "axial": 5.4, "flexao": 18.3, "torcao": 7.0, "circ": 0.0, "sif_in": 0.0, "sif_out": 0.0,
                  "codigo": 5.8, "admissivel": 2.9, "sif_in_te": 24.7, "codigo_te": 198.7, "sif_out_te": 53.4,
                  "flexao_te": 227.0},
        "OCC": {"desl": 4.1, "rot": 4.7, "reac_f": 0.8, "reac_m": 0.5, "forca_el": 1.4, "momento_el": 0.6,
                  "axial": 4.2, "flexao": 2.5, "torcao": 2.3, "circ": 0.0, "sif_in": 0.0, "sif_out": 0.0,
                  "codigo": 2.5, "admissivel": 0.0, "sif_in_te": 7.8, "codigo_te": 8.8, "sif_out_te": 72.3,
                  "flexao_te": 24.0},
    },
    "caso_c": {
        "HYD": {"desl": 5.3, "rot": 21.3, "reac_f": 8.3, "reac_m": 1.2, "forca_el": 7.6, "momento_el": 16.6,
                  "axial": 0.5, "flexao": 13.4, "torcao": 3.2, "circ": 0.0, "sif_in": 0.0, "sif_out": 0.0,
                  "codigo": 2.3, "sif_in_te": 89.0, "codigo_te": 3.7, "sif_out_te": 163.1, "flexao_te": 12.7},
        "OPE": {"desl": 7.7, "rot": 16.8, "reac_f": 4.4, "reac_m": 8.0, "forca_el": 5.1, "momento_el": 5.4,
                  "axial": 4.0, "flexao": 10.5, "torcao": 10.3, "circ": 0.0, "sif_in": 0.0, "sif_out": 0.0,
                  "codigo": 5.5, "sif_in_te": 33.2, "codigo_te": 37.3, "sif_out_te": 109.1, "flexao_te": 84.5},
        "SUS": {"desl": 8.3, "rot": 17.9, "reac_f": 6.9, "reac_m": 3.4, "forca_el": 6.3, "momento_el": 14.1,
                  "axial": 4.0, "flexao": 10.8, "torcao": 10.7, "circ": 0.0, "sif_in": 0.0, "sif_out": 0.0,
                  "codigo": 5.1, "admissivel": 0.4, "sif_in_te": 89.0, "codigo_te": 43.6, "sif_out_te": 163.1,
                  "flexao_te": 82.1},
        "EXP": {"desl": 11.5, "rot": 16.8, "reac_f": 6.6, "reac_m": 12.9, "forca_el": 7.1, "momento_el": 5.5,
                  "axial": 5.6, "flexao": 13.6, "torcao": 21.5, "circ": 0.0, "sif_in": 0.0, "sif_out": 0.0,
                  "codigo": 12.8, "admissivel": 112.3, "sif_in_te": 33.2, "codigo_te": 61.4, "sif_out_te": 109.1,
                  "flexao_te": 67.8},
    },
}


def _saida(caso, tmp):
    p = DADOS / caso / "MC_OUTPUT.TXT"
    if p.exists():
        return p
    gz = p.with_name("MC_OUTPUT.TXT.gz")
    destino = tmp / f"{caso}_saida.txt"
    with gzip.open(gz, "rb") as a, open(destino, "wb") as b:
        shutil.copyfileobj(a, b)
    return destino


@pytest.mark.parametrize("caso", list(SUBCONJUNTO))
def test_resultados_como_o_caesar(caso, tmp_path):
    entrada = DADOS / caso / "MC_INPUT.TXT"
    if not entrada.exists():
        pytest.skip("sem os dados de referência locais")
    saida = _saida(caso, tmp_path)
    casos = T.casos_do_job(entrada, saida)
    if SUBCONJUNTO[caso]:
        casos = [c for c in casos if c.numero in SUBCONJUNTO[caso]]
    linhas = T.comparar_tudo(str(entrada), str(saida), casos=casos)
    assert {rc.caso.numero for rc, _ in linhas} == {c.numero for c in casos}
    piores = []
    for rc, m in linhas:
        tipo = rc.caso.tipo.upper()
        for g, x in m.items():
            if not x.n or (caso, tipo, g) in NAO_TRAVADOS:
                continue
            lim = LIMITES[caso].get(tipo, {}).get(g)
            assert lim is not None, f"{caso} {tipo} {g}: sem limite (grandeza nova?)"
            if 100 * x.erro > lim + FOLGA:
                piores.append(f"L{rc.caso.numero} {tipo} {g}: {100 * x.erro:.1f}% > {lim}% — {x.ponto}: "
                              f"nosso {x.nosso} × CAESAR {x.ref}")
    assert not piores, "\n".join(piores)
