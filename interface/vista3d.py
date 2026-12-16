"""Vista 3D do modelo (PyVista/VTK, mesma base do OpenFriM): tubo com o diâmetro real, curvas em arco, rígidos em
outra cor, símbolos de apoio, números dos nós; modos Modelo / Deformada / Tensões (% do admissível).
Y para cima (convenção do CAESAR). Clique num ponto → nó mais próximo (sinal noEscolhido)."""
from __future__ import annotations

import numpy as np
from PySide6.QtCore import Signal
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDoubleSpinBox, QHBoxLayout, QLabel, QVBoxLayout,
                               QWidget)

COR_TUBO, COR_RIGIDO, COR_DEF, COR_ORIG = "#a7bfdb", "#b7c3cf", "#2f7bd6", "#c8c8c8"   # aço azulado, como o CAESAR
COR_APOIO = {"ANC": "#e02020", "GUIA": "#1fa84a", "VERT": "#1fa84a", "ROT": "#1fa84a", "MOLA": "#1fa84a"}
# barra de cores das tensões: título curto e barra dentro da vista (15/dez: "% do admissível" saía cortado na borda)
BARRA_TENSOES = {"title": "% adm.", "vertical": True, "fmt": "%.0f", "position_x": 0.86, "position_y": 0.12,
                 "width": 0.05, "height": 0.7, "title_font_size": 14, "label_font_size": 12}
DESLOC_BARRA = 0.3      # centro da janela deslocado: o desenho anda ~15 % da largura para a esquerda, longe da barra
BRILHO = {"smooth_shading": True, "specular": 0.6, "specular_power": 25, "diffuse": 0.85, "ambient": 0.2}
FUNDOS = {"branco": ("white", None, "black"), "cinza": ("#9a9ea4", "#d9dbde", "black"),
          "preto": ("#1c1f24", "#000000", "white")}       # embaixo, em cima (degradê), cor do texto
VISTAS = {"frente": ((0, 0, 1), (0, 1, 0)), "tras": ((0, 0, -1), (0, 1, 0)), "topo": ((0, 1, 0), (0, 0, -1)),
          "baixo": ((0, -1, 0), (0, 0, 1)), "esquerda": ((-1, 0, 0), (0, 1, 0)), "lateral": ((1, 0, 0), (0, 1, 0)), "direita": ((1, 0, 0), (0, 1, 0))}
