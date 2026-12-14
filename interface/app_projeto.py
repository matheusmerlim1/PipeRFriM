"""Parte da janela que cuida do PROJETO: novo, salvar, salvar como, alterações não salvas, redesenho do 3D
enquanto digita e editor de casos de carga (separado de app.py para cada arquivo ficar curto)."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import QFileDialog, QMessageBox

from interface.tabelas import _preencher
from piperan import projeto as PJ

NOME = "PipeRFriM"


class ProjetoMixin:
    # ------------------------------------------------------------------ projeto
    def _titulo(self):
        nome = self.caminho.name if self.caminho else "(sem nome)"
        self.setWindowTitle(f"{NOME} — {nome}{' *' if self.sujo else ''}")

    def _habilitar(self):
        for a in (self.ac_rodar, self.ac_casos, self.ac_salvar, self.ac_salvar_como, *self.ac_elem):
            a.setEnabled(self.mod is not None)
        self.ac_os.setEnabled(False)

    def _listar_casos(self):
        _preencher(self.tab_casos, [[c.numero, c.tipo, c.definicao, None, None, None, None] for c in self.mod.casos])
        self.cb_caso.clear()

    def novo_projeto(self, caminho=None):
        if not self._pode_descartar():
            return
        if caminho is None:
            caminho, _ = QFileDialog.getSaveFileName(self, "Novo projeto — nome e pasta", self.cfg.value("pasta", ""),
                                                     "Projeto PipeRFriM (*.pfm)")
            if not caminho:
                return
        p = Path(caminho).with_suffix(PJ.EXTENSAO)
        self.cfg.setValue("pasta", str(p.parent))
        self.mod, self.resultados = PJ.novo(p.stem), {}
        self.caminho = PJ.salvar(self.mod, p)
        self.sujo = False
        self._titulo()
        self.lb_modelo.setText(f"<b>{p.name}</b> — projeto novo: preencha o elemento 10 → 20 e use Continuar.")
        self._listar_casos()
        self.entrada.carregar(self.mod)
        self.abas_baixo.setCurrentWidget(self.entrada.lista)
        self._habilitar()
        self.log(f"Projeto novo {p}")

    def salvar(self):
        if self.mod is None:
            return False
        if self.caminho is None or self.caminho.suffix.lower() != PJ.EXTENSAO:
            return self.salvar_como()
        self.entrada._gravar()
        PJ.salvar(self.mod, self.caminho)
        self.sujo = False
        self._titulo()
        self.log(f"Salvo {self.caminho}")
        return True

    def salvar_como(self, caminho=None):
        if self.mod is None:
            return False
        if caminho is None:
            ini = str(self.caminho.with_suffix(PJ.EXTENSAO)) if self.caminho else self.cfg.value("pasta", "")
            caminho, _ = QFileDialog.getSaveFileName(self, "Salvar projeto", ini, "Projeto PipeRFriM (*.pfm)")
            if not caminho:
                return False
        self.caminho = Path(caminho).with_suffix(PJ.EXTENSAO)
        return self.salvar()

    def _pode_descartar(self):
        if not self.sujo or self.fora_da_tela:
            return True
        r = QMessageBox.question(self, NOME, "Salvar as alterações do projeto?",
                                 QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel)
        if r == QMessageBox.Save:
            return self.salvar()
        return r == QMessageBox.Discard

    def _mudou(self):
        self.sujo = True
        self._titulo()
        if self.resultados:
            self.resultados = {}
            self._listar_casos()
        self._t_desenho.start()

    def _redesenhar(self, reset=False):
        try:
            self.vista.mostrar_modelo(self.mod, reset=reset)
        except Exception as e:  # noqa: BLE001 — modelo incompleto enquanto digita: só não desenha
            msg = f"3D: modelo ainda incompleto ({e})"
            if msg != getattr(self, "_ultimo_aviso_3d", None):
                self.log(msg)
            self._ultimo_aviso_3d = msg

    def editar_casos(self):
        if self.mod is None:
            return
        from interface.casos_ui import EditorCasos
        d = EditorCasos(self.mod, self)
        if d.exec():
            self.resultados = {}
            self._listar_casos()
            self.sujo = True
            self._titulo()
            self.log(f"{len(self.mod.casos)} casos de carga.")
