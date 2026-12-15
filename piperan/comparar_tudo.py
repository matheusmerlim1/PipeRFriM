"""Comparação COMPLETA com o CAESAR II: todos os relatórios do <JOB>_OUTPUT.TXT, grandeza por grandeza.

python -m piperan.comparar_tudo <MC_INPUT.TXT> <MC_OUTPUT.TXT> [--tipo SUS] [--pontos grandeza]

Por caso e por grandeza: erro = |nosso − CAESAR| no pior ponto ÷ maior |CAESAR| da grandeza no caso (escala do
caso; assim valores quase nulos não dão erro relativo enorme). Grandezas:
  desl (DX,DY,DZ mm) · rot (RX,RY,RZ °) · reac_f (FX,FY,FZ N, soma das linhas do nó) · reac_m (MX,MY,MZ N·m)
  forca_el / momento_el (relatório GLOBAL: esforços nas pontas de cada elemento, N e N·m)
  axial, flexao, torcao, circ, codigo, admissivel (relatório STRESS, kPa) · sif_in, sif_out
"""
from __future__ import annotations

import sys
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from . import casos as C
from .caesar import resultados as RS
from .leitor_entrada import casos_da_saida, ler
from .solver import Analise

GRAUS = 180.0 / np.pi
GRANDEZAS = ["desl", "rot", "reac_f", "reac_m", "forca_el", "momento_el", "axial", "flexao", "torcao", "circ",
             "sif_in", "sif_out", "codigo", "admissivel"]
TENSOES = {"axial": "AXIAL_STRESS", "flexao": "BENDING_STRESS", "torcao": "TORSION_STRESS", "circ": "HOOP_STRESS",
           "sif_in": "SIFIN", "sif_out": "SIFOUT", "codigo": "CODE_STRESS", "admissivel": "ALLOW_STRESS"}
KPA = {"axial", "flexao", "torcao", "circ", "codigo", "admissivel"}     # MPa → kPa (unidade da saída)
DO_TE = {"flexao", "sif_in", "sif_out", "codigo"}     # tês e redutores: o CAESAR (B31.3-2022) usa a B31J — medidos à parte (<g>_te)


@dataclass
class Medida:
    erro: float = 0.0              # pior |Δ| ÷ escala
    escala: float = 0.0            # maior |CAESAR|
    ponto: object = None           # onde foi o pior (nó ou (de, para, nó))
    nosso: object = None
    ref: object = None
    n: int = 0                     # pontos comparados
    difs: list = field(default_factory=list)   # (|Δ|, ponto, nosso, ref) para o detalhe

    def somar(self, ponto, nosso, ref):
        nosso, ref = np.atleast_1d(np.asarray(nosso, float)), np.atleast_1d(np.asarray(ref, float))
        d = float(np.abs(nosso - ref).max())
        self.escala = max(self.escala, float(np.abs(ref).max()))
        self.difs.append((d, ponto, nosso, ref))
        self.n += 1

    def fechar(self):
        if not self.difs:
            return self
        self.difs.sort(key=lambda z: -z[0])
        d, self.ponto, self.nosso, self.ref = self.difs[0]
        self.erro = d / self.escala if self.escala > 1e-9 else (0.0 if d < 1e-6 else float("inf"))
        return self


