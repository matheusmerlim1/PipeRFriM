"""Suportes do SolidPlant na montagem da linha (.SLDASM) → restrições.

Cada suporte é uma peça <projeto>\\Pipe Support\\PIP-SUP-nnn.SLDPRT inserida na montagem da linha — em geral
SUPRIMIDA (o SolidPlant suprime; o suporte não vai ao banco), e componente suprimido não entrega a peça: só a
posição (Transform2). As propriedades vêm abrindo a própria peça (só leitura): Type SUPPORT, ITEM_CODE PIP-SUP-nnn,
OriginalFile = o modelo do catálogo do SolidPlant ("Pipe Guide D", "PIPE SHOE A", "Pipe Spring Hanger A"…).
A origem da peça fica no eixo do tubo (conferido 16/dez numa linha real: guia sobre tubo de 1 1/2").

Modelo do catálogo → restrições (o tipo exato do apoio é decisão de projeto: sempre com aviso para conferir).
"""
from __future__ import annotations

import re

import numpy as np

# (padrão do OriginalFile, restrições) — primeiro que casar
MODELOS = [
    (r"spring", ["MOLA"]),                                  # Pipe Spring Hanger A / Clamp
    (r"guide", ["+Y", "GUI"]),                              # Pipe Guide A..D: apoio + guia lateral
    (r"clamp|u-?bolt", ["+Y", "GUI"]),                      # braçadeira / U-bolt: apoio + lateral
    (r"hanger", ["+Y"]),                                    # tirante rígido: segura o peso
    (r"shoe|support|saddle|elbow|tee|trunnion|ear|leg", ["+Y"]),   # sapata, apoio simples, de curva/tê, munhão
]


def e_suporte(pc: dict) -> bool:
    caminho = (pc.get("caminho") or "").replace("/", "\\").lower()
    tipo = ((pc.get("props") or {}).get("Type") or "").upper()
    return "\\pipe support\\" in caminho or "SUPPORT" in tipo


def tipos(modelo: str) -> tuple[list, bool]:
    """(restrições, reconhecido)"""
    m = (modelo or "").lower()
    for padrao, ts in MODELOS:
        if re.search(padrao, m):
            return list(ts), True
    return ["+Y"], False


def componente(pc: dict, linha: str, origem) -> dict:
    pr = pc.get("props") or {}
    modelo = (pr.get("OriginalFile") or "").strip()
    ts, ok = tipos(modelo)
    nome = (pr.get("ITEM_CODE") or pr.get("TAG") or pc.get("nome") or "").strip()
    return {"tipo": "SUPPORT", "ends": [], "attr": {}, "linha": linha, "co": np.asarray(origem, float),
            "support-tag": nome, "item-code": "", "tipos": ts, "modelo": modelo or "?", "reconhecido": ok,
            "suprimido": bool(pc.get("suprimido"))}


def ao_eixo(sups: list, comps: list, folga: float = 1.0, alcance: float = 300.0) -> list:
    """suporte fora do eixo (origem na base da sapata, por ex.) → ponto mais próximo do eixo de um tubo"""
    av = []
    trechos = [(c["ends"][0][0], c["ends"][1][0]) for c in comps
               if c["tipo"] in ("PIPE", "PIPE-FIXED") and len(c["ends"]) == 2]
    for s in sups:
        q, melhor = s["co"], None
        for A, B in trechos:
            v = B - A
            w = float(np.clip((q - A) @ v / (v @ v or 1.0), 0.0, 1.0))
            p = A + w * v
            d = float(np.linalg.norm(p - q))
            if melhor is None or d < melhor[0]:
                melhor = (d, p)
        if melhor is None or melhor[0] <= folga:
            continue
        if melhor[0] <= alcance:
            s["co"] = melhor[1]
            av.append(f"suporte {s['support-tag']}: origem a {melhor[0]:.0f} mm do eixo do tubo — levado ao eixo")
        else:
            av.append(f"suporte {s['support-tag']}: a {melhor[0]:.0f} mm do tubo mais próximo — ignorado")
    return av


def restricoes(c: dict, vertical: bool) -> list[tuple[str, tuple]]:
    """[(tipo, cos)] do suporte; guia em tubo vertical = só X e Z (o +Y viraria um apoio vertical que não existe)"""
    out = []
    ts = c.get("tipos") or ["+Y"]
    if vertical and "GUI" in ts:
        ts = ["GUI"]
    for t in ts:
        if t == "GUI" and vertical:
            out += [("X", (1.0, 0.0, 0.0)), ("Z", (0.0, 0.0, 1.0))]
        elif t == "+Y":
            out.append(("+Y", (0.0, 1.0, 0.0)))
        else:
            out.append((t, (0.0, 0.0, 0.0)))
    return out


def aviso(c: dict) -> str:
    ts = " + ".join(c.get("tipos") or [])
    extra = "" if c.get("reconhecido") else " (modelo não reconhecido: apoio simples presumido)"
    return f"suporte {c.get('support-tag', '')} ({c.get('modelo', '?')}) → {ts}{extra}: confira o tipo do apoio"
