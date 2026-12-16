"""Entrada de dados como o Piping Input do CAESAR II: um elemento por vez (DE → PARA, ΔX/ΔY/ΔZ), seção por NPS e
schedule (ASME B36.10M) ou Ø/parede, T1–T9, P1–P9 e HP, material (banco do CAESAR se instalado), densidades e as
caixas auxiliares (curva, rígido, restrições, SIF/tês, forças, deslocamentos, uniformes, admissíveis).

"Continuar" cria o próximo elemento herdando as propriedades (piperan.projeto.continuar). Toda edição grava no Modelo
na hora e emite `mudou` (a janela redesenha o 3D e descarta resultados velhos).
"""
from __future__ import annotations

import numpy as np
from PySide6.QtCore import Signal
from PySide6.QtWidgets import (QCheckBox, QComboBox, QFormLayout, QGridLayout, QGroupBox, QHBoxLayout, QHeaderView,
                               QLabel, QLineEdit, QScrollArea, QSpinBox, QTableWidget, QTabWidget, QToolButton,
                               QVBoxLayout, QWidget)

from interface import entrada_aux as X
from interface import entrada_aux2 as X2
from interface import entrada_aux3 as X3
from interface.entrada_aux import _form, fmt, num
from interface.entrada_nav import AUX, COLS_LISTA, KPA, NavegacaoMixin
from piperan import projeto as PJ
from piperan import tubos

KGM3 = 1e-9             # kg/m³ → kg/mm³
BLOCOS_CK = [("curva", "redutor", "rigido", "sif", "junta"), ("rest", "desloc", "mola"), ("forcas", "unif")]
ROT_CK = {"adm": "Tensões admissíveis", "sif": "SIFs e tês", "mola": "Suportes de mola", "junta": "Junta de expansão",
          "forcas": "Forças/momentos", "unif": "Cargas uniformes", "desloc": "Deslocamentos", "rest": "Restrições"}


def nps_pol(e) -> float | None:
    """diâmetro nominal (pol) para o raio da curva: NPS < 14 → o número do NPS; ≥ 14 → Ø externo"""
    n, _ = tubos.identificar(e.od, e.t)
    if n is None:
        return None
    v = sum(float(a) / float(b) if b else float(a) for a, _, b in (x.partition("/") for x in n.split()))
    return v if v < 14 else e.od / 25.4


