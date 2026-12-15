"""Escritor do arquivo neutro do CAESAR II (.CII): ler → gravar → ler dá o mesmo modelo; o arquivo gravado tem as
mesmas seções, tamanhos de registro e larguras de campo do .CII que o próprio CAESAR gera; modelo feito do zero no
programa vai e volta igual; a análise do modelo relido dá o mesmo resultado."""
import os
import re
from pathlib import Path

import numpy as np
import pytest

from piperan import projeto as PJ
from piperan.caesar import cii_layout as L
from piperan.caesar import cmat
from piperan.caesar import leitor_cii as LC
from piperan.caesar.escrever_cii import escrever_cii, texto_cii
from piperan.modelo import Admissivel, Caso, Curva, Intersecao, Restricao
from piperan.solver import Analise

DADOS = Path(__file__).parent / "dados"
CIIS = sorted(p for p in DADOS.rglob("*") if p.suffix.lower() == ".cii") if DADOS.exists() else []
C2S = sorted(p for p in DADOS.rglob("*") if p.suffix.lower() == ".c2") if DADOS.exists() else []


# ------------------------------------------------------------------------------------------------ comparação
def _desl(dl):
    return [float(x or 0.0) for x in (list(dl or []) + [None] * 9)[:9]]


def _restricoes(mod):
    return sorted((r.no, r.tipo, float(f"{r.rigidez or 0.0:.5e}"), round(r.folga, 4), round(r.atrito, 4), r.cnode,
                   tuple(np.round(r.cos, 5)), r.tag, tuple(np.round(_desl(r.desloc), 5))) for r in mod.restricoes)


def _adm(mod, e):
    por = mod.admissiveis.get(e.aloc_ptr) or {}
    out = []
    for c in range(1, 10):
        a = por.get(c)
        out.append((round(a.Sc or 0.0, 3) if a else 0.0, round((a.Sh[0] or 0.0) if a else 0.0, 3),
                    round((a.f or 1.0) if a else 1.0, 4)))
    sc = max((x[0] for x in out), default=0.0)
    return [(sc,) + x[1:] for x in out]


def comparar(a, b, adm=True):
    assert len(a.elementos) == len(b.elementos)
    for x, y in zip(a.elementos, b.elementos):
        k = (x.de, x.para)
        assert (x.de, x.para, x.material_no) == (y.de, y.para, y.material_no), k
        assert np.allclose(x.d, y.d, atol=1e-4), k
        for c in ("od", "t", "t_isol", "corrosao", "P_hidro", "nu", "rho_tubo", "rho_isol", "rho_fluido"):
            assert np.isclose(getattr(x, c), getattr(y, c), rtol=1e-5, atol=1e-12), (k, c)
        if x.E and y.E:
            assert np.isclose(x.E, y.E, rtol=1e-5), k
        assert np.allclose(x.T, y.T, atol=1e-4) and np.allclose(x.P, y.P, rtol=1e-5, atol=1e-9), k
        assert (x.rigido is None) == (y.rigido is None) and np.isclose(x.rigido or 0, y.rigido or 0, rtol=1e-5), k
        assert (x.curva is None) == (y.curva is None), k
        if x.curva:
            assert np.isclose(x.curva.raio, y.curva.raio, rtol=1e-6) and x.curva.nos == y.curva.nos, k
            assert (x.curva.k_fator or 0) == pytest.approx(y.curva.k_fator or 0)
        assert bool(x.redutor) == bool(y.redutor), k
        if x.redutor:
            for c in ("od2", "t2", "alfa"):
                assert np.isclose(x.redutor.get(c) or 0, y.redutor.get(c) or 0, rtol=1e-6), (k, c)
        assert bool(x.junta) == bool(y.junta), k
        if x.junta:
            for c in ("ka", "kt", "kb", "kr", "id_ef"):
                assert np.isclose(x.junta.get(c) or 0, y.junta.get(c) or 0, rtol=1e-5), (k, c)
        nulo = lambda q: q is None or not np.any(q[0])              # vetor (0, 0, 0) = sem carga (o .CII não grava)
        for u, v in zip(x.uniforme, y.uniforme):
            assert nulo(u) == nulo(v), k
            if nulo(u):
                continue
            if u is not None:
                assert u[1] == v[1] and np.allclose(u[0], v[0], rtol=1e-5, atol=1e-12), k
        if adm:
            assert _adm(a, x) == _adm(b, y), k
    assert _restricoes(a) == _restricoes(b)
    chave = lambda m: sorted((i.no, i.tipo, round(i.sif_in or 0, 5), round(i.sif_out or 0, 5), round(i.t_pad, 4))
                             for i in m.intersecoes)
    assert chave(a) == chave(b)
    fa = {n: [np.zeros(6) if v is None else np.asarray(v) for v in vs] for n, vs in a.forcas.items()}
    fb = {n: [np.zeros(6) if v is None else np.asarray(v) for v in vs] for n, vs in b.forcas.items()}
    assert fa.keys() == fb.keys() and all(np.allclose(fa[n], fb[n], rtol=1e-5) for n in fa)
    pa, pb = a.nos(), b.nos()
    assert all(np.allclose(pa[n], pb[n], atol=1e-3) for n in pa)


