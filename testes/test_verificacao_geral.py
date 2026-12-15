"""Verificação geral do motor com modelos ALEATÓRIOS (semente fixa): leis que valem para qualquer geometria.
  - equilíbrio global: peso → Σ reações = peso total; térmico → Σ forças = 0 e Σ momentos = 0;
  - translação do modelo não muda nada; rotação de 90° em torno da vertical não muda as tensões;
  - dividir um elemento não muda os deslocamentos dos nós originais;
  - salvar/abrir (.pfm) e exportar/reler (.CII) dão o mesmo resultado;
  - entrada ruim (sem nenhum suporte, elemento de comprimento zero) dá mensagem clara, não resultado absurdo.
"""
import copy

import numpy as np
import pytest

from modelos_sinteticos import OD, elemento, modelo
from piperan import casos as C
from piperan import malha, projeto
from piperan.modelo import Caso, Curva, Restricao
from piperan.solver import Analise

DIRS = [np.array(v, float) for v in ((1, 0, 0), (-1, 0, 0), (0, 0, 1), (0, 0, -1), (0, 1, 0), (0, -1, 0))]
SEMENTES = range(8)


def aleatorio(semente, atrito=0.0, bidirecional=True):
    """6–10 trechos retos em direções aleatórias (sem voltar para trás), curva de raio 1,5 D em cada mudança;
    ANC nas pontas, apoios Y (ou +Y) em nós internos; T1 e P1 aleatórios"""
    rng = np.random.default_rng(semente)
    n = int(rng.integers(6, 11))
    ds = [DIRS[0]]
    while len(ds) < n:
        d = DIRS[int(rng.integers(len(DIRS)))]
        if d @ ds[-1] > -0.5:                                   # nada de 180°
            ds.append(d)
    T = [float(rng.uniform(60, 220))] + [0.0] * 8
    P = [float(rng.uniform(0.5, 4.0))] + [0.0] * 8
    els = []
    for i, d in enumerate(ds):
        L = float(rng.uniform(1500, 4000))
        curva = Curva(1.5 * OD) if i + 1 < n and abs(ds[i + 1] @ d) < 0.5 else None
        els.append(elemento(10 * (i + 1), 10 * (i + 2), d * L, T=list(T), P=list(P), curva=curva,
                            rho_fluido=1e-6))
    rest = [Restricao(10, "ANC"), Restricao(10 * (n + 1), "ANC")]
    for no in rng.choice(np.arange(2, n + 1) * 10, size=min(3, n - 1), replace=False):
        horiz = not any(abs(e.d[1]) > 0 for e in els if e.para == no or e.de == no)
        if horiz:
            rest.append(Restricao(int(no), "Y" if bidirecional else "+Y", atrito=atrito))
    return modelo(els, rest)


def _rodar(m, casos):
    m.casos = casos
    return C.rodar(m, pulados=[])


def _peso_total(an):
    return sum(malha.peso_linear(t.el, t.geo.L) * t.geo.L for t in an.malha.trechos)


@pytest.mark.parametrize("semente", SEMENTES)
def test_equilibrio_peso_e_termico(semente):
    m = aleatorio(semente)
    an = Analise(m)
    r = _rodar(m, [Caso(1, "SUS", "W"), Caso(2, "OPE", "T1")])
    R = sum(np.asarray(v) for v in r[1].res.reacoes.values())
    W = _peso_total(an)
    assert R[1] == pytest.approx(W, rel=1e-6) and abs(R[0]) < 1e-6 * W and abs(R[2]) < 1e-6 * W
    pos = an.malha.pos
    F, M = np.zeros(3), np.zeros(3)
    for k, v in r[2].res.reacoes.items():
        v = np.asarray(v)
        F += v[:3]
        M += np.cross(pos[m.restricoes[k].no], v[:3]) + v[3:]
    escala = max(np.abs(np.asarray(v)[:3]).max() for v in r[2].res.reacoes.values())
    assert np.abs(F).max() < 1e-6 * escala
    assert np.abs(M).max() < 1e-6 * escala * 1e4                # momento: escala × ~10 m


def _tensoes(r, n):
    return np.array(sorted((round(t.codigo, 6) for t in r[n].tensoes)))


@pytest.mark.parametrize("semente", SEMENTES)
def test_translacao_e_rotacao_nao_mudam_o_resultado(semente):
    m = aleatorio(semente)
    casos = [Caso(1, "OPE", "W+T1+P1"), Caso(2, "SUS", "W+P1"), Caso(3, "EXP", "L3=L1-L2")]
    base = _rodar(copy.deepcopy(m), casos)
    tr = copy.deepcopy(m)
    tr.coords = {k: v + np.array([12345.0, -678.0, 9012.0]) for k, v in tr.coords.items()}
    r = _rodar(tr, casos)
    for n in (1, 2, 3):
        assert np.allclose(_tensoes(r, n), _tensoes(base, n), rtol=1e-6, atol=1e-6)
    rot = copy.deepcopy(m)                                       # 90° em torno de Y: (x, y, z) → (z, y, −x)
    Rm = np.array([[0, 0, 1], [0, 1, 0], [-1, 0, 0]], float)
    for e in rot.elementos:
        e.d = Rm @ e.d
    rot.coords = {k: Rm @ v for k, v in rot.coords.items()}
    r = _rodar(rot, casos)
    for n in (1, 2, 3):
        assert np.allclose(_tensoes(r, n), _tensoes(base, n), rtol=1e-6, atol=1e-6)


