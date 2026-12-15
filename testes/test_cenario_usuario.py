"""Cenário de usuário: cria um projeto do zero (L de 6" com curva, ancorado nas duas pontas, 150 °C / 1000 kPa) e
aperta CADA botão das barras e menus, conferindo o EFEITO de cada um (não só que não deu erro). Diálogos respondidos
por fila (como se o usuário digitasse); impressão vai para PDF; arquivos numa pasta temporária.
Rodar sozinho mostra o relatório passo a passo:  python -m pytest testes/test_cenario_usuario.py -s"""
import math
import sys
import time
import traceback

import numpy as np
import pytest
from PySide6 import QtWidgets as W
from PySide6.QtPrintSupport import QPrintDialog

from cenario_apoio import ERROS, RESP, _exec, _responder, acao, caixa, desfazer, digitar, n_el, nos

@pytest.fixture
def janela(tmp_path, monkeypatch):
    monkeypatch.setattr(W.QDialog, "exec", _exec)
    monkeypatch.setattr(QPrintDialog, "exec", _exec)      # tem exec próprio: sem isso abria a impressora de verdade
    monkeypatch.setattr(W.QInputDialog, "getInt", staticmethod(lambda *a, **k: (_responder(), True)))
    monkeypatch.setattr(W.QInputDialog, "getMultiLineText", staticmethod(lambda *a, **k: (_responder(), True)))
    monkeypatch.setattr(W.QFileDialog, "getSaveFileName", staticmethod(lambda *a, **k: (str(_responder()), "")))
    monkeypatch.setattr(W.QFileDialog, "getOpenFileName", staticmethod(lambda *a, **k: (str(_responder()), "")))
    for nome in ("warning", "critical", "information", "question"):
        monkeypatch.setattr(W.QMessageBox, nome, staticmethod(lambda *a, **k: W.QMessageBox.Ok))
    monkeypatch.setattr(sys, "excepthook", lambda t, v, tb: ERROS.append("".join(traceback.format_exception(t, v, tb))))
    W.QApplication.instance() or W.QApplication([])
    from interface.app import Janela
    RESP.clear(); ERROS.clear()
    j = Janela(fora_da_tela=True)
    yield j
    j.sujo = False
    j.close()


# ---------------------------------------------------------------- passos (cada um confere o efeito do botão)
def p_novo(j, tmp):
    RESP.append(tmp / "cenario")
    acao(j, "Arquivo", "Novo projeto")
    assert (tmp / "cenario.pfm").exists() and nos(j) == [(10, 20)]


def p_elemento_1(j, tmp):
    e = j.entrada
    digitar(e.dx, 3000)
    e.cb_nps.setCurrentText("6")                     # NPS → OD e parede STD pela tabela
    for w, v in ((e.T[0], 150), (e.P[0], 1000), (e.rho_f, 1000)):
        digitar(w, v)
    el = j.mod.elementos[0]
    assert abs(el.od - 168.275) < 0.01 and abs(el.t - 7.112) < 0.01, (el.od, el.t)
    assert el.T[0] == 150 and abs(el.P[0] - 1.0) < 1e-9 and abs(el.L - 3000) < 1e-9


def p_restricao_10(j, tmp):
    acao(j, "Cargas", "Restrições")
    assert j.entrada.ck["rest"].isChecked()
    j.entrada.q["rest"].definir(0, 10, "ANC")
    assert [(r.no, r.tipo) for r in j.mod.restricoes] == [(10, "ANC")]


def p_continuar(j, tmp):
    acao(j, "Navegação", "Continuar")
    assert nos(j) == [(10, 20), (20, 30)] and j.entrada.i == 1
    e2 = j.mod.elementos[1]
    assert abs(e2.od - 168.275) < 0.01 and e2.T[0] == 150, "Continuar não herdou seção/temperatura"
    digitar(j.entrada.dz, 3000)
    acao(j, "Cargas", "Restrições")
    j.entrada.q["rest"].definir(0, 30, "ANC")
    assert sorted((r.no, r.tipo) for r in j.mod.restricoes) == [(10, "ANC"), (30, "ANC")]


