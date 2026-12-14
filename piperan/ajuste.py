"""Ajuste do modelo com os parâmetros da tela do Modelador (parametros.json) — porte de ajustar_modelo.py do Modelador
CAESAR II, agora direto no Modelo (sem .CII e sem o CAESAR).

  - por ELEMENTO (meio do elemento -> trecho mais próximo das redes dos isos, ≤ 50 mm):
      T1, T2, T3, P1, P2, P hidrostática, parede, corrosão, massa específica do fluido
  - por SUPORTE (nó a ≤ 15 mm da posição do suporte): ANC; +Y; Y; GUIA -> +Y + lateral com folga (tubo vertical:
    X e Z, e o +Y sem atrito); BATENTE -> +Y + axial; GUIA+BATENTE; MOLA -> +Y (aviso). Dois no mesmo nó: fica o
    mais restritivo.
  - tês pedidos como forjados -> tipo 3.
Eixos: X = E, Y = EL, Z = −N.
"""
from __future__ import annotations

import numpy as np

from . import malha
from .modelo import Restricao

TOL_NO = 15.0
TOL_PCF = 100.0    # mm: suporte do iso × suporte que o PCF já pôs num nó
RIGIDEZ = {"ANC": 0, "GUIA+BATENTE": 1, "GUIA": 2, "BATENTE": 2, "Y": 3, "+Y": 4, "MOLA": 5}
COS = {"X": (1.0, 0.0, 0.0), "Y": (0.0, 1.0, 0.0), "+Y": (0.0, 1.0, 0.0), "Z": (0.0, 0.0, 1.0), "ANC": (0.0, 0.0, 0.0)}
PRESSAO = {"kpag": 1e-3, "kpa": 1e-3, "mpa": 1.0, "mpag": 1.0, "bar": 0.1, "barg": 0.1, "psi": 6.894757e-3,
           "psig": 6.894757e-3, "kgf/cm2": 0.0980665, "kgf/cm²": 0.0980665}


def para_caesar(xyz):
    e, n, el = xyz
    return np.array([e, el, -n], float)


def _dist_seg(p, a, b):
    v = b - a
    L2 = float(v @ v) or 1e-9
    t = min(1.0, max(0.0, float((p - a) @ v) / L2))
    return float(np.linalg.norm(p - (a + t * v)))


def _trechos(parametros, ligacoes):
    tr = []
    for i, p in enumerate(parametros):
        X = {x["id"]: para_caesar(x["xyz"]) for x in p["rede"]["nos"] if x.get("xyz") is not None}
        for t in p["rede"]["trechos"]:
            if t["a"] in X and t["b"] in X:
                tr.append((i, X[t["a"]], X[t["b"]]))
    for rl in ligacoes or ():
        X = {x["id"]: para_caesar(x["xyz"]) for x in rl["nos"] if x.get("xyz") is not None}
        if not X or not tr:
            continue
        P0 = next(iter(X.values()))
        i0 = min(((_dist_seg(P0, A, B), i) for i, A, B in list(tr)), key=lambda z: z[0])[1]
        for t in rl["trechos"]:
            if t["a"] in X and t["b"] in X:
                tr.append((i0, X[t["a"]], X[t["b"]]))
    return tr


