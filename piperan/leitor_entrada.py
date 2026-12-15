"""Leitura da LISTAGEM DE ENTRADA do CAESAR II exportada em texto (Data Export Wizard → <JOB>_INPUT.TXT, ex.
MC_INPUT.TXT): seções com título ("ELEMENT DATA", "BEND DATA"...), linha de colunas separadas por ';' e linhas de dados
até uma linha em branco. Valores −1,0101 = "não definido / padrão"; ângulo −2,0202 = nó 'M' (meio da curva).

ler(caminho) -> Modelo (unidades internas: mm, N, MPa, kg/mm³, °C — conversão pelo UNITS DATA do próprio arquivo).
"""
from __future__ import annotations

import re

import numpy as np

from .modelo import Admissivel, Caso, Curva, Elemento, Intersecao, Modelo, Restricao

NAO_DEF = -1.0101
MEIO = -2.0202

# tipos de restrição (RES_TYPEID). Conferidos nos modelos de referência (saída "Rigid ANC/X/Y/Z/+Y"): 1, 2, 3, 4, 14.
TIPO_RESTRICAO = {1: "ANC", 2: "X", 3: "Y", 4: "Z", 5: "RX", 6: "RY", 7: "RZ", 14: "+Y", 15: "-Y",
                  12: "+X", 13: "-X", 16: "+Z", 17: "-Z"}
CONFERIDOS = {1, 2, 3, 4, 14}

# rótulo de unidade -> fator para a unidade interna
_COMPRIMENTO = {"mm.": 1.0, "cm.": 10.0, "m.": 1000.0, "in.": 25.4, "ft.": 304.8}
_FORCA = {"N.": 1.0, "kN.": 1000.0, "lb.": 4.448222, "Kg.": 9.80665, "kg.": 9.80665}
_TENSAO = {"KPa": 1e-3, "kPa": 1e-3, "MPa": 1.0, "Pa": 1e-6, "lb./sq.in.": 6.894757e-3, "psi": 6.894757e-3,
           "bars": 0.1, "bar": 0.1, "N./sq.mm.": 1.0, "Kg./sq.cm.": 0.0980665}
_DENSIDADE = {"kg./cu.cm.": 1e-3, "lb./cu.in.": 0.45359237 / 16387.064, "kg./cu.m.": 1e-9}
_RIGIDEZ = {"N./cm.": 0.1, "N./mm.": 1.0, "lb./in.": 0.1751268, "kN./m.": 1.0}


def _secoes(caminho):
    """{título: (colunas, [linhas como listas de texto])}"""
    L = open(caminho, encoding="latin1").read().splitlines()
    out, k = {}, 0
    while k < len(L):
        t = L[k].strip()
        if t and ";" not in t and re.fullmatch(r"[A-Z][A-Z /&_-]+", t) and k + 1 < len(L) and ";" in L[k + 1]:
            cols = [c.strip() for c in L[k + 1].split(";")]
            linhas, m = [], k + 2
            while m < len(L) and L[m].strip():
                linhas.append([c.strip() for c in L[m].split(";")])
                m += 1
            out[t] = (cols, linhas)
            k = m
        else:
            k += 1
    return out


def _f(s, padrao=0.0):
    try:
        v = float(s)
    except (TypeError, ValueError):
        return padrao
    return padrao if abs(v - NAO_DEF) < 1e-4 else v


def _tabela(sec, nome):
    cols, linhas = sec.get(nome, ([], []))
    return [dict(zip(cols, l)) for l in linhas]


def _unidades(sec):
    u = _tabela(sec, "UNITS DATA")
    u = u[0] if u else {}
    def fator(rotulo, mapa, padrao):
        r = (u.get(rotulo) or "").strip()
        if not r:
            return padrao
        if r not in mapa:
            raise ValueError(f"unidade não suportada em {rotulo}: {r!r}")
        return mapa[r]
    tc = (u.get("TEMP_COEF_LABEL") or "C").strip()
    if tc not in ("C", ""):
        raise ValueError(f"temperatura em {tc!r}: só °C por enquanto")
    return {"L": fator("LENGTH_LABEL", _COMPRIMENTO, 1.0), "F": fator("FORCE_LABEL", _FORCA, 1.0),
            "S": fator("STRESS_LABEL", _TENSAO, 1e-3), "P": fator("PRESSURE_LABEL", _TENSAO, 1e-3),
            "E": fator("EMOD_LABEL", _TENSAO, 1e-3), "rho_t": fator("PDENS_LABEL", _DENSIDADE, 1e-3),
            "rho_i": fator("IDENS_LABEL", _DENSIDADE, 1e-3), "rho_f": fator("FDENS_LABEL", _DENSIDADE, 1e-3),
            "K": fator("TRANS_STIFF_LABEL", _RIGIDEZ, 0.1), "U": fator("UNIF_LOAD_LABEL", _RIGIDEZ, 0.1),
            "D": fator("DIAMETER_LABEL", _COMPRIMENTO, 1.0), "t": fator("THICKNESS_LABEL", _COMPRIMENTO, 1.0)}


