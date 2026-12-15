"""PCF -> Modelo sem o PCFInterface do CAESAR.

Parte 1 (sintética, roda em qualquer máquina): regras do conversor, uma por teste — cada erro achado vira teste.
Parte 2 (local, dados em testes/dados/, fora do git): o modelo tem de ser FISICAMENTE igual ao que o PCFInterface
gerou do mesmo PCF (teste1, 1001-P) e o caminho iso -> PCF -> ajuste -> análise tem de dar o resultado do CAESAR
(caso A).
"""
import json
import os
from pathlib import Path

import numpy as np
import pytest

from piperan import ajuste, comparar, pcf
from piperan.comparar_modelos import equivalencia

D = Path(__file__).parent / "dados"
CAB = "ISOGEN-FILES ISOGEN.FLS\nUNITS-BORE MM\nUNITS-CO-ORDS MM\nUNITS-WEIGHT KGS\nPIPELINE-REFERENCE T1\n"


def _pt(p, b=152.4):
    return f"{p[0]:.4f} {p[1]:.4f} {p[2]:.4f} {b:.4f}"


def tubo(a, b, bore=152.4, extra=""):
    return f"PIPE\n    END-POINT {_pt(a, bore)}\n    END-POINT {_pt(b, bore)}\n{extra}"


def gravar(tmp_path, corpo, nome="t.pcf"):
    p = tmp_path / nome
    p.write_text(CAB + corpo, encoding="latin1")
    return pcf.converter(p)


def test_eixos_e_numeracao(tmp_path):
    mod, _ = gravar(tmp_path, tubo((0, 0, 0), (1000, 0, 0)) + tubo((1000, 0, 0), (1000, 500, 0)) +
                    "SUPPORT\n    CO-ORDS " + _pt((0, 0, 0)) + "\n    SKEY ANCH\n")
    e = mod.elementos
    assert [(x.de, x.para) for x in e] == [(10, 20), (20, 30)]
    assert np.allclose(e[0].d, [1000, 0, 0]) and np.allclose(e[1].d, [0, 0, -500])      # Z = −Norte
    assert np.isclose(e[0].od, 168.275) and np.isclose(e[0].t, 7.112)                    # 6" STD
    assert [(r.no, r.tipo) for r in mod.restricoes] == [(10, "ANC")]


def test_sem_banco_do_caesar_usa_aco_carbono_e_analisa(tmp_path, monkeypatch):
    """máquina sem CAESAR: o PCF ainda vira um modelo analisável (E, ν e densidade do aço carbono; A106 B)"""
    from piperan.caesar import cmat
    from piperan.solver import Analise
    monkeypatch.setattr(cmat, "disponivel", lambda: False)
    pcf._material_nome.cache_clear() if hasattr(pcf._material_nome, "cache_clear") else None
    mod, _ = gravar(tmp_path, tubo((0, 0, 0), (3000, 0, 0)) +
                    "SUPPORT\n    CO-ORDS " + _pt((0, 0, 0)) + "\n    SKEY ANCH\n")
    e = mod.elementos[0]
    assert np.isclose(e.E, 202705.856, rtol=1e-6) and e.nu == 0.292 and e.rho_tubo > 7.8e-6
    assert e.material == "A106 B"
    r = Analise(mod).rodar("W")
    assert r.u[20][1] < 0


def test_tubos_colineares_viram_um_elemento(tmp_path):
    mod, _ = gravar(tmp_path, tubo((0, 0, 0), (300, 0, 0)) + tubo((300, 0, 0), (1000, 0.3, 0)))
    assert len(mod.elementos) == 1 and np.isclose(mod.elementos[0].L, 1000, atol=0.1)


def test_curva_no_vertice_e_raio_longo(tmp_path):
    R = 228.6
    corpo = (tubo((0, 0, 0), (1000 - R, 0, 0)) +
             f"ELBOW\n    END-POINT {_pt((1000 - R, 0, 0))}\n    END-POINT {_pt((1000, 0, R))}\n"
             f"    CENTRE-POINT 1000 0 0\n    SKEY ELBW\n    ANGLE 9000\n    BEND-RADIUS 228.0\n" +
             tubo((1000, 0, R), (1000, 0, 1000)))
    mod, _ = gravar(tmp_path, corpo)
    e = mod.elementos[0]
    assert np.allclose(e.d, [1000, 0, 0]) and e.curva and np.isclose(e.curva.raio, 228.6)   # 228,0 -> 1,5 × NPS
    assert e.curva.nos == [(e.para - 1, "M"), (e.para - 2, 0.0)]


