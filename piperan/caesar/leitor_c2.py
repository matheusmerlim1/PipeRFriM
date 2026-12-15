"""Abre o .C2 do CAESAR II v14 SEM o CAESAR: ._A (entrada) + .c2db (tags/nomes) + ._J (casos) -> Modelo.

ler_c2(caminho_c2) -> Modelo (unidades internas: mm, N, MPa, kg/mm³, °C), com mod.casos preenchido.
Resultado igual ao de leitor_entrada.ler(<JOB>_INPUT.TXT) da mesma rodada (testes/test_leitor_c2.py).

FORMATO DO ._A (decodificado em 14/dez/2026 no caso_b e no caso C contra o MC_INPUT, + exemplos do CAESAR com .CII).
Palavras de 4 bytes, little endian; −1,0101 = em branco; −2,0202 = 'M' (meio da curva).
  bytes 0–3     int16 (30, 1400)
  bytes 4–107   26 int32: [7] nº de elementos; [8 + s] nº de registros da tabela auxiliar s (s = 0..17, abaixo)
  byte 108      registros de ELEMENTO, 116 palavras (464 bytes) cada:
     0–17  int32 PONTEIROS (1-based, 0 = nenhum) para as tabelas auxiliares s = 0..17 (ordem das tabelas no arquivo):
           0 curva  1 rígido  2 junta de expansão  3 restrições  4 deslocamentos  5 forças  6 carga uniforme  7 vento
           8 offsets  9 admissíveis  10 SIF/tês  11 ?(bocal)  12 hangers  13 ?  14 ?  15 ?(flange)  16 ?  17 redução
           A numeração é a do ._A (não a do MC_INPUT, que renumera na ordem dos elementos).
     18 FROM  19 TO  20–22 ΔX ΔY ΔZ  23 diâmetro  24 parede  25 isolamento  26 corrosão  27–29 T1–T3  30–31 P1–P2
     32 E (vazio = do material)  33 Poisson  34 dens. do tubo  35 dens. do isolamento  36 dens. do fluido  37 nº material
     38–43 T4–T9 e 44–50 P3–P9 (POSIÇÃO NÃO CONFIRMADA — nenhum arquivo de referência usa)  51 P hidrostática
     65–66 int64 = chave do elemento no .c2db (Elements.ElementID → nome, LineNumbers.recordKey → linha;
        só o 1º elemento de cada linha tem registro — os seguintes herdam)
     Vazio herda do elemento anterior (ΔX/ΔY/ΔZ vazio = 0). Valores nas unidades do usuário (fatores abaixo).
  Tabelas auxiliares, logo após os elementos, na ordem s (palavras por registro):
     0 curva (15): 0 raio (vazio = longo 1,5 × NPS; −4.0404 = curto 1,0 × NPS) 1 tipo 2/3 ângulo1/nó1 4/5 ângulo2/nó2 6/7 ângulo3/nó3
                   8 nº de gomos 9 espessura da conexão 11 fator k (11: visto 1 vez no exemplo RELIEF — não confirmado)
     1 rígido (5): 0 peso                  2 junta de expansão: tamanho desconhecido (erro se houver)
     3 restrições (102 = 6 × 17): 0 nó 1 tipo (0 ANC 1 X 2 Y 3 Z 17 +Y conferidos; 4–6 RX–RZ e 15–20 ±X/±Y/±Z
                   deduzidos) 2 rigidez 3 folga 4 atrito 5 CNODE 6–8 cossenos 9 int32 = RestraintID no .c2db (tag)
     4 deslocamentos (110)  5 forças (100)  6 carga uniforme (36 = 9 × (UX UY UZ em-g))  7 vento (6)
     8 offsets: desconhecido   9 admissíveis (153): 0 Sc 1–3 Sh1–3 4–6 f1–3 11 código 12–17 Sh4–9 18–23 f4–9
                   24–31/32–39 curva de fadiga (layout = ALLOWBLS do .CII; só Sc/Sh1 vistos com valor)
     10 SIF/tês (60 = 2 × 30): 0 nó 1 tipo 2 SIF in 3 SIF out 14 pad (2/3/14 não confirmados) 26 NC 27 nó do ramal
     11 (25)  12 hangers (20 por hanger; + 11 de controle no FIM das tabelas)  13 (34)  15 (100)  17 redução (10: 0 D2 1 t2 …)
     — tamanhos de 4, 5, 11, 12, 13, 15 deduzidos pelo total dos arquivos de exemplo; o leitor USA 0, 1, 3, 6, 9, 10, 17
       (4, 5, 8 com registros → aviso: não lidos; 7 vento: os casos WIN já são pulados).
  Depois das tabelas, bloco fixo de 5 626 bytes: palavra 9 = T ambiente; 22–43 = 22 fatores inglês → usuário
     (comprimento, força, massa, mom. ent., mom. saída, tensão, temp. ×, temp. +, pressão, E, dens. tubo, isolamento,
     fluido, rig. transl., rig. rot., carga unif., g, vento, elevação, composto, diâmetro, espessura), rótulos, títulos.
  Pontos iniciais: int32 n + n × (nó, X, Y, Z) float32.  Materiais: int32 m + m registros de 1 384 bytes no formato
     do cmat.BIN (nome, 4 nº, 10 densidade lb/in³, 16 E psi, 19 Poisson, 26–52 T °F, 146–172 E(T) psi) — cópia
     gravada no job, então E/densidade NÃO dependem da instalação do CAESAR.
"""
from __future__ import annotations

