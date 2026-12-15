"""Ações da barra de cima no arranjo do CAESAR II: recortar/copiar/colar elementos, imprimir/exportar o desenho,
inserir elemento antes/depois, salvar e verificar, rodar em lote, válvula/flange (rígido), parâmetros de execução,
análise dinâmica e projeto de molas (ainda não disponíveis: ficam apagados, com a dica)."""
from __future__ import annotations

import copy

from PySide6.QtCore import Qt
from PySide6.QtGui import QImage, QPainter
from PySide6.QtWidgets import QFileDialog, QMenu, QToolButton

from piperan import edicao as ED
from piperan import projeto as PJ


def copiar(j, recortar=False):
    if j.mod is None:
        return False
    j.entrada._gravar()
    j.area = [copy.deepcopy(j.entrada.e)]
    if recortar:
        if len(j.mod.elementos) <= 1:
            return False
        PJ.excluir(j.mod, j.entrada.i)
        _pronto(j, "Elemento recortado.", min(j.entrada.i, len(j.mod.elementos) - 1))
    else:
        j.statusBar().showMessage("Elemento copiado.")
    return True


def colar(j):
    if j.mod is None or not getattr(j, "area", None):
        return False
    j.entrada._gravar()
    n = ED.colar(j.mod, j.entrada.i, j.area)
    _pronto(j, f"{len(j.area)} elemento(s) colado(s) depois do atual.", n)
    return True


def inserir(j, depois=True):
    if j.mod is None:
        return False
    j.entrada._gravar()
    n = ED.inserir(j.mod, j.entrada.i, depois)
    _pronto(j, "Elemento inserido " + ("depois" if depois else "antes") + " — preencha os deltas.", n)
    j.entrada.dx.setFocus()
    return True


def _pronto(j, msg, i):
    j.entrada.carregar(j.mod, i)
    j._mudou()
    j.log(msg)
    j.statusBar().showMessage(msg)


def imagem(j) -> QImage:
    """o desenho 3D atual como imagem"""
    try:
        a = j.vista.pl.screenshot(return_img=True, transparent_background=False)
    except Exception:                                  # janela 3D sem tela (oculta): redesenha fora da tela
        a = _fora_da_tela(j.vista.pl)
    a = a[:, :, :3].copy(order="C")
    h, w = a.shape[:2]
    return QImage(a.data, w, h, 3 * w, QImage.Format_RGB888).copy()


def _fora_da_tela(pl):
    import pyvista as pv
    o = pv.Plotter(off_screen=True, window_size=(1200, 800))
    o.set_background(pl.background_color)
    for ator in pl.actors.values():
        ds = getattr(getattr(ator, "mapper", None), "dataset", None)
        if ds is not None and ds.n_points and ator.GetVisibility():
            o.add_mesh(ds.copy(), color=ator.prop.color, opacity=ator.prop.opacity)
    o.camera = pl.camera.copy()
    a = o.screenshot(return_img=True)
    o.close()
    return a


def exportar(j, caminho=None):
    if j.mod is None:
        return False
    if caminho is None:
        caminho, _ = QFileDialog.getSaveFileName(j, "Exportar desenho", "", "Imagem PNG (*.png)")
        if not caminho:
            return False
    ok = imagem(j).save(str(caminho))
    j.log(f"desenho exportado: {caminho}" if ok else "não deu para exportar o desenho")
    return ok


def imprimir(j):
    if j.mod is None:
        return False
    from PySide6.QtPrintSupport import QPrintDialog, QPrinter
    pr = QPrinter(QPrinter.HighResolution)
    if QPrintDialog(pr, j).exec() != QPrintDialog.Accepted:
        return False
    img = imagem(j)
    p = QPainter(pr)
    r = p.viewport()
    tam = img.size().scaled(r.size(), Qt.KeepAspectRatio)
    p.setViewport(r.x(), r.y(), tam.width(), tam.height())
    p.setWindow(img.rect())
    p.drawImage(0, 0, img)
    p.end()
    return True


