"""Operações de edição do modelo, como as barras laterais do CAESAR II: renumerar nós, girar / duplicar / excluir um
trecho (bloco de elementos i..j), distância entre nós, fechar laço (elemento novo entre dois nós existentes) e
temperatura / pressão aplicadas a vários elementos de uma vez. Funções puras sobre o Modelo (a tela só chama)."""
from __future__ import annotations

import copy

import numpy as np

from .modelo import Modelo


def _trocar_nos(mod: Modelo, mapa: dict, idx=None):
    """troca os números de nó (velho → novo) nos elementos idx (todos se None) e no que se liga a esses nós"""
    idx = range(len(mod.elementos)) if idx is None else idx
    nos = set()
    for k in idx:
        e = mod.elementos[k]
        nos |= {e.de, e.para}
        e.de, e.para = mapa.get(e.de, e.de), mapa.get(e.para, e.para)
        if e.curva is not None:
            e.curva.nos = [(mapa.get(n, n), a) for n, a in e.curva.nos]
            nos |= {n for n, _ in e.curva.nos}
    mapa = {a: b for a, b in mapa.items() if a in nos}
    for r in mod.restricoes:
        r.no = mapa.get(r.no, r.no)
        if getattr(r, "cnode", 0):
            r.cnode = mapa.get(r.cnode, r.cnode)
    for t in mod.intersecoes:
        t.no = mapa.get(t.no, t.no)
    mod.forcas = {mapa.get(n, n): v for n, v in mod.forcas.items()}
    mod.coords = {mapa.get(n, n): v for n, v in mod.coords.items()}


def nos_usados(mod: Modelo) -> set:
    s = {n for e in mod.elementos for n in (e.de, e.para)}
    s |= {n for e in mod.elementos if e.curva is not None for n, _ in e.curva.nos}
    return s


def renumerar(mod: Modelo, i: int, j: int, soma: int):
    """soma `soma` aos nós dos elementos i..j (inclusive). O nó renumerado muda em todo o modelo (o elemento vizinho
    que chega nele continua ligado); recusa se colidir com nó de fora do trecho"""
    dentro = nos_usados(_sub(mod, i, j))
    fora = nos_usados(mod) - dentro
    mapa = {n: n + soma for n in dentro}
    if any(v <= 0 for v in mapa.values()):
        raise ValueError("a renumeração daria nó ≤ 0")
    if set(mapa.values()) & fora:
        raise ValueError("a renumeração colide com nós de fora do trecho")
    _trocar_nos(mod, mapa)


def _sub(mod, i, j):
    m = copy.copy(mod)
    m.elementos = mod.elementos[i:j + 1]
    return m


def girar(mod: Modelo, i: int, j: int, eixo: str, graus: float):
    """gira os deltas dos elementos i..j em torno de X, Y ou Z. Só a geometria: restrições X/Y/Z (e cossenos
    informados), forças e cargas uniformes continuam nos eixos globais; GUI/LIM acompanham (direção vem do tubo)"""
    a = np.radians(graus)
    c, s = np.cos(a), np.sin(a)
    R = {"X": [[1, 0, 0], [0, c, -s], [0, s, c]], "Y": [[c, 0, s], [0, 1, 0], [-s, 0, c]],
         "Z": [[c, -s, 0], [s, c, 0], [0, 0, 1]]}[eixo.upper()]
    R = np.array(R)
    for e in mod.elementos[i:j + 1]:
        e.d = R @ np.asarray(e.d, float)


