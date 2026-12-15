"""Botão Melhorias (barra Análise): depois de rodar, lista o que mudar no modelo para o resultado ficar melhor —
cada sugestão TESTADA numa cópia (antes → depois). Duplo clique mostra o nó; "Aplicar" muda o modelo de verdade."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QAbstractItemView, QDialog, QDialogButtonBox, QHeaderView, QLabel, QPushButton,
                               QTableWidget, QTableWidgetItem, QVBoxLayout)

from piperan import melhorias as M

COLS = ["Sugestão", "Resultado (pior % do admissível)", "Por quê"]


class DialogoMelhorias(QDialog):
    def __init__(self, j, sugestoes):
        super().__init__(j)
        self.j, self.sug = j, sugestoes
        self.setWindowTitle("Melhorias do modelo")
        self.resize(1100, 420)
        v = QVBoxLayout(self)
        topo = QLabel("Cada sugestão foi aplicada numa CÓPIA do modelo e rodada de novo; o resultado mostra o pior "
                      "ponto antes → depois. O modelo só muda se você clicar em Aplicar. Duplo clique: mostra o nó.")
        topo.setWordWrap(True)
        v.addWidget(topo)
        self.tab = QTableWidget(len(sugestoes), len(COLS))
        self.tab.setHorizontalHeaderLabels(COLS)
        self.tab.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.tab.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.tab.setSelectionMode(QAbstractItemView.SingleSelection)
        self.tab.verticalHeader().setVisible(False)
        h = self.tab.horizontalHeader()
        h.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        h.setSectionResizeMode(1, QHeaderView.ResizeToContents)
        h.setSectionResizeMode(2, QHeaderView.Stretch)
        self.tab.setWordWrap(True)
        for i, s in enumerate(sugestoes):
            for k, txt in enumerate((s.titulo, s.resumo(), s.motivo)):
                it = QTableWidgetItem(txt)
                it.setToolTip(txt)
                self.tab.setItem(i, k, it)
        self.tab.resizeRowsToContents()
        self.tab.cellDoubleClicked.connect(lambda r, *_: self.mostrar(r))
        self.tab.currentCellChanged.connect(lambda *_: self._habilitar())
        v.addWidget(self.tab, 1)
        self.bt_aplicar = QPushButton("Aplicar no modelo")
        self.bt_aplicar.clicked.connect(lambda: self.aplicar(self.tab.currentRow()))
        bb = QDialogButtonBox(QDialogButtonBox.Close)
        bb.addButton(self.bt_aplicar, QDialogButtonBox.ActionRole)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)
        if sugestoes:
            self.tab.selectRow(0)
        self._habilitar()

    def _habilitar(self):
        r = self.tab.currentRow()
        self.bt_aplicar.setEnabled(0 <= r < len(self.sug) and self.sug[r].aplicar is not None)

    def mostrar(self, r):
        no = self.sug[r].no
        self.j.entrada.localizar(no)
        try:
            self.j.vista.escolher_no(no)
        except Exception:  # noqa: BLE001 — nó novo (ainda sem desenho): só a entrada
            pass

    def aplicar(self, r):
        if not 0 <= r < len(self.sug) or self.sug[r].aplicar is None:
            return False
        s = self.sug[r]
        self.j.entrada._gravar()
        s.aplicar(self.j.mod)
        self.j.entrada.carregar(self.j.mod, min(self.j.entrada.i, len(self.j.mod.elementos) - 1))
        self.j._mudou()
        msg = f"Aplicado: {s.titulo} ({s.resumo()}). Rode de novo (F5) para ver o resultado."
        self.j.log(msg)
        self.j.statusBar().showMessage(msg)
        self.tab.item(r, 0).setText("✔ " + s.titulo)
        s.aplicar = None                                 # não aplica duas vezes
        self._habilitar()
        return True


def abrir(j, testar=True):
    """calcula as sugestões (numa thread: cada uma roda o modelo de novo) e abre a lista"""
    if j.mod is None:
        return False
    if not j.resultados:
        msg = "Melhorias: rode a análise primeiro (F5) — as sugestões partem dos resultados."
        j.log(msg)
        j.statusBar().showMessage(msg)
        return False
    if j._trab is not None:
        return False
    from interface.app import _Trabalho
    mod, res = j.mod, dict(j.resultados)
    j.log("Melhorias: procurando e testando sugestões…")
    j.statusBar().showMessage("Melhorias: testando sugestões (cada uma roda o modelo numa cópia)…")
    j._trab = _Trabalho()
    j._trab.pronto.connect(lambda sug, erro: _pronto(j, sug, erro))
    j._trab.rodar(lambda: M.sugerir(mod, res, testar=testar))
    return True


def _pronto(j, sug, erro):
    j._trab = None
    if erro:
        j.log("Melhorias falhou:\n" + erro)
        return
    if not sug:
        msg = "Melhorias: nada a sugerir — nenhum ponto acima de 70 % do admissível e nenhum apoio levantando."
        j.log(msg)
        j.statusBar().showMessage(msg)
        return
    j.log("Melhorias:\n" + "\n".join(f"  {s.titulo} — {s.resumo()} — {s.motivo}" for s in sug))
    j.dlg_melhorias = DialogoMelhorias(j, sug)
    j.dlg_melhorias.setAttribute(Qt.WA_DeleteOnClose, False)
    if j.fora_da_tela:
        return
    j.dlg_melhorias.show()
