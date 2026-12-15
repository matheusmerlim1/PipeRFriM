"""Verificação geral, parte 5 — o motor contra um pórtico 3D resolvido À PARTE, aqui no teste:
  - viga de Timoshenko clássica (12×12, Φ = 12EI/(G·As·L²), As = A/2 como o CAESAR), montagem e engaste exato;
  - polilinha aleatória (direções quaisquer, não só nos eixos), Ø diferente por trecho, ANC nas pontas e
    às vezes uma restrição X/Y/Z bilateral no meio;
  - força F1 (6 componentes) num nó e peso W: deslocamentos dos vértices e reações iguais.
"""
import numpy as np
import pytest

from modelos_sinteticos import elemento, modelo
from piperan.modelo import Restricao
from piperan.solver import Analise

G0 = 9.80665
DIAM = [(60.325, 3.912), (114.3, 6.02), (168.275, 7.112), (273.05, 9.271)]


def _k_local(E, nu, od, t, L):
    G = E / (2 * (1 + nu))
    di = od - 2 * t
    A = np.pi / 4 * (od ** 2 - di ** 2)
    I = np.pi / 64 * (od ** 4 - di ** 4)
    J, As = 2 * I, A / 2
    ph = 12 * E * I / (G * As * L * L)
    k = np.zeros((12, 12))
    k[0, 0] = k[6, 6] = E * A / L; k[0, 6] = k[6, 0] = -E * A / L
    k[3, 3] = k[9, 9] = G * J / L; k[3, 9] = k[9, 3] = -G * J / L
    c = E * I / ((1 + ph) * L ** 3)
    for v, th, s in ((1, 5, 1), (2, 4, -1)):                       # flexão no plano xy (v, θz) e xz (w, −θy)
        a, b = v, v + 6
        ta, tb = th, th + 6
        k[a, a] = k[b, b] = 12 * c; k[a, b] = k[b, a] = -12 * c
        k[a, ta] = k[ta, a] = k[a, tb] = k[tb, a] = s * 6 * L * c
        k[b, ta] = k[ta, b] = k[b, tb] = k[tb, b] = -s * 6 * L * c
        k[ta, ta] = k[tb, tb] = (4 + ph) * L * L * c
        k[ta, tb] = k[tb, ta] = (2 - ph) * L * L * c
    return k, A


def _eixos(d):
    x = d / np.linalg.norm(d)
    a = np.array([0.0, 1.0, 0.0]) if abs(x[1]) < 0.9 else np.array([1.0, 0.0, 0.0])
    z = np.cross(x, a); z /= np.linalg.norm(z)
    return np.array([x, np.cross(z, x), z])


def _portico(nos, els, fixos, F):
    """nos: {no: pos}; els: [(a, b, E, nu, od, t, q (3,) N/mm)]; fixos: {no: [gl…]} → (u por nó, reação por nó)"""
    idx = {n: i for i, n in enumerate(nos)}
    K = np.zeros((6 * len(nos),) * 2)
    P = np.zeros(6 * len(nos))
    for n, f in F.items():
        P[6 * idx[n]:6 * idx[n] + 6] += f
    for a, b, E, nu, od, t, q, *dil in els:                        # dil: alongamento livre (3,) da dilatação
        d = nos[b] - nos[a]
        L = np.linalg.norm(d)
        kl, _ = _k_local(E, nu, od, t, L)
        R = _eixos(d)
        T = np.kron(np.eye(4), R)
        kg = T.T @ kl @ T
        g = np.r_[6 * idx[a]:6 * idx[a] + 6, 6 * idx[b]:6 * idx[b] + 6]
        K[np.ix_(g, g)] += kg
        # carga distribuída uniforme: engaste igual ao de Euler (vale também para Timoshenko)
        ql = R @ q
        fe = np.zeros(12)
        fe[0:3] = fe[6:9] = ql * L / 2
        fe[5], fe[11] = ql[1] * L * L / 12, -ql[1] * L * L / 12
        fe[4], fe[10] = -ql[2] * L * L / 12, ql[2] * L * L / 12
        P[g] += T.T @ fe
        if dil:                                                    # dilatação: carga = K·(alongamento livre em b)
            u0 = np.zeros(12); u0[6:9] = dil[0]
            P[g] += kg @ u0
    presos = sorted(6 * idx[n] + j for n, gl in fixos.items() for j in gl)
    livres = [i for i in range(len(P)) if i not in set(presos)]
    u = np.zeros(len(P))
    u[livres] = np.linalg.solve(K[np.ix_(livres, livres)], P[livres])
    reac = K @ u - P                                              # Ku = P + R → R = força do apoio SOBRE o tubo
    return ({n: u[6 * i:6 * i + 6] for n, i in idx.items()},
            {n: reac[6 * idx[n]:6 * idx[n] + 6] for n in fixos})


