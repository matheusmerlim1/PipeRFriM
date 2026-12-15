"""Casos de carga como no CAESAR II: básicos (OPE/SUS/HYD/OCC — soma de cargas) e combinados (EXP "L8=L2-L6").

- Alt-SUS: mesma carga do SUS, mas com os apoios não lineares no ESTADO do caso OPE anterior (apoio que descolou
  continua solto), com o atrito do caso (como o CAESAR);
- combinados: pelo MÉTODO do caso (piperan.combinar: ALG, SCALAR, SRSS, ABS, MAX…). ALG recalcula as tensões dos
  esforços combinados (pressão combinada junto); os outros combinam as próprias tensões ponto a ponto;
- EXP (ALG, La − Lb): tensão de faixa pela eq. (17) com seção nominal;
- admissíveis: SUS/Alt-SUS ≤ Sh; OCC ≤ 1,33 Sh (B31.3 302.3.6, conferido no CAESAR: 183 400 = 1,33 × 137 895 kPa);
  EXP ≤ SA = f(1,25 Sc + 0,25 Sh) + (Sh − SL) (liberal, como o padrão do CAESAR).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from . import combinar, materiais
from .b31_3 import Tensoes, secao_ponta
from .modelo import Caso, parcelas
from .solver import Analise, Resultado

RE_COMB = re.compile(r"^(?:L\d+\s*=\s*)?L(\d+)\s*([+-])\s*L(\d+)$")


@dataclass
class ResultadoCaso:
    caso: Caso
    res: Resultado
    tensoes: list = field(default_factory=list)       # [TensaoPonta] (2 por trecho de tubo)
    aprovado: bool | None = None
    pressoes: list = field(default_factory=list)      # [(fator, índice da pressão)] — ALG combina a pressão junto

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


def rodar(mod, casos=None, liberal=True, an=None, pulados: list | None = None) -> dict:
    """roda os casos em ordem. Caso com carga que o motor ainda não tem (ex.: vento WIN, onda) e as combinações que
    dependem dele são PULADOS — vão para a lista pulados ("L5 (W+WIN1): motivo") e os demais rodam normalmente."""
    an = an or Analise(mod)
    ts = Tensoes(an)
    casos = casos or mod.casos
    out = {}
    fora = set()
    ultimo_ope = None
    for c in casos:
        tm = combinar.termos(c.definicao)
        if tm:
            faltam = [n for _, n in tm if n not in out]
            if faltam and set(faltam) <= fora:
                fora.add(c.numero)
                if pulados is not None:
                    pulados.append(f"L{c.numero} ({c.definicao}): combina caso pulado {faltam}")
                continue
            if faltam:
                raise ValueError(f"caso {c.numero} ({c.definicao}) combina casos que não rodaram antes: {faltam}")
            out[c.numero] = _combinado(c, tm, out, an, ts, mod, liberal)
            continue
        estados = ultimo_ope.res.estados if c.tipo.upper() == "ALT-SUS" and ultimo_ope else None
        try:
            r = an.rodar(c.definicao, estados=estados, atrito=getattr(c, "atrito", 1.0))
        except ValueError as e:
            if "não suportada" not in str(e):
                raise
            fora.add(c.numero)
            if pulados is not None:
                pulados.append(f"L{c.numero} ({c.definicao}): {e}")
            continue
        rc = ResultadoCaso(c, r)
        _tensoes_basico(rc, an, ts, mod)
        out[c.numero] = rc
        if c.tipo.upper() == "OPE":
            ultimo_ope = rc
    return out


def _combinado(c, tm, out, an, ts, mod, liberal):
    metodo = (getattr(c, "metodo", "ALG") or "ALG").upper()
    r = combinar.resultado(metodo, [(f, out[n].res) for f, n in tm], c.definicao)
    rc = ResultadoCaso(c, r)
    rc.pressoes = [(f * g, ip) for f, n in tm for g, ip in out[n].pressoes]
    tipo = c.tipo.upper()
    if metodo != "ALG":
        rc.tensoes = combinar.tensoes(metodo, [(f, out[n].tensoes) for f, n in tm])
        _verificar(rc, mod, an.malha.trechos)
    elif tipo == "EXP":
        if len(tm) == 2:
            _tensoes_exp(rc, an, ts, mod, out, tm[0][1], tm[1][1], liberal)
    else:
        _tensoes_basico(rc, an, ts, mod)
    return rc


def _pressao(el, ip):
    if ip is None:
        return 0.0
    return el.P_hidro if ip == "HP" else el.P[ip]


FATOR_ADM = {"SUS": 1.0, "ALT-SUS": 1.0, "OCC": 1.33, "ALT-OCC": 1.33}     # × Sh (B31.3 302.3.5(c) e 302.3.6)


def _verificar(rc, mod, trechos):
    """admissível de cada ponto pelo tipo do caso (SUS ≤ Sh, OCC ≤ 1,33 Sh) e aprovado/reprovado"""
    fator = FATOR_ADM.get(rc.caso.tipo.upper())
    if fator is None:
        rc.aprovado = None
        return
    ok = True
    for tp in rc.tensoes:
        Sh = _Sh(trechos[tp.trecho].el, mod, avisos=rc.res.avisos)[0]
        tp.admissivel = fator * Sh if Sh else None
        if tp.admissivel:
            ok &= tp.codigo <= tp.admissivel
    rc.aprovado = ok if any(t.admissivel for t in rc.tensoes) else None


SUSTENTADOS = {"SUS", "ALT-SUS"}
CORROIDA = {"SUS", "ALT-SUS", "OCC"}                 # OPE, HYD e EXP: seção nominal (saída do CAESAR conferida)


def _tensoes_basico(rc, an, ts, mod):
    if not rc.pressoes and not combinar.termos(rc.caso.definicao):
        rc.pressoes = [(1.0, _indice_pressao(rc.caso.definicao))]
    corroida = rc.caso.tipo.upper() in CORROIDA       # como o CAESAR: corrosão só nos casos sustentados
    for i, t in enumerate(an.malha.trechos):
        if t.el.rigido is not None or t.el.junta:
            continue
        P = sum(f * _pressao(t.el, ip) for f, ip in rc.pressoes)
        for b in (False, True):
            rc.tensoes.append(ts.ponta(i, b, rc.res.esforcos[i], P=P, corroida=corroida))
    _verificar(rc, mod, an.malha.trechos)


def _tensoes_exp(rc, an, ts, mod, out, n_a, n_sus, liberal):
    """EXP: SE na seção nominal; SA com o SL do caso SUS subtraído (b da diferença, ex. L2−L6 → L6)"""
    sus = out.get(n_sus)
    if sus is not None and sus.caso.tipo.upper() in SUSTENTADOS:
        sl = {(x.trecho, x.no): x.codigo for x in sus.tensoes}
    else:                     # faixa entre dois OPE (L2−L4): o CAESAR usa o MAIOR SL dos sustentados já rodados
        sl = {}
        for r in out.values():
            if r.caso.tipo.upper() in SUSTENTADOS:
                for x in r.tensoes:
                    sl[(x.trecho, x.no)] = max(sl.get((x.trecho, x.no), 0.0), x.codigo)
    it = _indice_temp(out[n_a].caso.definicao)
    ok = True
    for i, t in enumerate(an.malha.trechos):
        if t.el.rigido is not None or t.el.junta:
            continue
        for b in (False, True):
            tp = ts.ponta(i, b, rc.res.esforcos[i], P=0.0, corroida=False, faixa=True)
            Pa = sum(f * _pressao(t.el, ip) for f, ip in rc.pressoes)    # da combinação: L2−L6 = P2; L4−L7 = 0
            od, t0 = secao_ponta(t.el, tp.no, b)
            if Pa and t0 > 0:                           # informativa, como o CAESAR (seção nominal)
                tp.circ = Pa * (od - 2 * t0) / (2 * t0)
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
