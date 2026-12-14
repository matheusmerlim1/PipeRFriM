"""Janela principal do PipeRFriM: abrir modelo → rodar casos (motor de flexibilidade) → tabelas de resultados;
verificação opcional pelo OpenSees; ao abrir, procura versão nova no GitHub (2º plano) e mostra o que mudou."""
from __future__ import annotations

import sys
import threading
import traceback
from pathlib import Path

import numpy as np
from PySide6.QtCore import QObject, QSettings, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import (QApplication, QComboBox, QFileDialog, QHBoxLayout, QHeaderView, QLabel, QMainWindow,
                               QMessageBox, QPlainTextEdit, QSplitter, QTableWidget, QTableWidgetItem, QTabWidget,
                               QVBoxLayout, QWidget)

from piperan import atualizacao as A
from piperan.abrir import EXTENSOES, abrir

NOME = "PipeRFriM"


class _Trabalho(QObject):
    """roda uma função numa thread e devolve o resultado (ou o erro) pelo sinal — a janela não trava"""
    pronto = Signal(object, object)          # resultado, erro (texto)

    def rodar(self, f):
        def alvo():
            try:
                self.pronto.emit(f(), None)
            except Exception:  # noqa: BLE001
                self.pronto.emit(None, traceback.format_exc())
        threading.Thread(target=alvo, daemon=True).start()


def _tabela(colunas):
    t = QTableWidget(0, len(colunas))
    t.setHorizontalHeaderLabels(colunas)
    t.setEditTriggers(QTableWidget.NoEditTriggers)
    t.setSelectionBehavior(QTableWidget.SelectRows)
    t.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
    t.verticalHeader().setVisible(False)
    return t


def _preencher(t, linhas):
    t.setSortingEnabled(False)
    t.setRowCount(len(linhas))
    for i, linha in enumerate(linhas):
        for j, v in enumerate(linha):
            if isinstance(v, float):
                it = QTableWidgetItem(f"{v:.3f}" if abs(v) < 1e5 else f"{v:.4g}")
                it.setData(Qt.UserRole, v)
                it.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            else:
                it = QTableWidgetItem("" if v is None else str(v))
            t.setItem(i, j, it)
    t.setSortingEnabled(True)


