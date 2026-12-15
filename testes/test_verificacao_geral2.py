"""Verificação geral, parte 2 — mais leis que valem para qualquer geometria (modelos aleatórios de test_verificacao_geral):
  - o nome dos nós não importa (renumerar) e a ordem dos suportes na lista não importa;
  - o sentido de digitação de um elemento reto não importa (DE↔PARA com ΔX/ΔY/ΔZ trocados de sinal);
  - espelhar o modelo (x → −x) não muda as tensões;
  - modelo linear (só apoios Y bidirecionais, sem atrito): superposição W+T1 = W + T1;
  - +Y que nunca levanta dá o mesmo que Y; +Y que levantaria fica sem carga (não puxa);
  - peso total calculado à mão (comprimento pelo eixo, com o arco das curvas) = Σ reações;
  - ANC = as 6 restrições X..RZ separadas; o mesmo deslocamento imposto nas duas pontas = translação sem tensão;
  - válvula (rígido com peso) entra inteira nas reações; guia com folga maior que o movimento não trabalha;
  - cortar o tubo num nó e religar com ANC + CNODE dá o mesmo que o tubo contínuo.
"""
import copy

import numpy as np
import pytest

from modelos_sinteticos import OD, RHO, T
from piperan.modelo import Caso, G, Restricao
from test_verificacao_geral import SEMENTES, _rodar, _tensoes, aleatorio


def _u(r, n=1):
    return r[n].res.u


def _umax(r, n=1):
    return max(np.abs(u[:3]).max() for u in _u(r, n).values())


@pytest.mark.parametrize("semente", SEMENTES)
def test_renumerar_nos_nao_muda_o_resultado(semente):
    m = aleatorio(semente)
    casos = [Caso(1, "OPE", "W+T1+P1"), Caso(2, "SUS", "W+P1")]
    base = _rodar(copy.deepcopy(m), casos)
    novo = lambda n: 7 * n + 1001                                # nada de múltiplo de 10, ordem preservada
    r_ = copy.deepcopy(m)
    for e in r_.elementos:
        e.de, e.para = novo(e.de), novo(e.para)
    for q in r_.restricoes:
        q.no = novo(q.no)
    r_.coords = {novo(k): v for k, v in r_.coords.items()}
    r = _rodar(r_, casos)
    for n in (1, 2):
        assert np.allclose(_tensoes(r, n), _tensoes(base, n), rtol=1e-9, atol=1e-6)
        for no, u in _u(base, n).items():
            if no > 0:
                assert np.allclose(_u(r, n)[novo(no)][:3], u[:3], rtol=1e-9, atol=1e-9 * _umax(base, n))


@pytest.mark.parametrize("semente", SEMENTES)
def test_ordem_dos_suportes_nao_importa(semente):
    m = aleatorio(semente, atrito=0.3, bidirecional=False)       # inclui o caso não linear (atrito + unidirecional)
    casos = [Caso(1, "OPE", "W+T1+P1")]
    base = _rodar(copy.deepcopy(m), casos)
    inv = copy.deepcopy(m)
    inv.restricoes = inv.restricoes[::-1]
    r = _rodar(inv, casos)
    assert np.allclose(_tensoes(r, 1), _tensoes(base, 1), rtol=1e-7, atol=1e-5)
    for no, u in _u(base).items():
        assert np.allclose(_u(r)[no][:3], u[:3], rtol=1e-7, atol=1e-7 * _umax(base))


def _reto_sem_curva_vizinha(m):
    """índice de um elemento reto do meio cujo vizinho anterior não tem curva (a curva é do elemento que chega nela)"""
    for k in range(1, len(m.elementos) - 1):
        if m.elementos[k].curva is None and m.elementos[k - 1].curva is None:
            return k
    return None


