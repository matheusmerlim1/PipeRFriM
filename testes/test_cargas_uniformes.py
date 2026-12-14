"""Cargas uniformes U1..U9 do CAESAR (aceleração em g ou força por comprimento) e leitura dos casos com coeficiente."""
import numpy as np
import pytest

from modelos_sinteticos import RHO, reto
from piperan.elementos import Secao
from piperan.modelo import G, Restricao, parcelas
from piperan.solver import Analise

SEC = Secao(168.275, 7.112)
PESO = RHO * SEC.A * G                                    # N/mm


def test_parcelas_com_coeficiente_e_sinal():
    assert parcelas("W+T1+P1-0.3827U1-U3") == [(1.0, "W"), (1.0, "T1"), (1.0, "P1"), (-0.3827, "U1"), (-1.0, "U3")]
    assert parcelas("WW+HP") == [(1.0, "WW"), (1.0, "HP")]
    assert parcelas(" w + 2T1 ") == [(1.0, "W"), (2.0, "T1")]
    with pytest.raises(ValueError):
        parcelas("W+?")


def _balanco(uniforme):
    m = reto(3000.0, 3, [Restricao(10, "ANC")])
    for e in m.elementos:
        e.uniforme = [None] * 9
        e.uniforme[0] = uniforme
    return Analise(m)


def test_aceleracao_em_g_reacao_igual_peso_vezes_g():
    an = _balanco((np.array([0.0, 0.0, 1.0]), True))         # U1 = 1 g em Z
    r = an.rodar("0.5U1")
    assert np.isclose(r.reacoes[0][2], -0.5 * PESO * 3000.0, rtol=1e-9)
    assert np.isclose(r.reacoes[0][1], 0.0, atol=1e-9)


def test_forca_por_comprimento_e_sinal_negativo():
    an = _balanco((np.array([0.02, 0.0, 0.0]), False))       # 0,02 N/mm em X (vento/corrente)
    rp, rn = an.rodar("U1"), an.rodar("-U1")
    assert np.isclose(rp.reacoes[0][0], -0.02 * 3000.0, rtol=1e-9)
    assert np.allclose(rn.reacoes[0], -rp.reacoes[0])


def test_peso_e_aceleracao_vertical_somam():
    """W + 1 g para baixo = 2 × W"""
    an = _balanco((np.array([0.0, -1.0, 0.0]), True))
    assert np.allclose(an.rodar("W+U1").u[40], 2 * an.rodar("W").u[40], rtol=1e-9)


def test_elemento_sem_carga_uniforme_ignora():
    m = reto(3000.0, 3, [Restricao(10, "ANC")])
    r = Analise(m).rodar("U2")
    assert np.allclose(r.reacoes[0], 0.0)
