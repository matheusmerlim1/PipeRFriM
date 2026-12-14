"""Casos de carga do ._J (dentro do .C2 do CAESAR II v14) -> [Caso(numero, tipo, definicao)].

Formato (decodificado em 14/dez/2026 no caso_b e no caso C contra os cabeçalhos "LOAD CASE = CASE n (TIPO) ..." do
<JOB>_OUTPUT.TXT; arquivo de tamanho fixo, 739 343 bytes). Depois de 3 bytes ("VER"), palavras int32 little endian:
  palavra 0 = 13,0 (float32, versão)   palavra 11 = nº de casos básicos
  palavra 26… lista de tokens: −4 abre um caso BÁSICO (seguem os códigos dos componentes), −888 abre um caso
      COMBINADO (seguem os números dos casos referidos), −999 encerra.
  palavra 30 028… float64 (8 bytes), alinhados com os tokens: coeficiente do token da palavra w = valor (w − 27).
      Ex.: [1, 3, 6, 8, 17] × [1, 1, 1, 0,3827, 1] = "W+T1+P1+0.3827U1+U3"; combinado [2, 6] × [1, −1] = "L2-L6".
  vetores de 1 000 int32 (um valor por caso, −1 = sem caso) começando na palavra 120 026 + 1 000·j:
      j = 0 combinado (0/1)   j = 1 tipo de tensão (1 EXP 2 SUS 3 OCC 4 OPE 5 HGR 6 FAT 7 HYD …)
      j = 4 método de combinação (−1 básico) na ordem do editor do CAESAR: 0 ALG, 1 SCALAR, 2 SRSS, 3 ABS, 4 MAX,
        5 MIN, 6 SIGNMAX, 7 SIGNMIN — conferidos 0, 3 (L45 = |L6|+|L29| nos números do CAESAR) e 4; texto: 0–3 "L6+L29",
        4+ "L1,L2,…"
      j = 16 = 1 nos casos "Alt-" (Alt-SUS/Alt-OCC) — no caso_b o vetor j = 3 vale 6 nos mesmos casos (não usado).
  depois dos 20 vetores int32, 5 vetores float64[1000]: o 1º (índice 20) = multiplicador de atrito ("Friction Mult.";
      −1,0101 = vazio = 1,0). O Modelador grava 0 nos casos com carga ambiental (vento/aceleração) e nas bases sem atrito.
Códigos dos componentes = ordem da tabela de 4 caracteres do CAESAR (GetC2Loads.dll): 1 W, 2 D1, 3 T1, 4 T2, 5 T3,
6 P1, 7 P2, 8 U1, 9 F1, 10 WIN1, 11 WNC, …, 61 WW, 64 HP, 65 U4 … (lista COMPONENTES abaixo). Conferidos nos casos
de referência: W T1 T2 T3 P1 P2 U1 U2 U3 U4 WIN1 WIN2 WIN3 WW HP; os demais vêm da tabela, sem caso de teste.
"""
from __future__ import annotations

import numpy as np

from ..modelo import Caso

COMPONENTES = ("W D1 T1 T2 T3 P1 P2 U1 F1 WIN1 WNC D2 D3 F2 F3 U2 U3 T4 T5 T6 T7 T8 T9 P3 P4 P5 P6 P7 P8 P9 "
               "D4 D5 D6 D7 D8 D9 F4 F5 F6 F7 F8 F9 WAV1 WAV2 WAV3 WAV4 WAV5 WAV6 WAV7 WAV8 WAV9 "
               "WIN2 WIN3 WIN4 WIN5 WIN6 WIN7 WIN8 WIN9 - WW H CS HP U4 U5 U6 U7 U8 U9").split()
TIPOS = ("EXP SUS OCC OPE HGR FAT HYD K1P K1SR K2L CRP K2P K2SA K2SR LMST MDMT A10 A11 B9a B9b C9a C9b CME CFE "
         "D9a D9b DME DFE").split()
TOKENS, COEF, VETORES = 26, 30028, 120026
VAZIO = -1.0101
INICIO_BASICO, INICIO_COMB, FIM = -4, -888, -999
ALGEBRICO, LISTA_SOMA = 0, (1, 2, 3)          # 3 visto (L6+L29); 1/2 (SCALAR/SRSS?) não confirmados


def _num(c):
    return f"{abs(c):g}"


def _termo(nome, c, primeiro):
    if abs(abs(c) - 1.0) < 1e-12:
        s = nome
    else:
        s = _num(c) + nome
    if c < 0:
        return "-" + s
    return s if primeiro else "+" + s


def ler_casos(j: bytes) -> list:
    b = j[3:]
    w = np.frombuffer(b[:len(b) // 4 * 4], "<i4")
    versao = float(w[:1].view("<f4")[0])
    if versao != 13.0:
        raise ValueError(f"._J versão {versao}: formato decodificado só para a 13 (CAESAR II v14)")
    coef = np.frombuffer(b[4 * COEF:], "<f8", count=(VETORES - COEF) // 2)

    def vetor(k, n):
        a = VETORES + 1000 * k
        return [int(x) for x in w[a:a + n]]

    grupos, k = [], TOKENS
    while w[k] != FIM:
        if w[k] not in (INICIO_BASICO, INICIO_COMB):
            raise ValueError(f"._J: token inesperado {w[k]} na palavra {k}")
        tipo, itens, k = w[k], [], k + 1
        while w[k] not in (INICIO_BASICO, INICIO_COMB, FIM):
            itens.append((int(w[k]), float(coef[k - 27])))
            k += 1
        grupos.append((tipo, itens))
    n = len(grupos)
    tensao, metodo, alt = vetor(1, n), vetor(4, n), vetor(16, n)
    mult = np.frombuffer(b[4 * (VETORES + 20000):], "<f8", count=n)
    out = []
    for i, (tipo, itens) in enumerate(grupos):
        num = i + 1
        if tipo == INICIO_BASICO:
            nomes = []
            for cod, c in itens:
                if not 1 <= cod <= len(COMPONENTES) or COMPONENTES[cod - 1] == "-":
                    raise ValueError(f"._J: componente de carga {cod} desconhecido no caso {num}")
                nomes.append((COMPONENTES[cod - 1], c))
            dfn = "".join(_termo(nm, c, q == 0) for q, (nm, c) in enumerate(nomes))
        else:
            refs = [(f"L{cod}", c) for cod, c in itens]
            if metodo[i] == ALGEBRICO or metodo[i] in LISTA_SOMA:
                corpo = "".join(_termo(nm, c, q == 0) for q, (nm, c) in enumerate(refs))
            else:
                corpo = ",".join(nm if abs(c - 1) < 1e-12 else _num(c) + nm for nm, c in refs)
            dfn = f"L{num}={corpo}"
        t = tensao[i]
        nome_tipo = TIPOS[t - 1] if 1 <= t <= len(TIPOS) else f"?{t}"
        if alt[i] == 1:
            nome_tipo = "Alt-" + nome_tipo
        at = float(mult[i])
        from ..combinar import METODOS
        met = METODOS[metodo[i]] if tipo != INICIO_BASICO and 0 <= metodo[i] < len(METODOS) else "ALG"
        out.append(Caso(num, nome_tipo, dfn, atrito=1.0 if abs(at - VAZIO) < 1e-4 or at < 0 else at, metodo=met))
    return out