class Janela(QMainWindow):
    def __init__(self, arquivo=None, fora_da_tela=False):
        super().__init__()
        self.fora_da_tela = fora_da_tela
        self.cfg = QSettings("PipeRFriM", NOME)
        self.mod = None
        self.resultados = {}
        self.caminho = None
        self._trab = None
        self._procurador = None
        self.setWindowTitle(NOME)
        self.resize(1200, 760)
        self._menus()
        self._layout()
        if arquivo:
            self.abrir(arquivo)
        if not fora_da_tela and not A.desligada():           # ao abrir: procura versão nova (2º plano)
            QTimer.singleShot(2000, lambda: self.procurar_atualizacao(manual=False))
        from piperan import motor_opensees
        self.log("Motor de flexibilidade próprio pronto (B31.3). OpenSees: " +
                 (str(motor_opensees.executavel()) if motor_opensees.disponivel()
                  else "não instalado (opcional — o instalador baixa do site oficial)."))

    # ------------------------------------------------------------------ montagem
    def _menus(self):
        m = self.menuBar().addMenu("&Arquivo")
        a = QAction("&Abrir modelo…", self, shortcut=QKeySequence.Open, triggered=self._escolher)
        m.addAction(a)
        m.addSeparator()
        m.addAction(QAction("Sai&r", self, shortcut=QKeySequence.Quit, triggered=self.close))
        m = self.menuBar().addMenu("A&nálise")
        self.ac_rodar = QAction("&Rodar casos", self, shortcut="F5", triggered=self.rodar, enabled=False)
        self.ac_os = QAction("&Verificar com OpenSees", self, triggered=self.verificar_opensees, enabled=False)
        m.addActions([self.ac_rodar, self.ac_os])
        m = self.menuBar().addMenu("Aj&uda")
        m.addAction(QAction("Procurar &atualização…", self, triggered=lambda: self.procurar_atualizacao(manual=True)))
        m.addAction(QAction("&Sobre", self, triggered=self._sobre))

    def _layout(self):
        self.lb_modelo = QLabel("Abra um modelo: Arquivo › Abrir (.C2, .CII, _INPUT.TXT ou .pcf).")
        self.lb_modelo.setWordWrap(True)
        self.tab_casos = _tabela(["Nº", "Tipo", "Definição", "Pior tensão (%)", "Nó", "Tensão (MPa)", "Admissível (MPa)"])
        self.tab_casos.itemSelectionChanged.connect(self._caso_escolhido)
        self.cb_caso = QComboBox()
        self.cb_caso.currentIndexChanged.connect(lambda *_: self._mostrar_caso())
        self.tab_u = _tabela(["Nó", "DX (mm)", "DY (mm)", "DZ (mm)", "RX (°)", "RY (°)", "RZ (°)"])
        self.tab_r = _tabela(["Nó", "Tipo", "FX (N)", "FY (N)", "FZ (N)", "MX (N·m)", "MY (N·m)", "MZ (N·m)"])
        self.tab_s = _tabela(["Trecho", "Nó", "Tensão (MPa)", "Admissível (MPa)", "%", "SIF in", "SIF out"])
        abas = QTabWidget()
        for t, n in ((self.tab_u, "Deslocamentos"), (self.tab_r, "Reações"), (self.tab_s, "Tensões")):
            abas.addTab(t, n)
        from interface.vista3d import Vista3D
        self.vista = Vista3D(self, fora_da_tela=self.fora_da_tela)
        self.vista.noEscolhido.connect(self._no_da_vista)
        self.tab_u.itemSelectionChanged.connect(self._no_da_tabela)
        abas.insertTab(0, self.vista, "3D")
        abas.setCurrentIndex(0)
        caso = QWidget()
        v = QVBoxLayout(caso)
        h = QHBoxLayout()
        h.addWidget(QLabel("Caso:"))
        h.addWidget(self.cb_caso, 1)
        v.addLayout(h)
        v.addWidget(abas)
        cima = QSplitter(Qt.Horizontal)
        esq = QWidget()
        ve = QVBoxLayout(esq)
        ve.addWidget(self.lb_modelo)
        ve.addWidget(self.tab_casos, 1)
        cima.addWidget(esq)
        cima.addWidget(caso)
        cima.setSizes([520, 680])
        self.txt_log = QPlainTextEdit(readOnly=True)
        self.txt_log.setMaximumBlockCount(2000)
        tudo = QSplitter(Qt.Vertical)
        tudo.addWidget(cima)
        tudo.addWidget(self.txt_log)
        tudo.setSizes([600, 140])
        self.setCentralWidget(tudo)

    def log(self, txt):
        self.txt_log.appendPlainText(txt)

    # ------------------------------------------------------------------ arquivo
    def _escolher(self):
        ini = self.cfg.value("pasta", "")
        p, _ = QFileDialog.getOpenFileName(self, "Abrir modelo", ini, EXTENSOES + ";;Todos (*.*)")
        if p:
            self.cfg.setValue("pasta", str(Path(p).parent))
            self.abrir(p)

    def abrir(self, caminho):
        try:
            mod, avisos, origem = abrir(caminho)
        except Exception as e:  # noqa: BLE001
            QMessageBox.critical(self, NOME, f"Não consegui abrir {Path(caminho).name}:\n{e}")
            self.log(traceback.format_exc())
            return
        self.mod, self.caminho, self.resultados = mod, Path(caminho), {}
        self.setWindowTitle(f"{NOME} — {self.caminho.name}")
        n_curvas = sum(e.curva is not None for e in mod.elementos)
        n_rig = sum(e.rigido is not None for e in mod.elementos)
        self.lb_modelo.setText(f"<b>{self.caminho.name}</b> — {len(mod.elementos)} elementos ({n_curvas} curvas, "
                               f"{n_rig} rígidos), {len(mod.restricoes)} restrições, {len(mod.intersecoes)} tês; "
                               f"{len(mod.casos)} casos ({origem}).")
        _preencher(self.tab_casos, [[c.numero, c.tipo, c.definicao, None, None, None, None] for c in mod.casos])
        self.cb_caso.clear()
        self.vista.mostrar_modelo(mod)
        for a in avisos:
            self.log("aviso: " + a)
        self.log(f"Aberto {caminho}")
        self.ac_rodar.setEnabled(True)
        self.ac_os.setEnabled(False)

    # ------------------------------------------------------------------ análise
    def rodar(self):
        if self.mod is None or self._trab is not None:
            return
        from piperan import casos as C
        self.log(f"Rodando {len(self.mod.casos)} casos (motor de flexibilidade)…")
        self.ac_rodar.setEnabled(False)
        self._trab = _Trabalho()
        self._trab.pronto.connect(self._rodou)
        mod = self.mod
        self._trab.rodar(lambda: C.rodar(mod))

    def _rodou(self, res, erro):
        self._trab = None
        self.ac_rodar.setEnabled(True)
        if erro:
            self.log(erro)
            QMessageBox.critical(self, NOME, "A análise falhou — detalhes no registro abaixo.")
            return
        self.resultados = res
        linhas = []
        for c in self.mod.casos:
            rc = res.get(c.numero)
            p = rc.pior if rc else None
            linhas.append([c.numero, c.tipo, c.definicao, p.pct if p else None, p.no if p else None,
                           p.codigo if p else None, p.admissivel if p else None])
            for a in (rc.res.avisos if rc else []):
                self.log(f"caso {c.numero}: {a}")
        _preencher(self.tab_casos, linhas)
        self.cb_caso.blockSignals(True)
        self.cb_caso.clear()
        for c in self.mod.casos:
            self.cb_caso.addItem(f"{c.numero} ({c.tipo}) {c.definicao}", c.numero)
        self.cb_caso.blockSignals(False)
        self._mostrar_caso()
        piores = [l for l in linhas if l[3] is not None]
        if piores:
            m = max(piores, key=lambda l: l[3])
            self.log(f"Concluído. Pior tensão: {m[3]:.1f} % do admissível no nó {m[4]} (caso {m[0]} {m[1]}).")
        from piperan import motor_opensees
        self.ac_os.setEnabled(motor_opensees.disponivel())

    def _caso_escolhido(self):
        r = self.tab_casos.currentRow()
        it = self.tab_casos.item(r, 0) if r >= 0 else None
        if it is not None:
            i = self.cb_caso.findData(int(it.text()))
            if i >= 0:
                self.cb_caso.setCurrentIndex(i)

    def _mostrar_caso(self):
        n = self.cb_caso.currentData()
        rc = self.resultados.get(n)
        if rc is None:
            return
        r = rc.res
        _preencher(self.tab_u, [[no, *map(float, u[:3]), *map(float, np.degrees(u[3:]))]
                                for no, u in sorted(r.u.items()) if no > 0])
        linhas = []
        for k, rest in enumerate(self.mod.restricoes):
            f = r.reacoes.get(k, np.zeros(6))
            linhas.append([rest.no, rest.tipo, *map(float, f[:3]), *map(float, f[3:] / 1000.0)])
        _preencher(self.tab_r, linhas)
        _preencher(self.tab_s, [[t.trecho, t.no, float(t.codigo), t.admissivel, t.pct if t.admissivel else None,
                                 float(t.sif_in), float(t.sif_out)] for t in rc.tensoes])
        self.vista.mostrar_resultado(rc)

    def _no_da_vista(self, no):
        """clique no 3D → linha do nó na tabela de deslocamentos"""
        for r in range(self.tab_u.rowCount()):
            it = self.tab_u.item(r, 0)
            if it is not None and it.text() == str(no):
                self.tab_u.blockSignals(True)
                self.tab_u.selectRow(r)
                self.tab_u.blockSignals(False)
                self.tab_u.scrollToItem(it)
                break
        self.log(f"nó {no}")

    def _no_da_tabela(self):
        r = self.tab_u.currentRow()
        it = self.tab_u.item(r, 0) if r >= 0 else None
        if it is not None and it.text().lstrip("-").isdigit():
            self.vista.escolher_no(int(it.text()))

    def verificar_opensees(self):
        from piperan import motor_opensees
        if self.mod is None or self._trab is not None:
            return
        basicos = [c for c in self.mod.casos if "L" not in c.definicao.upper()]
        self.log(f"Verificando {len(basicos)} casos básicos no OpenSees (sem atrito, apoios no estado final)…")
        mod = self.mod
        self._trab = _Trabalho()
        self._trab.pronto.connect(self._verificou)
        self._trab.rodar(lambda: [(c, motor_opensees.comparar(mod, c.definicao)) for c in basicos])

    def _verificou(self, res, erro):
        self._trab = None
        if erro:
            self.log(erro)
            return
        for c, r in res:
            self.log(f"  caso {c.numero} {c.definicao}: Δu máx {r['du']:.4f} mm (u máx {r['u_max']:.3f}); "
                     f"ΔR máx {r['dR']:.1f} N (R máx {r['R_max']:.0f})")
        self.log("Verificação OpenSees concluída.")

    # ------------------------------------------------------------------ atualização / sobre
    def procurar_atualizacao(self, manual=False, procurar=None):
        from interface.atualizacao_ui import Procurador, mostrar_resultado
        self._procurador = Procurador(self)
        self._procurador.achou.connect(lambda res: mostrar_resultado(self, res, self.cfg, manual=manual))
        if manual:
            self.log("Procurando atualizações no GitHub…")
        self._procurador.iniciar(procurar)

    def _sobre(self):
        v = A.versao_local() or "desenvolvimento"
        QMessageBox.about(self, NOME, f"<b>{NOME}</b> — análise de flexibilidade de tubulação (B31.3)<br>"
                                      f"versão {v[:7]}<br><a href='{A.PAGINA}'>{A.PAGINA}</a>")


    def closeEvent(self, ev):
        try:
            self.vista.pl.close()                     # libera a janela de render do VTK (senão cai ao sair do Python)
        except Exception:  # noqa: BLE001
            pass
        super().closeEvent(ev)


def main(argv=None):
    argv = sys.argv if argv is None else argv
    app = QApplication.instance() or QApplication(argv)
    app.setApplicationName(NOME)
    j = Janela(argv[1] if len(argv) > 1 else None)
    j.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
