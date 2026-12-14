"""Vista 3D do modelo (PyVista/VTK, mesma base do OpenFriM): tubo com o diâmetro real, curvas em arco, rígidos em
outra cor, símbolos de apoio, números dos nós; modos Modelo / Deformada / Tensões (% do admissível).
Y para cima (convenção do CAESAR). Clique num ponto → nó mais próximo (sinal noEscolhido)."""
from __future__ import annotations

import numpy as np
from PySide6.QtCore import Signal
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDoubleSpinBox, QHBoxLayout, QLabel, QPushButton, QVBoxLayout,
                               QWidget)

COR_TUBO, COR_RIGIDO, COR_DEF, COR_ORIG = "#9fb3c8", "#d9822b", "#2f7bd6", "#c8c8c8"
COR_APOIO = {"ANC": "#c0392b", "GUIA": "#8e44ad", "VERT": "#27ae60", "ROT": "#7f8c8d", "MOLA": "#d35400"}
FUNDO = ("#3b4d70", "#05070d")                    # embaixo, em cima
VISTAS = {"frente": ((0, 0, 1), (0, 1, 0)), "topo": ((0, 1, 0), (0, 0, -1)), "lateral": ((1, 0, 0), (0, 1, 0))}
PASSOS_ARCO = 8                                   # pontos por trecho em arco


def _pontos_trecho(t, n=PASSOS_ARCO):
    if not t.geo.arco:
        return [t.geo.rA, t.geo.rB]
    return [t.geo.ponto(s)[0] for s in np.linspace(0.0, t.geo.L, n + 1)]


def geometria(malha, u=None, escala=0.0, pct=None):
    """PolyData de linhas (um polyline por trecho) com 'raio', 'rigido' e, se houver, 'pct'; u = deslocamentos por nó
    (deformada: interpolação linear entre as pontas do trecho, só para exibição)"""
    import pyvista as pv
    pts, linhas, raio, rig, val = [], [], [], [], []
    for i, t in enumerate(malha.trechos):
        p = np.array(_pontos_trecho(t), float)
        if u is not None and escala:
            ua, ub = u.get(t.a, np.zeros(6))[:3], u.get(t.b, np.zeros(6))[:3]
            w = np.linspace(0.0, 1.0, len(p))[:, None]
            p = p + escala * ((1 - w) * ua + w * ub)
        k0 = len(pts)
        pts.extend(p)
        linhas.append([len(p), *range(k0, k0 + len(p))])
        raio += [t.el.od / 2] * len(p)
        rig += [1.0 if t.el.rigido is not None else 0.0] * len(p)
        val += [float(pct.get(i, 0.0)) if pct is not None else 0.0] * len(p)
    poly = pv.PolyData(np.array(pts), lines=np.hstack(linhas))
    poly["raio"] = np.array(raio)
    poly["rigido"] = np.array(rig)
    poly["pct"] = np.array(val)
    return poly


def tipo_apoio(tipo: str) -> str:
    t = tipo.upper()
    if t == "ANC":
        return "ANC"
    if t == "MOLA":
        return "MOLA"
    if t.startswith("R"):
        return "ROT"
    if t.lstrip("+-") == "Y":
        return "VERT"
    return "GUIA"