def test_raio_da_geometria_sem_bend_radius(tmp_path):
    corpo = (f"ELBOW\n    END-POINT {_pt((0, 0, 0))}\n    END-POINT {_pt((383.3, 0, 383.3))}\n"
             f"    CENTRE-POINT 383.3 0 0\n    SKEY ELBW\n    ANGLE 9000\n" + tubo((383.3, 0, 383.3), (383.3, 0, 900)))
    mod, _ = gravar(tmp_path, corpo)
    assert np.isclose(mod.elementos[0].curva.raio, 383.3, atol=0.01)       # 1001-P: o CAESAR usa a geometria


def test_curva_pequena_e_reta(tmp_path):
    corpo = (tubo((0, 0, 0), (500, 0, 0)) +
             f"ELBOW\n    END-POINT {_pt((500, 0, 0))}\n    END-POINT {_pt((510, 0.4, 0))}\n"
             f"    CENTRE-POINT 505 0 0\n    SKEY ELBW\n    ANGLE 300\n" + tubo((510, 0.4, 0), (1000, 20, 0)))
    mod, av = gravar(tmp_path, corpo)
    assert not any(e.curva for e in mod.elementos) and any("trecho reto" in a for a in av)


def test_rigidos_seguidos_juntam_com_juntas_e_somam_peso(tmp_path):
    fl = lambda a, b: f"FLANGE\n    END-POINT {_pt(a)}\n    END-POINT {_pt(b)}\n    SKEY FLWN\n    COMPONENT-ATTRIBUTE8 20 KG\n"
    corpo = (tubo((0, 0, 0), (500, 0, 0)) + fl((500, 0, 0), (600, 0, 0)) +
             f"GASKET\n    END-POINT {_pt((600, 0, 0))}\n    END-POINT {_pt((603, 0, 0))}\n" +
             f"VALVE\n    END-POINT {_pt((603, 0, 0))}\n    END-POINT {_pt((903, 0, 0))}\n    SKEY VVFL\n"
             f"    COMPONENT-ATTRIBUTE8 100 KG\n" + fl((903, 0, 0), (1003, 0, 0)) + tubo((1003, 0, 0), (1500, 0, 0)))
    mod, _ = gravar(tmp_path, corpo)
    rig = [e for e in mod.elementos if e.rigido is not None]
    assert len(rig) == 1 and np.isclose(rig[0].L, 503) and np.isclose(rig[0].rigido, 140 * 9.80665)


def test_suporte_no_meio_do_tubo_divide(tmp_path):
    corpo = (tubo((0, 0, 0), (2000, 0, 0)) + "SUPPORT\n    CO-ORDS " + _pt((800, 0, 0)) +
             "\n    SUPPORT-DIRECTION WEST\n    SKEY 01HG\n    NAME GenericGuide_1\n")
    mod, _ = gravar(tmp_path, corpo)
    assert len(mod.elementos) == 2 and [r.tipo for r in mod.restricoes] == ["X"]      # 1001-P: guia WEST = X


def test_te_no_centro_e_tipo(tmp_path):
    corpo = (tubo((0, 0, 0), (900, 0, 0)) +
             f"TEE\n    END-POINT {_pt((900, 0, 0))}\n    END-POINT {_pt((1100, 0, 0))}\n    CENTRE-POINT 1000 0 0\n"
             f"    BRANCH1-POINT {_pt((1000, 100, 0))}\n    SKEY TE**\n" +
             tubo((1100, 0, 0), (2000, 0, 0)) + tubo((1000, 100, 0), (1000, 800, 0)))
    mod, _ = gravar(tmp_path, corpo)
    assert len(mod.intersecoes) == 1 and mod.intersecoes[0].tipo == 3
    centro = mod.intersecoes[0].no
    assert sum(centro in (e.de, e.para) for e in mod.elementos) == 3


def test_canto_sem_curva_mantem_no(tmp_path):
    mod, _ = gravar(tmp_path, tubo((0, 0, 0), (1000, 0, 0)) + tubo((1000, 0, 0), (1000, 0, 800)))
    assert len(mod.elementos) == 2          # (o PCFInterface ligaria em diagonal — diferença proposital)