def _num(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def medir(mod, an, rc, rr) -> dict:
    """{grandeza: Medida} de um caso: rc = nosso ResultadoCaso, rr = relatórios do CAESAR desse caso"""
    m = {g: Medida() for g in GRANDEZAS + [g + "_te" for g in DO_TE]}
    tes = {t.no for t in mod.intersecoes}
    u = rc.res.u
    for x in rr.get("DISPLACEMENT", []):
        no = int(x["NODE NUM"])
        if no in u:
            m["desl"].somar(no, u[no][:3], [x["DX"], x["DY"], x["DZ"]])
            m["rot"].somar(no, u[no][3:] * GRAUS, [x["RX"], x["RY"], x["RZ"]])
    tot = {}
    for x in rr.get("RESTRAINT", []):                     # cada restrição do nó tem sua linha: soma por nó
        no = int(x["NODE NUM"])
        tot[no] = tot.get(no, 0) + np.array([x[k] for k in ("FX", "FY", "FZ", "MX", "MY", "MZ")], float)
    for no, ref in tot.items():
        ks = [k for k, q in enumerate(mod.restricoes) if q.no == no and k in rc.res.reacoes]
        if ks:
            nosso = -sum(rc.res.reacoes[k] for k in ks)         # reação NO tubo → carga no suporte (como o CAESAR)
            m["reac_f"].somar(no, nosso[:3], ref[:3])
            m["reac_m"].somar(no, nosso[3:] / 1000.0, ref[3:])
    trechos = {(t.a, t.b): (k, k) for k, t in enumerate(an.malha.trechos)}
    for k, t in enumerate(an.malha.trechos):               # redutor = 10 degraus: pontas do 1º e do último
        if t.el.redutor:
            ab = (t.el.de, t.el.para)
            k0, k1 = trechos.get(ab, (None, None))
            trechos[ab] = (k if t.a == t.el.de else k0, k if t.b == t.el.para else k1)
    for x in rr.get("GLOBAL", []):
        a, b = int(x["FROM NODE"]), int(x["TO NODE"])
        k0, k1 = trechos.get((a, b), (None, None))
        if k0 is None or k1 is None or max(k0, k1) >= len(rc.res.esforcos):
            continue
        f = np.r_[rc.res.esforcos[k0][:6], rc.res.esforcos[k1][6:]]   # forças dos nós sobre o elemento (CAESAR)
        ref = np.array([x[f"{c} {p}"] for p in ("FROM", "TO") for c in ("FX", "FY", "FZ", "MX", "MY", "MZ")], float)
        m["forca_el"].somar((a, b), np.r_[f[0:3], f[6:9]], np.r_[ref[0:3], ref[6:9]])
        m["momento_el"].somar((a, b), np.r_[f[3:6], f[9:12]] / 1000.0, np.r_[ref[3:6], ref[9:12]])
    st = {}
    for x in rr.get("STRESS", []):
        a, b = int(x["FROM_NODE"]), int(x["TO_NODE"])
        st[(a, b, a)], st[(a, b, b)] = ({g: x.get(c + lado) for g, c in TENSOES.items()} for lado in "FT")
    for tp in rc.tensoes:
        t = an.malha.trechos[tp.trecho]
        chave = (t.el.de, t.el.para, tp.no) if t.el.redutor and tp.no > 0 else (t.a, t.b, tp.no)
        ref = st.get(chave)
        if ref is None:
            continue
        nosso = {"axial": tp.axial, "flexao": tp.flexao, "torcao": tp.torcao, "circ": tp.circ, "sif_in": tp.sif_in,
                 "sif_out": tp.sif_out, "codigo": tp.codigo, "admissivel": tp.admissivel}
        for g, v in nosso.items():
            if _num(ref[g]) and v is not None:
                m[g + "_te" if g in DO_TE and (tp.no in tes or t.el.redutor) else g].somar((t.a, t.b, tp.no), abs(v) * (1000.0 if g in KPA else 1.0), abs(ref[g]))
    return {g: x.fechar() for g, x in m.items()}


def casos_do_job(entrada, saida):
    """casos como o CAESAR rodou: do ._J do modelo.C2 ao lado da entrada (traz o multiplicador de atrito e o método
    de combinação, que a saída não mostra); sem .C2, dos cabeçalhos da saída"""
    c2 = Path(entrada).with_name("modelo.C2")
    if c2.exists():
        from .caesar.casos_c2 import ler_casos
        from .caesar.leitor_c2 import arquivos
        j = arquivos(str(c2)).get("._J")
        if j:
            return ler_casos(j)
    return casos_da_saida(saida)


def comparar_tudo(entrada, saida, casos=None, mod=None):
    """[(ResultadoCaso, {grandeza: Medida})] para todos os casos que o CAESAR e nós rodamos"""
    mod = mod or ler(entrada)
    mod.casos = casos or casos_do_job(entrada, saida)
    an = Analise(mod)
    nossos = C.rodar(mod, an=an, pulados=[])
    ref = RS.ler(saida)
    return [(rc, medir(mod, an, rc, ref[n]["relatorios"])) for n, rc in nossos.items() if n in ref]


def tabela(linhas, grandezas=GRANDEZAS + ["codigo_te"]) -> str:
    cab = f"{'caso':<26}" + "".join(f"{g[:9]:>10}" for g in grandezas)
    out = [cab, "-" * len(cab)]
    for rc, m in linhas:
        out.append(f"{('L%d %s %s' % (rc.caso.numero, rc.caso.tipo, rc.caso.definicao))[:25]:<26}"
                   + "".join(f"{100 * m[g].erro:9.1f}%" if m[g].n else f"{'—':>10}" for g in grandezas))
    return "\n".join(out)


def main(argv=None):
    argv = argv or sys.argv[1:]
    linhas = comparar_tudo(argv[0], argv[1])
    if "--tipo" in argv:
        linhas = [x for x in linhas if x[0].caso.tipo == argv[argv.index("--tipo") + 1]]
    print(tabela(linhas))
    if "--pontos" in argv:
        g = argv[argv.index("--pontos") + 1]
        for rc, m in linhas:
            print(f"L{rc.caso.numero} {g}: escala {m[g].escala:.4g}")
            for d, p, a, b in m[g].difs[:5]:
                print(f"    {p}: nosso {np.round(a, 4)} × CAESAR {np.round(b, 4)}  (Δ {d:.4g})")


if __name__ == "__main__":
    main()
