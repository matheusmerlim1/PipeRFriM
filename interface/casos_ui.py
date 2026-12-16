"""Editor de casos de carga, como a tela Static Analysis do CAESAR II: lista de casos (tipo, definição, multiplicador
de atrito), botão "Recomendados" (piperan.casos_padrao) e conferência da definição antes de aceitar."""
from __future__ import annotations

import re

from PySide6.QtWidgets import (QComboBox, QDialog, QDialogButtonBox, QHBoxLayout, QHeaderView, QLabel, QMessageBox,
                               QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout)

from piperan.casos_padrao import casos_padrao
from piperan.combinar import METODOS, termos
from piperan.modelo import Caso, parcelas

TIPOS = ["OPE", "SUS", "EXP", "OCC", "HYD", "Alt-SUS"]
CARGAS = re.compile(r"^(W|WNC|WW|HP|[TPUFD][1-9])$")


def conferir(casos) -> list:
    """lista de erros nas definições (vazia = ok)"""
    erros, nums = [], {c.numero for c in casos}
    for c in casos:
        dfn = c.definicao.replace(" ", "")
        tm = termos(dfn)
        if tm:
            for _, k in tm:
                if k not in nums or k >= c.numero:
                    erros.append(f"L{c.numero}: combina L{k}, que não existe antes dele")
            continue
        try:
            for _, p in parcelas(dfn):
                if not CARGAS.match(p):
                    erros.append(f"L{c.numero}: carga {p!r} desconhecida (use W, WW, T1, P1, HP, U1, F1, D1…)")
        except ValueError as e:
            erros.append(str(e))
    return erros


class EditorCasos(QDialog):
    def __init__(self, mod, pai=None):
        super().__init__(pai)
        self.setWindowTitle("Casos de carga")
        self.resize(640, 460)
        self.mod = mod
        self.t = QTableWidget(0, 4)
        self.t.setHorizontalHeaderLabels(["Tipo", "Definição (ex.: W+T1+P1, L1-L2, L6+L29)", "Mult. de atrito",
                                          "Método (combinação)"])
        cab = self.t.horizontalHeader()
        cab.setSectionResizeMode(1, QHeaderView.Stretch)
        for k in (0, 2, 3):                    # 15/dez: "Método (combinação)" saía cortado
            cab.setSectionResizeMode(k, QHeaderView.ResizeToContents)
        bts = QHBoxLayout()
        for txt, f in (("Recomendados", self.recomendados), ("+ Caso", self.mais), ("− Caso", self.menos)):
            b = QPushButton(txt); b.clicked.connect(f); bts.addWidget(b)
        bts.addStretch(1)
        ok = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        ok.accepted.connect(self.aceitar)
        ok.rejected.connect(self.reject)
        v = QVBoxLayout(self)
        v.addWidget(QLabel("Cargas: W peso, WW peso com água, Tn temperatura, Pn pressão, HP teste, Un uniforme, "
                           "Fn força, Dn deslocamento, H molas. Combinação: L1-L2, L6+L29 ou L1,L2,L3 (casos acima)\n"
                           "Método: ALG (EXP; recalcula tensões), ABS (SUS+OCC), SRSS, MAX, SCALAR… OCC ≤ 1,33 Sh."))
        v.addWidget(self.t, 1)
        v.addLayout(bts)
        v.addWidget(ok)
        self._encher(mod.casos or casos_padrao(mod))

    def _encher(self, casos):
        self.t.setRowCount(0)
        for c in casos:
            self._linha(c.tipo, c.definicao, c.atrito, getattr(c, "metodo", "ALG"))

    def _linha(self, tipo="OPE", dfn="", atrito=1.0, metodo="ALG"):
        r = self.t.rowCount()
        self.t.insertRow(r)
        cb = QComboBox(); cb.addItems(TIPOS); cb.setCurrentText(tipo if tipo in TIPOS else "OPE")
        self.t.setCellWidget(r, 0, cb)
        self.t.setItem(r, 1, QTableWidgetItem(re.sub(r"^L\d+\s*=\s*", "", dfn)))
        self.t.setItem(r, 2, QTableWidgetItem(f"{atrito:g}"))
        cm = QComboBox(); cm.addItems(METODOS); cm.setCurrentText(metodo if metodo in METODOS else "ALG")
        self.t.setCellWidget(r, 3, cm)
        self.t.setVerticalHeaderItem(r, QTableWidgetItem(f"L{r + 1}"))

    def recomendados(self):
        self._encher(casos_padrao(self.mod))

    def mais(self):
        self._linha()

    def menos(self):
        r = self.t.currentRow()
        self.t.removeRow(r if r >= 0 else self.t.rowCount() - 1)

    def casos(self) -> list:
        out = []
        for r in range(self.t.rowCount()):
            dfn = (self.t.item(r, 1).text() if self.t.item(r, 1) else "").strip().upper().replace("ALT-SUS", "")
            if not dfn:
                continue
            try:
                atrito = float((self.t.item(r, 2).text() if self.t.item(r, 2) else "1").replace(",", ".") or 1)
            except ValueError:
                atrito = 1.0
            n = len(out) + 1
            met = "ALG"
            if termos(dfn):
                dfn = f"L{n}={dfn}"
                met = self.t.cellWidget(r, 3).currentText()
            out.append(Caso(n, self.t.cellWidget(r, 0).currentText(), dfn, atrito, met))
        return out

    def aceitar(self):
        cs = self.casos()
        erros = conferir(cs)
        if erros:
            QMessageBox.warning(self, "Casos de carga", "\n".join(erros[:15]))
            return
        self.mod.casos = cs
        self.accept()
