"""Cor de cada pedaço do programa (Configurações › Cores por parte): menus e barras, painel de entrada, painel auxiliar,
lista/resultados, fundo do 3D e barra de estado. Cada um pode ter cor própria, gravada em QSettings como cor/<chave>;
vazio = segue o tema (branco/cinza/preto). Aplicada por cima do tema, em config_ui.aplicar."""
from __future__ import annotations

from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import (QApplication, QColorDialog, QGridLayout, QGroupBox, QHBoxLayout, QLabel, QPushButton, QToolBar,
                               QWidget)

PARTES = {   # chave → rótulo no diálogo
    "menus": "Menus e barras de ferramentas",
    "entrada": "Painel de entrada",
    "auxiliar": "Painel auxiliar (abas à direita da entrada)",
    "baixo": "Lista, casos e resultados",
    "fundo_3d": "Fundo do 3D (embaixo)",
    "fundo_3d_cima": "Fundo do 3D (em cima, degradê)",
    "estado": "Barra de estado",
}
ESTADO_PADRAO = "#7cb342"                           # barra de estado verde, texto branco (como no CAESAR)


def _estilo_estado(cor: str) -> str:
    return f"QStatusBar#barra_estado {{background:{cor}; color:{texto_para(QColor(cor)).name()};}}"


def escura(c: QColor) -> bool:
    return (0.299 * c.redF() + 0.587 * c.greenF() + 0.114 * c.blueF()) < 0.5


def texto_para(c: QColor) -> QColor:
    return QColor("#ffffff") if escura(c) else QColor("#000000")


def paleta_de(cor) -> QPalette:
    """paleta de um pedaço a partir de uma cor: janela = cor, campos um pouco mais claros (ou mais escuros, se a cor
    for escura), botões perto da cor, texto preto ou branco conforme a luminância"""
    from PySide6.QtWidgets import QApplication
    c = QColor(cor)
    esc = escura(c)
    base = c.darker(125) if esc else c.lighter(112)
    if base == c:                                   # branco puro: lighter não muda
        base = QColor("#ffffff")
    bot = c.lighter(125) if esc else c.darker(106)
    txt = texto_para(c)
    p = QPalette(QApplication.instance().palette())
    for papel, v in ((QPalette.Window, c), (QPalette.AlternateBase, c), (QPalette.Base, base),
                     (QPalette.Button, bot), (QPalette.WindowText, txt), (QPalette.Text, texto_para(base)),
                     (QPalette.ButtonText, texto_para(bot)), (QPalette.ToolTipBase, base),
                     (QPalette.ToolTipText, texto_para(base))):
        p.setColor(QPalette.Active, papel, v)
        p.setColor(QPalette.Inactive, papel, v)
        if papel not in (QPalette.WindowText, QPalette.Text, QPalette.ButtonText):
            p.setColor(QPalette.Disabled, papel, v)
    return p


def lidas(j) -> dict:
    """cores gravadas (chave → '#rrggbb' ou '' = segue o tema)"""
    return {k: str(j.cfg.value(f"cor/{k}", "") or "") for k in PARTES}


def gravar(j, cores: dict):
    for k in PARTES:
        v = cores.get(k) or ""
        if v:
            j.cfg.setValue(f"cor/{k}", QColor(v).name())
        else:
            j.cfg.remove(f"cor/{k}")


def widgets(j, chave) -> list:
    if chave == "menus":
        return [j.menuBar(), *j.findChildren(QToolBar)]
    if chave == "entrada":
        return [j.doca_entrada.widget()]
    if chave == "auxiliar":
        return [j.entrada.abas_aux]
    if chave == "baixo":
        return [j.abas_baixo]
    return []


def _pintar(w: QWidget, cor: str):
    if cor:
        if not w.property("_cor_autofill_orig_set"):
            w.setProperty("_cor_autofill_orig", w.autoFillBackground())
            w.setProperty("_cor_autofill_orig_set", True)
        w.setPalette(paleta_de(cor))
        w.setAutoFillBackground(True)
    else:
        w.setPalette(QApplication.palette())        # a do tema ATUAL (QPalette() congelava a de quando foi criado)
        if w.property("_cor_autofill_orig_set"):
            w.setAutoFillBackground(bool(w.property("_cor_autofill_orig")))


def aplicar_cores(j, cores: dict | None = None):
    """aplica as cores próprias por cima do tema (o tema já tem de estar aplicado). Ordem: entrada antes do auxiliar,
    que fica dentro dela e pode ter cor própria."""
    cores = dict(lidas(j) if cores is None else cores)
    cores["auxiliar"] = cores.get("auxiliar") or cores.get("entrada") or ""   # tem folha de estilo: não herda sozinho
    ordem = ("menus", "entrada", "auxiliar", "baixo")
    for k in ordem:                                 # primeiro desfaz tudo (para herdar de novo do tema)…
        for w in widgets(j, k):
            _pintar(w, "")
    for k in ordem:                                 # …depois pinta, de fora para dentro
        if cores.get(k):
            for w in widgets(j, k):
                _pintar(w, cores[k])
    baixo, cima = cores.get("fundo_3d") or "", cores.get("fundo_3d_cima") or ""
    if baixo or cima:
        v = j.vista
        ref = QColor(baixo or cima)
        v.pl.set_background(QColor(baixo or cima).name(), top=QColor(cima).name() if cima else None)
        v.cor_texto = texto_para(ref).name()
        if v.malha is not None:
            v.desenhar()
    j.statusBar().setStyleSheet(_estilo_estado(cores.get("estado") or ESTADO_PADRAO))


class GrupoCores(QGroupBox):
    """'Cores por parte' do diálogo de Configurações: um botão com a amostra da cor (abre o seletor) e 'Padrão'
    (volta a seguir o tema) por pedaço. mudou(cores) é chamado a cada troca, para a prévia."""

    def __init__(self, j, mudou):
        super().__init__("Cores por parte (vazio = segue a cor do programa)")
        self.j, self._mudou = j, mudou
        self.cores = lidas(j)
        self.botoes = {}
        g = QGridLayout(self)
        for r, (k, rot) in enumerate(PARTES.items()):
            bt = QPushButton()
            bt.setMinimumWidth(110)
            bt.clicked.connect(lambda _=False, k=k: self._escolher(k))
            pad = QPushButton("Padrão")
            pad.setToolTip("Sem cor própria: segue a cor do programa")
            pad.clicked.connect(lambda _=False, k=k: self.definir(k, ""))
            g.addWidget(QLabel(rot + ":"), r, 0)
            h = QHBoxLayout()
            h.addWidget(bt)
            h.addWidget(pad)
            g.addLayout(h, r, 1)
            self.botoes[k] = bt
            self._amostra(k)

    def _amostra(self, k):
        bt, v = self.botoes[k], self.cores.get(k) or ""
        if v:
            c = QColor(v)
            bt.setText(c.name())
            bt.setStyleSheet(f"QPushButton {{background:{c.name()}; color:{texto_para(c).name()};}}")
        else:
            bt.setText("(do tema)")
            bt.setStyleSheet("")

    def _escolher(self, k):
        ini = QColor(self.cores.get(k) or (ESTADO_PADRAO if k == "estado" else "#ffffff"))
        c = QColorDialog.getColor(ini, self, PARTES[k])
        if c.isValid():
            self.definir(k, c.name())

    def definir(self, k, cor: str):
        self.cores[k] = QColor(cor).name() if cor else ""
        self._amostra(k)
        self._mudou(dict(self.cores))