class Entrada(NavegacaoMixin, QWidget):
    mudou = Signal()
    elementoEscolhido = Signal(int)          # nó PARA do elemento mostrado (a vista 3D destaca)

    def __init__(self, pai=None):
        super().__init__(pai)
        self.mod = None
        self.i = 0
        self._carregando = False
        self._montar()

    # ------------------------------------------------------------------ tela
    def _campo(self, largura=110):
        w = QLineEdit()
        w.setMinimumWidth(90)
        w.setMaximumWidth(largura)
        w.editingFinished.connect(self._gravar)
        return w

    def _montar(self):
        self.lista = QTableWidget(0, len(COLS_LISTA))       # vista "List" do CAESAR: um elemento por linha
        self.lista.setHorizontalHeaderLabels(COLS_LISTA)
        self.lista.setEditTriggers(QTableWidget.NoEditTriggers)
        self.lista.setSelectionBehavior(QTableWidget.SelectRows)
        self.lista.setSelectionMode(QTableWidget.SingleSelection)
        self.lista.verticalHeader().setVisible(False)
        self.lista.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        self.lista.currentCellChanged.connect(lambda r, *_: self._lista_escolheu(r))
        self.abas_aux = QTabWidget()                       # dados auxiliares: abas verticais, como no CAESAR
        self.abas_aux.setTabPosition(QTabWidget.West)
        self.lb_el = QLabel()

        g_no = QGroupBox("Elemento")
        f = QGridLayout(g_no)
        self.de, self.para = QSpinBox(), QSpinBox()
        for w in (self.de, self.para):
            w.setRange(1, 999999); w.editingFinished.connect(self._gravar)
        self.nome, self.linha = QLineEdit(), QLineEdit()
        for w in (self.nome, self.linha):
            w.editingFinished.connect(self._gravar)
        f.addWidget(QLabel("De:"), 0, 0); f.addWidget(self.de, 0, 1)
        f.addWidget(QLabel("Para:"), 1, 0); f.addWidget(self.para, 1, 1)

        g_d = QGroupBox("Deltas (mm)")
        h = _form(g_d)
        self.dx, self.dy, self.dz = self._campo(), self._campo(), self._campo()
        for n, w in (("DX:", self.dx), ("DY (↑):", self.dy), ("DZ:", self.dz)):
            h.addRow(n, w)
        self.lb_L = QLabel()
        h.addRow("", self.lb_L)

        g_s = QGroupBox("Seção")
        f = _form(g_s)
        self.cb_nps = QComboBox(); self.cb_nps.addItem(""); self.cb_nps.addItems(tubos.nps_lista())
        self.cb_nps.currentTextChanged.connect(self._nps)
        self.cb_sch = QComboBox(); self.cb_sch.currentTextChanged.connect(self._sch)
        self.od, self.t = self._campo(), self._campo()
        self.tol, self.corr, self.isol = self._campo(), self._campo(), self._campo()
        f.addRow("NPS:", self.cb_nps)
        f.addRow("Schedule:", self.cb_sch)
        f.addRow("Diâmetro (mm):", self.od)
        f.addRow("Parede (mm):", self.t)
        f.addRow("−Tol. fabr. (%):", self.tol)
        f.addRow("Corrosão (mm):", self.corr)
        f.addRow("Isolamento (mm):", self.isol)

        g_tp = QGroupBox("Temperaturas e pressões")
        gl = _form(g_tp)
        self.T = [self._campo(110) for _ in range(9)]
        self.P = [self._campo(110) for _ in range(9)]
        self._mais_tp = []                                 # T4–T9 / P4–P9: escondidos até clicar em »
        for nome, ws, un in (("Temp", self.T, "°C"), ("Pressão", self.P, "kPa")):
            for n, w in enumerate(ws):
                rot = QLabel(f"{nome} {n + 1} ({un}):")
                gl.addRow(rot, w)
                if n >= 3:
                    self._mais_tp += [rot, w]
        self.hp = self._campo(110)
        gl.addRow("Pressão hidro (kPa):", self.hp)
        self.bt_mais = QToolButton(text="»", checkable=True, toolTip="Mostrar T4–T9 e P4–P9")
        self.bt_mais.toggled.connect(lambda v: [w.setVisible(v) for w in self._mais_tp])
        gl.addRow(self.bt_mais)
        for w in self._mais_tp:
            w.hide()

        g_m = QGroupBox("Material e densidades")
        f = _form(g_m)
        self.cb_mat = QComboBox()
        for nome, n in PJ.materiais_disponiveis():
            self.cb_mat.addItem(f"{n} {nome}" if n else nome, (nome, n))
        self.cb_mat.currentIndexChanged.connect(self._material)
        self.E, self.nu = self._campo(), self._campo()
        self.rho_t, self.rho_f, self.rho_i = self._campo(), self._campo(), self._campo()
        self.ck = {}
        for chave, rot in AUX:
            c = QCheckBox(ROT_CK.get(chave, rot)); c.toggled.connect(lambda v, ch=chave: self._aux(ch, v))
            self.ck[chave] = c
        f.addRow("Material:", self.cb_mat)
        f.addRow("", self.ck["adm"])
        f.addRow("E a frio (MPa):", self.E)
        f.addRow("Poisson:", self.nu)
        f.addRow("Dens. tubo (kg/m³):", self.rho_t)
        f.addRow("Dens. fluido (kg/m³):", self.rho_f)
        f.addRow("Dens. isolam. (kg/m³):", self.rho_i)

        grupos_ck = []                                     # caixas de marcar em 3 blocos, como o CAESAR
        for bloco in BLOCOS_CK:
            g = QGroupBox(); gg = QGridLayout(g); gg.setVerticalSpacing(2)
            for k, ch in enumerate(bloco):
                gg.addWidget(self.ck[ch], k // 2, k % 2)
            grupos_ck.append(g)
        self.q = {"curva": X.QuadroCurva(), "rigido": X.QuadroRigido(), "rest": X3.QuadroRestricoes(),
                  "sif": X.QuadroSIF(), "forcas": X.QuadroForcas(), "desloc": X.QuadroDeslocamentos(),
                  "unif": X.QuadroUniformes(), "adm": X3.QuadroAdmissiveis()}
        self.extras = X2.novos_quadros()                   # redutor, junta, molas: tem/carregar/gravar/limpar
        self.q.update(self.extras)
        g_lin = QWidget(); fl = QFormLayout(g_lin); fl.setContentsMargins(4, 4, 4, 4)
        fl.addRow("Número da linha:", self.linha)
        fl.addRow("Nome do elemento:", self.nome)
        corpo = QWidget()
        hc = QHBoxLayout(corpo)
        colunas = [(g_no, g_d, g_s, g_tp), (*grupos_ck, g_m), (self.abas_aux, g_lin)]
        for k, ws in enumerate(colunas):
            v = QVBoxLayout(); v.setSpacing(4)
            for w in ws:
                v.addWidget(w, 1 if w is self.abas_aux else 0)
            if k < 2:
                v.addStretch(1)
            hc.addLayout(v, 2 if k == 2 else 0)
        self._rolos = {}                                   # cada auxiliar rola dentro da aba (painel estreito)
        for ch, q in self.q.items():
            q.mudou.connect(self._gravar)
            r = self._rolos[ch] = QScrollArea(); r.setWidgetResizable(True); r.setWidget(q)
            r.setFrameShape(QScrollArea.NoFrame)
        self._montar_abas({ch: ROT_CK.get(ch, rot) for ch, rot in AUX})
        rolar = QScrollArea(); rolar.setWidgetResizable(True); rolar.setWidget(corpo)
        tudo = QVBoxLayout(self); tudo.setContentsMargins(2, 2, 2, 2)
        tudo.addWidget(self.lb_el); tudo.addWidget(rolar, 1)
        self.setEnabled(False)

    # ------------------------------------------------------------------ navegação
    def carregar(self, mod, i=0):
        self.mod = mod
        self.setEnabled(mod is not None)
        if mod is None:
            return
        self._atualizar_lista()
        self.ir(min(i, len(mod.elementos) - 1))

    def reexibir(self):                       # depois de preparar() completar E, ν e densidades
        if self.mod is not None and self.mod.elementos:
            self._mostrar()

    def _lista_escolheu(self, r):
        if r >= 0 and r != self.i:
            self._gravar()
            self.ir(r)

    def ir(self, i):
        if self.mod is None or not self.mod.elementos:
            return
        i = max(0, min(i, len(self.mod.elementos) - 1))
        self.i = i
        self._mostrar()
        self.lista.blockSignals(True); self.lista.selectRow(i); self.lista.blockSignals(False)
        self.elementoEscolhido.emit(self.mod.elementos[i].para)

    def continuar(self):
        self._gravar()
        self.ir(PJ.continuar(self.mod, self.i))
        self._atualizar_lista()
        self.mudou.emit()
        self.dx.setFocus()

    def excluir(self):
        if self.mod is None or len(self.mod.elementos) <= 1:
            return
        PJ.excluir(self.mod, self.i)
        self._atualizar_lista()
        self.ir(min(self.i, len(self.mod.elementos) - 1))
        self.mudou.emit()

    @property
    def e(self):
        return self.mod.elementos[self.i]

    def _nos_do_elemento(self):
        e = self.e
        nos = {e.para}
        if not any(x.para == e.de for x in self.mod.elementos[:self.i]):
            nos.add(e.de)                                     # nó inicial de um trecho: as restrições dele ficam aqui
        if e.curva is not None:                               # nós da curva (meio, início do arco): como o CAESAR,
            nos |= {n for n, _ in e.curva.nos}                # o suporte neles aparece no elemento da curva
        return nos

    def _restricoes(self):
        nos = self._nos_do_elemento()
        return [r for r in self.mod.restricoes if r.no in nos and r.desloc is None and r.tipo != "MOLA"]

    # ------------------------------------------------------------------ elemento → tela
    def _mostrar(self):
        self._carregando = True
        e, mod = self.e, self.mod
        self.lb_el.setText(f"<b>Elemento {self.i + 1} de {len(mod.elementos)}</b>")
        self.de.setValue(e.de); self.para.setValue(e.para)
        self.nome.setText(e.nome); self.linha.setText(e.linha)
        for w, v in zip((self.dx, self.dy, self.dz), e.d):
            w.setText(fmt(float(v)))
        self.lb_L.setText(f"L = {e.L:.1f} mm")
        n, s = tubos.identificar(e.od, e.t)
        self.cb_nps.setCurrentText(n or "")
        self._encher_sch(n)
        self.cb_sch.setCurrentText(s or "")
        self.od.setText(fmt(e.od)); self.t.setText(fmt(e.t))
        self.tol.setText(fmt(e.tol_fabricacao)); self.corr.setText(fmt(e.corrosao)); self.isol.setText(fmt(e.t_isol))
        for w, v in zip(self.T, e.T):
            w.setText(fmt(v) if v else "")
        for w, v in zip(self.P, e.P):
            w.setText(fmt(v / KPA) if v else "")
        self.hp.setText(fmt(e.P_hidro / KPA) if e.P_hidro else "")
        k = next((j for j in range(self.cb_mat.count()) if self.cb_mat.itemData(j)[0] == e.material), -1)
        if k < 0 and e.material:
            self.cb_mat.addItem(e.material, (e.material, e.material_no)); k = self.cb_mat.count() - 1
        self.cb_mat.setCurrentIndex(max(k, 0))
        self.E.setText(fmt(e.E, 1)); self.nu.setText(fmt(e.nu, 3))
        self.rho_t.setText(fmt(e.rho_tubo / KGM3, 1)); self.rho_f.setText(fmt(e.rho_fluido / KGM3, 1) if e.rho_fluido else "")
        self.rho_i.setText(fmt(e.rho_isol / KGM3, 1) if e.rho_isol else "")
        tem = {"curva": e.curva is not None, "rigido": e.rigido is not None, "rest": bool(self._restricoes()),
               "sif": any(t.no in self._nos_do_elemento() for t in mod.intersecoes),
               "forcas": e.para in mod.forcas,
               "desloc": any(r.no == e.para and r.desloc is not None for r in mod.restricoes),
               "unif": any(u is not None for u in e.uniforme),
               "adm": bool(mod.admissiveis.get(e.aloc_ptr)),
               **{ch: q.tem(self) for ch, q in self.extras.items()}}
        for ch, v in tem.items():
            self.ck[ch].setChecked(v)
            self._aba(ch, v)
        self._aba_inicial()
        self._carregar_quadros()
        self._carregando = False

    def _carregar_quadros(self):
        e, mod, q = self.e, self.mod, self.q
        q["curva"].carregar(e, nps_pol(e))
        q["rigido"].carregar(e)
        q["rest"].carregar(self._restricoes(), e.para)
        sif = next((t.no for t in mod.intersecoes if t.no in self._nos_do_elemento()), e.para)
        q["sif"].carregar(mod, sif)
        q["forcas"].carregar(mod, e.para)
        q["desloc"].carregar(mod, e.para)
        q["unif"].carregar(e)
        q["adm"].carregar(mod, e)
        for qx in self.extras.values():
            qx.carregar(self)
        self._nos_quadros = {"sif": sif, "forcas": e.para, "desloc": e.para}

    # ------------------------------------------------------------------ tela → elemento
    def _gravar(self, *_):
        if self._carregando or self.mod is None or not self.mod.elementos:
            return
        e, mod = self.e, self.mod
        de_antes = e.de
        e.de, e.para = self.de.value(), self.para.value()
        if de_antes in mod.coords and de_antes != e.de:
            mod.coords[e.de] = mod.coords.pop(de_antes)
        e.nome, e.linha = self.nome.text(), self.linha.text()
        e.d = np.array([num(w.text()) or 0.0 for w in (self.dx, self.dy, self.dz)])
        e.od, e.t = num(self.od.text()) or 0.0, num(self.t.text()) or 0.0
        e.tol_fabricacao, e.corrosao = num(self.tol.text()) or 0.0, num(self.corr.text()) or 0.0
        e.t_isol = num(self.isol.text()) or 0.0
        e.T = [num(w.text()) or 0.0 for w in self.T]
        e.P = [(num(w.text()) or 0.0) * KPA for w in self.P]
        e.P_hidro = (num(self.hp.text()) or 0.0) * KPA
        e.E, e.nu = num(self.E.text()) or e.E, num(self.nu.text()) or e.nu
        e.rho_tubo = (num(self.rho_t.text()) or 0.0) * KGM3 or e.rho_tubo
        e.rho_fluido, e.rho_isol = (num(self.rho_f.text()) or 0.0) * KGM3, (num(self.rho_i.text()) or 0.0) * KGM3
        q, ck = self.q, self.ck
        if ck["curva"].isChecked():
            q["curva"].gravar(e, nps_pol(e))
        if ck["rigido"].isChecked():
            q["rigido"].gravar(e)
        if ck["rest"].isChecked():
            velhos = {id(r) for r in self._restricoes()}
            mod.restricoes = [r for r in mod.restricoes if id(r) not in velhos] + q["rest"].gravar()
        if ck["sif"].isChecked():
            q["sif"].gravar(mod, self._nos_quadros["sif"])
        if ck["forcas"].isChecked():
            q["forcas"].gravar(mod, self._nos_quadros["forcas"])
        if ck["desloc"].isChecked():
            q["desloc"].gravar(mod, self._nos_quadros["desloc"])
        if ck["unif"].isChecked():
            e.uniforme = q["unif"].gravar()
        if ck["adm"].isChecked():
            q["adm"].gravar(mod, e)
        for ch, qx in self.extras.items():
            if ck[ch].isChecked():
                qx.gravar(self)
        self.lb_L.setText(f"L = {e.L:.1f} mm")
        self._atualizar_lista()
        self.mudou.emit()

    def _aux(self, chave, ligado):
        if self._carregando:
            return
        e, mod = self.e, self.mod
        self._aba(chave, ligado)
        if ligado:
            self._carregar_quadros()
            self._gravar()
            return
        if chave == "curva":
            e.curva = None
        elif chave == "rigido":
            e.rigido = None
        elif chave == "rest":
            velhos = {id(r) for r in self._restricoes()}
            mod.restricoes = [r for r in mod.restricoes if id(r) not in velhos]
        elif chave == "sif":
            mod.intersecoes = [t for t in mod.intersecoes if t.no not in self._nos_do_elemento()]
        elif chave == "forcas":
            mod.forcas.pop(e.para, None)
        elif chave == "desloc":
            mod.restricoes = [r for r in mod.restricoes if not (r.no == e.para and r.desloc is not None)]
        elif chave == "unif":
            e.uniforme = [None] * 9
        elif chave == "adm":
            e.aloc_ptr = 0
        elif chave in self.extras:
            self.extras[chave].limpar(self)
        self._atualizar_lista()
        self.mudou.emit()

    def _encher_sch(self, nps):
        self.cb_sch.blockSignals(True)
        self.cb_sch.clear()
        self.cb_sch.addItem("")
        self.cb_sch.addItems(tubos.schedules(nps) if nps else [])
        self.cb_sch.blockSignals(False)

    def _nps(self, nps):
        if self._carregando or not nps:
            return
        sch = self.cb_sch.currentText()
        self._encher_sch(nps)
        self.od.setText(fmt(tubos.od_mm(nps), 3))
        sch = sch if sch in tubos.schedules(nps) else ("STD" if "STD" in tubos.schedules(nps) else "40")
        self.cb_sch.setCurrentText(sch)
        self._sch(sch)

    def _sch(self, sch):
        nps = self.cb_nps.currentText()
        if self._carregando or not sch or not nps:
            return
        self.t.setText(fmt(tubos.parede_mm(nps, sch), 3))
        self._gravar()

    def _material(self, *_):
        if self._carregando or self.mod is None:
            return
        nome, n = self.cb_mat.currentData()
        PJ.aplicar_material(self.e, nome, n)
        self._carregando = True
        self.E.setText(fmt(self.e.E, 1)); self.nu.setText(fmt(self.e.nu, 3))
        self.rho_t.setText(fmt(self.e.rho_tubo / KGM3, 1))
        self._carregando = False
        self._gravar()
