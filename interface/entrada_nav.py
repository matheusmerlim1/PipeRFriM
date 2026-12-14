"""Parte da Entrada que cuida da navegação: a vista Lista (um elemento por linha, como o List do CAESAR), as abas
dos dados auxiliares, Dividir (Break do CAESAR) e Localizar nó."""
from __future__ import annotations

from PySide6.QtWidgets import QTableWidgetItem

from interface import entrada_aux2 as X2
from interface.entrada_aux import fmt
from piperan import projeto as PJ

KPA = 1e-3              # kPa → MPa
AUX = [("curva", "Curva"), ("rigido", "Rígido"), ("rest", "Restrições"), ("sif", "SIF/Tês"), ("forcas", "Forças"),
       ("desloc", "Deslocamentos"), ("unif", "Uniformes"), ("adm", "Admissíveis")] + X2.ROTULOS
COLS_LISTA = ["Nº", "De", "Para", "ΔX", "ΔY", "ΔZ", "Ø (mm)", "Parede", "T1 (°C)", "P1 (kPa)", "Auxiliares"]


class NavegacaoMixin:
    def _atualizar_lista(self):
        self.lista.blockSignals(True)
        self.lista.setRowCount(len(self.mod.elementos))
        for r, e in enumerate(self.mod.elementos):
            aux = " ".join(s for s, v in (("Curva", e.curva), ("Rígido", e.rigido is not None),
                                          ("Redutor", e.redutor), ("Junta", e.junta)) if v)
            nos = {e.para} | ({e.de} if r == 0 or self.mod.elementos[r - 1].para != e.de else set())
            if any(x.no in nos for x in self.mod.restricoes):
                aux += " Rest"
            val = [r + 1, e.de, e.para, *(f"{float(x):.1f}" for x in e.d), f"{e.od:.1f}", f"{e.t:.2f}",
                   fmt(e.T[0]) if e.T[0] else "", fmt(e.P[0] / KPA) if e.P[0] else "", aux.strip()]
            for c, x in enumerate(val):
                self.lista.setItem(r, c, QTableWidgetItem(str(x)))
        self.lista.selectRow(self.i)
        self.lista.blockSignals(False)


    def _montar_abas(self, rotulos):
        """todas as abas dos auxiliares, sempre visíveis, em ordem alfabética (como o CAESAR); a do auxiliar desmarcado
        fica com os campos apagados (desabilitados). A aba ativa fica azul."""
        ab = self.abas_aux
        for ch in sorted(self._rolos, key=lambda c: rotulos[c].lower()):
            ab.addTab(self._rolos[ch], rotulos[ch])
            self._rolos[ch].widget().setEnabled(False)
        ab.setStyleSheet("QTabBar::tab:selected {background:#1f6fd1; color:white; font-weight:bold;}"
                         "QTabBar::tab {padding:6px 3px;}")

    def _aba(self, chave, ligado):
        """liga/desliga os campos do auxiliar e, ao ligar, mostra a aba dele"""
        self._rolos[chave].widget().setEnabled(ligado)
        if ligado and not self._carregando:
            self.abas_aux.setCurrentWidget(self._rolos[chave])

    def _aba_inicial(self):
        """ao mostrar um elemento: a 1ª aba ligada (se a atual estiver desligada)"""
        ab = self.abas_aux
        if ab.currentWidget() is not None and ab.currentWidget().widget().isEnabled():
            return
        k = next((k for k in range(ab.count()) if ab.widget(k).widget().isEnabled()), None)
        if k is not None:
            ab.setCurrentIndex(k)

    def dividir(self):
        """divide o elemento em dois iguais (nó novo no meio), como o Break do CAESAR"""
        if self.mod is None:
            return
        self._gravar()
        try:
            PJ.dividir(self.mod, self.i)
        except ValueError as ex:
            self.lb_el.setText(f"<b style='color:#c0392b'>{ex}</b>")
            return
        self._atualizar_lista()
        self.ir(self.i)
        self.mudou.emit()

    def localizar(self, no) -> bool:
        """vai para o elemento cujo nó PARA (ou DE) é `no`"""
        el = self.mod.elementos if self.mod else []
        k = next((j for j, e in enumerate(el) if e.para == no), None)
        k = next((j for j, e in enumerate(el) if e.de == no), None) if k is None else k
        if k is not None:
            self._gravar(); self.ir(k)
        return k is not None

    def ir_linha(self, passo):
        """vai ao 1º elemento da linha seguinte (passo +1) ou anterior (−1), pelo Número da linha"""
        el = self.mod.elementos if self.mod else []
        if not el:
            return
        inicios = [k for k, e in enumerate(el) if k == 0 or e.linha != el[k - 1].linha]
        atual = max(k for k in inicios if k <= self.i)
        pos = inicios.index(atual) + passo
        if 0 <= pos < len(inicios):
            self._gravar(); self.ir(inicios[pos])

