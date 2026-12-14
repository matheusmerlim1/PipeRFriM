"""Layout do arquivo neutro do CAESAR II (.CII, v14) usado pelo escritor (escrever_cii.py) e pelo leitor dos dados
auxiliares (leitor_cii_aux.py). Conferido nos .CII gerados pelo próprio CAESAR (Iecho) do caso_a e de outros modelos
(14/dez/2026); o que NÃO tem exemplo real está marcado "não conferido".

Ponteiros do elemento (3 linhas de inteiros 6 + 6 + 3, 1-based, 0 = nenhum):
  [0] BEND [1] RIGID [2] EXPJT [3] RESTRANT [4] DISPLMNT [5] FORCMNT [6] UNIFORM [7] WIND [8] OFFSETS [9] ALLOWBLS
  [10] SIF&TEES [11] (cabide/bocal — sem exemplo) [12] REDUCERS (conferido: 3 reduções de um modelo real)
  [13] FLANGES [14] EQUIPMNT. ALLOWBLS, UNIFORM e WIND só aparecem onde mudam (os seguintes herdam).
CONTROL (4 linhas de inteiros): nº de elementos, bocais, cabides, nomes de nó, REDUÇÕES, flanges /
  registros de BEND RIGID EXPJT RESTRANT(blocos) DISPLMNT FORCMNT / UNIFORM WIND OFFSETS ALLOWBLS SIF&TEES(blocos) 0 / 0.
Registros (reais "%13.6E" depois de 2 espaços; quantos por linha):
  BEND 6+6+2: raio, tipo, ângulo1, nó1, ângulo2, nó2, ângulo3, nó3, gomos, espessura da conexão, fator k, 0, 0, 0
  RIGID 2: peso, tipo          REDUCERS 5+5: Ø2, parede 2, alfa (0 = da geometria), R1, R2, L1, L2, 0, 0, 0
  RESTRANT bloco de 6 posições × (6 reais: nó tipo rigidez folga atrito cnode / 3 cossenos / tag / "0")
  SIF&TEES bloco de 2 posições × 42 reais (7 linhas): nó tipo SIFin SIFout ... [14] pad; [22],[23] = 9999,99
  UNIFORM 36 (6 linhas): 9 × (UX UY UZ, 1 = em g)
  ALLOWBLS 164 (25 linhas de 6, 1 de 2, 2 de 6): [0] Sc [1-3] Sh1-3 [4-6] f1-3 [11] código (53 = B31.3)
           [12-17] Sh4-9 [18-23] f4-9 [24-39] curva de fadiga; [9], [105] = 9999,99
  EXPJT 5 (1 linha, NÃO CONFERIDO): rigidez axial, lateral, flexão, torção, diâmetro efetivo
  DISPLMNT/FORCMNT 110 (NÃO CONFERIDO; tamanho = o da tabela do ._A): 2 nós × (nó + 9 vetores × 6 componentes)
9999,99 = campo em branco (grau de liberdade livre no DISPLMNT).
"""
from __future__ import annotations

import math

BRANCO = 9999.99
RIGIDA = 1.751268e12                      # rigidez "rígida" do CAESAR nas unidades gravadas (N/cm)
PTR = {"BEND": 0, "RIGID": 1, "EXPJT": 2, "RESTRANT": 3, "DISPLMNT": 4, "FORCMNT": 5, "UNIFORM": 6, "WIND": 7,
       "OFFSETS": 8, "ALLOWBLS": 9, "SIF&TEES": 10, "REDUCERS": 12, "FLANGES": 13, "EQUIPMNT": 14}
SECOES = ["VERSION", "CONTROL", "ELEMENTS", "AUX_DATA", "BEND", "RIGID", "EXPJT", "RESTRANT", "DISPLMNT", "FORCMNT",
          "UNIFORM", "WIND", "OFFSETS", "ALLOWBLS", "SIF&TEES", "REDUCERS", "FLANGES", "EQUIPMNT", "MISCEL_1", "UNITS",
          "COORDS"]
TIPO_RESTRICAO = {"ANC": 1, "X": 2, "Y": 3, "Z": 4, "RX": 5, "RY": 6, "RZ": 7, "+X": 12, "-X": 13, "+Y": 14,
                  "-Y": 15, "+Z": 16, "-Z": 17}
