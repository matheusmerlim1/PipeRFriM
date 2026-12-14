"""Quadros auxiliares do Piping Input (as caixas de marcar do CAESAR II): curva, rígido, restrições, SIF/tês, forças,
deslocamentos, cargas uniformes e admissíveis. Cada quadro lê do elemento/modelo (carregar) e grava de volta (gravar).

Unidades na tela: mm, N, N·m, °, kPa, MPa; o Modelo guarda mm, N, N·mm, rad, MPa.
"""
from __future__ import annotations

import numpy as np
from PySide6.QtCore import Signal
from PySide6.QtWidgets import (QCheckBox, QComboBox, QFormLayout, QGroupBox, QHBoxLayout, QHeaderView, QLabel,
                               QLineEdit, QSpinBox, QTableWidget, QTableWidgetItem, QVBoxLayout)

from piperan.modelo import Admissivel, Curva, Intersecao, Restricao

TIPOS_RESTRICAO = ["ANC", "+Y", "-Y", "Y", "X", "+X", "-X", "Z", "+Z", "-Z", "GUI", "LIM", "RX", "RY", "RZ"]
TIPOS_TE = [(3, "Tê forjado (B16.9)"), (1, "Reforçado (com pad)"), (2, "Sem reforço"), (4, "Sweepolet"),
            (5, "Weldolet"), (6, "Extrudado")]
GL = ["X", "Y", "Z", "RX", "RY", "RZ"]


def num(txt):
    t = (txt or "").strip().replace(",", ".")
    if not t:
        return None
    try:
        return float(t)
    except ValueError:
        return None


def fmt(v, casas=4):
    if v is None:
        return ""
    return f"{v:.{casas}f}".rstrip("0").rstrip(".") if isinstance(v, float) else str(v)


class Quadro(QGroupBox):
    """base: emite mudou quando o usuário edita"""
    mudou = Signal()

    def __init__(self, titulo):
        super().__init__(titulo)
        self.carregando = False

    def _avisar(self, *_):
        if not self.carregando:
            self.mudou.emit()

    def _linha(self, largura=90):
        w = QLineEdit()
        w.setMaximumWidth(largura)
        w.editingFinished.connect(self._avisar)
        return w

    def _tabela(self, linhas, colunas, rotulos_linha=None):
        t = QTableWidget(linhas, len(colunas))
        t.setHorizontalHeaderLabels(colunas)
        if rotulos_linha:
            t.setVerticalHeaderLabels(rotulos_linha)
        t.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        t.setMinimumHeight(min(60 + 26 * linhas, 290))
        t.itemChanged.connect(self._avisar)
        return t

    @staticmethod
    def _cel(t, i, j):
        it = t.item(i, j)
        return num(it.text()) if it else None

    @staticmethod
    def _por(t, i, j, v):
        t.setItem(i, j, QTableWidgetItem(fmt(v)))


