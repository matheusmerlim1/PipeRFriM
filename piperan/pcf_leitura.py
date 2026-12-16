"""Leitura do PCF (Piping Component File, formato ISOGEN/Alias) -> componentes.

Componente = dict(tipo, pontos {"p1", "p2", "centro", "ramal", "co"}, bores, skey, atributos{}, extras{}).
Coordenadas do PCF: X = Leste, Y = Norte, Z = Elevação (mm, ou polegadas se UNITS-CO-ORDS INCH).
Cabeçalho: toda linha sem recuo COM valor ("PIPELINE-TEMP 61", "ATTRIBUTE5 420") vai para "cabecalho"; componentes
são as palavras sozinhas ("PIPE"). Seção MATERIALS (catálogo do SolidPlant/ISOGEN): "ITEM-CODE x" + DESCRIPTION,
MATERIAL, WEIGHT, RATING recuados → "materiais"[x]. Números com vírgula decimal ("9121,35" — Windows em português) e
bores em fração ("1+1/2", "3/4") são aceitos.
"""
from __future__ import annotations

import re

import numpy as np

IGNORAR = {"ISOGEN-FILES", "UNITS-BORE", "UNITS-CO-ORDS", "UNITS-WEIGHT", "UNITS-BOLT-DIA", "UNITS-BOLT-LENGTH",
           "PIPELINE-REFERENCE", "MATERIALS", "MESSAGE-CIRCLE", "MESSAGE-SQUARE", "WELD", "BOLT",
           "END-CONNECTION-EQUIPMENT", "END-CONNECTION-PIPELINE", "END-CONNECTION-NULL", "ITEM-CODE"}
_NUM = re.compile(r"^-?\d+([.,]\d*)?([eE][+-]?\d+)?$")
_FRACAO = re.compile(r"^(\d+)?[+ -]?(\d+)/(\d+)$")          # 1+1/2, 1-1/2, 3/4


def numero(x):
    """float de "9121,35", "1.5", "1+1/2" ou "3/4"; None se não for número"""
    x = x.strip()
    if _NUM.match(x):
        return float(x.replace(",", "."))
    m = _FRACAO.match(x)
    if m:
        return float(m.group(1) or 0) + int(m.group(2)) / int(m.group(3))
    return None


def _pontos(t):
    return [v for v in (numero(x) for x in t) if v is not None]


def ler(caminho) -> dict:
    """{"cabecalho": {...}, "linha": nome, "componentes": [...]}"""
    from pathlib import Path
    L = Path(caminho).read_text(encoding="latin1").splitlines()
    cab, comps, atual, linha, mats, em_mats = {}, [], None, "", {}, False
    fator = 1.0
    for s in L:
        if not s.strip():
            continue
        if not s[0].isspace():
            t = s.split(None, 1)
            chave, resto = t[0], (t[1].strip() if len(t) > 1 else "")
            if chave == "UNITS-CO-ORDS":
                fator = 25.4 if resto.upper().startswith("INCH") else 1.0
            em_mats = em_mats or chave == "MATERIALS"
            if em_mats and chave == "ITEM-CODE":                    # catálogo: ITEM-CODE x + linhas recuadas
                atual = {"tipo": chave, "ignorar": True, "catalogo": mats.setdefault(resto, {})}
                continue
            if resto and chave not in IGNORAR:                      # cabeçalho ("PIPELINE-TEMP 61", "ATTRIBUTE5 420")
                cab[chave] = resto
                atual = {"tipo": chave, "ignorar": True}
                continue
            if chave in IGNORAR or chave.startswith("UNITS") or chave == "MESSAGE-CIRCLE":
                cab[chave] = resto
                if chave == "PIPELINE-REFERENCE":
                    linha = resto
                atual = {"tipo": chave, "ignorar": True}
                continue
            atual = {"tipo": chave, "ends": [], "attr": {}, "linha": linha}
            comps.append(atual)
            continue
        if atual is not None and "catalogo" in atual:
            t = s.split(None, 1)
            atual["catalogo"][t[0].upper()] = t[1].strip() if len(t) > 1 else ""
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
            atual["angulo"] = numero(t[1]) / 100.0
        elif k == "BEND-RADIUS":
            atual["raio"] = numero(t[1]) * fator
        elif k == "SUPPORT-DIRECTION":
            atual["direcao"] = t[1].upper() if len(t) > 1 else ""
        elif k == "PIPELINE-REFERENCE":
            atual["linha"] = " ".join(t[1:])
        elif k in ("NAME", "SUPPORT-TAG", "ITEM-DESCRIPTION", "WEIGHT", "ITEM-CODE", "TAG"):
            atual[k.lower()] = " ".join(t[1:])
        elif k.startswith("COMPONENT-ATTRIBUTE"):
            atual["attr"][int(k[len("COMPONENT-ATTRIBUTE"):])] = t[1:]
    return {"cabecalho": cab, "linha": linha, "componentes": comps, "materiais": mats}
