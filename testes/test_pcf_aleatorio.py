"""PCF ALEATÓRIO: trechos retos nos eixos, curva 1,5 D em cada mudança de direção, válvula flangeada no meio de
alguns trechos, suportes ao longo dos tubos; componentes em ordem embaralhada no arquivo (há exportadores assim).
  - comprimento: Σ|ΔX,ΔY,ΔZ| do modelo = Σ retos + Σ válvulas + 2R por curva (tangentes até o vértice);
  - cada suporte vira restrição num nó na posição dele; ordem dos componentes no arquivo não muda o modelo;
  - peso: ancorado nas pontas, Σ reações = aço (comprimento pelo eixo, com o arco) + válvulas.
"""
import numpy as np
import pytest

from piperan import pcf, projeto
from piperan.solver import Analise
from test_pcf import CAB, _pt

BORE, R = 152.4, 228.6                       # 6": curva de raio longo
EIXOS = [np.array(v, float) for v in ((1, 0, 0), (0, 1, 0), (-1, 0, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1))]


def _rota(rng):
    """lista de componentes (texto) e o que se espera deles"""
    n = int(rng.integers(3, 7))
    ds = [EIXOS[0]]
    while len(ds) < n:
        d = EIXOS[int(rng.integers(len(EIXOS)))]
        if abs(d @ ds[-1]) < 0.5:                                 # só 90°
            ds.append(d)
    comps, sups, valvulas = [], [], []
    p = np.zeros(3)
    reto_total = 0.0
    for k, d in enumerate(ds):
        L = float(rng.uniform(2000, 4000))
        a = p + (R * d if k > 0 else 0)                           # começa depois da curva anterior
        b = p + L * d - (R * d if k + 1 < n else 0)               # termina antes da curva seguinte
        if rng.random() < 0.5 and np.linalg.norm(b - a) > 1500:   # válvula flangeada no meio
            m1 = a + (b - a) * 0.4
            m2 = m1 + 400 * d
            comps += [f"PIPE\n    END-POINT {_pt(a)}\n    END-POINT {_pt(m1)}\n",
                      f"VALVE\n    END-POINT {_pt(m1)}\n    END-POINT {_pt(m2)}\n    SKEY VVFL\n"
                      f"    COMPONENT-ATTRIBUTE8 150 KG\n",
                      f"PIPE\n    END-POINT {_pt(m2)}\n    END-POINT {_pt(b)}\n"]
            valvulas.append(400.0)
            reto_total += np.linalg.norm(b - a) - 400
        else:
            comps.append(f"PIPE\n    END-POINT {_pt(a)}\n    END-POINT {_pt(b)}\n")
            reto_total += np.linalg.norm(b - a)
        if abs(d[2]) < 0.5 and np.linalg.norm(b - a) > 1200:     # suporte por baixo (PCF: Z é vertical)
            s = a + (b - a) * 0.15
            comps.append(f"SUPPORT\n    CO-ORDS {_pt(s)}\n    SKEY 01HG\n    SUPPORT-DIRECTION UP\n")
            sups.append(s)
        p = p + L * d
        if k + 1 < n:                                             # curva no vértice p
            d2 = ds[k + 1]
            e1, e2 = p - R * d, p + R * d2
            centro = p                                            # PCF: CENTRE-POINT = vértice (tangentes)
            comps.append(f"ELBOW\n    END-POINT {_pt(e1)}\n    END-POINT {_pt(e2)}\n    CENTRE-POINT "
                         f"{centro[0]:.4f} {centro[1]:.4f} {centro[2]:.4f}\n    SKEY ELBW\n    ANGLE 9000\n"
                         f"    BEND-RADIUS {R}\n")
    return comps, sups, valvulas, reto_total, n - 1


def _modelo(tmp_path, comps, nome):
    p = tmp_path / nome
    p.write_text(CAB + "".join(comps), encoding="latin1")
    return pcf.converter(p)


