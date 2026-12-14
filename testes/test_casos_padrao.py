"""Casos de carga padrão (regra de casos recomendados do CAESAR) para modelos sem casos (PCF, .CII)."""
from pathlib import Path

import pytest

from piperan import leitor_entrada as LE
from piperan.casos_padrao import casos_padrao

D = Path(__file__).parent / "dados" / "caso_a"


@pytest.mark.skipif(not D.exists(), reason="dados do caso_a ficam só na máquina")
def test_casos_iguais_aos_recomendados_pelo_caesar():
    mod = LE.ler(D / "MC_INPUT.TXT")
    nossos = [(c.numero, c.tipo, c.definicao) for c in casos_padrao(mod)]
    caesar = [(c.numero, c.tipo, c.definicao) for c in LE.casos_da_saida(D / "MC_OUTPUT.TXT")]
    assert nossos == caesar
