"""Arranjo da janela no jeito do CAESAR II (Classic Piping Input): à esquerda a barra vertical de navegação pelos
elementos e o formulário em 3 colunas (dados do elemento | caixas de marcar + material | abas verticais dos auxiliares);
à direita a vista 3D com a barra vertical de vistas; em cima arquivo/análise e a engrenagem de configurações no canto;
embaixo Lista / Casos / Resultados / Mensagens e a barra de estado verde."""
from __future__ import annotations

from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtGui import QAction
from PySide6.QtWidgets import (QComboBox, QDockWidget, QHBoxLayout, QInputDialog, QLabel, QPlainTextEdit,
                               QPushButton, QTabWidget, QToolBar, QToolButton, QVBoxLayout, QWidget)

from interface.icones import icone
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

    j.lb_modelo = QLabel()                              # nome do modelo: fica na barra de estado (canto direito)
    j.entrada = Entrada(j)
    j.entrada.mudou.connect(j._mudou)
    j.entrada.elementoEscolhido.connect(lambda no: j.vista.escolher_no(no) if j.vista.mod else None)
    esq = QWidget()
    ve = QVBoxLayout(esq)
    ve.setContentsMargins(2, 2, 2, 2)
    ve.addWidget(j.entrada, 1)
    j.doca_entrada = _doca(j, "Entrada de dados da tubulação", "doca_entrada", esq, Qt.LeftDockWidgetArea)
    j.doca_entrada.setTitleBarWidget(QWidget())         # sem a faixa de título (pedido 14/dez)

    j.tab_casos = _tabela(["Nº", "Tipo", "Definição", "Pior tensão (%)", "Nó", "Tensão (MPa)", "Admissível (MPa)"])
    j.tab_casos.itemSelectionChanged.connect(j._caso_escolhido)
    pg_casos = QWidget()
    vc = QVBoxLayout(pg_casos)
    vc.setContentsMargins(2, 2, 2, 2)
    vc.addWidget(j.tab_casos, 1)
    b = QPushButton(icone("casos"), "Editar casos de carga… (F4)")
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
    j.abas_res.setTabToolTip(1, "Carga do tubo NO SUPORTE (mesma convenção do relatório de restrições do CAESAR):\n"
                                "apoio +Y segurando o peso mostra FY negativo")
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

    def tamanhos():                                      # depois de mostrar: formulário largo como no CAESAR
        j.resizeDocks([j.doca_entrada], [max(900, int(j.width() * 0.55))], Qt.Horizontal)
        j.resizeDocks([j.doca_baixo], [190], Qt.Vertical)
    tamanhos()
    QTimer.singleShot(0, tamanhos)
    _barras(j)
    sb = j.statusBar()
    sb.setObjectName("barra_estado")
    sb.setStyleSheet("QStatusBar#barra_estado {background:#7cb342; color:white;}")
    sb.showMessage("Pronto")
    j.lb_modelo.setStyleSheet("color:white; padding-right:8px;")
    sb.addPermanentWidget(j.lb_modelo)


def _acao(j, ic, texto, dica, f, atalho=None):
    a = QAction(icone(ic), texto, j)
    a.triggered.connect(f)
    a.setToolTip(dica + (f" ({atalho})" if atalho else ""))
    if atalho:
        a.setShortcut(atalho)
    return a


def _barra(j, nome, lado):
    tb = QToolBar(nome, j)
    tb.setObjectName(nome)
    tb.setIconSize(QSize(22, 22))
    tb.setToolButtonStyle(Qt.ToolButtonIconOnly)
    j.addToolBar(lado, tb)
    return tb


def _barras_grupo(j, lado, grupos):
    """cada grupo de ícones é uma barra própria (alça para arrastar e reorganizar, como no CAESAR)"""
    for nome, acoes in grupos:
        _barra(j, nome, lado).addActions(acoes)


def _marcar(j, ic, rot, w):
    """ação liga/desliga ligada a uma caixa de marcar da vista 3D"""
    a = _acao(j, ic, rot, rot, lambda *_: None)
    a.setCheckable(True)
    a.setChecked(w.isChecked())
    a.toggled.connect(w.setChecked)
    w.toggled.connect(a.setChecked)
    return a


