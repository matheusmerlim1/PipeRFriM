"""Ícones da barra de cima no arranjo do CAESAR II (recortar/copiar/colar, imprimir, inserir elemento, salvar e
verificar, desenho, resultados, rodar em lote, válvula/flange, dinâmica, molas). Desenhos próprios (QPainter), no
mesmo traço de icones.py, que os chama pelo nome."""
from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainterPath, QPen, QPolygonF

AZUL, VERM, VERDE, CINZA, LARANJA = "#1f5fa8", "#c0392b", "#2e9e44", "#555555", "#d9822b"
TUBO = "#7d9cbf"

NOMES2 = ["recortar", "copiar", "colar", "imprimir", "inserir_antes", "inserir_depois", "salvar_verificar",
          "plot", "grafico", "lote", "valvula", "flange", "dinamica", "molas_projeto", "ambiente", "melhorias",
          "suportes", "suporte_pronto"]


def _folha(p, x, y, w=11, h=14, cor="white"):
    p.setPen(QPen(QColor(CINZA), 1.2)); p.setBrush(QColor(cor)); p.drawRect(QRectF(x, y, w, h))
    p.setPen(QPen(QColor("#9aa7b5"), 1))
    for k in range(3):
        p.drawLine(QPointF(x + 2.5, y + 4 + 3 * k), QPointF(x + w - 2.5, y + 4 + 3 * k))


def _tubo_colchete(p, lado):
    """trecho de tubo com colchete numa ponta = onde entra o elemento novo"""
    p.setPen(QPen(QColor(TUBO), 5, c=Qt.FlatCap)); p.drawLine(QPointF(4, 12), QPointF(20, 12))
    p.setPen(QPen(QColor(CINZA), 1.6)); p.setBrush(Qt.NoBrush)
    x = 3 if lado == "antes" else 21
    s = 1 if lado == "antes" else -1
    p.drawPolyline(QPolygonF([QPointF(x + 3 * s, 5), QPointF(x, 5), QPointF(x, 19), QPointF(x + 3 * s, 19)]))
    p.setPen(QPen(QColor(VERDE), 2.2))
    cx = 8 if lado == "antes" else 16
    p.drawLine(QPointF(cx, 1.5), QPointF(cx, 7.5)); p.drawLine(QPointF(cx - 3, 4.5), QPointF(cx + 3, 4.5))


