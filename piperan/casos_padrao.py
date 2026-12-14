"""Casos de carga RECOMENDADOS, como o CAESAR II monta para um modelo sem casos (PCF, .CII, modelo novo).

Regra conferida na lista do CAESAR 14 do caso_a (T1 25 °C / P1 0, T2 55 °C / P2 343 kPa, apoios +Y com atrito):
  L1 HYD WW+HP · L2 OPE W+T1+P2 · L3 Alt-SUS W+P2 · L4 OPE W+T2+P2 · L5 Alt-SUS W+P2 · L6 SUS W · L7 SUS W+P2 ·
  L8 EXP L2-L6 · L9 EXP L4-L7 · L10 EXP L2-L4
  - HYD só se houver pressão hidrostática;
  - um OPE por temperatura Tn: W+Tn+Pn; sem Pn, a MAIOR pressão definida;
  - Alt-SUS logo depois de cada OPE quando há apoio não linear (+Y, folga, atrito): W + a pressão do OPE;
  - SUS: W+Pn de cada temperatura (sem Pn: só W), sem repetir;
  - EXP: OPEn − SUSn e, com 2+ temperaturas, a faixa entre os OPE (1º − 2º, ...).
  - deslocamentos impostos Dn entram no OPE n (OPE só com Dn, sem Tn, também é criado); forças Fn no OPE e no SUS
    (recomendação do CAESAR: OPE W+D1+T1+P1+F1, SUS W+P1+F1).
"""
from __future__ import annotations

from .modelo import Caso

NAO_LINEAR = {"+Y", "-Y", "+X", "-X", "+Z", "-Z"}


def _definidos(mod, campo):
    n = len(getattr(mod.elementos[0], campo)) if mod.elementos else 0
    return [i for i in range(n) if any(abs(getattr(e, campo)[i]) > 1e-12 for e in mod.elementos)]


def _vetores(mod):
    Ds = sorted({j for r in mod.restricoes if getattr(r, "desloc", None) for j, v in enumerate(r.desloc) if v})
    Fs = sorted({j for vs in getattr(mod, "forcas", {}).values() for j, v in enumerate(vs)
                 if v is not None and any(abs(x) > 1e-12 for x in v)})
    return Ds, Fs


def casos_padrao(mod) -> list:
    Ds, Fs = _vetores(mod)
    Ts, Ps = sorted(set(_definidos(mod, "T")) | set(Ds)), _definidos(mod, "P")
    hp = any(e.P_hidro > 0 for e in mod.elementos)
    h = "+H" if any(r.tipo == "MOLA" for r in mod.restricoes) else ""
    nao_linear = any(r.tipo in NAO_LINEAR or r.folga > 0 or r.atrito > 0 for r in mod.restricoes)
    pmax = max(Ps, key=lambda j: max(e.P[j] for e in mod.elementos)) if Ps else None
    casos = []

    def novo(tipo, dfn):
        casos.append(Caso(len(casos) + 1, tipo, dfn))
        return len(casos)

    if hp:
        novo("HYD", f"WW+HP{h}")
    ope = []
    for i in Ts:
        j = i if i in Ps else pmax
        p = f"+P{j + 1}" if j is not None else ""
        f = f"+F{i + 1}" if i in Fs else ""
        d = f"+D{i + 1}" if i in Ds else ""
        t = f"+T{i + 1}" if i in _definidos(mod, "T") else ""
        ope.append((novo("OPE", f"W{d}{t}{p}{h}{f}"), i))
        if nao_linear:
            novo("Alt-SUS", f"W{p}{h}{f}")
    sus, sus_de = {}, {}
    for _, i in ope or [(None, None)]:
        dfn = f"W+P{i + 1}" if i is not None and i in Ps else ("W" if Ts else (f"W+P{pmax + 1}" if Ps else "W"))
        dfn += h
        dfn += f"+F{i + 1}" if i is not None and i in Fs else ("+F1" if i is None and 0 in Fs else "")
        if dfn not in sus:
            sus[dfn] = novo("SUS", dfn)
        sus_de[i] = sus[dfn]
    for n, i in ope:
        s = sus_de[i]
        k = len(casos) + 1
        novo("EXP", f"L{k}=L{n}-L{s}")
    for (a, _), (b, _) in zip(ope, ope[1:]):
        k = len(casos) + 1
        novo("EXP", f"L{k}=L{a}-L{b}")
    return casos
