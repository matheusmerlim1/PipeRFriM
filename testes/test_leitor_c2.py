"""Leitura direta do .C2 (CAESAR II 14) sem o CAESAR: tem de dar o mesmo Modelo que o MC_INPUT.TXT do mesmo job.

Pares: caso B (153 elementos, 89 restrições, 60 casos) e caso C (86 elementos, 4 tês, FRP, curva de raio
curto, 110 casos com FAT/MAX/vento). Regressões 14/dez: raio −4.0404 (= curto 1,0 × NPS), linha herdada do elemento
anterior (o .c2db só tem a linha no 1º elemento), fator de unidade ≈ 1 sem ruído de float32.
"""
import gzip
import shutil
from pathlib import Path

import numpy as np
import pytest

from piperan import casos as C
from piperan.caesar import cmat
from piperan.caesar.leitor_c2 import ler_c2
from piperan.leitor_entrada import casos_da_saida, ler
from piperan.solver import Analise

D = Path(__file__).parent / "dados"
PARES = {"caso_b": "modelo.C2", "caso_c": "modelo.C2"}
CAMPOS = ["de", "para", "d", "od", "t", "t_isol", "corrosao", "T", "P", "P_hidro", "E", "E_quente", "nu",
          "rho_tubo", "rho_isol", "rho_fluido", "material", "material_no", "nome", "linha", "rigido"]


def _igual(x, y, rtol=1e-5):
    if x is None or y is None or isinstance(x, str):
        return x == y
    nan = lambda v: np.array([np.nan if q is None else q for q in np.ravel(np.asarray(v, object))], float)
    return np.allclose(nan(x), nan(y), rtol=rtol, atol=1e-6, equal_nan=True)


@pytest.fixture(scope="module", params=sorted(PARES))
def par(request, tmp_path_factory):
    d = D / request.param
    saida = tmp_path_factory.mktemp(request.param) / "MC_OUTPUT.TXT"
    with gzip.open(d / "MC_OUTPUT.TXT.gz", "rb") as f, open(saida, "wb") as g:
        shutil.copyfileobj(f, g)
    return request.param, ler_c2(d / PARES[request.param]), ler(d / "MC_INPUT.TXT"), saida


def test_elementos(par):
    nome, a, b, _ = par
    assert len(a.elementos) == len(b.elementos) == {"caso_b": 153, "caso_c": 86}[nome]
    assert abs(a.t_ambiente - 21.11) < 0.01
    for k, (ea, eb) in enumerate(zip(a.elementos, b.elementos)):
        for f in CAMPOS:
            assert _igual(getattr(ea, f), getattr(eb, f)), (k, ea.de, ea.para, f, getattr(ea, f), getattr(eb, f))
    for no, xyz in b.coords.items():
        assert _igual(a.coords[no], xyz, 1e-6)


def test_curvas(par):
    _, a, b, _ = par
    n = 0
    for ea, eb in zip(a.elementos, b.elementos):
        assert (ea.curva is None) == (eb.curva is None)
        if ea.curva:
            ca, cb = ea.curva, eb.curva
            assert _igual(ca.raio, cb.raio) and ca.nos == cb.nos and ca.tipo == cb.tipo and ca.gomos == cb.gomos
            assert _igual(ca.k_fator, cb.k_fator) and _igual(ca.t_conexao, cb.t_conexao)
            n += 1
    assert n > 0


def test_restricoes_tes_e_admissiveis(par):
    _, a, b, _ = par
    chave = lambda r: (r.no, r.tipo, r.rigidez or 0.0, r.folga, r.atrito, r.cnode, r.cos, r.tag)
    assert sorted(map(chave, a.restricoes)) == sorted(map(chave, b.restricoes))
    chave = lambda i: (i.no, i.tipo, i.sif_in, i.sif_out, i.t_pad)
    assert sorted(map(chave, a.intersecoes)) == sorted(map(chave, b.intersecoes))
    for ea, eb in zip(a.elementos, b.elementos):
        aa, ab = a.admissiveis.get(ea.aloc_ptr, {}), b.admissiveis.get(eb.aloc_ptr, {})
        assert sorted(aa) == sorted(ab)
        for c in aa:
            for f in ("Sc", "Sh", "f"):
                assert _igual(getattr(aa[c], f), getattr(ab[c], f)), (c, f)


