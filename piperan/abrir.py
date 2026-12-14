"""Abrir qualquer entrada aceita → Modelo pronto para analisar (com casos de carga).

.pfm (projeto do PipeRFriM), .C2 (CAESAR II), .CII (neutro), _INPUT.TXT (relatório de entrada; casos do _OUTPUT.TXT ao lado, se houver), .pcf (PCF).
Sem casos no arquivo → casos recomendados (mesma regra do CAESAR, piperan.casos_padrao).
"""
from __future__ import annotations

from pathlib import Path

from .casos_padrao import casos_padrao

EXTENSOES = "Modelos de tubulação (*.pfm *.C2 *.c2 *.CII *.cii *.pcf *.PCF *.TXT *.txt)"


def _saida_ao_lado(p: Path):
    for nome in (p.name.replace("INPUT", "OUTPUT"), p.name.replace("input", "output")):
        q = p.with_name(nome)
        if q != p and q.exists():
            return q
    return None


def abrir(caminho) -> tuple:
    """→ (Modelo, avisos, origem dos casos: "arquivo" | "saída do CAESAR" | "padrão")"""
    p = Path(caminho)
    ext = p.suffix.lower()
    avisos = []
    origem = "arquivo"
    if ext == ".pfm":
        from .projeto import carregar
        mod = carregar(p)
    elif ext == ".c2":
        from .caesar.leitor_c2 import ler_c2
        mod = ler_c2(p)
    elif ext == ".cii":
        from .caesar.leitor_cii import ler
        mod = ler(p)
    elif ext == ".pcf":
        from .pcf import converter
        mod, avisos = converter(p)
    elif ext == ".txt":
        from .leitor_entrada import casos_da_saida, ler
        mod = ler(p)
        s = _saida_ao_lado(p)
        if s is not None and not mod.casos:
            mod.casos = casos_da_saida(s)
            origem = "saída do CAESAR"
    else:
        raise ValueError(f"formato não reconhecido: {p.name}")
    if not mod.casos:
        mod.casos = casos_padrao(mod)
        origem = "padrão"
    mod.nome = mod.nome or p.stem
    return mod, list(avisos), origem
