"""Arranjo da janela no jeito do CAESAR II (Piping Input): vista 3D no centro, formulário do elemento à esquerda,
dados auxiliares em abas à direita, embaixo Lista / Casos / Resultados / Mensagens, e barra de ferramentas com
arquivo, navegação de elementos (◀ ▶ Continuar Dividir Excluir Localizar), Casos (F4), Rodar (F5) e vistas."""
from __future__ import annotations

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QAction
from PySide6.QtWidgets import (QComboBox, QDockWidget, QHBoxLayout, QInputDialog, QLabel, QPlainTextEdit,
                               QPushButton, QTabWidget, QToolBar, QVBoxLayout, QWidget)

from interface.tabelas import _tabela


def _doca(j, titulo, nome, w, lado):
    d = QDockWidget(titulo, j)
    d.setObjectName(nome)
    d.setWidget(w)
    d.setFeatures(QDockWidget.DockWidgetMovable | QDockWidget.DockWidgetFloatable)
    j.addDockWidget(lado, d)
    return d


def montar(j):
    """cria os widgets da janela j (atributos usados pelo resto do programa e pelos testes)"""
    from interface.entrada import Entrada
    from interface.vista3d import Vista3D
    j.vista = Vista3D(j, fora_da_tela=j.fora_da_tela)
    j.vista.noEscolhido.connect(j._no_da_vista)
    j.setCentralWidget(j.vista)

    j.lb_modelo = QLabel("Arquivo › Novo projeto (Ctrl+N) para entrar os dados como no CAESAR, ou Arquivo › "
                         "Abrir (.pfm, .C2, .CII, _INPUT.TXT ou .pcf).")
    j.lb_modelo.setWordWrap(True)
    j.entrada = Entrada(j)
    j.entrada.mudou.connect(j._mudou)
    j.entrada.elementoEscolhido.connect(lambda no: j.vista.escolher_no(no) if j.vista.mod else None)
    esq = QWidget()
    ve = QVBoxLayout(esq)
    ve.setContentsMargins(2, 2, 2, 2)
    ve.addWidget(j.lb_modelo)
    ve.addWidget(j.entrada, 1)
    j.doca_entrada = _doca(j, "Entrada de dados — elemento", "doca_entrada", esq, Qt.LeftDockWidgetArea)
    j.doca_aux = _doca(j, "Dados auxiliares", "doca_aux", j.entrada.abas_aux, Qt.RightDockWidgetArea)

    j.tab_casos = _tabela(["Nº", "Tipo", "Definição", "Pior tensão (%)", "Nó", "Tensão (MPa)", "Admissível (MPa)"])
    j.tab_casos.itemSelectionChanged.connect(j._caso_escolhido)
    pg_casos = QWidget()
    vc = QVBoxLayout(pg_casos)
    vc.setContentsMargins(2, 2, 2, 2)
    vc.addWidget(j.tab_casos, 1)
    b = QPushButton("Editar casos de carga… (F4)")
    b.clicked.connect(j.editar_casos)
    vc.addWidget(b, 0, Qt.AlignLeft)

    j.cb_caso = QComboBox()
    j.cb_caso.currentIndexChanged.connect(lambda *_: j._mostrar_caso())
    j.tab_u = _tabela(["Nó", "DX (mm)", "DY (mm)", "DZ (mm)", "RX (°)", "RY (°)", "RZ (°)"])
    j.tab_r = _tabela(["Nó", "Tipo", "FX (N)", "FY (N)", "FZ (N)", "MX (N·m)", "MY (N·m)", "MZ (N·m)"])
    j.tab_s = _tabela(["Trecho", "Nó", "Tensão (MPa)", "Admissível (MPa)", "%", "SIF in", "SIF out"])
    j.tab_u.itemSelectionChanged.connect(j._no_da_tabela)
    res = QWidget()
    vr = QVBoxLayout(res)
    vr.setContentsMargins(2, 2, 2, 2)
    h = QHBoxLayout()
    h.addWidget(QLabel("Caso:"))
    h.addWidget(j.cb_caso, 1)
    vr.addLayout(h)
    j.abas_res = QTabWidget()
    for t, n in ((j.tab_u, "Deslocamentos"), (j.tab_r, "Reações"), (j.tab_s, "Tensões")):
        j.abas_res.addTab(t, n)
    vr.addWidget(j.abas_res, 1)

    j.txt_log = QPlainTextEdit(readOnly=True)
    j.txt_log.setMaximumBlockCount(2000)
    j.abas_baixo = QTabWidget()
    j.abas_baixo.setTabPosition(QTabWidget.South)
    for w, n in ((j.entrada.lista, "Lista de elementos"), (pg_casos, "Casos de carga"), (res, "Resultados"),
                 (j.txt_log, "Mensagens")):
        j.abas_baixo.addTab(w, n)
    j.abas_baixo.setCurrentWidget(j.txt_log)
    j.doca_baixo = _doca(j, "Lista, casos e resultados", "doca_baixo", j.abas_baixo, Qt.BottomDockWidgetArea)
    j.setCorner(Qt.BottomLeftCorner, Qt.LeftDockWidgetArea)
    j.setCorner(Qt.BottomRightCorner, Qt.RightDockWidgetArea)

    def tamanhos():                                      # depois de mostrar: o 3D fica com o maior espaço
        j.resizeDocks([j.doca_entrada, j.doca_aux], [460, 380], Qt.Horizontal)
        j.resizeDocks([j.doca_baixo], [230], Qt.Vertical)
    tamanhos()
    QTimer.singleShot(0, tamanhos)
    _barra(j)


