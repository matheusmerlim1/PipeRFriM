"""Dados auxiliares do .CII que o leitor_cii.ler põe no Modelo além de curva/rígido/restrição/SIF: carga uniforme
(UNIFORM, herdada até mudar), redução (REDUCERS), junta de expansão (EXPJT), forças (FORCMNT), deslocamentos impostos
(DISPLMNT → Restricao X..RZ com desloc) e admissíveis (ALLOWBLS). Layout em cii_layout.py (o mesmo que o escritor
escrever_cii.py grava)."""
from __future__ import annotations

import numpy as np

from ..modelo import Admissivel, Restricao
from . import cii_layout as L
from .neutro import RE_REAL, reais

EIXOS6 = ("X", "Y", "Z", "RX", "RY", "RZ")


def registros(nz, nome, tamanhos):
    """registros de tamanho fixo (len(tamanhos) linhas de reais) da seção"""
    i, j = nz.secao(nome)
    n = len(tamanhos)
    return [sum((reais(nz.L[k + q]) for q in range(n)), []) for k in range(i, j - n + 1, n)]


def unidades_extra(nz) -> dict:
    """fatores que leitor_entrada._unidades não dá: momento (M) e rigidez rotacional (KROT)"""
    i, j = nz.secao("UNITS")
    k = i
    while k < j and RE_REAL.match(nz.L[k]):
        k += 1
    rot = [l.strip() for l in nz.L[k:j]]
    def fator(pos, mapa, padrao):
        r = rot[pos] if pos < len(rot) else ""
        if not r:
            return padrao
        if r not in mapa:
            raise ValueError(f"unidade não suportada no .CII: {r!r}")
        return mapa[r]
    return {"M": fator(5, L.MOMENTO, L.U_M), "KROT": fator(16, L.RIGIDEZ_ROT, L.U_KROT)}


def _rigida(v):
    return v <= 0 or v >= 0.999 * L.RIGIDA


def aplicar(nz, mod, ptrs, u):
    """ptrs = 15 ponteiros de cada elemento (na ordem de mod.elementos); u = fatores de unidade (com M e KROT)"""
    unif = registros(nz, "UNIFORM", L.L_UNIFORME)
    reds = registros(nz, "REDUCERS", L.L_REDUTOR)
    juntas = registros(nz, "EXPJT", L.L_JUNTA)
    atual = [None] * 9
    for e, p in zip(mod.elementos, ptrs):
        pu = p[L.PTR["UNIFORM"]]
        if pu and pu <= len(unif):
            r, atual = unif[pu - 1], []
            for q in range(0, 36, 4):
                x = np.array(r[q:q + 3])
                g = r[q + 3] > 0.5
                atual.append(None if not x.any() else (x * (1.0 if g else u["U"]), g))
        e.uniforme = list(atual)                      # sem ponteiro: herda do anterior (como o CAESAR)
        pr = p[L.PTR["REDUCERS"]]
        if pr and pr <= len(reds):
            r = reds[pr - 1]
            e.redutor = {"od2": r[0] * u["D"], "t2": r[1] * u["t"], "alfa": r[2] if r[2] > 0 else None}
        pj = p[L.PTR["EXPJT"]]
        if pj and pj <= len(juntas):
            r = juntas[pj - 1]
            k = lambda v, f: None if _rigida(v) else v * f
            e.junta = {"ka": k(r[0], u["K"]), "kt": k(r[1], u["K"]), "kb": k(r[2], u["KROT"]),
                       "kr": k(r[3], u["KROT"]), "id_ef": r[4] * u["D"] if r[4] > 0 else None}
    _nodais(nz, mod, u)


def _nos(nz, nome):
    """[(nó, matriz 9×6)] de todos os registros (2 nós cada)"""
    out = []
    for r in registros(nz, nome, L.L_NOS):
        for q in range(2):
            o = 55 * q
            if len(r) >= o + 55 and r[o] > 0:
                out.append((int(r[o]), np.array(r[o + 1:o + 55]).reshape(9, 6)))
    return out


def _nodais(nz, mod, u):
    for no, m in _nos(nz, "FORCMNT"):
        vets = [None if not row.any() else np.r_[row[:3] * u["F"], row[3:] * u["M"]] for row in m]
        if any(v is not None for v in vets):
            mod.forcas[no] = vets
    for no, m in _nos(nz, "DISPLMNT"):
        for g in range(6):
            col = m[:, g]
            livre = np.abs(col - L.BRANCO) < 1e-3
            if livre.all():
                continue
            f = L.U_ROT if g >= 3 else u["L"]
            dl = [None if livre[j] or col[j] == 0 else float(col[j] * f) for j in range(9)]
            mod.restricoes.append(Restricao(no=no, tipo=EIXOS6[g], desloc=dl if any(dl) else None))


def admissiveis(nz, mod, u):
    """ALLOWBLS -> mod.admissiveis[ptr] = {nº da temperatura: Admissivel} (Sh/Sc 0 = do banco de materiais)"""
    recs = registros(nz, "ALLOWBLS", L.L_ADMISSIVEL)
    for p in {e.aloc_ptr for e in mod.elementos if e.aloc_ptr}:
        if p > len(recs):
            mod.admissiveis[p] = {c: Admissivel() for c in range(1, 10)}
            continue
        w = recs[p - 1]
        sc = w[0] * u["S"] if w[0] > 0 else None
        out = {}
        for c in range(1, 10):
            sh, f = w[c if c <= 3 else 8 + c], w[3 + c if c <= 3 else 14 + c]
            out[c] = Admissivel(Sc=sc, Sh=[sh * u["S"] if sh > 0 else None] * 9, f=f if f > 0 else None)
        mod.admissiveis[p] = out