class QuadroCurva(Quadro):
    def __init__(self):
        super().__init__("Curva (no nó PARA)")
        f = QFormLayout(self)
        self.cb_raio = QComboBox()
        self.cb_raio.addItems(["Longo (1,5 × NPS)", "Curto (1,0 × NPS)", "Informado"])
        self.cb_raio.currentIndexChanged.connect(self._avisar)
        self.raio = self._linha()
        self.no_m, self.no_0 = self._linha(), self._linha()
        self.k = self._linha()
        self.t_con = self._linha()
        f.addRow("Raio", self.cb_raio)
        f.addRow("Raio informado (mm)", self.raio)
        f.addRow("Nó no meio (M)", self.no_m)
        f.addRow("Nó no início (0°)", self.no_0)
        f.addRow("Fator k (vazio = calcular)", self.k)
        f.addRow("Espessura da conexão (mm)", self.t_con)

    def carregar(self, e, nps_pol):
        c = e.curva
        self.carregando = True
        r_longo = 1.5 * nps_pol * 25.4 if nps_pol else None
        if c is None:
            self.cb_raio.setCurrentIndex(0); self.raio.clear()
            self.no_m.setText(str(e.para - 1)); self.no_0.setText(str(e.para - 2))
            self.k.clear(); self.t_con.clear()
        else:
            if r_longo and abs(c.raio - r_longo) < 0.5:
                self.cb_raio.setCurrentIndex(0)
            elif r_longo and abs(c.raio - r_longo / 1.5) < 0.5:
                self.cb_raio.setCurrentIndex(1)
            else:
                self.cb_raio.setCurrentIndex(2)
            self.raio.setText(fmt(c.raio))
            nos = dict((a, n) for n, a in c.nos)
            self.no_m.setText(str(nos.get("M", "")))
            self.no_0.setText(str(nos.get(0, nos.get(0.0, ""))))
            self.k.setText(fmt(c.k_fator)); self.t_con.setText(fmt(c.t_conexao))
        self.carregando = False

    def gravar(self, e, nps_pol):
        i = self.cb_raio.currentIndex()
        base = nps_pol * 25.4 if nps_pol else e.od
        raio = 1.5 * base if i == 0 else (base if i == 1 else (num(self.raio.text()) or 1.5 * base))
        nos = []
        for txt, ang in ((self.no_0.text(), 0), (self.no_m.text(), "M")):
            n = num(txt)
            if n:
                nos.append((int(n), ang))
        e.curva = Curva(raio, nos=nos, k_fator=num(self.k.text()), t_conexao=num(self.t_con.text()))


class QuadroRigido(Quadro):
    def __init__(self):
        super().__init__("Rígido (válvula, flange…)")
        f = QFormLayout(self)
        self.peso = self._linha()
        f.addRow("Peso (N)", self.peso)

    def carregar(self, e):
        self.carregando = True
        self.peso.setText(fmt(e.rigido or 0.0))
        self.carregando = False

    def gravar(self, e):
        e.rigido = num(self.peso.text()) or 0.0


class QuadroRestricoes(Quadro):
    COLS = ["Nó", "Tipo", "Rigidez (N/mm; vazio = rígida)", "Folga (mm)", "μ", "Tag"]

    def __init__(self):
        super().__init__("Restrições")
        v = QVBoxLayout(self)
        self.t = self._tabela(4, self.COLS)
        for i in range(4):
            cb = QComboBox(); cb.addItems([""] + TIPOS_RESTRICAO)
            cb.currentIndexChanged.connect(self._avisar)
            self.t.setCellWidget(i, 1, cb)
        v.addWidget(self.t)
        v.addWidget(QLabel("GUI = guia (⟂ ao tubo, horizontal); LIM = batente axial; +Y = apoio por baixo."))

    def carregar(self, rs, no_padrao):
        self.carregando = True
        for i in range(4):
            r = rs[i] if i < len(rs) else None
            self._por(self.t, i, 0, r.no if r else None)
            self.t.cellWidget(i, 1).setCurrentText(r.tipo if r else "")
            self._por(self.t, i, 2, r.rigidez if r and r.rigidez else None)
            self._por(self.t, i, 3, r.folga if r and r.folga else None)
            self._por(self.t, i, 4, r.atrito if r and r.atrito else None)
            self.t.setItem(i, 5, QTableWidgetItem(r.tag if r else ""))
        self.no_padrao = no_padrao
        self.carregando = False

    def gravar(self) -> list:
        out = []
        for i in range(4):
            tipo = self.t.cellWidget(i, 1).currentText()
            if not tipo:
                continue
            no = self._cel(self.t, i, 0) or self.no_padrao
            tag = self.t.item(i, 5).text() if self.t.item(i, 5) else ""
            out.append(Restricao(int(no), tipo, rigidez=self._cel(self.t, i, 2), folga=self._cel(self.t, i, 3) or 0.0,
                                 atrito=self._cel(self.t, i, 4) or 0.0, tag=tag))
        return out


