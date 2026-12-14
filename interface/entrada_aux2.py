"""Mais quadros auxiliares do Piping Input: redutor, junta de expansão e suportes de mola (hangers).

Interface comum (a Entrada chama sem saber qual é): tem(ent), carregar(ent), gravar(ent), limpar(ent) — ent = a
Entrada (ent.e = elemento atual, ent.mod = modelo). Unidades na tela: mm, N/mm, N·m/°, N, %.
"""
from __future__ import annotations

import numpy as np
from PySide6.QtWidgets import QComboBox, QFormLayout, QHBoxLayout, QLabel, QVBoxLayout

from interface.entrada_aux import Quadro, fmt, num
from piperan import tubos
from piperan.modelo import Restricao

NMGRAU = 1000.0 * 180.0 / np.pi          # N·m/° → N·mm/rad
TIPOS_MOLA = [("projetar", "Projetar (variável)"), ("variavel", "Variável informada"), ("constante", "Carga constante")]


class QuadroRedutor(Quadro):
    def __init__(self):
        super().__init__("Redutor (Ø/parede do elemento no DE → Ø2/parede 2 no PARA)")
        f = QFormLayout(self)
        h = QHBoxLayout()
        self.cb_nps = QComboBox(); self.cb_nps.addItem(""); self.cb_nps.addItems(tubos.nps_lista())
        self.cb_sch = QComboBox()
        self.cb_nps.currentTextChanged.connect(self._nps)
        self.cb_sch.currentTextChanged.connect(self._sch)
        h.addWidget(QLabel("NPS 2")); h.addWidget(self.cb_nps); h.addWidget(QLabel("Schedule 2")); h.addWidget(self.cb_sch)
        h.addStretch(1)
        f.addRow(h)
        self.od2, self.t2, self.alfa = self._linha(), self._linha(), self._linha()
        f.addRow("Ø2 externo (mm)", self.od2)
        f.addRow("Parede 2 (mm)", self.t2)
        f.addRow("Ângulo do cone α (°; vazio = da geometria)", self.alfa)

    def _nps(self, nps):
        self.cb_sch.blockSignals(True)
        self.cb_sch.clear(); self.cb_sch.addItem(""); self.cb_sch.addItems(tubos.schedules(nps) if nps else [])
        self.cb_sch.blockSignals(False)
        if nps and not self.carregando:
            self.od2.setText(fmt(tubos.od_mm(nps), 3))
            self.cb_sch.setCurrentText("STD" if "STD" in tubos.schedules(nps) else "40")

    def _sch(self, sch):
        nps = self.cb_nps.currentText()
        if nps and sch and not self.carregando:
            self.t2.setText(fmt(tubos.parede_mm(nps, sch), 3))
            self._avisar()

    def tem(self, ent):
        return ent.e.redutor is not None

    def carregar(self, ent):
        self.carregando = True
        r = ent.e.redutor or {}
        n, s = tubos.identificar(r.get("od2", 0.0), r.get("t2", 0.0))
        self.cb_nps.setCurrentText(n or ""); self._nps(n or ""); self.cb_sch.setCurrentText(s or "")
        self.od2.setText(fmt(r.get("od2"))); self.t2.setText(fmt(r.get("t2"))); self.alfa.setText(fmt(r.get("alfa")))
        self.carregando = False

    def gravar(self, ent):
        ent.e.redutor = {"od2": num(self.od2.text()) or 0.0, "t2": num(self.t2.text()) or 0.0, "alfa": num(self.alfa.text())}

    def limpar(self, ent):
        ent.e.redutor = None


