"""Montagem de linha do SolidPlant (.SLDASM) → componentes no formato do PCF, SEM gerar o PCF.

O SolidPlant grava cada linha como montagem <projeto>\\Pipe\\<TAG>.SLDASM; cada peça (tubo, curva, flange, válvula, tê,
junta…) tem propriedades (Type, MAIN_SIZE, BRAN_SIZE, WALL_TH_M, WEIGHT_DRY, ITEM_CODE, DESCRIPTION, MAT_GRADE, COMP_LEN)
e pontos de referência Port1..PortN (coordenadas da peça, em m). Leitura pela API do SOLIDWORKS numa instância
PRÓPRIA e invisível (sw_instancia), arquivo aberto só para leitura.

Geometria (conferida com o PCF que o SolidPlant gera da mesma linha):
  - ponto global (m) = p · R + t, com Transform2.ArrayData = [R 3×3 por linhas, t, escala];
  - PCF (Leste, Norte, Cima) mm = (Y, −X, Z) × 1000 do SOLIDWORKS;
  - curva: origem da peça = vértice (CENTRE-POINT); tê: origem = centro, Port3 = ramal;
  - flange (1 porta = face): o corpo segue o eixo x local por COMP_LEN; a 2ª ponta é a porta vizinha nesse eixo
    (o tubo no soquete) — sem vizinha, a face + COMP_LEN. Flange cego / tampão: a 2ª ponta é a origem.
Propriedades da linha (montagem): PIPELINE_TEMP, TRACING_SPEC, PIPELINE_TYPE, RATING, SYSTEM, SITE_TEST,
INSULATION_THICK → mesmas chaves do cabeçalho do PCF (convenção do carimbo do isométrico). Vazias → avisos.
"""
from __future__ import annotations

import re

import numpy as np

from . import pcf_leitura, sw_suportes

# propriedade da montagem → chave do cabeçalho do PCF (o ISOGEN do SolidPlant faz a mesma troca)
CABECALHO = {"PIPELINE_TEMP": "PIPELINE-TEMP", "TRACING_SPEC": "TRACING-SPEC", "PIPELINE_TYPE": "PIPELINE-TYPE",
             "RATING": "NOMINAL-CLASS", "SYSTEM": "ATTRIBUTE5", "SITE_TEST": "ATTRIBUTE2",
             "INSULATION_THICK": "ATTRIBUTE3", "SITE_X_RAY": "ATTRIBUTE1"}
TIPOS = {"PIPE": "PIPE", "FLANGE": "FLANGE", "BLIND_FLANGE": "FLANGE-BLIND", "GASKET": "GASKET", "VALVE": "VALVE",
         "TEE": "TEE", "CONNECTOR": "COUPLING", "COUPLING": "COUPLING", "UNION": "UNION", "CAP": "CAP",
         "OLET": "OLET", "STRAINER": "STRAINER", "FILTER": "FILTER", "INSTRUMENT": "INSTRUMENT", "TRAP": "TRAP"}
UMA_PORTA = {"FLANGE", "FLANGE-BLIND", "CAP"}
_PORTA = re.compile(r"^Port(\d+)$", re.I)


def tipo_pcf(props: dict) -> str | None:
    t = (props.get("Type") or "").strip().upper()
    if not t:
        return None
    if t.startswith("ELBOW") or t.startswith("BEND"):
        return "ELBOW"
    if t.startswith("REDUCER"):
        return "REDUCER-ECCENTRIC" if "ECC" in t else "REDUCER-CONCENTRIC"
    if "SUPPORT" in t:
        return "SUPPORT"
    return TIPOS.get(t, t.replace("_", "-"))


def _num(x):
    return pcf_leitura.numero(str(x)) if x not in (None, "") else None


def _global(transform, p):
    a = np.asarray(transform, float)
    R, t, s = a[:9].reshape(3, 3), a[9:12], (a[12] or 1.0)
    g = np.asarray(p, float) @ R * s + t
    return np.array([g[1], -g[0], g[2]]) * 1000.0          # → PCF (Leste, Norte, Cima) mm


