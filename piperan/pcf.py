"""PCF -> Modelo, com as regras do conversor do CAESAR II (PCFInterface), sem o CAESAR.

Regras (vistas nos pares PCF → modelo convertidos pelo PCFInterface: teste1/TESTECEASER1, 1001-P, caso_a):
  - eixos: X = Leste, Y = Elevação, Z = −Norte;
  - nós de 10 em 10; o elemento vai de ponto notável a ponto notável — pontas, ramificações (3+ ligações), suportes,
    troca de tipo (tubo × rígido × redução), troca de diâmetro/propriedades e curvas;
  - tubos seguidos sem ponto notável no meio viram UM elemento; rígidos seguidos (flange + válvula + flange) também,
    com a soma dos pesos (COMPONENT-ATTRIBUTE8);
  - curva (ELBOW/BEND): o elemento termina no VÉRTICE (CENTRE-POINT); nós da curva TO−1 = 'M' e TO−2 = ângulo 0;
    raio = 1,5 × NPS quando o do PCF está a < 1 mm disso (o CAESAR arredonda 76,0 → 76,2); curva < 5° = reta;
  - tê: nó no centro, SIF tipo 3 (tê forjado B16.9) para TEBW/TESW; 3 tubos no mesmo ponto sem TEE = tipo 2;
  - suporte: ANCH (ou NAME ASSY_SH_CL) = ANC; demais = +Y (o tipo exato vem depois, dos parâmetros: ajuste.py);
  - atributos (mapa padrão do CAESAR): 1 P1, 2 T1, 3 material, 4 parede, 5 isolamento, 6 dens. isolamento,
    7 corrosão, 8 peso, 9 dens. fluido, 10 P hidrostática; sem parede = schedule STD; sem material = aço carbono (1).
  Diferença proposital: canto sem ELBOW (2 tubos em ângulo) fica com nó no canto (o PCFInterface liga em diagonal).
  A ordem de numeração nos tês pode diferir da do CAESAR (a geometria e os resultados não mudam).
"""
from __future__ import annotations

import math
import re
from collections import deque
from functools import lru_cache

import numpy as np

from . import pcf_dados, pcf_leitura
from .pcf_dados import restricoes_e_tes as _restricoes_e_tes, tipo_suporte  # noqa: F401
from .caesar import cmat
from .modelo import G, Admissivel, Curva, Elemento, Modelo

TOL = 0.5            # mm: pontos iguais
ANG_MIN = 5.0        # graus: curva menor é reta
COS_RETO = math.cos(math.radians(ANG_MIN))   # desvio menor que isso entre tubos = reto (ruído da leitura do iso)
# NPS (pol) -> (Ø externo pol, parede STD pol) — ASME B36.10M
TUBOS = {0.5: (0.840, 0.109), 0.75: (1.050, 0.113), 1: (1.315, 0.133), 1.25: (1.660, 0.140), 1.5: (1.900, 0.145),
         2: (2.375, 0.154), 2.5: (2.875, 0.203), 3: (3.5, 0.216), 3.5: (4.0, 0.226), 4: (4.5, 0.237), 5: (5.563, 0.258),
         6: (6.625, 0.280), 8: (8.625, 0.322), 10: (10.75, 0.365), 12: (12.75, 0.375)}
RIGIDOS = {"GASKET", "FLANGE", "FLANGE-BLIND", "VALVE", "VALVE-ANGLE", "VALVE-3WAY", "VALVE-MULTIWAY", "INSTRUMENT", "FILTER",
           "TRAP", "PIPE-BLOCK-FIXED", "PIPE-BLOCK-VARIABLE", "COUPLING", "UNION", "CAP", "STRAINER"}
RETOS = {"PIPE", "PIPE-FIXED", "OLET", "WELDOLET", "SOCKOLET", "THREADOLET"}
PARA_MM = {"MM": 1.0, "IN": 25.4, "INCH": 25.4, "M": 1000.0}
PARA_MPA = {"KPA": 1e-3, "MPA": 1.0, "BAR": 0.1, "PSI": 6.894757e-3, "PA": 1e-6, "KG/CM2": 0.0980665}
PARA_KGMM3 = {"KG/M^3": 1e-9, "KG/M3": 1e-9, "KG/CM^3": 1e-3, "KG/CM3": 1e-3, "LBM/IN^3": 0.45359237 / 16387.064,
              "LB/IN^3": 0.45359237 / 16387.064, "G/CM^3": 1e-6}
