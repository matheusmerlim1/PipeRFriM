"""Resultados da análise do CAESAR II exportados em texto pelo Data Export Wizard (C2Export.exe) -> dados do relatório.

Arquivo <JOB>_OUTPUT.TXT ("Microsoft Excel Compatible Text"): para cada caso de carga, blocos
  "<TIPO> REPORT; ...; LOAD CASE = CASE n (SUS) W+P1[; CODE = ...; CODE CHECK = CODE STRESS CHECK PASSED]"
  + linha de colunas separadas por ";" + linhas de dados.
Tipos: DISPLACEMENT, RESTRAINT, GLOBAL, LOCAL, STRESS, COMPONENT_STRESS, DNV_COMPONENT.

ler(caminho)            -> {nº do caso: {"nome", "tipo", "definicao", "aprovado", "relatorios": {TIPO: [dict]}}}
"""
import re
from pathlib import Path

# tipo do caso com HÍFEN ("Alt-SUS", "Alt-OCC"): regressão 27/nov — com \w+ o cabeçalho dos casos Alt-SUS não casava e
# as tensões deles iam parar no relatório do caso ANTERIOR (OPE)
RE_CAB = re.compile(r"^(\w+) REPORT;.*LOAD CASE = CASE (\d+) \(([\w-]+)\)\s*(.*?)(?:; CODE = (.*?))?(?:; CODE CHECK = (.*))?$")
RE_QUALQUER_CAB = re.compile(r"^\w+ REPORT;")


def _num(s):
    s = s.strip()
    try:
        return float(s)
    except ValueError:
        return s


def ler(caminho):
    casos = {}
    atual = colunas = None
    for linha in Path(caminho).read_text(encoding="latin1").splitlines():
        linha = linha.rstrip("\r\n")
        m = RE_CAB.match(linha)
        if m:
            tipo_rel, n, tipo, definicao, codigo, check = m.groups()
            c = casos.setdefault(int(n), {"numero": int(n), "tipo": tipo, "definicao": definicao.strip(),
                                          "nome": f"L{n} ({tipo}) {definicao.strip()}", "relatorios": {}})
            # 3 estados: PASSED -> True; FAILED -> False; "NO CODE STRESS CHECK PROCESSED" (casos OPE) -> sem verificação
            if check and "NO CODE" not in check.upper():
                c["aprovado"] = "PASSED" in check.upper()
            if codigo: c["codigo"] = codigo.strip()
            atual = c["relatorios"].setdefault(tipo_rel, [])
            colunas = None
            continue
        if RE_QUALQUER_CAB.match(linha):          # cabeçalho que não se entende: NÃO junta as linhas ao relatório anterior
            atual = colunas = None
            continue
        if atual is None or not linha.strip():
            continue
        partes = [p.strip() for p in linha.split(";")]
        if colunas is None:
            colunas = partes
            continue
        atual.append({k: _num(v) for k, v in zip(colunas, partes)})
    return casos

