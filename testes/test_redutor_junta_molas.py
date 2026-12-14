"""Redutor, junta de expansão e suportes de mola (como o CAESAR) contra soluções conhecidas."""
import copy

import numpy as np
import pytest

from modelos_sinteticos import elemento, modelo
from piperan import materiais
from piperan import molas
from piperan import projeto as PJ
from piperan.b31_3 import sif_redutor
from piperan.casos_padrao import casos_padrao
from piperan.elementos import Secao
from piperan.malha import DEGRAUS_REDUTOR, montar
from piperan.modelo import Restricao
from piperan.solver import Analise

OD2, T2 = 114.3, 6.02        # 4" Sch 40
EA = None


def _forca(no, v):
    return {no: [np.array(v, float)] + [None] * 8}


def test_redutor_igual_a_degraus_feitos_a_mao():
    red = elemento(20, 30, [300, 0, 0], redutor={"od2": OD2, "t2": T2, "alfa": 15.0})
    mod = modelo([elemento(10, 20, [2000, 0, 0]), red], [Restricao(10, "ANC")])
    mod.forcas = _forca(30, [0, -1000, 0, 0, 0, 0])
    a = elemento(10, 20, [2000, 0, 0])
    degraus = []
    for k in range(DEGRAUS_REDUTOR):
        fm = (k + 0.5) / DEGRAUS_REDUTOR
        de, para = (20 if k == 0 else 100 + k), (30 if k == DEGRAUS_REDUTOR - 1 else 101 + k)
        degraus.append(elemento(de, para, [30, 0, 0], od=a.od + fm * (OD2 - a.od), t=a.t + fm * (T2 - a.t)))
    ref = modelo([a] + degraus, [Restricao(10, "ANC")])
    ref.forcas = mod.forcas
    for dfn in ("F1", "W"):
        assert np.allclose(Analise(mod).rodar(dfn).u[30], Analise(ref).rodar(dfn).u[30], rtol=1e-9, atol=1e-12)
    assert len(montar(mod).trechos) == 1 + DEGRAUS_REDUTOR
    t = montar(mod).trechos[-1]
    assert sif_redutor(t.el) == pytest.approx(0.5 + 0.01 * 15.0 * np.sqrt(OD2 / T2))


def test_continuar_depois_do_redutor_herda_o_diametro_menor():
    mod = modelo([elemento(10, 20, [300, 0, 0], redutor={"od2": OD2, "t2": T2, "alfa": None})], [Restricao(10, "ANC")])
    i = PJ.continuar(mod)
    assert (mod.elementos[i].od, mod.elementos[i].t, mod.elementos[i].redutor) == (OD2, T2, None)


def _linha_com_junta(junta, T1=0.0, P1=0.0):
    Ts = [T1] + [0.0] * 8
    Ps = [P1] + [0.0] * 8
    els = [elemento(10, 20, [3000, 0, 0], T=list(Ts), P=list(Ps)),
           elemento(20, 21, [0, 0, 0], junta=junta, T=list(Ts), P=list(Ps)),
           elemento(21, 30, [3000, 0, 0], T=list(Ts), P=list(Ps))]
    return modelo(els, [Restricao(10, "ANC"), Restricao(30, "ANC")])


def test_junta_comprimento_zero_forca_termica_axial():
    ka = 100.0
    mod = _linha_com_junta({"ka": ka}, T1=150.0)
    res = Analise(mod).rodar("T1")
    eps = materiais.deformacao_termica("A106 B", 150.0, mod.t_ambiente, 106)
    ea = mod.elementos[0].E * Secao(mod.elementos[0].od, mod.elementos[0].t).A
    esperado = ka * eps * 6000 / (1 + ka * 6000 / ea)
    assert abs(res.reacoes[0][0]) == pytest.approx(esperado, rel=1e-6)
    assert abs(res.u[20][0] - res.u[21][0]) == pytest.approx(esperado / ka, rel=1e-6)   # a junta absorve