def p_curva(j, tmp):
    acao(j, "Navegação", "Primeiro")
    acao(j, "Componentes", "Curva")
    c = j.mod.elementos[0].curva
    assert c is not None and abs(c.raio - 1.5 * 6 * 25.4) < 0.01, c


def p_navegacao(j, tmp):
    for txt, i in (("Último", 1), ("◀ Anterior", 0), ("Próximo ▶", 1), ("Primeiro", 0)):
        acao(j, "Navegação", txt)
        assert j.entrada.i == i, f"{txt}: elemento {j.entrada.i}"
    RESP.append(30)
    acao(j, "Navegação", "Localizar nó")
    assert j.entrada.i == 1


def p_copiar_colar(j, tmp):
    acao(j, "Editar", "Copiar")
    acao(j, "Editar", "Colar")
    assert nos(j)[2][0] == 30 and np.allclose(j.mod.elementos[2].d, [0, 0, 3000]), nos(j)
    desfazer(j, 2)
    acao(j, "Navegação", "Refazer")
    assert n_el(j) == 3
    acao(j, "Navegação", "Último")
    acao(j, "Editar", "Recortar")
    assert n_el(j) == 2 and len(j.area) == 1


def p_inserir_excluir(j, tmp):
    acao(j, "Navegação", "Primeiro")
    acao(j, "Inserir elemento", "Inserir elemento antes")
    assert n_el(j) == 3 and np.allclose(j.mod.elementos[0].d, 0)
    acao(j, "Elemento", "Excluir")
    acao(j, "Inserir elemento", "Inserir elemento depois")
    assert n_el(j) == 3 and np.allclose(j.mod.elementos[1].d, 0) and j.entrada.i == 1
    acao(j, "Elemento", "Excluir")
    assert nos(j) == [(10, 20), (20, 30)] and np.allclose(j.mod.elementos[1].d, [0, 0, 3000])


def p_dividir(j, tmp):
    acao(j, "Navegação", "Último")
    acao(j, "Edição", "Dividir")
    assert n_el(j) == 3 and np.allclose(j.mod.elementos[1].d, [0, 0, 1500])
    desfazer(j, 2)


def p_duplicar(j, tmp):
    for barra in ("Edição", "Bloco"):
        RESP.append(caixa(1, 2))
        acao(j, barra, "Duplicar trecho")
        assert n_el(j) == 4, f"{barra}: {n_el(j)}"
        desfazer(j, 2)


def p_distancia(j, tmp):
    RESP.append(caixa(10, 30))
    acao(j, "Edição", "Distância entre nós")
    msg = j.statusBar().currentMessage()
    assert "4242.6" in msg, msg                     # √(3000² + 3000²)


def p_coordenadas(j, tmp):
    RESP.append(caixa(100.0, 50.0, 0.0))
    acao(j, "Nós", "Coordenadas globais")
    assert np.allclose(j.mod.nos()[30], [3100, 50, 3000]), j.mod.nos()[30]
    RESP.append(caixa(0.0, 0.0, 0.0))
    acao(j, "Nós", "Coordenadas globais")


def p_renumerar(j, tmp):
    for barra, txt in (("Nós", "Renumerar nós"), ("Bloco", "Renumerar trecho")):
        RESP.append(caixa(1, 2, 1000))
        acao(j, barra, txt)
        assert nos(j) == [(1010, 1020), (1020, 1030)], f"{txt}: {nos(j)}"
        assert sorted(r.no for r in j.mod.restricoes) == [1010, 1030], "restrições não acompanharam"
        desfazer(j, 2)
        assert nos(j) == [(10, 20), (20, 30)]