def _acao(j, texto, dica, f, atalho=None):
    a = QAction(texto, j, triggered=f)
    a.setToolTip(dica + (f" ({atalho})" if atalho else ""))
    if atalho:
        a.setShortcut(atalho)
    return a


def _barra(j):
    e = j.entrada
    tb = QToolBar("Ferramentas", j)
    tb.setObjectName("barra")
    tb.setToolButtonStyle(Qt.ToolButtonTextOnly)
    j.addToolBar(Qt.TopToolBarArea, tb)
    tb.addActions([_acao(j, "Novo", "Novo projeto", j.novo_projeto), _acao(j, "Abrir", "Abrir modelo", j._escolher),
                   j.ac_salvar])
    tb.addSeparator()
    j.ac_elem = [_acao(j, "◀ Anterior", "Elemento anterior", lambda: e.ir(e.i - 1), "Ctrl+PgUp"),
                 _acao(j, "Próximo ▶", "Próximo elemento", lambda: e.ir(e.i + 1), "Ctrl+PgDown"),
                 _acao(j, "Continuar", "Novo elemento depois deste, herdando tudo", e.continuar, "Ctrl+Return"),
                 _acao(j, "Dividir", "Divide o elemento em dois (nó no meio)", e.dividir),
                 _acao(j, "Excluir", "Exclui o elemento", e.excluir),
                 _acao(j, "Localizar nó…", "Vai para o elemento de um nó", lambda: localizar(j), "Ctrl+F")]
    tb.addActions(j.ac_elem)
    j.menu_editar.addActions(j.ac_elem)
    tb.addSeparator()
    tb.addActions([j.ac_casos, j.ac_rodar])
    tb.addSeparator()
    for nome, rot in (("iso", "Iso"), ("frente", "Frente"), ("topo", "Topo"), ("lateral", "Lateral")):
        tb.addAction(_acao(j, rot, f"Vista {rot.lower()}", lambda *_, n=nome: j.vista.vista(n)))
    for a in j.ac_elem:
        a.setEnabled(False)


def localizar(j, no=None):
    if j.mod is None:
        return False
    if no is None:
        no, ok = QInputDialog.getInt(j, "Localizar nó", "Nó:", 10, 1, 999999)
        if not ok:
            return False
    achou = j.entrada.localizar(no)
    j.log(f"nó {no}: " + ("elemento mostrado." if achou else "não existe no modelo."))
    return achou