@pytest.mark.parametrize("semente", range(16))
def test_elemento_digitado_ao_contrario_da_o_mesmo_resultado(semente):
    m = aleatorio(semente)
    k = _reto_sem_curva_vizinha(m)
    if k is None:
        pytest.skip("modelo sem elemento reto entre retos")
    casos = [Caso(1, "OPE", "W+T1+P1"), Caso(2, "SUS", "W+P1")]
    base = _rodar(copy.deepcopy(m), casos)
    inv = copy.deepcopy(m)
    e = inv.elementos[k]
    e.de, e.para, e.d = e.para, e.de, -e.d
    r = _rodar(inv, casos)
    for n in (1, 2):
        for no, u in _u(base, n).items():
            if no > 0:
                assert np.allclose(_u(r, n)[no][:3], u[:3], rtol=1e-7, atol=1e-7 * _umax(base, n)), no
        assert np.allclose(_tensoes(r, n), _tensoes(base, n), rtol=1e-6, atol=1e-5)


@pytest.mark.parametrize("semente", SEMENTES)
def test_espelhar_o_modelo_nao_muda_as_tensoes(semente):
    m = aleatorio(semente)
    casos = [Caso(1, "OPE", "W+T1+P1"), Caso(2, "SUS", "W+P1"), Caso(3, "EXP", "L3=L1-L2")]
    base = _rodar(copy.deepcopy(m), casos)
    esp = copy.deepcopy(m)
    S = np.diag([-1.0, 1.0, 1.0])
    for e in esp.elementos:
        e.d = S @ e.d
    esp.coords = {k: S @ v for k, v in esp.coords.items()}
    r = _rodar(esp, casos)
    for n in (1, 2, 3):
        assert np.allclose(_tensoes(r, n), _tensoes(base, n), rtol=1e-6, atol=1e-5)
    for no, u in _u(base).items():                               # deslocamento espelhado: ux troca de sinal
        if no > 0:
            assert np.allclose(_u(r)[no][:3], S @ u[:3], rtol=1e-7, atol=1e-7 * _umax(base)), no


@pytest.mark.parametrize("semente", SEMENTES)
def test_superposicao_em_modelo_linear(semente):
    m = aleatorio(semente)                                       # só ANC e Y bidirecional, sem atrito → linear
    r = _rodar(m, [Caso(1, "OPE", "W+T1"), Caso(2, "SUS", "W"), Caso(3, "OPE", "T1")])
    for no, u in _u(r, 1).items():
        assert np.allclose(u, _u(r, 2)[no] + _u(r, 3)[no], rtol=1e-8, atol=1e-9 * _umax(r)), no
    for k, v in r[1].res.reacoes.items():
        esc = max(np.abs(np.asarray(x)).max() for x in r[1].res.reacoes.values())
        assert np.allclose(v, np.asarray(r[2].res.reacoes[k]) + np.asarray(r[3].res.reacoes[k]), atol=1e-8 * esc)


@pytest.mark.parametrize("semente", SEMENTES)
def test_mais_y_igual_a_y_quando_nao_levanta_e_nunca_puxa(semente):
    m = aleatorio(semente)
    casos = [Caso(1, "SUS", "W+P1")]
    bi = _rodar(copy.deepcopy(m), casos)
    uni = copy.deepcopy(m)
    for q in uni.restricoes:
        if q.tipo == "Y":
            q.tipo = "+Y"
    r = _rodar(uni, casos)
    puxa = [k for k, q in enumerate(m.restricoes) if q.tipo == "Y" and bi[1].res.reacoes[k][1] < -1e-6]
    if not puxa:                                                 # no bidirecional todos empurram → mesmo resultado
        for no, u in _u(bi).items():
            assert np.allclose(_u(r)[no][:3], u[:3], rtol=1e-8, atol=1e-8 * _umax(bi)), no
    for k in puxa:                                               # os que puxavam: no +Y ficam soltos (carga ≈ 0)
        assert r[1].res.reacoes[k][1] >= -1e-6
    for k, q in enumerate(uni.restricoes):
        if q.tipo == "+Y":
            assert r[1].res.reacoes[k][1] >= -1e-6


