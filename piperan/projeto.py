"""Projeto próprio do PipeRFriM (.pfm): o Modelo inteiro em JSON, como o arquivo de entrada do CAESAR II (.C2).

- salvar(mod, caminho) / carregar(caminho): todas as propriedades por elemento, curvas, rígidos, restrições (com
  deslocamentos impostos), forças, tês/SIF, cargas uniformes, admissíveis e casos de carga; unidades internas
  (mm, N, MPa, kg/mm³, °C).
- continuar(mod, i): novo elemento depois do i como o "Continue" do Piping Input do CAESAR — DE = PARA anterior,
  PARA = DE + incremento, herda seção, T/P, material, densidades, admissível e cargas uniformes; NÃO herda ΔX/ΔY/ΔZ,
  curva, rígido, redutor, junta nem restrições. Depois de um redutor, a seção nova é a da ponta menor/maior (Ø2).
- preparar(mod): antes de analisar — E/ν/densidade do material (banco do CAESAR se instalado, senão A106 B), E a quente
  por temperatura, direção de guias (GUI) e batentes (LIM) pelo eixo do tubo, conferência (lista de erros).
"""
from __future__ import annotations

import copy
import json
from dataclasses import asdict, fields
from pathlib import Path

import numpy as np

from .modelo import Admissivel, Caso, Curva, Elemento, Intersecao, Modelo, Restricao

MULTI_GL = ("ANC",)                 # restrições de vários graus de liberdade: deslocamento imposto não tem sentido único

EXTENSAO = ".pfm"
VERSAO = 1
INCREMENTO = 10


# ---------------------------------------------------------------------------------------------- arquivo
def _nos_usados(mod):
    from .edicao import nos_usados
    return nos_usados(mod)


