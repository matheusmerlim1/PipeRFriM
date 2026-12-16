"""Editor de casos de carga: nenhum cabeçalho de coluna cortado (15/dez: "Método (combinação)" aparecia "étodo (combinaçã")."""
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
QtW = pytest.importorskip("PySide6.QtWidgets")


def test_cabecalhos_do_editor_de_casos_cabem():
    from modelos_sinteticos import em_L
    from interface.casos_ui import EditorCasos
    app = QtW.QApplication.instance() or QtW.QApplication([])
    d = EditorCasos(em_L())
    d.show()
    app.processEvents()
    cab = d.t.horizontalHeader()
    fm = cab.fontMetrics()
    for k in range(d.t.columnCount()):
        texto = d.t.horizontalHeaderItem(k).text()
        assert cab.sectionSize(k) >= fm.horizontalAdvance(texto), (k, texto, cab.sectionSize(k))
    d.close()


def test_e_a_frio_vazio_aparece_preenchido_depois_de_verificar():
    """15/dez: projeto novo salvo com E = 0; preparar() usa o E do material, mas o campo "E a frio" seguia em 0"""
    from modelos_sinteticos import em_L
    from interface.entrada import Entrada
    from piperan import projeto as PJ
    QtW.QApplication.instance() or QtW.QApplication([])
    m = em_L()
    for e in m.elementos:
        e.E = 0.0
    ent = Entrada()
    ent.carregar(m, 2)
    assert ent.E.text() in ("0", "0.0", "")
    assert PJ.preparar(m) == []
    ent.reexibir()
    assert float(ent.E.text()) == pytest.approx(m.elementos[2].E, rel=1e-3) and m.elementos[2].E > 1e5


@pytest.mark.parametrize("largura,altura", [(420, 500), (900, 520), (300, 300)])
def test_barra_de_cores_alinhada_e_desenho_fora_dela(largura, altura):
    """15/dez: título "% do admissível" cortado, desenho e rótulo "pior" por cima da barra de cores"""
    pv = pytest.importorskip("pyvista")
    from modelos_sinteticos import em_L
    from piperan import casos as C, projeto as PJ
    from piperan.casos_padrao import casos_padrao
    from interface.vista3d import BARRA_TENSOES as B, Vista3D
    QtW.QApplication.instance() or QtW.QApplication([])
    assert B["position_x"] + B["width"] <= 0.95 and B["position_y"] + B["height"] <= 0.9
    assert len(B["title"]) <= 6                                  # título centrado na barra estreita: curto
    m = em_L(); PJ.preparar(m); m.casos = casos_padrao(m); out = C.rodar(m)
    v = Vista3D(fora_da_tela=True)
    v.pl = pv.Plotter(off_screen=True, window_size=(largura, altura)); v.fundo("branco")
    v.mostrar_modelo(m); v.mostrar_resultado(out[max(out)]); v.cb_modo.setCurrentIndex(2); v.isometrica()
    v.pl.render()
    ren = v.pl.renderer
    xs = []
    for p in v.malha.pos.values():
        ren.SetWorldPoint(*p, 1.0); ren.WorldToDisplay(); xs.append(ren.GetDisplayPoint()[0])
    assert 0 <= min(xs) and max(xs) < B["position_x"] * largura, (min(xs), max(xs))
    txt = v.pl.actors["pior"]
    assert txt.GetText(2).startswith("pior:")                    # canto superior esquerdo (2): não corta
    v.pl.close()


def test_cabecalhos_dos_quadros_de_forcas_e_deslocamentos_cabem():
    """15/dez: na doca estreita "MX (N·m)" aparecia "ʌX (N·m" (seções esticadas abaixo da largura do texto)"""
    from interface.entrada_aux import QuadroDeslocamentos, QuadroForcas
    QtW.QApplication.instance() or QtW.QApplication([])
    for q in (QuadroForcas(), QuadroDeslocamentos()):
        q.resize(285, 400); q.show(); QtW.QApplication.processEvents()
        cab = q.t.horizontalHeader()
        for k in range(q.t.columnCount()):
            texto = q.t.horizontalHeaderItem(k).text()
            assert cab.sectionSize(k) >= cab.fontMetrics().horizontalAdvance(texto) + 6, (texto, cab.sectionSize(k))
        q.close()
