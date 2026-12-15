"""Análise estática da tubulação, caso a caso, como o CAESAR II.

Casos BÁSICOS (soma de cargas): "W+T1+P1", "WW+HP", "W", ... — componentes:
  W   peso (tubo + isolamento + fluido + rígidos)      WW  peso com água (teste hidrostático)
  Tn  dilatação térmica até a temperatura n           Pn / HP  pressão (só tensão: sem efeito Bourdon)
  Un  carga uniforme n    Fn  forças/momentos concentrados n    Dn  deslocamentos impostos n (o grau de liberdade
      com deslocamento informado fica preso em todos os casos e anda o valor de Dn nos casos que têm Dn — como o CAESAR)
  H   cargas a frio dos suportes de MOLA (a rigidez da mola vale em todos os casos; a pré-carga só com H)
Junta de expansão: rigidez própria (elementos.rigidez_junta), sem peso; com ID efetivo, o empuxo P·π·ID²/4 afasta
os dois nós nos casos com pressão.
Restrições: ANC (6 GL), X/Y/Z (bidirecionais, com folga opcional), +X/−X/+Y/−Y/+Z/−Z (unidirecionais),
RX/RY/RZ, GUI (guia: ⟂ ao tubo na horizontal) e LIM (batente axial); rigidez rígida = 1,751268E12 N/cm (padrão do CAESAR); atrito de Coulomb nas translacionais com μ.
Não linear (unidirecional, folga, atrito): iteração por estados — ativa/inativa, adere/escorrega — até nada mudar.
Casos COMBINADOS "L2-L6": diferença algébrica (deslocamentos e esforços) — feito em casos.py.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from . import materiais
from .elementos import Secao, engaste_distribuida, engaste_termico, rigidez, rigidez_junta
from .malha import Malha, montar, pedacos_soltos, peso_linear
from .modelo import Modelo, parcelas

K_RIGIDO = 1.751268e12 * 0.1     # N/mm (CAESAR: 1,0E12 lb/in)
K_RIGIDO_ROT = 1.0e12 * 4.4482216152605 * 25.4 * 180 / 3.141592653589793   # N·mm/rad (CAESAR: 1,0E12 in·lb/grau)
K_ATRITO = 1.751268e5            # N/mm: rigidez de aderência (atrito) — ordem de grandeza do padrão do CAESAR
TOL_F = 0.01                     # N: força mínima para soltar um apoio ativo (evita alternar com carga ~0)
TOL_X = 1e-5                     # mm: penetração mínima para ativar um apoio solto
MAX_ITER = 1000

EIXOS = {"X": 0, "Y": 1, "Z": 2}


@dataclass
class Mola:
    no: int
    d: np.ndarray            # direção unitária (translação ou rotação)
    rot: bool
    k: float
    sentido: int = 0         # 0 bidirecional; +1 só empurra em +d (ex. +Y: apoio por baixo)
    folga: float = 0.0
    mu: float = 0.0
    ref: object = None       # Restricao de origem
    no2: int = 0             # CNODE: a mola liga no ↔ no2 (trabalha com o deslocamento relativo); 0 = presa ao chão
    alvo: float = 0.0        # deslocamento imposto no caso (Dn), ao longo de d
    pre: float = 0.0         # mola: pré-carga do caso (H), força no tubo ao longo de d
    # estado
    ativa: bool = True
    lado: int = 0            # bidirecional com folga: +1/−1 lado em contato
    s: np.ndarray = field(default_factory=lambda: np.zeros(3))   # aderido: posição tangencial de ancoragem do atrito
    ft_sol: np.ndarray = field(default_factory=lambda: np.zeros(3))   # força de atrito no tubo na última solução
    rh: object = None        # sentido do escorregamento na iteração anterior (None = aderido)
    N: float = 0.0           # força normal da última solução (o atrito usa a da iteração anterior)
    congelada: bool = False  # Alt-SUS: estado do OPE, apoiada onde está (a folga fechada é efeito térmico, não entra)

    def deslocar(self) -> float:
        """posição (ao longo de d) onde a mola segura o tubo: folga do lado em contato + deslocamento imposto"""
        folga = 0.0 if self.congelada else self.folga * (self.lado if self.sentido == 0 else -1)
        return folga + self.alvo


@dataclass
class Resultado:
    caso: str
    u: dict = field(default_factory=dict)             # nó -> (6,) deslocamentos (mm, rad)
    esforcos: list = field(default_factory=list)      # por trecho: (12,) forças dos nós sobre o elemento (global)
    reacoes: dict = field(default_factory=dict)       # índice da restrição -> (6,) força/momento NO tubo (global)
    iteracoes: int = 0
    estados: list = field(default_factory=list)       # estado das molas no fim (para Alt-SUS)
    avisos: list = field(default_factory=list)


def _molas(mod: Modelo) -> list:
    out = []
    for r in mod.restricoes:
        if r.tipo == "MOLA":                               # suporte de mola: rigidez k vertical (0 = carga constante)
            out.append(Mola(r.no, np.array([0.0, 1.0, 0.0]), False, float(r.rigidez or 0.0), ref=r, no2=r.cnode))
            continue
        rigida = not r.rigidez or r.rigidez >= 0.999 * K_RIGIDO       # leitores dão None ou o valor padrão do CAESAR
        k = K_RIGIDO if rigida else r.rigidez
        k_rot = K_RIGIDO_ROT if rigida else r.rigidez
        cos = np.array(r.cos, float)
        if r.tipo == "ANC":
            if r.desloc and any(r.desloc):                  # a mesma lista iria para os 6 graus (1 mm vira 1 rad)
                raise ValueError(f"ANC no nó {r.no} com deslocamento imposto: informe por grau de liberdade "
                                 "(X, Y, Z, RX, RY, RZ)")
            for q in range(6):
                d = np.zeros(3); d[q % 3] = 1.0
                out.append(Mola(r.no, d, q >= 3, k_rot if q >= 3 else k, ref=r, no2=r.cnode))
            continue
        if r.tipo in ("GUI", "LIM"):                      # guia (⟂ ao tubo, horizontal) / batente axial: direção
            if np.linalg.norm(cos) < 1e-9:              # calculada do eixo do tubo (projeto.preparar)
                raise ValueError(f"restrição {r.tipo} no nó {r.no}: direção não calculada")
            out.append(Mola(r.no, cos / np.linalg.norm(cos), False, k, 0, r.folga, r.atrito, ref=r, no2=r.cnode))
            continue
        tipo = r.tipo
        sentido = 0
        if tipo[0] in "+-" and tipo[1:] in EIXOS:
            sentido, tipo = (1 if tipo[0] == "+" else -1), tipo[1:]
        rot = tipo.startswith("R") and tipo[1:] in EIXOS
        eixo = tipo[1:] if rot else tipo
        if eixo not in EIXOS:
            raise ValueError(f"restrição {r.tipo} no nó {r.no}: tipo não suportado")
        d = np.zeros(3); d[EIXOS[eixo]] = 1.0
        if np.linalg.norm(cos) > 1e-9 and not rot:
            d = cos / np.linalg.norm(cos)
            if sentido < 0:
                d, sentido = -d, 1
        elif sentido < 0:
            d, sentido = -d, 1
        out.append(Mola(r.no, d, rot, k_rot if rot else k, sentido, r.folga, r.atrito if not rot else 0.0, ref=r,
                        no2=r.cnode))
    return out


class Analise:
    """monta uma vez a rigidez dos trechos; roda quantos casos básicos quiser"""

    def __init__(self, mod: Modelo):
        self.mod = mod
        self.malha: Malha = montar(mod)
        for e in mod.elementos:                         # o motor recusa sozinho (não só o Verificar da tela); o reto
            if np.linalg.norm(e.d) < 1e-6 and not e.junta:   # que sobra após a curva pode ser zero (como o CAESAR)
                raise ValueError(f"elemento {e.de}→{e.para}: comprimento zero (informe ΔX, ΔY ou ΔZ)")
        for g in pedacos_soltos(self.malha, mod.restricoes):
            raise ValueError(f"trecho sem nenhuma restrição (fica solto no espaço): nós {g[:8]}"
                             f"{'…' if len(g) > 8 else ''}")
        self.nos = sorted(self.malha.pos)
        self.idx = {n: i for i, n in enumerate(self.nos)}
        self.n = 6 * len(self.nos)
        for r in mod.restricoes:
            if r.cnode and (r.cnode not in self.idx or r.cnode == r.no):
                raise ValueError(f"restrição {r.tipo} no nó {r.no}: CNODE {r.cnode} inválido (nó inexistente ou o próprio nó)")
        self.el = []
        K = np.zeros((self.n, self.n))
        for t in self.malha.trechos:
            sec = Secao(t.el.od, t.el.t)
            if t.el.junta:
                j = t.el.junta
                ks = [j.get(c) or (K_RIGIDO_ROT if c in ("kb", "kr") else K_RIGIDO) for c in ("ka", "kt", "kb", "kr")]
                Ke, Kbb, C = rigidez_junta(t.geo, t.eixo, *ks)
            else:
                Ke, Kbb, C = rigidez(t.geo, t.el.E, t.el.nu, sec, t.k_flex, t.fator)
            g = self._gl(t.a, t.b)
            K[np.ix_(g, g)] += Ke
            self.el.append((Ke, Kbb, C, g))
        self.K = K
        from .projeto import direcoes_guias
        if any(r.tipo in ("GUI", "LIM") and not any(r.cos) for r in mod.restricoes):
            direcoes_guias(mod)                         # rodar sem o Verificar: a direção sai do eixo do tubo
        self.molas_base = _molas(mod)

    def _gl(self, a, b):
        ia, ib = 6 * self.idx[a], 6 * self.idx[b]
        return list(range(ia, ia + 6)) + list(range(ib, ib + 6))

    # ------------------------------------------------------------------ cargas
    def engastes(self, definicao: str):
        """(12,) reações de engastamento por trecho para a soma de cargas do caso"""
        R = [np.zeros(12) for _ in self.malha.trechos]
        for c, p in parcelas(definicao):
            for i, t in enumerate(self.malha.trechos):
                Ke, Kbb, C, _ = self.el[i]
                if t.el.junta and p[0] in "WU":
                    continue                                # junta: sem peso nem carga distribuída
                if p in ("W", "WNC", "WW"):
                    q = c * self._peso(t, agua=(p == "WW"), fluido=(p != "WNC"))
                    R[i] += engaste_distribuida(t.geo, Kbb, C, [0.0, -q, 0.0])
                elif p[0] == "T" and p[1:].isdigit():
                    T = t.el.T[int(p[1:]) - 1]
                    if T:
                        eps = materiais.deformacao_termica(t.el.material, T, self.mod.t_ambiente, t.el.material_no or None)
                        R[i] += engaste_termico(t.geo, Ke, c * eps)
                elif (p[0] == "P" and p[1:].isdigit()) or p == "HP":
                    eps = self._bourdon(t, p)
                    if eps:
                        R[i] += engaste_termico(t.geo, Ke, c * eps)
                    j = t.el.junta                          # pressão: só nas tensões (sem Bourdon), menos o empuxo
                    if j and j.get("id_ef"):                # da junta, que afasta os dois nós
                        P = t.el.P_hidro if p == "HP" else t.el.P[int(p[1:]) - 1]
                        f = c * P * np.pi / 4 * j["id_ef"] ** 2 * np.asarray(t.eixo, float)
                        R[i][0:3] += f
                        R[i][6:9] -= f
                elif p == "H":
                    pass                                    # pré-carga das molas: nos nós (rodar)
                elif p[0] in "FD" and p[1:].isdigit():
                    pass                                    # forças e deslocamentos: nos nós (rodar)
                elif p[0] == "U" and p[1:].isdigit():
                    U = t.el.uniforme[int(p[1:]) - 1]
                    if U is not None:
                        vetor, em_g = U
                        q = np.asarray(vetor, float) * (self._peso(t) if em_g else 1.0)
                        R[i] += engaste_distribuida(t.geo, Kbb, C, c * q)
                else:
                    raise ValueError(f"carga {p!r} não suportada ainda")
        return R

    def _bourdon(self, t, p):
        """alongamento axial pela pressão (efeito Bourdon, só translação), tubo de extremidade fechada (Lamé):
        ε = P·ri²·(1 − 2ν) / (E·(ro² − ri²)). O CAESAR aplica no FRP (material 20) — conferido no caso com FRP:
        ε = 1,13 × 10⁻³ a 3 617 kPa. Aço: só com mod.bourdon = "todos" (Special Execution Parameters do CAESAR)."""
        modo = getattr(self.mod, "bourdon", "frp")
        el = t.el
        if el.rigido is not None or el.junta or not modo or (
                modo == "frp" and not materiais.e_frp(el.material, el.material_no or None)):
            return 0.0
        P = el.P_hidro if p == "HP" else el.P[int(p[1:]) - 1]
        if not P or not el.E:
            return 0.0
        ro = el.od / 2
        ri = ro - el.t
        return P * ri ** 2 * (1 - 2 * el.nu) / (el.E * (ro ** 2 - ri ** 2))

    def _peso(self, t, agua=False, fluido=True):
        Lr = _comprimento_rigido(self.malha, t.indice) if t.el.rigido is not None else t.geo.L
        return peso_linear(t.el, Lr, agua=agua, fluido=fluido)

    # ------------------------------------------------------------------ solução
    def rodar(self, definicao: str, estados=None, max_iter=MAX_ITER, atrito=1.0) -> Resultado:
        """atrito = multiplicador do coeficiente de atrito de todos os apoios no caso (CAESAR "Friction Mult.")"""
        R = self.engastes(definicao)
        F = np.zeros(self.n)
        for (_, _, _, g), r in zip(self.el, R):
            F[g] -= r
        molas = [Mola(**{k: getattr(m, k) for k in ("no", "d", "rot", "k", "sentido", "folga", "mu", "ref",
                                                          "no2")})
                 for m in self.molas_base]
        for m in molas:
            m.mu *= atrito
        for c, p in parcelas(definicao):
            if p == "H":
                for m in molas:
                    if m.ref.tipo == "MOLA" and m.ref.carga_fria:
                        m.pre += c * m.ref.carga_fria
                        F[6 * self.idx[m.no] + 1] += c * m.ref.carga_fria
                        if m.no2:
                            F[6 * self.idx[m.no2] + 1] -= c * m.ref.carga_fria
                continue
            if p[0] not in "FD" or not p[1:].isdigit():
                continue
            j = int(p[1:]) - 1
            if p[0] == "F":
                for no, vets in self.mod.forcas.items():
                    v = vets[j] if j < len(vets) else None
                    if v is not None and no in self.idx:
                        F[6 * self.idx[no]:6 * self.idx[no] + 6] += c * np.asarray(v, float)
            else:
                for m in molas:
                    dl = getattr(m.ref, "desloc", None)
                    if dl and j < len(dl) and dl[j]:
                        m.alvo += c * dl[j]
        fixo = estados is not None
        if fixo:
            for m, (ativa, lado) in zip(molas, estados):       # Alt-SUS: contato/folga congelados no estado do OPE;
                m.ativa, m.lado, m.congelada = ativa, lado, True   # o atrito continua (o CAESAR roda o Alt-SUS com o
                if ativa and m.mu > 0:                             # multiplicador do caso — saída do caso_a conferida)
                    m.s = np.zeros(3)
        else:
            for m in molas:
                m.ativa, m.congelada = m.folga == 0.0, False
        res = Resultado(definicao)
        u = None
        for it in range(1, max_iter + 1):
            K = self.K.copy()
            Ft = F.copy()
            for m in molas:
                if m.ativa:
                    self._somar(K, Ft, m, m.k * np.outer(m.d, m.d), m.k * m.deslocar() * m.d)
                    if m.mu > 0:
                        self._somar(K, Ft, m, *self._atrito_linear(m, None if u is None else self._rel(m, u)))
            u_ant, u = u, np.linalg.solve(K, Ft)
            mudou = self._atualizar(molas, u, it, so_atrito=fixo)
            for m in molas:                              # N da solução nova (atrito: N defasado uma iteração)
                if m.ativa and m.mu > 0:
                    m.N = self._normal(m, u)
            res.iteracoes = it
            if not mudou and u_ant is not None and self._parado(molas, u, u_ant):
                break
        else:
            res.avisos.append(f"não convergiu em {max_iter} iterações")
        for m in molas:                                  # força de atrito da solução final (≤ μN exatamente)
            m.ft_sol = self._forca_atrito(m, u)
        self._resultado(res, u, R, molas)
        return res

    def _blocos(self, m):
        a = 6 * self.idx[m.no] + (3 if m.rot else 0)
        b = 6 * self.idx[m.no2] + (3 if m.rot else 0) if m.no2 else None
        return a, b

    def _rel(self, m, u):
        """deslocamento (3) do nó da mola relativo ao CNODE (ou ao chão)"""
        a, b = self._blocos(m)
        return u[a:a + 3] - u[b:b + 3] if b is not None else u[a:a + 3]

    def _somar(self, K, Ft, m, Kb, fb):
        """mola entre no e no2 (ou o chão): rigidez Kb (3×3) no relativo, força fb no nó (−fb no CNODE)"""
        a, b = self._blocos(m)
        K[a:a + 3, a:a + 3] += Kb
        Ft[a:a + 3] += fb
        if b is not None:
            K[b:b + 3, b:b + 3] += Kb
            K[a:a + 3, b:b + 3] -= Kb
            K[b:b + 3, a:a + 3] -= Kb
            Ft[b:b + 3] -= fb

    # ------------------------------------------------------------------ atrito (Coulomb, como o CAESAR)
    # Aderido: mola tangencial K_ATRITO ancorada em s (onde o contato começou). Escorregando (K_A·|r| > μN, r = u_t − s):
    # força −μN·r̂ e a tangente consistente (μN/|r|)(P_t − r̂r̂ᵀ) na rigidez → Newton, poucas iterações. Antes (até
    # 15/dez) a âncora s andava um pouco por iteração (ponto fixo com a rigidez de aderência): ~K_tubo/K_A por passo,
    # milhares de iterações e modelos que não convergiam (testes/test_verificacao_geral.py).
    def _atrito_linear(self, m, u3):
        """(K 3×3, F 3) do atrito no nó, linearizado em u3 (None = 1ª iteração: aderido)"""
        P = np.eye(3) - np.outer(m.d, m.d)
        if u3 is None:
            return K_ATRITO * P, K_ATRITO * (P @ m.s)
        r = P @ (u3 - m.s)
        lim = m.mu * m.N
        nr = float(np.linalg.norm(r))
        if K_ATRITO * nr <= lim or nr < 1e-12:
            m.rh = None
            return K_ATRITO * P, K_ATRITO * (P @ m.s)
        rh = r / nr
        if m.rh is not None and float(rh @ m.rh) < 0:   # escorregamento inverteu de sentido: a solução está
            m.rh = None                                  # entre os dois → passo com aderência (preditor elástico)
            return K_ATRITO * P, K_ATRITO * (P @ m.s)
        m.rh = rh
        Kt = (lim / nr) * (P - np.outer(rh, rh))
        return Kt, -lim * rh + Kt @ u3

    def _normal(self, m, u):
        x = float(m.d @ self._rel(m, u))
        return abs(m.k * (x - m.deslocar() + m.alvo))

    def _parado(self, molas, u, u_ant) -> bool:
        """convergiu: os deslocamentos não mudam mais (1e-9 do maior)"""
        du = float(np.abs(u - u_ant).max())
        return du <= 1e-9 * max(float(np.abs(u).max()), 1.0) + 1e-9

    def _atualizar(self, molas, u, it=0, so_atrito=False) -> bool:
        """so_atrito: estados de contato fixos (Alt-SUS) — só o atrito (adere/escorrega) é atualizado"""
        mudou = False
        for m in molas:
            v = self._rel(m, u)
            x = float(m.d @ v)
            if so_atrito:
                pass
            elif m.sentido:                                    # unidirecional: contato quando x ≤ −folga
                f = -m.k * (x + m.folga) if m.ativa else 0.0   # força no tubo ao longo de +d
                if m.ativa and f < -TOL_F:
                    m.ativa = False; mudou = True
                elif not m.ativa and x < -m.folga - TOL_X:
                    m.ativa = True; mudou = True
                    m.s = v - x * m.d                      # atrito começa na posição do contato
            elif m.folga > 0:
                lado = 1 if x > m.folga + TOL_X else (-1 if x < -m.folga - TOL_X else 0)
                if m.ativa:
                    pen = (x - m.lado * m.folga) * m.lado
                    if pen * m.k < -TOL_F:                           # voltou para dentro da folga
                        m.ativa, m.lado = False, 0; mudou = True
                elif lado:
                    m.ativa, m.lado = True, lado; mudou = True
                    m.s = v - x * m.d
            if not m.ativa:
                m.s = np.zeros(3)
        return mudou

    def _forca_atrito(self, m, u):
        """força de atrito no tubo na solução u: aderido −K_A·r, escorregando −μN·r̂ (nunca passa de μN)"""
        if not (m.ativa and m.mu > 0):
            return np.zeros(3)
        r = (np.eye(3) - np.outer(m.d, m.d)) @ (self._rel(m, u) - m.s)
        f = -K_ATRITO * r
        lim = m.mu * self._normal(m, u)
        n = float(np.linalg.norm(f))
        return f * (lim / n) if n > lim else f

    def _resultado(self, res, u, R, molas):
        for n in self.nos:
            i = 6 * self.idx[n]
            res.u[n] = u[i:i + 6].copy()
        for (Ke, _, _, g), r in zip(self.el, R):
            res.esforcos.append(Ke @ u[g] + r)
        rest = {id(r): k for k, r in enumerate(self.mod.restricoes)}
        for m in molas:
            k = rest[id(m.ref)]
            reac = res.reacoes.setdefault(k, np.zeros(6))
            if not m.ativa:
                continue
            x = float(m.d @ self._rel(m, u))
            deslocar = m.deslocar()
            f = -m.k * (x - deslocar) * m.d + (m.ft_sol if m.mu > 0 else 0.0) + m.pre * m.d
            reac[3 if m.rot else 0:6 if m.rot else 3] += f
        res.estados = [(m.ativa, m.lado) for m in molas]


def _comprimento_rigido(malha, indice):
    return sum(t.geo.L for t in malha.trechos if t.indice == indice)
