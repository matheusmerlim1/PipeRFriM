"""Grava o Modelo (criado ou editado no programa, ou lido de .C2/.CII/.pcf) como ARQUIVO NEUTRO do CAESAR II (.CII,
"Neutral file interface Ver 14.00"), para abrir no CAESAR (File > Import > CAESAR II Neutral File).

    avisos = escrever_cii(mod, caminho)      # grava (CRLF, latin-1) e devolve a lista de avisos
    txt = texto_cii(mod, avisos=lista)       # o texto do arquivo

Layout em cii_layout.py. Unidades gravadas = as do caso_a ("SI (mm)": mm, N, N.m, kPa, kg/cm³, N/cm, N.m/grau, °C),
convertidas das unidades internas. O que o .CII não representa (ou cujo campo não foi conferido num arquivo do
CAESAR) vai para a lista de avisos, nunca some calado:
  - casos de carga (o .CII não tem casos); −tolerância de fabricação; suportes de MOLA (cabides) — a "variável" com
    k vira restrição Y com essa rigidez, sem a carga a frio; as projetadas/constantes não são gravadas;
  - GUI/LIM viram restrição X com cossenos (direção pelo eixo do tubo, como projeto.preparar; GUI em tubo
    vertical = X + Z); deslocamento imposto em restrição que não seja X/Y/Z/RX/RY/RZ rígida, sem folga/atrito/cossenos;
  - junta de expansão, deslocamentos e forças: layout NÃO conferido com um .CII do CAESAR (avisa quando há);
  - curva com mais de 3 nós intermediários; elemento sem nº de material; restrição/SIF/força sem elemento no nó.
E, ν e densidade iguais aos do banco do CAESAR (cmat.BIN) vão em branco (0) para o CAESAR usar o banco (e E a quente).
"""
from __future__ import annotations

from pathlib import Path

import numpy as np

from ..modelo import Modelo
from . import cii_layout as L
from . import cmat

MEIO = -2.0202
LB_IN3 = 0.45359237 / 16387.064
TRANSL, ROT = ("X", "Y", "Z"), ("RX", "RY", "RZ")


def escrever_cii(mod: Modelo, caminho) -> list:
    avisos = []
    txt = texto_cii(mod, avisos)
    p = Path(caminho)
    tmp = p.with_name(p.name + ".tmp")
    tmp.write_bytes(txt.replace("\n", "\r\n").encode("latin1", "replace"))
    tmp.replace(p)
    return avisos


def texto_cii(mod: Modelo, avisos: list | None = None) -> str:
    return "\n".join(_Escritor(mod, avisos if avisos is not None else []).linhas()) + "\n"


def _avisa(avisos, msg):
    if msg not in avisos:
        avisos.append(msg)


