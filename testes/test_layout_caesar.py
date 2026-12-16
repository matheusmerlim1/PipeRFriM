"""Janela no jeito do CAESAR: 3D no centro, docas (entrada, auxiliares, lista/casos/resultados/mensagens), barra de
ferramentas com navegação, Dividir, Localizar nó e vistas (sem tela: QT_QPA_PLATFORM=offscreen)."""
import os

import numpy as np
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
QtW = pytest.importorskip("PySide6.QtWidgets")


def _janela(tmp_path):
    from interface import app as mod_app
    QtW.QApplication.instance() or QtW.QApplication([])
    j = mod_app.Janela(fora_da_tela=True)
    j.novo_projeto(str(tmp_path / "p"))
    return j


def test_barras_na_posicao_do_caesar(tmp_path):
    from PySide6.QtCore import Qt
    j = _janela(tmp_path)
    assert j.centralWidget() is j.vista
    assert {d.objectName() for d in j.findChildren(QtW.QDockWidget)} == {"doca_entrada", "doca_baixo"}
    barras = {b.objectName(): b for b in j.findChildren(QtW.QToolBar)}
    lado = {n: j.toolBarArea(b) for n, b in barras.items()}
    T, E, D = Qt.TopToolBarArea, Qt.LeftToolBarArea, Qt.RightToolBarArea
    assert lado == {"Arquivo": T, "Editar": T, "Imprimir": T, "Inserir elemento": T, "Desenho e resultados": T,
                    "Componentes do banco": T, "Ambiente": T, "Dinâmica e molas": T, "Análise": T, "Zoom": T, "Mouse": T, "Desenho": T, "Vistas": T, "Exibição": T,
                    "Localizar": T, "Lista": E, "Navegação": E, "Edição": E, "Nós": E, "Componentes": E,
                    "Elemento": E, "Bloco": D, "Temperatura e pressão": D, "Cargas": D, "Resultados no 3D": D}
    assert all(b.isMovable() for b in barras.values())                 # cada grupo se arrasta (como no CAESAR)
    quebras = [n for n, b in barras.items() if lado[n] == T and j.toolBarBreak(b)]
    assert quebras == ["Análise"]                                       # duas linhas, como o CAESAR
    txt = {n: [a.text() for a in b.actions() if a.text()] for n, b in barras.items()}
    assert txt["Arquivo"] == ["&Novo projeto…", "&Abrir modelo…", "&Salvar"]
    assert txt["Navegação"][:4] == ["Primeiro", "◀ Anterior", "Próximo ▶", "Último"]
    assert txt["Vistas"] == ["Frente", "Trás", "Topo", "Baixo", "Esquerda", "Direita", "Isométrica"]
    assert txt["Desenho"] == ["Sólido", "Translúcido", "Aramado", "Linha de centro"]
    assert txt["Análise"][:3] == ["Lista de elementos", "Rodar em lote", "&Casos de carga…"] and txt["Zoom"][:2] == ["Aproximar", "Afastar"]
    assert txt["Exibição"] == ["Restrições", "Suportes 3D (desenho)", "Números dos nós", "Comprimentos", "Tês/SIF"]
    assert {"Desfazer", "Refazer"} <= set(txt["Navegação"]) and "Fechar laço…" in txt["Nós"]
    assert "Girar trecho…" in txt["Bloco"] and "Suportes de mola" in txt["Cargas"] and "Suporte pronto…" in txt["Cargas"]
    j.entrada.dx.setText("3000"); j.entrada.dx.editingFinished.emit()
    j._redesenhar(reset=True)
    for est in ("translucido", "aramado", "linha", "solido"):
        j.vista.mudar_estilo(est)
        assert "tubo" in j.vista.pl.actors
    j.vista.ck_comp.setChecked(True)
    j.vista.zoom(1.25)
    assert all(not a.icon().isNull() for b in barras.values() for a in b.actions()
               if not isinstance(a, QtW.QWidgetAction))                            # todos com ícone
    assert all(a.isEnabled() for a in j.ac_elem)
    assert j.menuBar().cornerWidget(Qt.TopRightCorner) is j.bt_config               # engrenagem
    for n in ("frente", "topo", "lateral", "enquadrar", "iso"):
        j.vista.vista(n)
    assert np.allclose(j.vista.pl.camera.up, (0, 1, 0), atol=1e-6)
    assert j.entrada.abas_aux.tabPosition() == QtW.QTabWidget.West                 # abas verticais
    assert "sem erros" in j.statusBar().currentMessage() or j.verificar() is not None


