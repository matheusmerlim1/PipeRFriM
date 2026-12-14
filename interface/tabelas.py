"""Tabelas de resultado da janela (somente leitura, números alinhados à direita e ordenáveis pelo valor)."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHeaderView, QTableWidget, QTableWidgetItem


def _tabela(colunas):
    t = QTableWidget(0, len(colunas))
    t.setHorizontalHeaderLabels(colunas)
    t.setEditTriggers(QTableWidget.NoEditTriggers)
    t.setSelectionBehavior(QTableWidget.SelectRows)
    t.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
    t.verticalHeader().setVisible(False)
    return t


def _preencher(t, linhas):
    t.setSortingEnabled(False)
    t.setRowCount(len(linhas))
    for i, linha in enumerate(linhas):
        for j, v in enumerate(linha):
            if isinstance(v, float):
                it = QTableWidgetItem(f"{v:.3f}" if abs(v) < 1e5 else f"{v:.4g}")
                it.setData(Qt.UserRole, v)
                it.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            else:
                it = QTableWidgetItem("" if v is None else str(v))
            t.setItem(i, j, it)
    t.setSortingEnabled(True)