@pytest.mark.parametrize("semente", SEMENTES)
def test_peso_total_calculado_a_mao(semente):
    """comprimento pelo eixo: Σ|d| − Σ (2R − θR) nas curvas de 90° (o arco é mais curto que as duas tangentes)"""
    m = aleatorio(semente)
    for e in m.elementos:
        e.rho_fluido = 1e-6                                      # água
    L = sum(float(np.linalg.norm(e.d)) for e in m.elementos)
    R = 1.5 * OD
    L -= sum(2 * R - np.pi / 2 * R for e in m.elementos if e.curva is not None)
    di = OD - 2 * T
    q = (RHO * np.pi / 4 * (OD ** 2 - di ** 2) + 1e-6 * np.pi / 4 * di ** 2) * G     # N/mm
    r = _rodar(m, [Caso(1, "SUS", "W")])
    Ry = sum(np.asarray(v)[1] for v in r[1].res.reacoes.values())
    assert Ry == pytest.approx(q * L, rel=1e-6)


def test_suporte_em_no_inexistente_e_acusado():
    m = aleatorio(0)
    m.restricoes.append(Restricao(99999, "Y"))
    from piperan import projeto
    erros = projeto.preparar(m)
    assert any("99999" in e for e in erros), erros


GL6 = ("X", "Y", "Z", "RX", "RY", "RZ")


def _anc_em_6(m, desloc_x=None):
    """troca cada ANC por X, Y, Z, RX, RY, RZ (X com deslocamento imposto D1, se dado)"""
    novas = []
    for q in m.restricoes:
        if q.tipo != "ANC":
            novas.append(q)
            continue
        for g in GL6:
            dl = [desloc_x] + [None] * 8 if (g == "X" and desloc_x is not None) else None
            novas.append(Restricao(q.no, g, desloc=dl))
    m.restricoes = novas
    return m


def test_anc_com_deslocamento_e_recusado():
    """ANC com desloc=[1.0]: o motor somava 1 aos 6 graus (andava 1 mm em X, Y, Z e girava 1 rad)"""
    from piperan import projeto
    from piperan.solver import Analise
    m = aleatorio(0)
    m.restricoes[0].desloc = [1.0] + [None] * 8
    assert any("grau de liberdade" in e for e in projeto.preparar(m))
    with pytest.raises(ValueError, match="grau de liberdade"):
        Analise(m).rodar("D1")


@pytest.mark.parametrize("semente", SEMENTES[:4])
def test_anc_igual_a_seis_restricoes(semente):
    m = aleatorio(semente)
    casos = [Caso(1, "OPE", "W+T1+P1")]
    base = _rodar(copy.deepcopy(m), casos)
    r = _rodar(_anc_em_6(copy.deepcopy(m)), casos)
    for no, u in _u(base).items():
        assert np.allclose(_u(r)[no], u, rtol=1e-9, atol=1e-9 * _umax(base)), no


@pytest.mark.parametrize("semente", SEMENTES[:4])
def test_mesmo_deslocamento_nas_pontas_e_translacao_sem_tensao(semente):
    m = _anc_em_6(aleatorio(semente), desloc_x=5.0)
    m.restricoes = [q for q in m.restricoes if q.tipo != "Y" or q.no in (m.elementos[0].de, m.elementos[-1].para)]
    r = _rodar(m, [Caso(1, "OPE", "D1")])
    for no, u in _u(r).items():
        assert u[0] == pytest.approx(5.0, abs=1e-5) and np.abs(u[1:]).max() < 1e-5, (no, u)   # rígido = 1,75e12
    assert max(abs(t.codigo) for t in r[1].tensoes) < 1e-3


