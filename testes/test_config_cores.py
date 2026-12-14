"""Cor própria de cada pedaço do programa (Configurações › Cores por parte): painel auxiliar, entrada, fundo do 3D,
barra de estado; 'Padrão' volta ao tema; gravado em cor/<chave> (QSettings temporário — nunca o do usuário)."""
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
QtW = pytest.importorskip("PySide6.QtWidgets")


def _janela(tmp_path):
    from PySide6.QtCore import QSettings
    from interface import app as mod_app
    QtW.QApplication.instance() or QtW.QApplication([])
    j = mod_app.Janela(fora_da_tela=True)
    j.cfg = QSettings(str(tmp_path / "cfg.ini"), QSettings.IniFormat)    # nada vai para o registro do usuário
    j.novo_projeto(str(tmp_path / "p"))
    return j


def _janela_cor(w):
    from PySide6.QtGui import QPalette
    return w.palette().color(QPalette.Window).name()


def test_cor_por_parte_aplica_grava_e_volta(tmp_path):
    from PySide6.QtGui import QPalette
    from interface import config_cores as CC
    from interface.config_ui import aplicar
    j = _janela(tmp_path)
    aplicar(j, "branco")
    aux, ent = j.entrada.abas_aux, j.doca_entrada.widget()
    cor_tema, cor_ent = _janela_cor(aux), _janela_cor(ent)
    fundo_tema = tuple(j.vista.pl.background_color.float_rgb)

    CC.gravar(j, {"auxiliar": "#204060", "entrada": "#ffe0a0", "fundo_3d": "#336699"})
    aplicar(j)
    assert _janela_cor(aux) == "#204060" and aux.autoFillBackground()
    assert aux.palette().color(QPalette.WindowText).name() == "#ffffff"           # cor escura → texto branco
    assert _janela_cor(ent) == "#ffe0a0"
    assert ent.palette().color(QPalette.WindowText).name() == "#000000"
    assert tuple(j.vista.pl.background_color.float_rgb) != fundo_tema
    assert j.vista.pl.background_color.hex_rgb.lower() == "#336699"
    assert "#7cb342" in j.statusBar().styleSheet()                               # barra de estado segue verde
    assert j.cfg.value("cor/auxiliar") == "#204060" and j.cfg.value("cor/estado") is None
    assert CC.lidas(j)["fundo_3d"] == "#336699"

    CC.gravar(j, {"entrada": "#ffe0a0", "estado": "#000080"})                    # 'Padrão' no auxiliar e no 3D
    aplicar(j)
    assert _janela_cor(aux) == "#ffe0a0"                                          # volta a herdar (da entrada)
    assert "#000080" in j.statusBar().styleSheet()
    assert tuple(j.vista.pl.background_color.float_rgb) == fundo_tema
    CC.gravar(j, {})
    aplicar(j)
    assert _janela_cor(aux) == cor_tema and _janela_cor(ent) == cor_ent
    assert not ent.autoFillBackground()                                         # como era antes da cor
    assert all(v == "" for v in CC.lidas(j).values())
    assert "#7cb342" in j.statusBar().styleSheet()


def test_dialogo_previa_e_cancelar(tmp_path):
    from interface.config_ui import Configuracoes, aplicar
    j = _janela(tmp_path)
    aplicar(j, "branco")
    aux = j.entrada.abas_aux
    antes = _janela_cor(aux)
    d = Configuracoes(j)
    d.gr_cores.definir("auxiliar", "#aa3300")                                    # prévia ao vivo
    assert _janela_cor(aux) == "#aa3300" and d.gr_cores.botoes["auxiliar"].text() == "#aa3300"
    d.reject()                                                                    # cancelar desfaz
    assert _janela_cor(aux) == antes and j.cfg.value("cor/auxiliar") is None
    d = Configuracoes(j)
    d.gr_cores.definir("menus", "#303030")
    d.accept()                                                                    # OK grava
    assert j.cfg.value("cor/menus") == "#303030"
    assert _janela_cor(j.menuBar()) == "#303030"
    assert all(_janela_cor(b) == "#303030" for b in j.findChildren(QtW.QToolBar))


def test_painel_auxiliar_segue_o_tema_com_windows_escuro(tmp_path, monkeypatch):
    """regressão (14/dez): com o Windows no modo escuro, as abas auxiliares (que têm folha de estilo) ficavam pretas
    no tema branco — a folha de estilo congelava a paleta da criação"""
    from PySide6.QtCore import QSettings
    from PySide6.QtGui import QPalette
    from interface import config_ui
    from interface.app import Janela
    app = QtW.QApplication.instance() or QtW.QApplication([])
    app.setPalette(config_ui.paleta("preto"))                     # como o Windows escuro antes do tema
    j = Janela(fora_da_tela=True)
    j.cfg = QSettings(str(tmp_path / "cfg.ini"), QSettings.IniFormat)
    j.novo_projeto(str(tmp_path / "p"))
    for tema in ("branco", "preto", "cinza", "branco"):
        config_ui.aplicar(j, tema)
        janela = j.entrada.palette().color(QPalette.Window).name()
        for w in [j.entrada.abas_aux, *(r.widget() for r in j.entrada._rolos.values())]:
            assert w.palette().color(QPalette.Window).name() == janela, (tema, w)
    j.sujo = False
    j.close()
