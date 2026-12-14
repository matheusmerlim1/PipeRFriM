"""Configurações (engrenagem no canto superior direito): cor do programa (branco, cinza ou preto — janela e fundo do
3D), cor própria de cada pedaço (config_cores), procurar atualização ao abrir e números dos nós no 3D. Ficam
gravadas (QSettings) e valem na próxima abertura."""
from __future__ import annotations

from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFormLayout,
                               QStyleFactory, QWidget)

TEMAS = {"branco": "Branco (claro)", "cinza": "Cinza", "preto": "Preto (escuro)"}
CORES = {   # janela, base (campos), texto, botão, realce
    "branco": ("#f0f0f0", "#ffffff", "#000000", "#e8e8e8", "#3a7bd5"),
    "cinza": ("#b9bcc0", "#e4e6e8", "#000000", "#c8cbcf", "#2f6fbf"),
    "preto": ("#202226", "#121315", "#e8e8e8", "#2c2f34", "#4a8fe0"),
}


def paleta(tema: str) -> QPalette:
    jan, base, txt, bot, realce = CORES.get(tema, CORES["branco"])
    p = QPalette()
    for papel, cor in ((QPalette.Window, jan), (QPalette.Base, base), (QPalette.AlternateBase, jan),
                       (QPalette.WindowText, txt), (QPalette.Text, txt), (QPalette.ButtonText, txt),
                       (QPalette.Button, bot), (QPalette.Highlight, realce), (QPalette.ToolTipBase, base),
                       (QPalette.ToolTipText, txt), (QPalette.PlaceholderText, "#808080")):
        p.setColor(papel, QColor(cor))
    p.setColor(QPalette.HighlightedText, QColor("#ffffff"))
    p.setColor(QPalette.Disabled, QPalette.Text, QColor("#7a7a7a"))
    p.setColor(QPalette.Disabled, QPalette.WindowText, QColor("#7a7a7a"))
    p.setColor(QPalette.Disabled, QPalette.ButtonText, QColor("#7a7a7a"))
    return p


def tema_atual(j) -> str:
    t = str(j.cfg.value("tema", "branco"))
    return t if t in TEMAS else "branco"


def aplicar(j, tema: str | None = None, cores: dict | None = None):
    """tema (app inteiro + fundo do 3D) e, por cima, a cor própria de cada pedaço (config_cores; None = as gravadas)"""
    from interface.config_cores import aplicar_cores
    tema = tema or tema_atual(j)
    app = QApplication.instance()
    if "Fusion" in QStyleFactory.keys():
        app.setStyle("Fusion")
    app.setPalette(paleta(tema))
    j.vista.fundo(tema)
    repolir(j)
    aplicar_cores(j, cores)
    j.vista.ck_nos.setChecked(j.cfg.value("nos_3d", False, type=bool))


def repolir(j):
    """widget com folha de estilo própria (abas auxiliares, barra de estado…) guarda a paleta da hora em que foi
    criado — com o Windows no modo escuro ficava escuro no tema claro. Regravar a folha força pegar a paleta atual."""
    for w in [j, *j.findChildren(QWidget)]:
        ss = w.styleSheet()
        if ss:
            w.setStyleSheet("")
            w.setStyleSheet(ss)


class Configuracoes(QDialog):
    def __init__(self, j):
        super().__init__(j)
        self.j = j
        self.setWindowTitle("Configurações")
        f = QFormLayout(self)
        self.cb_tema = QComboBox()
        for k, rot in TEMAS.items():
            self.cb_tema.addItem(rot, k)
        self.cb_tema.setCurrentIndex(list(TEMAS).index(tema_atual(j)))
        self.cb_tema.currentIndexChanged.connect(lambda *_: self._previa())
        self.ck_atual = QCheckBox("Procurar versão nova ao abrir")
        self.ck_atual.setChecked(j.cfg.value("procurar_atualizacao", True, type=bool))
        self.ck_nos = QCheckBox("Mostrar os números dos nós no 3D")
        self.ck_nos.setChecked(j.cfg.value("nos_3d", False, type=bool))
        f.addRow("Cor do programa:", self.cb_tema)
        f.addRow(self.ck_atual)
        f.addRow(self.ck_nos)
        from interface.config_cores import GrupoCores
        self.gr_cores = GrupoCores(j, lambda *_: self._previa())
        f.addRow(self.gr_cores)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        f.addRow(bb)

    def _previa(self):
        aplicar(self.j, self.cb_tema.currentData(), self.gr_cores.cores)

    def accept(self):
        from interface.config_cores import gravar
        c = self.j.cfg
        gravar(self.j, self.gr_cores.cores)
        c.setValue("tema", self.cb_tema.currentData())
        c.setValue("procurar_atualizacao", self.ck_atual.isChecked())
        c.setValue("nos_3d", self.ck_nos.isChecked())
        aplicar(self.j)
        super().accept()

    def reject(self):
        aplicar(self.j)                                  # desfaz a prévia
        super().reject()