import os
import sqlite3
import struct
import warnings

import numpy as np

from ..modelo import Admissivel, Curva, Elemento, Intersecao, Modelo, Restricao
from . import c2pacote, cmat
from .casos_c2 import ler_casos

VAZIO, MEIO, CURTO = -1.0101, -2.0202, -4.0404
CAB, REG = 108, 116
TAM = {0: 15, 1: 5, 3: 102, 4: 110, 5: 100, 6: 36, 7: 6, 9: 153, 10: 60, 11: 25, 13: 34, 15: 100, 17: 10}
# .C2 de versão anterior (cabeçalho int16 27, 1000): redução com 5 palavras e tabela 16 (não usada) com 13 — deduzido
# de 5 arquivos reais (os fatores de unidade e a T ambiente caem no lugar do bloco fixo só com esses tamanhos)
TAM_1000 = {**TAM, 16: 13, 17: 5}
BLOCO_FIXO, REG_MAT = 5626, 1384
# código de restrição do ._A -> RES_TYPEID do MC_INPUT (leitor_entrada.TIPO_RESTRICAO)
TIPO_C2 = {0: 1, 1: 2, 2: 3, 3: 4, 4: 5, 5: 6, 6: 7, 15: 12, 16: 13, 17: 14, 18: 15, 19: 16, 20: 17}
TIPO_NOME = {1: "ANC", 2: "X", 3: "Y", 4: "Z", 5: "RX", 6: "RY", 7: "RZ", 12: "+X", 13: "-X", 14: "+Y", 15: "-Y",
             16: "+Z", 17: "-Z"}
# conversão do sistema inglês (como o CAESAR guarda os fatores) para as unidades internas
PSI, POL, LBF, LB_IN3 = 6.894757e-3, 25.4, 4.448222, 0.45359237 / 16387.064
# NPS (pol) pelo diâmetro externo (mm), ASME B36.10M — raio longo de curva = 1,5 × NPS
NPS_OD = [(0.125, 10.3), (0.25, 13.7), (0.375, 17.1), (0.5, 21.3), (0.75, 26.7), (1, 33.4), (1.25, 42.2),
          (1.5, 48.3), (2, 60.3), (2.5, 73.0), (3, 88.9), (3.5, 101.6), (4, 114.3), (5, 141.3), (6, 168.3),
          (8, 219.1), (10, 273.0), (12, 323.8)]


def _vazio(x):
    return abs(x - VAZIO) < 1e-4


def _f(x):
    """float32 -> float com a menor representação decimal (0,3 e não 0,30000001)"""
    return float(str(np.float32(x)))


def _v(x, padrao=0.0):
    return padrao if _vazio(x) else _f(x)


def arquivos(c2) -> dict:
    """{extensão: bytes} dos arquivos do pacote .C2 (sem gravar em disco)"""
    out = {}
    for k, (_, d) in enumerate(c2pacote.fluxos(c2)):
        if len(d) < c2pacote.CAB_INTERNO or d[:4] != b"\x08\x01\x00\x00":
            continue
        nome = c2pacote.nome_interno(d)
        ext = os.path.splitext(nome)[1].upper() if nome else (".C2DB" if k == 1 else None)
        if ext:
            out.setdefault(ext, d[c2pacote.CAB_INTERNO:])
    return out


