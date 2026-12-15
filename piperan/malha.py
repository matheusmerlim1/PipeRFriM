"""Modelo (elementos do CAESAR) → malha de trechos para o solver.

Regras do CAESAR para a geometria:
- ΔX/ΔY/ΔZ de cada elemento leva ao VÉRTICE do nó TO;
- elemento com CURVA: o trecho reto vai do nó FROM até a tangência de entrada (nó de ângulo 0, se houver), segue o
  arco até a tangência de saída, onde FICA o nó TO; o próximo elemento sai do nó TO (posição física);
- nós intermediários da curva: ângulo em graus medido a partir da tangência de entrada; 'M' = meio do arco;
- rígido: mesmo eixo, rigidez muito maior, peso dado (+ fluido);
- redutor: 10 degraus retos com Ø e parede variando linearmente do FROM (Ø/parede do elemento) ao TO (Ø2/parede 2);
- junta de expansão: um trecho com a rigidez da junta (eixo = o do elemento; comprimento zero = eixo do vizinho).
Cada trecho guarda o elemento de origem para o cálculo de tensões (SIF, espessuras, pressões).
"""
from __future__ import annotations

from dataclasses import dataclass, field

import copy

import numpy as np

from .elementos import Geometria, Secao
from .modelo import G, Modelo

FATOR_RIGIDO = 1.0e3       # rígido = 1000 × a rigidez do tubo com o mesmo diâmetro/parede
DEGRAUS_REDUTOR = 10       # como o CAESAR


@dataclass
class Trecho:
    a: int                 # nó inicial (número do CAESAR ou auxiliar negativo)
    b: int
    geo: Geometria
    el: object             # Elemento de origem
    indice: int            # índice do elemento no modelo
    curva: bool = False
    k_flex: float = 1.0
    fator: float = 1.0     # rigidez (rígido = FATOR_RIGIDO)
    eixo: np.ndarray | None = None   # junta de expansão: eixo da junta


@dataclass
class Malha:
    pos: dict = field(default_factory=dict)       # nó -> posição física
    trechos: list = field(default_factory=list)
    avisos: list = field(default_factory=list)
    curvas: dict = field(default_factory=dict)    # nó -> (índice do elemento da curva) — nós em curvas (SIF)


def flexibilidade_curva(el) -> float:
    """B31.3 (Apêndice D / B31J): h = T·R/r2², k = 1,65/h (≥ 1); T = espessura da conexão ou parede nominal"""
    c = el.curva
    if c.k_fator:
        return c.k_fator
    T = c.t_conexao or el.t
    r2 = (el.od - T) / 2
    h = T * c.raio / r2 ** 2
    return max(1.65 / h / pressao_curva(el)[0], 1.0)


def pressao_curva(el) -> tuple[float, float]:
    """B31.3 Apêndice D, Nota 7 (curva de parede fina): k ÷ [1 + 6(P/Ej)(r2/T)^(7/3)(R/r2)^(1/3)] e
    i ÷ [1 + 3,25(P/Ej)(r2/T)^(5/2)(R/r2)^(2/3)], com P = a maior de P1…P9 e Ej = E a frio (como o CAESAR:
    os SIF não mudam de caso para caso). Gomos: sem correção. Devolve (divisor de k, divisor do SIF)."""
    c = el.curva
    P = max((p for p in el.P if p), default=0.0)
    if c is None or c.gomos or P <= 0 or not el.E:
        return 1.0, 1.0
    T = c.t_conexao or el.t
    r2 = (el.od - T) / 2
    x = P / el.E
    return (1 + 6 * x * (r2 / T) ** (7 / 3) * (c.raio / r2) ** (1 / 3),
            1 + 3.25 * x * (r2 / T) ** 2.5 * (c.raio / r2) ** (2 / 3))


def _unit(v):
    n = np.linalg.norm(v)
    return v / n if n > 1e-12 else v * 0


