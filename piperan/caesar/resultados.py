"""Resultados da análise do CAESAR II exportados em texto pelo Data Export Wizard (C2Export.exe) -> dados do relatório.

Arquivo <JOB>_OUTPUT.TXT ("Microsoft Excel Compatible Text"): para cada caso de carga, blocos
  "<TIPO> REPORT; ...; LOAD CASE = CASE n (SUS) W+P1[; CODE = ...; CODE CHECK = CODE STRESS CHECK PASSED]"
  + linha de colunas separadas por ";" + linhas de dados.
Tipos: DISPLACEMENT, RESTRAINT, GLOBAL, LOCAL, STRESS, COMPONENT_STRESS, DNV_COMPONENT.

ler(caminho)            -> {nº do caso: {"nome", "tipo", "definicao", "aprovado", "relatorios": {TIPO: [dict]}}}
resumo_tensoes(casos)   -> [{caso, tipo, definicao, aprovado, max_pct, no, tensao, admissivel, unidade}]
cargas_suportes(casos, numeros) -> [{no, tag, tipo, FX, FY, FZ (máx. em módulo, com sinal), caso de cada}]
deslocamentos_max(casos, numeros) -> {DX, DY, DZ: (valor, nó, caso)}
"""
import re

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
    for linha in open(caminho, encoding="latin1"):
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


def resumo_tensoes(casos):
    out = []
    for n, c in sorted(casos.items()):
        linhas = c["relatorios"].get("STRESS") or []
        melhor = None
        for r in linhas:
            for lado, no in (("F", "FROM_NODE"), ("T", "TO_NODE")):
                pct = r.get(f"PRCT_STR{lado}")
                if isinstance(pct, float) and (melhor is None or pct > melhor[0]):
                    melhor = (pct, int(r[no]), r.get(f"CODE_STRESS{lado}"), r.get(f"ALLOW_STRESS{lado}"), r.get("STRESS_UNITS"))
        if melhor is None: continue
        out.append({"caso": n, "tipo": c["tipo"], "definicao": c["definicao"], "aprovado": c.get("aprovado"),
                    "max_pct": melhor[0], "no": melhor[1], "tensao": melhor[2], "admissivel": melhor[3],
                    "unidade": (melhor[4] or "").strip()})
    return out


def cargas_suportes(casos, numeros=None):
    """máximo em módulo de FX/FY/FZ por restrição (nó + tipo), entre os casos dados (padrão: todos)"""
    acum = {}
    for n, c in sorted(casos.items()):
        if numeros and n not in numeros: continue
        for r in c["relatorios"].get("RESTRAINT") or []:
            chave = (int(r["NODE NUM"]), r.get("TYPE"))
            a = acum.setdefault(chave, {"no": chave[0], "tipo": chave[1], "tag": r.get("TAG") or "", "unidade": r.get("FUNITS")})
            if r.get("TAG"): a["tag"] = r["TAG"]
            for f in ("FX", "FY", "FZ"):
                v = r.get(f)
                if isinstance(v, float) and abs(v) > abs(a.get(f, 0.0)):
                    a[f], a[f + "_caso"] = v, n
    return list(acum.values())


def deslocamentos_max(casos, numeros=None):
    out = {}
    for n, c in sorted(casos.items()):
        if numeros and n not in numeros: continue
        for r in c["relatorios"].get("DISPLACEMENT") or []:
            for d in ("DX", "DY", "DZ"):
                v = r.get(d)
                if isinstance(v, float) and abs(v) > abs(out.get(d, (0.0,))[0]):
                    out[d] = (v, int(r["NODE NUM"]), n)
    return out
