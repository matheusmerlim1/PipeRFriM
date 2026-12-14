"""Dilatação térmica sem o banco do CAESAR nem a ficha do Projeto Uva (máquina de usuário): tabela embutida."""
import numpy as np

from piperan import materiais
from piperan.caesar import cmat


def test_tabela_embutida_quando_nao_ha_banco(monkeypatch, tmp_path):
    monkeypatch.setattr(cmat, "disponivel", lambda: False)
    monkeypatch.setattr(materiais, "FICHA_FISICAS", tmp_path / "nao_existe.json")
    materiais._te1.cache_clear()
    try:
        eps = materiais.deformacao_termica("A106 B", 150.0, 20.0)
        assert np.isclose(eps, 12.4e-6 * 130, rtol=1e-9)                    # TE-1 grupo 1, coluna B a 150 °C
        assert materiais.deformacao_termica("API-5L B", 20.0, 20.0) == 0.0
    finally:
        materiais._te1.cache_clear()


def test_embutida_perto_do_caesar():
    """a reserva (II-D atual) fica a poucos % do valor do CAESAR — só é usada quando não há banco"""
    if not cmat.disponivel():
        return
    T, C = materiais._TE1_EMBUTIDA["iid-te-1-0"]
    B = np.interp(150.0, T, C)
    e_res = (B * 130 - np.interp(21.11, T, C) * 1.11) * 1e-6
    e_cae = materiais.deformacao_termica("A106 B", 150.0, 21.11)
    assert abs(e_res / e_cae - 1) < 0.06


def test_material_sem_admissivel_nao_derruba_a_analise():
    """regressão: PCF sem material → nº 1 do CAESAR ("LOW CARBON", sem tabela B31.3) derrubava a análise inteira
    com KeyError; agora as tensões saem, o admissível fica em branco e o caso avisa"""
    from modelos_sinteticos import reto
    from piperan import casos as C
    from piperan.modelo import Caso, Restricao
    mod = reto(restricoes=[Restricao(10, "ANC"), Restricao(70, "ANC")], material="SEM DADOS", material_no=0)
    mod.casos = [Caso(1, "SUS", "W"), Caso(2, "SUS", "W"), Caso(3, "EXP", "L3=L1-L2")]
    res = C.rodar(mod)
    sus = res[1]
    assert sus.tensoes and all(t.codigo > 0 for t in sus.tensoes) and sus.pior is None
    assert sus.aprovado is None and any("sem admissível" in a for a in sus.res.avisos)
    assert res[3].aprovado is None and res[3].tensoes
