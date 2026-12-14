"""Motor de flexibilidade contra soluções fechadas da resistência dos materiais (modelos sintéticos, sem cliente)."""
import numpy as np
import pytest

from modelos_sinteticos import E, NU, RHO, reto
from piperan import materiais
from piperan.elementos import Secao
from piperan.modelo import G as GRAV
from piperan.modelo import Restricao
from piperan.solver import Analise

SEC = Secao(168.275, 7.112)
Gm = E / (2 * (1 + NU))
q = RHO * SEC.A * GRAV                                  # N/mm


def _termico_disponivel():
    try:
        materiais.deformacao_termica("A106 B", 150.0)
        return True
    except Exception:
        return False


def test_biapoiado_peso_flecha_no_meio():
    L = 6000.0
    rest = [Restricao(10, "X"), Restricao(10, "Y"), Restricao(10, "Z"), Restricao(10, "RX"),
            Restricao(70, "Y"), Restricao(70, "Z")]
    res = Analise(reto(L, 6, rest)).rodar("W")
    esperado = 5 * q * L ** 4 / (384 * E * SEC.I) + q * L ** 2 / (8 * Gm * SEC.A / 2)
    assert np.isclose(-res.u[40][1], esperado, rtol=1e-4)
    Ry = sum(r[1] for r in res.reacoes.values())
    assert np.isclose(Ry, q * L, rtol=1e-9)              # equilíbrio vertical


def test_balanco_com_apoio_por_cima_solta():
    """-Y na ponta (apoio por cima) não segura peso: fica inativo e a flecha é a do balanço livre"""
    L = 3000.0
    res = Analise(reto(L, 3, [Restricao(10, "ANC"), Restricao(40, "-Y")])).rodar("W")
    esperado = q * L ** 4 / (8 * E * SEC.I) + q * L ** 2 / (2 * Gm * SEC.A / 2)
    assert np.isclose(-res.u[40][1], esperado, rtol=1e-4)
    assert np.allclose(res.reacoes[1], 0.0)


def test_balanco_com_apoio_por_baixo_segura():
    """+Y na ponta: engaste-apoio (Timoshenko) — R = flecha do balanço sob q ÷ flexibilidade da ponta;
    sem cisalhamento seria 3qL/8"""
    L = 3000.0
    res = Analise(reto(L, 3, [Restricao(10, "ANC"), Restricao(40, "+Y")])).rodar("W")
    As = SEC.A / 2
    dq = q * L ** 4 / (8 * E * SEC.I) + q * L ** 2 / (2 * Gm * As)
    fR = L ** 3 / (3 * E * SEC.I) + L / (Gm * As)
    assert np.isclose(res.reacoes[1][1], dq / fR, rtol=1e-5)
    assert abs(res.u[40][1]) < 1e-6


@pytest.mark.skipif(not _termico_disponivel(), reason="sem banco de dilatação (CAESAR ou ficha do Projeto Uva)")
def test_tubo_ancorado_aquecido_reacao_EA_eps():
    eps = materiais.deformacao_termica("A106 B", 150.0, numero=106)
    res = Analise(reto(6000.0, 4, [Restricao(10, "ANC"), Restricao(50, "ANC")], T=[150.0] + [0.0] * 8)).rodar("T1")
    assert np.isclose(abs(res.reacoes[0][0]), E * SEC.A * eps, rtol=1e-5)   # 1e-6: âncora com rigidez finita do CAESAR
    assert np.isclose(res.reacoes[0][0], -res.reacoes[1][0], rtol=1e-9)


@pytest.mark.skipif(not _termico_disponivel(), reason="sem banco de dilatação")
def test_tubo_livre_aquecido_alonga_sem_esforco():
    eps = materiais.deformacao_termica("A106 B", 150.0, numero=106)
    res = Analise(reto(6000.0, 4, [Restricao(10, "ANC")], T=[150.0] + [0.0] * 8)).rodar("T1")
    assert np.isclose(res.u[50][0], 6000.0 * eps, rtol=1e-6)
    assert np.allclose(res.reacoes[0], 0.0, atol=1e-6)


@pytest.mark.skipif(not _termico_disponivel(), reason="sem banco de dilatação")
def test_atrito_nao_passa_de_mu_N():
    from modelos_sinteticos import em_L
    res = Analise(em_L()).rodar("W+T1")
    r = res.reacoes[2]
    N = r[1]
    assert N > 0
    from piperan.solver import K_ATRITO, TOL_S
    assert np.hypot(r[0], r[2]) <= 0.3 * N + K_ATRITO * TOL_S + 1e-3     # tolerância da convergência do atrito
    assert not res.avisos


def test_guia_com_folga_nao_trabalha_antes_de_fechar():
    """guia em Z com folga de 5 mm num tubo sem carga lateral: inativa, reação nula"""
    rest = [Restricao(10, "ANC"), Restricao(40, "Z", folga=5.0)]
    res = Analise(reto(3000.0, 3, rest)).rodar("W")
    assert np.allclose(res.reacoes[1], 0.0)


def test_ancora_rigida_nao_gira():
    """regressão (14/dez): a âncora usava a rigidez TRANSLACIONAL (1,75e11) também na rotação → girava 7e-6 rad e a
    ponta de um balanço de 3 m descia 0,021 mm a mais (1,8 %). CAESAR: rígido = 1,0E12 in·lb/grau na rotação."""
    from piperan.solver import K_RIGIDO_ROT
    assert np.isclose(K_RIGIDO_ROT, 6.4735e15, rtol=1e-4)            # N·mm/rad
    res = Analise(reto(3000.0, 3, [Restricao(10, "ANC")])).rodar("W")
    assert abs(res.u[10][5]) < 1e-9


@pytest.mark.skipif(not _termico_disponivel(), reason="sem banco de dilatação")
def test_reacoes_com_atrito_em_equilibrio():
    """regressão (14/dez): a reação de atrito usava o deslizamento ATUALIZADO depois da última solução — a soma das
    reações horizontais não fechava (168 N no caso_b; o CAESAR dá 0)"""
    from modelos_sinteticos import em_L
    m = em_L()
    res = Analise(m).rodar("W+T1")
    soma = sum(res.reacoes.values())
    peso = abs(soma[1])
    assert abs(soma[0]) < 1e-6 * peso + 1e-3 and abs(soma[2]) < 1e-6 * peso + 1e-3


@pytest.mark.skipif(not _termico_disponivel(), reason="sem banco de dilatação")
def test_multiplicador_de_atrito_do_caso():
    """CAESAR "Friction Mult." = 0 (casos com vento/aceleração do Modelador): igual a rodar o modelo sem atrito"""
    from modelos_sinteticos import em_L
    a = Analise(em_L()).rodar("W+T1", atrito=0.0)
    m = em_L()
    for r in m.restricoes:
        r.atrito = 0.0
    b = Analise(m).rodar("W+T1")
    assert all(np.allclose(a.u[n], b.u[n]) for n in a.u)
    assert np.allclose(a.reacoes[2][[0, 2]], 0.0, atol=1e-6)