PARA_KG = {"KG": 1.0, "KGS": 1.0, "LBM": 0.45359237, "LB": 0.45359237, "LBS": 0.45359237}


def nps(bore_mm):
    n = bore_mm / 25.4
    return min(TUBOS, key=lambda k: abs(k - n)) if n <= 12.5 else n


def od_parede(bore_mm):
    k = nps(bore_mm)
    if k in TUBOS and abs(k - bore_mm / 25.4) < 0.1:
        return TUBOS[k][0] * 25.4, TUBOS[k][1] * 25.4
    return bore_mm, 0.375 * 25.4


def _valor(attr, n, mapa, padrao=None):
    v = attr.get(n)
    if not v:
        return padrao
    x = pcf_leitura.numero(v[0])
    if x is None:
        return padrao
    u = (v[1].upper() if len(v) > 1 else "")
    return x * mapa.get(u, 1.0) if mapa else x


def _temperatura(attr):
    v = attr.get(2)
    if not v:
        return 0.0
    x = pcf_leitura.numero(v[0].rstrip("."))
    if x is None:
        return 0.0
    return (x - 32) * 5 / 9 if len(v) > 1 and v[1].upper().startswith("F") else x


@lru_cache(maxsize=None)
def _material_nome(v):
    return _material({3: v.split()})


def _material(attr):
    v = attr.get(3)
    if not v:
        return "", 1
    if not cmat.disponivel():
        return " ".join(v), 1
    chave = re.sub(r"[^A-Z0-9]", "", " ".join(v).upper().replace("ASTM", ""))
    for r in cmat.registros():
        if re.sub(r"[^A-Z0-9]", "", r["nome"].upper()) == chave:
            return r["nome"], r["numero"]
    return " ".join(v), 1


class _Pontos:
    def __init__(self):
        self.p = []

    def id(self, x):
        for i, q in enumerate(self.p):
            if np.linalg.norm(q - x) < TOL:
                return i
        self.p.append(np.asarray(x, float))
        return len(self.p) - 1


def _arestas(comps, P, unid_bore):
    """componentes -> arestas {a, b, tipo (tubo|rigido|reducao|curva), vertice, bore(a), bore(b), comp}"""
    ars, tes, sups, avisos = [], {}, [], []
    for c in comps:
        t = c["tipo"]
        e = c["ends"]
        bo = lambda k: (e[k][1] or 0.0) * unid_bore
        if t == "SUPPORT" and "co" in c:
            sups.append((P.id(c["co"]), c))
        elif t in ("ELBOW", "BEND") and len(e) == 2:
            ang = c.get("angulo")
            if ang is None:
                u1, u2 = c["centro"] - e[0][0], e[1][0] - c["centro"]
                ang = math.degrees(math.acos(np.clip(u1 @ u2 / np.linalg.norm(u1) / np.linalg.norm(u2), -1, 1)))
            if ang < ANG_MIN:
                # (o PCFInterface junta a curva pequena ao elemento vizinho — até a um rígido de flange: caso_a)
                avisos.append(f"curva de {ang:.1f}° (< {ANG_MIN:.0f}°) tratada como trecho reto")
                ars.append(dict(a=P.id(e[0][0]), b=P.id(e[1][0]), tipo="neutro", ba=bo(0), bb=bo(1), comp=c))
            else:
                R = c.get("raio")
                if not R:                              # sem BEND-RADIUS: da geometria (1001-P: 383,3 mm)
                    R = float(np.linalg.norm(c["centro"] - e[0][0])) / math.tan(math.radians(ang) / 2)
                    c["raio_geo"] = True
                ars.append(dict(a=P.id(e[0][0]), b=P.id(e[1][0]), tipo="curva", ba=bo(0), bb=bo(1), comp=c,
                                vertice=c["centro"], raio=R))
        elif t == "TEE" and len(e) == 2 and "centro" in c:
            m = P.id(c["centro"])
            tes[m] = c
            ars.append(dict(a=P.id(e[0][0]), b=m, tipo="tubo", ba=bo(0), bb=bo(0), comp=c))
            ars.append(dict(a=m, b=P.id(e[1][0]), tipo="tubo", ba=bo(1), bb=bo(1), comp=c))
            if "ramal" in c:
                # o PCFInterface dá ao elemento do ramal o Ø da CORRIDA até o próximo ponto notável (caso_a, tê 2×1")
                ars.append(dict(a=m, b=P.id(c["ramal"]), tipo="tubo", ba=bo(0), bb=bo(0), comp=c))
        elif t in RETOS and t != "PIPE" and len(e) < 2 and "centro" in c and "ramal" in c:
            m = P.id(c["centro"])                      # OLET (SolidPlant): só centro (no eixo da corrida) e ramal
            tes[m] = c
            b = (c.get("ramal_bore") or 0.0) * unid_bore
            ars.append(dict(a=m, b=P.id(c["ramal"]), tipo="tubo", ba=b, bb=b, comp=c))
        elif len(e) == 2 and t not in RIGIDOS and P.id(e[0][0]) == P.id(e[1][0]):
            # tubo de comprimento nulo (SolidPlant: toco de 0,1 mm entre curvas encostadas) faria DE = PARA
            avisos.append(f"{t} de comprimento nulo ({np.linalg.norm(e[1][0] - e[0][0]):.1f} mm) ignorado")
        elif len(e) == 2:
            tipo = "rigido" if t in RIGIDOS else ("reducao" if t.startswith("REDUCER") else "tubo")
            if t not in RIGIDOS and t not in RETOS and not t.startswith("REDUCER"):
                avisos.append(f"componente {t} tratado como tubo")
            ars.append(dict(a=P.id(e[0][0]), b=P.id(e[1][0]), tipo=tipo, ba=bo(0), bb=bo(1), comp=c))
    return ars, tes, sups, avisos


