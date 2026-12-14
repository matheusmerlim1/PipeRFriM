"""Ícones próprios, desenhados com QPainter (traço simples no estilo das barras de ferramentas de programas de
engenharia; nenhum é cópia de ícone de outro programa). icone(nome) → QIcon 24×24."""
from __future__ import annotations

from functools import lru_cache

from PySide6.QtCore import QPointF, QRectF, Qt
from interface.icones2 import NOMES2, desenhar2
from PySide6.QtGui import QBrush, QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap, QPolygonF

AZUL, VERM, VERDE, CINZA, LARANJA = "#1f5fa8", "#c0392b", "#2e9e44", "#555555", "#d9822b"


def _seta(p, x0, x1, y=12, cor=AZUL, cabeca=6):
    """seta horizontal de x0 a x1 (cabeça em x1)"""
    p.setPen(QPen(QColor(cor), 2.6, c=Qt.RoundCap))
    p.drawLine(QPointF(x0, y), QPointF(x1, y))
    s = 1 if x1 > x0 else -1
    p.setBrush(QColor(cor))
    p.setPen(Qt.NoPen)
    p.drawPolygon(QPolygonF([QPointF(x1 + s * 2, y), QPointF(x1 - s * cabeca, y - cabeca),
                             QPointF(x1 - s * cabeca, y + cabeca)]))


def _barra(p, x, cor=AZUL):
    p.setPen(QPen(QColor(cor), 2.6))
    p.drawLine(QPointF(x, 5), QPointF(x, 19))


def _seta_v(p, x, y0, y1, cor, cabeca=4.5):
    """seta vertical de y0 a y1 (cabeça em y1)"""
    p.setPen(QPen(QColor(cor), 2.4)); p.drawLine(QPointF(x, y0), QPointF(x, y1))
    s = 1 if y1 > y0 else -1
    p.setPen(Qt.NoPen); p.setBrush(QColor(cor))
    p.drawPolygon(QPolygonF([QPointF(x, y1 + s * 1.5), QPointF(x - cabeca, y1 - s * cabeca),
                             QPointF(x + cabeca, y1 - s * cabeca)]))


def _tubo(p, x0, y0, x1, y1, cor="#7d9cbf"):
    p.setPen(QPen(QColor(cor), 5, c=Qt.RoundCap))
    p.drawLine(QPointF(x0, y0), QPointF(x1, y1))


def _cubo(p, face):
    """cubo isométrico com uma face pintada (vistas)"""
    topo = QPolygonF([QPointF(12, 3), QPointF(21, 7.5), QPointF(12, 12), QPointF(3, 7.5)])
    esq = QPolygonF([QPointF(3, 7.5), QPointF(12, 12), QPointF(12, 21), QPointF(3, 16.5)])
    dir_ = QPolygonF([QPointF(12, 12), QPointF(21, 7.5), QPointF(21, 16.5), QPointF(12, 21)])
    for f, poli in (("topo", topo), ("frente", esq), ("lateral", dir_)):
        p.setBrush(QColor("#5b8fd6" if face in (f, "iso") else "#e8e8e8"))
        p.setPen(QPen(QColor(CINZA), 1.2))
        p.drawPolygon(poli)


