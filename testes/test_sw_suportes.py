"""Suportes do SolidPlant na montagem da linha (.SLDASM) → restrições (piperan.sw_suportes).

Linha real conferida em 16/dez (cópia local): o suporte PIP-SUP-nnn vem SUPRIMIDO na montagem — sem peça carregada,
só a posição; as propriedades (OriginalFile "Pipe Guide D") vêm abrindo a peça. Antes ele era pulado (suprimido) e
a linha ficava sem apoio. A mesma linha tinha tubos de 0,1 mm entre curvas encostadas, que davam elemento DE = PARA."""
import sys

import numpy as np
import pytest

sys.path.insert(0, ".")
from piperan import projeto as PJ                    # noqa: E402
from piperan import solidworks as S                  # noqa: E402
from piperan import sw_suportes as SS                # noqa: E402
from piperan.pcf import converter_dados              # noqa: E402

RZ90 = [0, 1, 0, -1, 0, 0, 0, 0, 1]                  # x local → Leste
VERT = [0, 0, 1, 0, 1, 0, -1, 0, 0]                  # x local → Cima
MONT = {"TAG": "L-1", "SPEC": "B10"}


def peca(tipo, portas, R=RZ90, t=(0, 0, 0), **pr):
    return {"props": {"Type": tipo, "MAIN_SIZE": "1+1/2", "WALL_TH_M": "5.08", **pr},
            "transform": list(R) + list(t) + [1, 0, 0, 0],
            "refpoints": [(f"Port{i + 1}", [x / 1000 for x in p]) for i, p in enumerate(portas)]}


def suporte(modelo, t, codigo="PIP-SUP-001", suprimido=True):
    return {"nome": f"{codigo}-1", "caminho": f"X:\\proj\\Pipe Support\\{codigo}.SLDPRT", "suprimido": suprimido,
            "transform": [1, 0, 0, 0, 1, 0, 0, 0, 1] + list(t) + [1, 0, 0, 0],
            "props": {"Type": "SUPPORT", "ITEM_CODE": codigo, "OriginalFile": modelo}}


def _abrir(pecas):
    d, av = S.ler_pecas(MONT, pecas)
    m, av2 = converter_dados(d)
    return m, av + av2


def test_guia_suprimida_vira_apoio_e_guia_no_meio_do_tubo():
    # tubo de 4 m para o Leste (SW +Y); guia a 1,5 m (SW y = 1,5)
    m, av = _abrir([peca("PIPE", [(0, 0, 0), (4000, 0, 0)]), suporte("Pipe Guide D", (0, 1.5, 0))])
    assert [round(float(e.d[0])) for e in m.elementos] == [1500, 2500]
    assert sorted(r.tipo for r in m.restricoes) == ["+Y", "GUI"]
    assert {r.no for r in m.restricoes} == {20} and m.restricoes[0].tag == "PIP-SUP-001"
    assert any("PIP-SUP-001 (Pipe Guide D) → +Y + GUI: confira" in a for a in av)
    assert PJ.preparar(m) == []


def test_guia_em_tubo_vertical_vira_x_e_z():
    m, _ = _abrir([peca("PIPE", [(0, 0, 0), (3000, 0, 0)], R=VERT), suporte("Pipe Guide A", (0, 0, 1.0))])
    assert sorted(r.tipo for r in m.restricoes) == ["X", "Z"]


@pytest.mark.parametrize("modelo, esperado", [
    ("PIPE SHOE A", ["+Y"]), ("Pipe Support AA", ["+Y"]), ("Pipe Hanger B", ["+Y"]),
    ("Pipe Clamp B1", ["+Y", "GUI"]), ("U-Bolt", ["+Y", "GUI"]), ("Pipe Spring Hanger A", ["MOLA"])])
def test_modelos_do_catalogo(modelo, esperado):
    assert SS.tipos(modelo) == (esperado, True)


def test_modelo_desconhecido_presume_apoio_e_avisa():
    m, av = _abrir([peca("PIPE", [(0, 0, 0), (4000, 0, 0)]), suporte("Qualquer Coisa", (0, 2.0, 0))])
    assert [r.tipo for r in m.restricoes] == ["+Y"]
    assert any("não reconhecido" in a for a in av)


def test_mola_sai_para_projetar():
    m, _ = _abrir([peca("PIPE", [(0, 0, 0), (4000, 0, 0)]), suporte("Pipe Spring Hanger A", (0, 2.0, 0))])
    assert [(r.tipo, r.mola) for r in m.restricoes] == [("MOLA", "projetar")]


def test_suporte_fora_do_eixo_vai_ao_eixo_e_longe_e_ignorado():
    pecas = [peca("PIPE", [(0, 0, 0), (4000, 0, 0)]),
             suporte("PIPE SHOE A", (0, 1.0, -0.05), "PIP-SUP-002"),       # 50 mm abaixo do eixo
             suporte("PIPE SHOE A", (0, 3.0, -2.0), "PIP-SUP-003")]        # 2 m longe
    m, av = _abrir(pecas)
    assert [r.tag for r in m.restricoes] == ["PIP-SUP-002"]
    assert any("PIP-SUP-002: origem a 50 mm do eixo" in a for a in av)
    assert any("PIP-SUP-003: a 2000 mm" in a and "ignorado" in a for a in av)


def test_tubo_de_comprimento_nulo_entre_curvas_e_ignorado():
    r = 57.15
    pecas = [peca("PIPE", [(0, 0, 0), (1000 - r, 0, 0)]),
             peca("ELBOW-90", [(-r, 0, 0), (0, 0, r)], t=(0, 1.0, 0)),
             peca("PIPE", [(0, 0, r), (0, 0, r + 0.1)], t=(0, 1.0, 0)),                 # toco de 0,1 mm
             peca("PIPE", [(0, 0, r + 0.1), (0, 0, 1000)], t=(0, 1.0, 0))]
    m, av = _abrir(pecas)
    assert all(e.de != e.para for e in m.elementos)
    assert any("comprimento nulo" in a for a in av)
    assert np.allclose(sum(e.d for e in m.elementos), [1000, 1000, 0], atol=0.2)
