"""Linha do SolidPlant lida direto da montagem do SOLIDWORKS (.SLDASM), sem PCF: piperan.solidworks.ler_pecas.

As peças sintéticas reproduzem o que a API devolve numa linha real (Type, MAIN_SIZE, WALL_TH_M, WEIGHT_DRY, ITEM_CODE,
pontos Port1..N na coordenada da peça em m, Transform2 = [R por linhas, t em m, escala]): a mesma linha lida pelo
PCF do SolidPlant e pela montagem dá o mesmo modelo (conferido em 16/dez numa linha de 1 1/2" com 2 curvas, 4
flanges, junta e válvula de retenção)."""
import sys

import numpy as np
import pytest

sys.path.insert(0, ".")
from piperan import abrir as A                       # noqa: E402
from piperan import solidworks as S                  # noqa: E402
from piperan.pcf import converter_dados              # noqa: E402

I = [1, 0, 0, 0, 1, 0, 0, 0, 1]
RZ90 = [0, 1, 0, -1, 0, 0, 0, 0, 1]                  # x local → +Y do SOLIDWORKS (= Leste no PCF)
MONT = {"Type": "Piping", "TAG": "L-1", "SPEC": "B10", "MAIN_SIZE": "1+1/2", "PIPELINE_TEMP": "61",
        "TRACING_SPEC": "31", "RATING": "600", "SYSTEM": "420", "SITE_TEST": "1215", "INSULATION_THICK": "0"}


def peca(tipo, portas, R=I, t=(0, 0, 0), **props):
    pr = {"Type": tipo, "MAIN_SIZE": "1+1/2", "WALL_TH_M": "5.08", "ITEM_CODE": tipo[:3], **props}
    return {"props": pr, "transform": list(R) + list(t) + [1, 0, 0, 0],
            "refpoints": [(f"Port{i + 1}", [x / 1000 for x in p]) for i, p in enumerate(portas)]}


def linha_l():
    """tubo de 1 m para o Leste, curva 90° (vértice na origem da peça), tubo de 0,5 m para cima, flange no fim"""
    r = 57.15                                         # 1,5 × NPS 1 1/2"
    return [
        peca("PIPE", [(0, 0, 0), (1000 - r, 0, 0)], RZ90, DESCRIPTION="TUBO; API 5L Gr B; SCH 80",
             MAT_GRADE="API-5L-B", WEIGHT_DRY="5.4"),
        peca("ELBOW-90", [(-r, 0, 0), (0, 0, r)], RZ90, t=(0, 1.0, 0), WEIGHT_DRY="0.47"),
        peca("PIPE", [(0, 0, r), (0, 0, 500)], RZ90, t=(0, 1.0, 0), DESCRIPTION="TUBO; API 5L Gr B; SCH 80",
             MAT_GRADE="API-5L-B"),
        # flange SW: só a face (Port1, na origem); corpo no +x local por COMP_LEN; tubo entra 16 mm no soquete
        peca("FLANGE", [(0, 0, 0)], [0, 0, -1, 0, 1, 0, 1, 0, 0], t=(0, 1.0, 0.516), COMP_LEN="22.352",
             WEIGHT_DRY="1.354"),
        {"props": {}, "transform": I + [0, 0, 0, 1, 0, 0, 0], "refpoints": []},          # corpo provisório: ignora
    ]


def test_geometria_e_eixos_como_no_pcf():
    d, av = S.ler_pecas(MONT, linha_l())
    c = {x["tipo"]: x for x in d["componentes"] if x["tipo"] != "PIPE"}
    e = c["ELBOW"]
    assert np.allclose(e["centro"], [1000, 0, 0])                   # SW (x, y, z) m → PCF (y, −x, z) mm
    assert np.allclose(e["ends"][1][0], [1000, 0, 57.15])
    f = c["FLANGE"]["ends"]                                            # 2ª ponta = o tubo dentro do soquete
    assert np.allclose(f[0][0], [1000, 0, 516]) and np.allclose(f[1][0], [1000, 0, 500])
    assert d["cabecalho"]["PIPELINE-TEMP"] == "61" and d["cabecalho"]["ATTRIBUTE5"] == "420"
    assert d["materiais"]["PIP"]["MATERIAL"] == "API-5L-B"
    assert not any("sem PIPELINE_TEMP" in a for a in av)


