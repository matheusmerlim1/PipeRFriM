"""Abrir qualquer entrada aceita → Modelo pronto para analisar (com casos de carga).

.pfm (projeto do PipeRFriM), .C2 (CAESAR II), .CII (neutro), _INPUT.TXT (relatório de entrada; casos do _OUTPUT.TXT ao lado, se houver), .pcf (PCF; com parametros.json e leitura/ ao lado, aplica T/P/parede e tipos de suporte
como o Modelador), .SLDASM (linha do SolidPlant lida direto no SOLIDWORKS, sem PCF: piperan.solidworks).
Sem casos no arquivo → casos recomendados (mesma regra do CAESAR, piperan.casos_padrao).
"""
from __future__ import annotations

from pathlib import Path

from .casos_padrao import casos_padrao

EXTENSOES = "Modelos de tubulação (*.pfm *.C2 *.c2 *.CII *.cii *.pcf *.PCF *.TXT *.txt *.SLDASM *.sldasm)"


def _saida_ao_lado(p: Path):
    for nome in (p.name.replace("INPUT", "OUTPUT"), p.name.replace("input", "output")):
        q = p.with_name(nome)
        if q != p and q.exists():
            return q
    return None


def _ajustar_pcf(mod, p: Path) -> list:
    """parametros.json ao lado do .pcf (tela do Modelador: T/P/parede por linha, tipo de cada suporte) + a leitura de
    cada isométrico em leitura/<iso>.json → aplica no modelo (ajuste.ajustar). Sem os arquivos: o PCF fica como veio."""
    import json
    arq = p.with_name("parametros.json")
    if not arq.exists():
        return []
    try:
        par = json.loads(arq.read_text(encoding="utf-8"))
        for q in par:
            rede = p.with_name("leitura") / (Path(q["arquivo"]).stem + ".json")
            q["rede"] = json.loads(rede.read_text(encoding="utf-8"))
    except (OSError, ValueError, KeyError, TypeError) as e:
        return [f"parametros.json ao lado do PCF não aplicado ({e})"]
    from .ajuste import ajustar
    r = ajustar(mod, par)
    return [f"parametros.json aplicado: {r['elementos']} elementos, {r['restricoes']} suportes"] + list(r.get("avisos", []))


def _spec(mod, d) -> list:
    """corrosão, parede e limite P × T da SPEC da linha (biblioteca de specs da máquina: specs_locais)"""
    from .specs_locais import aplicar
    spec = (d.get("cabecalho") or {}).get("PIPING-SPEC", "")
    try:
        return aplicar(mod, spec, {c.get("item-code") or "" for c in d.get("componentes", [])})
    except Exception as e:  # noqa: BLE001 — biblioteca ilegível não impede abrir a linha
        return [f"biblioteca de specs não lida ({e})"]


def abrir(caminho, log=lambda t: None) -> tuple:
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
        from .pcf_leitura import ler as ler_pcf
        d = ler_pcf(p)
        mod, avisos = converter(p)
        avisos = list(avisos) + _ajustar_pcf(mod, p) + _spec(mod, d)
    elif ext == ".sldasm":
        from .pcf import converter_dados
        from .solidworks import ler_sldasm
        d, avisos = ler_sldasm(p, log=log)
        mod, av = converter_dados(d)
        semtp = any("temperatura/pressão não vieram" in a for a in avisos)
        avisos = list(avisos) + [a for a in av if not (semtp and a.startswith("o PCF não traz"))] + _spec(mod, d)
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
