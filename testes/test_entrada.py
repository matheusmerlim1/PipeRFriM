"""Projeto novo pela tela, como no Piping Input do CAESAR (sem tela: QT_QPA_PLATFORM=offscreen)."""
import os
import time

import numpy as np
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
QtW = pytest.importorskip("PySide6.QtWidgets")


def _app():
    return QtW.QApplication.instance() or QtW.QApplication([])


def _restricao(ent, linha, no, tipo):
    t = ent.q["rest"].t
    t.setItem(linha, 0, QtW.QTableWidgetItem(str(no)))
    t.cellWidget(linha, 1).setCurrentText(tipo)


def _digitar(campo, txt):
    campo.setText(txt)
    campo.editingFinished.emit()


def test_projeto_novo_pela_tela_salva_abre_e_roda(tmp_path, monkeypatch):
    from interface import app as mod_app
    erros = []
    monkeypatch.setattr(mod_app.QMessageBox, "critical", lambda *a, **k: erros.append(a[2]))
    monkeypatch.setattr(mod_app.QMessageBox, "warning", lambda *a, **k: erros.append(a[2]))
    app = _app()
    j = mod_app.Janela(fora_da_tela=True)
    j.novo_projeto(str(tmp_path / "linha1"))
    assert j.caminho.suffix == ".pfm" and j.caminho.exists() and len(j.mod.elementos) == 1
    ent = j.entrada
    # elemento 10 → 20: 6" STD, 3 m em X, 150 °C, 1000 kPa, ancorado no 10, curva no 20
    ent.cb_nps.setCurrentText("6")
    e = j.mod.elementos[0]
    assert np.isclose(e.od, 168.275, atol=1e-3) and np.isclose(e.t, 7.112, atol=1e-3)
    _digitar(ent.dx, "3000")
    _digitar(ent.T[0], "150")
    _digitar(ent.P[0], "1000")
    ent.ck["rest"].setChecked(True)
    _restricao(ent, 0, 10, "ANC")
    ent._gravar()
    ent.ck["curva"].setChecked(True)
    assert e.curva is not None and np.isclose(e.curva.raio, 1.5 * 6 * 25.4)
    assert np.isclose(e.L, 3000) and e.T[0] == 150 and np.isclose(e.P[0], 1.0)
    assert [(r.no, r.tipo) for r in j.mod.restricoes] == [(10, "ANC")]
    # Continuar: 20 → 30 herda seção/T/P, sobe 3 m (ΔY) e é ancorado no 30 com força no 30
    ent.continuar()
    assert len(j.mod.elementos) == 2 and ent.i == 1
    e2 = j.mod.elementos[1]
    assert (e2.de, e2.para) == (20, 30) and e2.od == e.od and e2.T[0] == 150 and e2.curva is None
    _digitar(ent.dy, "3000")
    ent.ck["rest"].setChecked(True)
    _restricao(ent, 0, 30, "ANC")
    ent._gravar()
    ent.ck["forcas"].setChecked(True)
    ent.q["forcas"].t.setItem(0, 3, QtW.QTableWidgetItem("2"))        # F1 MX = 2 N·m
    ent._gravar()
    assert np.isclose(j.mod.forcas[30][0][3], 2000.0)                     # guardado em N·mm
    assert {(r.no, r.tipo) for r in j.mod.restricoes} == {(10, "ANC"), (30, "ANC")}
    ent.ir(0)                                                            # voltar mostra o que foi digitado
    assert ent.dx.text() == "3000" and ent.ck["curva"].isChecked() and ent.cb_nps.currentText() == "6"
    assert j.sujo
    assert j.salvar() and not j.sujo
    # abrir de novo (outra janela) → mesmo modelo
    j2 = mod_app.Janela(str(j.caminho), fora_da_tela=True)
    assert [(x.de, x.para) for x in j2.mod.elementos] == [(10, 20), (20, 30)]
    assert j2.mod.elementos[0].curva is not None and 30 in j2.mod.forcas
    # rodar: casos recomendados + resultados
    j2.rodar()
    fim = time.time() + 300
    while not j2.resultados and not erros and time.time() < fim:
        app.processEvents()
        time.sleep(0.02)
    assert not erros, erros
    assert [c.definicao for c in j2.mod.casos][:2] == ["W+T1+P1+F1", "W+P1+F1"]
    assert j2.tab_r.rowCount() == 2 and j2.resultados
    j.close(); j2.close()