def _barras(j):
    """barras com os grupos do CAESAR II (Classic Piping Input), numa linha só em cima, encostadas à esquerda:
    arquivo, lista/verificar/casos/rodar, zoom, mouse, modo de desenho, 6 vistas + isométrica, o que mostrar no 3D; à esquerda: lista, navegação, edição e atalhos dos componentes;
    à direita: operações em bloco, temperatura/pressão em vários elementos, atalhos das cargas e o que colorir"""
    from interface import barra_caesar as BC
    from interface import ferramentas_ui as F
    e, v = j.entrada, j.vista
    for a, ic in ((j.ac_novo, "novo"), (j.ac_abrir, "abrir"), (j.ac_salvar, "salvar"), (j.ac_casos, "casos"),
                  (j.ac_rodar, "rodar")):
        a.setIcon(icone(ic))
    A = lambda ic, rot, f, atalho=None, dica=None: _acao(j, ic, rot, dica or rot, f, atalho)  # noqa: E731

    j.ac_lista = A("lista", "Lista de elementos", lambda *_: j.abas_baixo.setCurrentWidget(e.lista))
    j.ac_verificar = A("verificar", "Verificar erros", lambda *_: j.verificar(), dica="Verificar erros do modelo")
    j.ac_verificar.setEnabled(False)
    topo = BC.montar(j, A, lambda nome: _barra(j, nome, Qt.TopToolBarArea))
    _barras_grupo(j, Qt.TopToolBarArea, [
        ("Zoom", [A("zoom_mais", "Aproximar", lambda *_: v.zoom(1.25)), A("zoom_menos", "Afastar", lambda *_: v.zoom(0.8)),
                  A("enquadrar", "Enquadrar", lambda *_: v.vista("enquadrar"), dica="Enquadrar o modelo")]),
        ("Mouse", [A("orbitar", "Orbitar", lambda *_: v.mouse("orbitar"), dica="Mouse: girar o modelo"),
                   A("mover", "Mover", lambda *_: v.mouse("mover"), dica="Mouse: arrastar o modelo")]),
        ("Desenho", [A(ic, rot, lambda *_, m=m: v.mudar_estilo(m), dica=f"Desenho: {rot}")
                     for ic, rot, m in (("solido", "Sólido", "solido"), ("translucido", "Translúcido", "translucido"),
                                        ("aramado", "Aramado", "aramado"), ("linha_centro", "Linha de centro", "linha"))]),
        ("Vistas", [A(ic, rot, lambda *_, n=n: v.vista(n), dica=f"Vista {rot.lower()}")
                    for ic, rot, n in (("frente", "Frente", "frente"), ("tras", "Trás", "tras"), ("topo", "Topo", "topo"),
                                       ("baixo", "Baixo", "baixo"), ("esquerda", "Esquerda", "esquerda"),
                                       ("direita", "Direita", "lateral"), ("iso", "Isométrica", "iso"))])])

    _barras_grupo(j, Qt.TopToolBarArea, [
        ("Exibição", [_marcar(j, "restricoes", "Restrições", v.ck_apoios),
                      _marcar(j, "suportes", "Suportes 3D (desenho)", v.ck_suportes), _marcar(j, "nos", "Números dos nós", v.ck_nos),
                      _marcar(j, "comprimentos", "Comprimentos", v.ck_comp), _marcar(j, "tes", "Tês/SIF", v.ck_tes)]),
        ("Localizar", [A("localizar", "Localizar nó…", lambda *_: localizar(j)),
                       A("atualizar", "Redesenhar", lambda *_: j._redesenhar(reset=True))])])

    nav_ = [A("primeiro", "Primeiro", lambda *_: e.ir(0), "Ctrl+Home"),
            A("anterior", "◀ Anterior", lambda *_: e.ir(e.i - 1), "Ctrl+PgUp"),
            A("proximo", "Próximo ▶", lambda *_: e.ir(e.i + 1), "Ctrl+PgDown"),
            A("ultimo", "Último", lambda *_: e.ir(len(e.mod.elementos) - 1), "Ctrl+End"),
            A("localizar", "Localizar nó…", lambda *_: localizar(j), "Ctrl+F"),
            A("continuar", "Continuar", lambda *_: e.continuar(), "Ctrl+Return",
              "Novo elemento depois deste, herdando tudo"),
            A("desfazer", "Desfazer", lambda *_: j.desfazer(), "Ctrl+Z"),
            A("refazer", "Refazer", lambda *_: j.refazer(), "Ctrl+Y")]
    edi = [A("notas", "Notas do projeto…", lambda *_: F.notas(j)),
           A("dividir", "Dividir", lambda *_: e.dividir(), dica="Divide o elemento em dois (nó no meio)"),
           A("duplicar", "Duplicar trecho…", lambda *_: F.duplicar(j)),
           A("distancia", "Distância entre nós…", lambda *_: F.distancia(j))]
    nos = [A("coordenadas", "Coordenadas globais…", lambda *_: F.coordenadas(j)),
           A("renumerar", "Renumerar nós…", lambda *_: F.renumerar(j)),
           A("incremento", "Incremento de nós…", lambda *_: F.incremento(j)),
           A("fechar_laco", "Fechar laço…", lambda *_: F.fechar_laco(j))]
    comp = [A(ic, rot, lambda *_, c=c: F.auxiliar(j, c), dica=f"{rot} neste elemento")
            for ic, rot, c in (("curva", "Curva", "curva"), ("te", "SIFs e tês", "sif"), ("rigido", "Rígido", "rigido"),
                               ("junta", "Junta de expansão", "junta"), ("redutor", "Redutor", "redutor"))]
    fim = [A("excluir", "Excluir", lambda *_: e.excluir(), dica="Exclui o elemento"),
           A("linha_ant", "Linha anterior", lambda *_: e.ir_linha(-1), dica="Início da linha anterior"),
           A("linha_prox", "Próxima linha", lambda *_: e.ir_linha(+1), dica="Início da próxima linha")]
    _barras_grupo(j, Qt.LeftToolBarArea, [("Lista", [j.ac_lista]), ("Navegação", nav_), ("Edição", edi),
                                          ("Nós", nos), ("Componentes", comp), ("Elemento", fim)])

    bloco = [A("girar", "Girar trecho…", lambda *_: F.girar(j)), A("duplicar", "Duplicar trecho…", lambda *_: F.duplicar(j)),
             A("excluir", "Excluir trecho…", lambda *_: F.excluir(j)),
             A("renumerar", "Renumerar trecho…", lambda *_: F.renumerar(j))]
    tp = [A("temperatura", "Temperatura em vários elementos…", lambda *_: F.temperatura_pressao(j, "T")),
          A("pressao", "Pressão em vários elementos…", lambda *_: F.temperatura_pressao(j, "P"))]
    cargas = [A(ic, rot, lambda *_, c=c: F.auxiliar(j, c), dica=f"{rot} neste elemento")
              for ic, rot, c in (("restricoes", "Restrições", "rest"), ("molas", "Suportes de mola", "mola"),
                                 ("desloc", "Deslocamentos", "desloc"), ("forcas", "Forças/momentos", "forcas"),
                                 ("uniformes", "Cargas uniformes", "unif"))]
    cargas.insert(1, A("suporte_pronto", "Suporte pronto…", lambda *_: F.suporte_pronto(j),
                       dica="Põe um suporte da biblioteca (sapata, guia, batente, U-bolt, tirante, mola…) no nó"))
    cores = [A(ic, rot, lambda *_, k=k: v.cb_modo.setCurrentIndex(k), dica=f"Mostrar: {rot}")
             for k, (ic, rot) in enumerate((("modelo", "Modelo"), ("deformada", "Deformada"), ("tensoes", "Tensões (% adm.)")))]
    _barras_grupo(j, Qt.RightToolBarArea, [("Bloco", bloco), ("Temperatura e pressão", tp), ("Cargas", cargas),
                                           ("Resultados no 3D", cores)])

    j.ac_elem = nav_ + edi + nos + comp + fim + bloco + tp + cargas + topo
    j.ac_globais = nos + [edi[0]]
    j.menu_editar.addActions(nav_ + edi + nos + fim)
    j.menu_editar.addSeparator()
    j.menu_editar.addActions(bloco + tp)
    for a in j.ac_elem:
        a.setEnabled(False)
    j.ac_exibir = [a for tb in j.findChildren(QToolBar) if tb.objectName() in ("Vistas", "Exibição", "Desenho")
                   for a in tb.actions()]
    BC.menus(j)

    eng = QToolButton(j)
    eng.setIcon(icone("engrenagem"))
    eng.setIconSize(QSize(20, 20))
    eng.setAutoRaise(True)
    eng.setToolTip("Configurações")
    eng.clicked.connect(j.configuracoes)
    j.bt_config = eng
    j.menuBar().setCornerWidget(eng, Qt.TopRightCorner)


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
