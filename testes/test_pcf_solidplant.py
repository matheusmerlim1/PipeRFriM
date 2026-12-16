"""PCF exportado pelo SolidPlant (SOLIDWORKS): o que ele traz além do padrão do conversor do CAESAR.

16/dez — verificado com isométricos reais do SolidPlant (locais, fora do git); o arquivo aqui é SINTÉTICO, com cada
particularidade encontrada:
  - vírgula decimal nas coordenadas ("9121,35") e bore em fração ("1+1/2") — travava (IndexError);
  - cabeçalho da linha: PIPELINE-TEMP (projeto), TRACING-SPEC (operação), ATTRIBUTE5/2 (pressão de operação/teste, kPag);
  - catálogo MATERIALS: parede pelo "SCH 80" / "SCH S-40S" e material pela descrição (liga só pelo nº UNS);
  - OLET só com CENTRE-POINT e BRANCH1-POINT — o ramal ficava solto (desligado da corrida);
  - WEIGHT de válvula/flange (sem COMPONENT-ATTRIBUTE8) — o rígido ficava com peso 0;
  - mesma curva gravada duas vezes — criava derivação falsa.
"""
import numpy as np
import pytest

from piperan.abrir import abrir
from piperan.projeto import preparar

PCF = """ISOGEN-FILES isogen.fls
UNITS-BORE INCH
UNITS-CO-ORDS MM
UNITS-WEIGHT KGS
PIPELINE-REFERENCE LINHA-TESTE
PIPING-SPEC B10
PIPELINE-TEMP 61
TRACING-SPEC 31
PIPE-NOMINAL-SIZES 2
PIPELINE-TYPE AMB
ATTRIBUTE2 1215
ATTRIBUTE3 0
ATTRIBUTE5 420
PIPE
    ITEM-CODE    T-80
    WEIGHT    5,4
    END-POINT    0,00    0,00    1000,00    2    BW
    END-POINT    3000,00    0,00    1000,00    2    BW
OLET
    SKEY    WTBW
    ITEM-CODE    OL-1
    WEIGHT    0.2
    CENTRE-POINT    1500,00    0,00    1000,00    2    BW
    BRANCH1-POINT    1500,00    0,00    1080,00    3/4    BW
PIPE
    ITEM-CODE    T-34
    END-POINT    1500,00    0,00    1080,00    3/4    BW
    END-POINT    1500,00    0,00    1500,00    3/4    BW
ELBOW
    SKEY    ELBW
    ITEM-CODE    C-1
    END-POINT    3000,00    0,00    1000,00    2    BW
    END-POINT    3076,20    76,20    1000,00    2    BW
    CENTRE-POINT    3076,20    0,00    1000,00
ELBOW
    SKEY    ELBW
    STATUS    DOTTED-DIMENSIONED
    ITEM-CODE    C-1
    END-POINT    3000,00    0,00    1000,00    2    BW
    END-POINT    3076,20    76,20    1000,00    2    BW
    CENTRE-POINT    3076,20    0,00    1000,00
PIPE
    ITEM-CODE    T-80
    END-POINT    3076,20    76,20    1000,00    2    BW
    END-POINT    3076,20    2000,00    1000,00    2    BW
VALVE
    SKEY    GAFL
    ITEM-CODE    V-1
    WEIGHT    12,5
    END-POINT    3076,20    2000,00    1000,00    2    FL
    END-POINT    3076,20    2200,00    1000,00    2    FL
SUPPORT
    SKEY    ANCH
    TAG    S-1
    SUPPORT-DIRECTION    DOWN
    CO-ORDS    0,00    0,00    1000,00    2
SUPPORT
    SKEY    ANCH
    TAG    S-3
    CO-ORDS    3076,20    2200,00    1000,00    2
SUPPORT
    SKEY    PSTD
    TAG    S-2
    SUPPORT-DIRECTION    DOWN
    CO-ORDS    3076,20    1000,00    1000,00    2
MATERIALS
ITEM-CODE T-80
    DESCRIPTION TUBO S/C; API 5L Gr B PSL 1; SCH 80
    MATERIAL API-5L-B
    WEIGHT 5.4
ITEM-CODE T-34
    DESCRIPTION TUBO S/C; API 5L Gr B PSL 1; SCH 160
    MATERIAL API-5L-B
ITEM-CODE V-1
    DESCRIPTION VALVULA GAVETA CL 150
    WEIGHT 12.5
"""


@pytest.fixture
def mod(tmp_path):
    p = tmp_path / "linha.pcf"
    p.write_text(PCF, encoding="latin1")
    m, avisos, _ = abrir(p)
    return m, avisos


def _el(m, od):
    return [e for e in m.elementos if abs(e.od - od) < 0.5]


