"""Dados de processo e de catálogo do PCF que o conversor do CAESAR não usa (PCF do SolidPlant/ISOGEN):

  - catálogo MATERIALS: DESCRIPTION do item ("TUBO S/C; API 5L Gr B PSL 1; SCH 80") -> parede pelo schedule (ASME
    B36.10M; 5S/10S/40S/80S da B36.19 = mesmas paredes até 12") e material do banco (nome do CAESAR; liga só pelo nº
    UNS, ex. A928 S32760 -> A790 S32760, com aviso);
  - cabeçalho da linha (propriedades da montagem da linha no SolidPlant, convenção do carimbo do isométrico):
        PIPELINE-TEMP = temperatura de PROJETO   TRACING-SPEC = temperatura de OPERAÇÃO
        NOMINAL-CLASS = pressão de PROJETO (kPag)  ATTRIBUTE5 = pressão de OPERAÇÃO (kPag)
        ATTRIBUTE2 = pressão de TESTE (kPag)       ATTRIBUTE3 = espessura do isolamento (mm)
    -> T1/P1 = operação, T2/P2 = projeto, HP = teste (como o Modelador do CAESAR). Só valores NUMÉRICOS contam (no
    padrão ISOGEN TRACING-SPEC/NOMINAL-CLASS são códigos de texto: "150#", "ET-01" -> ignorados); cada valor usado
    vira aviso, para o usuário conferir;
  - peso de rígido pelo WEIGHT do componente quando não há COMPONENT-ATTRIBUTE8;
  - avisos do que foi presumido (parede STD, aço carbono, sem T/P, tipo de suporte).
"""
from __future__ import annotations

import re

import numpy as np

from . import pcf_leitura, suportes, sw_suportes, tubos
from .caesar import cmat
from .modelo import Intersecao, Restricao

KPA = 1e-3                                          # kPa -> MPa (unidade interna)
OLETS = {"OLET", "WELDOLET", "SOCKOLET", "THREADOLET"}
TUBULARES = {"PIPE", "PIPE-FIXED", "ELBOW", "BEND", "TEE", "REDUCER-CONCENTRIC", "REDUCER-ECCENTRIC"} | OLETS
# ASME B36.19M acima de 12" (pol): 5S e 10S diferem do sch 5/10 da B36.10M; 40S = 0,375 e 80S = 0,500
B3619_GRANDES = {"5S": {"14": 0.156, "16": 0.165, "18": 0.165, "20": 0.188, "22": 0.188, "24": 0.218},
                 "10S": {"14": 0.188, "16": 0.188, "18": 0.188, "20": 0.218, "22": 0.218, "24": 0.250},
                 "40S": {n: 0.375 for n in ("14", "16", "18", "20", "22", "24")},
                 "80S": {n: 0.500 for n in ("14", "16", "18", "20", "22", "24")}}


def _nps_texto(nps: float) -> str | None:
    for n in tubos.B3610:
        partes = [float(x) for x in re.findall(r"\d+", n)]
        v = partes[0] if len(partes) == 1 else (partes[0] / partes[1] if "/" in n and len(partes) == 2
                                                  else partes[0] + partes[1] / partes[2])
        if abs(v - nps) < 1e-6:
            return n
    return None


def parede_por_descricao(desc: str, nps: float) -> tuple[float | None, str]:
    """(parede mm, schedule) pelo "SCH 80" / "SCH 40S" / "STD" / "XS" da descrição; (None, "") se não achar"""
    d = (desc or "").upper()
    m = re.search(r"SCH(?:EDULE)?\.?\s*(?:S-?)?(XXS|XS|STD|\d{1,3}S?)\b", d) or re.search(r"\b(XXS|XS|STD)\b", d)
    n = _nps_texto(nps)
    if not m or n is None:
        return None, ""
    sch = m.group(1)
    if sch.endswith("S") and sch[:-1].isdigit():    # B36.19 (inox): 40S/80S = STD/XS; 5S/10S = 5/10 até 12"
        if nps > 12 and sch in B3619_GRANDES:
            t = B3619_GRANDES[sch].get(n)
            return (t * tubos.POL if t else None), m.group(1)
        sch = {"40": "STD", "80": "XS"}.get(sch[:-1], sch[:-1])
    try:
        return tubos.parede_mm(n, sch), m.group(1)
    except KeyError:
        return None, m.group(1)


