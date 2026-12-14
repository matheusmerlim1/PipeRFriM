"""Casos de carga como no CAESAR II: básicos (OPE/SUS/HYD/OCC — soma de cargas) e combinados (EXP "L8=L2-L6").

- Alt-SUS: mesma carga do SUS, mas com os apoios não lineares no ESTADO do caso OPE anterior (apoio que descolou
  continua solto) e sem atrito;
- EXP: diferença algébrica de deslocamentos, esforços e reações; tensão de faixa pela eq. (17) com seção nominal;
- admissíveis: SUS/Alt-SUS ≤ Sh; EXP ≤ SA = f(1,25 Sc + 0,25 Sh) + (Sh − SL) (liberal, como o padrão do CAESAR).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from . import materiais
from .b31_3 import Tensoes
from .modelo import Caso, parcelas
from .solver import Analise, Resultado

RE_COMB = re.compile(r"^(?:L\d+\s*=\s*)?L(\d+)\s*([+-])\s*L(\d+)$")


@dataclass
class ResultadoCaso:
    caso: Caso
    res: Resultado
    tensoes: list = field(default_factory=list)       # [TensaoPonta] (2 por trecho de tubo)
    aprovado: bool | None = None

    @property
    def pior(self):
        v = [t for t in self.tensoes if t.admissivel]
        return max(v, key=lambda t: t.pct) if v else None


def _indice_pressao(dfn):
    for _, p in parcelas(dfn):
        if p == "HP":
            return "HP"
        if p.startswith("P") and p[1:].isdigit():
            return int(p[1:]) - 1
    return None


def _indice_temp(dfn):
    for _, p in parcelas(dfn):
        if p.startswith("T") and p[1:].isdigit():
            return int(p[1:]) - 1
    return None


def _Sh(el, mod, temp=None, avisos=None):
    a = mod.admissiveis.get(el.aloc_ptr, {})
    adm = a.get((temp or 0) + 1) or a.get(1)
    if adm and adm.Sh[0]:
        return adm.Sh[0], adm.Sc or adm.Sh[0], adm.f or 1.0
    T = el.T[temp] if temp is not None else None
    f = adm.f if adm and adm.f else 1.0
    try:
        S = materiais.admissivel_b313(el.material, T, el.material_no or None)
    except (KeyError, ValueError) as e:
        # material sem admissível (ex.: nº 1 "LOW CARBON" do CAESAR, sem tabela B31.3): calcula as tensões e deixa o
        # admissível em branco, como o CAESAR — não derruba a análise
        msg = f"sem admissível ({e.args[0] if e.args else e}) — tensões calculadas, verificação do código não feita"
        if avisos is not None and msg not in avisos:
            avisos.append(msg)
        return None, None, f
    return S, S, f


def rodar(mod, casos=None, liberal=True, an=None) -> dict:
    an = an or Analise(mod)
    ts = Tensoes(an)
    casos = casos or mod.casos
    out = {}
    ultimo_ope = None
    for c in casos:
        m = RE_COMB.match(c.definicao.replace(" ", ""))
        if m:
            a, sinal, b = int(m[1]), m[2], int(m[3])
            ra, rb = out[a].res, out[b].res
            s = 1 if sinal == "+" else -1
            r = Resultado(c.definicao)
            r.u = {n: ra.u[n] + s * rb.u[n] for n in ra.u}
            r.esforcos = [x + s * y for x, y in zip(ra.esforcos, rb.esforcos)]
            r.reacoes = {k: ra.reacoes[k] + s * rb.reacoes[k] for k in ra.reacoes}
            rc = ResultadoCaso(c, r)
            if c.tipo.upper() == "EXP":
                _tensoes_exp(rc, an, ts, mod, out, b, liberal)
            out[c.numero] = rc
            continue
        estados = ultimo_ope.res.estados if c.tipo.upper() == "ALT-SUS" and ultimo_ope else None
        r = an.rodar(c.definicao, estados=estados, atrito=getattr(c, "atrito", 1.0))
        rc = ResultadoCaso(c, r)
        _tensoes_basico(rc, an, ts, mod)
        out[c.numero] = rc
        if c.tipo.upper() == "OPE":
            ultimo_ope = rc
    return out


def _pressao(el, ip):
    if ip is None:
        return 0.0
    return el.P_hidro if ip == "HP" else el.P[ip]


def _tensoes_basico(rc, an, ts, mod):
    tipo = rc.caso.tipo.upper()
    ip = _indice_pressao(rc.caso.definicao)
    ok = True
    for i, t in enumerate(an.malha.trechos):
        if t.el.rigido is not None:
            continue
        P = _pressao(t.el, ip)
        for b in (False, True):
            tp = ts.ponta(i, b, rc.res.esforcos[i], P=P, corroida=True)
            if tipo in ("SUS", "ALT-SUS"):
                tp.admissivel = _Sh(t.el, mod, avisos=rc.res.avisos)[0]
                if tp.admissivel:
                    ok &= tp.codigo <= tp.admissivel
            rc.tensoes.append(tp)
    verificou = any(t.admissivel for t in rc.tensoes)
    rc.aprovado = ok if tipo in ("SUS", "ALT-SUS") and verificou else None


def _tensoes_exp(rc, an, ts, mod, out, n_sus, liberal):
    """EXP: SE na seção nominal; SA com o SL do caso SUS subtraído (b da diferença, ex. L2−L6 → L6)"""
    sus = out.get(n_sus)
    sl = {(x.trecho, x.no): x.codigo for x in sus.tensoes} if sus else {}
    it = _indice_temp(out[int(RE_COMB.match(rc.caso.definicao.replace(" ", ""))[1])].caso.definicao)
    ok = True
    for i, t in enumerate(an.malha.trechos):
        if t.el.rigido is not None:
            continue
        for b in (False, True):
            tp = ts.ponta(i, b, rc.res.esforcos[i], P=0.0, corroida=False, faixa=True)
            Sh, Sc, f = _Sh(t.el, mod, it, avisos=rc.res.avisos)
            if not Sh:
                rc.tensoes.append(tp)
                continue
            SA = f * (1.25 * Sc + 0.25 * Sh)
            if liberal:
                SA += max(Sh - sl.get((i, tp.no), Sh), 0.0)
            tp.admissivel = SA
            ok &= tp.codigo <= SA
            rc.tensoes.append(tp)
    rc.aprovado = ok if any(t.admissivel for t in rc.tensoes) else None