def _caso(semente):
    rng = np.random.default_rng(4100 + semente)
    n = int(rng.integers(2, 6))
    els, nos, no = [], {10: np.zeros(3)}, 10
    for i in range(n):
        d = rng.normal(size=3)
        if rng.random() < 0.4:                                    # às vezes no eixo
            d = np.eye(3)[int(rng.integers(3))] * rng.choice([-1, 1])
        d = d / np.linalg.norm(d) * rng.uniform(1500, 5000)
        od, t = DIAM[int(rng.integers(len(DIAM)))]
        els.append(elemento(no, no + 10, d, od=od, t=t, E=2.03e5, E_quente=[2.03e5] * 9,
                            rho_tubo=7.833e-6 * rng.uniform(0.8, 1.2)))
        nos[no + 10] = nos[no] + d
        no += 10
    rest = [Restricao(10, "ANC"), Restricao(no, "ANC")]
    fixos = {10: list(range(6)), no: list(range(6))}
    if n >= 3 and rng.random() < 0.6:                             # restrição bilateral num vértice do meio
        m = int(rng.integers(2, n)) * 10
        eixo = ["X", "Y", "Z"][int(rng.integers(3))]
        rest.append(Restricao(m, eixo))
        fixos[m] = ["XYZ".index(eixo)]
    alvo = int(rng.integers(2, n + 1)) * 10 if n > 1 else 20
    f = np.concatenate([rng.uniform(-5e3, 5e3, 3), rng.uniform(-5e6, 5e6, 3)])
    return els, nos, rest, fixos, alvo, f


def _comparar(r, mod, ref_u, ref_r, nos):
    escala_u = max(np.abs(v[:3]).max() for v in ref_u.values()) + 1e-12
    for n in nos:
        assert np.allclose(r.u[n][:3], ref_u[n][:3], atol=2e-4 * escala_u, rtol=1e-4), n
    for i, q in enumerate(mod.restricoes):
        F = np.asarray(r.reacoes[i])
        esc = np.abs(F).max() + 1.0
        if q.tipo == "ANC":
            assert np.allclose(F[:3], ref_r[q.no][:3], atol=1e-4 * esc + 0.5), (i, F, ref_r[q.no])
            assert np.allclose(F[3:], ref_r[q.no][3:], atol=1e-4 * esc + 500), (i, F, ref_r[q.no])
        else:
            j = "XYZ".index(q.tipo)
            assert np.linalg.norm(F[:3]) == pytest.approx(abs(ref_r[q.no][j]), rel=1e-4, abs=0.5)


@pytest.mark.parametrize("semente", range(20))
def test_forca_igual_ao_portico_independente(semente):
    els, nos, rest, fixos, alvo, f = _caso(semente)
    mod = modelo(els, rest)
    mod.forcas = {alvo: [f] + [None] * 8}
    r = Analise(mod).rodar("F1")
    lig = [(e.de, e.para, e.E, e.nu, e.od, e.t, np.zeros(3)) for e in els]
    ref_u, ref_r = _portico(nos, lig, fixos, {alvo: f})
    _comparar(r, mod, ref_u, ref_r, nos)


@pytest.mark.parametrize("semente", range(20))
def test_peso_igual_ao_portico_independente(semente):
    els, nos, rest, fixos, _, _ = _caso(semente)
    mod = modelo(els, rest)
    r = Analise(mod).rodar("W")
    lig = []
    for e in els:
        _, A = _k_local(e.E, e.nu, e.od, e.t, 1.0)
        lig.append((e.de, e.para, e.E, e.nu, e.od, e.t, np.array([0.0, -e.rho_tubo * A * G0, 0.0])))
    ref_u, ref_r = _portico(nos, lig, fixos, {})
    _comparar(r, mod, ref_u, ref_r, nos)


# ---------------------------------------------------------------- curva: balanço com carga na ponta
def _flex_ponta(trechos, rt, E, nu, od, t, k):
    """compliância 6×6 da ponta rt de um balanço feito de trechos [(função s→(r, tangente), L, é_curva)]:
    ∫ Hᵀ C H ds (Castigliano), C = diag(1/EA, 1/GAs, 1/GAs, 1/GJ, k/EI, k/EI) — k só na curva"""
    G = E / (2 * (1 + nu))
    di = od - 2 * t
    A = np.pi / 4 * (od ** 2 - di ** 2)
    I = np.pi / 64 * (od ** 4 - di ** 4)
    Fl = np.zeros((6, 6))
    for ponto, L, curva in trechos:
        C = np.diag([1 / (E * A), 2 / (G * A), 2 / (G * A), 1 / (G * 2 * I), (k if curva else 1) / (E * I),
                     (k if curva else 1) / (E * I)])
        s, w = np.polynomial.legendre.leggauss(200)
        for si, wi in zip((s + 1) * L / 2, w * L / 2):
            r, tg = ponto(si)
            R = _eixos(tg)
            S = np.array([[0, -(rt - r)[2], (rt - r)[1]], [(rt - r)[2], 0, -(rt - r)[0]], [-(rt - r)[1], (rt - r)[0], 0]])
            H = np.kron(np.eye(2), R) @ np.block([[np.eye(3), np.zeros((3, 3))], [S, np.eye(3)]])
            Fl += wi * H.T @ C @ H
    return Fl