def montar(mod: Modelo) -> Malha:
    m = Malha()
    V = mod.nos()                                   # vértices
    els = mod.elementos
    saida = {}                                      # nó -> 1º elemento que sai dele
    for i, e in enumerate(els):
        saida.setdefault(e.de, i)
    fis = dict(V)
    geo_curva = {}
    for i, e in enumerate(els):
        if not e.curva:
            continue
        j = saida.get(e.para)
        if j is None:
            m.avisos.append(f"curva {e.de}-{e.para} sem elemento seguinte: tratada como reta")
            continue
        if np.linalg.norm(els[j].d) < 1e-9 or np.linalg.norm(e.d) < 1e-9:   # sem direção: o arco sairia NaN
            m.avisos.append(f"curva {e.de}-{e.para}: elemento sem comprimento ao lado — tratada como reta")
            continue
        u_in, u_out = _unit(e.d), _unit(els[j].d)
        th = float(np.arccos(np.clip(u_in @ u_out, -1, 1)))
        if th < 1e-6:
            m.avisos.append(f"curva {e.de}-{e.para} com ângulo zero: tratada como reta")
            continue
        if th > np.pi - 1e-6:                       # volta sobre si mesmo: plano do arco indefinido
            m.avisos.append(f"curva {e.de}-{e.para} de 180°: tratada como reta (divida em duas curvas)")
            continue
        R = e.curva.raio
        T = R * np.tan(th / 2)
        Vb = V[e.para]
        N, F = Vb - u_in * T, Vb + u_out * T
        if T > np.linalg.norm(e.d) + 1e-6:
            m.avisos.append(f"curva {e.de}-{e.para}: tangente {T:.1f} mm maior que o elemento")
        centro = N + R * _unit(u_out - u_in * (u_in @ u_out))
        geo_curva[i] = (N, F, centro, np.cross(u_in, u_out), th)
        fis[e.para] = F
    m.pos = fis
    aux = [0]

    def novo(p):
        aux[0] -= 1
        m.pos[aux[0]] = p
        return aux[0]

    for i, e in enumerate(els):
        fator = FATOR_RIGIDO if e.rigido is not None else 1.0
        if i not in geo_curva and e.junta:
            m.trechos.append(Trecho(e.de, e.para, Geometria(fis[e.de], fis[e.para]), e, i,
                                    eixo=_eixo_junta(els, i)))
            continue
        if i not in geo_curva and e.redutor and e.L > 0:
            _redutor(m, e, i, fis, novo)
            continue
        if i not in geo_curva:
            m.trechos.append(Trecho(e.de, e.para, Geometria(fis[e.de], fis[e.para]), e, i, fator=fator))
            continue
        N, F, c, w, th = geo_curva[i]
        R = e.curva.raio
        pontos = {0.0: None}
        for no, ang in e.curva.nos:
            a = th / 2 if ang == "M" else np.radians(float(ang))
            pontos[round(a, 9)] = no
        pontos[round(th, 9)] = e.para
        angs = sorted(pontos)
        ini = e.de
        if np.linalg.norm(N - fis[e.de]) > 1e-6:
            n0 = pontos[angs[0]] if pontos[angs[0]] is not None else novo(N)
            m.pos[n0] = N
            m.trechos.append(Trecho(e.de, n0, Geometria(fis[e.de], N), e, i, fator=fator))
            ini = n0
        elif pontos[angs[0]] is not None:
            m.avisos.append(f"nó {pontos[angs[0]]} coincide com {e.de} (curva sem trecho reto)")
        k = flexibilidade_curva(e)
        u0 = _unit(N - c)
        v0 = np.cross(_unit(w), u0)
        ant = ini
        for a in angs[1:]:
            no = pontos[a]
            p = c + R * (np.cos(a) * u0 + np.sin(a) * v0)
            if no is None:
                no = novo(p)
            m.pos[no] = p
            m.trechos.append(Trecho(ant, no, Geometria(m.pos[ant], p, centro=c, raio=R, normal=w), e, i,
                                    curva=True, k_flex=k, fator=fator))
            m.curvas[no] = i
            ant = no
        m.curvas[ini] = i
    return m


