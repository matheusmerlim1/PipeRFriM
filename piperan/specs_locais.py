"""Specs de tubulação da máquina (biblioteca de ETs do PipeSpec) → dados da linha pela SPEC.

A biblioteca NÃO vem com o PipeRFriM (as ETs são documentos internos de cada empresa): é lida, só leitura, da pasta
`site/data/ets` do PipeSpec na máquina — PIPERFRIM_SPECS, ou "pasta_specs" em ~/.piperfrim/config.json, ou uma pasta
pipespec-ets em Área de Trabalho/Documentos (até 1 nível abaixo). Cada arquivo <ET>.js traz
`(window.PS_DATA = …)["<ET>"] = {"et": {...}, "specs": {"B10": {...}}}`.

Da spec (ex. B10) sai: sobremetal de corrosão, parede por bitola (conferida contra a do modelo) e a curva de limite
pressão × temperatura da classe (bar). A spec NÃO dá a T/P da linha (isso é da lista de linhas): o usuário preenche
T1/P1 e o programa avisa quando a pressão passa do limite da spec na temperatura informada (avisos_limite).
ET escolhida pelos CÓDIGOS dos itens do modelo (ITEM_CODE) presentes na spec; empate → a curva mais baixa."""
from __future__ import annotations

import json
import os
import re
from functools import lru_cache
from pathlib import Path

from . import pcf_dados, pcf_leitura

BAR = 0.1                                             # bar → MPa


def pasta() -> Path | None:
    cands = []
    if "PIPERFRIM_SPECS" in os.environ:                # definida: só ela (testes: pasta vazia = sem biblioteca)
        cands.append(Path(os.environ["PIPERFRIM_SPECS"] or "."))
        return next((q for c in cands for q in (c, c / "site" / "data" / "ets")
                     if q.is_dir() and any(q.glob("*.js"))), None)
    try:
        cfg = json.loads((Path.home() / ".piperfrim" / "config.json").read_text(encoding="utf-8"))
        if cfg.get("pasta_specs"):
            cands.append(Path(cfg["pasta_specs"]))
    except (OSError, ValueError):
        pass
    for base in (Path.home() / "Desktop", Path.home() / "Documents", Path.home()):
        cands += [base / "pipespec-ets", *sorted(base.glob("*/pipespec-ets"))]
    for c in cands:
        for q in (c, c / "site" / "data" / "ets"):
            if q.is_dir() and any(q.glob("*.js")):
                return q
    return None


def _ler_et(arq: Path) -> dict | None:
    s = arq.read_text(encoding="utf-8", errors="replace")
    m = re.search(r"\]\s*=\s*", s)
    if not m:
        return None
    try:
        return json.JSONDecoder().raw_decode(s[m.end():])[0]
    except ValueError:
        return None


@lru_cache(maxsize=4)
def biblioteca(p: str) -> dict:
    """{id da ET: {"specs": {...}}} da pasta"""
    out = {}
    for arq in sorted(Path(p).glob("*.js")):
        d = _ler_et(arq)
        if d and isinstance(d.get("specs"), dict):
            out[(d.get("et") or {}).get("id") or arq.stem] = d
    return out


def _curva(sp) -> list:
    """[(T °C, P MPa)] em ordem de T"""
    pts = ((sp.get("pressureRating") or {}).get("points")) or []
    return sorted((float(x["t"]), float(x["p"]) * BAR) for x in pts if x.get("t") is not None and x.get("p") is not None)


def escolher(spec: str, codigos: set, lib: dict) -> tuple[str | None, dict | None, list]:
    """(ET, spec, avisos): ET com mais códigos de item do modelo na spec; empate → curva mais baixa"""
    spec = (spec or "").strip().upper()
    cand = []
    for et, d in lib.items():
        sp = d["specs"].get(spec)
        if sp:
            cs = {str(i.get("code") or "").strip() for i in sp.get("items") or []}
            cand.append((len(codigos & cs), et, sp))
    if not cand:
        return None, None, [f"spec {spec or '(vazia)'} não está na biblioteca de specs" if spec else
                            "linha sem SPEC: limite de pressão da spec não conferido"]
    melhor = max(c[0] for c in cand)
    if melhor == 0 and len(cand) > 1:
        return None, None, [f"spec {spec} existe em {len(cand)} ETs ({', '.join(c[1] for c in cand)}) e nenhum código de "
                            "item do modelo confirma qual — limite da spec não aplicado"]
    top = [c for c in cand if c[0] == melhor]
    # limite mais baixo = menor pressão nas MESMAS temperaturas (somar os pontos favorece a curva com menos pontos)
    top.sort(key=lambda c: tuple(p_max(_curva(c[2]), T) or float("inf") for T in (38.0, 100.0, 200.0)))
    n, et, sp = top[0]
    av = [f"spec {spec} da ET {et}" + (f" ({n} código(s) de item do modelo confirmam)" if n else "")
          + (f"; também batem: {', '.join(c[1] for c in top[1:])} — usada a de limite mais baixo" if len(top) > 1 else "")]
    return et, sp, av