def salvar_verificar(j):
    if j.mod is None or not j.salvar():
        return []
    return j.verificar()


def lote(j):
    """rodar em lote (Batch Run): salva, verifica e, sem erros, roda direto"""
    if j.mod is None:
        return False
    if salvar_verificar(j):
        return False
    j.rodar()
    return True


def componente(j, nome):
    """válvula ou flange: rígido no elemento atual com esse nome (peso e comprimento a preencher)"""
    if j.mod is None:
        return False
    from interface import ferramentas_ui as F
    F.auxiliar(j, "rigido")
    if not j.entrada.nome.text():
        j.entrada.nome.setText(nome)
        j.entrada.nome.editingFinished.emit()
    j.statusBar().showMessage(f"{nome}: rígido ligado — informe o peso e o comprimento.")
    return True


def _botao_menu(j, tb, acao, extras):
    """ação com setinha (▾) e menu, como os botões do CAESAR"""
    b = QToolButton(tb)
    b.setDefaultAction(acao)
    m = QMenu(b)
    m.addActions(extras)
    b.setMenu(m)
    b.setPopupMode(QToolButton.MenuButtonPopup)
    tb.addWidget(b)
    return b


def montar(j, A, barra):
    """barras de cima: linha 1 = Arquivo · Editar · Imprimir · Elemento · Desenho; linha 2 = Análise · Componentes
    · Ambiente (o mesmo agrupamento do CAESAR). A = fábrica de ações; barra(nome) cria uma QToolBar em cima."""
    j.area = []
    j.ac_recortar = A("recortar", "Recortar", lambda *_: copiar(j, True), "Ctrl+X", "Recortar o elemento")
    j.ac_copiar = A("copiar", "Copiar", lambda *_: copiar(j), "Ctrl+C", "Copiar o elemento")
    j.ac_colar = A("colar", "Colar", lambda *_: colar(j), "Ctrl+V", "Colar depois do elemento atual")
    for a in (j.ac_recortar, j.ac_copiar, j.ac_colar):
        a.setShortcutContext(Qt.WidgetShortcut)         # Ctrl+C/V nos campos continua copiando texto
    j.ac_imprimir = A("imprimir", "Imprimir…", lambda *_: imprimir(j), dica="Imprimir o desenho")
    j.ac_exportar = A("salvar", "Exportar desenho (PNG)…", lambda *_: exportar(j))
    j.ac_ins_antes = A("inserir_antes", "Inserir elemento antes", lambda *_: inserir(j, False))
    j.ac_ins_depois = A("inserir_depois", "Inserir elemento depois", lambda *_: inserir(j, True))
    j.ac_salvar_verif = A("salvar_verificar", "Salvar e verificar", lambda *_: salvar_verificar(j))
    j.ac_plot = A("plot", "Exportar desenho", lambda *_: exportar(j), dica="Exportar o desenho 3D (PNG)")
    j.ac_grafico = A("grafico", "Ver resultados", lambda *_: _resultados(j), dica="Resultados (tensões no 3D)")
    j.ac_lote = A("lote", "Rodar em lote", lambda *_: lote(j), dica="Salvar, verificar e rodar sem perguntas")
    j.ac_melhorias = A("melhorias", "Melhorias…", lambda *_: _melhorias(j),
                       dica="O que mudar no modelo para o resultado ficar melhor (cada sugestão testada)")
    j.ac_valvula = A("valvula", "Válvula", lambda *_: componente(j, "Válvula"), dica="Válvula (rígido) neste elemento")
    j.ac_flange = A("flange", "Flange", lambda *_: componente(j, "Flange"), dica="Flange (rígido) neste elemento")
    j.ac_ambiente = A("ambiente", "Parâmetros de execução…", lambda *_: j.configuracoes())
    j.ac_dinamica = A("dinamica", "Análise dinâmica", lambda *_: None, dica="Análise dinâmica — ainda não disponível")
    j.ac_molas = A("molas_projeto", "Projeto de molas", lambda *_: None, dica="Projeto de molas — ainda não disponível")
    j.ac_dinamica.setEnabled(False)
    j.ac_molas.setEnabled(False)

    barra("Arquivo").addActions([j.ac_novo, j.ac_abrir, j.ac_salvar])
    barra("Editar").addActions([j.ac_recortar, j.ac_copiar, j.ac_colar])
    _botao_menu(j, barra("Imprimir"), j.ac_imprimir, [j.ac_imprimir, j.ac_exportar])
    tb = barra("Inserir elemento")
    tb.addActions([j.ac_ins_antes, j.ac_ins_depois])
    _botao_menu(j, tb, j.ac_salvar_verif, [j.ac_salvar_verif, j.ac_salvar, j.ac_salvar_como])
    barra("Desenho e resultados").addActions([j.ac_plot, j.ac_grafico])
    j.addToolBarBreak(Qt.TopToolBarArea)
    tb = barra("Análise")
    tb.addAction(j.ac_lista)
    _botao_menu(j, tb, j.ac_verificar, [j.ac_verificar, j.ac_os])
    tb.addActions([j.ac_lote, j.ac_casos, j.ac_rodar, j.ac_melhorias])
    barra("Componentes do banco").addActions([j.ac_valvula, j.ac_flange])
    barra("Ambiente").addActions([j.ac_ambiente])
    barra("Dinâmica e molas").addActions([j.ac_dinamica, j.ac_molas])
    return [j.ac_recortar, j.ac_copiar, j.ac_colar, j.ac_ins_antes, j.ac_ins_depois, j.ac_salvar_verif, j.ac_plot,
            j.ac_grafico, j.ac_lote, j.ac_melhorias, j.ac_valvula, j.ac_flange, j.ac_imprimir, j.ac_exportar]