def p_incremento(j, tmp):
    RESP.append(5)
    acao(j, "Nós", "Incremento de nós")
    acao(j, "Navegação", "Último")
    acao(j, "Navegação", "Continuar")
    assert nos(j)[-1] == (30, 35), nos(j)
    acao(j, "Elemento", "Excluir")
    RESP.append(10)
    acao(j, "Nós", "Incremento de nós")
    assert j.mod.incremento == 10 and n_el(j) == 2


def p_fechar_laco(j, tmp):
    RESP.append(caixa(10, 30))
    acao(j, "Nós", "Fechar laço")
    assert n_el(j) == 3 and (10, 30) in nos(j) or (30, 10) in nos(j), nos(j)
    desfazer(j, 2)


def p_girar(j, tmp):
    RESP.append(caixa(2, 2, "Y", 90.0))
    acao(j, "Bloco", "Girar trecho")
    d = j.mod.elementos[1].d
    assert abs(np.linalg.norm(d) - 3000) < 1e-6 and abs(d[2]) < 1e-6 and abs(abs(d[0]) - 3000) < 1e-6, d
    desfazer(j, 2)
    assert np.allclose(j.mod.elementos[1].d, [0, 0, 3000])


def p_excluir_trecho(j, tmp):
    RESP.append(caixa(2, 2))
    acao(j, "Bloco", "Excluir trecho")
    assert n_el(j) == 1
    desfazer(j, 2)


def p_temp_pressao(j, tmp):
    RESP.append(caixa(1, 200.0, "Todos os elementos"))
    acao(j, "Temperatura e pressão", "Temperatura em vários elementos")
    assert [e.T[0] for e in j.mod.elementos] == [200, 200]
    RESP.append(caixa(2, 1500.0, "Todos os elementos"))
    acao(j, "Temperatura e pressão", "Pressão em vários elementos")
    assert all(abs(e.P[1] - 1.5) < 1e-9 for e in j.mod.elementos)
    RESP.append(caixa(1, 150.0, "Todos os elementos"))
    acao(j, "Temperatura e pressão", "Temperatura em vários elementos")
    RESP.append(caixa(2, 0.0, "Todos os elementos"))
    acao(j, "Temperatura e pressão", "Pressão em vários elementos")
    assert [e.T[0] for e in j.mod.elementos] == [150, 150] and all(e.P[1] == 0 for e in j.mod.elementos)


def p_linhas(j, tmp):
    acao(j, "Navegação", "Último")
    digitar(j.entrada.linha, "L2")
    acao(j, "Elemento", "Linha anterior")
    assert j.entrada.i == 0
    acao(j, "Elemento", "Próxima linha")
    assert j.entrada.i == 1
    digitar(j.entrada.linha, "")


def p_notas(j, tmp):
    RESP.append("Cenário de teste — L de 6\"")
    acao(j, "Edição", "Notas do projeto")
    assert j.mod.notas.startswith("Cenário")


def p_auxiliares(j, tmp):
    """cada atalho liga a caixa do auxiliar e mostra a aba; desmarcar tira do modelo"""
    acao(j, "Navegação", "Último")
    for barra, txt, ch in (("Componentes", "SIFs e tês", "sif"), ("Componentes", "Rígido", "rigido"),
                           ("Componentes", "Junta de expansão", "junta"), ("Componentes", "Redutor", "redutor"),
                           ("Cargas", "Suportes de mola", "mola"), ("Cargas", "Deslocamentos", "desloc"),
                           ("Cargas", "Forças/momentos", "forcas"), ("Cargas", "Cargas uniformes", "unif")):
        acao(j, barra, txt)
        ent = j.entrada
        assert ent.ck[ch].isChecked(), f"{txt}: caixa não marcou"
        assert ent.abas_aux.currentWidget() is ent._rolos[ch], f"{txt}: aba não apareceu"
        ent.ck[ch].setChecked(False)
    e = j.mod.elementos[1]
    assert e.rigido is None and e.junta is None and e.redutor is None and not j.mod.forcas
    assert sorted((r.no, r.tipo) for r in j.mod.restricoes) == [(10, "ANC"), (30, "ANC")]