def desenhar2(p, nome) -> bool:
    if nome == "recortar":
        p.setPen(QPen(QColor(CINZA), 1.8)); p.setBrush(Qt.NoBrush)
        p.drawEllipse(QPointF(7, 18), 3.2, 3.2); p.drawEllipse(QPointF(17, 18), 3.2, 3.2)
        p.setPen(QPen(QColor("#333333"), 1.8))
        p.drawLine(QPointF(9, 15.5), QPointF(16, 3)); p.drawLine(QPointF(15, 15.5), QPointF(8, 3))
    elif nome == "copiar":
        _folha(p, 3, 3); _folha(p, 10, 8)
    elif nome == "colar":
        p.setPen(QPen(QColor("#7a5a2e"), 1.2)); p.setBrush(QColor("#c9a46b")); p.drawRect(QRectF(3, 4, 13, 17))
        p.setBrush(QColor("#888888")); p.drawRect(QRectF(6.5, 2, 6, 4))
        _folha(p, 10, 9, 11, 13)
    elif nome == "imprimir":
        p.setPen(QPen(QColor(CINZA), 1.2)); p.setBrush(QColor("white")); p.drawRect(QRectF(7, 2, 10, 8))
        p.setBrush(QColor("#b8bec6")); p.drawRoundedRect(QRectF(2, 9, 20, 9), 2, 2)
        p.setBrush(QColor("white")); p.drawRect(QRectF(6, 15, 12, 7))
        p.setPen(Qt.NoPen); p.setBrush(QColor(VERDE)); p.drawEllipse(QPointF(18.5, 12), 1.3, 1.3)
    elif nome in ("inserir_antes", "inserir_depois"):
        _tubo_colchete(p, nome.split("_")[1])
    elif nome == "salvar_verificar":
        p.setPen(QPen(QColor("#1b3d6b"), 1.2)); p.setBrush(QColor(AZUL)); p.drawRect(QRectF(2, 5, 15, 16))
        p.setBrush(QColor("white")); p.drawRect(QRectF(5, 5, 9, 6))
        p.setPen(QPen(QColor(VERDE), 3, c=Qt.RoundCap))
        p.drawLine(QPointF(11, 12), QPointF(15, 17)); p.drawLine(QPointF(15, 17), QPointF(22, 3))
    elif nome == "plot":
        p.setPen(QPen(QColor(CINZA), 1.1)); p.setBrush(QColor("white")); p.drawRect(QRectF(3, 2, 18, 20))
        p.setPen(Qt.NoPen); p.setBrush(QColor(LARANJA)); p.drawRect(QRectF(3, 9, 18, 9))
        p.setPen(QColor("white")); f = QFont("Arial"); f.setPixelSize(8); f.setBold(True); p.setFont(f)
        p.drawText(QRectF(3, 9, 18, 9), Qt.AlignCenter, "Plt")
    elif nome == "grafico":
        p.setPen(QPen(QColor(CINZA), 1.1)); p.setBrush(QColor("#eef3fa")); p.drawRect(QRectF(2, 2, 20, 20))
        path = QPainterPath(QPointF(3, 21))
        for x, y in ((6, 18), (9, 12), (11, 5), (13, 11), (16, 16), (21, 20), (21, 21)):
            path.lineTo(x, y)
        p.setPen(Qt.NoPen); p.setBrush(QColor("#1b3d6b")); p.drawPath(path)
    elif nome == "lote":                          # rodar em lote: figura correndo para a saída
        p.setPen(QPen(QColor(VERDE), 1.4)); p.setBrush(QColor("#dff2e3")); p.drawRect(QRectF(15, 3, 7, 18))
        p.setPen(QPen(QColor("#222222"), 2.2, c=Qt.RoundCap)); p.setBrush(QColor("#222222"))
        p.drawEllipse(QPointF(9, 4.5), 2, 2)
        p.drawLine(QPointF(9, 7), QPointF(8, 13))
        p.drawLine(QPointF(8, 13), QPointF(12, 17)); p.drawLine(QPointF(12, 17), QPointF(11, 21))
        p.drawLine(QPointF(8, 13), QPointF(5, 17)); p.drawLine(QPointF(5, 17), QPointF(2, 18))
        p.drawLine(QPointF(9, 9), QPointF(13, 11)); p.drawLine(QPointF(9, 9), QPointF(5, 11))
    elif nome == "melhorias":                     # lâmpada (ideia) com seta para cima (resultado melhor)
        p.setPen(QPen(QColor("#a07800"), 1.2)); p.setBrush(QColor("#ffd84d"))
        p.drawEllipse(QPointF(10, 9), 6.5, 6.5)
        p.setBrush(QColor("#9aa0a6")); p.drawRect(QRectF(7, 15, 6, 5))
        p.setPen(QPen(QColor("#666666"), 1)); p.drawLine(QPointF(7, 17.5), QPointF(13, 17.5))
        p.setPen(QPen(QColor(VERDE), 2.4, c=Qt.RoundCap))
        p.drawLine(QPointF(19, 21), QPointF(19, 11))
        p.drawLine(QPointF(19, 11), QPointF(16, 14)); p.drawLine(QPointF(19, 11), QPointF(22, 14))
    elif nome == "valvula":
        p.setPen(QPen(QColor(CINZA), 1.2)); p.setBrush(QColor("#9fb0c2"))
        p.drawPolygon(QPolygonF([QPointF(3, 9), QPointF(12, 15), QPointF(3, 21)]))
        p.drawPolygon(QPolygonF([QPointF(21, 9), QPointF(12, 15), QPointF(21, 21)]))
        p.setPen(QPen(QColor(CINZA), 1.8)); p.drawLine(QPointF(12, 15), QPointF(12, 5))
        p.setPen(QPen(QColor(VERM), 2.4)); p.drawLine(QPointF(7, 4), QPointF(17, 4))
    elif nome == "flange":
        p.setPen(QPen(QColor(CINZA), 1.2)); p.setBrush(QColor("#9fb0c2"))
        p.drawRect(QRectF(9, 3, 3, 18)); p.drawRect(QRectF(12.5, 3, 3, 18))
        p.setPen(QPen(QColor(TUBO), 5, c=Qt.FlatCap))
        p.drawLine(QPointF(2, 12), QPointF(9, 12)); p.drawLine(QPointF(15.5, 12), QPointF(22, 12))
    elif nome == "dinamica":
        path = QPainterPath(QPointF(2, 12))
        for k, x in enumerate(range(4, 23, 2)):
            path.lineTo(x, 12 + (8 - k) * (1 if k % 2 else -1))
        p.setPen(QPen(QColor(VERM), 1.8)); p.setBrush(Qt.NoBrush); p.drawPath(path)
    elif nome == "molas_projeto":
        p.setPen(QPen(QColor(CINZA), 1.6)); p.setBrush(Qt.NoBrush)
        path = QPainterPath(QPointF(4, 3))
        for k, y in enumerate(range(5, 18, 2)):
            path.lineTo(2 if k % 2 else 10, y)
        path.lineTo(6, 19); p.drawPath(path)
        p.setPen(QPen(QColor(VERDE), 2.6))
        p.drawLine(QPointF(17, 10), QPointF(17, 20)); p.drawLine(QPointF(12, 15), QPointF(22, 15))
    elif nome == "ambiente":                      # parâmetros de execução: raios a partir de um ponto
        p.setPen(QPen(QColor(VERM), 1.6))
        for y in (3, 8, 13, 18, 22):
            p.drawLine(QPointF(4, 12), QPointF(21, y))
        p.setPen(Qt.NoPen); p.setBrush(QColor(CINZA)); p.drawEllipse(QPointF(4, 12), 2.5, 2.5)
    elif nome in ("suportes", "suporte_pronto"):    # tubo sobre sapata e viga (+ sinal verde = pôr um pronto)
        p.setPen(QPen(QColor(TUBO), 5, c=Qt.FlatCap)); p.drawLine(QPointF(2, 8), QPointF(22, 8))
        p.setPen(QPen(QColor(CINZA), 1.2)); p.setBrush(QColor("#9aa1a9"))
        p.drawRect(QRectF(8, 11, 8, 4)); p.drawRect(QRectF(3, 15, 18, 2.5)); p.drawRect(QRectF(11, 17.5, 2, 3))
        p.drawRect(QRectF(3, 20.5, 18, 2))
        if nome == "suporte_pronto":
            p.setPen(QPen(QColor(VERDE), 2.4))
            p.drawLine(QPointF(19, 0.5), QPointF(19, 6.5)); p.drawLine(QPointF(16, 3.5), QPointF(22, 3.5))
    else:
        return False
    return True