class _QuadroVetores(Quadro):
    """nó + tabela de 9 vetores (F1..F9 / D1..D9) × 6 graus de liberdade"""

    def __init__(self, titulo, letra, colunas):
        super().__init__(titulo)
        v = QVBoxLayout(self)
        h = QHBoxLayout()
        h.addWidget(QLabel("Nó"))
        self.no = QSpinBox(); self.no.setRange(0, 999999)
        self.no.valueChanged.connect(self._avisar)
        h.addWidget(self.no); h.addStretch(1)
        v.addLayout(h)
        self.t = self._tabela(9, colunas, [f"{letra}{i}" for i in range(1, 10)])
        v.addWidget(self.t)


class QuadroForcas(_QuadroVetores):
    def __init__(self):
        super().__init__("Forças e momentos", "F", ["FX (N)", "FY (N)", "FZ (N)", "MX (N·m)", "MY (N·m)", "MZ (N·m)"])

    def carregar(self, mod, no):
        self.carregando = True
        self.no.setValue(no)
        vs = mod.forcas.get(no, [None] * 9)
        for i in range(9):
            v = vs[i] if i < len(vs) else None
            for j in range(6):
                self._por(self.t, i, j, None if v is None or not v[j] else float(v[j] / (1000.0 if j >= 3 else 1.0)))
        self.carregando = False

    def gravar(self, mod, no_antigo):
        mod.forcas.pop(no_antigo, None)
        vs = []
        for i in range(9):
            v = [self._cel(self.t, i, j) for j in range(6)]
            vs.append(None if all(x is None for x in v) else
                      np.array([(x or 0.0) * (1000.0 if j >= 3 else 1.0) for j, x in enumerate(v)]))
        if any(v is not None for v in vs):
            mod.forcas[self.no.value()] = vs


class QuadroDeslocamentos(_QuadroVetores):
    def __init__(self):
        super().__init__("Deslocamentos impostos (vazio = livre; informado em algum vetor = preso nos outros casos)",
                         "D", ["DX (mm)", "DY (mm)", "DZ (mm)", "RX (°)", "RY (°)", "RZ (°)"])

    def carregar(self, mod, no):
        self.carregando = True
        self.no.setValue(no)
        por_gl = {r.tipo: r.desloc for r in mod.restricoes if r.no == no and r.desloc is not None}
        for i in range(9):
            for j, g in enumerate(GL):
                dl = por_gl.get(g)
                v = dl[i] if dl and i < len(dl) else None
                self._por(self.t, i, j, None if v is None else (float(np.degrees(v)) if j >= 3 else float(v)))
        self.carregando = False

    def gravar(self, mod, no_antigo):
        mod.restricoes = [r for r in mod.restricoes if not (r.no == no_antigo and r.desloc is not None)]
        for j, g in enumerate(GL):
            col = [self._cel(self.t, i, j) for i in range(9)]
            if all(v is None for v in col):
                continue
            dl = [None if v is None else (float(np.radians(v)) if j >= 3 else v) for v in col]
            mod.restricoes.append(Restricao(self.no.value(), g, desloc=dl, tag="D"))


class QuadroUniformes(Quadro):
    def __init__(self):
        super().__init__("Cargas uniformes (este elemento e os seguintes, como no CAESAR)")
        v = QVBoxLayout(self)
        self.t = self._tabela(9, ["UX", "UY", "UZ", "em g?"], [f"U{i}" for i in range(1, 10)])
        for i in range(9):
            ck = QCheckBox(); ck.stateChanged.connect(self._avisar)
            self.t.setCellWidget(i, 3, ck)
        v.addWidget(self.t)
        v.addWidget(QLabel("em g: múltiplo do peso (aceleração sísmica/movimento); senão N/mm."))

    def carregar(self, e):
        self.carregando = True
        for i in range(9):
            u = e.uniforme[i] if i < len(e.uniforme) else None
            for j in range(3):
                self._por(self.t, i, j, None if u is None else float(u[0][j]))
            self.t.cellWidget(i, 3).setChecked(bool(u and u[1]))
        self.carregando = False

    def gravar(self) -> list:
        out = []
        for i in range(9):
            v = [self._cel(self.t, i, j) for j in range(3)]
            out.append(None if all(x is None for x in v) else
                       (np.array([x or 0.0 for x in v]), self.t.cellWidget(i, 3).isChecked()))
        return out


