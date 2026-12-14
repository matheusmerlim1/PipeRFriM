"""Leitor do arquivo neutro .CII: o modelo lido tem de ser o mesmo do MC_INPUT.TXT da mesma análise (caso_a) e dar os
mesmos resultados."""
from pathlib import Path

import numpy as np
import pytest

from piperan import casos as C
from piperan import leitor_entrada as LE
from piperan.caesar import cmat
from piperan.caesar import leitor_cii as LC

D = Path(__file__).parent / "dados" / "caso_a"

pytestmark = pytest.mark.skipif(not cmat.disponivel(), reason="cmat.BIN (banco do CAESAR) não instalado")


@pytest.fixture(scope="module")
def modelos():
    return LE.ler(D / "MC_INPUT.TXT"), LC.ler(D / "modelo.CII")


def test_cmat_E_e_Sh_do_registro_b313():
    # E a frio e a quente iguais ao MC_INPUT (registro de código 3 do material 305)
    assert np.isclose(cmat.modulo(None, numero=305), 202705.856, rtol=1e-6)
    assert np.isclose(cmat.modulo(25, numero=305), 202483.04, rtol=1e-6)
    assert np.isclose(cmat.modulo(55, numero=305), 200764.528, rtol=1e-6)
    assert np.isclose(cmat.admissivel_quente(55, numero=305), 20000 * 6.894757e-3, rtol=1e-6)


def test_modelo_igual_ao_mc_input(modelos):
    a, b = modelos
    assert len(a.elementos) == len(b.elementos) == 93
    for x, y in zip(a.elementos, b.elementos):
        assert (x.de, x.para, x.material, x.material_no) == (y.de, y.para, y.material, y.material_no)
        for c in ("od", "t", "t_isol", "corrosao", "P_hidro", "E", "nu", "rho_tubo", "rho_isol", "rho_fluido"):
            assert np.isclose(getattr(x, c), getattr(y, c), rtol=1e-4), (x.de, c)
        assert np.allclose(x.d, y.d, atol=1e-3) and np.allclose(x.T, y.T) and np.allclose(x.P, y.P)
        assert np.allclose(x.E_quente, y.E_quente, rtol=1e-6)
        assert (x.rigido is None) == (y.rigido is None) and np.isclose(x.rigido or 0, y.rigido or 0, rtol=1e-5)
        assert (x.curva is None) == (y.curva is None)
        if x.curva:
            assert np.isclose(x.curva.raio, y.curva.raio, rtol=1e-6) and x.curva.nos == y.curva.nos
    chave = lambda m: sorted((r.no, r.tipo, r.rigidez, r.folga, r.atrito, r.tag) for r in m.restricoes)
    assert chave(a) == chave(b)
    assert sorted((i.no, i.tipo) for i in a.intersecoes) == sorted((i.no, i.tipo) for i in b.intersecoes)


def test_mesmos_resultados(modelos):
    a, b = modelos
    casos = LE.casos_da_saida(D / "MC_OUTPUT.TXT")
    sel = [c for c in casos if c.numero in (1, 2, 6, 7)]       # HYD, OPE, SUS, Alt-SUS
    ra, rb = C.rodar(a, sel), C.rodar(b, sel)
    for n in ra:
        du = max(np.abs(ra[n].res.u[k] - rb[n].res.u[k]).max() for k in ra[n].res.u)
        assert du < 1e-3, (n, du)
