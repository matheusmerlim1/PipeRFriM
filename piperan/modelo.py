"""Modelo de tubulação (convenção do CAESAR II): elementos FROM→TO com ΔX/ΔY/ΔZ, Y para cima, propriedades por
elemento, curvas no nó TO, rígidos, restrições, SIF/tês e casos de carga.

Unidades INTERNAS (todo o programa): mm, N, MPa (= N/mm²), kg/mm³, °C. Os leitores convertem do arquivo.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

import numpy as np

G = 9.80665  # m/s² (peso = massa · G; kg/mm³ · mm² · G = N/mm ÷ 1)


@dataclass
class Curva:
    raio: float                                  # mm
    nos: list = field(default_factory=list)      # [(nó, ângulo em graus ou 'M')] — nós intermediários na curva
    k_fator: float | None = None                 # fator de flexibilidade dado pelo usuário (None = calcular)
    t_conexao: float | None = None               # espessura da conexão (fitting thickness), mm
    tipo: int = 0                                # 0 normal; 1 com solda de costura; 2 gomos...
    gomos: int = 0


@dataclass
class Elemento:
    de: int
    para: int
    d: np.ndarray                                # ΔX, ΔY, ΔZ (mm) — numa curva, até o VÉRTICE
    od: float
    t: float                                     # parede nominal
    t_isol: float = 0.0
    corrosao: float = 0.0
    T: list = field(default_factory=lambda: [0.0] * 9)       # °C
    P: list = field(default_factory=lambda: [0.0] * 9)       # MPa
    P_hidro: float = 0.0
    E: float = 0.0                               # módulo a frio (MPa)
    E_quente: list = field(default_factory=lambda: [0.0] * 9)
    nu: float = 0.3
    rho_tubo: float = 0.0                        # kg/mm³
    rho_isol: float = 0.0
    rho_fluido: float = 0.0
    material: str = ""
    material_no: int = 0
    tol_fabricacao: float = 0.0                  # −mill tol (%)
    curva: Curva | None = None
    rigido: float | None = None                  # peso do rígido (N); None = tubo
    redutor: dict | None = None                  # {"od2", "t2", "alfa" (graus ou None = da geometria)}: Ø/parede no PARA
    junta: dict | None = None                    # junta de expansão {"ka", "kt" N/mm; "kb", "kr" N·mm/rad; "id_ef" mm}
                                                 # (None/0 = rígido nesse sentido; id_ef = empuxo de pressão)
    uniforme: list = field(default_factory=lambda: [None] * 9)   # U1..U9: (vetor (3,), em_g) — g: × peso; senão N/mm
    aloc_ptr: int = 0
    nome: str = ""
    linha: str = ""

    @property
    def L(self) -> float:
        return float(np.linalg.norm(self.d))


_RE_PARCELA = re.compile(r"([+-]?)(\d*\.?\d*)\*?([A-Z]+\d*)")


def parcelas(definicao: str) -> list:
    """caso básico do CAESAR → [(coeficiente, carga)]: "W+T1+P1-0.3827U1-U3" → [(1,'W'), (1,'T1'), (1,'P1'),
    (-0.3827,'U1'), (-1,'U3')]"""
    txt = definicao.replace(" ", "").upper()
    out, pos = [], 0
    while pos < len(txt):
        m = _RE_PARCELA.match(txt, pos)
        if not m or m.end() == pos:
            raise ValueError(f"caso {definicao!r}: não entendi a partir de {txt[pos:]!r}")
        c = float(m[2]) if m[2] else 1.0
        out.append((-c if m[1] == "-" else c, m[3]))
        pos = m.end()
    return out


@dataclass
class Restricao:
    no: int
    tipo: str                                    # ANC, X, Y, Z, +Y, -Y, +X, ... RX, RY, RZ
    rigidez: float | None = None                 # N/mm (None = rígida)
    folga: float = 0.0                           # mm
    atrito: float = 0.0
    cnode: int = 0
    cos: tuple = (0.0, 0.0, 0.0)
    tag: str = ""
    carga_fria: float | None = None              # suporte de mola (tipo "MOLA"): carga instalada a frio (N), entra com H
    mola: str = ""                               # "projetar" (variável, o programa escolhe k), "variavel" (k e carga
                                                 # dados), "constante" (carga constante, k = 0)
    variacao: float = 0.25                       # variação de carga máxima da mola projetada (CAESAR: 25 %)
    desloc: list | None = None                   # deslocamento imposto (CAESAR "Displacements" D1..D9) neste grau de
                                                 # liberdade: mm ou rad por vetor; None no vetor = 0 (fica preso)


@dataclass
class Intersecao:
    no: int
    tipo: int                                    # CAESAR: 1 reforçado, 2 sem reforço, 3 tê forjado B16.9, 4 sweepolet,
    sif_in: float | None = None                  # 5 weldolet, 6 extrudado ...
    sif_out: float | None = None
    t_pad: float = 0.0


@dataclass
class Admissivel:
    Sc: float | None = None                      # MPa (None = do banco de materiais)
    Sh: list = field(default_factory=lambda: [None] * 9)
    f: float | None = None
    codigo: str = "B31.3"


@dataclass
class Caso:
    numero: int
    tipo: str                                    # OPE, SUS, EXP, OCC, HYD, Alt-SUS ...
    definicao: str                               # "W+T1+P1" ou "L2-L6"
    atrito: float = 1.0                          # multiplicador de atrito do caso (CAESAR "Friction Mult."; 0 = sem atrito)
    metodo: str = "ALG"                          # combinação: ALG, SCALAR, SRSS, ABS, MAX, MIN, SIGNMAX, SIGNMIN


@dataclass
class Modelo:
    elementos: list = field(default_factory=list)
    coords: dict = field(default_factory=dict)   # nó -> np.array (pontos iniciais do usuário)
    restricoes: list = field(default_factory=list)
    intersecoes: list = field(default_factory=list)
    admissiveis: dict = field(default_factory=dict)   # ptr -> {nº do caso de temperatura: Admissivel}
    casos: list = field(default_factory=list)
    forcas: dict = field(default_factory=dict)   # nó -> [None ou (6,) FX FY FZ (N) MX MY MZ (N·mm)] × 9 (F1..F9)
    nome: str = ""
    t_ambiente: float = 21.11                    # °C (70 °F, padrão do CAESAR)
    notas: str = ""                              # notas do projeto (página de título)
    incremento: int = 10                         # passo dos nós novos (Continuar)
    suportes: list = field(default_factory=list)     # suportes prontos/importados (desenho): piperan.suportes
    limite_pt: dict = field(default_factory=dict)   # {spec, et, pontos [[T °C, P MPa]]}: limite da spec (specs_locais)

    def nos(self) -> dict:
        """nó -> posição do VÉRTICE (soma de ΔX/ΔY/ΔZ a partir dos pontos iniciais), propagando pela conectividade"""
        P = {k: np.asarray(v, float) for k, v in self.coords.items()}
        els = [(e.de, e.para, e.d) for e in self.elementos]

        def propagar():
            mudou = True
            while mudou:
                mudou = False
                for a, b, d in els:
                    if a in P and b not in P:
                        P[b] = P[a] + d; mudou = True
                    elif b in P and a not in P:
                        P[a] = P[b] - d; mudou = True

        propagar()
        ultimo = None
        for a, b, d in els:                     # trecho solto (sem coordenada): começa no fim do anterior (ou 0,0,0)
            if a not in P and b not in P:
                P[a] = P[ultimo] if ultimo in P else np.zeros(3)
                propagar()                      # e o resto do trecho solto vem junto
            ultimo = b
        return P
