"""Tensões pela ASME B31.3 (como o CAESAR II calcula — conferido no caso_a, caso 7 SUS W+P2):

SUSTENTADA (SL), seção CORROÍDA (t − corrosão):
  Sa = N/A_c + P·d_c²/(D² − d_c²)       (N > 0 tração; d_c = D − 2 t_c)
  Sb = √((ii·Mi)² + (io·Mo)²) / Z_c      St = it·Mt / (2·Z_c)
  SL = √((|Sa| + Sb)² + (2·St)²)         admissível Sh
EXPANSÃO (SE, faixa entre dois estados), seção NOMINAL — eq. (17):
  SE = √((|Sa| + Sb)² + (2·St)²), Sa = ia·|ΔN|/A          admissível SA = f(1,25 Sc + 0,25 Sh) [+ (Sh − SL)]
CIRCUNFERENCIAL (informativa): P·d_c / (2 t_c).
OCASIONAL: SL + ocasional ≤ 1,33 Sh (verificação no caso OCC combinado).

SIF (Tabela D300 da B31.3-2018; o CAESAR 14 com a B31.3-2022 usa a B31J nos tês — pendente obter a norma):
  curva: h = T·R/r2², k = 1,65/h, ii = 0,9/h^(2/3), io = 0,75/h^(2/3)  (≥ 1; só nos trechos do ARCO); Nota 7 (pressão)
  tês 1–6: ver sif_te (reforçado, sem reforço, B16.9, sweepolet, weldolet, extrudado);
  io = 0,9/h^(2/3), ii = 0,75·io + 0,25 (weldolet: ii = io); SIF informado no modelo tem prioridade.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .elementos import Secao
from .malha import pressao_curva


@dataclass
class TensaoPonta:
    trecho: int
    no: int
    axial: float
    flexao: float
    torcao: float
    circ: float
    sif_in: float
    sif_out: float
    codigo: float
    admissivel: float | None = None

    @property
    def pct(self):
        return 100 * self.codigo / self.admissivel if self.admissivel else None


def sif_curva(el):
    c = el.curva
    T = c.t_conexao or el.t
    r2 = (el.od - T) / 2
    h = T * c.raio / r2 ** 2
    fs = pressao_curva(el)[1]                       # Nota 7: curva de parede fina com pressão
    return max(0.9 / h ** (2 / 3) / fs, 1.0), max(0.75 / h ** (2 / 3) / fs, 1.0)


def sif_redutor(el):
    """B31.3 Tabela D300, redução concêntrica: i = 0,5 + 0,01·α·(D2/t2)^½, entre 1,0 e 2,0 (D2/t2 da ponta menor)"""
    r = el.redutor
    od1, t1 = r.get("od1", el.od), r.get("t1", el.t)
    D2, t2 = (r["od2"], r["t2"]) if r["od2"] <= od1 else (od1, t1)
    return float(min(2.0, max(1.0, 0.5 + 0.01 * (r.get("alfa") or 0.0) * np.sqrt(D2 / t2))))


def secao_ponta(el, no, b):
    """(Ø, parede) na ponta: nas pontas de um redutor (nó do CAESAR, não auxiliar) vale a seção da ponta, como no CAESAR"""
    r = el.redutor
    if r and no > 0:
        return (r["od2"], r["t2"]) if b else (r.get("od1", el.od), r.get("t1", el.t))
    return el.od, el.t


def sif_te(tipo, el, sif_in=None, sif_out=None, t_pad=0.0):
    """(ii, io) do tê no nó (Tabela D300; T̄ e r2 do cabeçalho), para os trechos do cabeçalho e do ramal:
    1 reforçado: h = (T̄ + Tr/2)^2,5 / (T̄^1,5·r2), Tr ≤ 1,5 T̄ (sem chapa = 2, como o CAESAR); 2 sem reforço: T̄/r2;
    3 tê B16.9 e 4 inserto de contorno (sweepolet): 3,1 T̄/r2; 5 derivação soldada integralmente reforçada (weldolet):
    3,3 T̄/r2 com ii = io; 6 extrudado: (1 + rx/r2)·T̄/r2 — sem rx no modelo, rx = 0 (a favor da segurança)"""
    if sif_in and sif_out:
        return sif_in, sif_out
    T, r2 = el.t, (el.od - el.t) / 2
    if tipo == 1:
        tr = min(max(t_pad or 0.0, 0.0), 1.5 * T)
        h = (T + tr / 2) ** 2.5 / (T ** 1.5 * r2)
    else:
        h = {2: T / r2, 3: 3.1 * T / r2, 4: 3.1 * T / r2, 5: 3.3 * T / r2, 6: T / r2}.get(tipo)
    if h is None:
        return sif_in or 1.0, sif_out or 1.0
    io = max(0.9 / h ** (2 / 3), 1.0)
    ii = io if tipo == 5 else max(0.75 * io + 0.25, 1.0)
    return sif_in or ii, sif_out or io


def _eixos_ponta(trecho, na_ponta_b):
    s = trecho.geo.L if na_ponta_b else 0.0
    return trecho.geo.ponto(s)[1]                      # linhas t, n, b


class Tensoes:
    def __init__(self, analise):
        self.an = analise
        self.mod = analise.mod
        self.tes = {i.no: i for i in self.mod.intersecoes}
        self.plano_te = self._planos_tes()
        self.cabecalho = {}                                # B31.3 D300: T̄ e r2 do tubo "de mesma bitola" do tê
        for t in self.an.malha.trechos:                    # (o cabeçalho) — o mesmo SIF nas 3 pontas, também no
            for no in (t.a, t.b):                          # ramal de redução
                if no in self.tes and (no not in self.cabecalho or t.el.od > self.cabecalho[no].od):
                    self.cabecalho[no] = t.el

    def _planos_tes(self):
        """normal do plano de cada tê (cabeçalho × ramal), pelas direções dos trechos que chegam ao nó"""
        out = {}
        for no in self.tes:
            dirs = []
            for t in self.an.malha.trechos:
                if t.a == no:
                    dirs.append(t.geo.ponto(0.0)[1][0])
                elif t.b == no:
                    dirs.append(-t.geo.ponto(t.geo.L)[1][0])
            n = np.zeros(3)
            for i in range(len(dirs)):
                for j in range(i + 1, len(dirs)):
                    c = np.cross(dirs[i], dirs[j])
                    if np.linalg.norm(c) > np.linalg.norm(n):
                        n = c
            out[no] = n / np.linalg.norm(n) if np.linalg.norm(n) > 1e-9 else None
        return out

    def _sifs(self, t, no, eixos):
        """(ii, io, eixo do momento 'no plano') na ponta do trecho t junto ao nó"""
        if t.el.rigido is not None:
            return 1.0, 1.0, None
        if t.el.redutor:
            i = sif_redutor(t.el)
            return i, i, None
        if t.curva:
            ii, io = sif_curva(t.el)
            return ii, io, eixos[2]                       # no plano da curva = momento em torno da binormal
        if no in self.tes:
            te = self.tes[no]
            ii, io = sif_te(te.tipo, self.cabecalho.get(no, t.el), te.sif_in, te.sif_out, te.t_pad)
            return ii, io, self.plano_te.get(no)
        return 1.0, 1.0, None

    def ponta(self, i, b, esf, P=0.0, corroida=True, faixa=False):
        """tensões na ponta a (b=False) ou b (b=True) do trecho i; esf = (12,) forças dos nós sobre o elemento"""
        t = self.an.malha.trechos[i]
        el = t.el
        no = t.b if b else t.a
        eixos = _eixos_ponta(t, b)
        f = esf[6:12] if b else -esf[0:6]                  # esforço INTERNO na seção, convenção da ponta b
        F, M = eixos @ f[:3], eixos @ f[3:]
        od, t0 = secao_ponta(el, no, b)
        tc = t0 - (el.corrosao if corroida else 0.0)
        sec = Secao(od, max(tc, 1e-6))
        ii, io, eixo_in = self._sifs(t, no, eixos)
        Mg = f[3:]
        Mt = float(M[0])
        Mb = Mg - Mt * eixos[0]
        if eixo_in is not None:
            e_in = eixo_in - (eixo_in @ eixos[0]) * eixos[0]
            e_in = e_in / np.linalg.norm(e_in) if np.linalg.norm(e_in) > 1e-9 else eixos[2]
            Mi = float(Mb @ e_in)
            Mo = float(np.linalg.norm(Mb - Mi * e_in))
        else:
            Mi, Mo = float(np.linalg.norm(Mb)), 0.0
        Sb = np.hypot(ii * Mi, io * Mo) / sec.Z
        St = abs(Mt) / (2 * sec.Z)
        dc = sec.di
        Sp = P * dc ** 2 / (od ** 2 - dc ** 2) if P else 0.0
        Sa = (abs(F[0]) if faixa else F[0]) / sec.A + Sp
        codigo = float(np.hypot(abs(Sa) + Sb, 2 * St))
        circ = P * dc / (2 * tc) if P and tc > 0 else 0.0
        return TensaoPonta(i, no, float(Sa), float(Sb), float(St), float(circ), ii, io, codigo)
