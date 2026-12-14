"""Leitura do ARQUIVO NEUTRO do CAESAR II (.CII, texto; Iecho.exe / "Neutral file interface Ver 14.00") -> Modelo.

Layout conferido no caso_a (14/dez/2026) contra o MC_INPUT.TXT da mesma análise:
  ELEMENTS  53 reais por elemento: [0] FROM [1] TO [2-4] DX DY DZ [5] Ø ext. [6] parede [7] isolamento [8] corrosão
            [9-17] T1..T9 [18-26] P1..P9 [27] E [28] ν [29] dens. tubo (0 = do banco de materiais) [30] dens. isolamento
            [31] dens. fluido [35] P hidrostática; depois linhas de inteiros: nome do elemento ("n texto"), nº da linha,
            "-1 -1" e 15 ponteiros (6+6+3): BEND RIGID EXPJT RESTRANT DISPLMNT FORCMNT / UNIFORM WIND OFFSETS ALLOWBLS
            SIF&TEES ? / REDUCERS FLANGES EQUIPMNT (ver cii_layout.py; demais seções em leitor_cii_aux.py).
  BEND      14 reais (3 linhas): [0] raio [1] tipo [2,3] ângulo1/nó1 [4,5] ângulo2/nó2 [6,7] ângulo3/nó3 [8] gomos
            [9] espessura da conexão [10] fator k — ângulo −2,0202 = 'M'.
  RIGID     1 linha: [0] peso [1] tipo.
  RESTRANT  posições de 4 linhas (6 por bloco): nó, tipo, rigidez (1,751268E12 N/cm = rígida), folga, atrito, cnode /
            cossenos / tag / linha extra.
  SIF&TEES  posições de 7 linhas (2 por bloco): [0] nó [1] tipo [2] SIF in [3] SIF out ... (demais campos não usados).
  MISCEL_1  nº do material de cada elemento; depois inteiros/reais (temperatura ambiente = 1º real da 2ª linha).
  UNITS     fatores e os mesmos rótulos do UNITS DATA do MC_INPUT.
E, ν, densidade do tubo e Sh vêm do banco do CAESAR (cmat.BIN) pelo nº do material: E(T) e Sh do registro B31.3.
"""
from __future__ import annotations

import re

import numpy as np

from .. import leitor_entrada as LE
from ..modelo import Curva, Elemento, Intersecao, Modelo, Restricao
from . import cmat
from . import leitor_cii_aux as AUX
from .neutro import RE_REAL, Neutro, reais

RIGIDA_N_CM = 1.751268e12
ROTULOS_UNIDADES = ["UNIT_SYSTEM", "NOM_DIAM_SWITCH", "LENGTH_LABEL", "FORCE_LABEL", "MASS-DYNAMICS_LABEL",
                    "MOMENT-INPUT_LABEL", "MOMENT-OUT_LABEL", "STRESS_LABEL", "TEMP_COEF_LABEL", "TEMP_CONST_LABEL",
                    "PRESSURE_LABEL", "EMOD_LABEL", "PDENS_LABEL", "IDENS_LABEL", "FDENS_LABEL", "TRANS_STIFF_LABEL",
                    "ROTL_STIFF_LABEL", "UNIF_LOAD_LABEL", "G_LOAD_LABEL", "WIND_LOAD_LABEL", "ELEVATION_LABEL",
                    "COMPOUND_LABEL", "DIAMETER_LABEL", "THICKNESS_LABEL"]


def _registros(nz, nome, n_linhas):
    """registros de tamanho fixo (n_linhas linhas de reais) da seção"""
    i, j = nz.secao(nome)
    return [sum((reais(nz.L[k + q]) for q in range(n_linhas)), []) for k in range(i, j - n_linhas + 1, n_linhas)]


def _unidades(nz):
    i, j = nz.secao("UNITS")
    k = i
    while k < j and RE_REAL.match(nz.L[k]):
        k += 1
    rot = [l.strip() for l in nz.L[k:j]]
    return LE._unidades({"UNITS DATA": (ROTULOS_UNIDADES, [rot[:len(ROTULOS_UNIDADES)]])})


def _inteiros_elemento(nz, k, j):
    """(nome, linha, ponteiros[15]) das linhas que seguem os 9 de reais do elemento"""
    m, textos, ints = k + 9, [], []
    while m < j and not RE_REAL.match(nz.L[m]):
        t = nz.L[m].split(None, 1)
        if t and t[0].isdigit() and len(nz.L[m].split()) <= 2 and not (len(t) == 2 and t[1].strip().lstrip("-").isdigit()):
            textos.append(t[1].strip() if len(t) == 2 else "")
        elif t:
            ints.append([int(x) for x in nz.L[m].split()])
        m += 1
    bloco = [x for x in ints if len(x) in (6, 3)][-3:]
    ptr = sum(bloco, []) if len(bloco) == 3 else [0] * 15
    return (textos + ["", ""])[0], (textos + ["", ""])[1], ptr


def _miscel(nz, n_el):
    i, j = nz.secao("MISCEL_1")
    vals, k = [], i
    while k < j and RE_REAL.match(nz.L[k]) and len(vals) < n_el:
        vals += reais(nz.L[k]); k += 1
    mats = [int(round(v)) for v in vals[:n_el]]
    t_amb = 21.11
    nums = re.findall(r"-?\d\.\d+E[+-]\d+", " ".join(nz.L[k:j]))
    if nums:
        t_amb = float(nums[1]) if len(nums) > 1 and abs(float(nums[0])) < 1e-12 else float(nums[0])
    return mats, t_amb


