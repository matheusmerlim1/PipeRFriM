"""Motor de VERIFICAÇÃO: o mesmo modelo resolvido pelo OpenSees (programa independente, de código aberto).

Serve para conferir o motor de flexibilidade próprio (piperan.solver) — não substitui: as tensões B31.3, os casos
combinados (EXP) e os apoios não lineares (unidirecionais, folga, atrito) continuam no motor próprio.

Montagem (mesmas hipóteses do motor próprio, para a comparação ser direta):
- cada trecho reto → ElasticTimoshenkoBeam (A, J = 2I, I, área de cisalhamento A/2); rígido = E × 1000;
- curva → N cordas (padrão 12 por 90°) com I/k (fator de flexibilidade da curva);
- peso → cargas nodais equivalentes (qL/2 e qL²/12 por corda); dilatação → forças nodais ±EA·ε nas pontas;
- apoio → mola zeroLength até um nó fixo, com a rigidez do motor próprio (rígido = 1,751268E12 N/cm);
  apoios não lineares entram LINEARIZADOS no estado final dado (ativa/inativa, lado da folga); atrito é ignorado.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from pathlib import Path

import numpy as np

from . import materiais
from .elementos import Secao
from .malha import montar, peso_linear
from .modelo import Modelo, parcelas
from .solver import _molas

CORDAS_90 = 12


def executavel() -> Path | None:
    """OpenSees.exe instalado (pasta do instalador, variável OPENSEES ou PATH)"""
    cands = [os.environ.get("OPENSEES", "")]
    base = os.environ.get("LOCALAPPDATA", "")
    if base:
        progs = Path(base) / "Programs"
        cands += sorted((str(p / "bin" / "OpenSees.exe") for p in progs.glob("OpenSees*")), reverse=True)
    cands.append(shutil.which("OpenSees") or "")
    for c in cands:
        if c and Path(c).is_file():
            return Path(c)
    return None


def disponivel() -> bool:
    return executavel() is not None


def _vecxz(t):
    return np.array([0.0, 1.0, 0.0]) if abs(t[1]) < 0.9 else np.array([1.0, 0.0, 0.0])   # não paralelo ao eixo


def _perp(d):
    a = np.array([1.0, 0, 0]) if abs(d[0]) < 0.9 else np.array([0, 1.0, 0])
    p = np.cross(d, a)
    return p / np.linalg.norm(p)


def _f(x):
    return f"{x:.12g}"


class _Script:
    def __init__(self):
        self.linhas = ["wipe", "model BasicBuilder -ndm 3 -ndf 6"]
        self.tag = {}           # nó da malha -> tag OpenSees
        self.n = 0
        self.e = 0
        self.cargas = {}        # tag -> (6,)

    def no(self, chave, p):
        if chave not in self.tag:
            self.n += 1
            self.tag[chave] = self.n
            self.linhas.append(f"node {self.n} {_f(p[0])} {_f(p[1])} {_f(p[2])}")
        return self.tag[chave]

    def carga(self, tag, v):
        self.cargas[tag] = self.cargas.get(tag, np.zeros(6)) + v


def montar_script(mod: Modelo, definicao: str, estados=None, saida="saida.txt"):
    """script Tcl do OpenSees para um caso BÁSICO (soma W/WW/WNC/Tn/Pn/HP); devolve (texto, tags dos nós da malha)"""
    if any(e.junta for e in mod.elementos) or any(r.tipo == "MOLA" for r in mod.restricoes):
        raise ValueError("verificação no OpenSees ainda não aceita junta de expansão nem suporte de mola")
    malha = montar(mod)
    s = _Script()
    for n, p in malha.pos.items():
        s.no(n, p)
    partes = parcelas(definicao)
    for _, p in partes:
        if not (p in ("W", "WW", "WNC", "HP") or (p[0] in "TPU" and p[1:].isdigit())):
            raise ValueError(f"carga {p!r} não suportada no OpenSees")
    Lrig = {}
    for t in malha.trechos:
        Lrig[t.indice] = Lrig.get(t.indice, 0.0) + t.geo.L
    transf = 0
    for i, t in enumerate(malha.trechos):
        el = t.el
        sec = Secao(el.od, el.t)
        E = el.E * t.fator
        G = E / (2 * (1 + el.nu))
        I = sec.I / t.k_flex
        # pontos ao longo do eixo (cordas na curva)
        if t.geo.arco:
            nc = max(2, int(np.ceil(CORDAS_90 * t.geo.phi / (np.pi / 2))))
            ss = np.linspace(0.0, t.geo.L, nc + 1)
            pts = [t.geo.ponto(x)[0] for x in ss]
            pts[0], pts[-1] = malha.pos[t.a], malha.pos[t.b]
        else:
            pts = [malha.pos[t.a], malha.pos[t.b]]
        tags = [s.tag[t.a]] + [s.no(("c", i, k), pts[k]) for k in range(1, len(pts) - 1)] + [s.tag[t.b]]
        L_corda = sum(np.linalg.norm(pts[k + 1] - pts[k]) for k in range(len(pts) - 1))
        Lr = Lrig[t.indice] if el.rigido is not None else t.geo.L
        w = np.zeros(3)                                           # carga distribuída global (N/mm)
        eps = 0.0
        for c, p in partes:
            if p in ("W", "WW", "WNC"):
                w[1] -= c * peso_linear(el, Lr, agua=(p == "WW"), fluido=(p != "WNC"))
            elif p[0] == "U":
                U = el.uniforme[int(p[1:]) - 1]
                if U is not None:
                    w += c * np.asarray(U[0], float) * (peso_linear(el, Lr) if U[1] else 1.0)
            elif p[0] == "T":
                T = el.T[int(p[1:]) - 1]
                if T:
                    eps += c * materiais.deformacao_termica(el.material, T, mod.t_ambiente, el.material_no or None)
        w *= t.geo.L / L_corda if L_corda > 0 else 0.0           # mesma força total na corda que no arco
        for k in range(len(pts) - 1):
            a, b = pts[k], pts[k + 1]
            L = np.linalg.norm(b - a)
            if L < 1e-9:
                continue
            tv = (b - a) / L
            transf += 1
            vx = _vecxz(tv)
            s.linhas.append(f"geomTransf Linear {transf} {_f(vx[0])} {_f(vx[1])} {_f(vx[2])}")
            s.e += 1
            s.linhas.append(f"element ElasticTimoshenkoBeam {s.e} {tags[k]} {tags[k + 1]} {_f(E)} {_f(G)} "
                            f"{_f(sec.A)} {_f(sec.J)} {_f(I)} {_f(I)} {_f(sec.A / 2)} {_f(sec.A / 2)} {transf}")
            if w.any():
                M = L ** 2 / 12 * np.cross(tv, w)
                s.carga(tags[k], np.concatenate([w * L / 2, M]))
                s.carga(tags[k + 1], np.concatenate([w * L / 2, -M]))
            if eps:
                F = E * sec.A * eps * tv
                s.carga(tags[k], np.concatenate([-F, np.zeros(3)]))
                s.carga(tags[k + 1], np.concatenate([F, np.zeros(3)]))
    # apoios: molas até nós fixos
    molas = _molas(mod)
    if estados is not None:
        for m, (ativa, lado) in zip(molas, estados):
            m.ativa, m.lado = ativa, lado
    else:
        for m in molas:
            m.ativa, m.lado = m.folga == 0.0, 0
    mat = 0
    for m in molas:
        if not m.ativa:
            continue
        tp = s.tag[m.no]
        s.n += 1
        chao = s.n
        p = malha.pos[m.no]
        s.linhas.append(f"node {chao} {_f(p[0])} {_f(p[1])} {_f(p[2])}")
        s.linhas.append(f"fix {chao} 1 1 1 1 1 1")
        mat += 1
        s.linhas.append(f"uniaxialMaterial Elastic {mat} {_f(m.k)}")
        y = _perp(m.d)
        s.e += 1
        s.linhas.append(f"element zeroLength {s.e} {chao} {tp} -mat {mat} -dir {4 if m.rot else 1} "
                        f"-orient {_f(m.d[0])} {_f(m.d[1])} {_f(m.d[2])} {_f(y[0])} {_f(y[1])} {_f(y[2])}")
        deslocar = m.folga * (m.lado if m.sentido == 0 else -1)
        if deslocar:
            v = np.zeros(6)
            v[3 if m.rot else 0:6 if m.rot else 3] = m.k * deslocar * m.d
            s.carga(tp, v)
    s.linhas += ["timeSeries Linear 1", "pattern Plain 1 1 {"]
    for tag, v in s.cargas.items():
        s.linhas.append("  load " + str(tag) + " " + " ".join(_f(x) for x in v))
    s.linhas += ["}", "constraints Plain", "numberer RCM", "system UmfPack", "test NormDispIncr 1e-10 5",
                 "algorithm Linear", "integrator LoadControl 1.0", "analysis Static", "analyze 1",
                 f'set f [open "{saida}" w]']
    for n, tag in s.tag.items():
        if not isinstance(n, tuple):
            s.linhas.append(f'puts $f "{n} [nodeDisp {tag}]"')
    s.linhas += ["close $f", "wipe"]
    return "\n".join(s.linhas) + "\n", molas


def rodar(mod: Modelo, definicao: str, estados=None, timeout=600):
    """resolve um caso básico no OpenSees → {"u": {nó: (6,)}, "reacoes": {índice da restrição: (6,)}}"""
    exe = executavel()
    if exe is None:
        raise RuntimeError("OpenSees não instalado (instale pelo instalador do PipeRFriM)")
    with tempfile.TemporaryDirectory(prefix="piperan_os_") as d:
        script, molas = montar_script(mod, definicao, estados, saida="saida.txt")
        (Path(d) / "caso.tcl").write_text(script, encoding="ascii")
        r = subprocess.run([str(exe), "caso.tcl"], cwd=d, capture_output=True, text=True, timeout=timeout,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        out = Path(d) / "saida.txt"
        if not out.exists():
            raise RuntimeError("OpenSees falhou:\n" + (r.stderr or r.stdout)[-2000:])
        u = {}
        for linha in out.read_text().splitlines():
            v = linha.split()
            if len(v) == 7:
                u[int(v[0])] = np.array([float(x) for x in v[1:]])
    rest = {id(r): k for k, r in enumerate(mod.restricoes)}
    reac = {k: np.zeros(6) for k in range(len(mod.restricoes))}
    for m in molas:
        if not m.ativa:
            continue
        i0 = 3 if m.rot else 0
        x = float(m.d @ u[m.no][i0:i0 + 3])
        deslocar = m.folga * (m.lado if m.sentido == 0 else -1)
        reac[rest[id(m.ref)]][i0:i0 + 3] += -m.k * (x - deslocar) * m.d
    return {"u": u, "reacoes": reac}


def comparar(mod: Modelo, definicao: str):
    """roda o caso nos dois motores SEM atrito (o OpenSees não o tem); o OpenSees usa os estados finais dos apoios
    (ativo/inativo, lado da folga) do motor próprio
    → {"du": maior diferença de deslocamento (mm), "u_max": maior deslocamento, "dR": maior diferença de reação (N),
       "R_max": maior reação}"""
    import copy
    from .solver import Analise
    mod = copy.deepcopy(mod)
    for r in mod.restricoes:
        r.atrito = 0.0
    res_proprio = Analise(mod).rodar(definicao)
    os_ = rodar(mod, definicao, res_proprio.estados)
    nos = [n for n in res_proprio.u if n in os_["u"]]
    du = max(np.linalg.norm(res_proprio.u[n][:3] - os_["u"][n][:3]) for n in nos)
    umax = max(np.linalg.norm(res_proprio.u[n][:3]) for n in nos)
    dR = max((np.linalg.norm(res_proprio.reacoes.get(k, np.zeros(6))[:3] - v[:3]) for k, v in os_["reacoes"].items()),
             default=0.0)
    Rmax = max((np.linalg.norm(v[:3]) for v in res_proprio.reacoes.values()), default=0.0)
    return {"du": du, "u_max": umax, "dR": dR, "R_max": Rmax}
