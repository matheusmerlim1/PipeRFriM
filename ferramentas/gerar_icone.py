"""Desenha o logotipo do PipeRFriM (tubulação com lira de dilatação, cores de tensão nas curvas e apoios nas pontas)
→ interface/recursos/piperfrim.png (256 px) e piperfrim.ico (16–256 px). python -P ferramentas/gerar_icone.py"""
import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import QPointF, QRectF, Qt                                   # noqa: E402
from PySide6.QtGui import (QColor, QGuiApplication, QImage, QLinearGradient, QPainter, QPainterPath,  # noqa: E402
                           QPen)

RAIZ = Path(__file__).resolve().parents[1]
DEST = RAIZ / "interface" / "recursos"


def desenhar(n=256) -> QImage:
    img = QImage(n, n, QImage.Format_ARGB32)
    img.fill(Qt.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    p.scale(n / 256, n / 256)
    fundo = QLinearGradient(0, 0, 0, 256)
    fundo.setColorAt(0, QColor("#2b3f63")); fundo.setColorAt(1, QColor("#0d1524"))
    p.setPen(Qt.NoPen); p.setBrush(fundo)
    p.drawRoundedRect(QRectF(8, 8, 240, 240), 44, 44)
    # tubo: entra pela esquerda, sobe na lira (curvas) e sai pela direita
    tubo = QPainterPath(QPointF(30, 190))
    tubo.lineTo(78, 190); tubo.arcTo(QRectF(58, 150, 40, 40), 270, 90)           # curva 1 (sobe)
    tubo.lineTo(98, 88); tubo.arcTo(QRectF(98, 48, 60, 80), 180, -180)            # topo da lira
    tubo.lineTo(158, 170); tubo.arcTo(QRectF(158, 150, 40, 40), 180, 90)          # curva (desce)
    tubo.lineTo(226, 190)
    for larg, cor in ((30, "#0a0f18"), (24, "#8fa9c8"), (12, "#c9d8ea")):       # contorno, corpo, brilho
        p.setPen(QPen(QColor(cor), larg, Qt.SolidLine, Qt.FlatCap, Qt.RoundJoin)); p.setBrush(Qt.NoBrush)
        p.drawPath(tubo)
    # topo da lira com as cores de tensão (azul → amarelo → vermelho)
    topo = QPainterPath(QPointF(98, 100)); topo.arcTo(QRectF(98, 48, 60, 80), 180, -180)
    g = QLinearGradient(98, 0, 158, 0)
    for t, c in ((0, "#2c7bb6"), (0.35, "#fdd835"), (0.5, "#e53935"), (0.65, "#fdd835"), (1, "#2c7bb6")):
        g.setColorAt(t, QColor(c))
    p.setPen(QPen(g, 24, Qt.SolidLine, Qt.FlatCap)); p.drawPath(topo)
    # ancoragens nas pontas (blocos verdes) e apoio no meio
    p.setPen(QPen(QColor("#0a0f18"), 3)); p.setBrush(QColor("#43a047"))
    for x in (22, 214):
        p.drawRect(QRectF(x, 172, 20, 36))
    p.setBrush(QColor("#ef6c00"))
    p.drawPolygon([QPointF(128, 200), QPointF(116, 222), QPointF(140, 222)])
    p.end()
    return img


def main():
    QGuiApplication.instance() or QGuiApplication(sys.argv)
    DEST.mkdir(parents=True, exist_ok=True)
    png = DEST / "piperfrim.png"
    desenhar(256).save(str(png))
    from PIL import Image
    Image.open(png).save(DEST / "piperfrim.ico", sizes=[(s, s) for s in (16, 24, 32, 48, 64, 128, 256)])
    print(png, DEST / "piperfrim.ico")


if __name__ == "__main__":
    main()