class QuadroJunta(Quadro):
    CAMPOS = [("ka", "Rigidez axial (N/mm)", 1.0), ("kt", "Rigidez lateral (N/mm)", 1.0),
              ("kb", "Rigidez à flexão (N·m/°)", NMGRAU), ("kr", "Rigidez à torção (N·m/°)", NMGRAU),
              ("id_ef", "Diâmetro efetivo p/ empuxo (mm; vazio = sem empuxo)", 1.0)]

    def __init__(self):
        super().__init__("Junta de expansão (vazio = rígida naquele sentido)")
        f = QFormLayout(self)
        self.w = {}
        for k, rot, _ in self.CAMPOS:
            self.w[k] = self._linha(); f.addRow(rot, self.w[k])
        f.addRow(QLabel("ΔX/ΔY/ΔZ = 0 → junta de comprimento zero (eixo do tubo vizinho)."))

    def tem(self, ent):
        return ent.e.junta is not None

    def carregar(self, ent):
        self.carregando = True
        j = ent.e.junta or {}
        for k, _, u in self.CAMPOS:
            v = j.get(k)
            self.w[k].setText(fmt(v / u) if v else "")
        self.carregando = False

    def gravar(self, ent):
        ent.e.junta = {k: (num(self.w[k].text()) * u if num(self.w[k].text()) else None) for k, _, u in self.CAMPOS}

    def limpar(self, ent):
        ent.e.junta = None


class QuadroMolas(Quadro):
    COLS = ["Nó", "Tipo", "k (N/mm)", "Carga a frio (N)", "Variação máx. (%)"]

    def __init__(self):
        super().__init__("Suportes de mola (projetados ao rodar, como o CAESAR)")
        v = QVBoxLayout(self)
        self.t = self._tabela(2, self.COLS)
        for i in range(2):
            cb = QComboBox(); cb.addItem("", "")
            for k, n in TIPOS_MOLA:
                cb.addItem(n, k)
            cb.currentIndexChanged.connect(self._avisar)
            self.t.setCellWidget(i, 1, cb)
        v.addWidget(self.t)
        v.addWidget(QLabel("Projetar: peso restringido → curso no 1º OPE → k = variação × carga quente / curso; "
                           "carga a frio = quente + k·Δy. Os casos usam H (pré-carga das molas)."))

    @staticmethod
    def _minhas(ent):
        nos = ent._nos_do_elemento()
        return [r for r in ent.mod.restricoes if r.tipo == "MOLA" and r.no in nos]

    def tem(self, ent):
        return bool(self._minhas(ent))

    def carregar(self, ent):
        self.carregando = True
        rs = self._minhas(ent)
        for i in range(2):
            r = rs[i] if i < len(rs) else None
            self._por(self.t, i, 0, r.no if r else (ent.e.para if i == 0 else None))
            cb = self.t.cellWidget(i, 1)
            cb.setCurrentIndex(max(cb.findData(r.mola if r else ("projetar" if i == 0 else "")), 0))
            self._por(self.t, i, 2, r.rigidez if r and r.rigidez is not None else None)
            self._por(self.t, i, 3, r.carga_fria if r else None)
            self._por(self.t, i, 4, 100 * r.variacao if r else (25.0 if i == 0 else None))
        self.carregando = False

    def gravar(self, ent):
        velhos = {id(r) for r in self._minhas(ent)}
        novos = []
        for i in range(2):
            tipo = self.t.cellWidget(i, 1).currentData()
            if not tipo:
                continue
            no = int(self._cel(self.t, i, 0) or ent.e.para)
            var = (self._cel(self.t, i, 4) or 25.0) / 100.0
            novos.append(Restricao(no, "MOLA", rigidez=self._cel(self.t, i, 2), carga_fria=self._cel(self.t, i, 3),
                                   mola=tipo, variacao=var))
        ent.mod.restricoes = [r for r in ent.mod.restricoes if id(r) not in velhos] + novos

    def limpar(self, ent):
        velhos = {id(r) for r in self._minhas(ent)}
        ent.mod.restricoes = [r for r in ent.mod.restricoes if id(r) not in velhos]


def novos_quadros():
    return {"redutor": QuadroRedutor(), "junta": QuadroJunta(), "mola": QuadroMolas()}


ROTULOS = [("redutor", "Redutor"), ("junta", "Junta exp."), ("mola", "Molas")]
