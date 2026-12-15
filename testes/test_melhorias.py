"""Botão Melhorias: cada regra num modelo pequeno onde a resposta certa é conhecida, e o botão de ponta a ponta
(clicar → lista → Aplicar → rodar de novo → resultado melhor)."""
import time

import pytest
from PySide6 import QtWidgets as W

from modelos_sinteticos import elemento, modelo, reto
from piperan import casos as C
from piperan import melhorias as M
from piperan.casos_padrao import casos_padrao
from piperan.modelo import Curva, Restricao

T250 = [250.0] + [0.0] * 8


def _rodar(m):
    m.casos = casos_padrao(m)
    return C.rodar(m, pulados=[])


def _vao_longo():
    """30 m de 6" com água, só ancorado nas pontas: o SUS passa do admissível"""
    return reto(30000, 6, [Restricao(10, "ANC"), Restricao(70, "ANC")], rho_fluido=1e-6,
                T=[150.0] + [0.0] * 8, P=[1.0] + [0.0] * 8)


def test_vao_longo_pede_apoios_e_o_teste_confirma():
    m = _vao_longo()
    res = _rodar(m)
    assert M.piores(res)["SUS"][0] > 100
    sug = M.sugerir(m, res)
    apoios = [s for s in sug if s.tipo == "apoio"]
    assert apoios, [s.titulo for s in sug]
    melhor = apoios[0]
    assert melhor.depois["SUS"] < 100 < melhor.antes["SUS"], melhor.resumo()
    assert "vão sem apoio 30.0 m" in melhor.motivo and "vão máximo estimado" in melhor.motivo
    n_rest = len(m.restricoes)
    assert len(m.restricoes) == n_rest, "testar não pode mudar o modelo original"


def test_reto_quente_entre_ancoragens_pede_soltar_e_laco():
    m = reto(12000, 4, [Restricao(10, "ANC"), Restricao(50, "ANC"), Restricao(30, "+Y")], T=list(T250))
    sug = M.sugerir(m, _rodar(m))
    tipos = [s.tipo for s in sug]
    assert "soltar" in tipos and "laco" in tipos, tipos
    soltar = next(s for s in sug if s.tipo == "soltar")
    assert soltar.depois["EXP"] < soltar.antes["EXP"] - 50
    laco = next(s for s in sug if s.tipo == "laco")
    assert laco.aplicar is None and "√(3·E·D·Δ/S_A)" in laco.motivo
    assert "diametro" not in tipos            # reto entre ancoragens: σ = E·α·ΔT não depende do diâmetro


def test_apoio_que_levanta_vira_mola():
    els = [elemento(10, 20, [0, 6000, 0], T=list(T250), curva=Curva(229.0)),
           elemento(20, 30, [3000, 0, 0], T=list(T250)), elemento(30, 40, [6000, 0, 0], T=list(T250))]
    m = modelo(els, [Restricao(10, "ANC"), Restricao(40, "ANC"), Restricao(30, "+Y")])
    sug = M.sugerir(m, _rodar(m))
    assert [s.no for s in sug if s.tipo == "mola"] == [30], [s.titulo for s in sug]


def test_parede_fina_pede_schedule_maior():
    m = reto(6000, 3, [Restricao(10, "ANC"), Restricao(40, "ANC")], t=3.404, P=[25.0] + [0.0] * 8)
    sug = M.sugerir(m, _rodar(m))
    par = next(s for s in sug if s.tipo == "parede")
    assert "→ 160" in par.titulo and par.depois["SUS"] < 100 < par.antes["SUS"], par.titulo


def test_modelo_folgado_nao_sugere_nada():
    from modelos_sinteticos import em_L
    m = em_L(T1=60.0)
    assert M.sugerir(m, _rodar(m)) == []


@pytest.fixture
def janela(monkeypatch):
    W.QApplication.instance() or W.QApplication([])
    from interface.app import Janela
    j = Janela(fora_da_tela=True)
    yield j
    j.sujo = False
    j.close()


def _esperar(j, seg=120):
    fim = time.time() + seg
    while j._trab is not None and time.time() < fim:
        W.QApplication.processEvents(); time.sleep(0.02)


def test_botao_melhorias_de_ponta_a_ponta(janela, tmp_path):
    j = janela
    j.novo_projeto(str(tmp_path / "vao"))
    j.mod = _vao_longo()
    j.entrada.carregar(j.mod)
    j.historico_zerar()
    j.ac_melhorias.trigger()                       # sem resultados: só avisa
    assert "rode a análise primeiro" in j.statusBar().currentMessage()
    j.rodar(); _esperar(j)
    antes = M.piores(j.resultados)["SUS"][0]
    j.ac_melhorias.trigger(); _esperar(j)
    d = j.dlg_melhorias
    assert d.tab.rowCount() >= 1 and d.sug[0].tipo == "apoio", [s.titulo for s in d.sug]
    n = len(j.mod.restricoes)
    d.mostrar(0)
    assert d.aplicar(0) and len(j.mod.restricoes) > n and j.sujo
    assert not d.bt_aplicar.isEnabled() and d.tab.item(0, 0).text().startswith("✔")
    j.rodar(); _esperar(j)
    assert M.piores(j.resultados)["SUS"][0] < antes
