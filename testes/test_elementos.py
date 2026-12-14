import numpy as np

from piperan.elementos import Geometria, Secao, engaste_distribuida, engaste_termico, rigidez

SEC = Secao(60.325, 5.54)
E, NU = 2.0e5, 0.3


def test_balanco_reto_flecha_com_cisalhamento():
    L, P = 1000.0, 100.0
    g = Geometria([0, 0, 0], [L, 0, 0])
    _, Kbb, _ = rigidez(g, E, NU, SEC)
    d = np.linalg.solve(Kbb, [0, -P, 0, 0, 0, 0])
    G = E / (2 * (1 + NU))
    assert np.isclose(d[1], -P * L ** 3 / (3 * E * SEC.I) - P * L / (G * SEC.A / 2), rtol=1e-10)


def test_engaste_carga_uniforme_qL2_12():
    g = Geometria([0, 0, 0], [1000.0, 0, 0])
    _, Kbb, C = rigidez(g, E, NU, SEC)
    R = engaste_distribuida(g, Kbb, C, [0, -1.0, 0])
    assert np.allclose(R[[1, 7]], [500.0, 500.0])
    assert np.isclose(R[5], 1000.0 ** 2 / 12) and np.isclose(R[11], -1000.0 ** 2 / 12)


def test_arco_simetrico_e_corpo_rigido():
    R0 = 500.0
    g = Geometria([R0, 0, 0], [0, R0, 0], centro=[0, 0, 0], raio=R0, normal=[0, 0, 1])
    assert np.isclose(g.L, np.pi / 2 * R0)
    K, _, _ = rigidez(g, E, NU, SEC, k=2.9)
    assert np.abs(K - K.T).max() / np.abs(K).max() < 1e-12
    th = np.array([0.3e-3, -0.2e-3, 1e-3])
    u = np.zeros(12)
    for i, p in enumerate([g.rA, g.rB]):
        u[6 * i:6 * i + 3] = np.cross(th, p); u[6 * i + 3:6 * i + 6] = th
    assert np.abs(K @ u).max() < 1e-6 * np.abs(K).max()


def test_arco_balanco_castigliano():
    """quarto de círculo engastado em A, força radial P na ponta B (Castigliano, M = P·R·cosθ, N = P·cosθ,
    V = P·senθ): δ = P·R³·π/(4EI) + P·R·π/(4EA) + P·R·π/(4·G·As)"""
    R0, P = 400.0, 50.0
    g = Geometria([R0, 0, 0], [0, R0, 0], centro=[0, 0, 0], raio=R0, normal=[0, 0, 1])
    sec = Secao(60.325, 5.54)
    _, Kbb, _ = rigidez(g, E, NU, sec)
    d = np.linalg.solve(Kbb, [0, P, 0, 0, 0, 0])
    G = E / (2 * (1 + NU))
    esperado = P * np.pi / 4 * (R0 ** 3 / (E * sec.I) + R0 / (E * sec.A) + R0 / (G * sec.A / 2))
    assert np.isclose(d[1], esperado, rtol=1e-6)


def test_termico_livre_nao_gera_esforco():
    g = Geometria([0, 0, 0], [300.0, 400.0, 0])
    K, _, _ = rigidez(g, E, NU, SEC)
    R = engaste_termico(g, K, 1e-3)
    u = np.zeros(12); u[6:9] = 1e-3 * (g.rB - g.rA)
    assert np.allclose(K @ u + R, 0, atol=1e-6)
