"""Biblioteca de specs da máquina (formato do PipeSpec) → corrosão, parede e limite P × T da SPEC da linha.

A spec não dá a T/P da linha: o programa confere a T/P informada contra a curva de limite da classe (decisão do
usuário em 16/dez). ET escolhida pelos códigos dos itens do modelo; empate → limite mais baixo NAS MESMAS
temperaturas (somar os pontos escolhia a curva com menos pontos, mesmo sendo a mais alta — achado em 16/dez)."""
import json
import sys

import numpy as np
import pytest

sys.path.insert(0, ".")
from piperan import abrir as A                      # noqa: E402
from piperan import projeto as PJ                   # noqa: E402
from piperan import specs_locais as L               # noqa: E402
from piperan.modelo import Elemento, Modelo         # noqa: E402

ITENS = [{"family": "Pipes", "item": "Pipe", "code": "T-1", "size": '1/2" - 3/4"', "wall": "S-160"},
         {"family": "Pipes", "item": "Pipe", "code": "T-1", "size": '1" - 1 1/2"', "wall": "S-80"},
         {"family": "Pipes", "item": "Pipe", "code": "T-2", "size": '2" - 3"', "wall": "S-80"},
         {"family": "Fittings", "item": "Elbow", "code": "CV-1", "size": '1/2" - 1 1/2"', "wall": ""}]
BAIXA = [{"t": -29, "p": 19.6}, {"t": 38, "p": 19.6}, {"t": 100, "p": 17.7}, {"t": 150, "p": 15.8},
         {"t": 200, "p": 13.8}]
ALTA_POUCOS = [{"t": 0, "p": 19.7}, {"t": 38, "p": 19.7}, {"t": 100, "p": 17.8}, {"t": 240, "p": 12.4}]     # mais alta, menos pontos


def _et(pasta, nome, specs):
    d = {"et": {"id": nome}, "specs": specs}
    (pasta / f"{nome}.js").write_text(f'(window.PS_DATA = window.PS_DATA || {{}})["{nome}"] = {json.dumps(d)};\n',
                                      encoding="utf-8")


def _spec(curva, itens=ITENS, ca="1.6 mm"):
    return {"code": "B1", "corrosionAllowance": ca, "pressureRating": {"type": "temperature", "points": curva},
            "items": itens}


@pytest.fixture
def biblio(tmp_path, monkeypatch):
    _et(tmp_path, "ET-ALTA", {"B1": _spec(ALTA_POUCOS)})
    _et(tmp_path, "ET-BAIXA", {"B1": _spec(BAIXA)})
    _et(tmp_path, "ET-OUTRA", {"B1": _spec(BAIXA, [{"family": "Pipes", "code": "Z-9", "size": '1"', "wall": "STD"}])})
    monkeypatch.setenv("PIPERFRIM_SPECS", str(tmp_path))
    L.biblioteca.cache_clear()
    return tmp_path


def _mod(t=7.14, corr=0.0):
    m = Modelo()
    m.elementos = [Elemento(10, 20, np.array([1000.0, 0, 0]), od=60.33, t=t, corrosao=corr),
                   Elemento(20, 30, np.array([0, 100.0, 0]), od=60.33, t=t, corrosao=corr, rigido=50.0)]
    return m


def test_escolhe_pelos_codigos_e_no_empate_o_limite_mais_baixo(biblio):
    lib = L.biblioteca(str(L.pasta()))
    et, sp, av = L.escolher("b1", {"T-1", "CV-1"}, lib)
    assert et == "ET-BAIXA"                           # ET-ALTA tem soma de pontos MENOR, mas é a mais alta
    assert "também batem: ET-ALTA" in av[0]
    et, _, _ = L.escolher("B1", {"Z-9"}, lib)
    assert et == "ET-OUTRA"


def test_sem_codigo_que_confirme_nao_aplica(biblio):
    et, sp, av = L.escolher("B1", {"XYZ"}, L.biblioteca(str(L.pasta())))
    assert sp is None and "nenhum código" in av[0]
    _, sp, av = L.escolher("B99", {"T-1"}, L.biblioteca(str(L.pasta())))
    assert sp is None and "não está na biblioteca" in av[0]


def test_aplica_corrosao_confere_parede_e_guarda_limite(biblio):
    m = _mod(t=3.91)                                  # 2" sch 40 no modelo; a spec pede S-80 (5,54 mm)
    m.elementos[1].corrosao = 3.0                     # já informado: não muda
    av = L.aplicar(m, "B1", {"T-1"})
    assert m.elementos[0].corrosao == 1.6 and m.elementos[1].corrosao == 3.0
    assert any("parede do modelo 3.91 mm ≠ spec S-80 (5.54 mm) em NPS 2" in a for a in av)
    assert m.limite_pt["et"] == "ET-BAIXA" and m.limite_pt["pontos"][0] == [-29.0, pytest.approx(1.96)]
    assert not any("parede" in a for a in L.aplicar(_mod(t=5.54), "B1", {"T-1"}))


def test_sem_biblioteca_avisa(tmp_path, monkeypatch):
    monkeypatch.setenv("PIPERFRIM_SPECS", str(tmp_path))
    av = L.aplicar(_mod(), "B1", {"T-1"})
    assert "não encontrada" in av[0]


def test_confere_pressao_contra_o_limite_na_temperatura(biblio):
    m = _mod()
    L.aplicar(m, "B1", {"T-1"})
    for e in m.elementos:
        e.T[:2], e.P[:2] = [60.0, 120.0], [1.0, 1.75]     # 1,75 MPa a 120 °C > 16,94 bar (interpolado)
    av = L.avisos_limite(m)
    assert len(av) == 1 and "projeto (T2/P2): 17.5 bar a 120 °C acima do limite da spec (16.9 bar)" in av[0]
    m.elementos[0].T[0] = m.elementos[1].T[0] = 250.0
    assert any("fora da faixa" in a for a in L.avisos_limite(m))
    for e in m.elementos:
        e.T[:2], e.P[:2] = [60.0, 120.0], [1.0, 1.6]
    assert L.avisos_limite(m) == []
    assert L.avisos_limite(_mod()) == []              # sem limite guardado: nada


def test_limite_vai_para_o_projeto_salvo(biblio, tmp_path):
    m = _mod()
    m.coords = {10: np.zeros(3)}
    L.aplicar(m, "B1", {"T-1"})
    lido = PJ.carregar(PJ.salvar(m, tmp_path / "x.pfm"))
    assert lido.limite_pt == m.limite_pt


def test_pcf_com_piping_spec_usa_a_biblioteca(biblio, tmp_path):
    p = tmp_path / "l.pcf"
    p.write_text("UNITS-BORE INCH\nUNITS-CO-ORDS MM\nPIPELINE-REFERENCE L-1\nPIPING-SPEC B1\n"
                 "PIPE\n    ITEM-CODE T-2\n    END-POINT 0 0 0 2\n    END-POINT 1000 0 0 2\n", encoding="latin1")
    m, av, _ = A.abrir(p)
    assert m.elementos[0].corrosao == 1.6 and m.limite_pt["spec"] == "B1"
    assert any("spec B1 da ET ET-BAIXA" in a for a in av)