def _dividir_nos_suportes(ars, sups, P):
    """suporte no MEIO de um tubo (1001-P: CO-ORDS fora das pontas) -> divide o tubo no ponto"""
    for i, c0 in sups:                     # (o OLET é ponta do próprio ramal, mas fica no MEIO da corrida)
        if any(i in (a["a"], a["b"]) for a in ars if a["comp"] is not c0):
            continue
        q = P.p[i]
        for k, a in enumerate(ars):
            if a["tipo"] not in ("tubo", "neutro"):
                continue
            A, B = P.p[a["a"]], P.p[a["b"]]
            v = B - A
            w = float((q - A) @ v / (v @ v or 1))
            if 0 < w < 1 and np.linalg.norm(A + w * v - q) < 1.0:
                ars[k] = dict(a, b=i, bb=a["ba"] + w * (a["bb"] - a["ba"]))
                ars.append(dict(a, a=i, ba=ars[k]["bb"]))
                break


def _chave(ar):
    """o que obriga a separar elementos: parede, isolamento, corrosão, T, P, fluido (material e linha não)"""
    a = ar["comp"]["attr"]
    return tuple(tuple(a.get(n) or ()) for n in (1, 2, 4, 5, 7, 9, 10))


def _props(ar, bore, ctx=None):
    """propriedades do elemento a partir do componente da 1ª aresta; ctx (pcf_dados.Contexto) completa o que o
    componente não traz (parede/material do catálogo, T/P do cabeçalho da linha) e anota o que foi presumido"""
    c, attr = ar["comp"], ar["comp"]["attr"]
    od, t_std = od_parede(bore)
    nome, num = _material_nome(" ".join(attr.get(3) or []))
    pr = dict(od=od, t=_valor(attr, 4, PARA_MM) or t_std, t_isol=_valor(attr, 5, PARA_MM, 0.0),
              rho_isol=_valor(attr, 6, PARA_KGMM3, 0.0), corrosao=_valor(attr, 7, PARA_MM, 0.0),
              rho_fluido=_valor(attr, 9, PARA_KGMM3, 0.0), P1=_valor(attr, 1, PARA_MPA, 0.0), P2=0.0, T2=0.0,
              P_hidro=_valor(attr, 10, PARA_MPA, 0.0), T1=_temperatura(attr), material=nome, material_no=num,
              linha=c.get("linha", ""))
    if ctx is not None:
        ctx.completar(pr, c, attr, nps(bore) if bore else 0.0)
    return pr


def converter(caminho_pcf) -> tuple[Modelo, list]:
    """-> (Modelo, avisos)"""
    return converter_dados(pcf_leitura.ler(caminho_pcf))