def _compacto(s: str) -> str:
    s = s.upper().replace("ASTM", "").replace("GRADE", "")
    s = re.sub(r"\bGR\b\.?", "", s)
    return re.sub(r"[^A-Z0-9]", "", s)


def _nomes():
    if cmat.disponivel():
        return [(r["nome"], r["numero"]) for r in cmat.registros()]
    from . import materiais
    return [(n, 0) for n in materiais.MATERIAIS]


def material_por_texto(*textos) -> tuple[str, int, str]:
    """(nome, nº, aviso) do material pelo texto do catálogo (descrição primeiro, depois o campo MATERIAL);
    ("", 0, "") se não reconhecer"""
    nomes = _nomes()
    for t in textos:
        if not t:
            continue
        c = _compacto(t)
        achados = [(n, k) for n, k in nomes if len(_compacto(n)) >= 4 and _compacto(n) in c]
        if achados:
            n, k = max(achados, key=lambda x: len(_compacto(x[0])))
            return n, k, ""
        uns = re.search(r"\b(S\d{5})\b", t.upper())
        if uns:
            mesmos = [(n, k) for n, k in nomes if n.upper().endswith(uns.group(1))]
            if mesmos:
                n, k = sorted(mesmos, key=lambda x: (not x[0].upper().startswith("A790"), x[0]))[0]
                esp = re.search(r"\b(A\d{3}|API\s?5L)\b", t.upper())
                return n, k, f"{esp.group(1) if esp else t.strip()} ({uns.group(1)}) não está no banco: usado {n}"
    return "", 0, ""


def _num(cab, chave):
    v = cab.get(chave)
    return pcf_leitura.numero(v.split()[0]) if v and v.split() else None


def dados_da_linha(cab: dict) -> tuple[dict, list]:
    """({T1, T2, P1, P2, HP, t_isol} em °C / MPa / mm, avisos) do cabeçalho da linha; só o que for numérico"""
    t_proj, t_oper = _num(cab, "PIPELINE-TEMP"), _num(cab, "TRACING-SPEC")
    p_proj, p_oper, p_test = _num(cab, "NOMINAL-CLASS"), _num(cab, "ATTRIBUTE5"), _num(cab, "ATTRIBUTE2")
    iso = _num(cab, "ATTRIBUTE3")
    d, av = {}, []
    if t_oper is not None or t_proj is not None:
        d["T1"] = t_oper if t_oper is not None else t_proj
        d["T2"] = t_proj or 0.0
        av.append(f"temperatura da linha: operação {t_oper if t_oper is not None else '—'} °C (TRACING-SPEC) → T1, "
                  f"projeto {t_proj if t_proj is not None else '—'} °C (PIPELINE-TEMP) → T2"
                  + ("; sem a de operação, T1 = a de projeto" if t_oper is None else ""))
    if p_oper is not None or p_proj is not None:
        d["P1"] = (p_oper if p_oper is not None else p_proj) * KPA
        d["P2"] = (p_proj or 0.0) * KPA
        av.append(f"pressão da linha: operação {p_oper if p_oper is not None else '—'} kPag (ATTRIBUTE5) → P1, "
                  f"projeto {p_proj if p_proj is not None else '—'} kPag (NOMINAL-CLASS) → P2"
                  + ("; sem a de operação, P1 = a de projeto" if p_oper is None else ""))
    if p_test:
        d["HP"] = p_test * KPA
        av.append(f"pressão de teste {p_test:g} kPag (ATTRIBUTE2) → pressão hidrostática")
    if iso:
        d["t_isol"] = iso
        av.append(f"isolamento {iso:g} mm (ATTRIBUTE3)")
    return d, av