def _od_padrao(od_mm):
    """Ø externo de tubo B36.10 (até 12" pela tabela; ≥ 14" = NPS × 25,4)"""
    if od_mm >= 350.0:
        return abs(od_mm / 25.4 - round(od_mm / 25.4)) < 0.05
    return any(abs(d - od_mm) <= 1.0 for _, d in NPS_OD)


def nps(od_mm):
    if od_mm >= 350.0:
        return od_mm / 25.4
    n, d = min(NPS_OD, key=lambda x: abs(x[1] - od_mm))
    if abs(d - od_mm) > 1.0:
        warnings.warn(f"diâmetro {od_mm:.1f} mm fora da B36.10: raio da curva = 1,5 × D")
        return od_mm / 25.4
    return n


class _A:
    """leitura das partes do ._A (offsets em palavras de 4 bytes a partir das tabelas auxiliares)"""

    def __init__(self, b: bytes):
        self.b = b
        cab = np.frombuffer(b[4:CAB], "<i4")
        self.tam = TAM_1000 if tuple(np.frombuffer(b[:4], "<i2")) == (27, 1000) else TAM
        self.n = int(cab[7])
        self.cont = [int(x) for x in cab[8:26]]
        fim = CAB + 464 * self.n
        self.R = np.frombuffer(b[CAB:fim], "<f4").reshape(self.n, REG)
        self.P = self.R[:, :18].view("<i4")
        self.f = np.frombuffer(b[fim:fim + (len(b) - fim) // 4 * 4], "<f4")
        self.ini, pos = {}, 0
        for s, c in enumerate(self.cont):
            self.ini[s] = pos
            if c == 0:
                continue
            if s == 12:
                pos += 20 * c                # (+ 11 palavras de controle dos cabides — DEPOIS da última tabela:
            elif s in self.tam:
                pos += self.tam[s] * c
            else:
                raise ValueError(f".C2: tabela auxiliar {s} com {c} registros — formato não decodificado")
        if self.cont[12]:                    # 1001-P: reduções (tab. 17) achadas 11 palavras antes do que se lia)
            pos += 11
        self.fixo = fim + 4 * pos
        self._coords_materiais()

    def tabela(self, s, k):
        """registro k (1-based) da tabela s"""
        w = self.tam[s]
        a = self.ini[s] + w * (k - 1)
        return self.f[a:a + w]

    def _coords_materiais(self):
        b, q = self.b, self.fixo + BLOCO_FIXO
        n = struct.unpack_from("<i", b, q)[0]
        pts = np.frombuffer(b[q + 4:q + 4 + 16 * n], "<f4").reshape(n, 4) if n else np.zeros((0, 4), "<f4")
        q += 4 + 16 * n
        # .C2 recém-convertido (PCFInterface, ainda sem análise): o arquivo acaba nos pontos, sem materiais
        m = struct.unpack_from("<i", b, q)[0] if q + 4 <= len(b) else 0
        if m and q + 4 + REG_MAT * m != len(b):
            raise ValueError(".C2: tamanho do ._A não confere com o formato decodificado (versão diferente?)")
        self.pontos = [(int(round(p[0])), np.array([_f(x) for x in p[1:]])) for p in pts]
        self.materiais = {}
        for k in range(m):
            o = q + 4 + REG_MAT * k
            w = np.frombuffer(b[o:o + REG_MAT], "<f4")
            nome = b[o:o + 16].decode("latin1").strip()
            T = [x for x in w[26:53] if not _vazio(x)]
            self.materiais[int(round(w[4]))] = {"nome": nome, "densidade": float(w[10]), "E": float(w[16]),
                                                "nu": float(w[19]), "T_F": T, "E_T": [float(x) for x in w[146:146 + len(T)]]}
        fx = self.b[self.fixo:self.fixo + 44 * 4]
        w = np.frombuffer(fx, "<f4")
        self.t_amb = _f(w[9])
        self.fat = [float(x) for x in w[22:44]]


def _unidades(fat):
    """fatores usuário -> interno a partir dos fatores inglês -> usuário gravados no job"""
    L, F, S, TC, T0, P, E, rt, ri, rf, K, D, t = (fat[i] for i in (0, 1, 5, 6, 7, 8, 9, 10, 11, 12, 13, 20, 21))
    u = {"L": POL / L, "F": LBF / F, "S": PSI / S, "P": PSI / P, "E": PSI / E, "rho_t": LB_IN3 / rt,
            "rho_i": LB_IN3 / ri, "rho_f": LB_IN3 / rf, "K": LBF / POL / K, "D": POL / D, "t": POL / t,
            "U": LBF / POL / fat[15],
            "T": _temperatura(TC, T0)}
    # fator ≈ 1 (mesma unidade, só ruído do float32 gravado) -> 1 exato
    return {k: (1.0 if k != "T" and abs(v - 1) < 1e-6 else v) for k, v in u.items()}


def _temperatura(TC, T0):
    if abs(TC - 5 / 9) < 1e-5 and abs(T0 + 160 / 9) < 1e-4:
        return lambda x: x                                  # usuário em °C (evita o arredondamento dos float32)
    return lambda x: ((x - T0) / TC - 32.0) * 5.0 / 9.0


def _db(c2db: bytes | None):
    """(tags por RestraintID, nome e linha por chave do elemento) do banco .c2db (SQLite)"""
    tags, nomes, linhas = {}, {}, {}
    if not c2db:
        return tags, nomes, linhas
    con = sqlite3.connect(":memory:")
    try:
        con.deserialize(c2db)
        tags = {int(a): b or "" for a, b in con.execute("select RestraintID, supportTag from Restraints")}
        nomes = {int(a): b or "" for a, b in con.execute("select ElementID, elementName from Elements")}
        linhas = {int(a): b or "" for a, b in con.execute("select recordKey, lineName from LineNumbers")}
    except sqlite3.Error as e:
        warnings.warn(f".c2db ilegível ({e}): sem tags/nomes de linha")
    finally:
        con.close()
    return tags, nomes, linhas


# materiais do CAESAR sem registro no banco (propriedades dadas no elemento)
SEM_REGISTRO = {20: "FIBER RE PLASTIC"}


def _material(A, numero):
    if numero in A.materiais:
        return A.materiais[numero]
    if numero in SEM_REGISTRO or not cmat.disponivel():
        return {"nome": SEM_REGISTRO.get(numero, f"MATERIAL {numero}"), "densidade": 0.0, "E": 0.0, "nu": 0.3,
                "T_F": [], "E_T": []}
    r = cmat.material(numero=numero, codigo=cmat.CODIGO_B313)   # reserva: banco da instalação (registro B31.3)
    T = [t for t, e in zip(r["T_F"], r["E_T"]) if e > 0]
    return {"nome": r["nome"], "densidade": r["densidade"], "E": cmat.modulo(None, numero=numero) / 6.894757e-3,
            "nu": r["nu"], "T_F": T, "E_T": [e for e in r["E_T"] if e > 0][:len(T)]}


def _E_quente(mat, T_C, E_frio_psi):
    if not mat["T_F"]:
        return 0.0                                          # sem tabela E(T) (ex. FRP): o CAESAR deixa em branco
    if not T_C:
        return E_frio_psi
    return float(np.interp(T_C * 9 / 5 + 32, mat["T_F"], mat["E_T"]))


# posições (palavras do registro do elemento) das 9 temperaturas e 9 pressões
POS_T = [27, 28, 29, 38, 39, 40, 41, 42, 43]
POS_P = [30, 31, 44, 45, 46, 47, 48, 49, 50]
NAO_CONFIRMADAS = list(range(38, 51))


def _elementos(A, u, nomes, linhas):
    if any(not _vazio(x) for x in A.R[:, NAO_CONFIRMADAS].ravel()):
        warnings.warn(".C2 com T4–T9/P3–P9: posição no registro NÃO confirmada — conferir com o MC_INPUT")
    herdados = [23, 24, 25, 26, *POS_T, *POS_P, 51, 32, 33, 34, 35, 36, 37]
    atual = {w: 0.0 for w in herdados}
    out, linha = [], ""
    for k in range(A.n):
        r = A.R[k]
        for w in herdados:
            if not _vazio(r[w]):
                atual[w] = _f(r[w])
        mat = _material(A, int(round(atual[37])))
        E_psi = atual[32] * u["E"] / PSI if atual[32] else mat["E"]
        T = [u["T"](atual[w]) if atual[w] else 0.0 for w in POS_T]
        chave = int(r[65:67].view("<i8")[0])
        linha = linhas.get(chave, linha)        # só o 1º elemento de cada linha tem registro
        e = Elemento(de=int(round(r[18])), para=int(round(r[19])),
                     d=np.array([_v(r[w]) for w in (20, 21, 22)]) * u["L"],
                     od=atual[23] * u["D"], t=atual[24] * u["t"], t_isol=atual[25] * u["t"],
                     corrosao=atual[26] * u["t"], T=T, P=[atual[w] * u["P"] for w in POS_P],
                     P_hidro=atual[51] * u["P"], E=E_psi * PSI,
                     E_quente=[_E_quente(mat, t, E_psi) * PSI for t in T],
                     nu=atual[33] or mat["nu"],
                     rho_tubo=atual[34] * u["rho_t"] if atual[34] else mat["densidade"] * LB_IN3,
                     rho_isol=atual[35] * u["rho_i"], rho_fluido=atual[36] * u["rho_f"],
                     material=mat["nome"], material_no=int(round(atual[37])),
                     nome=nomes.get(chave, ""), linha=linha)
        out.append(e)
    return out


def _uniforme(w, campos, u):
    """registro da carga uniforme: 9 × (UX UY UZ UTYPE); campo vazio herda (na ordem dos elementos); vetor todo
    vazio = sem carga; UTYPE 1 = em g (× peso), senão força/comprimento"""
    out = []
    for q in range(9):
        for j in range(4):
            if not _vazio(w[4 * q + j]):
                campos[q][j] = float(w[4 * q + j])
        ux, uy, uz, ut = campos[q]
        if ux is None and uy is None and uz is None:
            out.append(None)
            continue
        em_g = bool(ut and ut > 0.5)
        out.append((np.array([ux or 0.0, uy or 0.0, uz or 0.0]) * (1.0 if em_g else u["U"]), em_g))
    return out


def _curva(A, k, el, u):
    w = A.tabela(0, k)
    if _vazio(w[0]):
        raio = 1.5 * nps(el.od) * 25.4          # raio longo
    elif abs(w[0] - CURTO) < 1e-3:
        raio = 1.0 * nps(el.od) * 25.4          # raio curto (−4.0404; visto 1× no caso C)
    else:
        raio = w[0] * u["L"]
    nos = []
    for q in (2, 4, 6):
        ang, no = w[q], w[q + 1]
        if _vazio(no) or no <= 0:
            continue
        nos.append((int(round(no)), "M" if abs(ang - MEIO) < 1e-3 else _v(ang)))
    kf, tf = _v(w[11], None), _v(w[9], None)
    return Curva(raio=raio, nos=nos, k_fator=kf if kf and kf > 0 else None,
                 t_conexao=tf * u["t"] if tf and tf > 0 else None, tipo=int(_v(w[1])), gomos=int(_v(w[8])))


def _restricoes(A, k, u, tags):
    out = []
    w = A.tabela(3, k)
    for q in range(6):
        s = w[17 * q:17 * q + 17]
        if _vazio(s[0]) or s[0] <= 0:
            continue
        no, cod = int(round(s[0])), int(round(s[1]))
        if cod not in TIPO_C2:
            raise ValueError(f".C2: tipo de restrição {cod} no nó {no} não decodificado — exporte o .CII (neutro) "
                             "no CAESAR e abra o .CII")
        rig = _v(s[2], None)
        rid = int(s[9:10].view("<i4")[0])
        out.append(Restricao(no=no, tipo=TIPO_NOME[TIPO_C2[cod]], rigidez=rig * u["K"] if rig and rig > 0 else None,
                             folga=max(_v(s[3]), 0.0) * u["L"], atrito=max(_v(s[4]), 0.0),
                             cnode=int(max(_v(s[5]), 0)), cos=tuple(_v(x) for x in s[6:9]),
                             tag=tags.get(rid, "") if not _vazio(s[9]) else ""))
    return out


def _intersecoes(A, k, u):
    out = []
    w = A.tabela(10, k)
    for q in (0, 30):
        s = w[q:q + 30]
        if _vazio(s[0]) or s[0] <= 0:
            continue
        si, so = _v(s[2], None), _v(s[3], None)
        out.append(Intersecao(no=int(round(s[0])), tipo=int(_v(s[1])), sif_in=si if si and si > 0 else None,
                              sif_out=so if so and so > 0 else None, t_pad=max(_v(s[14]), 0.0) * u["t"]))
    return out


def _admissivel(A, k, u):
    w = A.tabela(9, k)
    sc = _v(w[0], None)
    out = {}
    for c in range(1, 10):
        sh = _v(w[c if c <= 3 else 8 + c], None)
        f = _v(w[3 + c if c <= 3 else 14 + c], None)
        out[c] = Admissivel(Sc=sc * u["S"] if sc and sc > 0 else None,
                            Sh=[sh * u["S"] if sh and sh > 0 else None] * 9, f=f if f and f > 0 else None)
    return out


def ler_c2(caminho_c2) -> Modelo:
    arq = arquivos(caminho_c2)
    if "._A" not in arq:
        raise ValueError(f"{caminho_c2}: pacote sem ._A")
    A = _A(arq["._A"])
    u = _unidades(A.fat)
    tags, nomes, linhas = _db(arq.get(".C2DB"))
    mod = Modelo(nome=os.path.splitext(os.path.basename(caminho_c2))[0], t_ambiente=u["T"](A.t_amb))
    mod.coords = {no: xyz * u["L"] for no, xyz in A.pontos}
    mod.elementos = _elementos(A, u, nomes, linhas)
    uni_campos = [[None] * 4 for _ in range(9)]           # UX UY UZ UTYPE herdados de um ponteiro ao seguinte
    uni_atual = None
    for k, el in enumerate(mod.elementos):
        p = A.P[k]
        if p[0]:
            el.curva = _curva(A, int(p[0]), el, u)
        if p[1]:
            el.rigido = _v(A.tabela(1, int(p[1]))[0]) * u["F"]
        if p[3]:
            mod.restricoes += _restricoes(A, int(p[3]), u, tags)
        if p[10]:
            mod.intersecoes += _intersecoes(A, int(p[10]), u)
        if p[9]:
            mod.admissiveis.setdefault(int(p[9]), _admissivel(A, int(p[9]), u))
        el.aloc_ptr = int(p[9])
        if p[17]:
            w = A.tabela(17, int(p[17]))
            od2 = float(w[0]) * u["D"] if not _vazio(w[0]) else 0.0
            if _od_padrao(od2):
                prox = next((x for x in mod.elementos[k + 1:k + 2] if x.de == el.para), el)
                el.redutor = {"od2": od2, "t2": _v(w[1]) * u["t"] if not _vazio(w[1]) else prox.t,
                              "alfa": None if _vazio(w[2]) or not w[2] else float(w[2])}
            elif od2 > 0:                         # (PCFInterface: registro com 8,18 / 25 — layout que não conhecemos)
                warnings.warn(f".C2: redução {el.de}–{el.para} com Ø2 {od2:.1f} mm fora da B36.10 — não lida "
                              "(fica tubo reto); confira no CAESAR")
        if p[6]:
            uni_atual = _uniforme(A.tabela(6, int(p[6])), uni_campos, u)
        if uni_atual is not None:                 # sem ponteiro: herda do elemento anterior (como o CAESAR)
            el.uniforme = list(uni_atual)
    ignorados = [nome for s, nome in ((4, "deslocamentos impostos"), (5, "forças/momentos"),
                                      (8, "offsets")) if A.cont[s]]
    if ignorados:
        warnings.warn(f".C2 com {', '.join(ignorados)}: tabela ainda não decodificada — NÃO lidos; abra o "
                      "MC_INPUT.TXT ou o .CII do mesmo job para tê-los")
    atual = 0
    for el in mod.elementos:                      # ALLOW_PTR só aparece onde muda (como no leitor_entrada)
        atual = el.aloc_ptr or atual
        el.aloc_ptr = atual
    if "._J" in arq:
        mod.casos = ler_casos(arq["._J"])
    return mod
