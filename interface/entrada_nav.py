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


    def _aba(self, chave, ligado):
        """mostra/esconde a aba do auxiliar no painel da direita (na ordem de AUX)"""
        q, abas = self._rolos[chave], self.abas_aux
        k = abas.indexOf(q)
        if ligado and k < 0:
            antes = [c for c, _ in AUX[:[c for c, _ in AUX].index(chave)] if abas.indexOf(self._rolos[c]) >= 0]
            abas.insertTab(len(antes), q, dict(AUX)[chave])
            if not self._carregando:
                abas.setCurrentWidget(q)
        elif not ligado and k >= 0:
            abas.removeTab(k)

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
