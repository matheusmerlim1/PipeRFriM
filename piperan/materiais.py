"""Propriedades de material: dilatação térmica (ASME II-D TE-1), módulo (TM-1) e tensões mínimas para o admissível.

Fonte das tabelas: fichas do Projeto Uva (camada local) — conteudo/fichas/propriedades-fisicas-asme-ii-d.json
(TE-1 coluna C = dilatação linear de 20 °C até T, mm/m). Caminho configurável por PIPERAN_UVA.
"""
from __future__ import annotations

import json
import os
from functools import lru_cache
from pathlib import Path

import numpy as np

from .caesar import cmat

UVA = Path(os.environ.get("PIPERAN_UVA", Path(__file__).resolve().parents[2] / "Projeto Uva"))
FICHA_FISICAS = UVA / "conteudo" / "fichas" / "propriedades-fisicas-asme-ii-d.json"

# nome do material (como o CAESAR grava) -> grupo da TE-1 (id da tabela na ficha) e Su/Sy mínimos (ksi) da especificação
# (Su/Sy conferidos contra a Tabela 1A da II-D em testes/test_materiais.py quando há SA equivalente)
MATERIAIS = {
    "API-5L B": {"te1": "iid-te-1-0", "Su": 60.0, "Sy": 35.0, "equivalente": "SA-106 B"},
    "A106 B": {"te1": "iid-te-1-0", "Su": 60.0, "Sy": 35.0, "equivalente": "SA-106 B"},
    "A53 B": {"te1": "iid-te-1-0", "Su": 60.0, "Sy": 35.0, "equivalente": "SA-53 B"},
    "A333 6": {"te1": "iid-te-1-0", "Su": 60.0, "Sy": 35.0, "equivalente": "SA-333 6"},
}
KSI = 6.894757

# reserva embutida (máquina sem CAESAR e sem o Projeto Uva): ASME II-D TE-1, aço carbono e baixa liga (grupo 1),
# coluna B = coeficiente MÉDIO de 20 °C até T (10⁻⁶ mm/mm/°C)
_TE1_EMBUTIDA = {"iid-te-1-0": (
    [20, 50, 75, 100, 125, 150, 175, 200, 225, 250, 275, 300, 325, 350, 375, 400, 425, 450, 475, 500, 525, 550, 575,
     600, 625, 650, 675, 700, 725, 750, 775, 800, 825],
    [11.5, 11.8, 11.9, 12.1, 12.3, 12.4, 12.6, 12.7, 12.9, 13.0, 13.2, 13.3, 13.4, 13.6, 13.7, 13.8, 14.0, 14.1, 14.2,
     14.4, 14.5, 14.6, 14.7, 14.8, 14.9, 15.0, 15.1, 15.1, 15.2, 15.3, 15.3, 15.4, 15.5])}


def _normalizar(nome: str) -> str:
    return " ".join(nome.replace("GR.", "").replace("Gr.", "").split())


def dados(nome: str) -> dict:
    n = _normalizar(nome)
    for k, v in MATERIAIS.items():
        if _normalizar(k).upper() == n.upper():
            return v
    raise KeyError(f"material {nome!r} sem dados (incluir em piperan/materiais.py)")


@lru_cache(maxsize=None)
def _te1(tabela: str):
    """(T °C, dilatação de 20 °C até T em mm/m)"""
    if not FICHA_FISICAS.exists():
        T, B = (np.array(x, float) for x in _TE1_EMBUTIDA[tabela])
        return T, B * (T - 20.0) / 1000.0
    d = json.load(open(FICHA_FISICAS, encoding="utf-8"))
    t = next(x for x in d["tabelas"] if x["id"] == tabela)
    T, C = [], []
    for l in t["linhas"]:
        try:
            T.append(float(str(l[0]).replace("−", "-").replace(",", "."))); C.append(float(l[3]))
        except (TypeError, ValueError):
            continue
    return np.array(T), np.array(C)


# FRP (material 20 do CAESAR, "FIBER RE PLASTIC"): o banco não tem a dilatação — o CAESAR usa o coeficiente da
# configuração (FRP Coef. of Thermal Expansion, padrão 12 × 10⁻⁶ /°F = 21,6 × 10⁻⁶ /°C), constante
ALFA_FRP = 12.0e-6 * 1.8


def e_frp(nome: str | None, numero: int | None = None) -> bool:
    return numero == 20 or "FIBER" in (nome or "").upper() or "FRP" in (nome or "").upper().split()


def deformacao_termica(nome: str, T: float, T_amb: float = 21.11, numero: int | None = None) -> float:
    """ε (mm/mm) de T_amb até T. 1º: banco do CAESAR instalado (mesmo valor que o CAESAR usa); 2º: TE-1 da II-D
    (coluna C, mm/m a partir de 20 °C, interpolação linear). FRP: coeficiente constante do CAESAR (ALFA_FRP)."""
    if e_frp(nome, numero):
        return ALFA_FRP * (T - T_amb)
    if cmat.disponivel():
        try:
            return cmat.deformacao_termica(T, nome=nome, numero=numero, T_amb_C=T_amb)
        except KeyError:
            pass
    Tt, C = _te1(dados(nome)["te1"])
    return (np.interp(T, Tt, C) - np.interp(T_amb, Tt, C)) / 1000.0


def admissivel_b313(nome: str, T: float | None = None, numero: int | None = None) -> float:
    """S B31.3 (MPa). 1º: Sh(T) do banco do CAESAR instalado (registro B31.3 do material); 2º: min(Su/3, 2/3·Sy) com os
    mínimos à temperatura ambiente — válido enquanto T não reduz o S (aço carbono: até ~ 200 °C)."""
    if cmat.disponivel():
        try:
            s = cmat.admissivel_quente(21.11 if T is None else T, nome=nome, numero=numero)
            if s:
                return s
        except KeyError:
            pass
    d = dados(nome)
    if T is not None and T > 200:
        raise ValueError(f"{nome} a {T} °C: admissível depende da temperatura — informar Sh no modelo")
    return min(d["Su"] / 3, 2 * d["Sy"] / 3) * KSI
