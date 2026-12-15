"""Verificação geral, parte 3 — equilíbrio nó a nó e cargas (modelos aleatórios de test_verificacao_geral):
  - em todo nó (inclusive os auxiliares das curvas): Σ esforços dos trechos = reação + força aplicada;
  - força concentrada F1 e carga uniforme U1 (N/mm e em g): Σ reações e Σ momentos fecham com a carga;
  - peso sem conteúdo (WNC), com água (WW) e com isolamento, calculados à mão;
  - temperatura igual à ambiente não gera nada; módulo E dobrado → metade do deslocamento de peso;
  - redutor: peso do tronco de cone (degraus: erro de 2ª ordem).
"""
import copy

import numpy as np
import pytest

from modelos_sinteticos import OD, RHO, T, elemento, modelo
from piperan import malha
from piperan.modelo import G, Restricao
from piperan.solver import Analise
from test_verificacao_geral import SEMENTES, aleatorio

FORCA = np.array([1200.0, -3500.0, 800.0, 2.0e5, -1.5e5, 3.0e5])     # N e N·mm


def _com_forca(m):
    no = m.elementos[len(m.elementos) // 2].de
    m.forcas = {no: [FORCA.copy()] + [None] * 8}
    return no


def _somas(an, res):
    """Σ forças e Σ momentos (em torno da origem) das reações"""
    F, M = np.zeros(3), np.zeros(3)
    for k, v in res.reacoes.items():
        v = np.asarray(v)
        F += v[:3]
        M += np.cross(an.malha.pos[an.mod.restricoes[k].no], v[:3]) + v[3:]
    return F, M


@pytest.mark.parametrize("semente", SEMENTES)
def test_equilibrio_no_a_no(semente):
    m = aleatorio(semente)
    no_f = _com_forca(m)
    an = Analise(m)
    res = an.rodar("W+T1+P1+F1")
    soma = {n: np.zeros(6) for n in an.nos}
    for t, esf in zip(an.malha.trechos, res.esforcos):
        soma[t.a] += esf[:6]
        soma[t.b] += esf[6:]
    ext = {n: np.zeros(6) for n in an.nos}
    for k, v in res.reacoes.items():
        ext[m.restricoes[k].no] += np.asarray(v)
    ext[no_f] += FORCA
    esc_f = max(np.abs(v[:3]).max() for v in soma.values())
    esc_m = max(np.abs(v[3:]).max() for v in soma.values())
    for n in an.nos:
        assert np.allclose(soma[n][:3], ext[n][:3], atol=1e-6 * esc_f), n
        assert np.allclose(soma[n][3:], ext[n][3:], atol=1e-6 * esc_m), n


@pytest.mark.parametrize("semente", SEMENTES)
def test_forca_concentrada_fecha_com_as_reacoes(semente):
    m = aleatorio(semente)
    no = _com_forca(m)
    an = Analise(m)
    res = an.rodar("F1")
    F, M = _somas(an, res)
    p = an.malha.pos[no]
    assert np.allclose(F, -FORCA[:3], atol=1e-6 * np.abs(FORCA[:3]).max())
    Mf = np.cross(p, FORCA[:3]) + FORCA[3:]
    assert np.allclose(M, -Mf, atol=1e-6 * np.abs(Mf).max())


@pytest.mark.parametrize("semente", SEMENTES)
def test_carga_uniforme_em_n_por_mm_e_em_g(semente):
    m = aleatorio(semente)
    q = np.array([0.15, 0.0, -0.08])                             # vento lateral, N/mm
    for e in m.elementos:
        e.uniforme = [(q.copy(), False), (np.array([0.0, -1.0, 0.0]), True)] + [None] * 7
    an = Analise(m)
    Ltot = sum(t.geo.L for t in an.malha.trechos)
    F, _ = _somas(an, an.rodar("U1"))
    assert np.allclose(F, -q * Ltot, rtol=1e-6, atol=1e-6 * np.abs(q).max() * Ltot)
    Fg, _ = _somas(an, an.rodar("U2"))                            # 1 g para baixo = o próprio peso
    Fw, _ = _somas(an, an.rodar("W"))
    assert np.allclose(Fg, Fw, rtol=1e-9, atol=1e-6 * abs(Fw[1]))


def _comprimento_eixo(m):
    R = 1.5 * OD
    return sum(float(np.linalg.norm(e.d)) for e in m.elementos) - \
        sum(2 * R - np.pi / 2 * R for e in m.elementos if e.curva is not None)


@pytest.mark.parametrize("semente", SEMENTES[:4])
def test_peso_sem_conteudo_com_agua_e_isolamento_a_mao(semente):
    m = aleatorio(semente)
    t_iso, rho_iso, rho_f = 50.0, 1.5e-7, 8.0e-7
    for e in m.elementos:
        e.t_isol, e.rho_isol, e.rho_fluido = t_iso, rho_iso, rho_f
    L = _comprimento_eixo(m)
    di = OD - 2 * T
    a_tubo = RHO * np.pi / 4 * (OD ** 2 - di ** 2)
    a_iso = rho_iso * np.pi / 4 * ((OD + 2 * t_iso) ** 2 - OD ** 2)
    an = Analise(m)
    for dfn, rf in (("W", rho_f), ("WNC", 0.0), ("WW", 1e-6)):
        F, _ = _somas(an, an.rodar(dfn))
        assert F[1] == pytest.approx((a_tubo + a_iso + rf * np.pi / 4 * di ** 2) * G * L, rel=1e-6), dfn


@pytest.mark.parametrize("semente", SEMENTES[:4])
def test_temperatura_ambiente_nao_gera_nada(semente):
    m = aleatorio(semente)
    for e in m.elementos:
        e.T = [m.t_ambiente] + [0.0] * 8
    res = Analise(m).rodar("T1")
    assert max(np.abs(u).max() for u in res.u.values()) < 1e-9
    assert max(np.abs(np.asarray(v)).max() for v in res.reacoes.values()) < 1e-6


@pytest.mark.parametrize("semente", SEMENTES[:4])
def test_modulo_dobrado_metade_do_deslocamento(semente):
    m = aleatorio(semente)
    for e in m.elementos:                                        # sem pressão: a correção de P/E na flexibilidade
        e.P = [0.0] * 9                                          # das curvas (B31.3 Ap. D, nota 7) depende de E
    base = Analise(copy.deepcopy(m)).rodar("W")
    for e in m.elementos:
        e.E *= 2
    res = Analise(m).rodar("W")
    umax = max(np.abs(u[:3]).max() for u in base.u.values())
    for n, u in base.u.items():                                  # apoios = molas de 1,75e12: desvio ~1e-8
        assert np.allclose(res.u[n][:3], u[:3] / 2, atol=1e-6 * umax), n


def test_redutor_pesa_como_tronco_de_cone():
    od2, t2, L = 114.3, 6.02, 600.0
    els = [elemento(10, 20, [2000, 0, 0]), elemento(20, 30, [L, 0, 0], redutor={"od2": od2, "t2": t2}),
           elemento(30, 40, [2000, 0, 0], od=od2, t=t2)]
    m = modelo(els, [Restricao(10, "ANC"), Restricao(40, "ANC")])
    an = Analise(m)
    F, _ = _somas(an, an.rodar("WNC"))

    def area(f):                                                 # seção do tubo a uma fração f do comprimento
        od, t = OD + f * (od2 - OD), T + f * (t2 - T)
        return np.pi / 4 * (od ** 2 - (od - 2 * t) ** 2)
    fs = np.linspace(0, 1, 2001)
    exato = np.trapezoid([area(f) for f in fs], fs) * L
    W = (area(0) * 2000 + exato + area(1) * 2000) * RHO * G
    assert F[1] == pytest.approx(W, rel=1e-3)
    assert malha.DEGRAUS_REDUTOR >= 10


def test_pressao_enrijece_a_curva_como_o_apendice_d():
    """k ÷ [1 + 6(P/E)(r2/T)^(7/3)(R/r2)^(1/3)] com a maior pressão: curva com pressão desloca menos"""
    from modelos_sinteticos import em_L
    sem = em_L(T1=150.0, apoio=False)
    com = copy.deepcopy(sem)
    for e in com.elementos:
        e.P = [0.0, 8.0] + [0.0] * 7                              # só P2 (a maior vale mesmo fora do caso)
    k0 = malha.flexibilidade_curva(sem.elementos[1])
    k1 = malha.flexibilidade_curva(com.elementos[1])
    e = com.elementos[1]
    Tp, R = e.t, e.curva.raio
    r2 = (e.od - Tp) / 2
    assert k1 == pytest.approx(k0 / (1 + 6 * 8.0 / e.E * (r2 / Tp) ** (7 / 3) * (R / r2) ** (1 / 3)), rel=1e-12)
    r0 = np.abs(Analise(sem).rodar("T1").reacoes[0][:3]).max()
    r1 = np.abs(Analise(com).rodar("T1").reacoes[0][:3]).max()
    assert r1 > r0                                                # mais rígida → reação térmica maior


# ---------------------------------------------------------------------- tensões B31.3 contra a conta à mão
def _sl(Sa, Sb, St):
    return float(np.hypot(abs(Sa) + Sb, 2 * St))


@pytest.mark.parametrize("corr", [0.0, 1.5])
def test_tensao_sustentada_balanco_reto_a_mao(corr):
    """balanço de 3 m: força Fy e torque Mx na ponta, pressão P1. Na raiz: Sb = M/Z_c, St = Mt/(2 Z_c),
    Sa = P d_c²/(D² − d_c²) (SUS: seção corroída)"""
    from piperan import casos as C
    from piperan.elementos import Secao
    from piperan.modelo import Caso
    L, Fy, Mx, P = 3000.0, -4000.0, 2.5e6, 3.0
    m = modelo([elemento(10, 20, [L, 0, 0], P=[P] + [0.0] * 8, corrosao=corr)], [Restricao(10, "ANC")])
    m.forcas = {20: [np.array([0, Fy, 0, Mx, 0, 0], float)] + [None] * 8}
    m.casos = [Caso(1, "SUS", "F1+P1")]
    r = C.rodar(m, pulados=[])[1]
    raiz = next(t for t in r.tensoes if t.no == 10)
    sec = Secao(OD, T - corr)
    dc = sec.di
    Sb, St = abs(Fy) * L / sec.Z, Mx / (2 * sec.Z)
    Sa = P * dc ** 2 / (OD ** 2 - dc ** 2)
    assert raiz.flexao == pytest.approx(Sb, rel=1e-6)
    assert raiz.torcao == pytest.approx(St, rel=1e-6)
    assert raiz.axial == pytest.approx(Sa, rel=1e-6)
    assert raiz.codigo == pytest.approx(_sl(Sa, Sb, St), rel=1e-6)
    assert raiz.circ == pytest.approx(P * dc / (2 * (T - corr)), rel=1e-9)


def test_tensao_na_curva_fora_do_plano_usa_io_a_mao():
    """balanço em L no plano XZ, força em Y na ponta: nas pontas do arco o momento é só fora do plano + torção;
    Sb = io·Mo/Z com io = 0,75/h^(2/3), h = T·R/r2²"""
    from piperan import casos as C
    from piperan.elementos import Secao
    from piperan.modelo import Caso, Curva
    R, Fy = 229.0, -3000.0
    m = modelo([elemento(10, 20, [3000, 0, 0], curva=Curva(R)), elemento(20, 30, [0, 0, 2500])],
               [Restricao(10, "ANC")])
    m.forcas = {30: [np.array([0, Fy, 0, 0, 0, 0], float)] + [None] * 8}
    m.casos = [Caso(1, "SUS", "F1")]
    an = Analise(m)
    r = C.rodar(m, an=an, pulados=[])[1]
    r2 = (OD - T) / 2
    h = T * R / r2 ** 2
    io = max(0.75 / h ** (2 / 3), 1.0)
    Z = Secao(OD, T).Z
    ponta = an.malha.pos[30]
    F = np.array([0, Fy, 0.0])
    arco = [k for k, t in enumerate(an.malha.trechos) if t.geo.arco]
    vistos = 0
    for tp in r.tensoes:
        if tp.trecho not in arco or tp.sif_out <= 1.0:
            continue
        t = an.malha.trechos[tp.trecho]
        p = an.malha.pos[tp.no]
        Mv = np.cross(ponta - p, F)                               # momento da força da ponta na seção
        tang = t.geo.tangente(0.0 if tp.no == t.a else t.geo.L) if hasattr(t.geo, "tangente") else None
        if tang is None:
            c = t.geo.c
            tang = np.cross(t.geo.w, p - c)
            tang /= np.linalg.norm(tang)
        Mt = float(Mv @ tang)
        Mo = float(np.linalg.norm(Mv - Mt * tang))
        assert tp.sif_out == pytest.approx(io, rel=1e-9)
        assert tp.flexao == pytest.approx(io * Mo / Z, rel=1e-6), tp.no
        assert tp.torcao == pytest.approx(abs(Mt) / (2 * Z), rel=1e-6, abs=1e-6), tp.no
        vistos += 1
    assert vistos >= 2


@pytest.mark.parametrize("semente", SEMENTES)
def test_faixa_de_expansao_igual_ao_termico_sozinho_em_modelo_linear(semente):
    """modelo linear: L1 (W+T1+P1) − L2 (W+P1) = T1 → SE (seção nominal, sem pressão) = tensão do caso T1 sozinho"""
    from piperan import casos as C
    from piperan.modelo import Caso
    m = aleatorio(semente)
    for e in m.elementos:
        e.corrosao = 1.0                                          # EXP é na seção nominal: corrosão não pode entrar
    m.casos = [Caso(1, "OPE", "W+T1+P1"), Caso(2, "SUS", "W+P1"), Caso(3, "EXP", "L3=L1-L2"), Caso(4, "OPE", "T1")]
    r = C.rodar(m, pulados=[])
    se = {(t.trecho, t.no): t.codigo for t in r[3].tensoes}
    so = {(t.trecho, t.no): t.codigo for t in r[4].tensoes}
    assert se.keys() == so.keys()
    esc = max(so.values())
    for k, v in so.items():
        assert se[k] == pytest.approx(v, rel=1e-6, abs=1e-6 * esc), k


# ---------------------------------------------------------------------- arquivo .pfm: nada se perde
def _igual(a, b, caminho="modelo"):
    """comparação recursiva (dataclass, dict, lista, tupla, numpy, float) — devolve a 1ª diferença ou None"""
    from dataclasses import fields, is_dataclass
    if is_dataclass(a):
        if type(a) is not type(b):
            return f"{caminho}: tipo {type(a).__name__} × {type(b).__name__}"
        for f in fields(a):
            d = _igual(getattr(a, f.name), getattr(b, f.name), f"{caminho}.{f.name}")
            if d:
                return d
        return None
    if isinstance(a, dict):
        if not isinstance(b, dict) or set(map(str, a)) != set(map(str, b)):
            return f"{caminho}: chaves {sorted(map(str, a))} × {sorted(map(str, b)) if isinstance(b, dict) else b}"
        bb = {str(k): v for k, v in b.items()}
        for k, v in a.items():
            d = _igual(v, bb[str(k)], f"{caminho}[{k!r}]")
            if d:
                return d
        return None
    if isinstance(a, (list, tuple)) or isinstance(a, np.ndarray):
        if a is None or b is None or len(a) != len(b):
            return f"{caminho}: {a!r} × {b!r}"
        for i, (x, y) in enumerate(zip(a, b)):
            d = _igual(x, y, f"{caminho}[{i}]")
            if d:
                return d
        return None
    if isinstance(a, (float, int, np.floating, np.integer)) and not isinstance(a, bool) and b is not None \
            and not isinstance(b, (str, bool)):
        return None if np.isclose(float(a), float(b), rtol=1e-12, atol=0) else f"{caminho}: {a!r} × {b!r}"
    return None if a == b else f"{caminho}: {a!r} × {b!r}"


def test_pfm_guarda_tudo_do_modelo(tmp_path):
    """modelo com tudo o que a tela permite: salvar → abrir tem de devolver campo por campo (não só o resultado)"""
    from piperan import projeto
    from piperan.modelo import Caso
    from test_escrever_cii import _modelo_do_zero
    m = _modelo_do_zero()
    m.restricoes += [Restricao(70, "MOLA", mola="variavel", rigidez=55.0, carga_fria=1200.0, variacao=0.2, tag="SP-1"),
                     Restricao(80, "GUI", folga=2.0, atrito=0.2), Restricao(60, "LIM", folga=5.0),
                     Restricao(50, "X", cnode=19, folga=1.0)]
    m.casos = [Caso(1, "OPE", "W+T1+P1", atrito=0.5), Caso(2, "SUS", "W+P1"),
               Caso(3, "EXP", "L3=L1-L2", metodo="ALG"), Caso(4, "OCC", "L4=L2+L1", metodo="SCALAR", atrito=0.0)]
    m.nome, m.notas, m.t_ambiente, m.incremento = "Linha de teste", "nota 1\nnota 2 — ç ã °", 25.0, 5
    m.elementos[1].nome, m.elementos[1].linha, m.elementos[1].tol_fabricacao = "trecho A", "L-01", 12.5
    p = projeto.salvar(m, tmp_path / "x")
    b = projeto.carregar(p)
    d = _igual(m, b)
    assert d is None, d


# ---------------------------------------------------------------------- nós internos das curvas (18, 19…)
def _com_coisas_na_curva():
    from piperan.modelo import Intersecao
    from test_escrever_cii import _modelo_do_zero
    m = _modelo_do_zero()                                         # curva 10→20 com nós 18 e 19; Restricao(19, "-Y")
    m.forcas[18] = [np.ones(6)] + [None] * 8
    m.intersecoes.append(Intersecao(19, 3))
    return m


def test_excluir_elemento_nao_apaga_o_que_esta_em_no_de_curva():
    """excluir QUALQUER elemento apagava suporte, força e tê dos nós internos das curvas (não são DE/PARA)"""
    from piperan import projeto
    m = _com_coisas_na_curva()
    projeto.excluir(m, len(m.elementos) - 1)                      # longe da curva
    assert any(r.no == 19 and r.tipo == "-Y" for r in m.restricoes)
    assert 18 in m.forcas and any(t.no == 19 for t in m.intersecoes)


def test_suporte_em_no_de_curva_nao_e_erro_no_verificar():
    from piperan import projeto
    assert not [e for e in projeto.preparar(_com_coisas_na_curva()) if "19" in e or "18" in e]


def test_dividir_e_continuar_nao_reusam_no_de_curva():
    from piperan import edicao, projeto
    from piperan.modelo import Curva
    m = modelo([elemento(10, 30, [3000, 0, 0]), elemento(30, 40, [3000, 0, 0], curva=Curva(229.0, nos=[(20, 0.0)])),
                elemento(40, 50, [0, 0, 3000])], [Restricao(10, "ANC"), Restricao(50, "ANC")])
    k = projeto.dividir(m, 0)                                     # meio de 10→30 seria 20 = nó da curva
    assert m.elementos[k].de != 20 and m.elementos[k].de not in (10, 30, 40, 50)
    m2 = modelo([elemento(10, 20, [3000, 0, 0], curva=Curva(229.0, nos=[(28, 0.0), (30, "M")])),
                 elemento(20, 25, [0, 0, 3000])], [Restricao(10, "ANC"), Restricao(25, "ANC")])
    i = projeto.continuar(m2)
    assert m2.elementos[i].para not in edicao.nos_usados(m2) - {m2.elementos[i].para} | {30}


def test_restricao_em_no_de_curva_aparece_no_quadro_do_elemento():
    import os
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    QtW = pytest.importorskip("PySide6.QtWidgets")
    QtW.QApplication.instance() or QtW.QApplication([])
    from interface.entrada import Entrada
    m = _com_coisas_na_curva()
    ent = Entrada()
    ent.carregar(m, 0)                                            # elemento 10→20 (a curva)
    assert any(r is not None and r.no == 19 for r in ent.q["rest"].dados)


@pytest.mark.parametrize("semente", SEMENTES[:4])
def test_girar_o_modelo_todo_em_y_pela_edicao_nao_muda_as_tensoes(semente):
    from piperan import casos as C
    from piperan import edicao
    from piperan.modelo import Caso
    from test_verificacao_geral import _tensoes
    m = aleatorio(semente)                                        # só ANC e Y: invariantes ao girar em torno de Y
    casos = [Caso(1, "OPE", "W+T1+P1"), Caso(2, "SUS", "W+P1")]
    m.casos = casos
    base = C.rodar(copy.deepcopy(m), pulados=[])
    edicao.girar(m, 0, len(m.elementos) - 1, "Y", 90.0)
    r = C.rodar(m, pulados=[])
    for n in (1, 2):
        assert np.allclose(_tensoes(r, n), _tensoes(base, n), rtol=1e-6, atol=1e-5)