def ler(caminho) -> Modelo:
    nz = Neutro(caminho)
    u = _unidades(nz)
    mod = Modelo()
    curvas = _registros(nz, "BEND", 3)
    rigidos = _registros(nz, "RIGID", 1)
    i_el, j_el = nz.secao("ELEMENTS")
    els = nz.elementos()
    mats, mod.t_ambiente = _miscel(nz, len(els))
    linha_atual = ""
    ptrs = []
    for q, (k, v, _) in enumerate(els):
        nome, linha, ptr = _inteiros_elemento(nz, k, j_el)
        linha_atual = linha or linha_atual
        mod.nome = mod.nome or linha_atual
        mat_no = mats[q] if q < len(mats) else 0
        r = rb = None
        if mat_no and cmat.disponivel():
            try:                                  # material do job (fora do cmat.BIN): E/ν/densidade vêm do arquivo
                r = cmat.material(numero=mat_no)
                rb = cmat.material(numero=mat_no, codigo=cmat.CODIGO_B313)
            except KeyError:
                r = rb = None
        e = Elemento(de=int(v[0]), para=int(v[1]), d=np.array(v[2:5]) * u["L"], od=v[5] * u["D"], t=v[6] * u["t"],
                     t_isol=v[7] * u["t"], corrosao=v[8] * u["t"], T=list(v[9:18]),
                     P=[p * u["P"] for p in v[18:27]], P_hidro=v[35] * u["P"],
                     rho_isol=v[30] * u["rho_i"], rho_fluido=v[31] * u["rho_f"],
                     material=rb["nome"] if rb else "", material_no=mat_no, nome=nome, linha=linha_atual)
        if v[27] > 0:
            e.E = v[27] * u["E"]
        elif r:
            e.E = cmat.modulo(None, numero=mat_no)
        e.E_quente = [cmat.modulo(T, numero=mat_no) if r and T else e.E for T in e.T]   # T vazio: E a frio (MC_INPUT)
        e.nu = v[28] if v[28] > 0 else (rb["nu"] if rb else 0.3)
        e.rho_tubo = v[29] * u["rho_t"] if v[29] > 0 else (rb["densidade"] * 0.45359237 / 16387.064 if rb else 0.0)
        pb, pr, pa, ps = ptr[0], ptr[1], ptr[9], ptr[10]
        if pb and pb <= len(curvas):
            c = curvas[pb - 1]
            nos = []
            for a_, n_ in ((c[2], c[3]), (c[4], c[5]), (c[6], c[7])):
                if n_ > 0:
                    nos.append((int(n_), "M" if abs(a_ - LE.MEIO) < 1e-3 else a_))
            e.curva = Curva(raio=c[0] * u["L"], nos=nos, tipo=int(c[1]), gomos=int(c[8]),
                            t_conexao=c[9] * u["t"] if c[9] > 0 and abs(c[9] - v[6]) > 1e-6 else None,   # = parede: o MC_INPUT mostra vazio
                             k_fator=c[10] if c[10] > 0 else None)
        if pr and pr <= len(rigidos):
            e.rigido = rigidos[pr - 1][0] * u["F"]
        e.sif_ptr, e.aloc_ptr = ps, pa
        mod.elementos.append(e)
        ptrs.append(ptr)
    atual = 0
    for e in mod.elementos:                       # ALLOW_PTR só aparece onde muda
        atual = e.aloc_ptr or atual
        e.aloc_ptr = atual
    u.update(AUX.unidades_extra(nz))
    AUX.admissiveis(nz, mod, u)                   # Sc/Sh 0 = do banco (registro B31.3)
    _restricoes(nz, mod, u)
    _tes(nz, mod, u)
    AUX.aplicar(nz, mod, ptrs, u)                 # uniformes, reduções, juntas, forças, deslocamentos
    i, j = nz.secao("COORDS")
    for l in nz.L[i + 1:j]:
        m = re.match(r"^\s*(\d+)((?:\s*-?\d\.\d+E[+-]\d+){3})\s*$", l)
        if m:
            mod.coords[int(m[1])] = np.array([float(x) for x in re.findall(r"-?\d\.\d+E[+-]\d+", m[2])]) * u["L"]
    return mod


def _restricoes(nz, mod, u):
    i, j = nz.secao("RESTRANT")
    for k in range(i, j - 3, 4):
        a, b = reais(nz.L[k]), reais(nz.L[k + 1])
        if not a or a[0] <= 0:
            continue
        if int(a[1]) not in LE.TIPO_RESTRICAO:
            raise ValueError(f"tipo de restrição {int(a[1])} no nó {int(a[0])} não suportado")
        tag = nz.L[k + 2].strip().split(None, 1)
        rig = a[2]
        tipo = LE.TIPO_RESTRICAO[int(a[1])]
        mod.restricoes.append(Restricao(
            no=int(a[0]), tipo=tipo,
            rigidez=None if rig <= 0 or rig >= RIGIDA_N_CM * 0.999 else rig * u["KROT" if tipo[0] == "R" else "K"],
            folga=max(a[3], 0.0) * u["L"], atrito=max(a[4], 0.0), cnode=int(max(a[5], 0)),
            cos=tuple(b[:3]), tag=tag[1] if len(tag) == 2 else ""))


def _tes(nz, mod, u):
    i, j = nz.secao("SIF&TEES")
    for k in range(i, j - 6, 7):
        v = reais(nz.L[k]) + reais(nz.L[k + 1]) + reais(nz.L[k + 2])
        if not v or v[0] <= 0:
            continue
        mod.intersecoes.append(Intersecao(no=int(v[0]), tipo=int(v[1]), sif_in=v[2] if v[2] > 0 else None,
                                          sif_out=v[3] if v[3] > 0 else None,
                                          t_pad=max(v[14], 0.0) * u["t"] if len(v) > 14 else 0.0))
