"""Verificação geral, parte 4 — arquivos .CII com modelos ricos, Alt-SUS e projeto de molas em modelos aleatórios:
  - .CII: atrito, +Y, guia, CNODE (tubo sobre tubo), força F1, carga uniforme → exportar/reler dá o mesmo resultado;
  - Alt-SUS: com os mesmos contatos do SUS dá o mesmo; apoio que levanta no OPE fica sem carga no Alt-SUS;
  - molas projetadas: carga fria = quente + k·curso; W+H com as molas ≈ peso restringido (equilíbrio vertical).
"""
import copy

import numpy as np
import pytest

from modelos_sinteticos import elemento
from piperan import casos as C
from piperan import molas, projeto
from piperan.casos_padrao import casos_padrao
from piperan.modelo import Caso, Restricao
from piperan.solver import Analise
from test_verificacao_geral import SEMENTES, _rodar, _tensoes, aleatorio


def _rico(semente):
    """aleatório + apoios +Y com atrito + guia + força + vento + um 2º tubo sob o 1º ligado por CNODE"""
    m = aleatorio(semente, atrito=0.3, bidirecional=False)
    k = next(i for i, e in enumerate(m.elementos) if abs(e.d[1]) < 1e-9 and e.curva is None)
    no = m.elementos[k].para
    m.restricoes.append(Restricao(no, "GUI", atrito=0.2))
    m.forcas = {m.elementos[1].para: [np.array([500.0, -800.0, 300.0, 0, 0, 0])] + [None] * 8}
    for e in m.elementos:
        e.uniforme = [(np.array([0.05, 0.0, 0.02]), False)] + [None] * 8
    base = 9000                                                  # 2º tubo, 600 mm abaixo do nó 'no', em Z
    pos = Analise(copy.deepcopy(m)).malha.pos[no]
    m.elementos += [elemento(base + 10, base + 20, [0, 0, 2000]), elemento(base + 20, base + 30, [0, 0, 2000])]
    m.coords[base + 10] = np.array(pos, float) + np.array([0.0, -600.0, -2000.0])
    m.restricoes += [Restricao(base + 10, "ANC"), Restricao(base + 30, "ANC"),
                     Restricao(no, "+Y", atrito=0.3, cnode=base + 20)]
    projeto.preparar(m)
    return m


@pytest.mark.parametrize("semente", SEMENTES[:6])
def test_cii_de_modelo_rico_da_o_mesmo_resultado(semente, tmp_path):
    from piperan.caesar import escrever_cii, leitor_cii
    m = _rico(semente)
    casos = [Caso(1, "OPE", "W+T1+P1+F1+U1"), Caso(2, "SUS", "W+P1")]
    base = _rodar(copy.deepcopy(m), casos)
    escrever_cii.escrever_cii(m, tmp_path / "x.cii")
    b = leitor_cii.ler(tmp_path / "x.cii")
    projeto.preparar(b)
    r = _rodar(b, casos)
    for n in (1, 2):                                             # .CII grava com 7 algarismos; atrito amplifica
        assert np.allclose(_tensoes(r, n), _tensoes(base, n), rtol=2e-4, atol=1e-2), n
    for no, u in base[1].res.u.items():
        if no > 0:
            assert np.allclose(r[1].res.u[no][:3], u[:3], rtol=1e-3, atol=1e-3), no


@pytest.mark.parametrize("semente", SEMENTES)
def test_alt_sus_igual_ao_sus_quando_os_contatos_nao_mudam(semente):
    m = aleatorio(semente, atrito=0.3, bidirecional=False)
    m.casos = casos_padrao(m)
    r = C.rodar(m, pulados=[])
    num = {c.tipo: c.numero for c in m.casos}
    if "Alt-SUS" not in num:
        pytest.skip("sem Alt-SUS")
    ope, alt, sus = r[num["OPE"]], r[num["Alt-SUS"]], r[num["SUS"]]
    if ope.res.estados == sus.res.estados:
        assert np.allclose(_tensoes(r, num["Alt-SUS"]), _tensoes(r, num["SUS"]), rtol=1e-6, atol=1e-4)
    for k, q in enumerate(m.restricoes):                         # levantou no OPE → solto no Alt-SUS
        if q.tipo == "+Y" and abs(ope.res.reacoes[k][1]) < 1e-6:
            assert abs(alt.res.reacoes[k][1]) < 1e-6, k