def test_junta_empuxo_de_pressao_divide_entre_junta_e_tubos():
    ka, ide, P = 100.0, 200.0, 1.0
    mod = _linha_com_junta({"ka": ka, "id_ef": ide}, P1=P)
    res = Analise(mod).rodar("P1")
    T = P * np.pi / 4 * ide ** 2
    k1 = mod.elementos[0].E * Secao(mod.elementos[0].od, mod.elementos[0].t).A / 3000
    assert abs(res.reacoes[0][0]) == pytest.approx(T * k1 / (k1 + 2 * ka), rel=1e-6)
    assert res.reacoes[0][0] * res.reacoes[1][0] < 0                       # empurra as duas ancoragens


def test_junta_com_comprimento_rigidezes_axial_lateral_e_flexao():
    j = {"ka": 200.0, "kt": 50.0, "kb": 1.0e8, "kr": 1.0e8}

    def um(rest, F):
        mod = modelo([elemento(10, 20, [500, 0, 0], junta=j)], [Restricao(10, "ANC")] + rest)
        mod.forcas = _forca(20, F)
        return Analise(mod).rodar("F1").u[20]
    guiado = [Restricao(20, "RX"), Restricao(20, "RY"), Restricao(20, "RZ")]
    assert um(guiado, [0, 0, 100, 0, 0, 0])[2] == pytest.approx(100 / 50.0, rel=1e-6)   # lateral, pontas sem girar
    assert um([], [100, 0, 0, 0, 0, 0])[0] == pytest.approx(100 / 200.0, rel=1e-6)       # axial
    assert um([], [0, 0, 0, 0, 1.0e5, 0])[4] == pytest.approx(1.0e5 / 1.0e8, rel=1e-6)   # flexão


def _riser_com_mola(tipo):
    Ts = [200.0] + [0.0] * 8
    els = [elemento(10, 20, [0, 3000, 0], T=list(Ts)), elemento(20, 30, [4000, 0, 0], T=list(Ts)),
           elemento(30, 40, [4000, 0, 0], T=list(Ts))]
    rest = [Restricao(10, "ANC"), Restricao(40, "ANC"), Restricao(30, "MOLA", mola=tipo)]
    mod = modelo(els, rest)
    mod.casos = casos_padrao(mod)
    return mod


def test_mola_variavel_projetada_como_o_caesar():
    mod = _riser_com_mola("projetar")
    assert [c.definicao for c in mod.casos][:2] == ["W+T1+H", "W+H"]
    rel = molas.projetar(mod)
    d = rel[0]
    assert d["carga_quente"] > 0 and abs(d["curso"]) > molas.CURSO_MIN
    assert d["variacao"] == pytest.approx(0.25, rel=1e-9)
    assert d["carga_fria"] == pytest.approx(d["carga_quente"] + d["k"] * d["curso"], rel=1e-9)
    r = mod.restricoes[2]
    assert (r.rigidez, r.carga_fria) == (d["k"], d["carga_fria"])
    an = Analise(mod)
    for dfn in ("W+T1+H", "W+H"):
        res = an.rodar(dfn)
        y = res.u[30][1]
        assert res.reacoes[2][1] == pytest.approx(d["carga_fria"] - d["k"] * y, rel=1e-9)
    # peso restringido: a mola com carga fria segura o peso dela (W+H perto do peso restringido)
    w = copy.deepcopy(mod)
    w.restricoes[2] = Restricao(30, "Y")
    total = sum(abs(x[1]) for x in Analise(w).rodar("W").reacoes.values())
    sus = an.rodar("W+H")
    assert sum(x[1] for x in sus.reacoes.values()) == pytest.approx(total, rel=1e-6)   # equilíbrio vertical


def test_mola_de_carga_constante():
    mod = _riser_com_mola("constante")
    d = molas.projetar(mod)[0]
    assert d["k"] == 0.0 and d["carga_fria"] == pytest.approx(d["carga_quente"])
    an = Analise(mod)
    for dfn in ("W+T1+H", "W+H"):
        assert an.rodar(dfn).reacoes[2][1] == pytest.approx(d["carga_quente"], rel=1e-9)
