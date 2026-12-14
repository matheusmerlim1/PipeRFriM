"""B31.3 Apêndice D, Nota 7: curva de parede fina com pressão — k e SIF divididos pelos fatores de pressão, com a maior
de P1…P9 e E a frio (como o CAESAR). Curva 3" × 3,05 mm, R 114,3 mm: o CAESAR dá ii 2,626478 e io 2,188732."""
import numpy as np

from piperan.b31_3 import sif_curva
from piperan.malha import flexibilidade_curva, pressao_curva
from piperan.modelo import Curva, Elemento


def _curva(P):
    return Elemento(de=10, para=20, d=np.array([0.0, -235.0, 0.0]), od=88.9, t=3.05, E=195121.616,
                    P=list(P) + [0.0] * (9 - len(P)), curva=Curva(raio=114.3))


def test_sif_com_pressao_igual_caesar():
    ii, io = sif_curva(_curva([0.5817, 1.6707]))
    assert abs(ii - 2.626478) < 2e-5 and abs(io - 2.188732) < 2e-5


def test_sem_pressao_sem_correcao():
    e = _curva([0.0])
    assert pressao_curva(e) == (1.0, 1.0)
    h = 3.05 * 114.3 / ((88.9 - 3.05) / 2) ** 2
    assert np.isclose(flexibilidade_curva(e), 1.65 / h)
    assert np.isclose(sif_curva(e)[0], 0.9 / h ** (2 / 3))


def test_pressao_reduz_k():
    assert flexibilidade_curva(_curva([1.6707])) < flexibilidade_curva(_curva([0.0]))