def _ida_e_volta(mod, tmp_path, nome="m.cii"):
    p = tmp_path / nome
    avisos = escrever_cii(mod, p)
    return LC.ler(p), avisos, p


# ------------------------------------------------------------------------------------------------ 1. ida e volta
@pytest.mark.skipif(not CIIS, reason="sem .CII em testes/dados")
@pytest.mark.parametrize("arq", CIIS, ids=lambda p: p.parent.name)
def test_ida_e_volta_dos_cii(arq, tmp_path):
    a = LC.ler(arq)
    b, avisos, _ = _ida_e_volta(a, tmp_path)
    comparar(a, b)
    c, _, _ = _ida_e_volta(b, tmp_path, "m2.cii")              # segunda volta: texto idêntico (estável)
    assert texto_cii(b) == texto_cii(c)


@pytest.mark.skipif(not C2S, reason="sem .C2 em testes/dados")
@pytest.mark.parametrize("arq", C2S, ids=lambda p: f"{p.parent.name}-{p.stem}")
def test_c2_gravado_como_cii_le_igual(arq, tmp_path):
    from piperan.caesar.leitor_c2 import ler_c2
    a = ler_c2(arq)
    b, avisos, _ = _ida_e_volta(a, tmp_path)
    comparar(a, b, adm=cmat.disponivel())
    if a.casos:
        assert any("casos de carga" in x for x in avisos)


# ------------------------------------------------------------------------------------------------ 2. estrutura
def _secoes(texto):
    out, nome = {}, None
    for l in texto.splitlines():
        if l.startswith("#$ "):
            nome = l[3:].strip(); out[nome] = []
        else:
            out[nome].append(l)
    return out


