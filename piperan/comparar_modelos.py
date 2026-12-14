"""Compara dois Modelos pela GEOMETRIA (independe da numeração dos nós): trechos físicos com tipo (tubo/rígido/curva),
Ø, parede, peso do rígido, raio da curva; suportes e tês pela posição.

python -m piperan.comparar_modelos <A> <B>   (A/B = .pcf, .C2, .CII ou _INPUT.TXT)
"""
from __future__ import annotations

import sys

import numpy as np

from . import malha

TOL = 1.5     # mm


def assinatura(mod):
    M = malha.montar(mod)
    pos = M.pos
    trechos = []
    for e in mod.elementos:
        a, b = pos.get(e.de), pos.get(e.para)
        if a is None or b is None:
            continue
        tipo = "rigido" if e.rigido is not None else ("curva" if e.curva else "tubo")
        trechos.append(dict(a=a, b=b, tipo=tipo, od=e.od, t=e.t, peso=e.rigido or 0.0,
                            raio=e.curva.raio if e.curva else 0.0, el=e))
    rest = [(pos[r.no], r.tipo) for r in mod.restricoes if r.no in pos]
    tes = [(pos[i.no], i.tipo) for i in mod.intersecoes if i.no in pos]
    return trechos, rest, tes


def fisico(mod):
    """equivalência física, independente de onde ficam os nós num trecho reto:
    arcos (tangentes, raio, Ø), rígidos (pontas, peso) e comprimento reto por Ø"""
    M = malha.montar(mod)
    arcos, rig, reto = {}, [], {}
    for t in M.trechos:
        L = float(np.linalg.norm(t.geo.rB - t.geo.rA))
        if t.curva:
            a = arcos.setdefault(t.indice, [t.geo.rA, t.geo.rB, t.el.curva.raio, t.el.od])
            a[1] = t.geo.rB
        elif t.el.rigido is not None:
            pass
        else:
            k = round(t.el.od, 1)
            reto[k] = reto.get(k, 0.0) + L
    for e in mod.elementos:
        if e.rigido is not None and e.de in M.pos and e.para in M.pos:
            rig.append((M.pos[e.de], M.pos[e.para], e.rigido))
    return list(arcos.values()), rig, reto


def equivalencia(ma, mb) -> list:
    """lista de diferenças físicas (vazia = mesmo modelo mecânico)"""
    aa, ra, la = fisico(ma)
    ab, rb, lb = fisico(mb)
    out = []
    lst = list(ab)
    for a in aa:
        k = next((q for q, b in enumerate(lst) if abs(a[2] - b[2]) < 0.2 and abs(a[3] - b[3]) < 0.05 and (
            (np.linalg.norm(a[0] - b[0]) < TOL and np.linalg.norm(a[1] - b[1]) < TOL) or
            (np.linalg.norm(a[0] - b[1]) < TOL and np.linalg.norm(a[1] - b[0]) < TOL))), None)
        if k is None:
            out.append(f"curva só em A: {np.round(a[0], 1).tolist()} → {np.round(a[1], 1).tolist()} R {a[2]:.1f}")
        else:
            lst.pop(k)
    out += [f"curva só em B: {np.round(b[0], 1).tolist()} → {np.round(b[1], 1).tolist()} R {b[2]:.1f}" for b in lst]
    lst = list(rb)
    for a in ra:
        k = next((q for q, b in enumerate(lst) if abs(a[2] - b[2]) < 0.5 and (
            (np.linalg.norm(a[0] - b[0]) < TOL and np.linalg.norm(a[1] - b[1]) < TOL) or
            (np.linalg.norm(a[0] - b[1]) < TOL and np.linalg.norm(a[1] - b[0]) < TOL))), None)
        if k is None:
            out.append(f"rígido só em A: {np.round(a[0], 1).tolist()} → {np.round(a[1], 1).tolist()} {a[2]:.1f} N")
        else:
            lst.pop(k)
    out += [f"rígido só em B: {np.round(b[0], 1).tolist()} → {np.round(b[1], 1).tolist()} {b[2]:.1f} N" for b in lst]
    for k in sorted(set(la) | set(lb)):
        if abs(la.get(k, 0) - lb.get(k, 0)) > 1.0:
            out.append(f"comprimento reto Ø {k}: {la.get(k, 0):.1f} × {lb.get(k, 0):.1f} mm")
    return out


