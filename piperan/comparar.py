"""Comparação com o resultado do CAESAR II (<JOB>_OUTPUT.TXT do Data Export Wizard), caso a caso.

python -m piperan.comparar <MC_INPUT.TXT> <MC_OUTPUT.TXT> [--detalhe N]
Mede, por caso: maior diferença de deslocamento (mm) e de reação (N) nos nós comuns, e a tensão de código no
ponto mais solicitado (nosso × CAESAR), mais a diferença de tensão ponto a ponto nas pontas comuns.
"""
from __future__ import annotations

import sys

import numpy as np

from . import casos as C
from .caesar import resultados as RS
from .leitor_entrada import casos_da_saida, ler
from .solver import Analise

MPA_POR = {"KPa": 1e-3, "MPa": 1.0, "lb./sq.in.": 6.894757e-3, "psi": 6.894757e-3}


def reacoes_por_no(rr) -> dict:
    """{nó: (FX, FY, FZ)} somando as linhas do relatório de restrições do CAESAR: cada restrição do nó tem a SUA linha
    (ANC + Y no mesmo nó dividem a carga em Y meio a meio); o nosso solver dá a reação total do nó."""
    tot = {}
    for x in rr.get("RESTRAINT", []):
        no = int(x["NODE NUM"])
        tot[no] = tot.get(no, 0) + np.array([x["FX"], x["FY"], x["FZ"]], float)
    return tot


def comparar(entrada, saida, casos=None):
    """casos: lista de Caso (ex. do .C2, com o multiplicador de atrito); sem ela, os cabeçalhos da saída"""
    mod = ler(entrada)
    mod.casos = casos or casos_da_saida(saida)
    an = Analise(mod)
    pulados = []
    nossos = C.rodar(mod, an=an, pulados=pulados)
    for p in pulados:
        print("pulado:", p)
    ref = RS.ler(saida)
    linhas = []
    for n, rc in nossos.items():
        rr = ref.get(n, {}).get("relatorios", {})
        d_u = 0.0
        for x in rr.get("DISPLACEMENT", []):
            no = int(x["NODE NUM"])
            if no in rc.res.u:
                d_u = max(d_u, float(np.abs(np.array([x["DX"], x["DY"], x["DZ"]]) - rc.res.u[no][:3]).max()))
        d_r, ref_r = 0.0, 0.0
        for no, ref_f in reacoes_por_no(rr).items():
            ks = [k for k, q in enumerate(mod.restricoes) if q.no == no]
            if not ks:
                continue
            nosso = -sum(rc.res.reacoes[k] for k in ks)[:3]
            d_r = max(d_r, float(np.abs(ref_f - nosso).max()))
            ref_r = max(ref_r, float(np.abs(ref_f).max()))
        # tensões nas pontas comuns (mesmo par de nós)
        st = {}
        for x in rr.get("STRESS", []):
            u = MPA_POR.get(str(x.get("STRESS_UNITS", "")).strip(), 1e-3)
            a, b = int(x["FROM_NODE"]), int(x["TO_NODE"])
            if isinstance(x.get("CODE_STRESSF"), float):
                st[(a, b, a)] = (x["CODE_STRESSF"] * u, x["ALLOW_STRESSF"] * u if isinstance(x["ALLOW_STRESSF"], float) else None)
                st[(a, b, b)] = (x["CODE_STRESST"] * u, x["ALLOW_STRESST"] * u if isinstance(x["ALLOW_STRESST"], float) else None)
        difs, pior_ref, pior_nosso = [], (0, None), (0, None)
        for tp in rc.tensoes:
            t = an.malha.trechos[tp.trecho]
            ch = (t.a, t.b, tp.no)
            if ch in st and st[ch][0] > 0:
                difs.append((abs(tp.codigo - st[ch][0]) / max(st[ch][0], 1e-9), ch, tp.codigo, st[ch][0]))
            if tp.admissivel and tp.pct and tp.pct > pior_nosso[0]:
                pior_nosso = (tp.pct, tp.no)
        for ch, (s, a) in st.items():
            if a and 100 * s / a > pior_ref[0]:
                pior_ref = (100 * s / a, ch[2])
        difs.sort(key=lambda z: -z[0])
        linhas.append({"caso": n, "nome": f"L{n} ({rc.caso.tipo}) {rc.caso.definicao}", "it": rc.res.iteracoes,
                       "du": d_u, "dr": d_r, "ref_r": ref_r, "pior_nosso": pior_nosso, "pior_ref": pior_ref,
                       "dif_tensao_mediana": float(np.median([d[0] for d in difs])) if difs else None,
                       "maiores_dif": difs[:5], "avisos": rc.res.avisos})
    return linhas, nossos