def test_icones_e_logotipo():
    from interface.icones import NOMES, icone
    QtW.QApplication.instance() or QtW.QApplication([])
    assert all(not icone(n).isNull() for n in NOMES)
    from pathlib import Path
    r = Path(__file__).resolve().parents[1] / "interface" / "recursos"
    assert (r / "piperfrim.png").stat().st_size > 1000 and (r / "piperfrim.ico").stat().st_size > 1000


def test_temas_preto_cinza_branco(tmp_path):
    from PySide6.QtGui import QPalette
    from interface.config_ui import aplicar
    j = _janela(tmp_path)
    cores = {}
    for t in ("preto", "cinza", "branco"):
        aplicar(j, t)
        cores[t] = QtW.QApplication.instance().palette().color(QPalette.Window).lightness()
        assert j.vista.cor_texto == ("white" if t == "preto" else "black")
    assert cores["preto"] < cores["cinza"] < cores["branco"]


def test_navegar_por_linha_e_verificar(tmp_path):
    j = _janela(tmp_path)
    ent = j.entrada
    ent.dx.setText("1000"); ent.dx.editingFinished.emit()
    ent.continuar(); ent.continuar()
    ent.linha.setText("L-2"); ent.linha.editingFinished.emit()      # 3º elemento começa outra linha
    ent.ir(0)
    ent.ir_linha(+1)
    assert ent.i == 2
    ent.ir_linha(-1)
    assert ent.i == 0
    erros = j.verificar()                                            # 2º e 3º elementos sem comprimento
    assert erros and "erro" in j.statusBar().currentMessage()


def test_lista_auxiliares_dividir_localizar(tmp_path):
    from interface.janela_layout import localizar
    j = _janela(tmp_path)
    ent, mod = j.entrada, j.mod
    ent.dx.setText("3000"); ent.dx.editingFinished.emit()
    ent.continuar()
    ent.dz.setText("2000"); ent.dz.editingFinished.emit()
    assert ent.lista.rowCount() == 2 and ent.lista.item(1, 1).text() == "20" and ent.lista.item(1, 5).text() == "2000.0"
    # auxiliares: todas as abas sempre, em ordem alfabética (como o CAESAR); marcada = campos ligados e aba à frente
    abas = [ent.abas_aux.tabText(k) for k in range(ent.abas_aux.count())]
    assert abas == sorted(abas, key=str.lower) and len(abas) == 11
    ativa = lambda: [ent.abas_aux.tabText(k) for k in range(ent.abas_aux.count())  # noqa: E731
                     if ent.abas_aux.widget(k).widget().isEnabled()]
    ent.ck["rest"].setChecked(True)
    assert ent.abas_aux.tabText(ent.abas_aux.currentIndex()) == "Restrições"
    ent.ck["curva"].setChecked(True)
    assert ativa() == ["Curva", "Restrições"] and ent.abas_aux.tabText(ent.abas_aux.currentIndex()) == "Curva"
    ent.ck["curva"].setChecked(False)
    assert ativa() == ["Restrições"]
    assert "Rest" not in ent.lista.item(1, 10).text()     # restrição vazia: nada gravado
    ent.q["rest"].definir(1, 30, "GUI", folga="2")         # 2ª restrição pelo botão 2
    ent._gravar()
    r = [x for x in mod.restricoes if x.no == 30]
    assert len(r) == 1 and r[0].tipo == "GUI" and r[0].folga == 2.0
    # clicar na lista vai ao elemento
    ent.lista.setCurrentCell(0, 0)
    assert ent.i == 0 and ativa() == []
    # Dividir: 10→20 de 3000 vira 10→15 + 15→20 de 1500
    ent.dividir()
    assert [(e.de, e.para) for e in mod.elementos] == [(10, 15), (15, 20), (20, 30)]
    assert np.allclose(mod.elementos[0].d, [1500, 0, 0]) and np.allclose(mod.elementos[1].d, [1500, 0, 0])
    assert ent.lista.rowCount() == 3
    # Localizar nó
    assert localizar(j, 30) and ent.i == 2
    assert not localizar(j, 999)
    j._no_da_vista(15)                                          # clique no 3D leva o formulário ao elemento
    assert ent.i == 0