def _copias(mod: Modelo, elementos, ponta: int) -> list:
    """cópias dos elementos com nós novos (passo do incremento), a 1ª começando no nó ponta"""
    from .projeto import INCREMENTO
    passo = getattr(mod, "incremento", INCREMENTO) or INCREMENTO
    prox = (max(nos_usados(mod)) // passo + 1) * passo
    mapa, novos = {}, []
    for e in elementos:
        n = copy.deepcopy(e)
        for velho in (e.de, e.para):
            if velho not in mapa:
                mapa[velho] = ponta if not mapa else prox
                if mapa[velho] == prox:
                    prox += passo
        n.de, n.para = mapa[e.de], mapa[e.para]
        if n.curva is not None:
            n.curva.nos = []                         # nós intermediários da curva: recriados ao montar a malha
        novos.append(n)
    return novos


def duplicar(mod: Modelo, i: int, j: int) -> int:
    """copia os elementos i..j para depois do último, continuando do último nó, com nós novos (passo 10); devolve o
    índice do 1º elemento novo"""
    k = len(mod.elementos)
    mod.elementos += _copias(mod, mod.elementos[i:j + 1], mod.elementos[-1].para)
    return k


def colar(mod: Modelo, i: int, elementos) -> int:
    """cola cópias dos elementos (área de transferência) logo depois do elemento i, em linha: começam no nó PARA dele
    e o elemento que seguia passa a sair do último nó colado; devolve o índice do 1º colado"""
    if not elementos:
        return i
    a = mod.elementos[i]
    novos = _copias(mod, elementos, a.para)
    seg = mod.elementos[i + 1] if i + 1 < len(mod.elementos) else None
    if seg is not None and seg.de == a.para:
        seg.de = novos[-1].para
    mod.elementos[i + 1:i + 1] = novos
    return i + 1


def inserir(mod: Modelo, i: int, depois: bool = True) -> int:
    """elemento novo (deltas zerados, a preencher) antes ou depois do i, em linha com ele (Insert do CAESAR); devolve
    o índice do novo"""
    a = mod.elementos[i]
    usados = nos_usados(mod)
    no = (a.para if depois else a.de) + 1
    while no in usados:
        no += 1
    b = copy.deepcopy(a)
    b.d = np.zeros(3)
    b.curva = b.rigido = b.redutor = b.junta = None
    b.nome = ""
    if depois:
        seg = mod.elementos[i + 1] if i + 1 < len(mod.elementos) else None
        if seg is not None and seg.de == a.para:
            seg.de = no
        b.de, b.para = a.para, no
        mod.elementos.insert(i + 1, b)
        return i + 1
    b.de, b.para = a.de, no
    a.de = no
    mod.elementos.insert(i, b)
    return i


def excluir_trecho(mod: Modelo, i: int, j: int):
    from .projeto import excluir
    if j - i + 1 >= len(mod.elementos):
        raise ValueError("não dá para excluir todos os elementos")
    for _ in range(j - i + 1):
        excluir(mod, i)


def posicoes(mod: Modelo) -> dict:
    from .malha import montar
    return montar(mod).pos


def distancia(mod: Modelo, a: int, b: int) -> tuple[float, np.ndarray]:
    pos = posicoes(mod)
    if a not in pos or b not in pos:
        raise ValueError(f"nó {a if a not in pos else b} não existe")
    d = np.asarray(pos[b], float) - np.asarray(pos[a], float)
    return float(np.linalg.norm(d)), d


def fechar_laco(mod: Modelo, a: int, b: int) -> int:
    """elemento novo de a até b (dois nós já existentes), com as propriedades do elemento que chega em a"""
    if any({e.de, e.para} == {a, b} for e in mod.elementos):   # 2º elemento em paralelo dobraria a rigidez
        raise ValueError(f"os nós {a} e {b} já estão ligados por um elemento")
    L, d = distancia(mod, a, b)
    if L <= 0:
        raise ValueError("os dois nós estão no mesmo lugar")
    base = next((e for e in mod.elementos if e.para == a), None) or next(e for e in mod.elementos if e.de == a)
    n = copy.deepcopy(base)
    n.de, n.para, n.d = a, b, d
    n.curva, n.rigido, n.redutor, n.junta, n.nome = None, None, None, None, ""
    mod.elementos.append(n)
    return len(mod.elementos) - 1


def aplicar_tp(mod: Modelo, indices, T: dict | None = None, P: dict | None = None):
    """T/P = {k (0..8): valor} aplicados aos elementos de `indices` (temperatura °C, pressão MPa)"""
    for k in indices:
        e = mod.elementos[k]
        for n, v in (T or {}).items():
            e.T[n] = v
        for n, v in (P or {}).items():
            e.P[n] = v