def _faixa(txt: str):
    """'1" - 1 1/2"' → (1.0, 1.5); '2"' → (2, 2)"""
    v = [pcf_leitura.numero(x.strip()) for x in str(txt).replace('"', "").split(" - ")]
    v = [x for x in v if x is not None]
    return (v[0], v[-1]) if v else None


def parede_spec(sp: dict, nps: float):
    """(parede mm, designação) do tubo da spec na bitola, ou (None, "")"""
    for it in sp.get("items") or []:
        if (it.get("family") or "").lower() != "pipes":
            continue
        f = _faixa(it.get("size", ""))
        if f and f[0] - 1e-6 <= nps <= f[1] + 1e-6:
            w = str(it.get("wall") or "")
            t, _ = pcf_dados.parede_por_descricao(f"SCH {w}", nps)
            return t, w
    return None, ""


def _mm(x) -> float:
    m = re.search(r"\d+(?:[.,]\d+)?", str(x or ""))
    return float(m.group().replace(",", ".")) if m else 0.0


def aplicar(mod, spec: str, codigos: set, p: Path | None = None) -> list:
    """corrosão, conferência da parede e curva de limite P × T da spec no modelo; devolve avisos"""
    p = p or pasta()
    if p is None:
        return ["biblioteca de specs (PipeSpec) não encontrada nesta máquina: corrosão e limite de pressão da spec "
                "não aplicados (PIPERFRIM_SPECS indica a pasta)"]
    et, sp, av = escolher(spec, {c for c in codigos if c}, biblioteca(str(p)))
    if sp is None:
        return av
    ca = _mm(sp.get("corrosionAllowance"))
    if ca:
        n = 0
        for e in mod.elementos:
            if not e.corrosao:
                e.corrosao, n = ca, n + 1
        if n:
            av.append(f"sobremetal de corrosão {ca:g} mm da spec em {n} elemento(s)")
    difs = {}
    for e in mod.elementos:
        if e.rigido is not None or not e.od:
            continue
        n = nps_pelo_od(e.od)
        t, w = parede_spec(sp, n)
        if t and abs(t - e.t) > 0.05:
            difs[(n, round(e.t, 2), round(t, 2), w)] = difs.get((n, round(e.t, 2), round(t, 2), w), 0) + 1
    for (n, tm, ts, w), k in sorted(difs.items()):
        av.append(f"parede do modelo {tm:g} mm ≠ spec {w} ({ts:g} mm) em NPS {n:g}\" — {k} elemento(s): confira")
    curva = _curva(sp)
    if curva:
        mod.limite_pt = {"spec": spec.upper(), "et": et, "pontos": [list(x) for x in curva]}
        av.append(f"limite da spec {spec.upper()}: {curva[0][1] * 10:g} bar até {curva[0][0]:g} °C … "
                  f"{curva[-1][1] * 10:g} bar a {curva[-1][0]:g} °C — conferido contra P1/P2 ao rodar")
    return av


def nps_pelo_od(od: float) -> float:
    """NPS (pol) pelo Ø externo (mm): o da tabela B36.10 mais próximo; acima de 12" (OD = NPS) o próprio"""
    from .pcf import TUBOS
    if od > 330:
        return round(od / 25.4)
    return min(TUBOS, key=lambda k: abs(TUBOS[k][0] * 25.4 - od))


def p_max(pontos, T) -> float | None:
    """pressão máxima (MPa) da curva na temperatura (interpolação linear); None fora da faixa"""
    if not pontos or T is None:
        return None
    if T < pontos[0][0] - 1e-9 or T > pontos[-1][0] + 1e-9:
        return None
    for (t0, p0), (t1, p1) in zip(pontos, pontos[1:]):
        if t0 <= T <= t1:
            return p0 + (p1 - p0) * (T - t0) / ((t1 - t0) or 1)
    return pontos[-1][1]


def avisos_limite(mod) -> list:
    """P1/P2 acima do limite da spec na T1/T2 do elemento (ou T fora da faixa da curva)"""
    lim = getattr(mod, "limite_pt", None) or {}
    pts = [tuple(x) for x in lim.get("pontos") or []]
    if not pts:
        return []
    ruins = {}
    for e in mod.elementos:
        for k, nome in ((0, "operação (T1/P1)"), (1, "projeto (T2/P2)")):
            T, P = e.T[k], e.P[k]
            if not P and not T:
                continue
            pm = p_max(pts, T)
            if pm is None:
                msg = f"{nome}: {T:g} °C fora da faixa da spec ({pts[0][0]:g} a {pts[-1][0]:g} °C)"
            elif P > pm + 1e-9:
                msg = f"{nome}: {P * 10:g} bar a {T:g} °C acima do limite da spec ({pm * 10:.1f} bar)"
            else:
                continue
            ruins.setdefault(msg, []).append(e.de)
    return [f"spec {lim.get('spec', '')}: {m} — elementos a partir dos nós {sorted(set(v))[:6]}"
            for m, v in ruins.items()]