def _global_n(transform, pts):
    """vários pontos (n, 3) da peça (m) → PCF (Leste, Norte, Cima) mm"""
    a = np.asarray(transform, float)
    g = np.asarray(pts, float).reshape(-1, 3) @ a[:9].reshape(3, 3) * (a[12] or 1.0) + a[9:12]
    return np.c_[g[:, 1], -g[:, 0], g[:, 2]] * 1000.0


def _eixo_x(transform):
    R = np.asarray(transform, float)[:9].reshape(3, 3)
    v = R[0]                                                # x local em coordenadas globais
    return np.array([v[1], -v[0], v[2]])


def _portas(peca):
    ps = [(int(m.group(1)), q) for n, q in (peca.get("refpoints") or [])
          if q is not None and (m := _PORTA.match(n or ""))]
    return [np.asarray(q[:3], float) for _, q in sorted(ps, key=lambda x: x[0])]


def ler_pecas(montagem: dict, pecas: list) -> tuple[dict, list]:
    """(dict no formato de pcf_leitura.ler, avisos) a partir das propriedades da montagem e das peças
    ({props, refpoints [(nome, [x,y,z] m)], transform [16], suprimido, caminho})."""
    avisos = []
    linha = (montagem.get("TAG") or "").strip()
    cab = {"UNITS-BORE": "INCH", "UNITS-CO-ORDS": "MM", "UNITS-WEIGHT": "KGS", "PIPELINE-REFERENCE": linha,
           "PIPING-SPEC": (montagem.get("SPEC") or "").strip()}
    vazias = []
    for k, chave in CABECALHO.items():
        v = (montagem.get(k) or "").strip()
        if v:
            cab[chave] = v
        elif k in ("PIPELINE_TEMP", "TRACING_SPEC", "RATING", "SYSTEM"):
            vazias.append(k)
    if vazias:
        avisos.append(f"montagem da linha sem {', '.join(vazias)} (propriedades da linha no SolidPlant): "
                      "temperatura/pressão não vieram do modelo — preencha T1/P1 antes de analisar")
    comps, mats, ignorados, um_lado, sups = [], {}, {}, [], []
    for pc in pecas:
        pr = pc.get("props") or {}
        if pc.get("transform") is not None and sw_suportes.e_suporte(pc):     # suporte: vale mesmo suprimido
            s = sw_suportes.componente(pc, linha, _global(pc["transform"], [0, 0, 0]))
            if pc.get("malha"):                                # desenho de como foi criado (malha da peça)
                s["malha"] = _global_n(pc["transform"], pc["malha"]).reshape(-1, 3, 3)
            sups.append(s)
            continue
        if pc.get("suprimido") or pc.get("transform") is None:
            continue
        tipo = tipo_pcf(pr)
        if tipo is None:
            continue                                        # corpo provisório / esboço da rota
        T = pc["transform"]
        ports = [_global(T, q) for q in _portas(pc)]
        org = _global(T, [0, 0, 0])
        main = _num(pr.get("MAIN_SIZE"))
        bran = _num(pr.get("BRAN_SIZE")) or _num(pr.get("RUN_SIZE")) or main
        c = {"tipo": tipo, "ends": [], "attr": {}, "linha": linha, "item-code": (pr.get("ITEM_CODE") or "").strip(),
             "tag": (pr.get("TAG") or "").strip()}
        w = _num(pr.get("WALL_TH_M"))
        if w and tipo != "SUPPORT":
            c["attr"][4] = [f"{w:g}", "MM"]
        if tipo != "PIPE" and _num(pr.get("WEIGHT_DRY")):
            c["weight"] = f"{_num(pr.get('WEIGHT_DRY')):g}"     # (no tubo WEIGHT_DRY é kg/m)
        if c["item-code"]:
            mats.setdefault(c["item-code"], {"DESCRIPTION": pr.get("DESCRIPTION") or "",
                                             "MATERIAL": pr.get("MAT_GRADE") or ""})
        if tipo == "ELBOW" and len(ports) == 2:
            c["ends"] = [(ports[0], main), (ports[1], main)]
            c["centro"] = org
        elif tipo == "TEE" and len(ports) >= 3:
            c["ends"] = [(ports[0], main), (ports[1], main)]
            c["centro"], c["ramal"], c["ramal_bore"] = org, ports[2], bran
        elif tipo == "OLET" and ports:
            far = max(ports, key=lambda q: np.linalg.norm(q - org))
            c["centro"], c["ramal"], c["ramal_bore"] = org, far, bran
            avisos.append(f"olet {c['item-code']}: centro na origem da peça — confira a ligação do ramal")
        elif tipo in UMA_PORTA and len(ports) == 1:
            c["ends"] = [(ports[0], main)]
            um_lado.append((c, ports[0], org, _eixo_x(T), _num(pr.get("COMP_LEN")) or 0.0))
        elif len(ports) == 2:
            b2 = bran if tipo.startswith("REDUCER") else main
            c["ends"] = [(ports[0], main), (ports[1], b2)]
        else:
            ignorados[tipo] = ignorados.get(tipo, 0) + 1
            continue
        comps.append(c)
    avisos += _segunda_ponta(um_lado, comps)
    for t, n in sorted(ignorados.items()):
        avisos.append(f"{n} peça(s) {t} com portas que não reconheço — ignorada(s)")
    avisos += sw_suportes.ao_eixo(sups, comps)
    comps += [s for s in sups if not any("ignorado" in a and s["support-tag"] in a for a in avisos)]
    return {"cabecalho": cab, "linha": linha, "componentes": comps, "materiais": mats}, avisos