def ajustar(mod, parametros, folga_guia_mm=2.0, atrito=0.3, ligacoes=()) -> dict:
    avisos = []
    P = mod.nos()                                  # vértices: para achar a linha de cada elemento
    P_fis = malha.montar(mod).pos                  # posição física: para achar o nó do suporte
    trechos = _trechos(parametros, ligacoes)
    z = lambda x: 0.0 if x in (None, "") else float(x)

    def tubo(p, diam):
        return min(p["tubos"], key=lambda t: abs((t.get("od_mm") or 0) - diam), default={}) if p["tubos"] else {}

    feitos = 0
    for e in mod.elementos:
        if e.de not in P or e.para not in P:
            continue
        meio = (P[e.de] + P[e.para]) / 2
        d, i = min(((_dist_seg(meio, A, B), i) for i, A, B in trechos), default=(None, None))
        if d is None or d > 50:
            avisos.append(f"elemento {e.de}-{e.para}: fora das linhas dos isos ({d and round(d)} mm) — valores do PCF mantidos")
            continue
        p = parametros[i]
        c = p["condicoes"]
        fp = PRESSAO.get(str(c.get("unidade_pressao") or "kPag").lower(), 1e-3)
        e.T[0], e.T[1], e.T[2] = z(c.get("T1")), z(c.get("T2")), z(c.get("T3"))
        e.P[0], e.P[1] = z(c.get("P1")) * fp, z(c.get("P2")) * fp
        e.P_hidro = z(c.get("Phid")) * fp
        tb = tubo(p, e.od)
        if tb.get("parede_mm"):
            e.t = float(tb["parede_mm"])
        if tb.get("corrosao_mm") is not None:
            e.corrosao = z(tb.get("corrosao_mm"))
        if p["fluido"].get("densidade"):
            e.rho_fluido = float(p["fluido"]["densidade"]) * 1e-9          # kg/m³ -> kg/mm³
        if e.E:
            from .pcf import material_do_banco
            material_do_banco(e)                                           # E a quente com as T novas
        feitos += 1

    def eixo_tubo(no):
        for e in mod.elementos:
            if e.de == no or e.para == no:
                d = np.abs(e.d)
                if d.max() > 0:
                    return int(d.argmax())
        return 0

    rest = [s for p in parametros for s in p["suportes"] + p["extremidades"]
            if s.get("xyz") and s.get("tipo") not in (None, "", "continua", "livre")]
    rest.sort(key=lambda s: RIGIDEZ.get(s.get("tipo"), 9))
    nos = [(no, x) for no, x in P_fis.items() if no > 0]
    com_suporte = sorted({r.no for r in mod.restricoes if r.no in P_fis})
    usados, escritas = {}, 0
    for s in rest:
        q = para_caesar(s.get("xyz_modelo") or s["xyz"])
        no, d = min(((no, float(np.linalg.norm(q - x))) for no, x in nos), key=lambda t: t[1])
        rotulo = s.get("tag") or "ponta"
        if d > TOL_NO and com_suporte:
            # o parametros.json guarda a posição do ISO; o PCF pode ter posto o suporte mais adiante (ponta da
            # conexão — pcf.componentes, "xyz_modelo" só em memória): vale o nó com suporte do PCF mais perto
            no2, d2 = min(((n, float(np.linalg.norm(q - P_fis[n]))) for n in com_suporte), key=lambda t: t[1])
            if d2 <= TOL_PCF and no2 not in usados:
                no, d = no2, 0.0
                avisos.append(f"{rotulo}: posto no suporte do PCF do nó {no2} ({d2:.0f} mm da posição do iso)")
        if d > TOL_NO:
            avisos.append(f"{rotulo}: sem nó a ≤ {TOL_NO:.0f} mm (mais perto: {no}, {d:.0f} mm)")
            continue
        if no in usados:
            avisos.append(f"{rotulo} ({s.get('tipo')}): mesmo nó {no} de {usados[no]} — mantido o mais restritivo")
            continue
        usados[no] = f"{rotulo} ({s.get('tipo')})"
        ax = eixo_tubo(no)
        lateral, axial = {0: "Z", 2: "X"}.get(ax), {0: "X", 2: "Z"}.get(ax)
        t = s["tipo"]
        if t == "ANC":
            lst = [("ANC", 0.0, 0.0)]
        elif t in ("+Y", "MOLA"):
            lst = [("+Y", 0.0, atrito)]
        elif t == "Y":
            lst = [("Y", 0.0, atrito)]
        else:
            lst = [("+Y", 0.0, atrito)]
            if "GUIA" in t and lateral:
                lst.append((lateral, folga_guia_mm, 0.0))
            if "GUIA" in t and ax == 1:                 # tubo vertical: guia nas duas horizontais, +Y sem atrito
                lst += [("X", folga_guia_mm, 0.0), ("Z", folga_guia_mm, 0.0)]
                lst[0] = ("+Y", 0.0, 0.0)
            if "BATENTE" in t and axial:
                lst.append((axial, 0.0, 0.0))
        if t == "MOLA":
            avisos.append(f"{s.get('tag')}: mola entra como +Y — modelar o hanger")
        mod.restricoes = [r for r in mod.restricoes if r.no != no]
        mod.restricoes += [Restricao(no=no, tipo=tp, folga=g, atrito=mu, cos=COS[tp], tag=s.get("tag") or "")
                           for tp, g, mu in lst]
        escritas += 1

    tes = 0
    for xyz in [x for p in parametros for x in p.get("tes_forjados") or []]:
        q = para_caesar(xyz)
        cand = [(float(np.linalg.norm(q - P_fis[i.no])), i) for i in mod.intersecoes if i.no in P_fis]
        if not cand:
            avisos.append(f"tê forjado em E/N/EL {xyz}: o modelo não tem tês")
            continue
        d, it = min(cand, key=lambda c: c[0])
        if d > 50:
            avisos.append(f"tê forjado em E/N/EL {xyz}: nenhum tê a ≤ 50 mm (mais perto: nó {it.no}, {d:.0f} mm)")
            continue
        if it.tipo != 3:
            it.tipo = 3
            tes += 1
    return {"elementos": feitos, "total_elementos": len(mod.elementos), "restricoes": escritas, "tes": tes,
            "avisos": avisos}