def peso_kg(comp: dict, unid_peso: str) -> float:
    """peso do componente (kg) pelo WEIGHT (SolidPlant) — só quando não há COMPONENT-ATTRIBUTE8"""
    from .pcf import PARA_KG
    v = pcf_leitura.numero(comp.get("weight") or "")
    return (v or 0.0) * PARA_KG.get((unid_peso or "KGS").split()[0].upper(), 1.0)


class Contexto:
    """o que o PCF traz fora dos COMPONENT-ATTRIBUTE: catálogo MATERIALS e cabeçalho da linha"""

    def __init__(self, d: dict, unid_bore: float):
        self.cat = d.get("materiais") or {}
        self.linha, self._av_linha = dados_da_linha(d.get("cabecalho") or {})
        self.presumido = {"parede": 0, "material": 0}
        self._av_mat = []
        self.t_pipe, self.mat_pipe = {}, None          # padrão da linha: o do TUBO (curvas/flanges herdam)
        for c in d.get("componentes", []):
            if c["tipo"] != "PIPE" or not c.get("ends"):
                continue
            n = round((c["ends"][0][1] or 0.0) * unid_bore / 25.4, 3)
            t, nome, k = self._do_catalogo(c, n)
            if t and n not in self.t_pipe:
                self.t_pipe[n] = t
            if nome and self.mat_pipe is None:
                self.mat_pipe = (nome, k)

    def _do_catalogo(self, c, nps):
        it = self.cat.get(c.get("item-code") or "", {})
        desc = it.get("DESCRIPTION", "")
        t, _ = parede_por_descricao(desc, nps) if desc else (None, "")
        nome, k, av = material_por_texto(desc, it.get("MATERIAL", ""))
        if av and av not in self._av_mat:
            self._av_mat.append(av)
        return t, nome, k

    def completar(self, pr, c, attr, nps):
        t, nome, k = self._do_catalogo(c, nps)
        if c["tipo"] not in TUBULARES:                 # flange/válvula/junta: material do tubo da linha
            nome, k = "", 0
        if not attr.get(4):
            t = t or self.t_pipe.get(round(nps, 3))
            if t:
                pr["t"] = t
            else:
                self.presumido["parede"] += 1
        if not attr.get(3):
            if not nome and self.mat_pipe:
                nome, k = self.mat_pipe
            if nome:
                pr["material"], pr["material_no"] = nome, k
            else:
                self.presumido["material"] += 1
        L = self.linha
        if not attr.get(2) and "T1" in L:
            pr["T1"], pr["T2"] = L["T1"], L["T2"]
        if not attr.get(1) and "P1" in L:
            pr["P1"], pr["P2"] = L["P1"], L["P2"]
        if not attr.get(10) and "HP" in L:
            pr["P_hidro"] = L["HP"]
        if not attr.get(5) and "t_isol" in L:
            pr["t_isol"] = L["t_isol"]

    def avisos(self, mod, sup_em) -> list:
        av = list(self._av_linha) + self._av_mat
        sem_peso = sum(1 for e in mod.elementos if e.rigido is not None and e.rigido <= 0)
        if sem_peso:
            av.append(f"{sem_peso} rígido(s) sem peso no PCF (WEIGHT 0 ou ausente): confira o peso de flanges/válvulas")
        if self.presumido["parede"]:
            av.append(f"{self.presumido['parede']} elemento(s) sem espessura/schedule no PCF: parede STD presumida — "
                      "confira a parede")
        if self.presumido["material"]:
            av.append(f"{self.presumido['material']} elemento(s) sem material no PCF: aço carbono presumido — "
                      "confira o material")
        if mod.elementos and not any(e.T[0] for e in mod.elementos):
            av.append("o PCF não traz temperatura: preencha T1 antes de analisar a expansão térmica")
        if mod.elementos and not any(e.P[0] for e in mod.elementos):
            av.append("o PCF não traz pressão: preencha P1 antes de analisar")
        for lst in sup_em.values():
            for c in lst:
                if c.get("tipos"):
                    av.append(sw_suportes.aviso(c))
                    continue
                tipo = tipo_suporte(c)
                if tipo != "ANC":
                    av.append(f"suporte {c.get('tag') or c.get('support-tag') or c.get('item-code') or ''} "
                              f"({c.get('skey', '')} {c.get('direcao', '')}) → {tipo}: confira o tipo do apoio")
        return av