def test_casos_iguais_aos_da_saida(par):
    _, a, _, saida = par
    chave = lambda cs: [(c.numero, c.tipo, c.definicao) for c in cs]       # a saída não traz o multiplicador de atrito
    assert chave(a.casos) == chave(casos_da_saida(saida))


def test_rodar_da_os_mesmos_numeros():
    """o modelo do .C2 e o do MC_INPUT têm de dar o mesmo resultado no nosso solver (caso B, casos básicos).

    Tolerância 0,1 %: o MC_INPUT imprime com 6 casas (ΔY 0,198437 × 0,1984375 no .C2; densidades arredondadas),
    o .C2 guarda o float32 do job — diferença medida ~1,5e-4 mm; com a rigidez rotacional correta das âncoras
    (14/dez) o arredondamento muda o equilíbrio de atrito em até 1,2e-3 mm (nó 848) → atol 2e-3 mm."""
    if not cmat.disponivel():
        pytest.skip("banco de materiais do CAESAR (cmat.BIN) não instalado")
    d = D / "caso_b"
    a, b = ler_c2(d / PARES["caso_b"]), ler(d / "MC_INPUT.TXT")
    b.t_ambiente = a.t_ambiente                         # o MC_INPUT não traz T ambiente (leitor usa 21,11)
    casos = [c for c in a.casos if "=" not in c.definicao and c.tipo.upper() in ("SUS", "OPE")][:4]
    assert casos
    ra, rb = C.rodar(a, casos, an=Analise(a)), C.rodar(b, casos, an=Analise(b))
    for c in casos:
        xa, xb = ra[c.numero].res, rb[c.numero].res
        assert xa.u.keys() == xb.u.keys()
        for no in xa.u:
            assert np.allclose(xa.u[no], xb.u[no], rtol=1e-3, atol=2e-3), (c.definicao, no)
        reac = lambda m, x: {no: sum(x.reacoes[k] for k, r in enumerate(m.restricoes) if r.no == no)
                             for no in {r.no for r in m.restricoes}}
        qa, qb = reac(a, xa), reac(b, xb)
        assert qa.keys() == qb.keys()
        for no in qa:
            # forças (N): 0,1 % + 1 N; momentos (N·mm): 0,1 % + 150 N·mm — âncora 610 difere ~73 N·mm (0,07 N·m):
            # equilíbrio de atrito sensível ao arredondamento das entradas; independe da tolerância do atrito (medido 14/dez)
            tol = 1e-3 * np.abs(qb[no]).max()
            assert np.allclose(qa[no][:3], qb[no][:3], atol=tol + 1.0), (c.definicao, no)
            assert np.allclose(qa[no][3:], qb[no][3:], atol=tol + 150.0), (c.definicao, no)
        sa = sorted((t.trecho, t.no, round(t.codigo, 3), t.admissivel or 0.0) for t in ra[c.numero].tensoes)
        sb = sorted((t.trecho, t.no, round(t.codigo, 3), t.admissivel or 0.0) for t in rb[c.numero].tensoes)
        assert [x[:2] for x in sa] == [x[:2] for x in sb]
        # trecho 740–750: 76 mm travado axialmente nas duas pontas (EA/L ≈ 2e6 N/mm) — 1e-4 mm de diferença vira
        # ~0,1 MPa de tensão axial; nos demais 370 pontos a diferença é < 0,01 MPa
        assert np.allclose([x[2:] for x in sa], [x[2:] for x in sb], rtol=1e-3, atol=0.25)


def test_multiplicador_de_atrito_dos_casos():
    """._J: vetor float64 de índice 20 = "Friction Mult." — o Modelador grava 0 nas bases sem atrito e nos casos com
    vento/aceleração (caso_b: casos 8 a 25)"""
    a = ler_c2(D / "caso_b" / PARES["caso_b"])
    zero = [c.numero for c in a.casos if c.atrito == 0.0]
    assert zero == list(range(8, 26))
    assert all(c.atrito == 1.0 for c in a.casos if c.numero not in zero)


def test_metodo_de_combinacao_dos_casos():
    """._J j4: 0 ALG, 3 ABS (L45 = |L6| + |L29| conferido nos números do CAESAR), 4 MAX"""
    casos = {c.numero: c for c in ler_c2(D / "caso_b" / PARES["caso_b"]).casos}
    assert casos[29].metodo == "ALG" and casos[45].metodo == "ABS" and casos[60].metodo == "ABS"
    assert casos[26].metodo == "ALG"