def _limpo(x):
    if isinstance(x, np.ndarray):
        return [float(v) for v in x]
    if isinstance(x, (np.floating, np.integer)):
        return x.item()
    if isinstance(x, dict):
        return {str(k): _limpo(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_limpo(v) for v in x]
    return x


def para_dict(mod: Modelo) -> dict:
    d = {"formato": "PipeRFriM", "versao": VERSAO, "nome": mod.nome, "t_ambiente": mod.t_ambiente,
         "notas": mod.notas, "incremento": mod.incremento, "limite_pt": _limpo(mod.limite_pt),
         "suportes": _limpo(mod.suportes),
         "coords": {str(k): _limpo(v) for k, v in mod.coords.items()},
         "elementos": [_limpo(asdict(e)) for e in mod.elementos],
         "restricoes": [_limpo(asdict(r)) for r in mod.restricoes],
         "intersecoes": [_limpo(asdict(t)) for t in mod.intersecoes],
         "admissiveis": {str(p): {str(n): _limpo(asdict(a)) for n, a in v.items()} for p, v in mod.admissiveis.items()},
         "forcas": {str(n): _limpo(v) for n, v in mod.forcas.items()},
         "casos": [_limpo(asdict(c)) for c in mod.casos]}
    return d


def _so_campos(cls, d):
    nomes = {f.name for f in fields(cls)}
    return {k: v for k, v in d.items() if k in nomes}


def de_dict(d: dict) -> Modelo:
    if d.get("formato") != "PipeRFriM":
        raise ValueError("não é um projeto do PipeRFriM")
    if d.get("versao", 1) > VERSAO:
        raise ValueError(f"projeto de versão mais nova ({d['versao']}) — atualize o programa")
    mod = Modelo(nome=d.get("nome", ""), t_ambiente=d.get("t_ambiente", 21.11), notas=d.get("notas", ""),
                 incremento=int(d.get("incremento", INCREMENTO)))
    mod.coords = {int(k): np.array(v, float) for k, v in d.get("coords", {}).items()}
    mod.limite_pt = dict(d.get("limite_pt") or {})
    mod.suportes = [dict(s) for s in d.get("suportes") or []]
    for e in d.get("elementos", []):
        e = _so_campos(Elemento, e)
        e["d"] = np.array(e["d"], float)
        if e.get("curva"):
            c = _so_campos(Curva, e["curva"])
            c["nos"] = [(int(n), a) for n, a in c.get("nos", [])]
            e["curva"] = Curva(**c)
        e["uniforme"] = [None if u is None else (np.array(u[0], float), bool(u[1])) for u in e.get("uniforme", [None] * 9)]
        mod.elementos.append(Elemento(**e))
    for r in d.get("restricoes", []):
        r = _so_campos(Restricao, r)
        r["cos"] = tuple(r.get("cos", (0.0, 0.0, 0.0)))
        mod.restricoes.append(Restricao(**r))
    mod.intersecoes = [Intersecao(**_so_campos(Intersecao, t)) for t in d.get("intersecoes", [])]
    mod.admissiveis = {int(p): {int(n): Admissivel(**_so_campos(Admissivel, a)) for n, a in v.items()}
                       for p, v in d.get("admissiveis", {}).items()}
    mod.forcas = {int(n): [None if v is None else np.array(v, float) for v in vs] for n, vs in d.get("forcas", {}).items()}
    mod.casos = [Caso(**_so_campos(Caso, c)) for c in d.get("casos", [])]
    return mod


def salvar(mod: Modelo, caminho) -> Path:
    p = Path(caminho)
    if p.suffix.lower() != EXTENSAO:
        p = p.with_suffix(EXTENSAO)
    tmp = p.with_suffix(EXTENSAO + ".tmp")
    tmp.write_text(json.dumps(para_dict(mod), ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(p)                                     # grava inteiro ou nada (queda no meio não corrompe)
    return p


def carregar(caminho) -> Modelo:
    return de_dict(json.loads(Path(caminho).read_text(encoding="utf-8")))


# ---------------------------------------------------------------------------------------------- edição
def novo(nome: str = "") -> Modelo:
    """projeto vazio com o 1º elemento 10 → 20 (como o CAESAR), na origem"""
    mod = Modelo(nome=nome)
    mod.elementos.append(Elemento(10, 20, np.zeros(3), od=0.0, t=0.0, material="A106 B", material_no=106,
                                  rho_tubo=0.283 * 0.45359237 / 16387.064))
    mod.coords = {10: np.zeros(3)}
    return mod


def continuar(mod: Modelo, i: int | None = None) -> int:
    """insere um elemento depois do i (padrão: o último) herdando as propriedades; devolve o índice novo"""
    if not mod.elementos:
        mod.elementos = novo(mod.nome).elementos
        mod.coords.setdefault(10, np.zeros(3))
        return 0
    i = len(mod.elementos) - 1 if i is None else i
    a = mod.elementos[i]
    usados = _nos_usados(mod)
    passo = getattr(mod, "incremento", INCREMENTO) or INCREMENTO
    para = a.para + passo
    while para in usados:
        para += passo
    e = copy.deepcopy(a)
    e.de, e.para, e.d = a.para, para, np.zeros(3)
    e.curva, e.rigido, e.nome = None, None, ""
    if a.redutor:
        e.od, e.t = a.redutor["od2"], a.redutor["t2"]
    e.redutor = e.junta = None
    mod.elementos.insert(i + 1, e)
    return i + 1


def excluir(mod: Modelo, i: int):
    e = mod.elementos.pop(i)
    seg = mod.elementos[i] if i < len(mod.elementos) else None
    if seg is not None and seg.de == e.para and not any(e.para in (x.de, x.para) for x in mod.elementos
                                                        if x is not seg) \
            and e.de != seg.para and not any({x.de, x.para} == {e.de, seg.para} for x in mod.elementos):
        seg.de = e.de                  # religa o seguinte no nó de início (senão o nó DE e a restrição nele sumiam),
                                       # menos quando isso repetiria uma ligação que já existe (laço fechado)
    nos = _nos_usados(mod)                          # nós de curva contam (suporte no meio da curva fica)
    mod.restricoes = [r for r in mod.restricoes if r.no in nos]
    mod.forcas = {n: v for n, v in mod.forcas.items() if n in nos}
    mod.intersecoes = [t for t in mod.intersecoes if t.no in nos]
    if e.de in mod.coords and e.de not in nos:
        del mod.coords[e.de]
        if mod.elementos and not any(x.de in mod.coords or x.para in mod.coords for x in mod.elementos):
            mod.coords[mod.elementos[0].de] = np.zeros(3)


def aplicar_material(e: Elemento, nome: str, numero: int = 0):
    """troca o material e preenche E, ν e densidade do tubo (banco do CAESAR se instalado; senão aço carbono)"""
    from .pcf import material_do_banco
    e.material, e.material_no, e.E, e.rho_tubo = nome, numero, 0.0, 0.0
    material_do_banco(e)


def materiais_disponiveis() -> list:
    """[(nome, número)] para a lista de materiais: banco do CAESAR (código B31.3) se instalado, senão os embutidos"""
    from . import materiais
    from .caesar import cmat
    if cmat.disponivel():
        try:
            vistos, out = set(), []
            for r in cmat.registros():
                if r["codigo"] == cmat.CODIGO_B313 and r["nome"] not in vistos:
                    vistos.add(r["nome"]); out.append((r["nome"], r["numero"]))
            if out:
                return sorted(out, key=lambda x: x[1])
        except OSError:
            pass
    return [(n, 0) for n in materiais.MATERIAIS]


# ---------------------------------------------------------------------------------------------- análise
def _eixo_no(mod: Modelo, no: int):
    for e in mod.elementos:
        if no in (e.de, e.para) and e.L > 0:
            return e.d / e.L
    return None


def direcoes_guias(mod: Modelo) -> list:
    """direção (cossenos) de GUI (⟂ ao tubo, na horizontal) e LIM (ao longo do tubo) pelo eixo do tubo no nó;
    devolve os erros. Chamada pelo Verificar e pelo motor (quem roda direto, sem o Verificar, também funciona)"""
    erros = []
    for r in mod.restricoes:
        if r.tipo in ("GUI", "LIM"):
            ax = _eixo_no(mod, r.no)
            if ax is None:
                erros.append(f"restrição {r.tipo} no nó {r.no}: nó sem tubo")
                continue
            if r.tipo == "LIM":
                r.cos = tuple(float(x) for x in ax)
            else:
                h = np.cross([0.0, 1.0, 0.0], ax)       # ⟂ ao tubo, na horizontal
                if np.linalg.norm(h) < 1e-6:
                    erros.append(f"guia no nó {r.no}: tubo vertical — use X e Z")
                    continue
                r.cos = tuple(float(x) for x in h / np.linalg.norm(h))
    return erros


def preparar(mod: Modelo) -> list:
    """completa o que o analisador precisa e devolve a lista de erros (vazia = pode rodar)"""
    from .caesar import cmat
    erros = []
    if not mod.elementos:
        return ["o projeto não tem elementos"]
    if not mod.coords:
        mod.coords = {mod.elementos[0].de: np.zeros(3)}
    for k, e in enumerate(mod.elementos, 1):
        nome = f"elemento {k} ({e.de}→{e.para})"
        if e.de == e.para:
            erros.append(f"{nome}: nó DE igual ao PARA")
        if e.L <= 0 and e.rigido is None:
            erros.append(f"{nome}: comprimento zero (informe ΔX, ΔY ou ΔZ)")
        if e.od <= 0 or e.t <= 0 or e.t * 2 >= e.od:
            erros.append(f"{nome}: diâmetro/parede inválidos (Ø {e.od:g} mm, parede {e.t:g} mm)")
        if not e.E:
            aplicar_material(e, e.material or "A106 B", e.material_no)
        if e.material_no and cmat.disponivel():
            try:
                e.E_quente = [cmat.modulo(T, numero=e.material_no) if T else e.E for T in e.T]
            except KeyError:
                e.E_quente = [e.E] * 9
        else:
            e.E_quente = [e.E] * 9
        if e.curva is not None and e.curva.raio <= 0:
            erros.append(f"{nome}: raio da curva inválido")
        if e.redutor and (e.redutor.get("od2", 0) <= 0 or e.redutor.get("t2", 0) <= 0 or e.L <= 0):
            erros.append(f"{nome}: redutor precisa de Ø2, parede 2 e comprimento")
        if e.junta and any((e.junta.get(c) or 0) < 0 for c in ("ka", "kt", "kb", "kr", "id_ef")):
            erros.append(f"{nome}: rigidez da junta negativa")
    erros += direcoes_guias(mod)
    nos = _nos_usados(mod)                          # suporte em nó de curva (18, 19…) existe
    for r in mod.restricoes:
        if r.no not in nos:
            erros.append(f"restrição {r.tipo} no nó {r.no}: nó não existe")
        if r.cnode and (r.cnode not in nos or r.cnode == r.no):
            erros.append(f"restrição {r.tipo} no nó {r.no}: CNODE {r.cnode} não existe (ou é o próprio nó)")
        if r.desloc and any(r.desloc) and r.tipo in MULTI_GL:
            erros.append(f"restrição {r.tipo} no nó {r.no}: deslocamento imposto só por grau de liberdade (X, Y, Z, RX, RY, RZ)")
    try:
        pos = mod.nos()
        faltam = {n for e in mod.elementos for n in (e.de, e.para)} - set(pos)   # vértices (nó de curva sai da malha)
        if faltam:
            erros.append(f"nós sem ligação com o resto do modelo: {sorted(faltam)[:10]}")
    except Exception as ex:  # noqa: BLE001
        erros.append(f"geometria: {ex}")
    if not mod.restricoes:
        erros.append("o modelo não tem nenhuma restrição (fica solto no espaço)")
    else:
        try:
            from .malha import montar, pedacos_soltos
            ml = montar(mod)
            for g in pedacos_soltos(ml, mod.restricoes):
                erros.append(f"trecho sem nenhuma restrição (fica solto no espaço): nós {g[:8]}{'…' if len(g) > 8 else ''}")
            erros += [a for a in ml.avisos if "180°" in a]
        except Exception:  # noqa: BLE001  (geometria com erro: já listado acima)
            pass
    for r in mod.restricoes:
        if r.tipo == "MOLA" and r.mola == "variavel" and not (r.rigidez and r.carga_fria):
            erros.append(f"mola no nó {r.no}: informe k e a carga a frio (ou escolha projetar)")
    return erros


def dividir(mod: Modelo, i: int) -> int:
    """divide o elemento i em dois iguais com um nó novo no meio (Break do CAESAR); devolve o índice do 2º"""
    a = mod.elementos[i]
    if a.curva is not None or a.rigido is not None or a.redutor or a.junta:
        raise ValueError("curva, rígido, redutor e junta não se dividem — divida o tubo reto vizinho")
    usados = _nos_usados(mod)                      # inclui os nós internos das curvas
    no = (a.de + a.para) // 2
    if no in usados or no <= 0:
        no = max(usados) + 1
    b = copy.deepcopy(a)
    a.d = a.d / 2.0
    b.d = b.d - a.d
    a.para, b.de = no, no
    b.nome = ""
    mod.elementos.insert(i + 1, b)
    return i + 1
