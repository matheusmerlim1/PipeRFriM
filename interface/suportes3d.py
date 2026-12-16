"""Desenho 3D dos suportes do modelo (Modelo.suportes): importado = malha da peça do SOLIDWORKS; da biblioteca =
desenho paramétrico pelo Ø e pelo eixo do tubo no nó (sapata, viga, guias, batentes, U-bolt, tirante, mola).
Esquemático: as dimensões são proporcionais ao tubo, não de um padrão de suporte."""
from __future__ import annotations

import numpy as np

COR_SUPORTE = "#8a9199"


def _referencial(eixo):
    """(axial, cima, lado): cima = +Y; em tubo vertical, cima = +X"""
    a = np.asarray(eixo, float) / (np.linalg.norm(eixo) or 1.0)
    u = np.array([0.0, 1.0, 0.0]) if abs(a[1]) < 0.99 else np.array([1.0, 0.0, 0.0])
    s = np.cross(a, u)
    s /= np.linalg.norm(s)
    u = np.cross(s, a)
    return np.c_[a, u, s]


def _caixa(b):
    import pyvista as pv
    return pv.Box(bounds=b)


def _tubo_por(pts, raio):
    import pyvista as pv
    return pv.Spline(np.asarray(pts, float), max(len(pts) * 4, 20)).tube(radius=raio)


def _viga(r, y_topo, comprimento):
    """viga I sob o tubo, atravessada (ao longo do 'lado')"""
    bw, h = max(1.2 * r, 60.0), max(0.9 * r, 80.0)
    tf = max(0.08 * h, 6.0)
    L = comprimento / 2
    return [_caixa((-bw / 2, bw / 2, y_topo - tf, y_topo, -L, L)),
            _caixa((-tf / 2, tf / 2, y_topo - h + tf, y_topo - tf, -L, L)),
            _caixa((-bw / 2, bw / 2, y_topo - h, y_topo - h + tf, -L, L))]


def _local(chave, r):
    """peças no referencial local (x = eixo do tubo, y = cima, z = lado), tubo de raio r no centro"""
    hs, Ls, ws = max(0.5 * r, 25.0), max(3.0 * r, 150.0), max(1.2 * r, 40.0)
    t = max(0.12 * r, 8.0)
    yb = -r - hs                                          # topo da viga = fundo da sapata
    Lv = max(8.0 * r, 400.0)
    sapata = [_caixa((-Ls / 2, Ls / 2, yb, -0.7 * r, -ws / 2, ws / 2))]
    guias = [_caixa((-Ls / 4, Ls / 4, yb, yb + hs, s * (ws / 2 + 3 + t / 2) - t / 2, s * (ws / 2 + 3 + t / 2) + t / 2))
             for s in (1, -1)]
    batentes = [_caixa((s * (Ls / 2 + 3 + t / 2) - t / 2, s * (Ls / 2 + 3 + t / 2) + t / 2, yb, yb + hs, -ws / 2, ws / 2))
                for s in (1, -1)]
    if chave in ("sapata", "sapata_guia", "sapata_batente", "sapata_guia_batente", "ancoragem"):
        p = sapata + _viga(r, yb, Lv)
        if chave in ("sapata_guia", "sapata_guia_batente", "ancoragem"):
            p += guias
        if chave in ("sapata_batente", "sapata_guia_batente", "ancoragem"):
            p += batentes
        return p
    if chave == "bracadeira":                             # U-bolt por cima, pernas até a viga
        ang = np.linspace(0, np.pi, 25)
        rr, yv = 1.08 * r, -r
        arco = [[0.0, rr * np.sin(a), rr * np.cos(a)] for a in ang]
        pernas = [[0.0, yv - 1, rr], *arco, [0.0, yv - 1, -rr]]
        return [_tubo_por(pernas, max(0.08 * r, 4.0))] + _viga(r, yv, Lv)
    if chave in ("tirante", "mola"):                       # abraçadeira + haste até a viga de cima
        ang = np.linspace(0, 2 * np.pi, 33)
        anel = [[0.0, 1.06 * r * np.sin(a), 1.06 * r * np.cos(a)] for a in ang]
        H = max(6.0 * r, 400.0)
        p = [_tubo_por(anel, max(0.08 * r, 4.0)), _tubo_por([[0, 1.06 * r, 0], [0, H, 0]], max(0.1 * r, 6.0))]
        if chave == "mola":
            import pyvista as pv
            p.append(pv.Cylinder(center=(0, 0.55 * H, 0), direction=(0, 1, 0), radius=max(1.1 * r, 50.0),
                                 height=max(2.5 * r, 120.0)))
        topo = max(0.9 * r, 80.0)
        return p + [_caixa((-max(0.6 * r, 30.0), max(0.6 * r, 30.0), H, H + topo, -Lv / 2, Lv / 2))]
    if chave == "guia_vertical":                           # quadro em volta do tubo vertical
        g, h = 3.0, max(1.0 * r, 50.0)
        e = r + g + t / 2
        return [_caixa((-h / 2, h / 2, -e - t / 2, -e + t / 2, -e - t, e + t)),
                _caixa((-h / 2, h / 2, e - t / 2, e + t / 2, -e - t, e + t)),
                _caixa((-h / 2, h / 2, -e - t, e + t, -e - t / 2, -e + t / 2)),
                _caixa((-h / 2, h / 2, -e - t, e + t, e - t / 2, e + t / 2))]
    return sapata + _viga(r, yb, Lv)


def pecas(suporte: dict, p, raio: float, eixo) -> list:
    """malhas (pyvista) do suporte posto no ponto p"""
    import pyvista as pv
    p = np.asarray(p, float)
    tri = np.asarray(suporte.get("tri") or [], float)
    if tri.size:
        v = tri.reshape(-1, 3) + p
        n = len(v) // 3
        faces = np.c_[np.full(n, 3), np.arange(n * 3).reshape(-1, 3)].ravel()
        return [pv.PolyData(v, faces)]
    chave = suporte.get("chave") or suporte.get("modelo") or "sapata"
    M = np.eye(4)
    M[:3, :3] = _referencial(eixo)
    M[:3, 3] = p
    out = []
    for m in _local(chave, max(float(raio), 5.0)):
        out.append(m.transform(M, inplace=False))
    return out
