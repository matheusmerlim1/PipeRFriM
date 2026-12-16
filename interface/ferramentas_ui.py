"""Comandos das barras laterais (como as do CAESAR II): perguntam o que falta numa caixa simples e chamam
piperan.edicao. Todos aceitam os valores por argumento (testes) e, sem eles, perguntam na tela."""
from __future__ import annotations

import numpy as np
from PySide6.QtWidgets import (QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QFormLayout, QInputDialog,
                               QSpinBox)

from piperan import edicao as ED


class _Caixa(QDialog):
    """formulário pequeno: campos = [(rótulo, widget)]"""

    def __init__(self, j, titulo, campos):
        super().__init__(j)
        self.setWindowTitle(titulo)
        f = QFormLayout(self)
        for rot, w in campos:
            f.addRow(rot, w)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        f.addRow(bb)


def _spin(v, a=1, b=999999):
    w = QSpinBox()
    w.setRange(a, b)
    w.setValue(v)
    return w


def _dspin(v, a=-1e9, b=1e9, dec=1):
    w = QDoubleSpinBox(decimals=dec)
    w.setRange(a, b)
    w.setValue(v)
    return w


def _pronto(j, msg, i=None):
    """recarrega a entrada no elemento i, marca alteração e registra"""
    j.entrada.carregar(j.mod, j.entrada.i if i is None else i)
    j._mudou()
    j.log(msg)
    j.statusBar().showMessage(msg)


def _erro(j, ex):
    j.log(f"não deu: {ex}")
    j.statusBar().showMessage(f"não deu: {ex}")
    return False


def _trecho(j, titulo, extra=()):
    """pergunta Do elemento / Até o elemento (1 = primeiro) + campos extras; devolve (i, k, widgets) ou None"""
    n, i = len(j.mod.elementos), j.entrada.i + 1
    w_i, w_k = _spin(i, 1, n), _spin(i, 1, n)
    d = _Caixa(j, titulo, [("Do elemento:", w_i), ("Até o elemento:", w_k), *extra])
    if not d.exec():
        return None
    a, b = sorted((w_i.value() - 1, w_k.value() - 1))
    return a, b


def girar(j, i=None, k=None, eixo=None, graus=None):
    if i is None:
        cb, g = QComboBox(), _dspin(90.0, -360, 360)
        cb.addItems(["Y", "X", "Z"])
        r = _trecho(j, "Girar trecho", [("Eixo:", cb), ("Ângulo (°):", g)])
        if r is None:
            return False
        (i, k), eixo, graus = r, cb.currentText(), g.value()
    ED.girar(j.mod, i, k, eixo, graus)
    _pronto(j, f"Elementos {i + 1}–{k + 1} girados {graus:g}° em torno de {eixo}.")
    return True


def suporte_pronto(j, no=None, chave=None):
    """põe um suporte da biblioteca num nó (desenho 3D + restrições com a tag do suporte)"""
    from piperan import suportes as SP
    if no is None:
        cb = QComboBox()
        for k, (nome, _, desc) in SP.BIBLIOTECA.items():
            cb.addItem(f"{nome} — {desc}", k)
        w = _spin(j.mod.elementos[j.entrada.i].para)
        if not _Caixa(j, "Suporte pronto", [("Nó:", w), ("Suporte:", cb)]).exec():
            return False
        no, chave = w.value(), cb.currentData()
    if no not in {n for e in j.mod.elementos for n in (e.de, e.para)}:
        return _erro(j, f"o nó {no} não existe")
    s = SP.criar(j.mod, no, chave)
    tipos = " + ".join(r.tipo for r in j.mod.restricoes if r.tag == s["tag"])
    _pronto(j, f"Suporte {s['tag']} ({SP.BIBLIOTECA[chave][0]}) no nó {no}: {tipos}.")
    return True


def duplicar(j, i=None, k=None):
    if i is None:
        r = _trecho(j, "Duplicar trecho")
        if r is None:
            return False
        i, k = r
    n = ED.duplicar(j.mod, i, k)
    _pronto(j, f"Elementos {i + 1}–{k + 1} duplicados no fim do modelo.", n)
    return True


def excluir(j, i=None, k=None):
    if i is None:
        r = _trecho(j, "Excluir trecho")
        if r is None:
            return False
        i, k = r
    try:
        ED.excluir_trecho(j.mod, i, k)
    except ValueError as ex:
        return _erro(j, ex)
    _pronto(j, f"Elementos {i + 1}–{k + 1} excluídos.", min(i, len(j.mod.elementos) - 1))
    return True


