"""Projeto de suportes de mola (hangers) como o CAESAR II:

1. peso restringido: caso W com cada mola trocada por apoio rígido vertical → carga QUENTE (a que a mola tem de
   segurar em operação);
2. operação sem as molas: as molas viram força constante igual à carga quente (k = 0, com H) no 1º caso OPE → curso
   vertical Δy de cada mola;
3. mola variável: k = variação × carga quente / |Δy| (variação padrão 25 %); carga FRIA (instalada) =
   carga quente + k·Δy (o tubo que sobe alivia a mola). Mola de carga constante: k = 0 e carga = carga quente.
Curso muito pequeno (< CURSO_MIN) dá k enorme: o relatório avisa que um suporte rígido serve.
Sem catálogo de fabricante: a mola sai teórica (k e carga a frio); a escolha do modelo comercial é do projetista.
"""
from __future__ import annotations

import copy

from .modelo import parcelas
from .solver import Analise

CURSO_MIN = 0.5           # mm


def _caso_ope(mod):
    from .casos_padrao import casos_padrao
    from .combinar import termos
    for c in list(mod.casos) + casos_padrao(mod):
        if c.tipo.upper() == "OPE" and not termos(c.definicao):
            return c
    return None


def projetar(mod) -> list:
    """projeta as molas "projetar"/"constante" do modelo (grava k e carga fria nelas); devolve o relatório"""
    alvo = [k for k, r in enumerate(mod.restricoes) if r.tipo == "MOLA" and r.mola in ("projetar", "constante")]
    if not alvo:
        return []
    # 1. peso restringido
    m1 = copy.deepcopy(mod)
    for k in alvo:
        r = m1.restricoes[k]
        r.tipo, r.rigidez, r.carga_fria, r.mola = "Y", None, None, ""
    res_w = Analise(m1).rodar("W")
    quente = {k: float(res_w.reacoes[k][1]) for k in alvo}
    # 2. operação com as molas como força constante
    ope = _caso_ope(mod)
    desl = {k: 0.0 for k in alvo}
    if ope is not None:
        m2 = copy.deepcopy(mod)
        for k in alvo:
            r = m2.restricoes[k]
            r.rigidez, r.carga_fria = 0.0, quente[k]
        dfn = ope.definicao if any(p == "H" for _, p in parcelas(ope.definicao)) else ope.definicao + "+H"
        res_o = Analise(m2).rodar(dfn, atrito=getattr(ope, "atrito", 1.0))
        def dy(r):                                    # curso: relativo ao CNODE (mola pendurada em outro tubo)
            return float(res_o.u[r.no][1] - (res_o.u[r.cnode][1] if r.cnode else 0.0))
        desl = {k: dy(mod.restricoes[k]) for k in alvo}
    # 3. mola
    out = []
    for k in alvo:
        r = mod.restricoes[k]
        W, dy = quente[k], desl[k]
        aviso = ""
        if W <= 0:
            aviso = "carga quente ≤ 0: o tubo não pesa nesse ponto (mola não serve)"
        if r.mola == "constante":
            kk, fria = 0.0, W
        else:
            curso = max(abs(dy), CURSO_MIN)
            if abs(dy) < CURSO_MIN:
                aviso = aviso or f"curso {dy:.2f} mm < {CURSO_MIN} mm: um suporte rígido serve"
            kk = r.variacao * abs(W) / curso
            fria = W + kk * dy
        r.rigidez, r.carga_fria = kk, fria
        out.append({"no": r.no, "tipo": r.mola, "carga_quente": W, "curso": dy, "k": kk, "carga_fria": fria,
                    "variacao": abs(fria - W) / abs(W) if W else 0.0, "aviso": aviso, "caso_ope": ope.definicao if ope else ""})
    return out


def texto(relatorio) -> str:
    linhas = ["Suportes de mola (projeto como o CAESAR: peso restringido → curso em operação):",
              "   nó  tipo        carga quente (N)  curso Δy (mm)   k (N/mm)  carga fria (N)  variação"]
    for d in relatorio:
        linhas.append(f"{d['no']:>5}  {d['tipo']:<10} {d['carga_quente']:>16.0f} {d['curso']:>14.2f} {d['k']:>10.1f} "
                      f"{d['carga_fria']:>15.0f} {100 * d['variacao']:>8.1f} %" + (f"  ⚠ {d['aviso']}" if d["aviso"] else ""))
    return "\n".join(linhas)