def comparar_por_posicao(mod, mod_ref, saida, tol=2.0, casos=None):
    """compara NOSSO modelo (numeração própria, ex. vindo do PCF) com a saída do CAESAR de outro modelo (mod_ref, com a
    numeração do CAESAR): nós casados pela POSIÇÃO física. Por caso: Δu máx (mm), ΔR máx (N) nos suportes, pior % de
    tensão (nosso × CAESAR)."""
    from . import malha
    pa, pb = malha.montar(mod).pos, malha.montar(mod_ref).pos
    mapa = {}
    for nr, x in pb.items():
        if nr <= 0:
            continue
        no, d = min(((n, float(np.linalg.norm(x - y))) for n, y in pa.items() if n > 0), key=lambda t: t[1])
        if d <= tol:
            mapa[nr] = no
    mod.casos = casos or casos_da_saida(saida)
    nossos = C.rodar(mod)
    ref = RS.ler(saida)
    out = []
    for n, rc in nossos.items():
        rr = ref.get(n, {}).get("relatorios", {})
        du = 0.0
        for x in rr.get("DISPLACEMENT", []):
            no = mapa.get(int(x["NODE NUM"]))
            if no in rc.res.u:
                du = max(du, float(np.abs(np.array([x["DX"], x["DY"], x["DZ"]]) - rc.res.u[no][:3]).max()))
        dr, ref_r = 0.0, 0.0
        for no_ref, ref_f in reacoes_por_no(rr).items():
            no = mapa.get(no_ref)
            ks = [k for k, q in enumerate(mod.restricoes) if q.no == no]
            if not ks:
                continue
            nosso = -sum(rc.res.reacoes[k] for k in ks)[:3]
            dr = max(dr, float(np.abs(ref_f - nosso).max()))
            ref_r = max(ref_r, float(np.abs(ref_f).max()))
        pior_ref = 0.0
        for x in rr.get("STRESS", []):
            for lado in "FT":
                a = x.get(f"ALLOW_STRESS{lado}")
                if isinstance(a, float) and a > 0 and isinstance(x.get(f"CODE_STRESS{lado}"), float):
                    pior_ref = max(pior_ref, 100 * x[f"CODE_STRESS{lado}"] / a)
        pior = max((t.pct for t in rc.tensoes if t.admissivel and t.pct), default=0.0)
        out.append({"caso": n, "nome": f"L{n} ({rc.caso.tipo}) {rc.caso.definicao}", "du": du, "dr": dr,
                    "ref_r": ref_r, "pior_nosso": pior, "pior_ref": pior_ref, "nos_casados": len(mapa)})
    return out


def main(argv=None):
    argv = argv or sys.argv[1:]
    entrada, saida = argv[0], argv[1]
    det = int(argv[argv.index("--detalhe") + 1]) if "--detalhe" in argv else None
    linhas, _ = comparar(entrada, saida)
    for l in linhas:
        pn, pr = l["pior_nosso"], l["pior_ref"]
        med = l["dif_tensao_mediana"]
        print(f"{l['nome']:<28} it={l['it']:<3} Δu={l['du']:.3f} mm  ΔR={l['dr']:.1f} N (máx ref {l['ref_r']:.0f})"
              f"  pior: nosso {pn[0]:.1f}% nó {pn[1]} × CAESAR {pr[0]:.1f}% nó {pr[1]}"
              + (f"  Δσ mediana {100 * med:.1f}%" if med is not None else "") + (f"  {l['avisos']}" if l["avisos"] else ""))
        if det == l["caso"]:
            for d in l["maiores_dif"]:
                print("    ", d)


if __name__ == "__main__":
    main()
