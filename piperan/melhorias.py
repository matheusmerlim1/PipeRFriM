"""Sugestões de melhoria do modelo depois da análise: o que mudar para a tensão (ou a carga) ficar menor.

Cada sugestão nasce de uma regra de engenharia aplicada ao PIOR ponto de cada tipo de caso e, quando dá para mudar o
modelo sozinho, é TESTADA: aplica numa cópia, roda de novo os casos daquele tipo (e os de que eles dependem) e guarda
"antes → depois" — só fica na lista o que melhora. Regras:
  SUS/HYD/OCC acima do limite → apoio (+Y) no pior nó, no vizinho ou no meio do tubo reto vizinho
                                 (vão máximo estimado: σ = w·L²/(10·Z) ≤ Sh/2);
  apoio +Y que levanta na operação (carga ~0 no OPE) → suporte de mola;
  EXP acima do limite → soltar a ancoragem/restrição mais próxima (ANC → apoio + guia), curva de raio longo,
                        tê forjado no lugar de tê sem reforço, tubo um diâmetro menor; laço de expansão calculado
                        pela viga em balanço guiada (L = √(3·E·D·Δ/S_A)), sem teste automático;
  parede abaixo da mínima da B31.3 304.1.2 (t = P·D/(2(S·E·W + P·Y)) + c) → schedule acima.
"""
from __future__ import annotations

import copy
import heapq
import math
from dataclasses import dataclass, field
from typing import Callable

import numpy as np

from . import casos as C
from . import combinar, tubos
from .modelo import Restricao

VERTICAIS = {"ANC", "Y", "+Y", "MOLA"}
AXIAIS = {"X", "Z", "+X", "-X", "+Z", "-Z", "GUI", "LIM"}


@dataclass
class Sugestao:
    tipo: str                       # apoio, mola, soltar, raio, te, diametro, parede, laco
    no: int
    titulo: str
    motivo: str
    casos: tuple                    # tipos de caso que a mudança afeta (testados)
    aplicar: Callable | None = None # aplicar(mod) muda o modelo; None = só cálculo (não testável)
    antes: dict = field(default_factory=dict)    # {tipo: pior %}
    depois: dict = field(default_factory=dict)

    @property
    def ganho(self) -> float:
        return max((self.antes.get(t, 0) - self.depois.get(t, 0) for t in self.casos if t in self.depois),
                   default=0.0)

    def resumo(self) -> str:
        if not self.depois:
            return "cálculo (não testado)"
        return ", ".join(f"{t} {self.antes.get(t, 0):.0f} % → {self.depois[t]:.0f} %" for t in self.casos
                         if t in self.depois)


# ------------------------------------------------------------------ apoio: resultados e geometria
def piores(res) -> dict:
    """{tipo: (pct, nó, índice do elemento)} do pior ponto com admissível, por tipo de caso"""
    out = {}
    for rc in res.values():
        for tp in rc.tensoes:
            if tp.pct and tp.pct > out.get(rc.caso.tipo, (0,))[0]:
                out[rc.caso.tipo] = (tp.pct, tp.no, tp.trecho)
    return out


def _vertice(mod, no, trecho):
    """nó do MODELO (DE/PARA de um elemento) para o ponto de tensão: o pior ponto pode estar num nó interno de curva
    (18, 19) ou num nó auxiliar da malha (negativo: início do arco, degrau do redutor) — aí vale a ponta do elemento
    daquele trecho mais perto do ponto (na curva, o nó do canto)"""
    if any(no in (e.de, e.para) for e in mod.elementos):
        return no
    from .malha import montar
    ml = montar(mod)
    e = mod.elementos[ml.trechos[trecho].indice]
    p = np.asarray(ml.pos[no], float)
    return min((e.de, e.para), key=lambda n: float(np.linalg.norm(np.asarray(ml.pos[n], float) - p)))


def _pior_por_tipo(res) -> dict:
    return {t: v[0] for t, v in piores(res).items()}


def _vizinhos(mod) -> dict:
    g = {}
    for i, e in enumerate(mod.elementos):
        g.setdefault(e.de, []).append((e.para, e.L, i))
        g.setdefault(e.para, []).append((e.de, e.L, i))
    return g