@pytest.mark.parametrize("semente", range(16))
def test_curva_em_balanco_igual_a_integracao_independente(semente):
    """ANC — reto — curva (raio 1…5 D, ângulo 20°…160°, plano qualquer) — reto — ponta livre com força e momento.
    k = 1,65/h, h = T·R/r2² (B31.3 D300, P = 0); deslocamento da ponta = compliância integrada à parte × carga"""
    from piperan.modelo import Curva
    rng = np.random.default_rng(5200 + semente)
    od, t = DIAM[int(rng.integers(len(DIAM)))]
    E, nu = 2.03e5, 0.3
    Rc = od * float(rng.uniform(1.0, 5.0))
    th = np.radians(float(rng.uniform(20, 160)))
    u1 = rng.normal(size=3); u1 /= np.linalg.norm(u1)
    p = rng.normal(size=3); p -= (p @ u1) * u1; p /= np.linalg.norm(p)
    u2 = np.cos(th) * u1 + np.sin(th) * p
    tg = Rc * np.tan(th / 2)
    L1, L2 = tg + float(rng.uniform(500, 3000)), tg + float(rng.uniform(500, 3000))
    V = L1 * u1
    T1, T2, ponta = V - tg * u1, V + tg * u2, V + L2 * u2
    centro = T1 + Rc * p
    kw = dict(od=od, t=t, E=E, E_quente=[E] * 9, nu=nu, rho_tubo=0.0)
    els = [elemento(10, 20, L1 * u1, curva=Curva(Rc), **kw), elemento(20, 30, L2 * u2, **kw)]
    mod = modelo(els, [Restricao(10, "ANC")])
    f = np.concatenate([rng.uniform(-3e3, 3e3, 3), rng.uniform(-3e6, 3e6, 3)])
    mod.forcas = {30: [f] + [None] * 8}
    r = Analise(mod).rodar("F1")
    r2 = (od - t) / 2
    k = max(1.0, 1.65 / (t * Rc / r2 ** 2))

    def arco(s):
        a = s / Rc
        pos = centro + Rc * (-np.cos(a) * p + np.sin(a) * u1)
        return pos, np.cos(a) * u1 + np.sin(a) * p
    trechos = [(lambda s: (s * u1, u1), L1 - tg, False), (arco, Rc * th, True),
               (lambda s: (T2 + s * u2, u2), L2 - tg, False)]
    u_ref = _flex_ponta(trechos, ponta, E, nu, od, t, k) @ f
    for j in (slice(0, 3), slice(3, 6)):                          # translações e rotações, cada uma na sua escala
        assert np.allclose(r.u[30][j], u_ref[j], rtol=1e-3, atol=1e-3 * np.abs(u_ref[j]).max()), (r.u[30], u_ref)


@pytest.mark.parametrize("semente", range(16))
def test_dilatacao_igual_ao_portico_independente(semente):
    """T1 diferente por trecho; alongamento livre = ε(T)·d com ε do mesmo banco (TE-1) — o resto é independente"""
    from piperan import materiais
    els, nos, rest, fixos, _, _ = _caso(semente)
    rng = np.random.default_rng(semente)
    lig = []
    for e in els:
        e.T = [float(rng.uniform(40, 350))] + [0.0] * 8
        eps = materiais.deformacao_termica(e.material, e.T[0], 21.11, e.material_no)
        lig.append((e.de, e.para, e.E, e.nu, e.od, e.t, np.zeros(3), eps * e.d))
    mod = modelo(els, rest)
    assert mod.t_ambiente == pytest.approx(21.11, abs=0.01)
    r = Analise(mod).rodar("T1")
    ref_u, ref_r = _portico(nos, lig, fixos, {})
    _comparar(r, mod, ref_u, ref_r, nos)


