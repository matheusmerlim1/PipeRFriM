"""Leitura do arquivo neutro do CAESAR II (.CII, texto) — formato visto no CAESAR v14 (Iecho.exe).

Seções "#$ NOME"; números reais em campos de 13 colunas ("%13.6E") depois de 2 espaços.
ELEMENTS: cada elemento = 9 linhas de reais (53 valores) + linhas de inteiros/nomes (layout em cii_layout.py).
Quem monta o Modelo é leitor_cii.py / leitor_cii_aux.py; quem grava é escrever_cii.py.
"""
import re
from pathlib import Path

RE_REAL = re.compile(r"^\s*-?\d\.\d{6}E[+-]\d{2}")


def reais(linha):
    s = linha.rstrip("\n")
    return [float(s[k:k + 13]) for k in range(2, len(s.rstrip()), 13)]


def linha_reais(vals):
    return "  " + "".join(f"{v:13.6E}" for v in vals)


def linha_inteiros(vals):
    """inteiros como o Iecho grava: 1º campo com 15 colunas, os demais com 13 (largura fixa — com 15 em todos o
    Iecho se perde: "Error processing SIF&TEES section", 3/dez)"""
    return "".join(f"{v:15d}" if q == 0 else f"{v:13d}" for q, v in enumerate(vals))


class Neutro:
    def __init__(self, caminho):
        self.caminho = caminho
        self.L = Path(caminho).read_text(encoding="latin1").splitlines()

    def secao(self, nome):
        i = next(k for k, l in enumerate(self.L) if l.startswith("#$ " + nome))
        j = next((k for k in range(i + 1, len(self.L)) if self.L[k].startswith("#$")), len(self.L))
        return i + 1, j

    def registros(self, nome, n_linhas):
        """registros de tamanho fixo (n_linhas linhas de reais cada) da seção"""
        i, j = self.secao(nome)
        return [sum((reais(self.L[k + q]) for q in range(n_linhas)), []) for k in range(i, j - n_linhas + 1, n_linhas)]

    def rotulos_unidades(self):
        """rótulos de texto da seção UNITS (depois das linhas de fatores reais)"""
        i, j = self.secao("UNITS")
        k = i
        while k < j and RE_REAL.match(self.L[k]):
            k += 1
        return [l.strip() for l in self.L[k:j]]

    def elementos(self):
        """[(índice da 1ª linha real, [53 valores], nome da linha ou None)]"""
        i, j = self.secao("ELEMENTS")
        out, k = [], i
        while k < j:
            if RE_REAL.match(self.L[k]):
                vals = sum((reais(self.L[k + q]) for q in range(9)), [])
                nome = None
                m = k + 9
                while m < j and not RE_REAL.match(self.L[m]):
                    t = self.L[m].strip().split(None, 1)
                    if len(t) == 2 and t[0].isdigit() and not t[1].replace(" ", "").lstrip("-").isdigit():
                        nome = nome or t[1]
                    m += 1
                out.append((k, vals, nome))
                k = m
            else:
                k += 1
        return out
