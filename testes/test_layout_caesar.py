"""Janela no jeito do CAESAR: 3D no centro, docas (entrada, auxiliares, lista/casos/resultados/mensagens), barra de
ferramentas com navegação, Dividir, Localizar nó e vistas (sem tela: QT_QPA_PLATFORM=offscreen)."""
import os

import numpy as np
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
QtW = pytest.importorskip("PySide6.QtWidgets")


def _janela(tmp_path):
    from interface import app as mod_app
    QtW.QApplication.instance() or QtW.QApplication([])
    j = mod_app.Janela(fora_da_tela=True)
    j.novo_projeto(str(tmp_path / "p"))
    return j


def test_docas_e_barra(tmp_path):
    j = _janela(tmp_path)
    assert j.centralWidget() is j.vista
    assert {d.objectName() for d in j.findChildren(QtW.QDockWidget)} == {"doca_entrada", "doca_aux", "doca_baixo"}
    textos = [a.text() for a in j.findChildren(QtW.QToolBar)[0].actions()]
    for t in ("Continuar", "Dividir", "Localizar nó…", "Iso", "Frente", "Topo", "Lateral"):
        assert t in textos
    assert all(a.isEnabled() for a in j.ac_elem)               # habilitadas com projeto aberto
    assert [a.text() for a in j.menu_editar.actions()][:2] == ["◀ Anterior", "Próximo ▶"]
    for n in ("frente", "topo", "lateral", "iso"):
        j.vista.vista(n)
    assert np.allclose(j.vista.pl.camera.up, (0, 1, 0), atol=1e-6)


def test_lista_auxiliares_dividir_localizar(tmp_path):
    from interface.janela_layout import localizar
    j = _janela(tmp_path)
    ent, mod = j.entrada, j.mod
    ent.dx.setText("3000"); ent.dx.editingFinished.emit()
    ent.continuar()
    ent.dz.setText("2000"); ent.dz.editingFinished.emit()
    assert ent.lista.rowCount() == 2 and ent.lista.item(1, 1).text() == "20" and ent.lista.item(1, 5).text() == "2000.0"
    # auxiliares viram abas à direita, na ordem do CAESAR
    ent.ck["rest"].setChecked(True)
    ent.ck["curva"].setChecked(True)
    abas = [ent.abas_aux.tabText(k) for k in range(ent.abas_aux.count())]
    assert abas == ["Curva", "Restrições"]
    ent.ck["curva"].setChecked(False)
    assert [ent.abas_aux.tabText(k) for k in range(ent.abas_aux.count())] == ["Restrições"]
    assert "Rest" not in ent.lista.item(1, 10).text()     # tabela de restrições vazia: nada gravado
    # clicar na lista vai ao elemento
    ent.lista.setCurrentCell(0, 0)
    assert ent.i == 0 and ent.abas_aux.count() == 0
    # Dividir: 10→20 de 3000 vira 10→15 + 15→20 de 1500
    ent.dividir()
    assert [(e.de, e.para) for e in mod.elementos] == [(10, 15), (15, 20), (20, 30)]
    assert np.allclose(mod.elementos[0].d, [1500, 0, 0]) and np.allclose(mod.elementos[1].d, [1500, 0, 0])
    assert ent.lista.rowCount() == 3
    # Localizar nó
    assert localizar(j, 30) and ent.i == 2
    assert not localizar(j, 999)
    j._no_da_vista(15)                                          # clique no 3D leva o formulário ao elemento
    assert ent.i == 0


def test_dividir_recusa_curva(tmp_path):
    from piperan import projeto as PJ
    mod = PJ.novo("x")
    mod.elementos[0].d = np.array([1000.0, 0, 0])
    mod.elementos[0].rigido = 10.0
    with pytest.raises(ValueError):
        PJ.dividir(mod, 0)