def _melhorias(j):
    from interface import melhorias_ui
    return melhorias_ui.abrir(j)


def _resultados(j):
    j.abas_baixo.setCurrentIndex(j.abas_baixo.count() - 2)
    j.vista.cb_modo.setCurrentIndex(2)


def menus(j):
    """menus no arranjo do CAESAR: Arquivo, Editar, Modelo, Ambiente, Global, Opções, Exibir, Ferramentas, Ajuda"""
    mb = j.menuBar()
    antes = {a.text().replace("&", ""): a for a in mb.actions()}
    j.menu_editar.insertActions(j.menu_editar.actions()[0] if j.menu_editar.actions() else None,
                                [j.ac_recortar, j.ac_copiar, j.ac_colar])
    j.menu_editar.insertSeparator(j.menu_editar.actions()[3])
    m_mod = QMenu("&Modelo", j)
    m_mod.addActions([j.ac_ins_antes, j.ac_ins_depois, j.ac_valvula, j.ac_flange])
    m_amb = QMenu("A&mbiente", j)
    m_amb.addActions([j.ac_ambiente, j.ac_casos])
    m_glo = QMenu("&Global", j)
    m_glo.addActions(getattr(j, "ac_globais", []))
    for m in (m_mod, m_amb, m_glo):
        mb.insertMenu(antes.get("Análise"), m)
    m_exi = QMenu("E&xibir", j)
    m_exi.addActions(getattr(j, "ac_exibir", []))
    m_exi.addSeparator()
    m_exi.addMenu(j.createPopupMenu()).setText("Barras de ferramentas")
    m_fer = QMenu("&Ferramentas", j)
    m_fer.addActions([j.ac_verificar, j.ac_salvar_verif, j.ac_lote, j.ac_melhorias, j.ac_plot, j.ac_imprimir])
    an = antes.get("Análise")
    if an is not None and an.menu() is not None:
        an.menu().addSeparator()
        an.menu().addAction(j.ac_melhorias)
    ajuda = antes.get("Ajuda")
    for m in (m_exi, m_fer):
        mb.insertMenu(ajuda, m)
