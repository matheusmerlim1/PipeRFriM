"""Interface: abrir um PCF sintético, rodar os casos padrão e conferir as tabelas (sem tela: QT_QPA_PLATFORM=offscreen)."""
import os
import time

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
QtW = pytest.importorskip("PySide6.QtWidgets")

CAB = "ISOGEN-FILES ISOGEN.FLS\nUNITS-BORE MM\nUNITS-CO-ORDS MM\nUNITS-WEIGHT KGS\nPIPELINE-REFERENCE T1\n"


def _pcf(tmp_path):
    def pt(x, y, z):
        return f"{x:.1f} {y:.1f} {z:.1f} 152.4"
    corpo = (f"PIPE\n    END-POINT {pt(0, 0, 0)}\n    END-POINT {pt(6000, 0, 0)}\n"
             "    COMPONENT-ATTRIBUTE1 1000 KPA\n    COMPONENT-ATTRIBUTE2 120 C\n"
             "    COMPONENT-ATTRIBUTE3 A106 B\n"
             f"PIPE\n    END-POINT {pt(6000, 0, 0)}\n    END-POINT {pt(6000, 0, 4000)}\n"
             "    COMPONENT-ATTRIBUTE1 1000 KPA\n    COMPONENT-ATTRIBUTE2 120 C\n"
             "    COMPONENT-ATTRIBUTE3 A106 B\n"
             f"SUPPORT\n    CO-ORDS {pt(0, 0, 0)}\n    SKEY ANCH\n"
             f"SUPPORT\n    CO-ORDS {pt(6000, 0, 4000)}\n    SKEY ANCH\n")
    p = tmp_path / "l.pcf"
    p.write_text(CAB + corpo, encoding="latin1")
    return p


def test_abrir_rodar_e_tabelas(tmp_path, monkeypatch):
    from interface import app as mod_app
    from interface.app import Janela
    erros = []                                             # caixa modal travaria o teste para sempre
    monkeypatch.setattr(mod_app.QMessageBox, "critical", lambda *a, **k: erros.append(a[2]))
    app = QtW.QApplication.instance() or QtW.QApplication([])
    j = Janela(str(_pcf(tmp_path)), fora_da_tela=True)
    assert j.mod is not None and j.tab_casos.rowCount() == len(j.mod.casos) >= 3
    assert "tubo" in j.vista.pl.actors                     # 3D desenhado ao abrir
    j.rodar()
    fim = time.time() + 600
    while not j.resultados and not erros and time.time() < fim:
        app.processEvents()
        time.sleep(0.02)
    assert not erros, erros
    assert j.resultados, "análise não terminou"
    assert j.tab_u.rowCount() > 0 and j.tab_r.rowCount() == 2
    assert any(j.tab_casos.item(r, 3) and j.tab_casos.item(r, 3).text() for r in range(j.tab_casos.rowCount()))
    sus = next(c.numero for c in j.mod.casos if c.tipo == "SUS")
    j.cb_caso.setCurrentIndex(j.cb_caso.findData(sus))
    for modo in (1, 2):                                    # deformada e mapa de tensões
        j.vista.cb_modo.setCurrentIndex(modo)
        assert "tubo" in j.vista.pl.actors
    assert any(k.startswith("pior") for k in j.vista.pl.actors)   # rótulo do pior ponto ("pior-labels")
    j._no_da_vista(20)                                     # clique no 3D seleciona o nó na tabela
    assert j.tab_u.item(j.tab_u.currentRow(), 0).text() == "20"
    j.close()


def test_arquivo_invalido_nao_derruba(tmp_path, monkeypatch):
    from interface import app as mod_app
    msgs = []
    monkeypatch.setattr(mod_app.QMessageBox, "critical", lambda *a, **k: msgs.append(a[2]))
    app = QtW.QApplication.instance() or QtW.QApplication([])
    p = tmp_path / "x.dat"
    p.write_text("lixo")
    j = mod_app.Janela(str(p), fora_da_tela=True)
    assert j.mod is None and msgs and "formato" in msgs[0]
    j.close()