@pytest.mark.parametrize("semente", SEMENTES[:6])
def test_molas_projetadas_em_modelo_aleatorio(semente):
    m = aleatorio(semente)
    for e in m.elementos:
        e.T[0] = 300.0
    internos = [e.para for e in m.elementos[:-1] if abs(e.d[1]) < 1e-9 and e.curva is None]
    alvo = internos[:2]
    for no in alvo:
        m.restricoes = [q for q in m.restricoes if q.no != no]
        m.restricoes.append(Restricao(no, "MOLA", mola="projetar"))
    m.casos = casos_padrao(m)
    rel = molas.projetar(m)
    assert len(rel) == len(alvo)
    for d in rel:
        assert d["carga_fria"] == pytest.approx(d["carga_quente"] + d["k"] * d["curso"], rel=1e-9, abs=1e-6)
    restr = copy.deepcopy(m)                                     # peso restringido: molas → Y rígido
    for q in restr.restricoes:
        if q.tipo == "MOLA":
            q.tipo, q.rigidez, q.carga_fria, q.mola = "Y", None, None, ""
    W = sum(np.asarray(v)[1] for v in Analise(restr).rodar("W").reacoes.values())
    sus = Analise(m).rodar("W+H")
    assert sum(np.asarray(v)[1] for v in sus.reacoes.values()) == pytest.approx(W, rel=1e-6)
    for k, q in enumerate(m.restricoes):                         # no SUS (W+H) a mola carrega a carga fria
        if q.tipo == "MOLA":
            y = sus.u[q.no][1]
            assert sus.reacoes[k][1] == pytest.approx(q.carga_fria - q.rigidez * y, rel=1e-6, abs=1e-3)


def test_guia_sem_passar_pelo_verificar_roda():
    """o motor exigia o Verificar antes (direção da GUI/LIM): rodar direto dava 'direção não calculada'"""
    m = aleatorio(0)
    k = next(i for i, e in enumerate(m.elementos) if abs(e.d[1]) < 1e-9 and e.curva is None)
    m.restricoes += [Restricao(m.elementos[k].para, "GUI"), Restricao(m.elementos[k].para, "LIM")]
    res = Analise(m).rodar("W+T1")
    assert not res.avisos