def converter_dados(d: dict) -> tuple[Modelo, list]:
    """dict de pcf_leitura.ler (ou de solidworks.ler_pecas) -> (Modelo, avisos)"""
    ub = PARA_MM.get(d["cabecalho"].get("UNITS-BORE", "MM").split()[0].upper() if d["cabecalho"].get("UNITS-BORE")
                     else "MM", 1.0)
    P = _Pontos()
    d["componentes"], rep = pcf_dados.sem_repetidos(d["componentes"])
    ars, tes, sups, avisos = _arestas(d["componentes"], P, ub)
    avisos = rep + avisos
    ctx = pcf_dados.Contexto(d, ub)
    _dividir_nos_suportes(ars, sups + [(i, c) for i, c in tes.items() if c["tipo"] in RETOS], P)
    inc = {}
    for k, a in enumerate(ars):
        inc.setdefault(a["a"], []).append(k)
        inc.setdefault(a["b"], []).append(k)
    sup_em = {}
    for i, c in sups:
        sup_em.setdefault(i, []).append(c)
        if i not in inc:
            avisos.append(f"suporte em ponto fora da tubulação ({np.round(P.p[i], 1).tolist()}) — ignorado")

    def notavel(i, k_ant=None, k_prox=None):
        if len(inc.get(i, [])) != 2 or i in sup_em or i in tes:
            return True
        if k_ant is None or k_prox is None:
            return False
        a, b = ars[k_ant], ars[k_prox]
        grupo = lambda x: "tubo" if x == "curva" else x          # tubo + curva seguinte = um elemento
        if a["tipo"] == "curva" or "reducao" in (a["tipo"], b["tipo"]):
            return True
        if "neutro" not in (a["tipo"], b["tipo"]) and grupo(a["tipo"]) != grupo(b["tipo"]):
            return True
        if {a["tipo"], b["tipo"]} - {"rigido", "neutro"} and _chave(a) != _chave(b):
            return True                         # (rígidos seguidos se juntam mesmo com atributos diferentes)
        if b["tipo"] == "curva":
            return False
        d1 = P.p[i] - P.p[a["a"] if a["b"] == i else a["b"]]
        d2 = P.p[b["b"] if b["a"] == i else b["a"]] - P.p[i]
        return float(d1 @ d2) / (np.linalg.norm(d1) * np.linalg.norm(d2) or 1) < COS_RETO   # canto sem curva

    mod = Modelo(nome=d["linha"])
    no_de, nominal = {}, {}            # ponto -> nó; nó -> posição "nominal" (vértice nas curvas)
    usadas = set()
    cont = [0]

    def novo_no():
        cont[0] += 10
        return cont[0]

    def caesar(p):
        return np.array([p[0], p[2], -p[1]])

    def andar(i0, k0):
        """percorre a partir do ponto i0 (já com nó) pela aresta k0 até o fim da cadeia; devolve pendências"""
        pend = []
        i, k = i0, k0
        while k is not None:
            de = no_de[i]
            ini = nominal[de]
            peso, arestas, j = 0.0, [], i
            while True:
                usadas.add(k)
                ar = ars[k]
                j_prox = ar["b"] if ar["a"] == j else ar["a"]
                arestas.append((ar, ar["ba"] if ar["a"] == j else ar["bb"]))
                if ar["tipo"] == "rigido":
                    peso += (_valor(ar["comp"]["attr"], 8, PARA_KG, 0.0) if 8 in ar["comp"]["attr"]
                             else pcf_dados.peso_kg(ar["comp"], d["cabecalho"].get("UNITS-WEIGHT")))
                j = j_prox
                livres = [q for q in inc[j] if q not in usadas]
                if ar["tipo"] == "curva" or notavel(j, k, livres[0] if len(livres) == 1 else None):
                    break
                k = livres[0]
            ar0, bore0 = arestas[0]
            ult = arestas[-1][0]
            curva = ult if ult["tipo"] == "curva" else None
            if j in no_de and curva is None:
                para = no_de[j]
            else:
                para = novo_no()
                no_de.setdefault(j, para)
            fim_nom = caesar(curva["vertice"]) if curva else caesar(P.p[j])
            nominal.setdefault(para, fim_nom)
            pr = _props(ar0, bore0, ctx)
            e = Elemento(de=de, para=para, d=fim_nom - ini, od=pr["od"], t=pr["t"], t_isol=pr["t_isol"],
                         corrosao=pr["corrosao"], T=[pr["T1"], pr["T2"]] + [0.0] * 7,
                         P=[pr["P1"], pr["P2"]] + [0.0] * 7,
                         P_hidro=pr["P_hidro"], rho_isol=pr["rho_isol"], rho_fluido=pr["rho_fluido"],
                         material=pr["material"], material_no=pr["material_no"], linha=pr["linha"])
            if curva:
                R = curva.get("raio") or 1.5 * nps(bore0) * 25.4
                if abs(R - 1.5 * nps(bore0) * 25.4) < 1.0 and not curva["comp"].get("raio_geo"):
                    R = 1.5 * nps(bore0) * 25.4
                e.curva = Curva(raio=R, nos=[(para - 1, "M"), (para - 2, 0.0)])
            tipos = {a["tipo"] for a, _ in arestas}
            if "rigido" in tipos and tipos <= {"rigido", "neutro"}:
                e.rigido = peso * G
            if tipos == {"reducao"}:                  # REDUCER: Ø/parede do TO pelo bore da outra ponta (como o
                bore1 = ult["bb"] if ult["b"] == j else ult["ba"]       # PCFInterface: teste1, 6"→10")
                od2, t2 = od_parede(bore1)
                if abs(od2 - e.od) > 0.1:
                    e.redutor = {"od2": od2, "t2": t2, "alfa": None}
            mod.elementos.append(e)
            livres = [q for q in inc[j] if q not in usadas]
            if not livres:
                break
            # segue pela ligação mais alinhada; as outras ficam pendentes
            dir_ = P.p[j] - P.p[ult["a"] if ult["b"] == j else ult["b"]] if not curva else P.p[j] - curva["vertice"]
            def alinh(q):
                o = ars[q]["b"] if ars[q]["a"] == j else ars[q]["a"]
                v = P.p[o] - P.p[j]
                return -float(dir_ @ v) / (np.linalg.norm(dir_) * np.linalg.norm(v) or 1)
            livres.sort(key=alinh)
            pend += [(j, q) for q in livres[1:]]
            i, k = j, livres[0]
        return pend

    restantes = deque()
    while len(usadas) < len(ars):
        k0 = next(k for k in range(len(ars)) if k not in usadas)
        pontas = [ars[k0]["a"], ars[k0]["b"]]
        # começa numa ponta livre do grupo (a do 1º componente, se for ponta)
        i0 = next((p for p in pontas if len(inc[p]) == 1), None)
        if i0 is None:
            i0 = next((p for p in range(len(P.p)) if len(inc.get(p, [])) == 1
                       and any(q not in usadas for q in inc[p])), pontas[0])
        k0 = next(q for q in inc[i0] if q not in usadas)
        if i0 not in no_de:
            no = novo_no()
            no_de[i0] = no
            nominal[no] = caesar(P.p[i0])
            mod.coords[no] = nominal[no]
        restantes.extend(andar(i0, k0))
        while restantes:
            j, q = restantes.popleft()
            if q not in usadas:
                restantes.extend(andar(j, q))
    _restricoes_e_tes(mod, P, inc, ars, tes, sup_em, no_de)
    for e in mod.elementos:
        material_do_banco(e)
        e.aloc_ptr = 1
    mod.admissiveis[1] = {c: Admissivel() for c in range(1, 10)}
    return mod, avisos + ctx.avisos(mod, sup_em)


