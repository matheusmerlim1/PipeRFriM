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


def test_reducoes_e_cargas_uniformes_iguais_as_do_mc_input(par):
    """15/dez: o .C2 ignorava calado a tabela de reduções (17) e a de cargas uniformes (6) — o redutor virava tubo
    reto e U1..U9 sumiam. Agora: mesmos valores do MC_INPUT (herança de campo vazio na ordem dos elementos)."""
    _, a, b, _ = par
    for ea, eb in zip(a.elementos, b.elementos):
        assert (ea.redutor is None) == (eb.redutor is None), (ea.de, ea.para)
        if ea.redutor:
            assert np.isclose(ea.redutor["od2"], eb.redutor["od2"]) and np.isclose(ea.redutor["t2"], eb.redutor["t2"])
            assert ea.redutor["alfa"] == eb.redutor["alfa"]
        for x, y in zip(ea.uniforme, eb.uniforme):
            assert (x is None) == (y is None), (ea.de, ea.para)
            if x:
                assert x[1] == y[1] and np.allclose(x[0], y[0], rtol=1e-5, atol=1e-7), (ea.de, ea.para, x, y)
    assert any(e.redutor for e in a.elementos) or any(u for e in a.elementos for u in e.uniforme)


def test_c2_de_versao_anterior_reducao_com_5_palavras():
    """.C2 de versão anterior do CAESAR (cabeçalho 27, 1000): registro de redução com 5 palavras (e tabela 16 com
    13) — antes: 'tabela auxiliar 16 … formato não decodificado' e, sem a 16, T ambiente/fatores lidos fora do lugar.
    Monta o formato antigo a partir do caso C (corta as 5 últimas palavras de cada redução) e confere."""
    from piperan.caesar import leitor_c2 as L
    d = D / "caso_c" / "modelo.C2"
    if not d.exists():
        pytest.skip("dados locais ausentes")
    b = L.arquivos(d)["._A"]
    A = L._A(b)
    assert A.cont[16] == 0 and A.cont[17] == 3 and A.tam[17] == 10
    fim = L.CAB + 464 * A.n
    i0 = fim + 4 * A.ini[17]
    reg = [b[i0 + 40 * k:i0 + 40 * k + 20] for k in range(3)]
    velho = np.frombuffer(b"".join([b"\x1b\x00\xe8\x03", b[4:i0], *reg, b[i0 + 120:]]), np.uint8).tobytes()
    V = L._A(velho)
    assert V.tam[17] == 5 and V.fixo == A.fixo - 60
    assert V.t_amb == pytest.approx(A.t_amb) and np.allclose(V.fat, A.fat)
    for k in range(1, 4):
        assert np.allclose(V.tabela(17, k), A.tabela(17, k)[:5])


def test_tabelas_depois_dos_cabides_no_lugar_certo():
    """15/dez: (1) as 11 palavras de controle dos cabides ficam no FIM das tabelas, não junto da tabela 12 — com cabide,
    a redução (tab. 17) era lida 11 palavras adiante (1001-P: Ø2 8,2 e 25 mm); (2) a tabela 15 tem 100 palavras, não
    104 — com ela o bloco fixo saía 4 palavras adiante: T ambiente 0 °F e fatores de unidade errados (escala toda errada)"""
    from piperan import pcf
    p, q = D / "pcf_caesar" / "1001-P.C2", D / "pcf_caesar" / "teste_cabide.C2"
    if not (p.exists() and q.exists()):
        pytest.skip("dados locais ausentes")
    red = lambda m: sorted((e.de, round(e.od), round(e.redutor["od2"]), round(e.redutor["t2"], 1))
                           for e in m.elementos if e.redutor)
    a = ler_c2(p)
    assert red(a) == [(20, 219, 273, 9.3), (160, 273, 219, 8.2), (210, 273, 219, 8.2)]
    b, _ = pcf.converter(D / "pcf_caesar" / "1001-P-Input.pcf")
    assert [x[1:] for x in red(a)] == [x[1:] for x in red(b)]
    c = ler_c2(q)
    assert abs(c.t_ambiente - 21.11) < 0.01
    assert np.allclose(c.elementos[0].d, [1500, 0, 0]) and abs(c.elementos[0].od - 168.3) < 0.1
    assert [(e.de, e.para, round(e.redutor["od2"], 1), round(e.redutor["t2"], 1)) for e in c.elementos if e.redutor] \
        == [(100, 110, 273.1, 15.1)]


def test_leitores_do_caesar_fecham_o_arquivo(tmp_path):
    """15/dez: ler_c2 deixava o .C2 aberto (ResourceWarning "unclosed file") — no Windows isso trava apagar/regravar o job"""
    import gc
    import warnings
    from piperan.caesar.leitor_c2 import ler_c2
    c2s = sorted(Path(__file__).parent.glob("dados/**/*.C2"))
    if not c2s:
        pytest.skip("sem .C2 em testes/dados")
    with warnings.catch_warnings(record=True) as ws:
        warnings.simplefilter("always", ResourceWarning)
        ler_c2(c2s[0])
        gc.collect()
    assert not [w for w in ws if issubclass(w.category, ResourceWarning)]