def test_abre_com_virgula_decimal_e_bore_em_fracao(mod):
    m, _ = mod
    assert {round(e.od, 1) for e in m.elementos} == {60.3, 26.7}        # 2" e 3/4"
    pos = m.nos()
    assert max(abs(p[0]) for p in pos.values()) == pytest.approx(3076.2, abs=0.1)


def test_parede_e_material_pelo_catalogo(mod):
    m, avisos = mod
    assert all(e.t == pytest.approx(0.218 * 25.4) for e in _el(m, 60.3))          # SCH 80 de 2"
    assert all(e.t == pytest.approx(0.219 * 25.4) for e in _el(m, 26.7))          # SCH 160 de 3/4"
    assert {e.material for e in m.elementos} == {"API-5L B"}


def test_temperatura_e_pressao_do_cabecalho_da_linha(mod):
    m, avisos = mod
    for e in m.elementos:
        assert e.T[:2] == [31.0, 61.0]                                   # operação → T1, projeto → T2
        assert e.P[0] == pytest.approx(0.420) and e.P_hidro == pytest.approx(1.215)
    assert any("TRACING-SPEC" in a for a in avisos) and any("ATTRIBUTE2" in a for a in avisos)


def test_olet_liga_o_ramal_na_corrida_com_sif_de_weldolet(mod):
    m, _ = mod
    assert preparar(m) == []                                             # nada solto
    no = next(n for n, p in m.nos().items() if np.allclose(p, [1500.0, 1000.0, 0.0], atol=0.5))
    assert [(i.no, i.tipo) for i in m.intersecoes] == [(no, 5)]


def test_valvula_pesa_pelo_weight(mod):
    m, _ = mod
    rig = [e for e in m.elementos if e.rigido is not None]
    assert len(rig) == 1 and rig[0].rigido == pytest.approx(12.5 * 9.80665, rel=1e-4)


def test_curva_repetida_nao_cria_derivacao(mod):
    m, avisos = mod
    assert sum(1 for e in m.elementos if e.curva) == 1
    assert any("repetido" in a for a in avisos)


def test_suportes_e_avisos(mod):
    m, avisos = mod
    assert sorted((r.tipo, r.tag) for r in m.restricoes) == [("+Y", "S-2"), ("ANC", "S-1"), ("ANC", "S-3")]
    assert any("S-2" in a and "confira" in a for a in avisos)


def test_pcf_sem_dados_de_processo_avisa(tmp_path):
    txt = "\n".join(l for l in PCF.splitlines() if not l.startswith(("PIPELINE-TEMP", "TRACING-SPEC", "ATTRIBUTE")))
    txt = txt.split("MATERIALS")[0]
    p = tmp_path / "sem.pcf"
    p.write_text(txt, encoding="latin1")
    m, avisos, _ = abrir(p)
    assert all(e.T[0] == 0 and e.P[0] == 0 for e in m.elementos)
    for chave in ("temperatura", "pressão", "parede STD presumida", "aço carbono presumido"):
        assert any(chave in a for a in avisos), chave


def test_liga_fora_do_banco_pelo_uns():
    from piperan.caesar import cmat
    from piperan.pcf_dados import material_por_texto, parede_por_descricao
    if not cmat.disponivel():
        pytest.skip("sem o banco de materiais do CAESAR")
    nome, _, aviso = material_por_texto("TUBO C/C, ASTM A928 (UNS S32760 Cl 1 or 3), SCH 40S, ASME B36.19")
    assert nome == "A790 S32760" and "A928" in aviso
    assert material_por_texto("TUBO, ASTM A106 Gr. B, SCH 40")[0] == "A106 B"
    assert material_por_texto("TUBO, ASTM A312 TP316L, SCH 10S")[0] == "A312 TP316L"
    assert parede_por_descricao("TUBO SCH S-40S ASTM A928", 10)[0] == pytest.approx(0.365 * 25.4)
    assert parede_por_descricao("REDUTOR SCHS-40S", 16)[0] == pytest.approx(0.375 * 25.4)
    assert parede_por_descricao("TUBO SCH 10S", 16)[0] == pytest.approx(0.188 * 25.4)


def test_avisos_ficam_a_vista_ao_abrir_pela_janela(tmp_path):
    import os
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    QtW = pytest.importorskip("PySide6.QtWidgets")
    QtW.QApplication.instance() or QtW.QApplication([])
    from interface.app import Janela
    p = tmp_path / "linha.pcf"
    p.write_text(PCF, encoding="latin1")
    j = Janela(fora_da_tela=True)
    j.abrir(str(p))
    assert j.abas_baixo.currentWidget() is j.txt_log
    assert "TRACING-SPEC" in j.txt_log.toPlainText()
    j.close()
