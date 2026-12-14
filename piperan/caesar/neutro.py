"""Leitura e edição do arquivo neutro do CAESAR II (.CII, texto) — formato visto no CAESAR v14 (Iecho.exe).

Seções "#$ NOME"; números reais em campos de 13 colunas ("%13.6E") depois de 2 espaços.
ELEMENTS: cada elemento = 9 linhas de reais (53 valores) + linhas de inteiros/nomes. Campos usados:
  [0] FROM  [1] TO  [2] DX  [3] DY  [4] DZ  [5] diâmetro externo
  [6] parede  [7] isolamento  [8] corrosão  [9] T1  [10] T2  [11] T3  [12..17] T4..T9
  [18] P1  [19] P2  [20..26] P3..P9 ...  [31] massa esp. do fluido (kg/cm³)  [35] P hidrostática
RESTRANT: blocos de 6 restrições; cada restrição = 2 linhas de reais + linha de tag + linha extra:
  [0] nó  [1] tipo (1 ANC, 2 X, 3 Y, 4 Z, 14 +Y)  [2] rigidez  [3] folga  [4] atrito  [5] cnode  [6..8] cossenos
COORDS: nº de pontos iniciais e "nó x y z" de cada um (x = E, y = EL, z = −N quando veio do PCF).
"""
import re

import numpy as np

RE_REAL = re.compile(r"^\s*-?\d\.\d{6}E[+-]\d{2}")
TIPO = {"ANC": 1, "X": 2, "Y": 3, "Z": 4, "+Y": 14}


def reais(linha):
    s = linha.rstrip("\n")
    return [float(s[k:k + 13]) for k in range(2, len(s.rstrip()), 13)]


def linha_reais(vals):
    return "  " + "".join(f"{v:13.6E}" for v in vals)


def linha_inteiros(vals):
    """inteiros como o Iecho grava: 1º campo com 15 colunas, os demais com 13 (largura fixa — com 15 em todos o
    Iecho se perde: "Error processing SIF&TEES section", 3/dez)"""
    return "".join(f"{v:15d}" if q == 0 else f"{v:13d}" for q, v in enumerate(vals))