class QuadroSIF(Quadro):
    def __init__(self):
        super().__init__("SIF e tês")
        f = QFormLayout(self)
        self.no = QSpinBox(); self.no.setRange(0, 999999); self.no.valueChanged.connect(self._avisar)
        self.tipo = QComboBox()
        for k, n in TIPOS_TE:
            self.tipo.addItem(n, k)
        self.tipo.currentIndexChanged.connect(self._avisar)
        self.pad, self.i_in, self.i_out = self._linha(), self._linha(), self._linha()
        f.addRow("Nó", self.no); f.addRow("Tipo", self.tipo); f.addRow("Espessura do pad (mm)", self.pad)
        f.addRow("SIF no plano (vazio = calcular)", self.i_in); f.addRow("SIF fora do plano (vazio = calcular)", self.i_out)

    def carregar(self, mod, no):
        self.carregando = True
        t = next((x for x in mod.intersecoes if x.no == no), None)
        self.no.setValue(t.no if t else no)
        i = self.tipo.findData(t.tipo) if t else 0
        self.tipo.setCurrentIndex(max(i, 0))
        self.pad.setText(fmt(t.t_pad if t and t.t_pad else None))
        self.i_in.setText(fmt(t.sif_in if t else None)); self.i_out.setText(fmt(t.sif_out if t else None))
        self.carregando = False

    def gravar(self, mod, no_antigo):
        mod.intersecoes = [x for x in mod.intersecoes if x.no != no_antigo]
        mod.intersecoes.append(Intersecao(self.no.value(), self.tipo.currentData(), num(self.i_in.text()),
                                          num(self.i_out.text()), num(self.pad.text()) or 0.0))


class QuadroAdmissiveis(Quadro):
    def __init__(self):
        super().__init__("Admissíveis B31.3 (vazio = do banco de materiais)")
        f = QFormLayout(self)
        self.sc = self._linha()
        f.addRow("Sc (MPa)", self.sc)
        self.sh = []
        for i in range(9):
            w = self._linha(); self.sh.append(w)
            f.addRow(f"Sh{i + 1} (MPa)", w)
        self.f = self._linha()
        f.addRow("f (fadiga, vazio = 1,0)", self.f)

    def carregar(self, mod, e):
        self.carregando = True
        por_t = mod.admissiveis.get(e.aloc_ptr, {})          # {nº da temperatura: Admissivel com Sh[0] = Sh dela}
        a = next(iter(por_t.values()), None)
        self.sc.setText(fmt(a.Sc if a else None))
        for i, w in enumerate(self.sh):
            x = por_t.get(i + 1)
            w.setText(fmt(x.Sh[0] if x and x.Sh else None))
        self.f.setText(fmt(a.f if a else None))
        self.carregando = False

    def gravar(self, mod, e):
        sh = [num(w.text()) for w in self.sh]
        if num(self.sc.text()) is None and all(v is None for v in sh):
            return
        if not e.aloc_ptr:
            e.aloc_ptr = max(mod.admissiveis, default=0) + 1
        sc, f = num(self.sc.text()), num(self.f.text())
        mod.admissiveis[e.aloc_ptr] = {i + 1: Admissivel(sc, [v] + [None] * 8, f) for i, v in enumerate(sh) if v is not None}