@pytest.mark.parametrize("semente", range(16))
def test_pcf_aleatorio(semente, tmp_path):
    rng = np.random.default_rng(700 + semente)
    comps, sups, valvulas, reto, n_curvas = _rota(rng)
    mod, av = _modelo(tmp_path, comps, "a.pcf")
    L_mod = sum(float(np.linalg.norm(e.d)) for e in mod.elementos)
    assert L_mod == pytest.approx(reto + sum(valvulas) + 2 * R * n_curvas, abs=0.05), av
    assert sum(e.curva is not None for e in mod.elementos) == n_curvas, av
    pos = mod.nos()
    for s in sups:                                                # cada suporte: restrição num nó na posição
        s = np.array([s[0], s[2], -s[1]])                         # PCF (L, N, cima) → modelo (X, Y cima, Z = −N)
        assert any(np.linalg.norm(pos[q.no] - s) < 0.5 for q in mod.restricoes if q.no in pos), (s, av)
    assert len(mod.restricoes) == len(sups), av
    emb = list(comps)                                             # ordem embaralhada no arquivo
    rng.shuffle(emb)
    mod2, _ = _modelo(tmp_path, emb, "b.pcf")
    assert sum(float(np.linalg.norm(e.d)) for e in mod2.elementos) == pytest.approx(L_mod, abs=0.05)
    assert len(mod2.elementos) == len(mod.elementos) and len(mod2.restricoes) == len(mod.restricoes)
    # peso: ancora as duas pontas e compara com o aço pelo eixo (arco) + válvulas
    from piperan.modelo import Restricao
    pontas = [n for n in {x for e in mod.elementos for x in (e.de, e.para)}
              if sum(n in (e.de, e.para) for e in mod.elementos) == 1]
    mod.restricoes += [Restricao(n, "ANC") for n in pontas]
    projeto.preparar(mod)
    for e in mod.elementos:
        e.rho_fluido = 0.0
    an = Analise(mod)
    Ry = sum(np.asarray(v)[1] for v in an.rodar("W").reacoes.values())
    tubo = next(e for e in mod.elementos if e.rigido is None)
    from piperan.malha import peso_linear
    q = peso_linear(tubo, 1.0)
    L_eixo = reto + 2 * R * n_curvas - n_curvas * (2 * R - np.pi / 2 * R)
    assert Ry == pytest.approx(q * L_eixo + 150 * 9.80665 * len(valvulas), rel=1e-4)


# ---------------------------------------------------------------- tê + redução + guias
DIRS = {"EAST": (1, 0, 0), "WEST": (-1, 0, 0), "NORTH": (0, 1, 0), "SOUTH": (0, -1, 0)}


