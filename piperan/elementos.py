"""Elemento de tubo 3D (reto ou ARCO de circunferência) pelo método da FLEXIBILIDADE.

Para o trecho A→B (A engastado, B livre), a flexibilidade de B é
    f = ∫ Hᵀ(s) · C · H(s) ds,   H(s) = Λ(s) · [[I, 0], [S(r_B − r(s)), I]]
(esforços em s causados por forças/momentos aplicados em B, levados aos eixos locais da seção t, n, b) com
    C = diag(1/EA, 1/(G·As), 1/(G·As), 1/(G·J), k/(E·I), k/(E·I))      (As = A/2 do tubo de parede fina)
k = fator de flexibilidade (curva: 1,65/h; reto: 1). A rigidez 12×12 sai do equilíbrio:
    K = [[Rᵀ Kbb R, −Rᵀ Kbb], [−Kbb R, Kbb]],  Kbb = f⁻¹,  R = [[I, −S(r_B − r_A)], [0, I]]
(R leva o movimento de corpo rígido de A para B). Integração de Gauss — exata no reto; no arco converge rápido.

Cargas no elemento entram como FORÇAS DE ENGASTAMENTO (reações com A e B fixos):
- distribuída q (N/mm, global): δq = ∫ Hᵀ C Λ Sq ds (Sq = resultante da carga entre s e B, reduzida a s);
  R_B = −Kbb δq; R_A pelo equilíbrio do elemento;
- dilatação térmica uniforme ε: deslocamento livre de B em relação a A = ε (r_B − r_A) → R = −K · u_livre.
Esforços finais nas pontas (forças que os nós aplicam no elemento) = K · u_e + R_engaste.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

_GX, _GW = np.polynomial.legendre.leggauss(12)


def S(v) -> np.ndarray:
    """matriz antissimétrica: S(v) @ x = v × x"""
    return np.array([[0, -v[2], v[1]], [v[2], 0, -v[0]], [-v[1], v[0], 0]], float)


@dataclass
class Secao:
    od: float
    t: float

    @property
    def di(self):
        return self.od - 2 * self.t

    @property
    def A(self):
        return np.pi / 4 * (self.od ** 2 - self.di ** 2)

    @property
    def I(self):
        return np.pi / 64 * (self.od ** 4 - self.di ** 4)

    @property
    def J(self):
        return 2 * self.I

    @property
    def Z(self):
        return self.I / (self.od / 2)


class Geometria:
    """eixo do trecho: reto (A→B) ou arco (centro, raio, vetores u0/v0 do plano, ângulo total)"""

    def __init__(self, rA, rB, centro=None, raio=None, normal=None):
        self.rA, self.rB = np.asarray(rA, float), np.asarray(rB, float)
        self.arco = centro is not None
        if self.arco:
            self.c, self.R = np.asarray(centro, float), float(raio)
            self.u0 = (self.rA - self.c) / np.linalg.norm(self.rA - self.c)
            self.w = np.asarray(normal, float) / np.linalg.norm(normal)          # eixo do arco (binormal)
            self.v0 = np.cross(self.w, self.u0)
            vb = self.rB - self.c
            self.phi = float(np.arctan2(vb @ self.v0, vb @ self.u0))
            if self.phi < 0:
                self.w, self.v0, self.phi = -self.w, -self.v0, -self.phi
            self.L = self.R * self.phi
        else:
            self.L = float(np.linalg.norm(self.rB - self.rA))

    def ponto(self, s):
        """posição e eixos locais (linhas t, n, b) a uma distância s de A"""
        if not self.arco:
            t = (self.rB - self.rA) / self.L
            return self.rA + t * s, _eixos(t)
        a = s / self.R
        er = np.cos(a) * self.u0 + np.sin(a) * self.v0
        t = -np.sin(a) * self.u0 + np.cos(a) * self.v0
        return self.c + self.R * er, np.array([t, -er, self.w])      # n = para o centro, b = eixo do arco

    def pontos(self, a=0.0, b=None):
        b = self.L if b is None else b
        s = (b - a) / 2 * _GX + (a + b) / 2
        return s, (b - a) / 2 * _GW


def _eixos(t):
    """eixos locais de um trecho reto: y = projeção do global Y (vertical) ⟂ t; trecho vertical: y = X"""
    Y = np.array([0.0, 1.0, 0.0])
    p = Y - (Y @ t) * t
    y = p / np.linalg.norm(p) if np.linalg.norm(p) > 1e-9 else np.array([1.0, 0.0, 0.0])
    return np.array([t, y, np.cross(t, y)])


def _H(geo, s, rB):
    r, L = geo.ponto(s)
    Lam = np.zeros((6, 6)); Lam[:3, :3] = L; Lam[3:, 3:] = L
    T = np.eye(6); T[3:, :3] = S(rB - r)
    return Lam @ T, Lam, r


def _C(E, nu, sec, k):
    G = E / (2 * (1 + nu))
    As = sec.A / 2
    return np.diag([1 / (E * sec.A), 1 / (G * As), 1 / (G * As), 1 / (G * sec.J), k / (E * sec.I), k / (E * sec.I)])


def rigidez(geo: Geometria, E, nu, sec: Secao, k=1.0, fator=1.0):
    """K (12×12, global) e Kbb; fator multiplica E e G (elemento rígido)"""
    return rigidez_C(geo, _C(E * fator, nu, sec, k))


def rigidez_junta(geo: Geometria, eixo, ka, kt, kb, kr):
    """junta de expansão: axial ka, lateral kt (N/mm), flexão kb e torção kr (N·mm/rad).
    Comprimento zero: molas entre os dois nós nos eixos da junta. Com comprimento L: viga equivalente com
    C = diag(1/(ka L), cs, cs, 1/(kr L), 1/(kb L), 1/(kb L)) — rotação na ponta = M/kb, alongamento = N/ka e
    rigidez lateral com as pontas sem girar = kt: L·cs = 1/kt − L²/(12 kb) (≥ 0)"""
    if geo.L < 1e-9:
        lam = _eixos(np.asarray(eixo, float) / np.linalg.norm(eixo))
        L6 = np.zeros((6, 6)); L6[:3, :3] = lam; L6[3:, 3:] = lam
        Kbb = L6.T @ np.diag([ka, kt, kt, kr, kb, kb]) @ L6
        K = np.block([[Kbb, -Kbb], [-Kbb, Kbb]])
        return K, Kbb, None
    L = geo.L
    cs = max(1.0 / kt - L * L / (12.0 * kb), 1e-15 * L) / L
    C = np.diag([1 / (ka * L), cs, cs, 1 / (kr * L), 1 / (kb * L), 1 / (kb * L)])
    K, Kbb, _ = rigidez_C(geo, C)
    return K, Kbb, C


def rigidez_C(geo: Geometria, C):
    f = np.zeros((6, 6))
    for s, w in zip(*geo.pontos()):
        H, _, _ = _H(geo, s, geo.rB)
        f += w * H.T @ C @ H
    Kbb = np.linalg.inv(f)
    R = np.eye(6); R[:3, 3:] = -S(geo.rB - geo.rA)
    K = np.block([[R.T @ Kbb @ R, -R.T @ Kbb], [-Kbb @ R, Kbb]])
    return K, Kbb, C


def engaste_distribuida(geo: Geometria, Kbb, C, q):
    """reações de engastamento (12) para carga distribuída global q (N/mm) ao longo do eixo"""
    q = np.asarray(q, float)
    dq = np.zeros(6)
    for s, w in zip(*geo.pontos()):
        H, Lam, r = _H(geo, s, geo.rB)
        ss, ww = geo.pontos(s, geo.L)
        F = q * (geo.L - s)
        M = sum(wi * np.cross(geo.ponto(si)[0] - r, q) for si, wi in zip(ss, ww))
        dq += w * H.T @ C @ (Lam @ np.concatenate([F, M]))
    RB = -Kbb @ dq
    # equilíbrio do elemento: RA + RB + ∫q = 0 ; momentos em A
    ss, ww = geo.pontos()
    Q = q * geo.L
    MQ = sum(wi * np.cross(geo.ponto(si)[0] - geo.rA, q) for si, wi in zip(ss, ww))
    FA = -Q - RB[:3]
    MA = -MQ - RB[3:] - np.cross(geo.rB - geo.rA, RB[:3])
    return np.concatenate([FA, MA, RB])


def engaste_termico(geo: Geometria, K, eps):
    """reações de engastamento (12) para deformação térmica uniforme eps (mm/mm)"""
    u = np.zeros(12)
    u[6:9] = eps * (geo.rB - geo.rA)
    return -K @ u