def caminhos(mod, origem):
    """(dist, prev): comprimento de tubo de cada nó até a origem e o nó/elemento anterior no menor caminho"""
    g, dist, prev, fila = _vizinhos(mod), {origem: 0.0}, {}, [(0.0, origem)]
    while fila:
        d, n = heapq.heappop(fila)
        if d > dist.get(n, math.inf):
            continue
        for m, L, i in g.get(n, []):
            if d + L < dist.get(m, math.inf):
                dist[m], prev[m] = d + L, (n, i)
                heapq.heappush(fila, (d + L, m))
    return dist, prev


def distancias(mod, origem) -> dict:
    return caminhos(mod, origem)[0]


def _trilha(prev, fim):
    """[(nó, elemento que chega nele)] da origem até fim"""
    out = [(fim, None)]
    while out[-1][0] in prev:
        n, i = prev[out[-1][0]]
        out[-1] = (out[-1][0], i)
        out.append((n, None))
    return out[::-1]


def vao_livre(mod, no, apoios):
    """trilha do vão sem apoio vertical que contém o nó: [(nó, distância desde o início do vão)] entre os dois apoios
    mais próximos (um de cada lado; se o nó já é apoio, do nó até o apoio seguinte mais próximo)"""
    dist, prev = caminhos(mod, no)
    lados = []
    for a in sorted((n for n in apoios if n in dist and n != no), key=dist.get):
        t = [n for n, _ in _trilha(prev, a)]
        if not any(set(t[1:]) & set(x[1:]) for x in lados):    # outro lado: trilha não passa pela do 1º apoio
            lados.append(t)
        if len(lados) == (1 if no in apoios else 2):
            break
    if not lados:
        return []
    nos = lados[0][::-1] if len(lados) == 1 else lados[0][::-1] + lados[1][1:]
    if len(lados) == 1:
        nos = nos[::-1]
    out, d = [(nos[0], 0.0)], 0.0
    g = _vizinhos(mod)
    for a, b in zip(nos, nos[1:]):
        d += next(L for m, L, _ in g[a] if m == b)
        out.append((b, d))
    return out


def _secao(e):
    di = e.od - 2 * e.t
    Z = math.pi * (e.od ** 4 - di ** 4) / (32 * e.od)
    return di, Z


def _el(mod, de, para):
    return next(i for i, x in enumerate(mod.elementos) if x.de == de and x.para == para)


def _casos_para(mod, tipos) -> list:
    """os casos desses tipos + os casos de que as combinações deles dependem (na ordem do modelo)"""
    por_n = {c.numero: c for c in mod.casos}
    quero = set()

    def pedir(n):
        if n in quero or n not in por_n:
            return
        quero.add(n)
        for _, k in combinar.termos(por_n[n].definicao) or []:
            pedir(k)
    for c in mod.casos:
        if c.tipo in tipos:
            pedir(c.numero)
    return [c for c in mod.casos if c.numero in quero]


def rodar_tipos(mod, tipos) -> dict:
    from . import molas
    from .projeto import preparar
    m = copy.deepcopy(mod)
    erros = preparar(m)                              # direção das guias novas, etc.
    if erros:
        raise ValueError(erros[0])
    molas.projetar(m)
    return C.rodar(m, casos=_casos_para(m, tipos), pulados=[])


# ------------------------------------------------------------------ regras
def _pontos(mod, trilha, alvos):
    """para cada distância alvo ao longo da trilha: o nó existente mais perto, ou o meio do tubo reto que contém o
    alvo (se o nó ficar longe); [(nó, None) | (de, para)] sem repetir e sem os apoios das pontas"""
    g, out = _vizinhos(mod), []
    for d in alvos:
        k = min(range(len(trilha)), key=lambda j: abs(trilha[j][1] - d))
        if 0 < k < len(trilha) - 1 and abs(trilha[k][1] - d) <= 0.15 * max(trilha[-1][1], 1.0):
            p = (trilha[k][0], None)
        else:
            j = next((j for j in range(len(trilha) - 1) if trilha[j][1] <= d <= trilha[j + 1][1]), None)
            if j is None:
                continue
            a, b = trilha[j][0], trilha[j + 1][0]
            i = next(i for m, _, i in g[a] if m == b)
            e = mod.elementos[i]
            if e.curva is not None or e.rigido is not None or e.redutor or e.junta:
                continue
            p = (e.de, e.para)
        if p not in out:
            out.append(p)
    return out