def _desenhar(p, nome):
    if nome == "primeiro":
        _barra(p, 4); _seta(p, 20, 8)
    elif nome == "anterior":
        _seta(p, 20, 6)
    elif nome == "proximo":
        _seta(p, 4, 18)
    elif nome == "ultimo":
        _seta(p, 4, 16); _barra(p, 20)
    elif nome in ("linha_ant", "linha_prox"):
        p.setPen(QPen(QColor(CINZA), 1.6))
        for y in (5, 19):
            p.drawLine(QPointF(3, y), QPointF(21, y))
        _seta(p, 20, 6, cor=VERDE) if nome == "linha_ant" else _seta(p, 4, 18, cor=VERDE)
    elif nome == "continuar":
        _tubo(p, 3, 16, 13, 16); _seta(p, 13, 20, y=16, cor=VERDE, cabeca=4)
        p.setPen(QPen(QColor(VERDE), 2.4))
        p.drawLine(QPointF(17, 2), QPointF(17, 10)); p.drawLine(QPointF(13, 6), QPointF(21, 6))
    elif nome == "inserir":
        _tubo(p, 3, 16, 21, 16)
        p.setPen(QPen(QColor(VERDE), 2.4))
        p.drawLine(QPointF(12, 2), QPointF(12, 11)); p.drawLine(QPointF(7.5, 6.5), QPointF(16.5, 6.5))
    elif nome == "dividir":
        _tubo(p, 3, 12, 10, 12); _tubo(p, 14, 12, 21, 12)
        p.setPen(QPen(QColor(VERM), 2)); p.drawLine(QPointF(12, 3), QPointF(12, 21))
    elif nome == "excluir":
        p.setPen(QPen(QColor(VERM), 3, c=Qt.RoundCap))
        p.drawLine(QPointF(5, 5), QPointF(19, 19)); p.drawLine(QPointF(19, 5), QPointF(5, 19))
    elif nome in ("localizar", "zoom"):
        p.setPen(QPen(QColor(CINZA), 2.4)); p.setBrush(QColor("#dcebfb"))
        p.drawEllipse(QRectF(3, 3, 12, 12))
        p.setPen(QPen(QColor(CINZA), 3.5, c=Qt.RoundCap)); p.drawLine(QPointF(14, 14), QPointF(20, 20))
        if nome == "localizar":
            p.setPen(QPen(QColor(AZUL), 1.2)); p.drawText(QRectF(3, 3, 12, 12), Qt.AlignCenter, "#")
    elif nome == "lista":
        p.setPen(QPen(QColor(CINZA), 1.2)); p.setBrush(QColor("white")); p.drawRect(QRectF(3, 3, 18, 18))
        p.setPen(QPen(QColor(AZUL), 1.6))
        for y in (7.5, 11.5, 15.5):
            p.drawLine(QPointF(6, y), QPointF(18, y))
    elif nome == "casos":
        for k, c in enumerate(("#9db8db", "#6d97cf", AZUL)):
            p.setPen(QPen(QColor(CINZA), 1)); p.setBrush(QColor(c)); p.drawRect(QRectF(3 + 2 * k, 3 + 4 * k, 13, 9))
    elif nome == "rodar":
        path = QPainterPath(QPointF(13, 2)); path.lineTo(5, 13); path.lineTo(11, 13); path.lineTo(9, 22)
        path.lineTo(19, 9); path.lineTo(13, 9); path.closeSubpath()
        p.setPen(QPen(QColor("#8a5a00"), 1)); p.setBrush(QColor("#f5b700")); p.drawPath(path)
    elif nome in ("iso", "frente", "topo", "lateral"):
        _cubo(p, nome)
    elif nome == "enquadrar":
        p.setPen(QPen(QColor(CINZA), 2))
        for x, y, dx, dy in ((3, 3, 1, 1), (21, 3, -1, 1), (3, 21, 1, -1), (21, 21, -1, -1)):
            p.drawLine(QPointF(x, y), QPointF(x + 6 * dx, y)); p.drawLine(QPointF(x, y), QPointF(x, y + 6 * dy))
        _tubo(p, 8, 15, 16, 9)
    elif nome == "nos":
        _tubo(p, 3, 17, 21, 7)
        p.setPen(QPen(QColor(VERM), 1)); p.setBrush(QColor(VERM))
        for x, y in ((6, 15.7), (18, 8.7)):
            p.drawEllipse(QPointF(x, y), 2.6, 2.6)
    elif nome == "apoios":
        _tubo(p, 3, 8, 21, 8)
        p.setPen(Qt.NoPen); p.setBrush(QColor(VERDE))
        p.drawPolygon(QPolygonF([QPointF(12, 11), QPointF(7, 19), QPointF(17, 19)]))
        p.setPen(QPen(QColor(CINZA), 2)); p.drawLine(QPointF(5, 21), QPointF(19, 21))
    elif nome == "deformada":
        p.setPen(QPen(QColor("#9a9a9a"), 3, Qt.DashLine)); p.drawLine(QPointF(3, 18), QPointF(21, 18))
        path = QPainterPath(QPointF(3, 18)); path.cubicTo(9, 4, 15, 4, 21, 18)
        p.setPen(QPen(QColor(AZUL), 3)); p.setBrush(Qt.NoBrush); p.drawPath(path)
    elif nome == "tensoes":
        for k, c in enumerate(("#2c7bb6", "#abd9e9", "#fdae61", "#d7191c")):
            p.setPen(Qt.NoPen); p.setBrush(QColor(c)); p.drawRect(QRectF(3 + 4.5 * k, 8, 4.5, 8))
    elif nome == "engrenagem":
        p.setPen(Qt.NoPen); p.setBrush(QColor(CINZA))
        path = QPainterPath()
        import math
        for k in range(16):
            a = k * math.pi / 8
            r = 10.5 if k % 2 == 0 else 7.5
            for da in (-0.17, 0.17):
                pt = QPointF(12 + r * math.cos(a + da), 12 + r * math.sin(a + da))
                path.lineTo(pt) if path.elementCount() else path.moveTo(pt)
        path.closeSubpath()
        path.addEllipse(QPointF(12, 12), 3.4, 3.4)
        p.drawPath(path)
    elif nome == "novo":
        path = QPainterPath(QPointF(5, 2)); path.lineTo(14, 2); path.lineTo(19, 7); path.lineTo(19, 22)
        path.lineTo(5, 22); path.closeSubpath()
        p.setPen(QPen(QColor(CINZA), 1.3)); p.setBrush(QColor("white")); p.drawPath(path)
        p.drawLine(QPointF(14, 2), QPointF(14, 7)); p.drawLine(QPointF(14, 7), QPointF(19, 7))
    elif nome == "abrir":
        p.setPen(QPen(QColor("#8a6d1f"), 1.2)); p.setBrush(QColor("#f2c94c"))
        p.drawPolygon(QPolygonF([QPointF(2, 6), QPointF(9, 6), QPointF(11, 8), QPointF(20, 8), QPointF(20, 20),
                                 QPointF(2, 20)]))
        p.setBrush(QColor("#f7dc8a"))
        p.drawPolygon(QPolygonF([QPointF(2, 20), QPointF(6, 11), QPointF(23, 11), QPointF(20, 20)]))
    elif nome == "salvar":
        p.setPen(QPen(QColor("#1b3d6b"), 1.2)); p.setBrush(QColor(AZUL)); p.drawRect(QRectF(3, 3, 18, 18))
        p.setBrush(QColor("white")); p.drawRect(QRectF(7, 3, 10, 7))
        p.setBrush(QColor("#d6e2f2")); p.drawRect(QRectF(6, 13, 12, 8))
    elif nome == "verificar":
        p.setPen(QPen(QColor(CINZA), 1.2)); p.setBrush(QColor("white")); p.drawRect(QRectF(4, 2, 14, 19))
        p.setPen(QPen(QColor(VERM), 2.8, c=Qt.RoundCap))
        p.drawLine(QPointF(8, 13), QPointF(12, 18)); p.drawLine(QPointF(12, 18), QPointF(21, 6))
    elif nome in ("zoom_mais", "zoom_menos"):
        p.setPen(QPen(QColor(CINZA), 2.2)); p.setBrush(QColor("#eef5fd")); p.drawEllipse(QRectF(3, 3, 13, 13))
        p.setPen(QPen(QColor(CINZA), 3.5, c=Qt.RoundCap)); p.drawLine(QPointF(14.5, 14.5), QPointF(20, 20))
        p.setPen(QPen(QColor(AZUL), 2)); p.drawLine(QPointF(6.5, 9.5), QPointF(12.5, 9.5))
        if nome == "zoom_mais":
            p.drawLine(QPointF(9.5, 6.5), QPointF(9.5, 12.5))
    elif nome in ("orbitar", "desfazer", "refazer", "atualizar", "girar"):
        cor = {"orbitar": AZUL, "atualizar": VERDE, "girar": VERM}.get(nome, CINZA)
        p.setPen(QPen(QColor(cor), 2.6, c=Qt.RoundCap)); p.setBrush(Qt.NoBrush)
        ini, ext = {"desfazer": (30, 220), "refazer": (-70, 220)}.get(nome, (40, 280))
        p.drawArc(QRectF(4, 4, 16, 16), ini * 16, ext * 16)
        import math
        a = math.radians(ini + ext)
        x, y = 12 + 8 * math.cos(a), 12 - 8 * math.sin(a)
        p.setPen(Qt.NoPen); p.setBrush(QColor(cor))
        tx, ty = -math.sin(a), -math.cos(a)                       # tangente no fim do arco
        p.drawPolygon(QPolygonF([QPointF(x + 5 * tx, y + 5 * ty), QPointF(x - 3.5 * ty, y + 3.5 * tx),
                                 QPointF(x + 3.5 * ty, y - 3.5 * tx)]))
    elif nome == "mover":
        for d in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            p.setPen(QPen(QColor(AZUL), 2)); p.drawLine(QPointF(12, 12), QPointF(12 + 8 * d[0], 12 + 8 * d[1]))
            p.setPen(Qt.NoPen); p.setBrush(QColor(AZUL))
            x, y = 12 + 10 * d[0], 12 + 10 * d[1]
            p.drawPolygon(QPolygonF([QPointF(x, y), QPointF(x - 4 * d[0] - 3 * d[1], y - 4 * d[1] - 3 * d[0]),
                                     QPointF(x - 4 * d[0] + 3 * d[1], y - 4 * d[1] + 3 * d[0])]))
    elif nome in ("solido", "translucido", "aramado"):
        corpo = {"solido": QColor("#7d9cbf"), "translucido": QColor(125, 156, 191, 70), "aramado": QColor(0, 0, 0, 0)}
        p.setPen(QPen(QColor(CINZA), 1.3)); p.setBrush(corpo[nome])
        p.drawRect(QRectF(6, 6, 12, 14)); p.drawEllipse(QRectF(6, 17, 12, 5))
        p.setBrush(QColor("#c9d8ea") if nome == "solido" else corpo[nome]); p.drawEllipse(QRectF(6, 3.5, 12, 5))
        if nome == "aramado":
            for x in (9, 12, 15):
                p.drawLine(QPointF(x, 6), QPointF(x, 19.5))
    elif nome == "linha_centro":
        p.setPen(QPen(QColor(VERM), 2.4))
        for x in (9, 15):
            p.drawLine(QPointF(x, 3), QPointF(x, 21))
    elif nome in ("tras", "baixo", "esquerda", "direita"):
        _cubo(p, {"direita": "lateral"}.get(nome, "nenhuma"))
        if nome != "direita":
            p.setPen(QPen(QColor("#5b8fd6"), 1.6, Qt.DashLine)); p.setBrush(QColor(91, 143, 214, 90))
            pts = {"tras": [(12, 3), (21, 7.5), (21, 16.5), (12, 12)], "baixo": [(3, 16.5), (12, 12), (21, 16.5), (12, 21)],
                   "esquerda": [(3, 7.5), (12, 3), (12, 12), (3, 16.5)]}[nome]
            p.drawPolygon(QPolygonF([QPointF(*q) for q in pts]))
    elif nome == "notas":
        p.setPen(QPen(QColor(CINZA), 1.2)); p.setBrush(QColor("white")); p.drawRect(QRectF(4, 2, 16, 20))
        p.setPen(QPen(QColor(VERM), 1.6))
        for y in (7, 11, 15):
            p.drawLine(QPointF(7, y), QPointF(17, y))
        p.setPen(QPen(QColor(VERM), 2)); p.drawText(QRectF(4, 14, 16, 8), Qt.AlignCenter, "a")
    elif nome == "duplicar":
        for k, c in ((0, "#d6e2f2"), (1, "white")):
            p.setPen(QPen(QColor(CINZA), 1.2)); p.setBrush(QColor(c)); p.drawRect(QRectF(3 + 6 * k, 3 + 6 * k, 11, 13))
    elif nome == "distancia":
        p.setPen(QPen(QColor(CINZA), 2)); p.drawLine(QPointF(3, 5), QPointF(3, 19)); p.drawLine(QPointF(21, 5), QPointF(21, 19))
        _seta(p, 12, 4.5, cor=AZUL, cabeca=3.5); _seta(p, 12, 19.5, cor=AZUL, cabeca=3.5)
    elif nome == "coordenadas":
        p.setPen(QPen(QColor(AZUL), 1.6)); p.setBrush(QColor("#dcebfb")); p.drawEllipse(QRectF(3, 3, 18, 18))
        p.setBrush(Qt.NoBrush); p.drawEllipse(QRectF(8, 3, 8, 18)); p.drawLine(QPointF(3, 12), QPointF(21, 12))
        p.drawLine(QPointF(5, 7.5), QPointF(19, 7.5)); p.drawLine(QPointF(5, 16.5), QPointF(19, 16.5))
    elif nome in ("renumerar", "incremento"):
        _tubo(p, 3, 15, 21, 15)
        p.setPen(QPen(QColor(VERM), 1)); p.setBrush(QColor("white"))
        for x in (5, 19):
            p.drawEllipse(QPointF(x, 15), 2.6, 2.6)
        p.setPen(QPen(QColor(VERM), 1.4)); f = p.font(); f.setPixelSize(8); f.setBold(True); p.setFont(f)
        p.drawText(QRectF(2, 1, 20, 9), Qt.AlignCenter, "10" if nome == "incremento" else "1→2")
    elif nome == "fechar_laco":
        p.setPen(QPen(QColor("#7d9cbf"), 3.5)); p.drawLine(QPointF(4, 18), QPointF(4, 6)); p.drawLine(QPointF(4, 6), QPointF(20, 6))
        p.setPen(QPen(QColor(VERM), 2.4, Qt.DashLine)); p.drawLine(QPointF(4, 18), QPointF(20, 18))
        p.drawLine(QPointF(20, 18), QPointF(20, 6))
    elif nome in ("curva", "te", "rigido", "junta", "redutor"):
        p.setPen(QPen(QColor(VERM), 1.2)); p.setBrush(QColor("#fde7e7")); p.drawRect(QRectF(2, 2, 20, 20))
        p.setPen(QPen(QColor(VERM), 3.2, c=Qt.FlatCap)); p.setBrush(Qt.NoBrush)
        if nome == "curva":
            path = QPainterPath(QPointF(6, 4)); path.lineTo(6, 11); path.arcTo(QRectF(6, 4, 14, 14), 180, 90)
            path.lineTo(20, 18); p.drawPath(path)
        elif nome == "te":
            p.drawLine(QPointF(4, 7), QPointF(20, 7)); p.drawLine(QPointF(12, 7), QPointF(12, 20))
        elif nome == "rigido":
            p.setBrush(QColor(VERM)); p.drawRect(QRectF(8, 6, 8, 12)); p.drawLine(QPointF(3, 12), QPointF(21, 12))
        elif nome == "junta":
            p.setPen(QPen(QColor(VERM), 1.8))
            for x in (7, 10, 13, 16):
                p.drawLine(QPointF(x, 5), QPointF(x + 1.5, 19))
        else:
            p.setBrush(QColor(VERM)); p.drawPolygon(QPolygonF([QPointF(4, 6), QPointF(20, 9), QPointF(20, 15), QPointF(4, 18)]))
    elif nome == "temperatura":
        p.setPen(QPen(QColor(CINZA), 1.2)); p.setBrush(QColor("white")); p.drawRoundedRect(QRectF(10, 2, 5, 15), 2.5, 2.5)
        p.setBrush(QColor(VERM)); p.drawEllipse(QRectF(8, 15, 9, 8)); p.setPen(QPen(QColor(VERM), 2.4))
        p.drawLine(QPointF(12.5, 8), QPointF(12.5, 16))
    elif nome == "pressao":
        p.setPen(QPen(QColor(CINZA), 1.6)); p.setBrush(QColor("white")); p.drawEllipse(QRectF(3, 3, 18, 18))
        p.setPen(QPen(QColor(VERM), 2, c=Qt.RoundCap)); p.drawLine(QPointF(12, 12), QPointF(17, 7))
    elif nome == "restricoes":
        _tubo(p, 3, 8, 21, 8)
        _seta_v(p, 12, 21, 11, VERDE)
    elif nome == "molas":
        _tubo(p, 3, 20, 21, 20)
        p.setPen(QPen(QColor(LARANJA), 1.6)); p.setBrush(Qt.NoBrush)
        path = QPainterPath(QPointF(12, 2))
        for k, y in enumerate(range(4, 17, 2)):
            path.lineTo(8 if k % 2 else 16, y)
        path.lineTo(12, 17); p.drawPath(path)
    elif nome == "desloc":
        _tubo(p, 3, 16, 21, 16)
        p.setPen(QPen(QColor(VERM), 1.6, Qt.DashLine)); p.drawLine(QPointF(3, 8), QPointF(21, 8))
        _seta_v(p, 12, 15, 6, VERM)
    elif nome == "forcas":
        _tubo(p, 3, 18, 21, 18)
        _seta_v(p, 12, 3, 15, VERM)
    elif nome == "uniformes":
        _tubo(p, 3, 19, 21, 19)
        for x in (6, 12, 18):
            _seta_v(p, x, 4, 16, VERM, 3)
    elif nome == "comprimentos":
        _tubo(p, 3, 17, 21, 17)
        p.setPen(QPen(QColor(AZUL), 1.4)); p.drawLine(QPointF(3, 6), QPointF(21, 6))
        p.drawLine(QPointF(3, 3), QPointF(3, 10)); p.drawLine(QPointF(21, 3), QPointF(21, 10))
    elif nome == "tes":
        p.setPen(QPen(QColor("#7d9cbf"), 4)); p.drawLine(QPointF(3, 9), QPointF(21, 9)); p.drawLine(QPointF(12, 9), QPointF(12, 21))
        p.setPen(Qt.NoPen); p.setBrush(QColor("#8e44ad")); p.drawEllipse(QPointF(12, 9), 3.5, 3.5)
    elif nome == "modelo":
        _tubo(p, 4, 18, 4, 9); _tubo(p, 4, 9, 13, 5); _tubo(p, 13, 5, 20, 9)
    elif not desenhar2(p, nome):
        raise KeyError(nome)


@lru_cache(maxsize=None)
def icone(nome: str) -> QIcon:
    pm = QPixmap(48, 48)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.scale(2, 2)
    p.setBrush(QBrush(Qt.NoBrush))
    _desenhar(p, nome)
    p.end()
    return QIcon(pm)


NOMES = ["primeiro", "anterior", "proximo", "ultimo", "linha_ant", "linha_prox", "continuar", "inserir", "dividir",
         "excluir", "localizar", "zoom", "lista", "casos", "rodar", "iso", "frente", "topo", "lateral", "enquadrar",
         "nos", "apoios", "deformada", "tensoes", "engrenagem", "novo", "abrir", "salvar", "modelo", "verificar",
         "zoom_mais", "zoom_menos", "orbitar", "desfazer", "refazer", "atualizar", "girar", "mover", "solido",
         "translucido", "aramado", "linha_centro", "tras", "baixo", "esquerda", "direita", "notas", "duplicar",
         "distancia", "coordenadas", "renumerar", "incremento", "fechar_laco", "curva", "te", "rigido", "junta",
         "redutor", "temperatura", "pressao", "restricoes", "molas", "desloc", "forcas", "uniformes", "comprimentos",
         "tes"] + NOMES2