VAZIO = -1.0101                                     # campo em branco no MC_INPUT


def _uniformes(sec, u):
    """UNIFORM LOAD DATA: por ponteiro, 9 vetores (U1..U9) UX/UY/UZ + UTYPE (1 = em g, 0 = força/comprimento).
    Campo em branco herda o valor do ponteiro anterior; vetor todo em branco = sem carga."""
    tab = {}
    for r in _tabela(sec, "UNIFORM LOAD DATA"):
        tab.setdefault(int(_f(r["UNIF_PTR"])), {})[int(_f(r["VECTOR_NUM"]))] = r
    out = {}
    vazio = lambda x: x is None or abs(x - VAZIO) < 1e-4
    atual = [[None, None, None, None] for _ in range(9)]           # ux, uy, uz, utype (herdados)
    for ptr in sorted(tab):
        vet = []
        for q in range(9):
            r = tab[ptr].get(q + 1, {})
            for j, c in enumerate(("UX", "UY", "UZ", "UTYPE")):
                v = _f(r.get(c), None)
                if not vazio(v):
                    atual[q][j] = v
            ux, uy, uz, ut = atual[q]
            if ux is None and uy is None and uz is None:
                vet.append(None)
                continue
            em_g = bool(ut and ut > 0.5)
            v = np.array([ux or 0.0, uy or 0.0, uz or 0.0]) * (1.0 if em_g else u["U"])
            vet.append((v, em_g))
        out[ptr] = vet
    return out


def _curvas(sec, u):
    out = {}
    for r in _tabela(sec, "BEND DATA"):
        nos = []
        for q in (1, 2, 3):
            ang, no = _f(r.get(f"ANGLE{q}"), None), _f(r.get(f"NODE{q}"), None)
            if no is None or no <= 0:
                continue
            nos.append((int(no), "M" if ang is not None and abs(ang - MEIO) < 1e-3 else (ang or 0.0)))
        k = _f(r.get("KFACTOR"), None)
        tf = _f(r.get("FIT_THICK"), None)
        out[int(r["BEND_PTR"])] = Curva(raio=_f(r["RADIUS"]) * u["L"], nos=nos, k_fator=k if k and k > 0 else None,
                                        t_conexao=tf * u["t"] if tf and tf > 0 else None,
                                        tipo=int(_f(r.get("TYPE"))), gomos=int(_f(r.get("NUM_MITER"))))
    return out