def renumerar(j, i=None, k=None, soma=None):
    if i is None:
        s = _spin(1000, -999999, 999999)
        r = _trecho(j, "Renumerar nós do trecho", [("Somar aos nós:", s)])
        if r is None:
            return False
        (i, k), soma = r, s.value()
    try:
        ED.renumerar(j.mod, i, k, soma)
    except ValueError as ex:
        return _erro(j, ex)
    _pronto(j, f"Nós dos elementos {i + 1}–{k + 1} renumerados ({soma:+d}).")
    return True


def _dois_nos(j, titulo, a=None, b=None):
    if a is None:
        e = j.mod.elementos[j.entrada.i]
        wa, wb = _spin(e.de), _spin(e.para)
        if not _Caixa(j, titulo, [("Nó A:", wa), ("Nó B:", wb)]).exec():
            return None
        a, b = wa.value(), wb.value()
    return a, b


def distancia(j, a=None, b=None):
    r = _dois_nos(j, "Distância entre nós", a, b)
    if r is None:
        return None
    try:
        L, d = ED.distancia(j.mod, *r)
    except ValueError as ex:
        return _erro(j, ex)
    msg = f"Distância {r[0]} → {r[1]}: {L:.1f} mm (DX {d[0]:.1f}, DY {d[1]:.1f}, DZ {d[2]:.1f})"
    j.log(msg)
    j.statusBar().showMessage(msg)
    return L


def fechar_laco(j, a=None, b=None):
    r = _dois_nos(j, "Fechar laço (elemento novo entre dois nós)", a, b)
    if r is None:
        return False
    try:
        n = ED.fechar_laco(j.mod, *r)
    except (ValueError, StopIteration) as ex:
        return _erro(j, ex or "nó sem elemento")
    _pronto(j, f"Elemento {r[0]} → {r[1]} criado (fecha o laço).", n)
    return True


def coordenadas(j, xyz=None):
    """coordenadas globais do 1º nó do modelo (o resto segue pelos deltas)"""
    e0 = j.mod.elementos[0]
    atual = np.asarray(j.mod.coords.get(e0.de, np.zeros(3)), float)
    if xyz is None:
        ws = [_dspin(float(v)) for v in atual]
        if not _Caixa(j, f"Coordenadas globais do nó {e0.de} (mm)", list(zip(("X:", "Y:", "Z:"), ws))).exec():
            return False
        xyz = [w.value() for w in ws]
    j.mod.coords[e0.de] = np.array(xyz, float)
    _pronto(j, f"Nó {e0.de} em X {xyz[0]:.1f}, Y {xyz[1]:.1f}, Z {xyz[2]:.1f} mm.")
    return True


def incremento(j, passo=None):
    if passo is None:
        passo, ok = QInputDialog.getInt(j, "Incremento de nós", "Passo dos nós novos (Continuar):",
                                        j.mod.incremento, 1, 1000)
        if not ok:
            return False
    j.mod.incremento = passo
    _pronto(j, f"Incremento de nós = {passo}.")
    return True


def notas(j, texto=None):
    if texto is None:
        texto, ok = QInputDialog.getMultiLineText(j, "Notas do projeto", "Título, cliente, premissas…", j.mod.notas)
        if not ok:
            return False
    j.mod.notas = texto
    _pronto(j, "Notas do projeto gravadas.")
    return True


def temperatura_pressao(j, qual, n=None, valor=None, todos=None):
    """aplica T_n (°C) ou P_n (kPa) a todos os elementos ou aos da linha atual"""
    if n is None:
        wn = _spin(1, 1, 9)
        wv = _dspin(0.0, -273, 1e6, 1)
        cb = QComboBox()
        cb.addItems(["Todos os elementos", "Só a linha atual"])
        nome = "Temperatura (°C)" if qual == "T" else "Pressão (kPa)"
        if not _Caixa(j, f"{nome} em vários elementos", [("Nº (1–9):", wn), (nome + ":", wv), ("Onde:", cb)]).exec():
            return False
        n, valor, todos = wn.value(), wv.value(), cb.currentIndex() == 0
    linha = j.mod.elementos[j.entrada.i].linha
    idx = [k for k, e in enumerate(j.mod.elementos) if todos or e.linha == linha]
    v = valor if qual == "T" else valor * 1e-3
    ED.aplicar_tp(j.mod, idx, **({"T": {n - 1: v}} if qual == "T" else {"P": {n - 1: v}}))
    _pronto(j, f"{qual}{n} = {valor:g} {'°C' if qual == 'T' else 'kPa'} em {len(idx)} elemento(s).")
    return True


def auxiliar(j, chave):
    """atalho: liga o auxiliar no elemento atual e mostra a aba dele"""
    ck = j.entrada.ck[chave]
    if not ck.isChecked():
        ck.setChecked(True)
    j.entrada.abas_aux.setCurrentWidget(j.entrada._rolos[chave])
