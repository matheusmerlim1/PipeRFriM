"""Leitura (somente leitura, da instalação licenciada do usuário) do banco de materiais do CAESAR II v14: cmat.BIN.

Formato visto em 14/dez/2026 (System\\cmat.BIN, 2 448 384 bytes): registros de 768 bytes; cada um começa com o NOME
(16 bytes ASCII, completado com espaços) seguido de float32 (little endian). Índices de palavra (×4 bytes, contando
o nome como palavras 0–3):
   4  nº do material (ex. 305 = API-5L B)        5  código/edição de norma do registro (0, 1, 3, ...)
  10  densidade (lb/in³)                          16  E a frio (psi)          19  Poisson
  26–52  temperaturas (°F) da tabela de dilatação (−1,0101 = vazio)
  66–92  coeficiente MÉDIO de dilatação de 70 °F até T (10⁻⁶ in/in/°F)  → ε = α(T)·(T − 70 °F)
Conferido no caso A: ε(25 °C) = 4,259E-5 e ε(55 °C) = 3,787E-4, iguais às forças de ancoragem do CAESAR.
  106–132  admissível a quente Sh (psi) do código do registro, mesma base de temperatura (26–52)
  146–172  E(T) (psi), mesma base de temperatura
Um material tem vários registros (código 0 = genérico, 3 = B31.3 ...). Visto no caso_a (14/dez): o CAESAR com B31.3
usa E(T) e Sh do registro de código 3 (E a frio 29,4E6 psi; E(25 °C) = 202 483 kPa·1E-3; E(55 °C) = 200 764 — iguais ao
MC_INPUT) mas o coeficiente de dilatação do registro de código 0 (o de código 3 daria ε 5 % maior que o do CAESAR).
"""
from __future__ import annotations

import os
import struct
from functools import lru_cache
from pathlib import Path

import numpy as np

CMAT = Path(os.environ.get("PIPERAN_CMAT",
                           r"C:\ProgramData\Intergraph CAS\CAESAR II\14.00\System\cmat.BIN"))
REG = 768
VAZIO = -1.0101


def _validos(v):
    return [x for x in v if abs(x - VAZIO) > 1e-3]


@lru_cache(maxsize=None)
def registros(caminho: str | None = None) -> list:
    """[{nome, numero, codigo, densidade_psi, E_psi, nu, T_F, alfa}] de todos os registros do arquivo"""
    b = open(caminho or CMAT, "rb").read()
    out = []
    for off in range(0, len(b) - REG + 1, REG):
        nome = b[off:off + 16]
        if not nome[:1].isalnum() or any(c < 32 or c > 126 for c in nome):
            continue
        w = struct.unpack("<192f", b[off:off + REG])
        T = _validos(w[26:53])
        a = list(w[66:66 + len(T)])
        n = len(T)
        out.append({"nome": nome.decode("ascii").strip(), "numero": int(round(w[4])), "codigo": int(round(w[5])),
                    "densidade": w[10], "E": w[16], "nu": w[19], "T_F": T, "alfa": a,
                    "Sh": list(w[106:106 + n]), "E_T": list(w[146:146 + n])})
    return out


CODIGO_B313 = 3


def material(nome: str | None = None, numero: int | None = None, caminho=None, codigo: int | None = None) -> dict:
    """registro do material pelo número do CAESAR ou pelo nome; codigo=None → o de menor código"""
    regs = [r for r in registros(caminho)
            if (numero and r["numero"] == numero) or (nome and r["nome"].upper() == nome.strip().upper())]
    if codigo is not None:
        regs = [r for r in regs if r["codigo"] == codigo] or regs
    if not regs:
        raise KeyError(f"material {nome or numero} não está no cmat.BIN")
    return min(regs, key=lambda r: r["codigo"])


def _tabela_T(r, chave, T_C):
    """interpola a tabela 'chave' (psi) em T (°C), ignorando posições vazias"""
    pares = [(t, v) for t, v in zip(r["T_F"], r[chave]) if abs(v - VAZIO) > 1e-3 and v > 0]
    if not pares:
        return None
    TF, V = np.array(pares).T
    return float(np.interp(T_C * 9 / 5 + 32, TF, V))


def modulo(T_C: float | None, nome=None, numero=None, codigo=CODIGO_B313, caminho=None) -> float:
    """E (MPa) em T (°C); T None = a frio (70 °F)"""
    r = material(nome, numero, caminho, codigo)
    e = _tabela_T(r, "E_T", 21.111111 if T_C is None else T_C)
    return (e if e else r["E"]) * 6.894757e-3


def admissivel_quente(T_C: float, nome=None, numero=None, codigo=CODIGO_B313, caminho=None) -> float | None:
    """Sh (MPa) do código em T (°C), ou None se o registro não tiver a tabela"""
    r = material(nome, numero, caminho, codigo)
    s = _tabela_T(r, "Sh", T_C)
    return s * 6.894757e-3 if s else None


def deformacao_termica(T_C: float, nome=None, numero=None, T_amb_C: float = 21.11, caminho=None) -> float:
    """ε (mm/mm) de T_amb até T como o CAESAR: coeficiente médio a partir de 70 °F interpolado em T"""
    r = material(nome, numero, caminho)
    TF = np.array(r["T_F"]); a = np.array(r["alfa"]) * 1e-6
    def eps(tc):
        tf = tc * 9 / 5 + 32
        return np.interp(tf, TF, a) * (tf - 70.0)
    return float(eps(T_C) - eps(T_amb_C))


def disponivel(caminho=None) -> bool:
    return Path(caminho or CMAT).exists()
