"""Casos COMBINADOS como o CAESAR II: "L3=L1-L2", "L45=L6+L29", "L9=L1,L2,L3", "0.5L1+L2" — e o MÉTODO de combinação.

Métodos (ordem da lista do editor de casos do CAESAR = código j4 do ._J; confirmados no caso_b: 0 ALG, 3 ABS, 4 MAX):
  ALG      soma algébrica de deslocamentos, esforços e reações; as TENSÕES são recalculadas dos esforços combinados
           (pressão também combinada: L10−L8 com P1 nos dois → sem pressão) — feito em casos.py
  SCALAR   deslocamentos/esforços algébricos; tensões somadas como escalares (com o sinal do fator)
  SRSS     raiz da soma dos quadrados, componente a componente (tensões também)
  ABS      soma dos módulos, componente a componente (tensões também) — conferido: L45 = L6+L29 do caso_b,
           DX 8,196 = |−1,144| + |7,052|; tensão de código 12 562,7 = 5 243,4 + 7 319,3
  MAX/MIN  o de maior/menor módulo (com sinal); SIGNMAX/SIGNMIN o maior/menor valor com sinal
"""
from __future__ import annotations

import re
from dataclasses import replace

import numpy as np

from .solver import Resultado

METODOS = ["ALG", "SCALAR", "SRSS", "ABS", "MAX", "MIN", "SIGNMAX", "SIGNMIN"]
_FORMA = re.compile(r"^[+-]?(\d*\.?\d+\*?)?L\d+([+,-](\d*\.?\d+\*?)?L\d+)*$")
_TERMO = re.compile(r"([+-]?)(\d*\.?\d*)\*?L(\d+)")


def termos(definicao: str):
    """[(fator, nº do caso)] de uma combinação, ou None se for caso básico"""
    d = re.sub(r"^L\d+=", "", definicao.replace(" ", "").upper())
    if not _FORMA.match(d):
        return None
    out = []
    for m in _TERMO.finditer(d):
        f = float(m[2]) if m[2] else 1.0
        out.append((-f if m[1] == "-" else f, int(m[3])))
    return out


def _reduzir(metodo, A):
    """A: (n_casos, ...) já multiplicado pelos fatores → combinação componente a componente"""
    if metodo in ("ALG", "SCALAR"):
        return A.sum(0)
    if metodo == "ABS":
        return np.abs(A).sum(0)
    if metodo == "SRSS":
        return np.sqrt((A ** 2).sum(0))
    if metodo in ("MAX", "MIN"):
        k = (np.abs(A).argmax(0) if metodo == "MAX" else np.abs(A).argmin(0))
        return np.take_along_axis(A, k[None, ...], 0)[0]
    if metodo == "SIGNMAX":
        return A.max(0)
    if metodo == "SIGNMIN":
        return A.min(0)
    raise ValueError(f"método de combinação {metodo!r} desconhecido (use {', '.join(METODOS)})")


def resultado(metodo: str, partes: list, definicao: str) -> Resultado:
    """partes = [(fator, Resultado)] → Resultado combinado (deslocamentos, esforços, reações)"""
    metodo = (metodo or "ALG").upper()
    r = Resultado(definicao)
    r0 = partes[0][1]
    r.u = {n: _reduzir(metodo, np.array([f * p.u[n] for f, p in partes])) for n in r0.u}
    r.esforcos = [_reduzir(metodo, np.array([f * p.esforcos[i] for f, p in partes])) for i in range(len(r0.esforcos))]
    # reações: combinadas como CARGA NO SUPORTE (o que o CAESAR combina e mostra) e guardadas de volta como força no
    # tubo — no ALG dá no mesmo; no ABS/SRSS a carga no suporte sai positiva, como no relatório de restrições dele
    r.reacoes = {k: -_reduzir(metodo, np.array([-f * p.reacoes.get(k, np.zeros(6)) for f, p in partes]))
                 for k in r0.reacoes}
    for _, p in partes:
        r.avisos += [a for a in p.avisos if a not in r.avisos]
    return r


CAMPOS = ("axial", "flexao", "torcao", "circ", "codigo")


def tensoes(metodo: str, partes: list) -> list:
    """partes = [(fator, [TensaoPonta])] → tensões combinadas ponto a ponto (métodos que não recalculam)"""
    metodo = (metodo or "ALG").upper()
    listas = [ts for _, ts in partes]
    if not listas or any(len(ts) != len(listas[0]) for ts in listas):
        return []
    out = []
    for j, base in enumerate(listas[0]):
        valores = {c: _reduzir(metodo, np.array([f * getattr(ts[j], c) for f, ts in partes])) for c in CAMPOS}
        if metodo == "SCALAR":
            valores["codigo"] = abs(valores["codigo"])
        out.append(replace(base, **{c: float(v) for c, v in valores.items()}, admissivel=None))
    return out