def _conferir_control(s):
    """as contagens do CONTROL batem com o tamanho das seções (vale para o .CII do CAESAR e para o nosso)"""
    c = [[int(x) for x in l.split()] for l in s["CONTROL"]]
    n_el = c[0][0]
    assert len(s["ELEMENTS"]) == 15 * n_el
    assert len(s["BEND"]) == 3 * c[1][0] and len(s["RIGID"]) == c[1][1] and len(s["EXPJT"]) == c[1][2]
    assert len(s["RESTRANT"]) == 24 * c[1][3] and len(s["DISPLMNT"]) == 19 * c[1][4]
    assert len(s["FORCMNT"]) == 19 * c[1][5] and len(s["UNIFORM"]) == 6 * c[2][0]
    assert len(s["ALLOWBLS"]) == 28 * c[2][3] and len(s["SIF&TEES"]) == 14 * c[2][4]
    assert len(s["REDUCERS"]) == 2 * c[0][4]
    assert len(s["MISCEL_1"]) == -(-n_el // 6) + 4
    assert len(s["COORDS"]) == 1 + int(s["COORDS"][0])


@pytest.mark.skipif(not CIIS, reason="sem .CII em testes/dados")
@pytest.mark.parametrize("arq", CIIS, ids=lambda p: p.parent.name)
def test_estrutura_igual_a_do_caesar(arq):
    orig = arq.read_bytes().decode("latin1").replace("\r\n", "\n")
    novo = texto_cii(LC.ler(arq))
    so, sn = _secoes(orig), _secoes(novo)
    assert list(so) == list(sn) == L.SECOES
    _conferir_control(so)
    _conferir_control(sn)
    for nome in so:
        if nome in ("RESTRANT", "SIF&TEES", "VERSION"):          # nº de blocos depende de como se agrupa
            continue
        assert len(so[nome]) == len(sn[nome]), nome
    for nome in so:                                              # larguras de campo: mesmos comprimentos de linha
        if so[nome] and sn[nome] and nome not in ("COORDS",):
            larg = lambda ls: {len(l.rstrip()) for l in ls if l.strip() and not l.strip()[0].isalpha()}
            assert larg(sn[nome]) <= larg(so[nome]) | {13}, nome   # 13 = texto vazio "           0"
    assert [len(l) for l in sn["VERSION"]] == [len(l) for l in so["VERSION"]]
    assert sn["UNITS"] == so["UNITS"] and sn["CONTROL"][0].split()[0] == so["CONTROL"][0].split()[0]
    # registro de elemento: 9 linhas de reais (6 × 8 + 5), 2 de texto, cores, 3 de ponteiros (6, 6, 3)
    els = sn["ELEMENTS"]
    for k in range(0, len(els), 15):
        assert [len(re.findall(r"-?\d\.\d{6}E[+-]\d{2}", els[k + q])) for q in range(9)] == [6] * 8 + [5]
        assert els[k + 11].split() == ["-1", "-1"]
        assert [len(els[k + q].split()) for q in (12, 13, 14)] == [6, 6, 3]
        assert len(els[k + 12]) == 15 + 5 * 13 and len(els[k + 14]) == 15 + 2 * 13


def test_arquivo_crlf_latin1(tmp_path):
    mod = _modelo_do_zero()
    mod.elementos[0].nome = "Válvula"
    p = tmp_path / "x.cii"
    escrever_cii(mod, p)
    b = p.read_bytes()
    assert b.count(b"\r\n") == b.count(b"\n") and "Válvula".encode("latin1") in b
    assert LC.ler(p).elementos[0].nome == "Válvula"


# ------------------------------------------------------------------------------------------------ 3. modelo do zero
def _modelo_do_zero():
    mod = PJ.novo("teste")
    e = mod.elementos[0]
    e.od, e.t, e.d = 168.275, 7.112, np.array([3000.0, 0, 0])
    e.T[0], e.T[1], e.P[0], e.P_hidro, e.rho_fluido = 150.0, -20.0, 1.0, 1.5, 1e-6
    e.corrosao, e.t_isol, e.rho_isol = 1.5, 50.0, 1.5e-7
    e.curva = Curva(raio=228.6, nos=[(18, 0.0), (19, "M")])
    PJ.continuar(mod)                                          # 20 → 30: sobe 3 m
    mod.elementos[1].d = np.array([0, 3000.0, 0])
    PJ.continuar(mod)                                          # 30 → 40: válvula (rígido)
    mod.elementos[2].d, mod.elementos[2].rigido = np.array([0, 0, 500.0]), 900.0
    PJ.continuar(mod)                                          # 40 → 50: redução 6" → 4"
    mod.elementos[3].d, mod.elementos[3].redutor = np.array([0, 0, 150.0]), {"od2": 114.3, "t2": 6.02, "alfa": None}
    i = PJ.continuar(mod)                                      # 50 → 60 (4")
    mod.elementos[i].d = np.array([0, 0, 2000.0])
    i = PJ.continuar(mod)                                      # 60 → 70: junta de expansão
    mod.elementos[i].d, mod.elementos[i].junta = np.array([0, 0, 300.0]), {"ka": 500.0, "kt": None, "kb": 2e6,
                                                                            "kr": None, "id_ef": 120.0}
    i = PJ.continuar(mod)                                      # 70 → 80
    mod.elementos[i].d = np.array([1500.0, 0, 0])
    for el in mod.elementos[4:]:
        el.uniforme = [(np.array([0.0, -0.5, 0.0]), False), (np.array([0.3, 0, 0]), True)] + [None] * 7
    mod.restricoes = [Restricao(10, "ANC"), Restricao(30, "+Y", atrito=0.3, tag="S-01"),
                      Restricao(60, "X", rigidez=2000.0, folga=3.0), Restricao(80, "Y", desloc=[5.0] + [None] * 8),
                      Restricao(80, "RX", rigidez=1e8), Restricao(50, "Z", cos=(0.0, 0.6, 0.8)),
                      Restricao(19, "-Y", cnode=0)]
    mod.intersecoes = [Intersecao(30, 3), Intersecao(40, 1, sif_in=1.8, sif_out=2.1, t_pad=6.0)]
    mod.forcas = {60: [np.array([10.0, -200.0, 0, 0, 5000.0, 0])] + [None] * 7 + [np.array([0, 0, 1.0, 0, 0, 0])]}
    mod.admissiveis = {1: {1: Admissivel(Sc=137.9, Sh=[120.0] + [None] * 8, f=0.9), 2: Admissivel(Sh=[137.9] + [None] * 8)}}
    for el in mod.elementos[2:]:
        el.aloc_ptr = 1
    mod.casos = [Caso(1, "OPE", "W+T1+P1")]
    return mod


def test_modelo_feito_no_programa_vai_e_volta(tmp_path):
    a = _modelo_do_zero()
    b, avisos, _ = _ida_e_volta(a, tmp_path)
    comparar(a, b)
    assert [round(x, 6) for x in b.coords[10]] == [0, 0, 0]
    assert any("casos de carga" in x for x in avisos)
    assert any("EXPJT" in x for x in avisos) and any("FORCMNT" in x for x in avisos)
    assert any("DISPLMNT" in x for x in avisos)


def test_avisos_do_que_nao_cabe(tmp_path):
    mod = _modelo_do_zero()
    mod.restricoes += [Restricao(40, "MOLA", mola="projetar"), Restricao(70, "MOLA", rigidez=50.0, carga_fria=900.0,
                                                                         mola="variavel"),
                       Restricao(60, "ANC", desloc=[1.0] + [None] * 8), Restricao(30, "GUI"), Restricao(70, "LIM")]
    mod.elementos[0].tol_fabricacao = 12.5
    b, avisos, _ = _ida_e_volta(mod, tmp_path)
    txt = "\n".join(avisos)
    assert "mola (projetar) no nó 40 NÃO gravada" in txt and "mola no nó 70" in txt
    assert "deslocamento imposto no nó 60" in txt and "GUI/LIM" in txt and "mill tol" in txt
    r = {(x.no, x.tipo): x for x in b.restricoes}
    assert (40, "Y") not in r and r[(70, "Y")].rigidez == pytest.approx(50.0)
    assert np.allclose(r[(70, "X")].cos, [0, 0, 1])               # LIM: ao longo do tubo 60→70 (eixo Z)
    assert (30, "X") in r and (30, "Z") in r                     # GUI em tubo vertical (20→30) = X + Z


def test_analise_do_modelo_relido_igual(tmp_path):
    a = _modelo_do_zero()
    a.restricoes = [r for r in a.restricoes if r.no != 19]     # preparar ainda não aceita restrição em nó de curva
    assert PJ.preparar(a) == []                                # E, ν, densidade do banco antes de gravar (fluxo real)
    b, _, _ = _ida_e_volta(a, tmp_path)
    assert PJ.preparar(b) == []
    for caso in ("W+T1+P1+D1+F1", "W+P1"):
        ra, rb = Analise(a).rodar(caso), Analise(b).rodar(caso)
        assert max(np.abs(ra.u[n] - rb.u[n]).max() for n in ra.u) < 1e-6, caso


@pytest.mark.skipif(not (DADOS / "caso_a" / "MC_OUTPUT.TXT").exists() or not cmat.disponivel(),
                    reason="caso_a ou cmat.BIN ausente")
def test_caso_a_relido_da_o_mesmo_resultado(tmp_path):
    from piperan import casos as C
    from piperan import leitor_entrada as LE
    a = LC.ler(DADOS / "caso_a" / "modelo.CII")
    b, _, _ = _ida_e_volta(a, tmp_path)
    sel = [c for c in LE.casos_da_saida(DADOS / "caso_a" / "MC_OUTPUT.TXT") if c.numero == 6]     # SUS
    ra, rb = C.rodar(a, sel), C.rodar(b, sel)
    for n in ra:
        assert max(np.abs(ra[n].res.u[k] - rb[n].res.u[k]).max() for k in ra[n].res.u) < 1e-6


# ------------------------------------------------------------------------------------------------ tela
def test_salvar_como_cii_pela_tela(tmp_path):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    QtW = pytest.importorskip("PySide6.QtWidgets")
    from interface import app as mod_app
    QtW.QApplication.instance() or QtW.QApplication([])
    j = mod_app.Janela(fora_da_tela=True)
    j.novo_projeto(str(tmp_path / "linha"))
    pfm = j.caminho
    j.mod.elementos[:] = _modelo_do_zero().elementos
    assert j.salvar_como(str(tmp_path / "exportado.cii"))
    p = tmp_path / "exportado.cii"
    assert p.exists() and j.caminho == pfm                       # o projeto continua sendo o .pfm
    assert len(LC.ler(p).elementos) == len(j.mod.elementos)
    assert "Exportado para o CAESAR II" in j.txt_log.toPlainText()
    assert j.salvar_como(str(tmp_path / "outro.pfm")) and j.caminho.suffix == ".pfm"
    j.close()


def test_nome_de_elemento_com_espaco_ida_e_volta(tmp_path):
    """15/dez: nome com espaço ("Flange Pair", do .c2db) quebrava a releitura do .CII: int('Flange')"""
    m = _modelo_do_zero()
    m.elementos[0].nome, m.elementos[1].nome, m.elementos[1].linha = "Flange Pair", "Valvula 3 vias A", "L 01 B"
    b, _, _ = _ida_e_volta(m, tmp_path)
    assert [e.nome for e in b.elementos[:2]] == ["Flange Pair", "Valvula 3 vias A"] and b.elementos[1].linha == "L 01 B"
    assert [len(e.d) for e in b.elementos] == [3] * len(m.elementos)