@pytest.mark.parametrize("semente", range(24))
def test_casos_padrao_coerentes_e_todos_rodam(semente):
    from piperan import combinar
    rng = np.random.default_rng(500 + semente)
    m = aleatorio(semente % 8, atrito=float(rng.choice([0.0, 0.3])), bidirecional=bool(rng.integers(2)))
    nT = int(rng.integers(1, 4))
    for e in m.elementos:
        e.T = [float(rng.uniform(60, 250)) for _ in range(nT)] + [0.0] * (9 - nT)
        e.P = [float(rng.uniform(0.5, 3)) if rng.random() < 0.6 else 0.0 for _ in range(nT)] + [0.0] * (9 - nT)
        e.P_hidro = 4.5 if semente % 3 == 0 else 0.0
    if semente % 4 == 1:
        m.forcas = {m.elementos[1].para: [np.array([0, -900.0, 0, 0, 0, 0])] + [None] * 8}
    if semente % 5 == 2:
        no = m.elementos[-1].para
        m.restricoes = [q for q in m.restricoes if q.no != no] + [Restricao(no, g) for g in ("Y", "Z", "RX", "RY", "RZ")]
        m.restricoes.append(Restricao(no, "X", desloc=[0.0, 3.0] + [None] * 7))
    if semente % 6 == 3:
        no = next((e.para for e in m.elementos[:-1] if abs(e.d[1]) < 1e-9), m.elementos[1].para)
        m.restricoes = [q for q in m.restricoes if q.no != no] + [Restricao(no, "MOLA", mola="projetar")]
    projeto.preparar(m)
    m.casos = casos_padrao(m)
    tipos = [c.tipo for c in m.casos]
    assert [c.numero for c in m.casos] == list(range(1, len(m.casos) + 1))
    assert ("HYD" in tipos) == (semente % 3 == 0)
    nl = any(q.tipo.startswith(("+", "-")) or q.atrito > 0 or q.folga > 0 for q in m.restricoes)
    assert ("Alt-SUS" in tipos) == nl
    for c in m.casos:
        t = combinar.termos(c.definicao)
        if t:
            assert all(1 <= n < c.numero for _, n in t), c
            if c.tipo == "EXP":
                assert len(t) == 2 and m.casos[t[0][1] - 1].tipo == "OPE", c
    if any(q.tipo == "MOLA" for q in m.restricoes):
        molas.projetar(m)
    pulados = []
    r = C.rodar(m, pulados=pulados)
    assert not pulados and set(r) == {c.numero for c in m.casos}
    for rc in r.values():
        assert all(np.isfinite(u).all() for u in rc.res.u.values()), rc.caso


# ---------------------------------------------------------------------- tês: SIF da B31.3 (Tabela D300) à mão
def _te(tipo, od_ramal=None, t_ramal=None):
    from modelos_sinteticos import modelo
    from piperan.modelo import Intersecao
    kw = {} if od_ramal is None else {"od": od_ramal, "t": t_ramal}
    m = modelo([elemento(10, 20, [3000, 0, 0]), elemento(20, 30, [3000, 0, 0]), elemento(20, 40, [0, 0, 2000], **kw)],
               [Restricao(10, "ANC"), Restricao(30, "ANC")])
    m.intersecoes = [Intersecao(20, tipo)]
    m.forcas = {40: [np.array([0, -2000.0, 0, 0, 0, 0])] + [None] * 8}
    m.casos = [Caso(1, "SUS", "F1")]
    return m


@pytest.mark.parametrize("tipo,h_de", [(3, lambda T, r2: 3.1 * T / r2), (2, lambda T, r2: T / r2)])
@pytest.mark.parametrize("reduzido", [False, True])
def test_sif_do_te_a_mao_mesmo_no_ramal_de_reducao(tipo, h_de, reduzido):
    """h com T̄ e r2 do CABEÇALHO (tubo de mesma bitola do tê) nas 3 pontas. Até 15/dez o ramal de redução usava a
    parede e o raio dele: io 1,83 em vez de 2,14 no tê forjado 6"×4" (tensão no ramal ~14 % menor)"""
    from modelos_sinteticos import OD, T
    from piperan.elementos import Secao
    m = _te(tipo, *((114.3, 6.02) if reduzido else (None, None)))
    an = Analise(m)
    r = C.rodar(m, an=an, pulados=[])[1]
    r2 = (OD - T) / 2
    h = h_de(T, r2)
    io = max(0.9 / h ** (2 / 3), 1.0)
    ii = max(0.75 * io + 0.25, 1.0)
    pontas = [t for t in r.tensoes if t.no == 20]
    assert len(pontas) == 3
    for tp in pontas:
        assert (tp.sif_in, tp.sif_out) == (pytest.approx(ii, rel=1e-12), pytest.approx(io, rel=1e-12)), tp.trecho
    ramal = next(tp for tp in pontas if an.malha.trechos[tp.trecho].el.para == 40)
    el = an.malha.trechos[ramal.trecho].el
    M = 2000.0 * 2000.0                                          # Fy · L do ramal: momento fora do plano do tê
    assert ramal.flexao == pytest.approx(io * M / Secao(el.od, el.t).Z, rel=1e-6)