@pytest.mark.parametrize("semente", SEMENTES)
def test_dividir_elemento_nao_muda_os_nos_originais(semente):
    m = aleatorio(semente)
    casos = [Caso(1, "OPE", "W+T1+P1")]
    base = _rodar(copy.deepcopy(m), casos)
    d = copy.deepcopy(m)
    i = next(k for k, e in enumerate(d.elementos) if e.curva is None)
    projeto.dividir(d, i)
    r = _rodar(d, casos)
    umax = max(np.abs(u[:3]).max() for u in base[1].res.u.values())
    for no, u in base[1].res.u.items():
        if no > 0:
            assert np.abs(r[1].res.u[no][:3] - u[:3]).max() < 1e-6 * umax + 1e-9, no


@pytest.mark.parametrize("semente", SEMENTES[:4])
def test_salvar_abrir_e_cii_dao_o_mesmo_resultado(semente, tmp_path):
    from piperan.caesar import escrever_cii, leitor_cii
    m = aleatorio(semente)
    casos = [Caso(1, "OPE", "W+T1+P1"), Caso(2, "SUS", "W+P1")]
    base = _rodar(copy.deepcopy(m), casos)
    projeto.salvar(m, tmp_path / "x.pfm")
    r = _rodar(projeto.carregar(tmp_path / "x.pfm"), casos)
    for n in (1, 2):
        assert np.allclose(_tensoes(r, n), _tensoes(base, n), rtol=1e-9)
    escrever_cii.escrever_cii(m, tmp_path / "x.cii")
    r = _rodar(leitor_cii.ler(tmp_path / "x.cii"), casos)
    for n in (1, 2):                                             # .CII grava com 7 algarismos
        assert np.allclose(_tensoes(r, n), _tensoes(base, n), rtol=1e-4, atol=1e-3)


@pytest.mark.parametrize("semente", range(16))
def test_atrito_reacoes_em_equilibrio_e_apoio_so_empurra(semente):
    # até 15/dez o atrito iterava a âncora por ponto fixo: sementes 8 e 15 nunca convergiam, outras levavam milhares
    # de iterações e o atrito passava de μN pela tolerância; 0 e 8 alternavam o sentido do escorregamento (Newton puro)
    m = aleatorio(semente, atrito=0.3, bidirecional=False)
    r = _rodar(m, [Caso(1, "OPE", "W+T1+P1")])
    assert not r[1].res.avisos and r[1].res.iteracoes <= 50
    R = sum(np.asarray(v) for v in r[1].res.reacoes.values())
    W = _peso_total(Analise(m))
    assert R[1] == pytest.approx(W, rel=1e-4) and abs(R[0]) < 1e-4 * W + 1 and abs(R[2]) < 1e-4 * W + 1
    for k, v in r[1].res.reacoes.items():
        q = m.restricoes[k]
        if q.tipo == "+Y":
            assert v[1] >= -1e-6                                 # apoio por baixo nunca puxa o tubo
            assert np.hypot(v[0], v[2]) <= 0.3 * v[1] * (1 + 1e-9) + 1e-6   # atrito ≤ μN


def test_sem_nenhum_suporte_da_mensagem_clara():
    m = aleatorio(0)
    m.restricoes = []
    with pytest.raises(Exception) as e:
        _rodar(m, [Caso(1, "SUS", "W")])
    assert any(p in str(e.value).lower() for p in ("restri", "suporte", "singular", "apoio", "instáv", "instav")), e.value


def test_elemento_de_comprimento_zero_da_mensagem_clara():
    m = modelo([elemento(10, 20, [3000, 0, 0]), elemento(20, 30, [0, 0, 0]), elemento(30, 40, [3000, 0, 0])],
               [Restricao(10, "ANC"), Restricao(40, "ANC")])
    with pytest.raises(Exception) as e:
        _rodar(m, [Caso(1, "SUS", "W")])
    assert any(p in str(e.value).lower() for p in ("compriment", "zero", "20", "30")), e.value


def test_elemento_do_tamanho_do_raio_depois_da_curva_roda():
    """a curva come o elemento seguinte inteiro (reto que sobra = 0): o CAESAR aceita; a 1ª versão da checagem
    de comprimento zero (15/dez) recusava esse caso, que existe num modelo real"""
    R = 229.0
    m = modelo([elemento(10, 20, [3000, 0, 0], curva=Curva(R, nos=[(18, 0), (19, "M")])),
                elemento(20, 30, [0, 0, R]), elemento(30, 40, [0, 0, 3000])],
               [Restricao(10, "ANC"), Restricao(40, "ANC")])
    assert not any("zero" in e for e in projeto.preparar(m))
    r = _rodar(m, [Caso(1, "SUS", "W")])
    R_ = sum(np.asarray(v) for v in r[1].res.reacoes.values())
    assert R_[1] == pytest.approx(_peso_total(Analise(m)), rel=1e-3)       # 0,02 %: peso da curva concentrado


def test_pedaco_solto_sem_suporte_e_acusado_no_verificar_e_no_motor():
    """2 pedaços desligados, só um com suporte: o Verificar só olhava "nenhuma restrição no modelo todo"""
    m = modelo([elemento(10, 20, [3000, 0, 0]), elemento(20, 30, [3000, 0, 0]),
                elemento(110, 120, [3000, 0, 0])], [Restricao(10, "ANC")])
    m.coords[110] = np.array([0.0, 0.0, 5000.0])
    assert any("110" in e and "solto" in e for e in projeto.preparar(m)), projeto.preparar(m)
    with pytest.raises(ValueError, match="solto"):
        _rodar(m, [Caso(1, "SUS", "W")])
    m.restricoes.append(Restricao(120, "Y", cnode=30))          # CNODE liga os pedaços: agora está preso
    assert not any("solto" in e for e in projeto.preparar(m))