def _apoios(alvos):
    def f(m):
        for a, b in alvos:
            _apoio(None, a, b)(m)
    return f


def _apoio(mod, de, para=None):
    """aplicar(): +Y no nó `de`; com `para`, divide o tubo reto de→para e põe o +Y no nó novo do meio"""
    def f(m):
        if para is None:
            m.restricoes.append(Restricao(no=de, tipo="+Y"))
            return
        from .projeto import dividir
        k = dividir(m, _el(m, de, para))
        m.restricoes.append(Restricao(no=m.elementos[k].de, tipo="+Y"))
    return f


def regras_peso(mod, res, limite) -> list:
    out = []
    verticais = {r.no for r in mod.restricoes if r.tipo in VERTICAIS}
    for tipo in ("SUS", "HYD", "OCC"):
        p = piores(res).get(tipo)
        if not p or p[0] < limite:
            continue
        pct, no, trecho = p
        no = _vertice(mod, no, trecho)
        e = next(x for x in mod.elementos if no in (x.de, x.para))
        dist = distancias(mod, no)
        perto = min((dist[n] for n in verticais if n in dist), default=math.inf)
        _, Z = _secao(e)
        from .malha import peso_linear
        w = peso_linear(e, e.L or 1.0)
        rc = next(r for r in res.values() if r.caso.tipo == tipo)
        Sh = max((t.admissivel for t in rc.tensoes if t.admissivel), default=0.0)
        vao = math.sqrt(10 * Z * 0.5 * Sh / w) if w > 0 and Sh else None
        motivo = (f"{tipo} {pct:.0f} % do admissível no nó {no}"
                  + ("" if perto < math.inf else "; nenhum apoio vertical no caminho")
                  + (f"; vão máximo estimado {vao / 1000:.1f} m (σ = w·L²/10Z ≤ Sh/2)" if vao else ""))
        trilha = vao_livre(mod, no, verticais)
        span = trilha[-1][1] if trilha else 0.0
        motivo += f"; vão sem apoio {span / 1000:.1f} m" if span else ""
        n_apoios = max(1, math.ceil(span / vao) - 1) if vao and span else 1
        for n in sorted({1, n_apoios}):
            alvos = _pontos(mod, trilha, [span * k / (n + 1) for k in range(1, n + 1)])
            if not alvos:
                continue
            onde = ", ".join(f"nó {a}" if b is None else f"meio de {a}→{b}" for a, b in alvos)
            tit = (f"Colocar apoio (+Y) no meio do vão ({onde})" if n == 1 else
                   f"Colocar {n} apoios (+Y), um a cada {span / (n + 1) / 1000:.1f} m ({onde})")
            out.append(Sugestao("apoio", alvos[0][0], tit, motivo, (tipo,), _apoios(alvos)))
    return out


def regras_mola(mod, res) -> list:
    sus = [r for r in res.values() if r.caso.tipo == "SUS"]
    ope = [r for r in res.values() if r.caso.tipo == "OPE"]
    if not sus or not ope:
        return []
    out = []
    for k, r in enumerate(mod.restricoes):
        if r.tipo != "+Y" or k not in sus[0].res.reacoes:
            continue
        fs = sus[0].res.reacoes[k][1]
        fo = min(abs(o.res.reacoes[k][1]) for o in ope if k in o.res.reacoes)
        if fs > 1.0 and fo < 0.01 * fs:
            def f(m, no=r.no):
                q = next(x for x in m.restricoes if x.no == no and x.tipo == "+Y")
                q.tipo, q.mola = "MOLA", "projetar"
            out.append(Sugestao("mola", r.no, f"Trocar o apoio do nó {r.no} por suporte de mola",
                                f"o apoio carrega {fs / 1000:.2f} kN no SUS e levanta na operação (≈ 0 kN): "
                                "o peso vai para os vizinhos", ("Alt-SUS", "SUS"), f))
    return out


def _soltar(no, tipo):
    def f(m):
        m.restricoes = [x for x in m.restricoes if not (x.no == no and x.tipo == tipo)]
        if tipo == "ANC":
            from .projeto import _eixo_no
            ax = _eixo_no(m, no)
            vertical = ax is not None and abs(float(np.asarray(ax, float)[1])) > 0.99
            guia = [Restricao(no=no, tipo="X"), Restricao(no=no, tipo="Z")] if vertical else [Restricao(no=no, tipo="GUI")]
            m.restricoes += [Restricao(no=no, tipo="+Y")] + guia      # tubo vertical: guia lateral = X + Z
    return f


