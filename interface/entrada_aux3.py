"""Quadros auxiliares no formato de formulário do CAESAR II: restrições (botões 1–4 + campos) e tensões
admissíveis (SH1–SH9 | F1–F9)."""
from __future__ import annotations

from dataclasses import replace

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QButtonGroup, QComboBox, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton,
                               QVBoxLayout)

from interface.entrada_aux import TIPOS_RESTRICAO, Quadro, _form, fmt, num
from piperan.modelo import Admissivel, Restricao


class QuadroRestricoes(Quadro):
    """como o CAESAR: botões 1–4 escolhem a restrição; embaixo, o formulário dela (nó, nó de conexão, tipo, rigidez,
    folga, atrito, tag, cossenos). Guarda os campos que não aparecem (carga fria, deslocamento…) ao gravar."""
    N = 4

    def __init__(self):
        super().__init__("Restrições")
        v = QVBoxLayout(self)
        h = QHBoxLayout()
        h.addWidget(QLabel("Restrição:"))
        self.grupo = QButtonGroup(self)
        for i in range(self.N):
            b = QPushButton(str(i + 1), checkable=True)
            b.setFixedWidth(34)
            self.grupo.addButton(b, i)
            h.addWidget(b)
        h.addStretch(1)
        v.addLayout(h)
        f = _form(None)
        self.no, self.cnode = self._linha(110), self._linha(110)
        self.tipo = QComboBox(); self.tipo.addItems([""] + TIPOS_RESTRICAO)
        self.tipo.currentIndexChanged.connect(self._avisar)
        self.rig, self.folga, self.mu, self.tag = self._linha(110), self._linha(110), self._linha(110), QLineEdit()
        self.tag.editingFinished.connect(self._avisar)
        self.cos = [self._linha(70) for _ in range(3)]
        hc = QHBoxLayout()
        for n, w in zip("XYZ", self.cos):
            hc.addWidget(QLabel(n)); hc.addWidget(w)
        for rot, w in (("Nó:", self.no), ("Nó de conexão:", self.cnode), ("Tipo:", self.tipo),
                       ("Rigidez (N/mm):", self.rig), ("Folga (mm):", self.folga), ("Atrito μ:", self.mu),
                       ("Tag:", self.tag)):
            f.addRow(rot, w)
        f.addRow("Direção (cossenos):", hc)
        v.addLayout(f)
        dica = QLabel("Rigidez vazia = rígida. GUI = guia (⟂ ao tubo, horizontal); LIM = batente axial; "
                      "+Y = apoio por baixo; Direção só para restrição inclinada.")
        dica.setWordWrap(True)
        v.addWidget(dica)
        v.addStretch(1)
        self.dados = [None] * self.N
        self.atual = 0
        self.grupo.idClicked.connect(self._escolher)
        self.grupo.button(0).setChecked(True)

    # formulário ⇄ dados[i]
    def _ler_form(self):
        tipo = self.tipo.currentText()
        if not tipo:
            return None
        base = self.dados[self.atual]
        no = num(self.no.text()) or self.no_padrao
        cos = tuple(num(w.text()) or 0.0 for w in self.cos)
        campos = dict(no=int(no), tipo=tipo, rigidez=num(self.rig.text()), folga=num(self.folga.text()) or 0.0,
                      atrito=num(self.mu.text()) or 0.0, cnode=int(num(self.cnode.text()) or 0), cos=cos,
                      tag=self.tag.text())
        return replace(base, **campos) if base is not None else Restricao(**campos)

    def _por_form(self, r):
        self.carregando = True
        self.no.setText(fmt(r.no if r else None)); self.cnode.setText(fmt(r.cnode if r and r.cnode else None))
        self.tipo.setCurrentText(r.tipo if r else "")
        self.rig.setText(fmt(r.rigidez if r and r.rigidez else None))
        self.folga.setText(fmt(r.folga if r and r.folga else None))
        self.mu.setText(fmt(r.atrito if r and r.atrito else None))
        self.tag.setText(r.tag if r else "")
        for w, c in zip(self.cos, r.cos if r is not None and any(r.cos) else (None,) * 3):
            w.setText(fmt(c))
        for k in range(self.N):                        # número em negrito = restrição preenchida
            b = self.grupo.button(k); f = b.font(); f.setBold(self.dados[k] is not None); b.setFont(f)
        self.carregando = False

    def _escolher(self, i):
        self.dados[self.atual] = self._ler_form()
        self.atual = i
        self.grupo.button(i).setChecked(True)
        self._por_form(self.dados[i])

    def definir(self, i, no, tipo, **kw):
        """preenche a restrição i (como se digitasse) — usado pelos testes e atalhos"""
        self._escolher(i)
        self.no.setText(str(no))
        self.tipo.setCurrentText(tipo)
        for k, v in kw.items():
            getattr(self, k).setText(str(v))
        self._avisar()

    def carregar(self, rs, no_padrao):
        self.no_padrao = no_padrao
        self.dados = [rs[i] if i < len(rs) else None for i in range(self.N)]
        self.atual = 0
        self.grupo.button(0).setChecked(True)
        self._por_form(self.dados[0])

    def gravar(self) -> list:
        self.dados[self.atual] = self._ler_form()
        return [r for r in self.dados if r is not None]