def p_valvula_flange(j, tmp):
    for txt in ("Válvula", "Flange"):
        acao(j, "Navegação", "Último")
        acao(j, "Componentes do banco", txt)
        e = j.mod.elementos[1]
        assert e.rigido is not None and e.nome == txt, (e.rigido, e.nome)
        j.entrada.ck["rigido"].setChecked(False); digitar(j.entrada.nome, "")
        assert j.mod.elementos[1].rigido is None


def p_vista(j, tmp):
    pl = j.vista.pl
    pos = {}
    for v in ("Frente", "Topo", "Direita", "Isométrica"):
        acao(j, "Vistas", v)
        pos[v] = tuple(np.round(pl.camera.position, 3))
    assert len(set(pos.values())) == 4, pos
    d0 = pl.camera.view_angle, pl.camera.parallel_scale
    acao(j, "Zoom", "Aproximar")
    d1 = pl.camera.view_angle, pl.camera.parallel_scale
    assert d1 != d0, "Aproximar não mudou a câmera"
    for barra, txts in (("Zoom", ("Afastar", "Enquadrar")), ("Mouse", ("Orbitar", "Mover")),
                        ("Desenho", ("Sólido", "Translúcido", "Aramado", "Linha de centro")),
                        ("Exibição", ("Restrições", "Números dos nós", "Comprimentos", "Tês/SIF")),
                        ("Localizar", ("Redesenhar",)), ("Lista", ("Lista de elementos",))):
        for t in txts:
            acao(j, barra, t)
    assert j.abas_baixo.currentWidget() is j.entrada.lista


def p_exportar_imprimir(j, tmp):
    for barra, txt in (("Desenho e resultados", "Exportar desenho"),):
        RESP.append(tmp / "desenho.png")
        acao(j, barra, txt)
    from PySide6.QtGui import QImage
    img = QImage(str(tmp / "desenho.png"))
    assert not img.isNull() and img.width() > 100
    cores = {img.pixel(x, y) for x in range(0, img.width(), 25) for y in range(0, img.height(), 25)}
    assert len(cores) > 2, "imagem exportada vazia (uma cor só)"
    from interface import barra_caesar as BC
    RESP.append(tmp / "impresso.pdf")
    BC.imprimir(j)
    assert (tmp / "impresso.pdf").stat().st_size > 1000


def p_salvar_abrir(j, tmp):
    acao(j, "Arquivo", "Salvar")
    assert not j.sujo
    RESP.append(tmp / "copia.cii")
    acao(j, "Arquivo", "Salvar como")                 # .cii = exporta para o CAESAR; o projeto continua .pfm
    assert (tmp / "copia.cii").exists() and j.caminho.suffix == ".pfm"
    from piperan.caesar.leitor_cii import ler
    m = ler(tmp / "copia.cii")
    assert len(m.elementos) == 2 and np.allclose([e.d for e in m.elementos], [[3000, 0, 0], [0, 0, 3000]], atol=0.5)
    assert m.elementos[0].curva is not None and sorted(r.no for r in m.restricoes) == [10, 30]
    RESP.append(tmp / "cenario.pfm")
    acao(j, "Arquivo", "Abrir modelo")
    assert nos(j) == [(10, 20), (20, 30)] and j.mod.elementos[0].curva is not None and j.mod.notas.startswith("Cenário")


def p_verificar(j, tmp):
    assert j.verificar() == []
    acao(j, "Inserir elemento", "Salvar e verificar")
    assert not j.sujo and "sem erros" in j.statusBar().currentMessage()


