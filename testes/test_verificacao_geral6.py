"""Verificação geral, parte 6 — modelo com TODOS os tipos de elemento e restrição que o .CII representa, montado com
dimensões aleatórias: tê com ramal reduzido (REDUCER), junta de expansão de comprimento zero, válvula (rígido com peso),
curva, isolamento, corrosão, fluido, pressão de teste, mola variável (k), restrição com deslocamento imposto, guia,
+Y com atrito, força F1 e carga uniforme U1:
  - roda todos os casos padrão sem erro e com números finitos;
  - gravar .CII → reler → mesmo resultado (tensões e deslocamentos) em todos os casos.
"""
import copy

import numpy as np
import pytest

from modelos_sinteticos import elemento, modelo
from piperan import casos as C
from piperan import projeto
from piperan.casos_padrao import casos_padrao
from piperan.modelo import Curva, Intersecao, Restricao


def tudo(semente):
    rng = np.random.default_rng(8100 + semente)
    T = [float(rng.uniform(60, 250))] + [0.0] * 8
    P = [float(rng.uniform(0.5, 3.0))] + [0.0] * 8
    kw = dict(T=list(T), P=list(P), P_hidro=1.5 * P[0], rho_fluido=1e-6, t_isol=float(rng.uniform(0, 80)),
              rho_isol=1.2e-7, corrosao=float(rng.choice([0.0, 1.5, 3.0])))
    L = lambda a, b: float(rng.uniform(a, b))
    R = 1.5 * 168.275
    els = [elemento(10, 20, [L(1500, 3000), 0, 0], **kw),
           elemento(20, 30, [L(1500, 3000), 0, 0], **kw),
           elemento(30, 40, [400, 0, 0], rigido=float(rng.uniform(500, 3000)), **kw),          # válvula
           elemento(40, 50, [L(1500, 3000), 0, 0], curva=Curva(R), **kw),
           elemento(50, 60, [0, L(2000, 4000), 0], **kw),
           # ramal no tê do nó 20: desce em Z, reduz para 4", junta, ancora
           elemento(20, 200, [0, 0, L(800, 1500)], **kw),
           elemento(200, 210, [0, 0, 150], redutor={"od2": 114.3, "t2": 6.02, "alfa": None}, **kw),
           elemento(210, 220, [0, 0, L(1000, 2500)], **dict(kw, od=114.3, t=6.02)),
           elemento(220, 225, [0, 0, 0], junta={"ka": L(100, 2000), "kt": L(50, 500), "kb": L(1e7, 1e9),
                                                "kr": None}, **dict(kw, od=114.3, t=6.02)),
           elemento(225, 230, [0, 0, L(500, 1500)], **dict(kw, od=114.3, t=6.02))]
    rest = [Restricao(10, "ANC"), Restricao(230, "ANC"),
            Restricao(30, "+Y", atrito=0.3),
            Restricao(40, "GUI"),
            Restricao(50, "MOLA", rigidez=L(100, 800), mola="variavel"),
            Restricao(200, "Y", rigidez=L(500, 5000))]
    for t in ("X", "Y", "Z", "RX", "RY", "RZ"):                                                 # ponta 60 presa
        rest.append(Restricao(60, t, desloc=[L(-5, 5) if t == "Y" else 0.0] + [None] * 8))
    m = modelo(els, rest)
    m.intersecoes = [Intersecao(no=20, tipo=int(rng.choice([1, 2, 3])))]
    m.forcas = {50: [np.array([L(-2e3, 2e3), L(-2e3, 2e3), 0, 0, 0, L(-1e6, 1e6)])] + [None] * 8}
    for e in els:
        e.uniforme = [(np.array([L(0, 0.05), 0.0, L(0, 0.05)]), False)] + [None] * 8
    projeto.preparar(m)
    m.casos = casos_padrao(m)
    return m


def _res(m):
    return C.rodar(m, pulados=[])


@pytest.mark.parametrize("semente", range(10))
def test_modelo_com_tudo_roda_e_o_cii_reproduz(semente, tmp_path):
    from piperan.caesar import escrever_cii, leitor_cii
    m = tudo(semente)
    assert any(c.tipo == "HYD" for c in m.casos) and any(c.tipo == "EXP" for c in m.casos)
    base = _res(copy.deepcopy(m))
    for n, r in base.items():
        assert r.tensoes and all(np.isfinite(t.codigo) for t in r.tensoes), n
    av = escrever_cii.escrever_cii(m, tmp_path / "x.cii")
    assert any("mola no nó 50" in a for a in av) and not any("deslocamento imposto" in a for a in av), av
    b = leitor_cii.ler(tmp_path / "x.cii")
    projeto.preparar(b)
    b.casos = copy.deepcopy(m.casos)
    r = _res(b)
    for n in base:
        x = np.array(sorted(round(t.codigo, 6) for t in base[n].tensoes))
        y = np.array(sorted(round(t.codigo, 6) for t in r[n].tensoes))
        assert len(x) == len(y) and np.allclose(x, y, rtol=5e-4, atol=1e-2), (n, base[n].caso, av)
        if base[n].res is None:
            continue
        for no, u in base[n].res.u.items():
            if no > 0:
                assert np.allclose(r[n].res.u[no][:3], u[:3], rtol=1e-3, atol=2e-3), (n, no, av)


@pytest.mark.parametrize("semente", range(4))
def test_modelo_com_tudo_pfm_campo_a_campo(semente, tmp_path):
    """o .pfm guarda campo por campo, inclusive junta com k omitido, redutor com alfa None, desloc com None,
    U1 (vetor, em_g), mola com carga a frio e −tol de fabricação; e dá o mesmo resultado"""
    from test_verificacao_geral3 import _igual
    m = tudo(semente)
    m.restricoes[4].carga_fria = 3210.0
    m.elementos[3].tol_fabricacao = 12.5
    b = projeto.carregar(projeto.salvar(m, tmp_path / "x"))
    d = _igual(m, b)
    assert d is None, d
    x, y = _res(copy.deepcopy(m)), _res(b)
    for n in x:
        assert np.allclose(sorted(t.codigo for t in x[n].tensoes), sorted(t.codigo for t in y[n].tensoes),
                           rtol=1e-9, atol=1e-9), n