def ler(caminho) -> Modelo:
    sec = _secoes(caminho)
    u = _unidades(sec)
    mod = Modelo()
    for r in _tabela(sec, "INPUT FILE DETAILS"):
        mod.nome = r.get("JOBNAME", "")
    for r in _tabela(sec, "INPUT USER NODAL COORDINATES"):
        mod.coords[int(_f(r["NODE"]))] = np.array([_f(r[c]) for c in ("NODEX", "NODEY", "NODEZ")]) * u["L"]
    curvas = _curvas(sec, u)
    uniformes = _uniformes(sec, u)
    rigidos = {int(r["RIGID_PTR"]): _f(r["RIGID_WGT"]) * u["F"] for r in _tabela(sec, "RIGID DATA")}
    redutores = {int(_f(r["RED_PTR"])): {"od2": _f(r["DIAMETER2"]) * u["D"], "t2": _f(r["THICKNESS2"]) * u["t"],
                                         "alfa": _f(r["ALPHA"]) or None} for r in _tabela(sec, "REDUCER DATA")}
    for r in _tabela(sec, "ELEMENT DATA"):
        e = Elemento(de=int(_f(r["FROM_NODE"])), para=int(_f(r["TO_NODE"])),
                     d=np.array([_f(r[c]) for c in ("DX", "DY", "DZ")]) * u["L"],
                     od=_f(r["DIAMETER"]) * u["D"], t=_f(r["WALL_THICKNESS"]) * u["t"],
                     t_isol=_f(r["INSUL_THICK"]) * u["t"], corrosao=_f(r["CORR_ALL"]) * u["t"],
                     T=[_f(r[f"TEMP{q}"]) for q in range(1, 10)],
                     P=[_f(r[f"PRESSURE{q}"]) * u["P"] for q in range(1, 10)],
                     P_hidro=_f(r["HYDRO_PRESSURE"]) * u["P"], E=_f(r["ELAS_MOD"]) * u["E"],
                     E_quente=[_f(r[f"HOT_MOD{q}"]) * u["E"] for q in range(1, 10)], nu=_f(r["POIS_RATIO"], 0.3),
                     rho_tubo=_f(r["PIPE_DENS"]) * u["rho_t"], rho_isol=_f(r["INSUL_DENS"]) * u["rho_i"],
                     rho_fluido=_f(r["FLUID_DENS"]) * u["rho_f"], material=r.get("MATERIAL", ""),
                     material_no=int(_f(r.get("MATERIAL_NO"))), tol_fabricacao=_f(r.get("-MILL_TOL")),
                     nome=r.get("ELEMENT_NAME", ""), linha=r.get("LINE_NUMBER", ""))
        pb, pr = int(_f(r.get("BEND_PTR"))), int(_f(r.get("RIGID_PTR")))
        if pb:
            e.curva = curvas.get(pb)
        if pr:
            e.rigido = rigidos.get(pr, 0.0)
        pd = int(_f(r.get("REDUCER_PTR")))
        if redutores.get(pd, {}).get("od2", 0) > 0:
            e.redutor = dict(redutores[pd])
        e.sif_ptr, e.aloc_ptr = int(_f(r.get("SIF_PTR"))), int(_f(r.get("ALLOW_PTR")))
        pu = int(_f(r.get("UNIFLOAD_PTR")))
        if pu in uniformes:
            e.uniforme = list(uniformes[pu])
        elif mod.elementos:                              # sem ponteiro: herda do elemento anterior (como o CAESAR)
            e.uniforme = list(mod.elementos[-1].uniforme)
        mod.elementos.append(e)
    for r in _tabela(sec, "RESTRAINT DATA"):
        no = int(_f(r["NODE_NUM"]))
        if no <= 0:
            continue
        tid = int(_f(r["RES_TYPEID"]))
        if tid not in TIPO_RESTRICAO:
            raise ValueError(f"tipo de restrição {tid} no nó {no} não suportado")
        k = _f(r.get("STIFFNESS"), None)
        mod.restricoes.append(Restricao(no=no, tipo=TIPO_RESTRICAO[tid], rigidez=k * u["K"] if k and k > 0 else None,
                                        folga=max(_f(r.get("GAP")), 0.0) * u["L"],
                                        atrito=max(_f(r.get("FRIC_COEF")), 0.0),
                                        cnode=int(max(_f(r.get("CNODE")), 0)),
                                        cos=tuple(_f(r.get(c)) for c in ("XCOSINE", "YCOSINE", "ZCOSINE")),
                                        tag=r.get("RES_TAG", "")))
    for r in _tabela(sec, "SIF DATA"):
        no = int(_f(r.get("INT_NODE")))
        if no <= 0:
            continue
        si, so = _f(r.get("SIF_IN"), None), _f(r.get("SIF_OUT"), None)
        mod.intersecoes.append(Intersecao(no=no, tipo=int(_f(r.get("INT_TYPE"))), sif_in=si if si and si > 0 else None,
                                          sif_out=so if so and so > 0 else None,
                                          t_pad=max(_f(r.get("PAD_THK")), 0.0) * u["t"]))
    for r in _tabela(sec, "ALLOWABLE STRESS DATA"):
        p, c = int(_f(r["ALLOWBL_PTR"])), int(_f(r["CASE_NUM"]))
        sc, sh, f = _f(r.get("COLD_ALLOW"), None), _f(r.get("HOT_ALLOW"), None), _f(r.get("CYC_RED_FACTOR"), None)
        a = mod.admissiveis.setdefault(p, {})
        a[c] = Admissivel(Sc=sc * u["S"] if sc and sc > 0 else None,
                          Sh=[sh * u["S"] if sh and sh > 0 else None] * 9, f=f if f and f > 0 else None)
    # elemento sem ALLOW_PTR herda o anterior (no CAESAR o ponteiro só aparece onde muda)
    atual = 0
    for e in mod.elementos:
        atual = e.aloc_ptr or atual
        e.aloc_ptr = atual
    return mod


RE_CASO = re.compile(r"LOAD CASE = CASE (\d+) \(([\w-]+)\)\s*([^;]*)")


def casos_da_saida(caminho_saida) -> list:
    """casos de carga lidos dos cabeçalhos do <JOB>_OUTPUT.TXT (definição exatamente como o CAESAR rodou)"""
    vistos = {}
    for l in open(caminho_saida, encoding="latin1"):
        m = RE_CASO.search(l)
        if m and int(m[1]) not in vistos:
            vistos[int(m[1])] = Caso(int(m[1]), m[2], m[3].strip())
    return [vistos[k] for k in sorted(vistos)]