def test_dividir_recusa_curva(tmp_path):
    from piperan import projeto as PJ
    mod = PJ.novo("x")
    mod.elementos[0].d = np.array([1000.0, 0, 0])
    mod.elementos[0].rigido = 10.0
    with pytest.raises(ValueError):
        PJ.dividir(mod, 0)


def test_restricao_mantem_cnode_e_cossenos(tmp_path):
    """bug: gravar a tabela recriava a restrição e perdia nó de conexão e cossenos (vindos do .C2)"""
    from piperan.modelo import Restricao
    j = _janela(tmp_path)
    ent = j.entrada
    ent.dx.setText("3000"); ent.dx.editingFinished.emit()
    j.mod.restricoes.append(Restricao(20, "GUI", cnode=900, cos=(0.0, 0.0, 1.0), tag="G1", carga_fria=None))
    ent.ir(0)
    q = ent.q["rest"]
    assert q.cnode.text() == "900" and q.cos[2].text() == "1"
    q.folga.setText("3"); q.folga.editingFinished.emit()
    r = [x for x in j.mod.restricoes if x.no == 20][0]
    assert r.cnode == 900 and r.cos == (0.0, 0.0, 1.0) and r.folga == 3.0 and r.tag == "G1"


def test_admissiveis_sh_e_f_por_temperatura(tmp_path):
    j = _janela(tmp_path)
    ent = j.entrada
    ent.ck["adm"].setChecked(True)
    q = ent.q["adm"]
    q.sh[0].setText("137.9"); q.ff[0].setText("0.9"); q.sh[1].setText("120")
    q.sh[1].editingFinished.emit()
    a = j.mod.admissiveis[j.mod.elementos[0].aloc_ptr]
    assert a[1].Sh[0] == 137.9 and a[1].f == 0.9 and a[2].Sh[0] == 120 and a[2].f is None


def test_barra_de_cima_do_caesar(tmp_path):
    """recortar/copiar/colar, inserir antes/depois, salvar e verificar, exportar desenho, válvula; menus do CAESAR"""
    from interface import barra_caesar as BC
    j = _janela(tmp_path)
    ent = j.entrada
    ent.dx.setText("1000"); ent.dx.editingFinished.emit()
    ent.continuar()
    ent.dy.setText("500"); ent.dy.editingFinished.emit()
    ent.ir(0)
    assert BC.copiar(j) and BC.colar(j)
    els = j.mod.elementos
    assert len(els) == 3 and els[1].de == els[0].para and els[2].de == els[1].para       # colado em linha
    assert np.allclose(els[1].d, els[0].d)
    ent.ir(0)
    BC.inserir(j, depois=False)
    assert ent.i == 0 and j.mod.elementos[1].de == j.mod.elementos[0].para and not j.mod.elementos[0].d.any()
    BC.copiar(j, recortar=True)
    assert len(j.mod.elementos) == 3
    j.desfazer()
    assert len(j.mod.elementos) == 4
    ent.ir(1)
    BC.componente(j, "Válvula")
    assert ent.ck["rigido"].isChecked() and ent.nome.text() == "Válvula"
    png = tmp_path / "d.png"
    j._redesenhar(reset=True)
    assert BC.exportar(j, png) and png.stat().st_size > 500
    assert isinstance(BC.salvar_verificar(j), list)
    menus = [a.text().replace("&", "") for a in j.menuBar().actions()]
    assert menus[:5] == ["Arquivo", "Editar", "Modelo", "Ambiente", "Global"]
    assert menus.index("Opções") < menus.index("Exibir") < menus.index("Ferramentas") < menus.index("Ajuda")
    assert not j.ac_dinamica.isEnabled()                                   # ainda não disponível


def test_entrada_sem_titulo_nem_texto_de_ajuda(tmp_path):
    """pedido 14/dez: sem a faixa 'Entrada de dados da tubulação' nem o texto de ajuda em cima da entrada; o nome do
    modelo vai para a barra de estado"""
    j = _janela(tmp_path)
    assert j.doca_entrada.titleBarWidget() is not None                   # faixa de título trocada por widget vazio
    assert j.lb_modelo.parent() is j.statusBar() or j.statusBar().isAncestorOf(j.lb_modelo)
    assert "projeto novo" in j.lb_modelo.text()
    assert not any("Novo projeto (Ctrl+N)" in w.text() for w in j.doca_entrada.findChildren(QtW.QLabel))
