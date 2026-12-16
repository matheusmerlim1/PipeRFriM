"""Janela principal do PipeRFriM: projeto novo (entrada como o Piping Input do CAESAR) ou abrir modelo → rodar casos (motor de flexibilidade) → tabelas de resultados;
verificação opcional pelo OpenSees; ao abrir, procura versão nova no GitHub (2º plano) e mostra o que mudou."""
from __future__ import annotations

import copy
import os
import sys
import threading
import traceback
from pathlib import Path

import numpy as np
from PySide6.QtCore import QObject, QSettings, QTimer, Signal
from PySide6.QtGui import QAction, QIcon, QKeySequence
from PySide6.QtWidgets import QApplication, QFileDialog, QMainWindow, QMessageBox

from piperan import atualizacao as A
from interface.app_projeto import ProjetoMixin
from interface.tabelas import _preencher
from piperan import projeto as PJ
from piperan.abrir import EXTENSOES, abrir
from piperan.casos_padrao import casos_padrao

NOME = "PipeRFriM"
VERSAO_LAYOUT = 4                     # muda quando as barras mudam (descarta o arranjo salvo antigo)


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


class Janela(ProjetoMixin, QMainWindow):
    def __init__(self, arquivo=None, fora_da_tela=False):
        super().__init__()
        self.fora_da_tela = fora_da_tela
        ini = os.environ.get("PIPERFRIM_CONFIG")             # testes: arquivo próprio, nunca o registro do usuário
        self.cfg = QSettings(ini, QSettings.IniFormat) if ini else QSettings("PipeRFriM", NOME)
        self.mod = None
        self.resultados = {}
        self.caminho = None
        self._trab = None
        self._procurador = None
        self.sujo = False
        self._t_desenho = QTimer(self, singleShot=True, interval=350, timeout=self._redesenhar)
        self.setWindowTitle(NOME)
        self.setWindowIcon(QIcon(str(Path(__file__).parent / "recursos" / "piperfrim.png")))
        self.resize(1400, 860)
        self._menus()
        self._layout()
        from interface.config_ui import aplicar
        aplicar(self)
        self._estado_padrao = self.saveState(VERSAO_LAYOUT)
        if not fora_da_tela:                              # barras e painéis onde o usuário deixou
            estado = self.cfg.value("estado_janela")
            if estado is not None:
                self.restoreState(estado, VERSAO_LAYOUT)
        if arquivo:
            self.abrir(arquivo)
        if not fora_da_tela and not A.desligada():
            A.renovar_instalador()                    # depois de atualizar: o instalador novo do pacote substitui o antigo
        if not fora_da_tela and not A.desligada() and self.cfg.value("procurar_atualizacao", True, type=bool):
            QTimer.singleShot(2000, lambda: self.procurar_atualizacao(manual=False))
        from piperan import motor_opensees
        self.log("Motor de flexibilidade próprio pronto (B31.3). OpenSees: " +
                 (str(motor_opensees.executavel()) if motor_opensees.disponivel()
                  else "não instalado (opcional — o instalador baixa do site oficial)."))

    # ------------------------------------------------------------------ montagem
    def _menus(self):
        m = self.menuBar().addMenu("&Arquivo")
        self.ac_novo = QAction("&Novo projeto…", self, shortcut=QKeySequence.New, triggered=self.novo_projeto)
        self.ac_abrir = QAction("&Abrir modelo…", self, shortcut=QKeySequence.Open, triggered=self._escolher)
        m.addActions([self.ac_novo, self.ac_abrir])
        self.ac_salvar = QAction("&Salvar", self, shortcut=QKeySequence.Save, triggered=self.salvar, enabled=False)
        self.ac_salvar_como = QAction("Salvar &como…", self, shortcut=QKeySequence.SaveAs, triggered=self.salvar_como,
                                      enabled=False)
        m.addActions([self.ac_salvar, self.ac_salvar_como])
        m.addSeparator()
        m.addAction(QAction("Sai&r", self, shortcut=QKeySequence.Quit, triggered=self.close))
        self.menu_editar = self.menuBar().addMenu("&Editar")       # ações de elemento: janela_layout
        m = self.menuBar().addMenu("A&nálise")
        self.ac_casos = QAction("&Casos de carga…", self, shortcut="F4", triggered=self.editar_casos, enabled=False)
        m.addAction(self.ac_casos)
        self.ac_rodar = QAction("&Rodar casos", self, shortcut="F5", triggered=self.rodar, enabled=False)
        self.ac_os = QAction("&Verificar com OpenSees", self, triggered=self.verificar_opensees, enabled=False)
        m.addActions([self.ac_rodar, self.ac_os])
        m = self.menuBar().addMenu("&Opções")
        m.addAction(QAction("&Configurações…", self, triggered=self.configuracoes))
        m.addAction(QAction("&Restaurar arranjo das barras", self,
                            triggered=lambda: self.restoreState(self._estado_padrao, VERSAO_LAYOUT)))
        m = self.menuBar().addMenu("Aj&uda")
        m.addAction(QAction("Procurar &atualização…", self, triggered=lambda: self.procurar_atualizacao(manual=True)))
        m.addAction(QAction("&Sobre", self, triggered=self._sobre))

    def _layout(self):
        from interface.janela_layout import montar
        montar(self)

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
        if Path(caminho).suffix.lower() == ".sldasm":     # SOLIDWORKS próprio: ~1 min — em segundo plano
            if self._trab is not None:
                return
            self.log(f"Lendo {Path(caminho).name} num SOLIDWORKS próprio e invisível (pode levar 1 a 2 min)…")
            self._trab = _Trabalho()
            self._trab.pronto.connect(lambda r, erro: self._abriu(caminho, r, erro))
            self._trab.rodar(lambda: abrir(caminho))
            return
        try:
            r = abrir(caminho)
        except Exception:  # noqa: BLE001
            r, erro = None, traceback.format_exc()
        else:
            erro = None
        self._abriu(caminho, r, erro)

    def _abriu(self, caminho, r, erro):
        if Path(caminho).suffix.lower() == ".sldasm":
            self._trab = None
        if erro:
            ultima = erro.strip().splitlines()[-1]
            QMessageBox.critical(self, NOME, f"Não consegui abrir {Path(caminho).name}:\n{ultima}")
            self.log(erro)
            return
        mod, avisos, origem = r
        self.mod, self.caminho, self.resultados = mod, Path(caminho), {}
        self.sujo = False
        self._titulo()
        n_curvas = sum(e.curva is not None for e in mod.elementos)
        n_rig = sum(e.rigido is not None for e in mod.elementos)
        self.lb_modelo.setText(f"<b>{self.caminho.name}</b> — {len(mod.elementos)} elementos ({n_curvas} curvas, "
                               f"{n_rig} rígidos), {len(mod.restricoes)} restrições, {len(mod.intersecoes)} tês; "
                               f"{len(mod.casos)} casos ({origem}).")
        self._listar_casos()
        self.entrada.carregar(mod)
        self.historico_zerar()
        self._redesenhar(reset=True)
        for a in avisos:
            self.log("aviso: " + a)
        self.log(f"Aberto {caminho}")
        if avisos:                                  # PCF: o que foi presumido (parede, material, T/P, apoios) à vista
            self.abas_baixo.setCurrentWidget(self.txt_log)
        self._habilitar()

    # ------------------------------------------------------------------ análise
    def rodar(self):
        if self.mod is None or self._trab is not None:
            return
        from piperan import casos as C
        self.entrada._gravar()
        erros = PJ.preparar(self.mod)
        self.entrada.reexibir()                 # preparar preenche E/ν/densidade: a tela mostra o valor usado
        if erros:
            self.log("Modelo com erro:\n  " + "\n  ".join(erros))
            if not self.fora_da_tela:
                QMessageBox.warning(self, NOME, "Corrija antes de rodar:\n\n" + "\n".join(erros[:12]))
            return
        from piperan.specs_locais import avisos_limite
        for a in avisos_limite(self.mod):               # P acima do limite da spec na T informada: avisa, não bloqueia
            self.log("aviso: " + a)
        if not self.mod.casos:
            self.mod.casos = casos_padrao(self.mod)
            self._listar_casos()
        from piperan import molas
        try:
            rel = molas.projetar(self.mod)
        except Exception as e:  # noqa: BLE001
            self.log(f"Projeto das molas falhou: {e}")
            return
        if rel:
            self.log(molas.texto(rel))
        self._guardar()                                    # casos padrão/molas entram no histórico (senão o próximo
        self.log(f"Rodando {len(self.mod.casos)} casos (motor de flexibilidade)…")   # gravar da entrada apagava os resultados)
        self.ac_rodar.setEnabled(False)
        self._trab = _Trabalho()
        self._trab.pronto.connect(self._rodou)
        mod = copy.deepcopy(self.mod)                       # o usuário pode continuar editando enquanto roda
        self._pulados = []
        self._trab.rodar(lambda: C.rodar(mod, pulados=self._pulados))

    def _rodou(self, res, erro):
        self._trab = None
        self.ac_rodar.setEnabled(True)
        if erro:
            self.log(erro)
            QMessageBox.critical(self, NOME, "A análise falhou — detalhes no registro abaixo.")
            return
        self.resultados = res
        if getattr(self, "_pulados", None):
            self.log("Casos não rodados (carga que o motor ainda não tem):\n  " + "\n  ".join(self._pulados))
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
        self.abas_baixo.setCurrentIndex(self.abas_baixo.indexOf(self.abas_res.parentWidget()))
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
            f = -r.reacoes.get(k, np.zeros(6))           # carga NO SUPORTE, como o relatório de restrições do CAESAR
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
        if self.entrada.mod is not None:                     # como no CAESAR: o formulário vai para o elemento do nó
            self.entrada.localizar(no)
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

    def configuracoes(self):
        from interface.config_ui import Configuracoes
        Configuracoes(self).exec()

    def _sobre(self):
        v = A.versao_local() or "desenvolvimento"
        QMessageBox.about(self, NOME, f"<b>{NOME}</b> — análise de flexibilidade de tubulação (B31.3)<br>"
                                      f"versão {v[:7]}<br><a href='{A.PAGINA}'>{A.PAGINA}</a>")


    def closeEvent(self, ev):
        if not self._pode_descartar():
            ev.ignore()
            return
        if not self.fora_da_tela:
            self.cfg.setValue("estado_janela", self.saveState(VERSAO_LAYOUT))
        try:
            self.vista.pl.close()                     # libera a janela de render do VTK (senão cai ao sair do Python)
        except Exception:  # noqa: BLE001
            pass
        super().closeEvent(ev)


def main(argv=None):
    argv = sys.argv if argv is None else argv
    if sys.platform == "win32":                       # barra de tarefas com o ícone do programa (não o do Python)
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("PipeRFriM.PipeRFriM")
        except Exception:  # noqa: BLE001
            pass
    app = QApplication.instance() or QApplication(argv)
    app.setApplicationName(NOME)
    app.setWindowIcon(QIcon(str(Path(__file__).parent / "recursos" / "piperfrim.png")))
    j = Janela(argv[1] if len(argv) > 1 else None)
    j.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