def test_modelo_com_curva_rigido_material_e_t_p_da_linha():
    d, _ = S.ler_pecas(MONT, linha_l())
    m, av = converter_dados(d)
    assert len(m.elementos) == 3
    tubo, subida, flange = m.elementos               # a curva fica no elemento que chega ao vértice
    assert np.allclose(tubo.d + subida.d + flange.d, [1000, 516, 0])       # CAESAR: Y = elevação
    assert tubo.curva is not None and flange.rigido == pytest.approx(1.354 * 9.80665, rel=1e-3)
    assert tubo.t == pytest.approx(5.08) and tubo.od == pytest.approx(48.26, abs=0.01)
    assert tubo.material == "API-5L B"
    assert tubo.T[:2] == [31, 61] and tubo.P[0] == pytest.approx(0.42) and tubo.P_hidro == pytest.approx(1.215)


def test_linha_sem_temperatura_e_pressao_avisa():
    mont = {k: v for k, v in MONT.items() if k not in ("PIPELINE_TEMP", "TRACING_SPEC", "RATING", "SYSTEM")}
    d, av = S.ler_pecas(mont, linha_l())
    assert any("PIPELINE_TEMP" in a and "preencha T1/P1" in a for a in av)


def test_te_cego_e_peca_desconhecida():
    pecas = [
        peca("PIPE", [(0, 0, 0), (479.17, 0, 0)], RZ90),
        peca("TEE", [(-20.83, 0, 0), (20.83, 0, 0), (0, 0, 31.75)], RZ90, t=(0, 0.5, 0), BRAN_SIZE="3/4"),
        peca("PIPE", [(0, 0, 0), (479.17, 0, 0)], RZ90, t=(0, 0.52083, 0)),
        peca("PIPE", [(0, 0, 31.75), (0, 0, 300)], RZ90, t=(0, 0.5, 0), MAIN_SIZE="3/4", WALL_TH_M="5.5372"),
        # flange cego: porta a 12,7 mm da origem, corpo até a origem
        peca("BLIND_FLANGE", [(12.7, 0, 0)], [0, 0, 1, 0, 1, 0, -1, 0, 0], t=(0, 0.5, 0.3127), MAIN_SIZE="3/4",
             COMP_LEN="12.7", WEIGHT_DRY="0.68"),
        peca("ESQUISITO", [(0, 0, 0)], RZ90),
    ]
    d, av = S.ler_pecas(MONT, pecas)
    te = next(c for c in d["componentes"] if c["tipo"] == "TEE")
    assert np.allclose(te["ramal"], [500, 0, 31.75]) and te["ramal_bore"] == 0.75
    cego = next(c for c in d["componentes"] if c["tipo"] == "FLANGE-BLIND")
    assert len(cego["ends"]) == 2
    assert any("ESQUISITO" in a for a in av)
    m, _ = converter_dados(d)
    assert len(m.intersecoes) == 1
    assert any(e.rigido for e in m.elementos)


def test_tipos():
    assert S.tipo_pcf({"Type": "ELBOW-45"}) == "ELBOW"
    assert S.tipo_pcf({"Type": "REDUCER-ECC"}) == "REDUCER-ECCENTRIC"
    assert S.tipo_pcf({"Type": "CONNECTOR"}) == "COUPLING"
    assert S.tipo_pcf({"Type": ""}) is None


def test_abrir_aceita_sldasm(monkeypatch, tmp_path):
    monkeypatch.setattr(S, "ler_sldasm", lambda p, log=None: S.ler_pecas(MONT, linha_l()))
    p = tmp_path / "L-1.SLDASM"
    p.write_bytes(b"")
    m, avisos, origem = A.abrir(p)
    assert len(m.elementos) == 3 and m.casos and origem == "padrão"
    assert "*.SLDASM" in A.EXTENSOES


def test_flange_sem_tubo_no_soquete_avisa():
    """linha real (16/dez): flange virado — o tubo começa na face e o corpo fica solto; o programa tem de avisar"""
    pecas = linha_l()
    pecas[3] = peca("FLANGE", [(0, 0, 0)], [0, 0, 1, 0, 1, 0, -1, 0, 0], t=(0, 1.0, 0.516), COMP_LEN="22.352")
    _, av = S.ler_pecas(MONT, pecas)
    assert any("sem tubo no soquete" in a for a in av)
    _, av = S.ler_pecas(MONT, linha_l())
    assert not any("sem tubo no soquete" in a for a in av)
