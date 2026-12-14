"""Projeto novo como no CAESAR: forças (Fn), deslocamentos impostos (Dn), guia/batente, casos recomendados com D/F,
arquivo .pfm (salvar → abrir dá o mesmo resultado) e o "Continue" do Piping Input."""
import numpy as np

from modelos_sinteticos import E, NU, OD, T, em_L, reto
from piperan import casos as C
from piperan import projeto as PJ
from piperan.abrir import abrir
from piperan.casos_padrao import casos_padrao
from piperan.elementos import Secao
from piperan.modelo import Caso, Curva, Restricao
from piperan.solver import Analise

SEC = Secao(OD, T)
Gm = E / (2 * (1 + NU))


def test_forca_concentrada_na_ponta_do_balanco():
    L, P = 6000.0, 1000.0
    mod = reto(L, 6, [Restricao(10, "ANC")])
    mod.forcas = {70: [np.array([0.0, -P, 0, 0, 0, 0])] + [None] * 8}
    res = Analise(mod).rodar("F1")
    esperado = P * L ** 3 / (3 * E * SEC.I) + P * L / (Gm * SEC.A / 2)
    assert np.isclose(-res.u[70][1], esperado, rtol=1e-6)
    assert np.isclose(res.reacoes[0][1], P, rtol=1e-9)
    assert np.allclose(Analise(mod).rodar("W").u[70][1], Analise(mod).rodar("W+0*F1").u[70][1])


def test_deslocamento_imposto_anda_no_caso_e_prende_nos_outros():
    mod = reto(6000.0, 6, [Restricao(10, "ANC"), Restricao(70, "Y", desloc=[10.0] + [None] * 8)])
    an = Analise(mod)
    assert np.isclose(an.rodar("D1").u[70][1], 10.0, atol=1e-6)
    assert np.isclose(an.rodar("W+D1").u[70][1], 10.0, atol=1e-6)
    assert abs(an.rodar("W").u[70][1]) < 1e-6           # sem D1 o grau de liberdade fica preso (como o CAESAR)
    assert abs(an.rodar("W").reacoes[1][1]) > 0


def test_guia_e_batente_pelo_eixo_do_tubo():
    mod = reto(6000.0, 6, [Restricao(10, "ANC"), Restricao(40, "GUI"), Restricao(70, "LIM")])
    assert PJ.preparar(mod) == []
    gui, lim = mod.restricoes[1], mod.restricoes[2]
    assert np.allclose(np.abs(gui.cos), [0, 0, 1]) and np.allclose(np.abs(lim.cos), [1, 0, 0])
    mod.forcas = {40: [np.array([0, 0, 500.0, 0, 0, 0])] + [None] * 8}
    assert abs(Analise(mod).rodar("F1").u[40][2]) < 1e-6   # a guia segura o lateral


def test_casos_recomendados_com_deslocamento_e_forca():
    mod = em_L(T1=150.0, apoio=False)
    mod.restricoes.append(Restricao(20, "Y", desloc=[5.0] + [None] * 8))
    mod.forcas = {20: [np.array([0, -100.0, 0, 0, 0, 0])] + [None] * 8}
    dfs = [(c.tipo, c.definicao) for c in casos_padrao(mod)]
    assert ("OPE", "W+D1+T1+F1") in dfs and ("SUS", "W+F1") in dfs
    sem = em_L(T1=150.0, apoio=False)                     # sem D/F: a lista de sempre
    assert [c.definicao for c in casos_padrao(sem)] == ["W+T1", "W", "L3=L1-L2"]


def test_salvar_e_abrir_da_o_mesmo_resultado(tmp_path):
    mod = em_L(T1=150.0)
    mod.elementos[0].P[0] = 1.0
    mod.elementos[0].uniforme[0] = (np.array([0.0, 0.0, 0.5]), False)
    mod.restricoes.append(Restricao(30, "Y", desloc=[2.0] + [None] * 8))
    mod.forcas = {20: [np.array([0, -100.0, 0, 0, 0, 0])] + [None] * 8}
    mod.casos = casos_padrao(mod) + [Caso(99, "OCC", "W+U1", atrito=0.0)]
    p = PJ.salvar(mod, tmp_path / "proj")
    assert p.suffix == ".pfm"
    lido, _, origem = abrir(p)
    assert origem == "arquivo" and [(c.numero, c.tipo, c.definicao, c.atrito) for c in lido.casos] == \
        [(c.numero, c.tipo, c.definicao, c.atrito) for c in mod.casos]
    assert lido.elementos[1].curva.nos == mod.elementos[1].curva.nos
    a, b = C.rodar(mod), C.rodar(lido)
    for n in a:
        for no in a[n].res.u:
            assert np.allclose(a[n].res.u[no], b[n].res.u[no], atol=1e-9)


def test_continue_herda_propriedades_mas_nao_geometria():
    mod = em_L(T1=150.0)
    mod.elementos[1].curva = Curva(229.0)
    i = PJ.continuar(mod, 1)
    e, a = mod.elementos[i], mod.elementos[1]
    assert e.de == a.para and e.para == 50              # 40 já existe → próximo livre de 10 em 10
    assert e.od == a.od and e.T == a.T and e.material == a.material and e.curva is None and e.L == 0
    assert PJ.preparar(mod)                              # comprimento zero → erro, não exceção
    PJ.excluir(mod, i)
    assert len(mod.elementos) == 3


def test_projeto_novo_pronto_para_analisar():
    mod = PJ.novo("teste")
    e = mod.elementos[0]
    e.od, e.t, e.d = 168.275, 7.112, np.array([3000.0, 0, 0])
    j = PJ.continuar(mod)
    mod.elementos[j].d = np.array([0, 0, 3000.0])
    mod.restricoes = [Restricao(10, "ANC"), Restricao(30, "ANC")]
    assert PJ.preparar(mod) == []
    assert mod.elementos[0].E > 1.5e5                     # material aplicado (banco do CAESAR ou A106 B)
    mod.casos = casos_padrao(mod)
    res = C.rodar(mod)
    assert res and all(r.res.u for r in res.values())
