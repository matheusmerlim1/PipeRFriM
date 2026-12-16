"""Suportes do modelo: biblioteca de suportes PRONTOS e suportes importados com o desenho de como foram criados.

Um suporte = registro em Modelo.suportes + as restrições dele em Modelo.restricoes, ligadas pela TAG:
    {"tag": "S-1", "modelo": "sapata_guia", "fonte": "biblioteca"}                       (desenho paramétrico)
    {"tag": "PIP-SUP-044", "modelo": "Pipe Guide D", "chave": "sapata_guia", "fonte": "importado",
     "tri": [[x, y, z] × 3 …]}            (malha da peça do SOLIDWORKS, mm, relativa ao nó, eixos do CAESAR)
O desenho segue a restrição com a mesma tag (nó renumerado ou movido: o desenho vai junto; restrição apagada: some).
As restrições são as de uso corrente para cada tipo — o tipo do apoio é decisão de projeto: confira.
"""
from __future__ import annotations

import numpy as np

from .modelo import Restricao

MU = 0.3                                              # atrito aço × aço (padrão do CAESAR)
# chave: (nome na tela, [(tipo, atrito)], descrição)
BIBLIOTECA = {
    "sapata": ("Sapata (apoio simples)", [("+Y", MU)], "apoio por baixo, desliza com atrito"),
    "sapata_guia": ("Sapata com guia", [("+Y", MU), ("GUI", 0.0)], "apoio + guia lateral"),
    "sapata_batente": ("Sapata com batente axial", [("+Y", MU), ("LIM", 0.0)], "apoio + batente ao longo do tubo"),
    "sapata_guia_batente": ("Sapata com guia e batente", [("+Y", MU), ("GUI", 0.0), ("LIM", 0.0)],
                            "apoio + guia + batente"),
    "ancoragem": ("Ancoragem", [("ANC", 0.0)], "fixa as 6 direções"),
    "bracadeira": ("Braçadeira / U-bolt", [("+Y", MU), ("GUI", 0.0)], "abraça o tubo: apoio + lateral"),
    "tirante": ("Tirante rígido (hanger)", [("+Y", 0.0)], "pendurado por cima: segura o peso"),
    "mola": ("Mola (a projetar)", [("MOLA", 0.0)], "suporte de mola: o programa escolhe a mola"),
    "guia_vertical": ("Guia de tubo vertical", [("X", 0.0), ("Z", 0.0)], "trava as duas direções horizontais"),
}
# modelo do catálogo do SolidPlant (OriginalFile) → desenho paramétrico equivalente (quando não há malha)
DO_SOLIDPLANT = [("spring", "mola"), ("guide", "sapata_guia"), ("clamp", "bracadeira"), ("u-bolt", "bracadeira"),
                 ("ubolt", "bracadeira"), ("hanger", "tirante")]


def chave_do_modelo(modelo: str) -> str:
    m = (modelo or "").lower()
    return next((k for p, k in DO_SOLIDPLANT if p in m), "sapata")


def _eixo(mod, no):
    e = next((x for x in mod.elementos if no in (x.de, x.para) and np.linalg.norm(x.d) > 0), None)
    d = np.asarray(e.d, float) if e is not None else np.array([1.0, 0.0, 0.0])
    return d / (np.linalg.norm(d) or 1.0)


def vertical(mod, no) -> bool:
    return abs(_eixo(mod, no)[1]) > 0.99


def nova_tag(mod) -> str:
    usadas = {r.tag for r in mod.restricoes} | {s.get("tag") for s in mod.suportes}
    k = 1
    while f"S-{k}" in usadas:
        k += 1
    return f"S-{k}"


def criar(mod, no: int, chave: str, tag: str | None = None) -> dict:
    """põe um suporte pronto no nó: restrições + registro. Guia/braçadeira em tubo vertical = X e Z."""
    if chave not in BIBLIOTECA:
        raise KeyError(chave)
    tag = tag or nova_tag(mod)
    remover(mod, tag)
    tipos = BIBLIOTECA[chave][1]
    if vertical(mod, no) and any(t == "GUI" for t, _ in tipos):
        tipos = [("X", 0.0), ("Z", 0.0)]
    for t, mu in tipos:
        mod.restricoes.append(Restricao(no=no, tipo=t, atrito=mu, tag=tag,
                                        mola="projetar" if t == "MOLA" else ""))
    s = {"tag": tag, "modelo": chave, "fonte": "biblioteca"}
    mod.suportes.append(s)
    return s


def remover(mod, tag: str) -> int:
    """tira o suporte (registro e restrições com a tag); devolve quantas restrições saíram"""
    n = len(mod.restricoes)
    mod.restricoes = [r for r in mod.restricoes if r.tag != tag]
    vivas = {r.tag for r in mod.restricoes}                 # (e os órfãos: restrição apagada à mão)
    mod.suportes = [s for s in mod.suportes if s.get("tag") != tag and s.get("tag") in vivas]
    return n - len(mod.restricoes)


def onde(mod) -> list[tuple[dict, int]]:
    """[(suporte, nó)] dos suportes que ainda têm restrição (o nó é o da restrição com a mesma tag)"""
    no_da_tag = {}
    for r in mod.restricoes:
        if r.tag:
            no_da_tag.setdefault(r.tag, r.no)
    return [(s, no_da_tag[s["tag"]]) for s in mod.suportes if s.get("tag") in no_da_tag]


def importado(tag: str, modelo: str, tri_rel) -> dict:
    """registro de suporte vindo do SOLIDWORKS com a malha (n, 3, 3) relativa ao nó, eixos do CAESAR"""
    t = np.round(np.asarray(tri_rel, float), 1)
    return {"tag": tag, "modelo": modelo, "chave": chave_do_modelo(modelo), "fonte": "importado",
            "tri": t.tolist() if t.size else []}