def restricoes_e_tes(mod, P, inc, ars, tes, sup_em, no_de):
    for i, lst in sup_em.items():
        if i not in no_de:
            continue
        for c in lst:
            tag = c.get("support-tag") or c.get("tag") or ""
            if c.get("tipos"):                                   # suporte lido do SOLIDWORKS (sw_suportes)
                rel = np.asarray(c.get("malha", np.zeros((0, 3, 3))), float) - P.p[i]
                mod.suportes.append(suportes.importado(tag, c.get("modelo", ""), rel[..., [0, 2, 1]] * [1, 1, -1]))
                for tipo, cos in sw_suportes.restricoes(c, _vertical(P, ars, inc.get(i, []))):
                    mod.restricoes.append(Restricao(no=no_de[i], tipo=tipo, cos=cos, tag=tag,
                                                    mola="projetar" if tipo == "MOLA" else ""))
                continue
            tipo = tipo_suporte(c)
            cos = {"ANC": (0.0, 0.0, 0.0), "+Y": (0.0, 1.0, 0.0), "X": (1.0, 0.0, 0.0), "Z": (0.0, 0.0, 1.0)}[tipo]
            mod.restricoes.append(Restricao(no=no_de[i], tipo=tipo, cos=cos, tag=tag))
    for i, lst in inc.items():
        if len(lst) >= 3 and i in no_de:
            c = tes.get(i)
            sk = (c or {}).get("skey", "").upper()
            if c is not None and c["tipo"] in OLETS:
                tipo = 5                                                # weldolet (B31.3: h = 3,3 T/r2)
            else:
                tipo = (1 if sk == "TERF" else 3) if c is not None else 2     # TEBW, TESW, TE** (1001-P) = 3
            mod.intersecoes.append(Intersecao(no=no_de[i], tipo=tipo))


def _vertical(P, ars, ks) -> bool:
    """o tubo no ponto é vertical (PCF: Z = elevação)?"""
    for k in ks:
        v = P.p[ars[k]["b"]] - P.p[ars[k]["a"]]
        n = float(np.linalg.norm(v))
        if n > 0:
            return abs(v[2]) / n > 0.99
    return False


def tipo_suporte(c) -> str:
    """ANCH / NAME ASSY_SH_CL = ANC; SKID e direção UP/DOWN = +Y (teste1: SKID NORTH/SOUTH também +Y);
    guia EAST/WEST = X, NORTH/SOUTH = Z (1001-P: GenericGuide WEST -> X)"""
    sk, nome, dr = c.get("skey", "").upper(), (c.get("name") or "").upper(), c.get("direcao", "")
    if sk.startswith("ANC") or "SH_CL" in nome:
        return "ANC"
    if sk == "SKID" or dr in ("UP", "DOWN", ""):
        return "+Y"
    return "X" if dr in ("EAST", "WEST") else ("Z" if dr in ("NORTH", "SOUTH") else "+Y")


def sem_repetidos(comps: list) -> tuple[list, list]:
    """componente repetido (mesmo tipo e mesmos pontos — o SolidPlant às vezes grava a curva duas vezes, uma com
    STATUS DOTTED-DIMENSIONED) criaria uma derivação falsa: fica só o primeiro"""
    vistos, out, av = set(), [], []
    for c in comps:
        pts = [p for p, _ in c.get("ends", [])] + [c[k] for k in ("centro", "ramal", "co") if k in c]
        ch = (c["tipo"], tuple(sorted(tuple(round(float(x), 1) for x in p) for p in pts)))
        if pts and c["tipo"] != "SUPPORT" and ch in vistos:
            av.append(f"componente {c['tipo']} repetido no PCF (mesmos pontos) — ignorado")
            continue
        vistos.add(ch)
        out.append(c)
    return out, av