@pytest.mark.parametrize("semente", range(12))
def test_junta_obliqua_em_balanco(semente):
    """ANC — junta de comprimento zero (eixo = o do tubo seguinte, direção qualquer; ka/kt/kb/kr aleatórios, às vezes
    omitidos = rígidos) — tubo — ponta com força e momento: compliância = molas da junta levadas à ponta + tubo"""
    rng = np.random.default_rng(6300 + semente)
    od, t = DIAM[int(rng.integers(len(DIAM)))]
    E, nu = 2.03e5, 0.3
    u = rng.normal(size=3); u /= np.linalg.norm(u)
    L = float(rng.uniform(800, 4000))
    j = {"ka": rng.uniform(50, 5e3), "kt": rng.uniform(20, 2e3), "kb": rng.uniform(1e6, 1e9), "kr": rng.uniform(1e6, 1e9)}
    for c in list(j):
        if rng.random() < 0.25:
            j[c] = None
    kw = dict(od=od, t=t, E=E, E_quente=[E] * 9, nu=nu, rho_tubo=0.0)
    els = [elemento(10, 15, [0, 0, 0], junta=dict(j), **kw), elemento(15, 20, L * u, **kw)]
    mod = modelo(els, [Restricao(10, "ANC")])
    f = np.concatenate([rng.uniform(-1e3, 1e3, 3), rng.uniform(-1e6, 1e6, 3)])
    mod.forcas = {20: [f] + [None] * 8}
    r = Analise(mod).rodar("F1")
    rt = L * u
    Fl = _flex_ponta([(lambda s: (s * u, u), L, False)], rt, E, nu, od, t, 1.0)
    cj = np.array([1 / j["ka"] if j["ka"] else 0, 1 / j["kt"] if j["kt"] else 0, 1 / j["kt"] if j["kt"] else 0,
                   1 / j["kr"] if j["kr"] else 0, 1 / j["kb"] if j["kb"] else 0, 1 / j["kb"] if j["kb"] else 0])
    S = np.array([[0, -rt[2], rt[1]], [rt[2], 0, -rt[0]], [-rt[1], rt[0], 0]])
    H = np.kron(np.eye(2), _eixos(u)) @ np.block([[np.eye(3), np.zeros((3, 3))], [S, np.eye(3)]])
    u_ref = (Fl + H.T @ np.diag(cj) @ H) @ f
    for k in (slice(0, 3), slice(3, 6)):
        assert np.allclose(r.u[20][k], u_ref[k], rtol=1e-4, atol=1e-4 * np.abs(u_ref[k]).max()), (j, r.u[20], u_ref)


def _esforcos_extremos(nos, lig, u):
    """por elemento: forças internas (local) nas duas pontas, do pórtico independente (só dilatação, sem q)"""
    out = []
    for a, b, E, nu, od, t, q, *dil in lig:
        d = nos[b] - nos[a]
        kl, A = _k_local(E, nu, od, t, np.linalg.norm(d))
        R = _eixos(d)
        T = np.kron(np.eye(4), R)
        ue = np.concatenate([u[a], u[b]])
        if dil:
            ue[6:9] -= dil[0]                                     # só a parte que vira esforço
        out.append((a, b, kl @ T @ ue, od, t, A))                 # forças dos nós SOBRE o elemento (local)
    return out


@pytest.mark.parametrize("semente", range(16))
def test_tensao_de_expansao_igual_a_calculada_a_mao(semente):
    """EXP = OPE(T1) − SUS: Se = √((|N|/A + |Mb|/Z)² + (2·Mt/2Z)²) em cada vértice com os esforços do pórtico
    independente (trechos retos, SIF 1)"""
    from piperan import casos as C
    from piperan import materiais
    from piperan.modelo import Caso
    els, nos, rest, fixos, _, _ = _caso(semente)
    rng = np.random.default_rng(semente + 77)
    lig = []
    for e in els:
        e.rho_tubo = 0.0
        e.T = [float(rng.uniform(40, 350))] + [0.0] * 8
        eps = materiais.deformacao_termica(e.material, e.T[0], 21.11, e.material_no)
        lig.append((e.de, e.para, e.E, e.nu, e.od, e.t, np.zeros(3), eps * e.d))
    mod = modelo(els, rest)
    mod.casos = [Caso(1, "OPE", "W+T1"), Caso(2, "SUS", "W"), Caso(3, "EXP", "L3=L1-L2")]
    r = C.rodar(mod, pulados=[])
    ref_u, _ = _portico(nos, lig, fixos, {})
    esperado = {}
    for a, b, f, od, t, A in _esforcos_extremos(nos, lig, ref_u):
        Z = np.pi / 32 * (od ** 4 - (od - 2 * t) ** 4) / od
        for no, ff in ((a, f[:6]), (b, f[6:])):
            Se = np.hypot(abs(ff[0]) / A + np.hypot(ff[4], ff[5]) / Z, 2 * abs(ff[3]) / (2 * Z))
            esperado[no] = max(esperado.get(no, 0.0), Se)
    obtido = {}
    for tp in r[3].tensoes:
        if tp.no in esperado:
            obtido[tp.no] = max(obtido.get(tp.no, 0.0), tp.codigo)
    for no, Se in esperado.items():
        assert obtido[no] == pytest.approx(Se, rel=1e-4, abs=1e-3), (no, obtido[no], Se)