class _Escritor:
    def __init__(self, mod, avisos):
        self.mod, self.av = mod, avisos
        self.els = mod.elementos
        self.ptr = [[0] * 15 for _ in self.els]
        self.tab = {k: [] for k in ("BEND", "RIGID", "EXPJT", "RESTRANT", "DISPLMNT", "FORCMNT", "UNIFORM",
                                    "ALLOWBLS", "SIF&TEES", "REDUCERS")}
        self.cand = self._candidatos()

    # ---------------------------------------------------------------- nós -> elementos
    def _candidatos(self):
        """nó -> elementos que o contêm (1º os que terminam nele, depois a curva, depois os que começam nele)"""
        out = {}
        for ordem in ("para", "curva", "de"):
            for i, e in enumerate(self.els):
                nos = [e.para] if ordem == "para" else [e.de] if ordem == "de" else \
                      [n for n, _ in (e.curva.nos if e.curva else [])]
                for n in nos:
                    lst = out.setdefault(int(n), [])
                    if i not in lst:
                        lst.append(i)
        return out

    def _agrupar(self, itens, por_bloco, nome, oque):
        """[(nó, dado)] -> {elemento: [dado...]} com no máximo por_bloco por elemento"""
        grupos = {}
        for no, dado in itens:
            for i in self.cand.get(int(no), []):
                if len(grupos.setdefault(i, [])) < por_bloco:
                    grupos[i].append(dado)
                    break
            else:
                _avisa(self.av, f"{oque} no nó {no} não gravado: nenhum elemento com vaga para ele ({nome})")
        return grupos

    # ---------------------------------------------------------------- arquivo
    def linhas(self):
        if self.mod.casos:
            _avisa(self.av, f"{len(self.mod.casos)} casos de carga não vão no .CII (o neutro não guarda casos): "
                            "refaça-os no CAESAR (Static Analysis)")
        self._elementos_aux()
        self._restricoes()
        self._nodais()
        self._sifs()
        out = self._versao()
        out += ["#$ CONTROL "] + self._control()
        out += ["#$ ELEMENTS"] + self._elementos()
        out += ["#$ AUX_DATA"]
        tam = {"BEND": L.L_BEND, "RIGID": L.L_RIGID, "EXPJT": L.L_JUNTA, "UNIFORM": L.L_UNIFORME,
               "ALLOWBLS": L.L_ADMISSIVEL, "REDUCERS": L.L_REDUTOR, "DISPLMNT": L.L_NOS, "FORCMNT": L.L_NOS}
        for s in L.SECOES[4:18]:
            out.append("#$ " + s.ljust(8))
            if s in ("RESTRANT", "SIF&TEES"):
                out += [l for bloco in self.tab[s] for l in bloco]
            elif s in tam:
                out += [l for reg in self.tab[s] for l in L.linhas_registro(reg, tam[s])]
        out += ["#$ MISCEL_1"] + self._miscel()
        out += ["#$ UNITS   "] + L.linhas_registro(L.UNITS_FATORES, [6, 6, 6, 4]) + L.UNITS_ROTULOS
        out += ["#$ COORDS  ", L.linha_inteiros([len(self.mod.coords)])]
        for n, p in self.mod.coords.items():
            out.append(f"{int(n):15d}" + "".join(L.real(x / L.U_L) for x in np.asarray(p, float)))
        return out

    def _versao(self):
        txt = [f"PROJECT:{self.mod.nome or ''}", "", "CLIENT :", "", "ANALYST:", ""]
        notas = (self.mod.notas or "").splitlines() or [""]
        txt += [f"NOTES  :{notas[0]}"] + notas[1:53]
        if len(notas) > 53:
            _avisa(self.av, "notas com mais de 53 linhas: o resto não cabe no título do .CII")
        txt += [""] * (59 - len(txt)) + ["Data generated by PipeRFriM / Neutral file interface Ver 14.00"]
        return ["#$ VERSION ", "    5.00000      14.0000        1252"] + [("    " + t)[:77].ljust(77) for t in txt]

    def _control(self):
        n = {k: len(v) for k, v in self.tab.items()}
        return [L.linha_inteiros([len(self.els), 0, 0, 0, n["REDUCERS"], 0]),
                L.linha_inteiros([n["BEND"], n["RIGID"], n["EXPJT"], n["RESTRANT"], n["DISPLMNT"], n["FORCMNT"]]),
                L.linha_inteiros([n["UNIFORM"], 0, 0, n["ALLOWBLS"], n["SIF&TEES"], 0]),
                L.linha_inteiros([0])]

    # ---------------------------------------------------------------- elementos
    def _novo(self, tabela, i, reg):
        self.tab[tabela].append(reg)
        self.ptr[i][L.PTR[tabela]] = len(self.tab[tabela])

    def _material(self, e):
        if e.material_no:
            return int(e.material_no)
        if e.material and cmat.disponivel():
            try:
                return int(cmat.material(nome=e.material)["numero"])
            except KeyError:
                pass
        _avisa(self.av, f"elemento {e.de}→{e.para} sem nº de material do CAESAR ({e.material or 'sem material'}): "
                        "gravado 0 — escolha o material no CAESAR")
        return 0

    def _banco(self, num):
        if not num or not cmat.disponivel():
            return None
        try:
            rb = cmat.material(numero=num, codigo=cmat.CODIGO_B313)
            return cmat.modulo(None, numero=num), rb["nu"], rb["densidade"] * LB_IN3
        except KeyError:
            return None

    def _elementos(self):
        out, linha_ant = [], None
        self.mats = []
        for i, e in enumerate(self.els):
            num = self._material(e)
            self.mats.append(num)
            db = self._banco(num)
            igual = lambda x, y: db is not None and np.isclose(x, y, rtol=1e-4)
            v = [0.0] * 53
            v[0], v[1] = e.de, e.para
            v[2:5] = [x / L.U_L for x in np.asarray(e.d, float)]
            v[5], v[6], v[7], v[8] = e.od / L.U_L, e.t / L.U_L, e.t_isol / L.U_L, e.corrosao / L.U_L
            v[9:18] = [float(x or 0.0) for x in (list(e.T) + [0.0] * 9)[:9]]
            v[18:27] = [float(x or 0.0) / L.U_P for x in (list(e.P) + [0.0] * 9)[:9]]
            if e.E and not (db and igual(e.E, db[0])):
                v[27] = e.E / L.U_E
            if e.nu and not (db and igual(e.nu, db[1])):
                v[28] = e.nu
            if e.rho_tubo and not (db and igual(e.rho_tubo, db[2])):
                v[29] = e.rho_tubo / L.U_RHO
            v[30], v[31] = e.rho_isol / L.U_RHO, e.rho_fluido / L.U_RHO
            v[35] = e.P_hidro / L.U_P
            v[46] = v[47] = L.BRANCO
            if e.tol_fabricacao:
                _avisa(self.av, "tolerância de fabricação (−mill tol) não gravada: campo do .CII não conferido — "
                                "informe no CAESAR")
            out += L.linhas_registro(v, [6] * 8 + [5])
            linha = e.linha or ""
            out.append(L.linha_texto(e.nome or ""))
            out.append(L.linha_texto(linha if linha != linha_ant else ""))
            linha_ant = linha if linha else linha_ant
            out.append(L.linha_inteiros([-1, -1]))
            p = self.ptr[i]
            out += [L.linha_inteiros(p[:6]), L.linha_inteiros(p[6:12]), L.linha_inteiros(p[12:])]
        return out

    def _elementos_aux(self):
        ant_u, ant_a, regs_u, regs_a = None, None, {}, {}
        for i, e in enumerate(self.els):
            if e.curva is not None:
                c = e.curva
                if len(c.nos) > 3:
                    _avisa(self.av, f"curva {e.de}→{e.para}: só 3 nós intermediários cabem no .CII ({len(c.nos)})")
                r = [c.raio / L.U_L, c.tipo or 0]
                for no, ang in (list(c.nos) + [(0, 0.0)] * 3)[:3]:
                    r += [MEIO if ang == "M" else float(ang or 0.0), no]
                r += [c.gomos or 0, (c.t_conexao or e.t) / L.U_L, c.k_fator or 0.0, 0.0, 0.0, 0.0]
                self._novo("BEND", i, r)
            if e.rigido is not None:
                self._novo("RIGID", i, [e.rigido / L.U_F, 0.0])
            if e.redutor:
                r = e.redutor
                self._novo("REDUCERS", i, [r["od2"] / L.U_L, r["t2"] / L.U_L, r.get("alfa") or 0.0] + [0.0] * 7)
            if e.junta:
                _avisa(self.av, "junta de expansão: layout do EXPJT no .CII não conferido com arquivo do CAESAR — "
                                "confira as rigidezes no CAESAR")
                j = e.junta
                k = lambda c, f: (j.get(c) / f) if j.get(c) else L.RIGIDA
                self._novo("EXPJT", i, [k("ka", L.U_K), k("kt", L.U_K), k("kb", L.U_KROT), k("kr", L.U_KROT),
                                        (j.get("id_ef") or 0.0) / L.U_L])
            # carga uniforme e admissível: só onde muda (os seguintes herdam, como no CAESAR)
            u = []
            for vet in (list(e.uniforme) + [None] * 9)[:9]:
                if vet is None:
                    u += [0.0] * 4
                else:
                    v, g = vet
                    u += [x / (1.0 if g else L.U_U) for x in np.asarray(v, float)] + [1.0 if g else 0.0]
            chave = tuple(np.round(u, 9))
            if chave != ant_u and (ant_u is not None or any(u)):
                if chave not in regs_u:
                    self.tab["UNIFORM"].append(u); regs_u[chave] = len(self.tab["UNIFORM"])
                self.ptr[i][L.PTR["UNIFORM"]] = regs_u[chave]
            ant_u = chave
            a = tuple(self._admissivel(e))
            if a != ant_a:
                if a not in regs_a:
                    self.tab["ALLOWBLS"].append(list(a)); regs_a[a] = len(self.tab["ALLOWBLS"])
                self.ptr[i][L.PTR["ALLOWBLS"]] = regs_a[a]
            ant_a = a

    def _admissivel(self, e):
        v = L.registro_admissivel()
        por_caso = self.mod.admissiveis.get(e.aloc_ptr) or {}
        for c, a in por_caso.items():
            if a.codigo and a.codigo not in L.CODIGO:
                _avisa(self.av, f"admissível com código {a.codigo}: gravado como B31.3")
            if a.Sc:
                v[0] = a.Sc / L.U_S
            c = int(c)
            if not 1 <= c <= 9:
                continue
            sh = a.Sh[0] if a.Sh else None
            v[c if c <= 3 else 8 + c] = (sh or 0.0) / L.U_S
            v[3 + c if c <= 3 else 14 + c] = a.f if a.f else 1.0
        return v

    # ---------------------------------------------------------------- restrições e deslocamentos
    def _eixo(self, no):
        for e in self.els:
            if no in (e.de, e.para) and e.L > 0:
                return np.asarray(e.d, float) / e.L
        return None

    def _restricoes(self):
        itens, self.desl = [], {}
        rig_t = L.RIGIDA * L.U_K
        from ..solver import K_RIGIDO_ROT
        for r in self.mod.restricoes:
            tipo, cos = r.tipo, tuple(float(x) for x in (r.cos or (0, 0, 0)))
            k, gap, mu = r.rigidez, r.folga or 0.0, r.atrito or 0.0
            if tipo == "MOLA":
                if r.mola == "variavel" and r.rigidez:
                    _avisa(self.av, f"mola no nó {r.no}: gravada como restrição Y com k (sem a carga a frio) — "
                                    "o .CII não leva cabides; refaça no CAESAR (Hangers)")
                    tipo = "Y"
                else:
                    _avisa(self.av, f"mola ({r.mola or 'projetar'}) no nó {r.no} NÃO gravada: o .CII não leva "
                                    "cabides — projete no CAESAR (Hangers)")
                    continue
            dirs = [(tipo, cos)]
            if tipo in ("GUI", "LIM"):
                ax = self._eixo(r.no)
                if np.linalg.norm(cos) > 1e-9:
                    dirs = [("X", cos)]
                elif ax is None:
                    _avisa(self.av, f"{tipo} no nó {r.no} não gravada: nó sem tubo para dar a direção"); continue
                elif tipo == "LIM":
                    dirs = [("X", tuple(ax))]
                else:
                    h = np.cross([0.0, 1.0, 0.0], ax)
                    dirs = [("X", (0.0, 0.0, 0.0)), ("Z", (0.0, 0.0, 0.0))] if np.linalg.norm(h) < 1e-6 else \
                           [("X", tuple(h / np.linalg.norm(h)))]
                _avisa(self.av, "GUI/LIM gravadas como restrição X com cossenos (direção pelo eixo do tubo)")
            dl = [x for x in (r.desloc or [])]
            if any(x for x in dl):
                if tipo in TRANSL + ROT and not r.rigidez and not gap and not mu and np.linalg.norm(cos) < 1e-9:
                    g = (TRANSL + ROT).index(tipo)
                    f = L.U_ROT if g >= 3 else L.U_L
                    lin = self.desl.setdefault(r.no, np.full((9, 6), L.BRANCO))
                    lin[:, g] = [(float(x or 0.0) / f) for x in (dl + [None] * 9)[:9]]
                    continue                       # no CAESAR o deslocamento já prende o grau de liberdade
                _avisa(self.av, f"deslocamento imposto no nó {r.no} ({tipo}) não gravado: só vai para .CII em "
                                "restrição X/Y/Z/RX/RY/RZ rígida, sem folga, atrito nem cossenos")
            for t, c in dirs:
                if t not in L.TIPO_RESTRICAO:
                    _avisa(self.av, f"restrição {t} no nó {r.no} não gravada: tipo sem código no .CII"); continue
                rot = t in ROT
                lim = K_RIGIDO_ROT if rot else rig_t
                kk = L.RIGIDA if not k or k >= 0.999 * lim else k / (L.U_KROT if rot else L.U_K)
                itens.append((r.no, [r.no, L.TIPO_RESTRICAO[t], kk, gap / L.U_L, mu, r.cnode or 0], c, r.tag or ""))
        grupos = self._agrupar([(it[0], it) for it in itens], L.N_POS_RESTRICAO, "máx. 6 por elemento", "restrição")
        for i in sorted(grupos):
            bloco = []
            for q in range(L.N_POS_RESTRICAO):
                if q < len(grupos[i]):
                    _, a, c, tag = grupos[i][q]
                else:
                    a, c, tag = [0.0] * 6, (0.0, 0.0, 0.0), ""
                bloco += [L.linha_reais(a), L.linha_reais(c), L.linha_texto(tag), L.linha_texto("")]
            self._novo("RESTRANT", i, bloco)

    def _nodais(self):
        """DISPLMNT e FORCMNT: 2 nós por elemento, cada um com 9 vetores × 6 componentes"""
        forcas = {}
        for no, vets in self.mod.forcas.items():
            m = np.zeros((9, 6))
            for j, v in enumerate(list(vets)[:9]):
                if v is not None:
                    v = np.asarray(v, float)
                    m[j] = np.r_[v[:3] / L.U_F, v[3:6] / L.U_M]
            if m.any():
                forcas[no] = m
        for nome, dados, oque in (("DISPLMNT", self.desl, "deslocamento"), ("FORCMNT", forcas, "força")):
            if dados:
                _avisa(self.av, f"{oque}s: layout do {nome} no .CII não conferido com arquivo do CAESAR — confira "
                                "no CAESAR")
            grupos = self._agrupar([(n, (n, m)) for n, m in dados.items()], 2, "máx. 2 nós por elemento", oque)
            for i in sorted(grupos):
                reg = []
                for q in range(2):
                    no, m = grupos[i][q] if q < len(grupos[i]) else (0, np.zeros((9, 6)))
                    reg += [float(no)] + list(m.ravel())
                self._novo(nome, i, reg)

    def _sifs(self):
        itens = []
        for t in self.mod.intersecoes:
            v = L.posicao_sif()
            v[0], v[1] = t.no, t.tipo
            v[2], v[3] = t.sif_in or 0.0, t.sif_out or 0.0
            v[14] = (t.t_pad or 0.0) / L.U_L
            itens.append((t.no, v))
        grupos = self._agrupar(itens, L.N_POS_SIF, "máx. 2 por elemento", "SIF/tê")
        for i in sorted(grupos):
            vals = sum((grupos[i][q] if q < len(grupos[i]) else L.posicao_sif() for q in range(L.N_POS_SIF)), [])
            self._novo("SIF&TEES", i, L.linhas_registro(vals, [6] * 7 * L.N_POS_SIF))

    def _miscel(self):
        out = L.linhas_registro([float(m) for m in self.mats], [6] * (len(self.mats) // 6) +
                                ([len(self.mats) % 6] if len(self.mats) % 6 else []))
        r = L.real
        out += [f"{1:15d}{0:13d}{0:13d}{2:13d}{r(0)}{1:13d}",
                f"{0:15d}{0:13d}{r(self.mod.t_ambiente)}{r(21.6)}{0:13d}{0:13d}",
                f"{0:15d}{0:13d}{0:13d}{0:13d}{r(0.25)}{3:13d}",
                f"{3:15d}"]
        return out
