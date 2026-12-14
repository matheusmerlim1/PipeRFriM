"""Motor de verificação OpenSees × motor próprio: mesmos deslocamentos e reações."""
from pathlib import Path

import numpy as np
import pytest

from modelos_sinteticos import em_L, reto
from piperan import motor_opensees as MO
from piperan.modelo import Restricao

pytestmark = pytest.mark.skipif(not MO.disponivel(), reason="OpenSees não instalado")


def test_reto_peso():
    r = MO.comparar(reto(6000.0, 6, [Restricao(10, "ANC"), Restricao(70, "+Y")]), "W")
    assert r["du"] < 1e-4 * max(r["u_max"], 1.0)
    assert r["dR"] < 1e-4 * r["R_max"]


@pytest.mark.parametrize("caso", ["W", "W+T1"])
def test_em_L_com_curva(caso):
    try:
        r = MO.comparar(em_L(), caso)
    except KeyError:
        pytest.skip("sem banco de dilatação")
    assert r["du"] < 1e-3 * r["u_max"]                  # curva em cordas: erro pequeno
    assert r["dR"] < 1e-3 * r["R_max"]


D = Path(__file__).parent / "dados" / "caso_a"


@pytest.mark.skipif(not D.exists(), reason="dados do caso_a ficam só na máquina")
@pytest.mark.parametrize("caso", ["W", "W+T1+P2", "W+T2+P2"])
def test_caso_a(caso):
    from piperan import leitor_entrada as LE
    r = MO.comparar(LE.ler(D / "MC_INPUT.TXT"), caso)
    assert r["du"] < 1e-3                               # mm
    assert r["dR"] < 1e-4 * r["R_max"]


def test_cargas_uniformes_g_e_forca():
    m = em_L(apoio=False)
    for e in m.elementos:
        e.uniforme = [None] * 9
        e.uniforme[0] = (np.array([0.0, 0.0, 1.0]), True)
        e.uniforme[2] = (np.array([0.02, 0.0, 0.0]), False)
    r = MO.comparar(m, "W+0.38U1-U3")
    assert r["du"] < 1e-3 * r["u_max"]
    assert r["dR"] < 1e-3 * r["R_max"]
