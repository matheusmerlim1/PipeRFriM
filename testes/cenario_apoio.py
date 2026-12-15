"""Apoio do cenário de usuário (test_cenario_usuario.py): respostas dos diálogos em fila, clicar num botão pelo nome
da barra, esperar a análise/redesenho e digitar num campo como o usuário."""
import time

from PySide6 import QtWidgets as W
from PySide6.QtPrintSupport import QPrintDialog, QPrinter

RESP = []                                            # respostas dos diálogos, na ordem em que aparecem
ERROS = []


def _responder(dlg=None):
    r = RESP.pop(0) if RESP else True
    if callable(r):
        r = r(dlg)
    return r


def _exec(self):
    if isinstance(self, QPrintDialog):
        self.printer().setOutputFormat(QPrinter.PdfFormat)
        self.printer().setOutputFileName(str(_responder()))
        return 1
    return 1 if _responder(self) else 0


def caixa(*valores):
    """preenche os campos do diálogo (spin/combobox) na ordem e aceita"""
    def f(d):
        ws = [w for w in d.findChildren(W.QWidget) if isinstance(w, (W.QSpinBox, W.QDoubleSpinBox, W.QComboBox))]
        for w, v in zip(ws, valores):
            w.setCurrentText(v) if isinstance(w, W.QComboBox) else w.setValue(v)
        return True
    return f


def acao(j, barra, texto):
    """clica no botão `texto` da barra (ou menu) `barra`"""
    fontes = [b for b in j.findChildren(W.QToolBar) if b.objectName() == barra]
    fontes += [m for m in j.findChildren(W.QMenu) if m.title().replace("&", "") == barra]
    fontes += [b.menu() for tb in fontes[:1] for b in tb.findChildren(W.QToolButton) if b.menu()]   # botões ▾
    for f in fontes:
        for a in f.actions():
            if a.text().replace("&", "").rstrip("…").strip() == texto:
                assert a.isEnabled(), f"{barra} › {texto} desabilitado"
                a.trigger()
                W.QApplication.processEvents()
                esperar(j)
                return a
    raise AssertionError(f"botão {barra} › {texto} não existe")


def esperar(j, seg=300):
    fim = time.time() + seg
    while (j._trab is not None or j._t_desenho.isActive()) and time.time() < fim:   # análise e redesenho do 3D
        W.QApplication.processEvents(); time.sleep(0.02)
    W.QApplication.processEvents()


def digitar(w, txt):
    w.setText(str(txt)); w.editingFinished.emit()


def n_el(j):
    return len(j.mod.elementos)


def nos(j):
    return [(e.de, e.para) for e in j.mod.elementos]


def desfazer(j, n_esperado):
    acao(j, "Navegação", "Desfazer")
    assert n_el(j) == n_esperado, f"Desfazer: {n_el(j)} elementos (esperado {n_esperado})"