def _segunda_ponta(um_lado, comps):
    """flange/cego/tampão: 2ª ponta = porta vizinha no eixo do corpo (até COMP_LEN) ou a ponta do corpo"""
    outras = [(c, p) for c in comps for p, _ in c["ends"]]
    avisos = []
    for c, face, org, ex, L in um_lado:
        if np.linalg.norm(face - org) > 0.1:                 # porta longe da origem (cego): corpo vai até a origem
            ex, L = (org - face) / np.linalg.norm(org - face), float(np.linalg.norm(org - face))
        melhor = None
        for c2, p in outras:
            if c2 is c:
                continue
            v = p - face
            s = float(v @ ex)
            if 0.05 < s <= L + 0.5 and np.linalg.norm(v - s * ex) < 0.5 and (melhor is None or s < melhor[0]):
                melhor = (s, p)
        fim = melhor[1] if melhor else face + ex * L
        if melhor is None and c["tipo"] == "FLANGE":
            avisos.append(f"flange {c['item-code']} em {np.round(face, 1).tolist()} sem tubo no soquete "
                          "(flange virado ou tubo fora do lugar no modelo?) — confira a ligação")
        if c["tipo"] in ("FLANGE-BLIND", "CAP") and melhor is None and L <= 0:
            continue
        c["ends"].append((np.array(fim, float), c["ends"][0][1]))
    return avisos


def ler_sldasm(caminho, log=lambda t: None) -> tuple[dict, list]:
    """abre a montagem (só leitura) no SOLIDWORKS próprio e devolve (dict tipo PCF, avisos)"""
    import pythoncom
    import win32com.client as W

    from . import sw_instancia
    pythoncom.CoInitialize()
    sw, pid, novo = sw_instancia.conectar(log=log)
    if novo:                                                # fica aberto para a próxima linha; fecha ao sair
        import atexit
        atexit.register(sw_instancia.fechar, pid)
    e = W.VARIANT(pythoncom.VT_BYREF | pythoncom.VT_I4, 0)
    w = W.VARIANT(pythoncom.VT_BYREF | pythoncom.VT_I4, 0)
    log("abrindo a montagem (somente leitura)…")
    doc = sw.OpenDoc6(str(caminho), 2, 1 | 2, "", e, w)        # montagem; silencioso + somente leitura
    if doc is None:
        raise RuntimeError(f"o SOLIDWORKS não abriu a montagem (erro {e.value})")
    try:
        mont = _props(doc, "")
        cfg = _p(_p(doc, "ConfigurationManager"), "ActiveConfiguration")
        if cfg is not None:
            for k, v in _props(doc, _p(cfg, "Name")).items():
                if v and not mont.get(k):
                    mont[k] = v
        pecas = []
        for comp in (doc.GetComponents(False) or []):
            m = _p(comp, "GetModelDoc2")
            if m is None:
                continue
            try:
                tr = list(_p(comp, "Transform2").ArrayData)
            except Exception:  # noqa: BLE001
                tr = None
            pc = {"nome": comp.Name2, "caminho": _p(comp, "GetPathName"), "suprimido": _p(comp, "IsSuppressed"),
                  "transform": tr, "props": _props(m, ""), "refpoints": _refpoints(m)}
            if sw_suportes.e_suporte(pc):
                pc["malha"] = _malha(m)
            pecas.append(pc)
        pecas += _suportes_suprimidos(sw, doc, {p["nome"] for p in pecas}, log)
        log(f"{len(pecas)} peças lidas")
    finally:
        sw.CloseDoc(_p(doc, "GetTitle"))
    return ler_pecas(mont, pecas)


