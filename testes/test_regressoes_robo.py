"""Regressões achadas pelo robô que clica em todos os ícones com os modelos do CAESAR e pela comparação do caso com
FRP (14/dez): trecho solto sem posição, FRP sem dilatação, alongamento por pressão do FRP (Bourdon), caso de vento
derrubando a análise toda e a soma das reações do relatório do CAESAR."""
import numpy as np
import pytest

from piperan import casos as C
from piperan import edicao as ED
from piperan import materiais
from piperan import projeto as PJ
from piperan.comparar import reacoes_por_no
from piperan.malha import montar
from piperan.modelo import Restricao
from piperan.solver import Analise


def _reto(n=3, L=1000.0):
    mod = PJ.novo("t")
    mod.elementos[0].d = np.array([L, 0, 0])
    for _ in range(n - 1):
        k = PJ.continuar(mod)
        mod.elementos[k].d = np.array([L, 0, 0])
    for e in mod.elementos:
        e.od, e.t, e.E, e.nu, e.material = 168.3, 7.11, 203395.0, 0.3, "A106 B"
    return mod


def test_trecho_solto_inteiro_tem_posicao():
    """KeyError em Distância/Fechar laço: num trecho desconectado só o 1º elemento ganhava posição"""
    mod = _reto(4)
    a, b = mod.elementos[2], mod.elementos[3]
    a.de, a.para, b.de, b.para = 500, 510, 510, 520        # trecho 500-510-520 solto, sem coordenada
    pos = mod.nos()
    assert {500, 510, 520} <= set(pos)
    assert np.allclose(pos[520] - pos[500], [2000, 0, 0])
    montar(mod)                                            # antes: KeyError 520
    L, _ = ED.distancia(mod, 10, 520)
    assert L > 0


def test_frp_dilatacao_e_bourdon():
    """material 20 do CAESAR (FIBER RE PLASTIC): dilatação do coeficiente da configuração (12e-6/°F) e alongamento
    pela pressão de extremidade fechada — conferido no caso com FRP: ε = 1,13e-3 a 3 617 kPa (16", 9,525 mm)"""
    assert materiais.deformacao_termica("FIBER RE PLASTIC", 121.11, 21.11, 20) == pytest.approx(21.6e-4)
    mod = _reto(2, 1500.0)
    for e in mod.elementos:
        e.material, e.material_no = "FIBER RE PLASTIC", 20
        e.od, e.t, e.E, e.nu = 406.4, 9.525, 22063.222, 0.15273
        e.P[0] = 3.617
    mod.restricoes = [Restricao(10, "ANC")]
    an = Analise(mod)
    t = an.malha.trechos[0]
    assert an._bourdon(t, "P1") == pytest.approx(1.13e-3, rel=0.01)
    r = an.rodar("P1")
    assert r.u[30][0] == pytest.approx(3000 * an._bourdon(t, "P1"), rel=1e-3)   # ponta livre alonga
    mod.bourdon = None
    assert Analise(mod)._bourdon(t, "P1") == 0.0


def test_aco_sem_bourdon_por_padrao():
    mod = _reto(2)
    mod.restricoes = [Restricao(10, "ANC")]          # o motor recusa trecho solto (15/dez)
    mod.elementos[0].P[0] = 5.0
    an = Analise(mod)
    assert an._bourdon(an.malha.trechos[0], "P1") == 0.0


def test_caso_de_vento_e_pulado_e_o_resto_roda():
    """caso com carga que o motor ainda não tem (WIN1) derrubava a análise inteira"""
    from piperan.casos_padrao import casos_padrao
    mod = _reto(3)
    mod.restricoes = [Restricao(10, "ANC"), Restricao(40, "ANC")]
    cs = casos_padrao(mod)
    base = len(cs)
    import copy
    v = copy.deepcopy(cs[0]); v.numero, v.definicao, v.tipo = base + 1, "W+WIN1", "OCC"
    comb = copy.deepcopy(cs[0]); comb.numero, comb.definicao, comb.tipo = base + 2, f"L{base + 2}=L{base + 1}", "OCC"
    mod.casos = cs + [v, comb]
    pulados = []
    out = C.rodar(mod, pulados=pulados)
    assert set(out) == {c.numero for c in cs}
    assert len(pulados) == 2 and "WIN1" in pulados[0]


def test_reacoes_do_caesar_somadas_por_no():
    """o CAESAR lista cada restrição do nó na sua linha (ANC + Y dividem a carga em Y); compara-se a soma"""
    rr = {"RESTRAINT": [{"NODE NUM": 8, "FX": -11.0, "FY": -2196.0, "FZ": -4931.0},
                        {"NODE NUM": 8, "FX": 0.0, "FY": -2196.0, "FZ": 0.0},
                        {"NODE NUM": 10, "FX": 6.0, "FY": 0.0, "FZ": 0.0}]}
    r = reacoes_por_no(rr)
    assert np.allclose(r[8], [-11, -4392, -4931]) and np.allclose(r[10], [6, 0, 0])


def test_excluir_religa_o_seguinte_e_mantem_a_restricao():
    """cenário: Inserir antes + Excluir trocava o nó 10 por 11 e apagava a ancoragem do nó 10"""
    from piperan.modelo import Restricao
    m = PJ.novo("x")
    m.elementos[0].d = np.array([3000.0, 0, 0])
    PJ.continuar(m, 0)
    m.elementos[1].d = np.array([0, 0, 3000.0])
    m.restricoes = [Restricao(no=10, tipo="ANC"), Restricao(no=30, tipo="ANC")]
    for depois in (False, True):
        PJ.excluir(m, ED.inserir(m, 0, depois))
        assert [(e.de, e.para) for e in m.elementos] == [(10, 20), (20, 30)]
        assert sorted(r.no for r in m.restricoes) == [10, 30]
