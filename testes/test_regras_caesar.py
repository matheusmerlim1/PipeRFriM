"""Regras do CAESAR achadas na comparação completa com a saída dele (15/dez), cada uma num modelo pequeno:
seção nominal fora do SUS/OCC, circunferencial do EXP pela pressão da própria combinação, admissível liberal com o
maior SL dos sustentados, seção da ponta nos redutores, leitura do REDUCER DATA e BLAS com 1 thread."""
import os
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

from modelos_sinteticos import elemento, em_L, modelo
from piperan import casos as C
from piperan.modelo import Caso, Restricao

P1 = 3.0


def _circ(P, od, t):
    return P * (od - 2 * t) / (2 * t)


def _modelo_corroido():
    mod = em_L(T1=150.0, apoio=False)
    for e in mod.elementos:
        e.P[0] = P1
        e.corrosao = 1.5
    return mod


def test_ope_usa_secao_nominal_e_sus_a_corroida():
    mod = _modelo_corroido()
    mod.casos = [Caso(1, "OPE", "W+T1+P1"), Caso(2, "SUS", "W+P1")]
    r = C.rodar(mod, pulados=[])
    e = mod.elementos[0]
    ope = [t for t in r[1].tensoes if t.trecho == 0]
    sus = [t for t in r[2].tensoes if t.trecho == 0]
    assert ope[0].circ == pytest.approx(_circ(P1, e.od, e.t))
    assert sus[0].circ == pytest.approx(_circ(P1, e.od, e.t - e.corrosao))


def test_exp_circunferencial_vem_da_pressao_da_combinacao():
    mod = _modelo_corroido()
    mod.casos = [Caso(1, "OPE", "W+T1+P1"), Caso(2, "SUS", "W"), Caso(3, "SUS", "W+P1"),
                 Caso(4, "EXP", "L4=L1-L2"), Caso(5, "EXP", "L5=L1-L3")]
    r = C.rodar(mod, pulados=[])
    e = mod.elementos[0]
    assert all(t.circ == pytest.approx(_circ(P1, e.od, e.t)) for t in r[4].tensoes if t.trecho == 0)   # P1 − 0
    assert all(t.circ == 0.0 for t in r[5].tensoes)                                                   # P1 − P1


def test_exp_liberal_com_caso_nao_sustentado_usa_o_maior_sl_dos_sustentados():
    mod = _modelo_corroido()
    mod.casos = [Caso(1, "OPE", "W+T1+P1"), Caso(2, "SUS", "W"), Caso(3, "SUS", "W+P1"),
                 Caso(4, "OPE", "W"), Caso(5, "EXP", "L5=L1-L4")]
    r = C.rodar(mod, pulados=[])
    Sh, Sc, f = C._Sh(mod.elementos[0], mod, 0)                  # quente = T1 do caso L1
    for k, tp in enumerate(r[5].tensoes):
        sl = max(r[2].tensoes[k].codigo, r[3].tensoes[k].codigo)
        assert tp.admissivel == pytest.approx(f * (1.25 * Sc + 0.25 * Sh) + max(Sh - sl, 0.0), rel=1e-9)


def test_redutor_pontas_com_a_secao_de_cada_ponta():
    od2, t2 = 219.075, 8.179                                     # 6" → 8"
    els = [elemento(10, 20, [300, 0, 0], P=[P1] + [0.0] * 8, redutor={"od2": od2, "t2": t2}),
           elemento(20, 30, [3000, 0, 0], od=od2, t=t2, P=[P1] + [0.0] * 8)]
    mod = modelo(els, [Restricao(10, "ANC"), Restricao(30, "ANC")])
    mod.casos = [Caso(1, "OPE", "W+P1")]
    r = C.rodar(mod, pulados=[])
    e = els[0]
    no10 = [tp for tp in r[1].tensoes if tp.no == 10]
    no20 = [tp for tp in r[1].tensoes if tp.no == 20]
    assert no10 and len(no20) == 2                      # 20 = ponta do redutor (Ø2) e começo do tubo de 8"
    assert no10[0].circ == pytest.approx(_circ(P1, e.od, e.t))
    assert all(tp.circ == pytest.approx(_circ(P1, od2, t2)) for tp in no20)


DADOS = Path(__file__).parent / "dados" / "caso_c" / "MC_INPUT.TXT"


@pytest.mark.skipif(not DADOS.exists(), reason="sem os dados de referência locais")
def test_leitor_mc_input_le_o_reducer_data():
    from piperan.leitor_entrada import ler
    mod = ler(DADOS)
    red = [e for e in mod.elementos if e.redutor]
    assert red and all(e.redutor["od2"] > 0 and e.redutor["t2"] > 0 for e in red)


def test_blas_com_uma_thread_ao_importar():
    cod = "import os, piperan; print(os.environ.get('OPENBLAS_NUM_THREADS'), os.environ.get('OMP_NUM_THREADS'))"
    env = {k: v for k, v in os.environ.items() if k not in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS")}
    out = subprocess.run([sys.executable, "-c", cod], cwd=Path(__file__).parents[1], env=env,
                         capture_output=True, text=True, check=True).stdout.split()
    assert out == ["1", "1"]


def test_tabela_de_reacoes_mostra_a_carga_no_suporte_como_o_caesar():
    from PySide6 import QtWidgets as W
    from interface.app import Janela
    from modelos_sinteticos import reto
    W.QApplication.instance() or W.QApplication([])
    m = reto(6000, 2, [Restricao(10, "ANC"), Restricao(30, "ANC")])
    m.casos = [Caso(1, "SUS", "W")]
    j = Janela()
    j.mod, j.resultados = m, C.rodar(m, pulados=[])
    j.cb_caso.clear()
    j.cb_caso.addItem("L1", 1)
    j._mostrar_caso()
    fy = [float(j.tab_r.item(r, 3).text().replace(",", ".")) for r in range(j.tab_r.rowCount())]
    assert len(fy) == 2 and all(v < 0 for v in fy), fy          # peso empurra o suporte para baixo
    j.close()


def test_alt_sus_nao_impoe_a_folga_fechada_no_ope():
    """folga que fecha no OPE: o Alt-SUS usa o apoio ativo, mas sem empurrar o tubo até a folga (efeito térmico) —
    caso_b: flexão do Alt-SUS ia a 67 MPa onde o CAESAR dá 1,2"""
    from modelos_sinteticos import reto
    Ts = [150.0] + [0.0] * 8
    m = reto(6000, 6, [Restricao(10, "ANC"), Restricao(40, "+Y"), Restricao(70, "X", folga=2.0)], T=list(Ts))
    m.casos = [Caso(1, "OPE", "W+T1"), Caso(2, "Alt-SUS", "W"), Caso(3, "SUS", "W")]
    r = C.rodar(m, pulados=[])
    k = next(i for i, q in enumerate(m.restricoes) if q.tipo == "X")
    assert abs(r[1].res.reacoes[k][0]) > 1000                    # no OPE a folga fecha e a guia segura a dilatação
    assert max(abs(t.axial) for t in r[2].tensoes) < 1.0         # Alt-SUS: só o peso — sem os 2 mm impostos
    assert max(t.codigo for t in r[2].tensoes) == pytest.approx(max(t.codigo for t in r[3].tensoes), rel=0.05)