class Neutro:
    def __init__(self, caminho):
        self.caminho = caminho
        self.L = open(caminho, encoding="latin1").read().splitlines()

    def secao(self, nome):
        i = next(k for k, l in enumerate(self.L) if l.startswith("#$ " + nome))
        j = next((k for k in range(i + 1, len(self.L)) if self.L[k].startswith("#$")), len(self.L))
        return i + 1, j

    # ---------------- elementos
    def elementos(self):
        """[(índice da 1ª linha real, [53 valores], nome da linha ou None)]"""
        i, j = self.secao("ELEMENTS")
        out, k = [], i
        while k < j:
            if RE_REAL.match(self.L[k]):
                vals = sum((reais(self.L[k + q]) for q in range(9)), [])
                nome = None
                m = k + 9
                while m < j and not RE_REAL.match(self.L[m]):
                    t = self.L[m].strip().split(None, 1)
                    if len(t) == 2 and t[0].isdigit() and not t[1].replace(" ", "").lstrip("-").isdigit():
                        nome = nome or t[1]
                    m += 1
                out.append((k, vals, nome))
                k = m
            else:
                k += 1
        return out

    def ponteiros(self, k_elem):
        """15 ponteiros de dados auxiliares do elemento (1-based; 0 = nenhum):
        [0] BEND [1] RIGID [2] EXPJT [3] RESTRANT [4] DISPLMNT [5] FORCMNT [6] UNIFORM [7] WIND [8] OFFSETS
        [9] ALLOWBLS [10] SIF&TEES [11] ? [12] REDUCERS [13] FLANGES [14] EQUIPMNT (cii_layout.py) — as 3 últimas linhas de
        inteiros do elemento (6 + 6 + 3)."""
        j = self.secao("ELEMENTS")[1]
        m = k_elem + 9
        ints = []
        while m < j and not RE_REAL.match(self.L[m]):
            t = self.L[m].split()
            if t and all(x.lstrip("-").isdigit() for x in t): ints.append([int(x) for x in t])
            m += 1
        bloco = [x for x in ints if len(x) in (6, 3)][-3:]
        return sum(bloco, []) if len(bloco) == 3 else [0] * 15

    def curvas(self):
        """[(índice do elemento, raio, [(nó, ângulo)...])] — ângulo −2,0202 = 'M' (meio da curva)"""
        i, j = self.secao("BEND")
        recs = [sum((reais(self.L[i + 3 * b + q]) for q in range(3)), []) for b in range((j - i) // 3)]
        out = []
        for e, (k, v, _) in enumerate(self.elementos()):
            pb = self.ponteiros(k)[0]
            if pb and pb <= len(recs):
                r = recs[pb - 1]
                pares = [(int(r[q + 1]), r[q]) for q in (2, 4, 6) if q + 1 < len(r) and r[q + 1] > 0]
                out.append((e, r[0], pares))
        return out

    def coordenadas_reais(self):
        """coordenadas FÍSICAS dos nós: nas curvas, o nó TO fica na tangência de saída (não no vértice), o nó de
        ângulo 0 na tangência de entrada e o 'M' no meio do arco (somar DX/DY/DZ dá o VÉRTICE das tangentes)"""
        P = self.coordenadas()
        els = self.elementos()
        reais_ = dict(P)
        for e, R, pares in self.curvas():
            v = els[e][1]; a, b = int(v[0]), int(v[1])
            if a not in P or b not in P: continue
            C = P[b]                                            # vértice
            u_in = np.array(v[2:5]); u_in = u_in / (np.linalg.norm(u_in) or 1)
            prox = next((x[1] for x in els[e + 1:] if int(x[1][0]) == b), None)
            if prox is None: continue
            u_out = np.array(prox[2:5]); u_out = u_out / (np.linalg.norm(u_out) or 1)
            th = np.arccos(np.clip(u_in @ u_out, -1, 1))
            if th < 1e-6: continue
            T = R * np.tan(th / 2)
            ini, fim = C - u_in * T, C + u_out * T
            reais_[b] = fim
            centro = ini + R * (u_out - u_in * (u_in @ u_out)) / (np.linalg.norm(u_out - u_in * (u_in @ u_out)) or 1)
            for no, ang in pares:
                if abs(ang) < 1e-6: reais_[no] = ini
                elif abs(ang + 2.0202) < 1e-3:                  # 'M'
                    m = (ini + fim) / 2 - centro
                    reais_[no] = centro + R * m / (np.linalg.norm(m) or 1)
        return reais_

    def definir(self, k_elem, campo, valor):
        """altera o campo (0..52) do elemento que começa na linha k_elem"""
        lin, col = k_elem + (campo // 6), campo % 6
        v = reais(self.L[lin]); v[col] = valor
        self.L[lin] = linha_reais(v)

    def coordenadas(self):
        """nó -> (x, y, z) percorrendo os elementos a partir dos pontos do COORDS"""
        i, j = self.secao("COORDS")
        P = {}
        for l in self.L[i + 1:j]:
            # "             10 1.286450E+05 4.947200E+04-1.387500E+04": o sinal cola no número anterior
            m = re.match(r"^\s*(\d+)((?:\s*-?\d\.\d+E[+-]\d+){3})\s*$", l)
            if m:
                P[int(m[1])] = np.array([float(x) for x in re.findall(r"-?\d\.\d+E[+-]\d+", m[2])])
        els = [(int(v[0]), int(v[1]), np.array(v[2:5])) for _, v, _ in self.elementos()]
        # propaga pela CONECTIVIDADE nos dois sentidos (um elemento pode começar num nó definido só mais adiante no
        # arquivo — regressão: o cálculo sequencial deslocava esses trechos no projeto com vários isométricos)
        mudou = True
        while mudou:
            mudou = False
            for a, b, d in els:
                if a in P and b not in P:
                    P[b] = P[a] + d; mudou = True
                elif b in P and a not in P:
                    P[a] = P[b] - d; mudou = True
        # o que sobrar sem ligação a nenhum ponto conhecido: continua do anterior (convenção do CAESAR)
        ultimo = None
        for a, b, d in els:
            if a not in P:
                P[a] = P[ultimo] if ultimo in P else np.zeros(3)
                P[b] = P[a] + d
            ultimo = b
        return P

    # ---------------- restrições
    def restricoes(self):
        """[(índice da 1ª linha, nó, tipo, folga, atrito, cossenos, tag)] — inclusive posições vazias (nó 0)"""
        i, j = self.secao("RESTRANT")
        out, k = [], i
        while k + 3 < j + 1 and k < j:
            a, b = reais(self.L[k]), reais(self.L[k + 1])
            tag = self.L[k + 2].strip().split(None, 1)
            out.append((k, int(a[0]), int(a[1]), a[3], a[4], b, tag[1] if len(tag) == 2 else ""))
            k += 4
        return out

    def escrever_restricao(self, k, no, tipo, folga=0.0, atrito=0.0, cos=(0, 0, 0), tag="", rigidez=1.751268e12):
        self.L[k] = linha_reais([no, tipo, rigidez if no else 0.0, folga, atrito, 0.0])
        self.L[k + 1] = linha_reais(list(cos))
        self.L[k + 2] = f"{len(tag):12d} {tag}" if tag else f"{0:12d} "
        self.L[k + 3] = f"{0:12d} "

    # ---------------- tês (SIF&TEES)
    TIPO_TE = {1: "reforçado", 2: "fabricado sem reforço", 3: "tê forjado (ASME B16.9)", 4: "sweepolet",
               5: "weldolet", 6: "extrudado"}

    def tes(self):
        """[(linha, nó, tipo)] das intersecções: SIF&TEES em posições de 7 linhas (a 1ª linha começa com nó e tipo;
        1 forjado/reforçado… ver TIPO_TE). O PCFInterface põe 3 no TEE do PCF (SKEY TEBW) e 2 onde 3 tubos se
        encontram SEM TEE (ligação sem tê) — visto no caso A (30/nov)."""
        i, j = self.secao("SIF&TEES")
        out = []
        for k in range(i, j, 7):
            v = reais(self.L[k])
            if v and v[0]: out.append((k, int(v[0]), int(v[1])))
        return out

    def definir_te(self, k, tipo):
        v = reais(self.L[k]); v[1] = float(tipo); self.L[k] = linha_reais(v)

    # ---------------- cargas uniformes (UNIFORM): aceleração em G e vento como força por comprimento
    def definir_uniformes(self, por_elemento):
        """por_elemento = {índice do elemento na lista elementos(): [(x, y, z, em_g), ...] até 9 vetores U1..U9}.
        Formato visto no modelo do caso C (3/dez): cada bloco = 9 × (x, y, z, indicador G) = 36 reais em 6 linhas;
        o ponteiro UNIFORM é o 1º inteiro da penúltima linha de ponteiros do elemento; a contagem de blocos é o 1º
        inteiro da 3ª linha do CONTROL. Unidade sem G: a do UNITS (N/cm no SI-mm). Substitui o que houver."""
        els = self.elementos()
        i, j = self.secao("UNIFORM")
        blocos = []
        for e, vets in sorted(por_elemento.items()):
            vals = []
            for v in list(vets)[:9]:
                vals += [float(v[0]), float(v[1]), float(v[2]), 1.0 if v[3] else 0.0]
            vals += [0.0] * (36 - len(vals))
            blocos.append((e, [linha_reais(vals[q:q + 6]) for q in range(0, 36, 6)]))
        self.L[i:j] = [l for _, ls in blocos for l in ls]
        idx = {e: n + 1 for n, (e, _) in enumerate(blocos)}
        els = self.elementos()                            # índices de linha mudaram (ELEMENTS vem antes? não: depois)
        jE = self.secao("ELEMENTS")[1]
        for e, (k, _, _) in enumerate(els):
            m, linhas = k + 9, []
            while m < jE and not RE_REAL.match(self.L[m]):
                t = self.L[m].split()
                if t and all(x.lstrip("-").isdigit() for x in t) and len(t) in (6, 3): linhas.append(m)
                m += 1
            if len(linhas) < 3: continue
            lp = linhas[-2]
            ints = [int(x) for x in self.L[lp].split()]
            ints[0] = idx.get(e, 0)
            self.L[lp] = linha_inteiros(ints)
        c, _ = self.secao("CONTROL")
        ints = [int(x) for x in self.L[c + 2].split()]
        ints[0] = len(blocos)
        self.L[c + 2] = linha_inteiros(ints)

    def uniformes(self):
        """{índice do elemento: [(x, y, z, em_g) × 9]} — leitura do que definir_uniformes grava"""
        i, j = self.secao("UNIFORM")
        recs = [sum((reais(self.L[i + 6 * b + q]) for q in range(6)), []) for b in range((j - i) // 6)]
        out = {}
        for e, (k, _, _) in enumerate(self.elementos()):
            pu = self.ponteiros(k)[6]
            if pu and pu <= len(recs):
                r = recs[pu - 1]
                out[e] = [tuple(r[q:q + 3]) + (bool(r[q + 3]),) for q in range(0, 36, 4)]
        return out

    def salvar(self, caminho=None):
        open(caminho or self.caminho, "w", encoding="latin1", newline="\r\n").write("\n".join(self.L) + "\n")