class QuadroAdmissiveis(Quadro):
    """como o CAESAR: código, SC e, em duas colunas, SH1–SH9 | F1–F9 (F = fator de redução cíclica de cada
    temperatura; vazio = 1,0). Vazio = do banco de materiais."""

    def __init__(self):
        super().__init__("Tensões admissíveis")
        g = QGridLayout(self)
        g.setHorizontalSpacing(10)
        g.setVerticalSpacing(6)
        cod = QComboBox(); cod.addItem("B31.3"); cod.setEnabled(False)
        self.sc = self._linha(110)
        for c, (rot, w) in enumerate((("Código:", cod), ("SC (MPa):", self.sc))):
            g.addWidget(QLabel(rot), c, 0, Qt.AlignRight); g.addWidget(w, c, 1, 1, 3)
        self.sh, self.ff = [], []
        for i in range(9):
            sh, ff = self._linha(110), self._linha(90)
            self.sh.append(sh); self.ff.append(ff)
            g.addWidget(QLabel(f"SH{i + 1}:"), 2 + i, 0, Qt.AlignRight); g.addWidget(sh, 2 + i, 1)
            g.addWidget(QLabel(f"F{i + 1}:"), 2 + i, 2, Qt.AlignRight); g.addWidget(ff, 2 + i, 3)
        self.f = self.ff[0]
        nota = QLabel("Vazio = do banco de materiais (SH) e 1,0 (F).")
        nota.setWordWrap(True)
        g.addWidget(nota, 11, 0, 1, 4)
        g.setRowStretch(12, 1)

    def carregar(self, mod, e):
        self.carregando = True
        por_t = mod.admissiveis.get(e.aloc_ptr, {})          # {nº da temperatura: Admissivel com Sh[0] = Sh dela}
        a = next(iter(por_t.values()), None)
        self.sc.setText(fmt(a.Sc if a else None))
        for i, (w, wf) in enumerate(zip(self.sh, self.ff)):
            x = por_t.get(i + 1)
            w.setText(fmt(x.Sh[0] if x and x.Sh else None))
            wf.setText(fmt(x.f if x else None))
        self.carregando = False

    def gravar(self, mod, e):
        sh = [num(w.text()) for w in self.sh]
        ff = [num(w.text()) for w in self.ff]
        if num(self.sc.text()) is None and all(v is None for v in sh + ff):
            return
        if not e.aloc_ptr:
            e.aloc_ptr = max(mod.admissiveis, default=0) + 1
        sc = num(self.sc.text())
        mod.admissiveis[e.aloc_ptr] = {i + 1: Admissivel(sc, [v] + [None] * 8, ff[i])
                                       for i, v in enumerate(sh) if v is not None or ff[i] is not None}