class Vista3D(QWidget):
    noEscolhido = Signal(int)

    def __init__(self, pai=None, fora_da_tela=False):
        super().__init__(pai)
        from pyvistaqt import QtInteractor
        self.mod = self.malha = None
        self.res = None
        self.tensoes = None
        self._escolhido = None
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        h = QHBoxLayout()
        self.cb_modo = QComboBox()
        self.cb_modo.addItems(["Modelo", "Deformada", "Tensões (% admissível)"])
        self.sp_escala = QDoubleSpinBox(decimals=1, minimum=0.0, maximum=100000.0, value=0.0, suffix=" ×")
        self.sp_escala.setToolTip("escala da deformada (0 = automática)")
        self.ck_nos = QCheckBox("Nós")
        self.ck_apoios = QCheckBox("Apoios", checked=True)
        bt_iso = QPushButton("Isométrica")
        for w in (QLabel("Mostrar:"), self.cb_modo, QLabel("Escala:"), self.sp_escala, self.ck_nos, self.ck_apoios,
                  bt_iso):
            h.addWidget(w)
        h.addStretch(1)
        v.addLayout(h)
        self.pl = QtInteractor(self, off_screen=fora_da_tela)
        v.addWidget(self.pl.interactor if hasattr(self.pl, "interactor") else self.pl, 1)
        self.pl.set_background(FUNDO[0], top=FUNDO[1])      # degradê escuro, como a tela do CAESAR
        for w in (self.cb_modo,):
            w.currentIndexChanged.connect(lambda *_: self.desenhar())
        self.sp_escala.valueChanged.connect(lambda *_: self.desenhar())
        self.ck_nos.toggled.connect(lambda *_: self.desenhar())
        self.ck_apoios.toggled.connect(lambda *_: self.desenhar())
        bt_iso.clicked.connect(self.isometrica)
        if getattr(self.pl, "iren", None) is not None:      # sem tela (testes) não há interator para clicar
            try:
                self.pl.enable_point_picking(callback=self._clicou, show_message=False, show_point=False,
                                             left_clicking=True, use_picker=True)
            except TypeError:                                # versões antigas do PyVista
                self.pl.enable_point_picking(callback=self._clicou, show_message=False, show_point=False)

    # ------------------------------------------------------------------ dados
    def mostrar_modelo(self, mod, reset=True):
        from piperan.malha import montar
        self.mod, self.malha = mod, montar(mod)
        self.res = self.tensoes = None
        self._escolhido = None
        self.desenhar(reset=reset)

    def mostrar_resultado(self, rc):
        """rc = ResultadoCaso (deslocamentos + tensões do caso)"""
        self.res = rc.res if rc is not None else None
        self.tensoes = rc.tensoes if rc is not None else None
        self.desenhar()

    def escolher_no(self, no):
        self._escolhido = no
        self.desenhar()

    # ------------------------------------------------------------------ desenho
    def _escala_auto(self):
        if self.res is None:
            return 0.0
        umax = max((np.linalg.norm(u[:3]) for u in self.res.u.values()), default=0.0)
        P = np.array(list(self.malha.pos.values()))
        tam = float(np.linalg.norm(P.max(0) - P.min(0))) if len(P) else 1.0
        return 0.05 * tam / umax if umax > 1e-9 else 0.0

    def _pct_por_trecho(self):
        pct = {}
        for t in self.tensoes or []:
            if t.admissivel:
                pct[t.trecho] = max(pct.get(t.trecho, 0.0), t.pct)
        return pct

    def desenhar(self, reset=False):
        pl = self.pl
        pl.clear()
        if self.malha is None or not self.malha.trechos:
            pl.render()
            return
        modo = self.cb_modo.currentIndex()
        tem_res = self.res is not None
        escala = 0.0
        if modo == 1 and tem_res:
            escala = self.sp_escala.value() or self._escala_auto()
            orig = geometria(self.malha).tube(scalars="raio", absolute=True, n_sides=10)
            pl.add_mesh(orig, color=COR_ORIG, opacity=0.25, name="original")
        pct = self._pct_por_trecho() if modo == 2 and tem_res else None
        geo = geometria(self.malha, self.res.u if tem_res else None, escala, pct)
        tubo = geo.tube(scalars="raio", absolute=True, n_sides=14)
        if pct is not None:
            vmax = max(100.0, max(pct.values(), default=0.0))
            pl.add_mesh(tubo, scalars="pct", cmap="jet", clim=(0.0, vmax), name="tubo",
                        scalar_bar_args={"title": "% do admissível", "vertical": True, "fmt": "%.0f"})
            self._marcar_pior()
        else:
            cor = COR_DEF if modo == 1 and tem_res else COR_TUBO
            pl.add_mesh(tubo, scalars="rigido", cmap=[cor, COR_RIGIDO], clim=(0, 1), show_scalar_bar=False,
                        name="tubo", smooth_shading=True)
        pos = self._posicoes(escala)
        if self.ck_apoios.isChecked():
            self._apoios(pos)
        if self.ck_nos.isChecked():
            nos = [n for n in sorted(pos) if n > 0]
            pl.add_point_labels(np.array([pos[n] for n in nos]), [str(n) for n in nos], font_size=10,
                                point_size=4, shape_opacity=0.6, name="nos", always_visible=True)
        if self._escolhido in pos:
            import pyvista as pv
            r = self._tamanho() * 0.012
            pl.add_mesh(pv.Sphere(radius=r, center=pos[self._escolhido]), color="#f1c40f", name="escolhido")
            pl.add_point_labels(np.array([pos[self._escolhido]]), [f"nó {self._escolhido}"], font_size=12,
                                name="rotulo_escolhido", always_visible=True)
        try:
            pl.add_axes(xlabel="X", ylabel="Y", zlabel="Z")
        except Exception:  # noqa: BLE001  (sem interator: sem eixos)
            pass
        if reset:
            self.isometrica()
        pl.render()

    def _posicoes(self, escala=0.0):
        pos = {n: np.asarray(p, float) for n, p in self.malha.pos.items()}
        if escala and self.res is not None:
            for n, u in self.res.u.items():
                if n in pos:
                    pos[n] = pos[n] + escala * u[:3]
        return pos

    def _tamanho(self):
        P = np.array(list(self.malha.pos.values()))
        return float(np.linalg.norm(P.max(0) - P.min(0))) or 1.0

    def _apoios(self, pos):
        import pyvista as pv
        L = self._tamanho() * 0.025
        grupos = {}
        for r in self.mod.restricoes:
            if r.no not in pos:
                continue
            p = pos[r.no]
            k = tipo_apoio(r.tipo)
            if k == "ANC":
                g = pv.Cube(center=p, x_length=L, y_length=L, z_length=L)
            elif k == "MOLA":                                # mola: hélice vertical acima do tubo
                z = np.linspace(0, 2.2 * L, 120)
                a = z / (2.2 * L) * 6 * 2 * np.pi
                pts = np.c_[0.35 * L * np.cos(a), 0.6 * L + z, 0.35 * L * np.sin(a)] + p
                g = pv.Spline(pts, 240).tube(radius=0.05 * L)
            elif k == "VERT":
                d = np.array([0.0, 1.0, 0.0])
                g = pv.Arrow(start=p - d * 1.6 * L, direction=d, scale=1.2 * L)
            elif k == "GUIA":
                d = np.array(r.cos, float) if np.linalg.norm(r.cos) > 1e-9 else \
                    {"X": np.array([1.0, 0, 0]), "Z": np.array([0, 0, 1.0])}.get(r.tipo.lstrip("+-").upper(),
                                                                                    np.array([1.0, 0, 0]))
                d = d / np.linalg.norm(d)
                g = pv.Arrow(start=p - d * 1.4 * L, direction=d, scale=L).merge(
                    pv.Arrow(start=p + d * 1.4 * L, direction=-d, scale=L))
            else:
                g = pv.Sphere(radius=0.4 * L, center=p)
            grupos.setdefault(k, []).append(g)
        for k, gs in grupos.items():
            m = gs[0].merge(gs[1:]) if len(gs) > 1 else gs[0]
            self.pl.add_mesh(m, color=COR_APOIO[k], name=f"apoios_{k}")

    def _marcar_pior(self):
        v = [t for t in self.tensoes or [] if t.admissivel]
        if not v:
            return
        p = max(v, key=lambda t: t.pct)
        pos = self.malha.pos.get(p.no)
        if pos is not None:
            self.pl.add_point_labels(np.array([pos]), [f"pior: {p.pct:.0f} % (nó {p.no})"], font_size=12,
                                     text_color="#c0392b", name="pior", always_visible=True)

    def isometrica(self):
        self.pl.view_isometric()
        self.pl.camera.up = (0.0, 1.0, 0.0)               # Y para cima, como o CAESAR
        self.pl.reset_camera()

    def vista(self, nome):
        """iso / frente (olhando −Z) / topo (de cima, Y para baixo na tela) / lateral (olhando −X)"""
        if nome == "iso":
            return self.isometrica()
        d, up = VISTAS[nome]
        cam = self.pl.camera
        f = np.array(cam.focal_point, float)
        cam.position = tuple(f + np.array(d, float) * max(cam.distance, 1.0))
        cam.up = up
        self.pl.reset_camera()
        self.pl.render()

    def _clicou(self, ponto, *_):
        if self.malha is None or ponto is None:
            return
        p = np.asarray(ponto, float)
        nos = [(n, float(np.linalg.norm(p - q))) for n, q in self._posicoes().items() if n > 0]
        if nos:
            n = min(nos, key=lambda x: x[1])[0]
            self.escolher_no(n)
            self.noEscolhido.emit(n)