@pytest.mark.parametrize("semente", range(12))
def test_pcf_te_reducao_guias(semente, tmp_path):
    """corrida 6" em X com tê no meio; ramal (Norte ou para cima) reduz para 4" por REDUCER-CONCENTRIC;
    guias EAST/NORTH no meio dos tubos: tipo certo no nó certo, 1 interseção com 3 elementos, Ø 6"→4" no ramal"""
    from test_pcf import tubo
    rng = np.random.default_rng(900 + semente)
    L1, L2, Lr, Lr2 = (float(rng.uniform(1500, 3500)) for _ in range(4))
    br = np.array((0, 1, 0) if rng.random() < 0.5 else (0, 0, 1), float)
    c = np.array([L1 + 150, 0, 0])
    r0, r1 = c + 150 * br, c + (150 + Lr) * br
    r2, r3 = r1 + 150 * br, r1 + (150 + Lr2) * br
    fim = np.array([L1 + 300 + L2, 0, 0])
    comps = [tubo((0, 0, 0), (L1, 0, 0)),
             f"TEE\n    END-POINT {_pt((L1, 0, 0))}\n    END-POINT {_pt((L1 + 300, 0, 0))}\n"
             f"    CENTRE-POINT {c[0]:.4f} 0 0\n    BRANCH1-POINT {_pt(r0)}\n    SKEY TEBW\n",
             tubo((L1 + 300, 0, 0), fim), tubo(r0, r1),
             f"REDUCER-CONCENTRIC\n    END-POINT {_pt(r1)}\n    END-POINT {_pt(r2, 101.6)}\n    SKEY RCBW\n",
             tubo(r2, r3, 101.6)]
    esperado = []                                                 # (posição PCF, tipo)
    for a, b in (((0, 0, 0), (L1, 0, 0)), (r2, r3)):
        s = np.asarray(a, float) + (np.asarray(b, float) - np.asarray(a, float)) * float(rng.uniform(0.2, 0.8))
        dr = ["EAST", "WEST", "NORTH", "SOUTH", "UP"][int(rng.integers(5))]
        comps.append(f"SUPPORT\n    CO-ORDS {_pt(s)}\n    SKEY 01HG\n    SUPPORT-DIRECTION {dr}\n")
        esperado.append((s, {"EAST": "X", "WEST": "X", "NORTH": "Z", "SOUTH": "Z", "UP": "+Y"}[dr]))
    rng.shuffle(comps)
    p = tmp_path / "t.pcf"
    p.write_text(CAB + "".join(comps), encoding="latin1")
    mod, av = pcf.converter(p)
    L_mod = sum(float(np.linalg.norm(e.d)) for e in mod.elementos)
    assert L_mod == pytest.approx(L1 + 300 + L2 + 150 + Lr + 150 + Lr2, abs=0.05), av
    assert len(mod.intersecoes) == 1, av
    no_c = mod.intersecoes[0].no
    assert sum(no_c in (e.de, e.para) for e in mod.elementos) == 3
    pos = mod.nos()
    assert np.allclose(pos[no_c], [c[0], c[2], -c[1]], atol=0.01)
    for s, tipo in esperado:
        sm = np.array([s[0], s[2], -s[1]])
        q = [r for r in mod.restricoes if np.linalg.norm(pos[r.no] - sm) < 0.5]
        assert [r.tipo for r in q] == [tipo], (s, tipo, [(r.no, r.tipo, pos[r.no]) for r in mod.restricoes])
    ultimo = max(mod.elementos, key=lambda e: float(np.linalg.norm(pos[e.para] - [r3[0], r3[2], -r3[1]])) * -1)
    assert ultimo.od == pytest.approx(114.3, abs=0.1)              # 4" depois da redução
    assert max(e.od for e in mod.elementos) == pytest.approx(168.275, abs=0.1)
    projeto.preparar(mod)
    from piperan.modelo import Restricao
    mod.restricoes.append(Restricao(next(n for n, x in pos.items() if np.allclose(x, 0)), "ANC"))
    r = Analise(mod).rodar("W")
    assert np.all(np.isfinite(np.array(list(r.u.values()))))


def test_reducer_do_pcf_vira_redutor(tmp_path):
    """15/dez: REDUCER-CONCENTRIC virava tubo reto com o Ø da entrada (o PCFInterface do CAESAR faz REDUCER)"""
    from test_pcf import tubo
    corpo = (tubo((0, 0, 0), (1000, 0, 0)) +
             f"REDUCER-CONCENTRIC\n    END-POINT {_pt((1000, 0, 0))}\n    END-POINT {_pt((1200, 0, 0), 254.0)}\n"
             "    SKEY RCBW\n" + tubo((1200, 0, 0), (3000, 0, 0), 254.0))
    p = tmp_path / "r.pcf"
    p.write_text(CAB + corpo, encoding="latin1")
    mod, _ = pcf.converter(p)
    red = [e for e in mod.elementos if e.redutor]
    assert len(red) == 1 and red[0].od == pytest.approx(168.275, abs=0.01)
    assert red[0].redutor["od2"] == pytest.approx(273.05, abs=0.01) and red[0].L == pytest.approx(200)
