"""Leitura do PCF (Piping Component File, formato ISOGEN/Alias) -> componentes.

Componente = dict(tipo, pontos {"p1", "p2", "centro", "ramal", "co"}, bores, skey, atributos{}, extras{}).
Coordenadas do PCF: X = Leste, Y = Norte, Z = Elevação (mm, ou polegadas se UNITS-CO-ORDS INCH).
"""
from __future__ import annotations

import re

import numpy as np

IGNORAR = {"ISOGEN-FILES", "UNITS-BORE", "UNITS-CO-ORDS", "UNITS-WEIGHT", "UNITS-BOLT-DIA", "UNITS-BOLT-LENGTH",
           "PIPELINE-REFERENCE", "MATERIALS", "MESSAGE-CIRCLE", "MESSAGE-SQUARE", "WELD", "BOLT",
           "END-CONNECTION-EQUIPMENT", "END-CONNECTION-PIPELINE", "END-CONNECTION-NULL", "ITEM-CODE"}
_NUM = re.compile(r"^-?\d+(\.\d*)?([eE][+-]?\d+)?$")


def _pontos(t):
    v = [float(x) for x in t if _NUM.match(x)]
    return v


def ler(caminho) -> dict:
    """{"cabecalho": {...}, "linha": nome, "componentes": [...]}"""
    L = open(caminho, encoding="latin1").read().splitlines()
    cab, comps, atual, linha = {}, [], None, ""
    fator = 1.0
    for s in L:
        if not s.strip():
            continue
        if not s[0].isspace():
            t = s.split(None, 1)
            chave, resto = t[0], (t[1].strip() if len(t) > 1 else "")
            if chave == "UNITS-CO-ORDS":
                fator = 25.4 if resto.upper().startswith("INCH") else 1.0
            if chave in IGNORAR or chave.startswith("UNITS") or chave == "MESSAGE-CIRCLE":
                cab[chave] = resto
                if chave == "PIPELINE-REFERENCE":
                    linha = resto
                atual = {"tipo": chave, "ignorar": True}
                continue
            atual = {"tipo": chave, "ends": [], "attr": {}, "linha": linha}
            comps.append(atual)
            continue
        if atual is None or atual.get("ignorar"):
            continue
        t = s.split()
        k = t[0]
        if k == "END-POINT":
            v = _pontos(t[1:])
            atual["ends"].append((np.array(v[:3]) * fator, v[3] if len(v) > 3 else None))
        elif k in ("CENTRE-POINT", "BRANCH1-POINT", "CO-ORDS"):
            v = _pontos(t[1:])
            nome = {"CENTRE-POINT": "centro", "BRANCH1-POINT": "ramal", "CO-ORDS": "co"}[k]
            atual[nome] = np.array(v[:3]) * fator
            if len(v) > 3:
                atual[nome + "_bore"] = v[3]
        elif k == "SKEY":
            atual["skey"] = t[1] if len(t) > 1 else ""
        elif k == "ANGLE":
            atual["angulo"] = float(t[1]) / 100.0
        elif k == "BEND-RADIUS":
            atual["raio"] = float(t[1]) * fator
        elif k == "SUPPORT-DIRECTION":
            atual["direcao"] = t[1].upper() if len(t) > 1 else ""
        elif k == "PIPELINE-REFERENCE":
            atual["linha"] = " ".join(t[1:])
        elif k in ("NAME", "SUPPORT-TAG", "ITEM-DESCRIPTION", "WEIGHT"):
            atual[k.lower()] = " ".join(t[1:])
        elif k.startswith("COMPONENT-ATTRIBUTE"):
            atual["attr"][int(k[len("COMPONENT-ATTRIBUTE"):])] = t[1:]
    return {"cabecalho": cab, "linha": linha, "componentes": comps}
