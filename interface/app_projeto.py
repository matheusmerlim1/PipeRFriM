"""Parte da janela que cuida do PROJETO: novo, salvar, salvar como, alterações não salvas, redesenho do 3D
enquanto digita e editor de casos de carga (separado de app.py para cada arquivo ficar curto)."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import QFileDialog, QMessageBox

from interface.tabelas import _preencher
from piperan import projeto as PJ

NOME = "PipeRFriM"
FILTRO_CII = "CAESAR II neutro (*.cii)"


class ProjetoMixin:
    # ------------------------------------------------------------------ projeto
    def _titulo(self):
        nome = self.caminho.name if self.caminho else "(sem nome)"
        self.setWindowTitle(f"{NOME} — {nome}{' *' if self.sujo else ''}")

    def _habilitar(self):
        for a in (self.ac_rodar, self.ac_casos, self.ac_salvar, self.ac_salvar_como, self.ac_verificar,
                  *self.ac_elem):
            a.setEnabled(self.mod is not None)
        self.ac_os.setEnabled(False)

    def _listar_casos(self):
        _preencher(self.tab_casos, [[c.numero, c.tipo, c.definicao, None, None, None, None] for c in self.mod.casos])
        self.cb_caso.clear()

    def novo_projeto(self, caminho=None):
        if not self._pode_descartar():
            return
        if not isinstance(caminho, (str, Path)):         # o botão manda o bool "checked" (era o bug: não abria nada)
            caminho = None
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
        self.historico_zerar()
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
        """caminho .cii (ou o filtro "CAESAR II neutro" no diálogo) = exporta para o CAESAR; o projeto (.pfm) e o
        self.caminho não mudam. Qualquer outro = projeto .pfm."""
        if self.mod is None:
            return False
        if not isinstance(caminho, (str, Path)):         # QAction.triggered pode mandar o bool "checked"
            caminho = None
        filtro = ""
        if caminho is None:
            ini = str(self.caminho.with_suffix(PJ.EXTENSAO)) if self.caminho else self.cfg.value("pasta", "")
            caminho, filtro = QFileDialog.getSaveFileName(self, "Salvar projeto", ini,
                                                          f"Projeto PipeRFriM (*.pfm);;{FILTRO_CII}")
            if not caminho:
                return False
        if Path(caminho).suffix.lower() == ".cii" or filtro == FILTRO_CII:
            return self.exportar_cii(Path(caminho).with_suffix(".cii"))
        self.caminho = Path(caminho).with_suffix(PJ.EXTENSAO)
        return self.salvar()

    def exportar_cii(self, caminho):
        """grava o modelo como arquivo neutro do CAESAR II e lista no registro o que não foi representado"""
        from piperan.caesar.escrever_cii import escrever_cii
        self.entrada._gravar()
        try:
            avisos = escrever_cii(self.mod, caminho)
        except Exception as e:  # noqa: BLE001 — modelo incompleto: avisa sem derrubar a janela
            self.log(f"Não foi possível gravar {caminho}: {e}")
            return False
        self.cfg.setValue("pasta", str(Path(caminho).parent))
        self.log(f"Exportado para o CAESAR II (neutro) {caminho}" + "".join("\n  aviso: " + a for a in avisos))
        return True

    def _pode_descartar(self):
        if not self.sujo or self.fora_da_tela:
            return True
        r = QMessageBox.question(self, NOME, "Salvar as alterações do projeto?",
                                 QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel)
        if r == QMessageBox.Save:
            return self.salvar()
        return r == QMessageBox.Discard

    # ------------------------------------------------------------------ desfazer / refazer
    def historico_zerar(self):
        import copy
        self._hist, self._hist_pos, self._restaurando = [copy.deepcopy(self.mod)], 0, False

    def _guardar(self):
        import copy
        if getattr(self, "_restaurando", False) or self.mod is None or not hasattr(self, "_hist"):
            return
        del self._hist[self._hist_pos + 1:]
        self._hist.append(copy.deepcopy(self.mod))
        if len(self._hist) > 60:                     # guarda as 60 últimas alterações
            self._hist.pop(0)
        self._hist_pos = len(self._hist) - 1

    def desfazer(self, passo=-1):
        import copy
        if self.mod is None or not hasattr(self, "_hist"):
            return False
        k = self._hist_pos + passo
        if not 0 <= k < len(self._hist):
            return False
        self._hist_pos = k
        self._restaurando = True
        try:
            self.mod = copy.deepcopy(self._hist[k])
            self.entrada.carregar(self.mod, min(self.entrada.i, len(self.mod.elementos) - 1))
            self._mudou()
        finally:
            self._restaurando = False
        self.statusBar().showMessage("Desfeito" if passo < 0 else "Refeito")
        return True

    def refazer(self):
        return self.desfazer(+1)

    def _igual_ao_guardado(self):
        """o modelo é o mesmo do último passo do histórico? (gravar a entrada sem mudar nada — navegar, verificar,
        salvar — não pode sujar o projeto nem apagar os resultados)"""
        import pickle
        if getattr(self, "_restaurando", False) or self.mod is None or not getattr(self, "_hist", None):
            return False
        try:
            return pickle.dumps(self.mod) == pickle.dumps(self._hist[self._hist_pos])
        except Exception:  # noqa: BLE001 — não deu para comparar: trata como mudança
            return False

    def _mudou(self):
        if self._igual_ao_guardado():
            return
        self._guardar()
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

    def verificar(self):
        """Verificar erros (Error Check do CAESAR): o que impede rodar, no registro e na barra de estado"""
        if self.mod is None:
            return []
        self.entrada._gravar()
        erros = PJ.preparar(self.mod)
        self.entrada.reexibir()                 # E a frio vazio → o do material, já na tela
        msg = f"Verificação: {len(erros)} erro(s)" if erros else "Verificação: sem erros — pode rodar (F5)"
        self.log(msg + ("".join("\n  " + x for x in erros)))
        self.statusBar().showMessage(msg)
        self.abas_baixo.setCurrentWidget(self.txt_log)
        return erros

    def editar_casos(self):
        if self.mod is None:
            return
        from interface.casos_ui import EditorCasos
        d = EditorCasos(self.mod, self)
        if d.exec():
            self.resultados = {}
            self._listar_casos()
            self._guardar()
            self.sujo = True
            self._titulo()
            self.log(f"{len(self.mod.casos)} casos de carga.")