@pytest.mark.parametrize("semente", SEMENTES[:4])
def test_valvula_rigida_entra_inteira_nas_reacoes(semente):
    m = aleatorio(semente)
    k = next(i for i, e in enumerate(m.elementos) if e.curva is None and i > 0)
    W_v = 2500.0                                                  # N
    m.elementos[k].rigido = W_v
    r = _rodar(m, [Caso(1, "SUS", "W")])
    sem = aleatorio(semente)
    q_fl = sem.elementos[k].rho_fluido * np.pi / 4 * (OD - 2 * T) ** 2 * G
    from piperan import malha
    from piperan.solver import Analise
    an = Analise(sem)
    W_tubo = sum(malha.peso_linear(t.el, t.geo.L) * t.geo.L for t in an.malha.trechos if t.indice != k)
    L_k = sum(t.geo.L for t in an.malha.trechos if t.indice == k)
    Ry = sum(np.asarray(v)[1] for v in r[1].res.reacoes.values())
    assert Ry == pytest.approx(W_tubo + W_v + q_fl * L_k, rel=1e-6)


@pytest.mark.parametrize("semente", SEMENTES[:4])
def test_guia_com_folga_grande_nao_trabalha(semente):
    m = aleatorio(semente)
    casos = [Caso(1, "OPE", "W+T1+P1")]
    base = _rodar(copy.deepcopy(m), casos)
    umax = _umax(base)
    for k in range(1, len(m.elementos)):                         # em todos os nós internos: X e Z com folga > movimento
        no = m.elementos[k].de
        m.restricoes += [Restricao(no, "X", folga=10 * umax + 10), Restricao(no, "Z", folga=10 * umax + 10)]
    r = _rodar(m, casos)
    for no, u in _u(base).items():
        assert np.allclose(_u(r)[no], u, rtol=1e-9, atol=1e-9 * umax), no
    n0 = len(m.restricoes) - 2 * (len(m.elementos) - 1)
    for k in range(n0, len(m.restricoes)):
        assert np.abs(np.asarray(r[1].res.reacoes[k])).max() < 1e-6


@pytest.mark.parametrize("semente", SEMENTES[:4])
def test_cortar_e_religar_com_cnode_igual_ao_continuo(semente):
    m = aleatorio(semente)
    casos = [Caso(1, "OPE", "W+T1+P1"), Caso(2, "SUS", "W+P1")]
    base = _rodar(copy.deepcopy(m), casos)
    c = copy.deepcopy(m)
    k = len(c.elementos) // 2
    no = c.elementos[k].de                                       # o elemento k passa a começar num nó novo, coincidente
    novo = 99990
    for i in range(k, len(c.elementos)):
        e = c.elementos[i]
        e.de = novo if e.de == no else e.de
    pos = __import__("piperan.solver", fromlist=["Analise"]).Analise(copy.deepcopy(m)).malha.pos[no]
    c.coords[novo] = np.array(pos, float)
    c.restricoes.append(Restricao(novo, "ANC", cnode=no))
    if c.elementos[k - 1].curva is not None:
        pytest.skip("curva no nó do corte")
    r = _rodar(c, casos)
    for n in (1, 2):
        umax = _umax(base, n)
        for nn, u in _u(base, n).items():
            if nn > 0:
                assert np.allclose(_u(r, n)[nn][:3], u[:3], rtol=1e-6, atol=1e-6 * umax), (n, nn)


