"""Casos combinados pelo MÉTODO do CAESAR (ALG, ABS, SRSS, MAX…) e tensão OCC ≤ 1,33 Sh."""
import numpy as np
import pytest

from modelos_sinteticos import em_L
from piperan import casos as C
from piperan import combinar
from piperan.modelo import Caso


def test_termos_das_definicoes():
    assert combinar.termos("L45=L6+L29") == [(1.0, 6), (1.0, 29)]
    assert combinar.termos("L3=L1-L2") == [(1.0, 1), (-1.0, 2)]
    assert combinar.termos("L9=L1,L2,L3") == [(1.0, 1), (1.0, 2), (1.0, 3)]
    assert combinar.termos("0.5L1+2*L2") == [(0.5, 1), (2.0, 2)]
    assert combinar.termos("W+T1+P1") is None and combinar.termos("W+0.3827U1") is None


def _modelo(apoio=True):
    mod = em_L(T1=150.0, apoio=apoio)
    for e in mod.elementos:
        e.P[0] = 2.0
        e.uniforme[0] = (np.array([0.0, 0.0, 0.2]), False)          # "vento" em Z
    return mod


def test_abs_soma_modulos_e_occ_contra_1_33_sh():
    mod = _modelo()
    mod.casos = [Caso(1, "SUS", "W+P1"), Caso(2, "OCC", "U1"), Caso(3, "OCC", "L3=L1+L2", metodo="ABS"),
                 Caso(4, "OCC", "L4=L1+L2", metodo="SRSS")]
    r = C.rodar(mod)
    for no in r[1].res.u:
        assert np.allclose(r[3].res.u[no], np.abs(r[1].res.u[no]) + np.abs(r[2].res.u[no]))
        assert np.allclose(r[4].res.u[no], np.hypot(r[1].res.u[no], r[2].res.u[no]))
    for k in r[1].res.reacoes:
        # carga no suporte (−reação no tubo) em módulo, como o relatório de restrições do CAESAR (L45 do caso_b)
        assert np.allclose(-r[3].res.reacoes[k], np.abs(r[1].res.reacoes[k]) + np.abs(r[2].res.reacoes[k]))
    for a, b, s in zip(r[1].tensoes, r[2].tensoes, r[3].tensoes):
        assert s.codigo == pytest.approx(a.codigo + b.codigo)            # como o CAESAR: 12 562,7 = 5 243,4 + 7 319,3
        assert s.admissivel == pytest.approx(1.33 * a.admissivel)        # OCC = 1,33 × Sh do SUS
    assert r[2].pior is not None and r[2].pior.admissivel == pytest.approx(1.33 * r[1].pior.admissivel)
    assert r[3].aprovado is not None


def test_occ_algebrico_recalcula_tensao_e_cancela_a_pressao():
    mod = _modelo(apoio=False)                                           # linear (sem apoio com atrito)
    mod.casos = [Caso(1, "OPE", "W+T1+P1"), Caso(2, "OPE", "W+T1+P1+U1"), Caso(3, "OCC", "L3=L2-L1")]
    r = C.rodar(mod)
    occ = r[3]
    assert all(t.circ == 0.0 for t in occ.tensoes)                       # P1 − P1 = 0 (CAESAR: hoop 0 no L29)
    assert occ.pior is not None and occ.pior.admissivel > 0
    so_vento = C.rodar(mod, [Caso(1, "OCC", "U1")])[1]                   # linear: igual ao caso só com o vento
    assert max(abs(a.codigo - b.codigo) for a, b in zip(occ.tensoes, so_vento.tensoes)) < 1e-3


def test_max_de_varios_casos():
    mod = _modelo()
    mod.casos = [Caso(1, "SUS", "W"), Caso(2, "OCC", "U1"), Caso(3, "OCC", "-1U1"),
                 Caso(4, "OPE", "L4=L1,L2,L3", metodo="MAX")]
    r = C.rodar(mod)
    for no in r[1].res.u:
        trio = np.array([r[k].res.u[no] for k in (1, 2, 3)])
        assert np.allclose(np.abs(r[4].res.u[no]), np.abs(trio).max(0))


def test_combinacao_de_caso_que_nao_rodou_avisa():
    mod = _modelo()
    with pytest.raises(ValueError, match="não rodaram"):
        C.rodar(mod, [Caso(1, "OCC", "L1=L2+L3", metodo="ABS")])