def p_casos_e_rodar(j, tmp):
    acao(j, "Análise", "Casos de carga")
    acao(j, "Análise", "Rodar casos")
    assert j.resultados, "análise sem resultado"
    G = 9.80665
    e = j.mod.elementos[0]
    di = e.od - 2 * e.t
    w = (e.rho_tubo * math.pi / 4 * (e.od ** 2 - di ** 2) + e.rho_fluido * math.pi / 4 * di ** 2) * G   # N/mm
    tipos = set()
    for rc in j.resultados.values():
        R = sum(np.asarray(r)[:3] for r in rc.res.reacoes.values())
        tipos.add(rc.caso.tipo)
        if rc.caso.tipo in ("SUS", "OPE"):              # vertical das reações = peso (curva encurta < 2 %)
            assert abs(R[1] - w * 6000) < 0.02 * w * 6000, (rc.caso.tipo, R, w * 6000)
            assert abs(R[0]) < 1 and abs(R[2]) < 1, (rc.caso.tipo, R)
        if rc.caso.tipo == "EXP":                       # dilatação pura: reações em equilíbrio, mas não nulas
            fx = max(abs(np.asarray(r)[0]) for r in rc.res.reacoes.values())
            assert np.linalg.norm(R) < 1 and fx > 1000, (R, fx)
        if rc.pior is not None:
            assert 0 < rc.pior.pct < 100, (rc.caso.tipo, rc.pior.pct)
    assert {"SUS", "EXP", "OPE"} <= tipos, tipos
    acao(j, "Arquivo", "Salvar")                     # rodar criou os casos padrão (mudança real) → salva
    n = len(j.resultados)                              # navegar/verificar não muda o modelo: resultados ficam
    acao(j, "Análise", "Verificar erros")
    RESP.append(30)
    acao(j, "Navegação", "Localizar nó")
    acao(j, "Navegação", "Primeiro")
    assert len(j.resultados) == n and not j.sujo, "verificar/navegar apagou os resultados ou sujou o projeto"


def p_resultados(j, tmp):
    acao(j, "Desenho e resultados", "Ver resultados")
    assert j.vista.cb_modo.currentIndex() == 2
    for k in range(j.cb_caso.count()):
        j.cb_caso.setCurrentIndex(k); W.QApplication.processEvents()
    for t in ("Modelo", "Deformada", "Tensões (% adm.)"):
        acao(j, "Resultados no 3D", t)
    j.resultados = {}
    acao(j, "Análise", "Rodar em lote")
    assert j.resultados, "Rodar em lote não rodou"


def p_opcoes(j, tmp):
    acao(j, "Ambiente", "Parâmetros de execução")
    acao(j, "Opções", "Configurações")
    acao(j, "Opções", "Restaurar arranjo das barras")
    for txt in ("Análise dinâmica", "Projeto de molas"):     # ainda não existem: ficam desabilitados
        a = next(a for b in j.findChildren(W.QToolBar) for a in b.actions() if a.text() == txt)
        assert not a.isEnabled()


PASSOS = [p_novo, p_elemento_1, p_restricao_10, p_continuar, p_curva, p_navegacao, p_copiar_colar, p_inserir_excluir,
          p_dividir, p_duplicar, p_distancia, p_coordenadas, p_renumerar, p_incremento, p_fechar_laco, p_girar,
          p_excluir_trecho, p_temp_pressao, p_linhas, p_notas, p_auxiliares, p_valvula_flange, p_vista,
          p_exportar_imprimir, p_salvar_abrir, p_verificar, p_casos_e_rodar, p_resultados, p_opcoes]


def test_cenario_usuario_botao_por_botao(janela, tmp_path):
    falhas = []
    for p in PASSOS:
        n_erros = len(ERROS)
        t0 = time.time()
        try:
            p(janela, tmp_path)
            if len(ERROS) > n_erros:
                raise AssertionError("exceção na interface:\n" + ERROS[-1][-700:])
            print(f"OK    {p.__name__[2:]:<20} {time.time() - t0:5.1f} s")
        except Exception as ex:  # noqa: BLE001 — continua para ver todos os botões
            falhas.append(f"{p.__name__}: {ex!r}"[:900])
            print(f"FALHA {p.__name__[2:]:<20} {ex!r}"[:400])
    assert not falhas, "\n".join(falhas)