def test_tubo_apoiado_em_outro_tubo_por_cnode_com_atrito():
    """A (aquecido, em X) apoiado com +Y e atrito sobre B (frio, em Z, 500 mm abaixo). Até 15/dez o motor ignorava o
    CNODE: o apoio segurava A no chão e B não recebia nada"""
    from modelos_sinteticos import elemento, modelo
    from piperan import malha
    from piperan.solver import Analise
    T1 = [180.0] + [0.0] * 8
    els = [elemento(10, 20, [3000, 0, 0], T=list(T1)), elemento(20, 30, [3000, 0, 0], T=list(T1)),
           elemento(110, 120, [0, 0, 3000]), elemento(120, 130, [0, 0, 3000])]
    m = modelo(els, [Restricao(10, "ANC"), Restricao(30, "Y"), Restricao(110, "ANC"), Restricao(130, "ANC"),
                     Restricao(20, "+Y", atrito=0.3, cnode=120)])
    m.coords[110] = np.array([3000.0, -500.0, -3000.0])
    an = Analise(m)
    W = sum(malha.peso_linear(t.el, t.geo.L) * t.geo.L for t in an.malha.trechos)
    r = _rodar(m, [Caso(1, "OPE", "W+T1")])[1].res
    assert not r.avisos
    chao = [k for k, q in enumerate(m.restricoes) if not q.cnode]
    F = sum(np.asarray(r.reacoes[k])[:3] for k in chao)
    assert F[1] == pytest.approx(W, rel=1e-6) and abs(F[0]) < 1e-6 * W and abs(F[2]) < 1e-6 * W
    f = np.asarray(r.reacoes[4])
    assert f[1] > 0                                             # B segura A por baixo (antes: nada chegava em B)
    assert np.hypot(f[0], f[2]) <= 0.3 * f[1] * (1 + 1e-9) + 1e-6
    assert abs(r.u[120][1]) > 1e-3                              # B desce com o peso de A


def test_mola_pendurada_em_outro_tubo_tem_curso_relativo():
    """mola em A (frio) pendurada no topo de B (vertical, aquecido, sobe com a dilatação): o curso de projeto é o
    relativo A − B. Até 15/dez molas.projetar usava o deslocamento absoluto de A"""
    from modelos_sinteticos import elemento, modelo
    from piperan import molas
    from piperan.solver import Analise
    T1 = [200.0] + [0.0] * 8
    els = [elemento(10, 20, [3000, 0, 0]), elemento(20, 30, [3000, 0, 0]),
           elemento(110, 120, [0, 4000, 0], T=list(T1))]
    m = modelo(els, [Restricao(10, "ANC"), Restricao(30, "ANC"), Restricao(110, "ANC"),
                     Restricao(120, "X"), Restricao(120, "Z"),
                     Restricao(20, "MOLA", mola="projetar", cnode=120)])
    m.coords[110] = np.array([3000.0, -4500.0, 0.0])
    m.casos = [Caso(1, "OPE", "W+T1+H"), Caso(2, "SUS", "W+H")]
    d = molas.projetar(m)[0]
    k = 5
    m.restricoes[k].rigidez, m.restricoes[k].carga_fria = 0.0, d["carga_quente"]
    u = Analise(m).rodar("W+T1+H").u
    rel = u[20][1] - u[120][1]
    assert abs(u[120][1]) > 1.0                                 # B sobe de verdade (dilatação)
    assert d["curso"] == pytest.approx(rel, rel=1e-6, abs=1e-6)


def test_curva_sem_elemento_seguinte_com_comprimento_nao_gera_nan():
    """'Continuar' depois de uma curva cria elemento de comprimento 0: o arco saía NaN (RuntimeWarning em elementos.py)"""
    import warnings
    from modelos_sinteticos import em_L
    from piperan import malha, projeto
    from piperan.modelo import Curva
    mod = em_L(T1=150.0)
    mod.elementos[2].curva = Curva(229.0)
    projeto.continuar(mod, 2)
    with warnings.catch_warnings():
        warnings.simplefilter("error", RuntimeWarning)
        ml = malha.montar(mod)
    assert all(np.isfinite(p).all() for p in ml.pos.values())
    assert any("sem comprimento" in a for a in ml.avisos)


def test_curva_de_180_graus_e_acusada():
    from modelos_sinteticos import elemento, modelo
    from piperan import projeto
    from piperan.modelo import Curva
    m = modelo([elemento(10, 20, [3000, 0, 0], curva=Curva(229.0)), elemento(20, 30, [-3000, 0, 0])],
               [Restricao(10, "ANC"), Restricao(30, "ANC")])
    assert any("180°" in e for e in projeto.preparar(m))
