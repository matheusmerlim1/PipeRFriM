"""Edição aleatória (como um usuário na tela): sequências de continuar / inserir / dividir / excluir / colar / duplicar /
renumerar / fechar laço / girar sobre modelos aleatórios. Depois de CADA operação o modelo tem de continuar coerente:
  - nenhuma referência pendurada (restrição, CNODE, força, tê, coordenada inicial em nó que não existe);
  - nó DE ≠ PARA, nós > 0, nenhum nó com dois elementos chegando por números iguais por engano;
  - o Verificar (projeto.preparar) nunca quebra com exceção — só devolve a lista de erros;
  - se o Verificar disser que está ok, a análise roda;
  - salvar → abrir devolve o mesmo modelo, campo por campo.
Operações que recusam (ValueError com mensagem) são permitidas; qualquer outra exceção é bug.
"""
import copy

import numpy as np
import pytest

from piperan import casos as C
from piperan import edicao, projeto
from piperan.modelo import Caso, Restricao
from test_verificacao_geral import aleatorio
from test_verificacao_geral3 import _igual

N_SEQ = 48


def _op(m, rng, area):
    n = len(m.elementos)
    i = int(rng.integers(n))
    j = min(n - 1, i + int(rng.integers(0, 3)))
    k = int(rng.integers(10))
    if k == 0:
        idx = projeto.continuar(m, i)
        m.elementos[idx].d = rng.choice([-1, 1]) * np.eye(3)[int(rng.integers(3))] * float(rng.uniform(500, 2500))
        return f"continuar({i})"
    if k == 1:
        idx = edicao.inserir(m, i, depois=bool(rng.integers(2)))
        m.elementos[idx].d = np.eye(3)[int(rng.integers(3))] * float(rng.uniform(300, 1500))
        return f"inserir({i})"
    if k == 2:
        projeto.dividir(m, i)
        return f"dividir({i})"
    if k == 3:
        edicao.excluir_trecho(m, i, j)
        return f"excluir_trecho({i},{j})"
    if k == 4:
        area[:] = [copy.deepcopy(e) for e in m.elementos[i:j + 1]]
        if area:
            edicao.colar(m, int(rng.integers(n)), area)
        return f"copiar({i},{j})+colar"
    if k == 5:
        edicao.duplicar(m, i, j)
        return f"duplicar({i},{j})"
    if k == 6:
        edicao.renumerar(m, i, j, int(rng.choice([1000, 5000, -5])))
        return f"renumerar({i},{j})"
    if k == 7:
        nos = sorted(edicao.nos_usados(m))
        a, b = rng.choice(nos, 2, replace=False)
        edicao.fechar_laco(m, int(a), int(b))
        return f"fechar_laco({a},{b})"
    if k == 8:
        edicao.girar(m, i, j, str(rng.choice(["X", "Y", "Z"])), float(rng.choice([90, -90, 45])))
        return f"girar({i},{j})"
    nos = sorted(edicao.nos_usados(m))
    m.restricoes.append(Restricao(int(rng.choice(nos)), str(rng.choice(["Y", "+Y", "X", "Z", "GUI", "LIM"])),
                                  atrito=float(rng.choice([0.0, 0.3]))))
    return "restricao"


def _coerente(m, passo):
    usados = edicao.nos_usados(m)
    for e in m.elementos:
        assert e.de != e.para, (passo, e.de)
        assert e.de > 0 and e.para > 0, passo
    for r in m.restricoes:
        assert r.no in usados, (passo, "restrição pendurada", r.no)
        assert not r.cnode or r.cnode in usados, (passo, "CNODE pendurado", r.cnode)
    for no in m.forcas:
        assert no in usados, (passo, "força pendurada", no)
    for t in m.intersecoes:
        assert t.no in usados, (passo, "tê pendurado", t.no)
    vertices = {n for e in m.elementos for n in (e.de, e.para)}
    assert m.coords and any(n in vertices for n in m.coords), (passo, "sem ponto inicial", m.coords)
    ligacoes = {}                                                # nenhum par de nós ligado por dois elementos iguais
    for e in m.elementos:
        par = tuple(sorted((e.de, e.para)))
        assert par not in ligacoes, (passo, "elemento repetido", par)
        ligacoes[par] = 1


@pytest.mark.parametrize("semente", range(N_SEQ))
def test_sequencia_de_edicoes_mantem_o_modelo_coerente(semente, tmp_path):
    rng = np.random.default_rng(1000 + semente)
    m = aleatorio(semente % 8)
    m.forcas = {m.elementos[1].para: [np.array([100.0, 0, 0, 0, 0, 0])] + [None] * 8}
    area, hist = [], []
    for passo in range(16):
        antes = copy.deepcopy(m)
        try:
            hist.append(_op(m, rng, area))
        except ValueError as ex:                                 # recusa explícita: o modelo não pode ter mudado
            hist.append(f"recusado: {ex}")
            assert _igual(antes, m) is None, (hist, _igual(antes, m))
            continue
        _coerente(m, hist)
        erros = projeto.preparar(m)                              # nunca exceção
        assert isinstance(erros, list), hist
    p = projeto.salvar(m, tmp_path / "x")
    d = _igual(m, projeto.carregar(p))
    assert d is None, (hist, d)
    if not projeto.preparar(m):
        m.casos = [Caso(1, "OPE", "W+T1+P1"), Caso(2, "SUS", "W+P1")]
        try:
            r = C.rodar(m, pulados=[])
        except ValueError as ex:                                 # o motor só pode recusar o que o Verificar acusa
            pytest.fail(f"Verificar ok, mas o motor recusou: {ex}\n{hist}")
        assert set(r) == {1, 2}
        assert all(np.isfinite(u).all() for u in r[1].res.u.values()), hist


def test_fechar_laco_entre_nos_ja_ligados_e_recusado():
    """criava um 2º elemento em paralelo (rigidez dobrada sem aviso)"""
    m = aleatorio(0)
    a, b = m.elementos[2].de, m.elementos[2].para
    n = len(m.elementos)
    with pytest.raises(ValueError, match="já estão ligados"):
        edicao.fechar_laco(m, b, a)
    assert len(m.elementos) == n


def test_excluir_nao_religa_quando_repetiria_ligacao():
    """laço 1015→85→1030 + 1015→1030: excluir 1015→85 religava 85→1030 como 1015→1030 (repetido)"""
    from modelos_sinteticos import elemento, modelo
    m = modelo([elemento(10, 20, [1000, 0, 0]), elemento(20, 30, [1000, 0, 0]), elemento(30, 40, [0, 0, 1000]),
                elemento(20, 40, [1000, 0, 1000])], [Restricao(10, "ANC"), Restricao(40, "ANC")])
    projeto.excluir(m, 1)                                        # apaga 20→30; o seguinte (30→40) viraria 20→40
    pares = [tuple(sorted((e.de, e.para))) for e in m.elementos]
    assert len(pares) == len(set(pares)), pares