def regras_dilatacao(mod, res, limite) -> list:
    p = piores(res).get("EXP")
    if not p or p[0] < limite:
        return []
    pct, ponto, trecho = p
    no = _vertice(mod, ponto, trecho)
    out = []
    base = f"EXP {pct:.0f} % do admissível no nó {no}"
    dist = distancias(mod, no)
    pontas = {n for n, v in _vizinhos(mod).items() if len(v) == 1}
    rest = sorted(((dist[r.no], r) for r in mod.restricoes if r.no in dist and (r.tipo == "ANC" or r.tipo in AXIAIS)),
                  key=lambda z: z[0])
    vistos = set()
    for d, r in rest:
        if (r.no, r.tipo) in vistos or len(vistos) >= 2:
            continue
        vistos.add((r.no, r.tipo))
        acao = "trocar a ancoragem por apoio + guia" if r.tipo == "ANC" else f"tirar a restrição {r.tipo}"
        obs = " (se for bocal de equipamento, não dá para soltar: prefira o laço)" if r.no in pontas else ""
        out.append(Sugestao("soltar", r.no, f"No nó {r.no}: {acao}",
                            f"{base}; a restrição a {d / 1000:.1f} m segura a dilatação{obs}", ("EXP",),
                            _soltar(r.no, r.tipo)))
    els = [x for x in mod.elementos if no in (x.de, x.para)]
    for e in els:
        nps, _ = tubos.identificar(e.od, e.t)
        if e.curva is not None and nps and e.curva.raio < 1.4 * _nps_pol(nps) * 25.4:
            def f(m, de=e.de, para=e.para, r=1.5 * _nps_pol(nps) * 25.4):
                m.elementos[_el(m, de, para)].curva.raio = r
            out.append(Sugestao("raio", e.para, f"Curva do nó {e.para} com raio longo (1,5 D)",
                                f"{base}; curva de raio curto concentra tensão (SIF maior)", ("EXP",), f))
    for t in mod.intersecoes:
        if t.no == no and t.tipo == 2:
            def f(m, n=no):
                next(x for x in m.intersecoes if x.no == n).tipo = 3
            out.append(Sugestao("te", no, f"Tê do nó {no}: forjado (B16.9) em vez de sem reforço",
                                f"{base}; tê sem reforço tem o maior SIF", ("EXP", "SUS"), f))
    e = els[0]
    nps, sch = tubos.identificar(e.od, e.t)
    lista = tubos.nps_lista()
    if nps and nps in lista and lista.index(nps) > 0:
        menor = lista[lista.index(nps) - 1]
        s2 = sch if sch in tubos.schedules(menor) else ("STD" if "STD" in tubos.schedules(menor) else None)
        if s2:
            od2, t2 = tubos.od_mm(menor), tubos.parede_mm(menor, s2)

            def f(m, od=e.od, od2=od2, t2=t2):
                for x in m.elementos:
                    if abs(x.od - od) < 0.01:
                        x.od, x.t = od2, t2
            out.append(Sugestao("diametro", no, f"Tubo um diâmetro menor: NPS {nps} → {menor} ({s2})",
                                f"{base}; a tensão térmica cresce com o diâmetro (σ ∝ E·D·Δ/L²) — confira a vazão "
                                "e a perda de carga antes", ("EXP", "SUS"), f))
    Sa = next((t.admissivel for rc in res.values() if rc.caso.tipo == "EXP" for t in rc.tensoes
               if t.no == ponto and t.admissivel), None)
    Delta = _dilatacao_do_trecho(mod, e)
    if Sa and Delta > 0:
        L = math.sqrt(3 * e.E * e.od * Delta / Sa)
        out.append(Sugestao("laco", no, f"Laço de expansão (U) perto do nó {no}: pernas de ≈ {L / 1000:.1f} m",
                            f"{base}; o trecho reto dilata {Delta:.1f} mm; viga em balanço guiada: "
                            f"L = √(3·E·D·Δ/S_A) = {L:.0f} mm", ("EXP",)))
    return out