PASSOS_ARCO = 16                                  # pontos por trecho em arco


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
        self.ck_comp = QCheckBox("Comprimentos")
        self.ck_tes = QCheckBox("Tês/SIF")
        self.ck_suportes = QCheckBox("Suportes 3D", checked=True)     # desenho dos suportes (prontos/importados)
        self.estilo = "solido"                       # solido | translucido | aramado | linha (como o CAESAR)
        for w in (self.ck_nos, self.ck_apoios, self.ck_comp, self.ck_tes, self.ck_suportes):
            w.setVisible(False)                      # ligados pelos ícones da barra Exibição
        for w in (QLabel("Mostrar:"), self.cb_modo, QLabel("Escala da deformada:"), self.sp_escala):
            h.addWidget(w)
        h.addStretch(1)
        v.addLayout(h)
        self.pl = QtInteractor(self, off_screen=fora_da_tela)
        v.addWidget(self.pl.interactor if hasattr(self.pl, "interactor") else self.pl, 1)
        self.cor_texto = "black"
        self.fundo("branco")
        for w in (self.cb_modo,):
            w.currentIndexChanged.connect(lambda *_: self.desenhar())
        self.sp_escala.valueChanged.connect(lambda *_: self.desenhar())
        self.ck_nos.toggled.connect(lambda *_: self.desenhar())
        for w in (self.ck_apoios, self.ck_comp, self.ck_tes, self.ck_suportes):
            w.toggled.connect(lambda *_: self.desenhar())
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
        tubo = geo if self.estilo == "linha" else geo.tube(scalars="raio", absolute=True, n_sides=28)
        kw = {"linha": {"line_width": 3}, "translucido": {"opacity": 0.35},
              "aramado": {"style": "wireframe", "line_width": 1}}.get(self.estilo, BRILHO)
        if pct is not None:
            vmax = max(100.0, max(pct.values(), default=0.0))
            pl.add_mesh(tubo, scalars="pct", cmap="jet", clim=(0.0, vmax), name="tubo",
                        scalar_bar_args=BARRA_TENSOES, **kw)
            self._marcar_pior()
        else:
            cor = COR_DEF if modo == 1 and tem_res else COR_TUBO
            pl.add_mesh(tubo, scalars="rigido", cmap=[cor, COR_RIGIDO], clim=(0, 1), show_scalar_bar=False,
                        name="tubo", **kw)
        pos = self._posicoes(escala)
        if self.ck_suportes.isChecked():
            self._suportes()
        if self.ck_apoios.isChecked():
            self._apoios(pos)
        if self.ck_comp.isChecked():
            self._comprimentos(pos)
        if self.ck_tes.isChecked():
            self._tes(pos)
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
            pl.add_axes(xlabel="X", ylabel="Y", zlabel="Z", color=self.cor_texto,       # cores do CAESAR
                        x_color="#1f3fd1", y_color="#1fa84a", z_color="#e02020")
        except Exception:  # noqa: BLE001  (sem interator: sem eixos)
            pass
        if reset:
            self.isometrica()
        pl.camera.SetWindowCenter(DESLOC_BARRA if pct is not None else 0.0, 0.0)   # desenho fora da faixa da barra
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

    def _raio_no(self):
        """raio externo do tubo em cada nó (o maior dos elementos que chegam nele)"""
        r = {}
        for e in self.mod.elementos:
            for n in (e.de, e.para, *(x for x, _ in (e.curva.nos if e.curva is not None else []))):
                r[n] = max(r.get(n, 0.0), e.od / 2)
        return r

    def _eixo_no(self, no):
        e = next((x for x in self.mod.elementos if no in (x.de, x.para) and np.linalg.norm(x.d) > 0), None)
        d = np.asarray(e.d, float) if e is not None else np.array([1.0, 0, 0])
        return d / (np.linalg.norm(d) or 1.0)

    def _apoios(self, pos):
        """símbolos como os do CAESAR: ancoragem = bloco vermelho em volta do tubo; restrições = setas verdes
        encostadas na parede do tubo (+Y por baixo; Y, guia e X/Z dos dois lados; limite ao longo do eixo);
        mola = hélice verde acima do tubo"""
        import pyvista as pv
        R = self._raio_no()
        grupos, rotulos = {}, []
        for r in self.mod.restricoes:
            if r.no not in pos:
                continue
            p = pos[r.no]
            a = max(R.get(r.no, 50.0), self._tamanho() * 0.006)       # raio do tubo (com piso p/ tubos finos)
            k = tipo_apoio(r.tipo)
            t = r.tipo.upper().lstrip("+")
            gs = []
            if k == "ANC":
                eixo = self._eixo_no(r.no)
                gs.append(pv.Cylinder(center=p, direction=eixo, radius=1.6 * a, height=1.6 * a, resolution=4))
            elif k == "MOLA":
                z = np.linspace(0, 3 * a, 120)
                ang = z / (3 * a) * 6 * 2 * np.pi
                pts = np.c_[0.6 * a * np.cos(ang), 1.3 * a + z, 0.6 * a * np.sin(ang)] + p
                gs.append(pv.Spline(pts, 240).tube(radius=0.08 * a))
            else:
                if k == "VERT":
                    dirs = [np.array([0.0, 1.0, 0])] + ([np.array([0.0, -1.0, 0])] if not r.tipo.startswith(("+", "-"))
                                                        else [])
                    if r.tipo.startswith("-"):
                        dirs = [np.array([0.0, -1.0, 0])]
                elif t == "LIM":                                     # batente axial: dois cones no eixo
                    eixo = self._eixo_no(r.no)
                    for s_ in (1, -1):
                        gs.append(pv.Cone(center=p - s_ * eixo * 1.1 * a, direction=s_ * eixo, height=1.6 * a,
                                          radius=1.5 * a, resolution=24))
                    dirs = []
                elif k == "GUIA":
                    d = np.array(r.cos, float) if np.linalg.norm(r.cos) > 1e-9 else \
                        {"X": np.array([1.0, 0, 0]), "Z": np.array([0, 0, 1.0])}.get(t, np.array([1.0, 0, 0]))
                    d = d / np.linalg.norm(d)
                    dirs = [d, -d] if not r.tipo.startswith(("+", "-")) else [d if r.tipo[0] == "+" else -d]
                else:                                                # rotação: anel verde
                    gs.append(pv.Disc(center=p, normal=self._eixo_no(r.no), inner=1.05 * a, outer=1.35 * a, c_res=24))
                    dirs = []
                for d in dirs:                                       # seta de fora, ponta na parede do tubo
                    gs.append(pv.Arrow(start=p - d * (a + 2.8 * a), direction=d, scale=2.8 * a,
                                       tip_length=0.42, tip_radius=0.22, shaft_radius=0.07, tip_resolution=24))
            rotulos.append((p + np.array([0.0, 1.0, 0.0]) * 2.6 * a, r.tipo))
            grupos.setdefault(k, []).extend(gs)
        for k, gs in grupos.items():
            if gs:
                m = gs[0].merge(gs[1:]) if len(gs) > 1 else gs[0]
                self.pl.add_mesh(m, color=COR_APOIO[k], name=f"apoios_{k}", smooth_shading=k != "ANC",
                                 specular=0.4)
        if rotulos:                                          # tipo da restrição em verde, como o CAESAR
            self.pl.add_point_labels(np.array([q for q, _ in rotulos]), [t for _, t in rotulos], font_size=9,
                                     text_color="#1a8f3c", shape=None, show_points=False, name="rotulos_apoios",
                                     always_visible=True)

    def _suportes(self):
        """desenho dos suportes (fixos: na posição sem deformar), ligado à restrição de mesma tag"""
        from interface.suportes3d import COR_SUPORTE, pecas
        from piperan.suportes import onde
        R = self._raio_no()
        ms = []
        for s, no in onde(self.mod):
            p = self.malha.pos.get(no)
            if p is not None:
                ms += pecas(s, p, R.get(no, 50.0), self._eixo_no(no))
        if ms:
            m = ms[0].merge(ms[1:]) if len(ms) > 1 else ms[0]
            self.pl.add_mesh(m, color=COR_SUPORTE, name="suportes", smooth_shading=False, specular=0.3)

    def _marcar_pior(self):
        v = [t for t in self.tensoes or [] if t.admissivel]
        if not v:
            return
        p = max(v, key=lambda t: t.pct)
        pos = self.malha.pos.get(p.no)
        if pos is not None:
            self.pl.add_points(np.array([pos]), color="#c0392b", point_size=14, render_points_as_spheres=True,
                               name="pior_no")
            self.pl.add_text(f"pior: {p.pct:.0f} % (nó {p.no})", position="upper_left", font_size=10,
                             color="#c0392b", name="pior")       # texto no canto: não corta na borda

    def isometrica(self):
        self.pl.view_isometric()
        self.pl.camera.up = (0.0, 1.0, 0.0)               # Y para cima, como o CAESAR
        self.pl.reset_camera()

    def fundo(self, nome):
        baixo, cima, self.cor_texto = FUNDOS.get(nome, FUNDOS["branco"])
        self.pl.set_background(baixo, top=cima)
        if self.malha is not None:
            self.desenhar()

    def vista(self, nome):
        """iso / frente (olhando −Z) / topo (de cima, Y para baixo na tela) / lateral (olhando −X) / enquadrar"""
        if nome == "iso":
            return self.isometrica()
        if nome == "enquadrar":
            self.pl.reset_camera(); self.pl.render()
            return
        d, up = VISTAS[nome]
        cam = self.pl.camera
        f = np.array(cam.focal_point, float)
        cam.position = tuple(f + np.array(d, float) * max(cam.distance, 1.0))
        cam.up = up
        self.pl.reset_camera()
        self.pl.render()

    def zoom(self, fator):
        self.pl.camera.zoom(fator)
        self.pl.render()

    def mudar_estilo(self, estilo):
        self.estilo = estilo
        self.desenhar()

    def mouse(self, modo):
        """orbitar (botão esquerdo gira) ou mover (botão esquerdo arrasta o modelo)"""
        try:
            if modo == "mover":
                self.pl.enable_custom_trackball_style(left="pan", middle="rotate", right="dolly", shift_left="rotate")
            else:
                self.pl.enable_trackball_style()
        except Exception:  # noqa: BLE001  (sem interator: nada a mudar)
            pass
        self.modo_mouse = modo

    def _comprimentos(self, pos):
        pts, txt = [], []
        for e in self.mod.elementos:
            if e.de in pos and e.para in pos and e.L > 0:
                pts.append((pos[e.de] + pos[e.para]) / 2)
                txt.append(f"{e.L:.0f}")
        if pts:
            self.pl.add_point_labels(np.array(pts), txt, font_size=9, point_size=1, shape_opacity=0.3,
                                     text_color="#1f5fa8", name="comprimentos", always_visible=True)

    def _tes(self, pos):
        import pyvista as pv
        r = self._tamanho() * 0.01
        gs = [pv.Sphere(radius=r, center=pos[t.no]) for t in self.mod.intersecoes if t.no in pos]
        if gs:
            self.pl.add_mesh(gs[0].merge(gs[1:]) if len(gs) > 1 else gs[0], color="#8e44ad", name="tes")

    def _clicou(self, ponto, *_):
        if self.malha is None or ponto is None:
            return
        p = np.asarray(ponto, float)
        nos = [(n, float(np.linalg.norm(p - q))) for n, q in self._posicoes().items() if n > 0]
        if nos:
            n = min(nos, key=lambda x: x[1])[0]
            self.escolher_no(n)
            self.noEscolhido.emit(n)