def _eixo_junta(els, i):
    e = els[i]
    if e.L > 0:
        return e.d / e.L
    for x in els[:i][::-1] + els[i + 1:]:
        if x.L > 0 and (x.para == e.de or x.de == e.para):
            return x.d / x.L
    return np.array([1.0, 0.0, 0.0])


def alfa_redutor(e) -> float:
    """ângulo do cone (graus): o informado ou o da geometria (meia diferença dos Ø sobre o comprimento)"""
    r = e.redutor
    if r.get("alfa"):
        return float(r["alfa"])
    return float(np.degrees(np.arctan(abs(e.od - r["od2"]) / 2 / e.L))) if e.L > 0 else 0.0


def _redutor(m, e, i, fis, novo):
    """redutor → DEGRAUS_REDUTOR trechos retos; cada um com o Ø e a parede do seu meio (cópia do elemento)"""
    r = e.redutor
    alfa = alfa_redutor(e)
    a = e.de
    for k in range(DEGRAUS_REDUTOR):
        f0, f1 = k / DEGRAUS_REDUTOR, (k + 1) / DEGRAUS_REDUTOR
        fm = (f0 + f1) / 2
        p = fis[e.de] + f1 * (fis[e.para] - fis[e.de])
        b = e.para if k == DEGRAUS_REDUTOR - 1 else novo(p)
        c = copy.copy(e)
        c.od = e.od + fm * (r["od2"] - e.od)
        c.t = e.t + fm * (r["t2"] - e.t)
        c.redutor = dict(r, alfa=alfa, od1=e.od, t1=e.t)
        m.trechos.append(Trecho(a, b, Geometria(m.pos[a], m.pos[b]), c, i))
        a = b


def pedacos_soltos(m: Malha, restricoes) -> list:
    """pedaços do modelo (ligados por trecho ou por CNODE) sem nenhuma restrição — ficam soltos no espaço:
    [lista ordenada de nós do pedaço] (só nós do CAESAR, sem os auxiliares)"""
    pai = {n: n for n in m.pos}

    def raiz(n):
        while pai[n] != n:
            pai[n] = pai[pai[n]]
            n = pai[n]
        return n

    def unir(a, b):
        if a in pai and b in pai:
            pai[raiz(a)] = raiz(b)
    for t in m.trechos:
        unir(t.a, t.b)
    for r in restricoes:
        if r.cnode:
            unir(r.no, r.cnode)
    presos = {raiz(r.no) for r in restricoes if r.no in pai}
    grupos = {}
    for n in m.pos:
        if raiz(n) not in presos:
            grupos.setdefault(raiz(n), []).append(n)
    return [sorted(n for n in g if n > 0) for g in grupos.values()]


def peso_linear(el, trecho_L, agua=False, fluido=True):
    """peso por comprimento (N/mm) do elemento: tubo + isolamento + fluido (WW: água, 1000 kg/m³)"""
    sec = Secao(el.od, el.t)
    rho_f = 1.0e-6 if agua else el.rho_fluido
    fl = rho_f * np.pi / 4 * sec.di ** 2 if (fluido or agua) else 0.0
    iso = el.rho_isol * np.pi / 4 * ((el.od + 2 * el.t_isol) ** 2 - el.od ** 2)
    if el.rigido is not None:                   # ajuda do CAESAR ("Insulation Weight on Rigid Elements"): peso
        if el.rigido <= 0:                      # informado + fluido + 1,75 × isolamento do tubo equivalente;
            return 0.0                          # rígido de peso zero = sem peso nenhum
        return (el.rigido / trecho_L if trecho_L > 0 else 0.0) + (fl + 1.75 * iso) * G
    return (el.rho_tubo * sec.A + iso + fl) * G