def test_rodar_com_modelo_incompleto_avisa_e_nao_trava(tmp_path):
    from interface import app as mod_app
    _app()
    j = mod_app.Janela(fora_da_tela=True)
    j.novo_projeto(str(tmp_path / "vazio"))
    j.rodar()                                                            # sem Ø, sem comprimento, sem restrição
    assert j._trab is None and not j.resultados
    texto = j.txt_log.toPlainText()
    assert "comprimento zero" in texto and "nenhuma restrição" in texto
    j.close()


def test_editor_de_casos_confere_definicoes():
    from interface.casos_ui import conferir
    from piperan.modelo import Caso
    assert conferir([Caso(1, "OPE", "W+T1+P1+F1"), Caso(2, "SUS", "W+P1"), Caso(3, "EXP", "L3=L1-L2")]) == []
    assert conferir([Caso(1, "OPE", "W+X9")])
    assert conferir([Caso(1, "EXP", "L1=L2-L3")])                        # combina casos que não existem antes


def test_redutor_junta_e_mola_pela_tela(tmp_path, monkeypatch):
    from interface import app as mod_app
    erros = []
    monkeypatch.setattr(mod_app.QMessageBox, "critical", lambda *a, **k: erros.append(a[2]))
    monkeypatch.setattr(mod_app.QMessageBox, "warning", lambda *a, **k: erros.append(a[2]))
    app = _app()
    j = mod_app.Janela(fora_da_tela=True)
    j.novo_projeto(str(tmp_path / "riser"))
    ent = j.entrada
    ent.cb_nps.setCurrentText("6")                                       # 10 → 20: riser de 3 m a 200 °C
    _digitar(ent.dy, "3000")
    _digitar(ent.T[0], "200")
    ent.ck["rest"].setChecked(True)
    _restricao(ent, 0, 10, "ANC")
    ent._gravar()
    ent.continuar()                                                      # 20 → 30: 4 m em X, mola no 30
    _digitar(ent.dx, "4000")
    ent.ck["mola"].setChecked(True)
    assert [(r.no, r.tipo, r.mola) for r in j.mod.restricoes if r.tipo == "MOLA"] == [(30, "MOLA", "projetar")]
    ent.continuar()                                                      # 30 → 40: redutor 6" → 4"
    _digitar(ent.dx, "300")
    ent.ck["redutor"].setChecked(True)
    ent.extras["redutor"].cb_nps.setCurrentText("4")
    assert j.mod.elementos[2].redutor["od2"] == pytest.approx(114.3, abs=1e-3)
    ent.continuar()                                                      # 40 → 50: herda o 4", ancorado no 50
    e4 = j.mod.elementos[3]
    assert e4.od == pytest.approx(114.3, abs=1e-3) and e4.redutor is None
    _digitar(ent.dx, "4000")
    ent.ck["rest"].setChecked(True)
    _restricao(ent, 0, 50, "ANC")
    ent._gravar()
    j.rodar()
    fim = time.time() + 300
    while not j.resultados and not erros and time.time() < fim:
        app.processEvents()
        time.sleep(0.02)
    assert not erros, erros
    assert "Suportes de mola" in j.txt_log.toPlainText()
    mola = next(r for r in j.mod.restricoes if r.tipo == "MOLA")
    assert mola.rigidez > 0 and mola.carga_fria > 0                      # projetada ao rodar
    assert any("+H" in c.definicao for c in j.mod.casos)
    # junta: N·m/° na tela → N·mm/rad no modelo
    ent.ir(3)
    ent.ck["junta"].setChecked(True)
    q = ent.extras["junta"]
    q.w["ka"].setText("150"); q.w["kb"].setText("10")
    ent._gravar()
    assert e4.junta["ka"] == 150.0 and e4.junta["kb"] == pytest.approx(10 * 1000 * 180 / np.pi)
    ent.ck["junta"].setChecked(False)
    assert e4.junta is None
    j.close()