CODIGO = {"B31.3": 53}

# linhas por registro (quantos reais em cada linha)
L_BEND = [6, 6, 2]
L_RIGID = [2]
L_REDUTOR = [5, 5]
L_JUNTA = [5]
L_UNIFORME = [6] * 6
L_ADMISSIVEL = [6] * 25 + [2, 6, 6]
L_NOS = [6] * 18 + [2]                    # DISPLMNT / FORCMNT: 110 reais
N_POS_RESTRICAO, N_POS_SIF = 6, 2

# unidades GRAVADAS (as do caso_a, "SI (mm)"): fator arquivo -> unidade interna (mm, N, N·mm, MPa, kg/mm³, rad)
U_L, U_F, U_M = 1.0, 1.0, 1000.0           # mm, N, N.m
U_S = U_P = U_E = 1e-3                     # kPa
U_RHO = 1e-3                               # kg/cm³
U_K, U_U = 0.1, 0.1                        # N/cm (rigidez translacional e carga uniforme)
U_KROT = 1000.0 * 180.0 / math.pi          # N.m/grau -> N·mm/rad
U_ROT = math.pi / 180.0                    # grau -> rad

# rótulos de unidade aceitos pelo leitor para o que leitor_entrada._unidades não cobre
MOMENTO = {"N.m.": 1000.0, "N.mm.": 1.0, "kN.m.": 1e6, "in.lb.": 112.98483, "ft.lb.": 1355.818}
RIGIDEZ_ROT = {"N.m./deg": U_KROT, "N.mm./deg": 180.0 / math.pi, "N.m./rad": 1000.0, "N.mm./rad": 1.0,
               "in.lb./deg": 112.98483 * 180.0 / math.pi, "kN.m./deg": 1e6 * 180.0 / math.pi}

UNITS_FATORES = [2.540000E+01, 4.448222E+00, 4.535924E-01, 1.129848E-01, 1.129848E-01, 6.894757E+00,
                 5.555555E-01, -1.777778E+01, 6.894757E+00, 6.894757E+00, 2.767990E-02, 2.767990E-02,
                 2.767990E-02, 1.751269E+00, 1.129848E-01, 1.751269E+00, 1.000000E+00, 6.894757E+00,
                 2.540000E-02, 2.540000E+01, 2.540000E+01, 2.540000E+01]
UNITS_ROTULOS = ["     SI (mm)     ", "  ON ", "  mm.", "   N.", "  Kg.", "   N.m. ", "   N.m. ", "     KPa    ",
                 "  C", "   ", "     KPa    ", "     KPa    ", "  kg./cu.cm.", "  kg./cu.cm.", "  kg./cu.cm.",
                 "  N./cm. ", "   N.m./deg ", "  N./cm. ", "  g's", "     KPa    ", "   m.", "  mm.", "  mm.", "  mm."]


def real(v) -> str:
    v = float(v)
    if not math.isfinite(v) or abs(v) < 1e-30:
        v = 0.0
    return f"{v:13.6E}"


def linha_reais(vals) -> str:
    return "  " + "".join(real(v) for v in vals)


def linha_inteiros(vals) -> str:
    """1º campo com 15 colunas, os demais com 13 (como o Iecho; com 15 em todos ele se perde)"""
    return "".join(f"{int(v):15d}" if q == 0 else f"{int(v):13d}" for q, v in enumerate(vals))


def linha_texto(txt: str) -> str:
    """"           7 an5336c": tamanho em 12 colunas, espaço e o texto (latin-1)"""
    b = (txt or "").encode("latin1", "replace").decode("latin1")
    return f"{len(b):12d} {b}"


def linhas_registro(vals, tamanhos) -> list:
    out, k = [], 0
    for n in tamanhos:
        out.append(linha_reais(vals[k:k + n])); k += n
    return out


def registro_admissivel() -> list:
    """registro ALLOWBLS como o CAESAR grava sem valores do usuário (tudo do banco de materiais, B31.3)"""
    v = [0.0] * sum(L_ADMISSIVEL)
    for q in (4, 5, 6, *range(18, 24)):
        v[q] = 1.0
    v[9] = v[105] = BRANCO
    v[11] = CODIGO["B31.3"]
    return v


def posicao_sif() -> list:
    v = [0.0] * 42
    v[22] = v[23] = BRANCO
    return v