ACO_CARBONO = {"E": 29.4e6 * 6.894757e-3, "nu": 0.292, "rho": 0.283 * 0.45359237 / 16387.064}   # MPa, —, kg/mm³


def _conhecido(nome):
    from . import materiais
    try:
        materiais.dados(nome)
        return True
    except KeyError:
        return False


def material_do_banco(e):
    """E (frio e por temperatura), ν e densidade do tubo pelo nº do material, do banco do CAESAR (registro B31.3);
    sem o banco (ou material fora dele): aço carbono A106 B com os valores do registro B31.3 do CAESAR"""
    r = None
    if e.material_no and cmat.disponivel():
        try:
            r = cmat.material(numero=e.material_no, codigo=cmat.CODIGO_B313)
        except KeyError:
            r = None
    if r is None:
        if not e.E:
            e.material = e.material if e.material and _conhecido(e.material) else "A106 B"
            e.E = ACO_CARBONO["E"]
            e.E_quente = [e.E] * 9
            e.nu = ACO_CARBONO["nu"]
            e.rho_tubo = e.rho_tubo or ACO_CARBONO["rho"]
        return
    e.material = e.material or r["nome"]
    e.E = cmat.modulo(None, numero=e.material_no)
    e.E_quente = [cmat.modulo(T, numero=e.material_no) if T else e.E for T in e.T]
    e.nu = r["nu"]
    e.rho_tubo = r["densidade"] * 0.45359237 / 16387.064