def _suportes_suprimidos(sw, doc, vistos, log) -> list:
    """suporte suprimido não tem peça carregada: posição do componente + propriedades abrindo a peça (só leitura)"""
    import pythoncom
    import win32com.client as W
    out, cache = [], {}
    for comp in (doc.GetComponents(False) or []):
        if comp.Name2 in vistos or not _p(comp, "IsSuppressed"):
            continue
        cam = _p(comp, "GetPathName") or ""
        if "\\pipe support\\" not in cam.replace("/", "\\").lower():
            continue
        if cam not in cache:
            e = W.VARIANT(pythoncom.VT_BYREF | pythoncom.VT_I4, 0)
            w = W.VARIANT(pythoncom.VT_BYREF | pythoncom.VT_I4, 0)
            m = sw.OpenDoc6(cam, 1, 1 | 2, "", e, w)                   # peça; silencioso + somente leitura
            cache[cam] = (_props(m, ""), _malha(m)) if m is not None else ({}, [])
            if m is not None:
                sw.CloseDoc(_p(m, "GetTitle"))
        try:
            tr = list(_p(comp, "Transform2").ArrayData)
        except Exception:  # noqa: BLE001
            tr = None
        out.append({"nome": comp.Name2, "caminho": cam, "suprimido": True, "transform": tr, "props": cache[cam][0],
                    "malha": cache[cam][1]})
    if out:
        log(f"{len(out)} suporte(s) suprimido(s) lidos da pasta Pipe Support")
    return out


def _malha(m) -> list:
    """triângulos da peça (coordenadas da peça, m): [x, y, z] × 3 por triângulo"""
    tri = []
    try:
        for b in (m.GetBodies2(0, True) or []):                 # corpos sólidos visíveis
            for f in (b.GetFaces() or []):
                tri += list(f.GetTessTriangles(True) or [])
    except Exception:  # noqa: BLE001 — sem malha: o desenho fica o paramétrico
        return []
    return np.asarray(tri, float).reshape(-1, 3, 3).tolist() if tri else []


def _p(o, n, *a):
    v = getattr(o, n)
    if not a and hasattr(v, "_oleobj_"):
        return v
    return v(*a) if callable(v) else v


def _props(m, cfg) -> dict:
    cpm = m.Extension.CustomPropertyManager(cfg)
    out = {}
    for n in (_p(cpm, "GetNames") or []):
        try:
            out[n] = cpm.Get(n)
        except Exception:  # noqa: BLE001
            pass
    return out


def _refpoints(m) -> list:
    out, f = [], _p(m, "FirstFeature")
    while f:
        if _p(f, "GetTypeName2") == "RefPoint" and _PORTA.match(f.Name or ""):
            try:
                out.append((f.Name, list(_p(_p(f, "GetSpecificFeature2"), "GetRefPoint").ArrayData)[:3]))
            except Exception:  # noqa: BLE001
                pass
        f = _p(f, "GetNextFeature")
    return out
