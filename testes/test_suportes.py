"""Suportes do modelo (pedido de 16/dez): biblioteca de suportes PRONTOS (desenho + restrições) e suporte importado
do SOLIDWORKS com o desenho de como foi criado (malha da peça); o usuário escolhe mostrar o desenho dos suportes e/ou
só as notações das restrições."""
import sys

import numpy as np
import pytest

sys.path.insert(0, ".")
from piperan import projeto as PJ                    # noqa: E402
from piperan import solidworks as SW                 # noqa: E402
from piperan import suportes as SP                   # noqa: E402
from piperan.modelo import Elemento, Modelo          # noqa: E402
from piperan.pcf import converter_dados              # noqa: E402


def _linha():
    m = Modelo()
    m.elementos = [Elemento(10, 20, np.array([3000.0, 0, 0]), od=168.3, t=7.11),
                   Elemento(20, 30, np.array([3000.0, 0, 0]), od=168.3, t=7.11),
                   Elemento(30, 40, np.array([0, 3000.0, 0]), od=168.3, t=7.11)]
    m.coords = {10: np.zeros(3)}
    return m


@pytest.mark.parametrize("chave", list(SP.BIBLIOTECA))
def test_cada_suporte_pronto_cria_as_restricoes_com_a_tag(chave):
    m = _linha()
    s = SP.criar(m, 20, chave)
    rs = [r for r in m.restricoes if r.tag == s["tag"]]
    assert [(r.tipo, r.atrito) for r in rs] == SP.BIBLIOTECA[chave][1]
    assert all(r.no == 20 for r in rs) and m.suportes == [{"tag": "S-1", "modelo": chave, "fonte": "biblioteca"}]
    assert all(r.mola == "projetar" for r in rs if r.tipo == "MOLA")


def test_guia_em_tubo_vertical_vira_x_e_z_e_tags_nao_repetem():
    m = _linha()
    SP.criar(m, 20, "sapata")
    s = SP.criar(m, 40, "sapata_guia")                          # nó 40: fim do trecho vertical
    assert s["tag"] == "S-2"
    assert sorted(r.tipo for r in m.restricoes if r.tag == "S-2") == ["X", "Z"]


def test_desenho_segue_a_restricao_pela_tag():
    m = _linha()
    SP.criar(m, 20, "sapata")
    SP.criar(m, 30, "tirante")
    m.restricoes[0].no = 21                                     # nó renumerado: o desenho vai junto
    assert [(s["tag"], n) for s, n in SP.onde(m)] == [("S-1", 21), ("S-2", 30)]
    m.restricoes = [r for r in m.restricoes if r.tag != "S-2"]  # restrição apagada: o desenho some
    assert [s["tag"] for s, _ in SP.onde(m)] == ["S-1"]
    assert SP.remover(m, "S-1") == 1 and m.suportes == [] and m.restricoes == []


def test_suportes_vao_para_o_projeto_salvo(tmp_path):
    m = _linha()
    SP.criar(m, 20, "sapata_guia_batente")
    m.suportes.append(SP.importado("PIP-SUP-9", "Pipe Guide D", np.zeros((2, 3, 3))))
    lido = PJ.carregar(PJ.salvar(m, tmp_path / "s.pfm"))
    assert lido.suportes == m.suportes and len(lido.restricoes) == 3


def test_suporte_importado_traz_a_malha_relativa_ao_no_nos_eixos_do_caesar():
    """peça do suporte: triângulo com um vértice 100 mm acima do eixo (z local = cima no SOLIDWORKS)"""
    ident = [1, 0, 0, 0, 1, 0, 0, 0, 1]
    tubo = {"props": {"Type": "PIPE", "MAIN_SIZE": "6", "WALL_TH_M": "7.11"}, "transform": ident + [0, 0, 0, 1, 0, 0, 0],
            "refpoints": [("Port1", [0, 0, 0]), ("Port2", [0, 4.0, 0])]}         # SW +Y = Leste
    sup = {"nome": "PIP-SUP-001-1", "caminho": "X:\\p\\Pipe Support\\PIP-SUP-001.SLDPRT", "suprimido": True,
           "transform": ident + [0, 1.5, 0, 1, 0, 0, 0],
           "props": {"Type": "SUPPORT", "ITEM_CODE": "PIP-SUP-001", "OriginalFile": "Pipe Guide D"},
           "malha": [[[0, 0, 0.1], [0.05, 0, 0], [0, 0.05, 0]]]}
    d, _ = SW.ler_pecas({"TAG": "L"}, [tubo, sup])
    m, _ = converter_dados(d)
    (s,) = m.suportes
    assert s["fonte"] == "importado" and s["modelo"] == "Pipe Guide D" and s["chave"] == "sapata_guia"
    tri = np.array(s["tri"])
    assert np.allclose(tri[0, 0], [0, 100, 0])                 # 100 mm acima → +Y do CAESAR
    assert np.allclose(tri[0, 2], [50, 0, 0])                  # SW +Y (Leste) → +X do CAESAR
    assert [(s_["tag"], n) for s_, n in SP.onde(m)] == [("PIP-SUP-001", 20)]


def test_desenho_parametrico_e_importado():
    pytest.importorskip("pyvista")
    from interface.suportes3d import pecas
    for chave in SP.BIBLIOTECA:
        ms = pecas({"modelo": chave}, [0, 0, 0], 84.0, [1, 0, 0])
        assert ms and all(x.n_points for x in ms)
        b = np.array([x.bounds for x in ms])
        assert b[:, 0].min() < 0 < b[:, 1].max()                # centrado no nó
    (m,) = pecas({"tri": [[[0, 0, 0], [1, 0, 0], [0, 1, 0]]]}, [10, 20, 30], 84.0, [1, 0, 0])
    assert m.n_cells == 1 and np.allclose(m.points[0], [10, 20, 30])


def test_tela_suporte_pronto_e_liga_desliga_o_desenho(tmp_path):
    pytest.importorskip("pyvistaqt")
    from PySide6 import QtWidgets
    from interface import ferramentas_ui as F
    from interface.app import Janela
    QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    j = Janela(fora_da_tela=True)
    j.novo_projeto(str(tmp_path / "p"))
    j.mod = _linha()
    j.entrada.carregar(j.mod, 0)
    assert F.suporte_pronto(j, 20, "sapata_guia")
    assert [r.tipo for r in j.mod.restricoes] == ["+Y", "GUI"]
    j._redesenhar(reset=True)
    v = j.vista
    assert "suportes" in v.pl.actors and "apoios_VERT" in v.pl.actors
    v.ck_suportes.setChecked(False)                            # só as notações das restrições
    assert "suportes" not in v.pl.actors and "apoios_VERT" in v.pl.actors
    v.ck_suportes.setChecked(True)
    v.ck_apoios.setChecked(False)                              # só o desenho
    assert "suportes" in v.pl.actors and "apoios_VERT" not in v.pl.actors
    assert not F.suporte_pronto(j, 999, "sapata")