def _par(t, lst):
    for k, u in enumerate(lst):
        if (np.linalg.norm(t["a"] - u["a"]) < TOL and np.linalg.norm(t["b"] - u["b"]) < TOL) or \
                (np.linalg.norm(t["a"] - u["b"]) < TOL and np.linalg.norm(t["b"] - u["a"]) < TOL):
            return k
    return None


def comparar(ma, mb) -> dict:
    ta, ra, ia = assinatura(ma)
    tb, rb, ib = assinatura(mb)
    sobra_b = list(tb)
    so_a, difs = [], []
    for t in ta:
        k = _par(t, sobra_b)
        if k is None:
            so_a.append(t)
            continue
        u = sobra_b.pop(k)
        for c, tol in (("tipo", None), ("od", 0.05), ("t", 0.02), ("peso", 0.5), ("raio", 0.2)):
            if (t[c] != u[c]) if tol is None else abs(t[c] - u[c]) > tol:
                difs.append((t["el"].de, t["el"].para, u["el"].de, u["el"].para, c, t[c], u[c]))

    def conj(lst):
        return sorted((tuple(np.round(p / TOL).astype(int)), tp) for p, tp in lst)

    def casar(x, y):
        y = list(y)
        falta = []
        for p, tp in x:
            k = next((q for q, (p2, tp2) in enumerate(y) if tp2 == tp and np.linalg.norm(p - p2) < TOL), None)
            if k is None:
                falta.append((np.round(p, 1).tolist(), tp))
            else:
                y.pop(k)
        return falta, [(np.round(p, 1).tolist(), tp) for p, tp in y]

    ra_falta, rb_sobra = casar(ra, rb)
    ia_falta, ib_sobra = casar(ia, ib)
    return {"so_a": so_a, "so_b": sobra_b, "difs": difs, "rest_so_a": ra_falta, "rest_so_b": rb_sobra,
            "tes_so_a": ia_falta, "tes_so_b": ib_sobra, "n_a": len(ta), "n_b": len(tb)}


def abrir(caminho):
    c = str(caminho)
    if c.lower().endswith(".pcf"):
        from .pcf import converter
        return converter(c)[0]
    if c.upper().endswith(".C2"):
        from .caesar.leitor_c2 import ler_c2
        return ler_c2(c)
    if c.upper().endswith(".CII"):
        from .caesar.leitor_cii import ler
        return ler(c)
    from .leitor_entrada import ler
    return ler(c)


def main(argv):
    a, b = abrir(argv[0]), abrir(argv[1])
    eq = equivalencia(a, b)
    print("equivalência física:", "IGUAL" if not eq else f"{len(eq)} diferença(s)")
    for x in eq:
        print("  ", x)
    r = comparar(a, b)
    print(f"elementos: {r['n_a']} × {r['n_b']}")
    for t in r["so_a"]:
        print("só em A:", t["el"].de, t["el"].para, t["tipo"], np.round(t["a"], 1).tolist(), np.round(t["b"], 1).tolist())
    for t in r["so_b"]:
        print("só em B:", t["el"].de, t["el"].para, t["tipo"], np.round(t["a"], 1).tolist(), np.round(t["b"], 1).tolist())
    for d in r["difs"]:
        print("diferença:", d)
    for k in ("rest_so_a", "rest_so_b", "tes_so_a", "tes_so_b"):
        for x in r[k]:
            print(k, x)


if __name__ == "__main__":
    main(sys.argv[1:])
