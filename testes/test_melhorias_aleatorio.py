"""Botão Melhorias em modelos ALEATÓRIOS (curvas, apoios com e sem atrito, unidirecionais), quente e cheio de água
para passar dos limites. Nenhuma sugestão pode quebrar nem falhar calada; toda sugestão aponta nó do modelo; a
sugestão aplicada deixa o modelo sem erro no Verificar; a testada (menos mola) melhora de verdade.
Achados (15/dez): o pior ponto num nó de curva/auxiliar derrubava o botão (StopIteration/IndexError); "soltar"
ancoragem em tubo vertical punha GUI (inválida) e a sugestão sumia calada."""
import copy

import pytest

from piperan import casos as C
from piperan import edicao, projeto
from piperan import melhorias as M
from piperan.casos_padrao import casos_padrao
from test_verificacao_geral import aleatorio


def _quente(semente):
    m = aleatorio(semente, atrito=0.3 if semente % 2 else 0.0, bidirecional=bool(semente % 3))
    for e in m.elementos:
        e.rho_fluido, e.T[0] = 1e-6, 250.0
    projeto.preparar(m)
    m.casos = casos_padrao(m)
    return m


@pytest.mark.parametrize("semente", range(16))
def test_melhorias_em_modelo_aleatorio(semente):
    m = _quente(semente)
    res = C.rodar(m, pulados=[])
    msgs = []
    sug = M.sugerir(m, res, limite=10.0, progresso=msgs.append)
    assert not [x for x in msgs if "não deu" in x], msgs
    usados = edicao.nos_usados(m)
    for s in sug:
        assert s.no in usados, (s.tipo, s.no, s.titulo)
        assert "nó -" not in s.titulo and "nó -" not in s.motivo, s.titulo
        if s.aplicar:
            mm = copy.deepcopy(m)
            s.aplicar(mm)
            assert not projeto.preparar(mm), (s.titulo, projeto.preparar(mm))
        if s.depois and s.tipo != "mola":
            assert s.ganho > 0, s.resumo()


def test_pior_ponto_em_no_de_curva_nao_derruba_o_botao():
    m = _quente(5)                                                # o pior SUS cai num nó auxiliar do arco
    res = C.rodar(m, pulados=[])
    no = M.piores(res)["SUS"][1]
    assert not any(no in (e.de, e.para) for e in m.elementos)     # o caso continua exercitando o mapeamento
    assert M.sugerir(m, res, limite=10.0)
