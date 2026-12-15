"""Verificação geral, parte 7 — regras do CAESAR conferidas na ajuda do próprio CAESAR II v14 (C2_Docu/LFTHelp):
  - peso de rígido = peso informado + fluido + 1,75 × isolamento do tubo equivalente; rígido de peso zero = zero
    (tópico "Insulation Weight on Rigid Elements"); W, WNC e WW.
"""
import numpy as np
import pytest

from modelos_sinteticos import elemento, modelo
from piperan.modelo import Restricao
from piperan.solver import Analise

G = 9.80665


def _valvula(peso, t_isol=75.0, rho_isol=1.5e-7, rho_fluido=8e-7, L=500.0):
    els = [elemento(10, 20, [1000, 0, 0], t_isol=t_isol, rho_isol=rho_isol, rho_fluido=rho_fluido, rho_tubo=0.0),
           elemento(20, 30, [L, 0, 0], rigido=peso, t_isol=t_isol, rho_isol=rho_isol, rho_fluido=rho_fluido),
           elemento(30, 40, [1000, 0, 0], t_isol=t_isol, rho_isol=rho_isol, rho_fluido=rho_fluido, rho_tubo=0.0)]
    return modelo(els, [Restricao(10, "ANC"), Restricao(40, "ANC")])


@pytest.mark.parametrize("caso", ["W", "WNC", "WW"])
@pytest.mark.parametrize("peso", [0.0, 1500.0])
def test_peso_de_rigido_com_isolamento_e_fluido(caso, peso):
    """15/dez: o isolamento do rígido não entrava (o CAESAR soma 1,75 × o do tubo equivalente)"""
    m = _valvula(peso)
    e = m.elementos[1]
    od, di = e.od, e.od - 2 * e.t
    iso = e.rho_isol * np.pi / 4 * ((od + 2 * e.t_isol) ** 2 - od ** 2) * G          # N/mm
    rho = {"W": e.rho_fluido, "WNC": 0.0, "WW": 1e-6}[caso]
    fl = rho * np.pi / 4 * di ** 2 * G
    tubos = 2 * 1000 * (iso + fl)                                                     # aço dos tubos = 0
    rig = 0.0 if peso == 0 else peso + 500 * (fl + 1.75 * iso)
    r = Analise(m).rodar(caso)
    Ry = sum(np.asarray(v)[1] for v in r.reacoes.values())
    assert Ry == pytest.approx(tubos + rig, rel=1e-9)


# ---------------------------------------------------------------- SIF dos tês 1–6 (B31.3 Tabela D300)
@pytest.mark.parametrize("tipo,t_pad,h_esp,ii_igual_io", [
    (1, 0.0, "T/r2", False),            # reforçado sem chapa = sem reforço (ajuda do CAESAR: "Pad Thk")
    (1, 5.0, "pad", False),
    (1, 50.0, "4.05", False),           # chapa limitada a 1,5 T → (1,75)^2,5 = 4,05
    (2, 0.0, "T/r2", False), (3, 0.0, "3.1", False), (4, 0.0, "3.1", False), (5, 0.0, "3.3", True),
    (6, 0.0, "T/r2", False)])
def test_sif_dos_tes_1_a_6(tipo, t_pad, h_esp, ii_igual_io):
    """15/dez: tipos 1, 4, 5 e 6 davam SIF = 1,0 (sem intensificação nenhuma)"""
    from piperan.b31_3 import sif_te
    e = elemento(10, 20, [1000, 0, 0])
    T, r2 = e.t, (e.od - e.t) / 2
    h = {"T/r2": T / r2, "3.1": 3.1 * T / r2, "3.3": 3.3 * T / r2, "4.05": 1.75 ** 2.5 * T / r2,
         "pad": (T + t_pad / 2) ** 2.5 / (T ** 1.5 * r2)}[h_esp]
    io = max(0.9 / h ** (2 / 3), 1.0)
    ii = io if ii_igual_io else max(0.75 * io + 0.25, 1.0)
    assert sif_te(tipo, e, t_pad=t_pad) == pytest.approx((ii, io), rel=1e-12)
    assert sif_te(tipo, e, t_pad=t_pad)[1] > 1.0                 # 6" STD: nenhum tê fica com SIF 1


def test_sif_do_te_tipo_1_com_chapa_chega_na_tensao():
    """o t_pad do tê (lido do .C2/MC_INPUT) entra na tensão: chapa maior → SIF e tensão menores"""
    from piperan import casos as C
    from piperan.modelo import Caso, Intersecao
    res = []
    for pad in (0.0, 7.0):
        m = modelo([elemento(10, 20, [2000, 0, 0]), elemento(20, 30, [2000, 0, 0]), elemento(20, 40, [0, 0, 1500])],
                   [Restricao(10, "ANC"), Restricao(30, "ANC")])
        m.forcas = {40: [np.array([1000.0, 0, 0, 0, 0, 0])] + [None] * 8}
        m.intersecoes = [Intersecao(20, 1, t_pad=pad)]
        m.casos = [Caso(1, "OCC", "F1")]
        r = C.rodar(m, pulados=[])
        res.append(max(t.codigo for t in r[1].tensoes if t.no == 20))
    assert res[1] < res[0]
