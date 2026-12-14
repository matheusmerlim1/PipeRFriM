"""Regressão contra o CAESAR II 14 (caso A: 2" API-5L B, 10 curvas, 10 tês, +Y com atrito 0,3, B31.3-2022).

Tolerâncias = estado atual (14/dez/2026). Diferenças conhecidas: flexibilidade e SIF de tê da B31J (o CAESAR insere
um nó no ramal de cada tê) — por isso os casos EXP ainda não são cobrados ponto a ponto.
"""
from pathlib import Path

import numpy as np
import pytest

from piperan import casos as C
from piperan.caesar import cmat
from piperan.comparar import comparar
from piperan.leitor_entrada import casos_da_saida, ler
from piperan.solver import Analise

D = Path(__file__).parent / "dados" / "caso_a"
ENT, SAI = D / "MC_INPUT.TXT", D / "MC_OUTPUT.TXT"


def test_leitura_do_modelo():
    m = ler(ENT)
    assert len(m.elementos) == 93
    assert sum(e.curva is not None for e in m.elementos) == 10
    assert sum(e.rigido is not None for e in m.elementos) == 26
    assert len(m.restricoes) == 27 and len(m.intersecoes) == 10
    e = m.elementos[0]
    assert np.isclose(e.E, 202705.856) and np.isclose(e.P[1], 0.343) and e.material_no == 305
    casos = casos_da_saida(SAI)
    assert [c.definicao for c in casos][:2] == ["WW+HP", "W+T1+P2"]


@pytest.fixture(scope="module")
def linhas():
    if not cmat.disponivel():
        pytest.skip("banco de materiais do CAESAR (cmat.BIN) não instalado")
    return {l["caso"]: l for l in comparar(ENT, SAI)[0]}


def test_peso_deslocamentos_e_reacoes(linhas):
    l = linhas[6]                                       # SUS W
    assert l["du"] < 0.03 and l["dr"] < 0.04 * l["ref_r"]


def test_tensao_sustentada(linhas):
    for n in (6, 7):
        l = linhas[n]
        assert l["pior_nosso"][1] == l["pior_ref"][1]
        assert abs(l["pior_nosso"][0] - l["pior_ref"][0]) < 0.5
        assert l["dif_tensao_mediana"] < 0.02


def test_termico_converge_e_ancoragens(linhas):
    """regressão 14/dez: atrito reativado com deslizamento zerado fazia o +Y do nó 880 alternar sem convergir"""
    for n in (2, 4):
        assert not linhas[n]["avisos"]
        assert linhas[n]["du"] < 0.15


def test_dilatacao_do_banco_do_caesar():
    if not cmat.disponivel():
        pytest.skip("cmat.BIN ausente")
    assert np.isclose(cmat.deformacao_termica(25.0, numero=305), 4.26e-5, rtol=2e-3)
    assert np.isclose(cmat.deformacao_termica(55.0, numero=305), 3.787e-4, rtol=2e-3)


def test_ancoragens_140_180_forca_axial():
    """trecho reto entre ancoragens: força = E·A·ε — 151 624 N no CAESAR (caso 4)"""
    if not cmat.disponivel():
        pytest.skip("cmat.BIN ausente")
    m = ler(ENT)
    an = Analise(m)
    r = an.rodar("W+T2+P2")
    k = next(i for i, q in enumerate(m.restricoes) if q.no == 140)
    assert np.isclose(-r.reacoes[k][0], -151624.0, rtol=0.01)