# ---------------------------------------------------------------- contra o PCFInterface (dados locais)
PARES = [("pcf_caesar/teste1.pcf", "pcf_caesar/teste1.C2"), ("pcf_caesar/1001-P-Input.pcf", "pcf_caesar/1001-P.C2")]


@pytest.mark.parametrize("p,c2", PARES)
def test_igual_ao_pcfinterface(p, c2):
    if not (D / p).exists():
        pytest.skip("dados locais ausentes")
    from piperan.caesar import cmat
    from piperan.caesar.leitor_c2 import ler_c2
    if not cmat.disponivel():
        pytest.skip("cmat.BIN ausente")
    nosso, _ = pcf.converter(D / p)
    ref = ler_c2(D / c2)
    # 15/dez: REDUCER do PCF vira redutor (antes: tubo reto). Onde o .C2 do PCFInterface tem redução legível (teste1),
    # a nossa tem o mesmo Ø2; no 1001-P o registro de redução tem layout desconhecido (o leitor avisa e não usa)
    red = lambda m: sorted((round(e.od), round(e.redutor["od2"])) for e in m.elementos if e.redutor)   # mm inteiros
    assert set(red(ref)) <= set(red(nosso))
    if "teste1" in p:
        assert red(nosso) == red(ref) == [(168, 273)]
    for m in (nosso, ref):                                       # o resto: geometria
        for e in m.elementos:
            e.redutor = None
    assert equivalencia(nosso, ref) == []
    chave = lambda m: sorted((r.tipo for r in m.restricoes))
    assert chave(nosso) == chave(ref)
    assert sorted(i.tipo for i in nosso.intersecoes) == sorted(i.tipo for i in ref.intersecoes)


def test_iso_pcf_ajuste_analise_igual_ao_caesar():
    A = D / "caso_a"
    if not (A / "parametros.json").exists():
        pytest.skip("dados locais ausentes")
    from piperan.caesar import cmat, leitor_cii
    from piperan.leitor_entrada import casos_da_saida
    if not cmat.disponivel():
        pytest.skip("cmat.BIN ausente")
    mod, _ = pcf.converter(A / "modelo.pcf")
    par = json.load(open(A / "parametros.json", encoding="utf-8"))
    for p in par:
        p["rede"] = json.load(open(A / "leitura" / (os.path.splitext(p["arquivo"])[0] + ".json"), encoding="utf-8"))
    r = ajuste.ajustar(mod, par)
    assert r["elementos"] == len(mod.elementos) and r["restricoes"] == 27
    casos = [c for c in casos_da_saida(A / "MC_OUTPUT.TXT") if c.numero in (2, 4, 6, 7)]
    res = {l["caso"]: l for l in comparar.comparar_por_posicao(mod, leitor_cii.ler(A / "modelo.CII"),
                                                              A / "MC_OUTPUT.TXT", casos=casos)}
    assert res[6]["du"] < 0.05 and res[7]["du"] < 0.05                 # SUS
    assert abs(res[7]["pior_nosso"] - res[7]["pior_ref"]) < 0.5
    assert res[2]["du"] < 0.1 and res[4]["du"] < 0.2                   # OPE térmico com atrito
    assert res[4]["dr"] < 0.03 * res[4]["ref_r"]


def test_abrir_pcf_aplica_parametros_json_ao_lado(tmp_path):
    """15/dez: ajuste.ajustar (porte do Modelador) só era usado nos testes — abrir um .pcf ignorava o parametros.json"""
    A = D / "caso_a"
    if not (A / "parametros.json").exists():
        pytest.skip("dados locais ausentes")
    from piperan.abrir import abrir
    from piperan.caesar import cmat
    if not cmat.disponivel():
        pytest.skip("cmat.BIN ausente")
    mod, avisos, _ = abrir(A / "modelo.pcf")
    assert any(a.startswith("parametros.json aplicado") for a in avisos), avisos
    assert len(mod.restricoes) == 27
    so = tmp_path / "modelo.pcf"                                   # sem parametros.json: o PCF como veio
    so.write_bytes((A / "modelo.pcf").read_bytes())
    mod2, avisos2, _ = abrir(so)
    assert not any("parametros.json" in a for a in avisos2)
    assert any(e.T[1] for e in mod.elementos) and not any(e.T[1] for e in mod2.elementos)   # T2 só vem do parametros
