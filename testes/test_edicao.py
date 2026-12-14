"""Operações das barras laterais (piperan.edicao) e desfazer/refazer da janela."""
import os

import numpy as np
import pytest

from piperan import edicao as ED
from piperan import projeto as PJ
from piperan.modelo import Restricao


def _linha():
    mod = PJ.novo("x")
    mod.elementos[0].d = np.array([1000.0, 0, 0])
    for d in ([0, 0, 1000.0], [1000.0, 0, 0]):
        k = PJ.continuar(mod)
        mod.elementos[k].d = np.array(d)
    mod.restricoes = [Restricao(10, "ANC"), Restricao(30, "+Y")]
    return mod                                    # 10→20→30→40


def test_renumerar_trecho_e_colisao():
    mod = _linha()
    ED.renumerar(mod, 1, 2, 100)                  # 20→30, 30→40 viram 120→130, 130→140; 20 é compartilhado
    assert [(e.de, e.para) for e in mod.elementos] == [(10, 120), (120, 130), (130, 140)]
    assert {r.no for r in mod.restricoes} == {10, 130}
    with pytest.raises(ValueError):
        ED.renumerar(mod, 2, 2, -10)              # 130→120 colide com nó de fora


def test_girar_duplicar_distancia_fechar():
    mod = _linha()
    ED.girar(mod, 2, 2, "Y", 90)
    assert np.allclose(mod.elementos[2].d, [0, 0, -1000], atol=1e-9)
    L, d = ED.distancia(mod, 10, 30)
    assert np.isclose(L, np.hypot(1000, 1000))
    k = ED.duplicar(mod, 0, 1)
    assert k == 3 and mod.elementos[3].de == 40 and len(mod.elementos) == 5
    n = ED.fechar_laco(mod, 10, 40)
    assert np.allclose(mod.elementos[n].d, ED.distancia(mod, 10, 40)[1])


def test_aplicar_tp_e_excluir_trecho():
    mod = _linha()
    ED.aplicar_tp(mod, [0, 2], T={0: 150.0}, P={1: 2.0})
    assert [e.T[0] for e in mod.elementos] == [150.0, mod.elementos[1].T[0], 150.0] and mod.elementos[2].P[1] == 2.0
    ED.excluir_trecho(mod, 1, 2)
    assert len(mod.elementos) == 1
    with pytest.raises(ValueError):
        ED.excluir_trecho(mod, 0, 0)


def test_incremento_e_notas_salvam(tmp_path):
    mod = _linha()
    mod.incremento, mod.notas = 5, "linha de teste"
    k = PJ.continuar(mod)
    assert mod.elementos[k].para == 45
    m2 = PJ.carregar(PJ.salvar(mod, tmp_path / "a.pfm"))
    assert m2.incremento == 5 and m2.notas == "linha de teste"


def test_desfazer_refazer_na_janela(tmp_path):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    QtW = pytest.importorskip("PySide6.QtWidgets")
    from interface import app as mod_app
    from interface import ferramentas_ui as F
    QtW.QApplication.instance() or QtW.QApplication([])
    j = mod_app.Janela(fora_da_tela=True)
    j.novo_projeto(str(tmp_path / "p"))
    j.entrada.dx.setText("2000"); j.entrada.dx.editingFinished.emit()
    j.entrada.continuar()
    assert len(j.mod.elementos) == 2
    assert j.desfazer() and len(j.mod.elementos) == 1
    assert j.refazer() and len(j.mod.elementos) == 2
    assert F.distancia(j, 10, 20) == pytest.approx(2000.0)
    assert F.temperatura_pressao(j, "T", 1, 200.0, True) and all(e.T[0] == 200.0 for e in j.mod.elementos)
    assert F.renumerar(j, 1, 1, 1000) and j.mod.elementos[1].para == 1030
    assert not F.excluir(j, 0, 1)                                    # não exclui tudo