def _nps_pol(nps):
    a = nps.split()
    return sum(float(x.split("/")[0]) / float(x.split("/")[1]) if "/" in x else float(x) for x in a)


def _dilatacao_do_trecho(mod, e) -> float:
    """Δ (mm) do trecho reto que contém o elemento e: soma dos elementos colineares em sequência, T1"""
    from .materiais import deformacao_termica
    i = mod.elementos.index(e)
    u = e.d / (np.linalg.norm(e.d) or 1.0)
    tot = 0.0
    for passo in (-1, 1):
        k = i if passo == 1 else i - 1
        while 0 <= k < len(mod.elementos):
            x = mod.elementos[k]
            n = np.linalg.norm(x.d)
            if n == 0 or abs(float(np.dot(x.d / n, u))) < 0.999 or x.curva is not None and k != i:
                break
            tot += n * deformacao_termica(x.material, x.T[0], numero=x.material_no)
            k += passo
    return abs(tot)


def regras_parede(mod) -> list:
    """B31.3 304.1.2: t = P·D/(2(S·E·W + P·Y)) + c, E = W = 1, Y = 0,4; nominal = t/(1 − tolerância)"""
    out, vistos = [], set()
    for e in mod.elementos:
        P = max(e.P[:9] + [e.P_hidro / 1.5 if e.P_hidro else 0.0])
        nps, sch = tubos.identificar(e.od, e.t)
        if P <= 0 or not nps or (e.od, e.t) in vistos:
            continue
        S = C._Sh(e, mod, 0)[0]
        if not S:
            continue
        tol = (e.tol_fabricacao or 12.5) / 100.0
        t_min = (P * e.od / (2 * (S + 0.4 * P)) + e.corrosao) / (1 - tol)
        if e.t >= t_min:
            continue
        vistos.add((e.od, e.t))
        novo = next((s for s in tubos.schedules(nps) if tubos.parede_mm(nps, s) >= t_min), None)
        if not novo:
            continue
        t2 = tubos.parede_mm(nps, novo)

        def f(m, od=e.od, t=e.t, t2=t2):
            for x in m.elementos:
                if abs(x.od - od) < 0.01 and abs(x.t - t) < 0.01:
                    x.t = t2
        out.append(Sugestao("parede", e.para, f"Aumentar a parede do NPS {nps}: {sch} → {novo} ({t2:.2f} mm)",
                            f"parede {e.t:.2f} mm < mínima {t_min:.2f} mm para {P * 1000:.0f} kPa (B31.3 304.1.2, "
                            f"S = {S:.0f} MPa, tolerância {100 * tol:.1f} %)", ("SUS", "HYD"), f))
    return out


# ------------------------------------------------------------------ montagem e teste
def sugerir(mod, res, limite=70.0, testar=True, maximo=8, progresso=None) -> list:
    """lista de Sugestao, testadas (antes → depois) e em ordem de ganho; as que pioram ou não mudam saem"""
    brutas = regras_peso(mod, res, limite) + regras_mola(mod, res) + regras_dilatacao(mod, res, limite) \
        + regras_parede(mod)
    antes = _pior_por_tipo(res)
    out = []
    for k, s in enumerate(brutas):
        s.casos = tuple(t for t in s.casos if t in antes) or s.casos   # só os tipos que o modelo tem
        s.antes = {t: antes.get(t, 0.0) for t in s.casos}
        if not testar or s.aplicar is None or k >= maximo * 2:
            out.append(s)
            continue
        if progresso:
            progresso(f"testando {k + 1}/{len(brutas)}: {s.titulo}")
        try:
            m = copy.deepcopy(mod)
            s.aplicar(m)
            s.depois = _pior_por_tipo(rodar_tipos(m, s.casos))
            s.depois = {t: s.depois.get(t, 0.0) for t in s.casos}
        except Exception as ex:  # noqa: BLE001 — sugestão que não se aplica a este modelo sai da lista
            if progresso:
                progresso(f"  não deu: {ex}")
            continue
        if s.tipo == "mola" or s.ganho >= max(2.0, 0.05 * max(s.antes.values(), default=0.0)):   # melhora de verdade
            out.append(s)
    testadas = sorted([s for s in out if s.depois], key=lambda s: (-s.ganho, s.tipo != "mola"))
    return testadas[:maximo] + [s for s in out if not s.depois]
