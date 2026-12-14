"""Modelos pequenos montados à mão (sem dados de cliente) para os testes do motor."""
import numpy as np

from piperan.modelo import Curva, Elemento, Modelo, Restricao

OD, T, E, NU = 168.275, 7.112, 2.0e5, 0.3          # 6" SCH 40
RHO = 7.833e-6                                     # kg/mm³ (aço)


def elemento(de, para, d, **kw):
    base = dict(od=OD, t=T, E=E, nu=NU, rho_tubo=RHO, material="A106 B", material_no=106)
    base.update(kw)
    return Elemento(de, para, np.array(d, float), **base)


def modelo(elementos, restricoes, origem=(0.0, 0.0, 0.0)):
    m = Modelo(elementos=elementos, restricoes=restricoes)
    m.coords = {elementos[0].de: np.array(origem, float)}
    return m


def reto(L=6000.0, n=6, restricoes=None, **kw):
    """tubo reto ao longo de X, n elementos de 10 em 10"""
    els = [elemento(10 * (i + 1), 10 * (i + 2), [L / n, 0, 0], **kw) for i in range(n)]
    return modelo(els, restricoes or [])


def em_L(T1=150.0, raio=229.0, apoio=True):
    """6 m em X, curva de 90°, 4 m em Z; ancorado nas pontas, apoio +Y com atrito no meio do 1º trecho"""
    Ts = [T1] + [0.0] * 8
    els = [elemento(10, 20, [3000, 0, 0], T=list(Ts)),
           elemento(20, 30, [3000, 0, 0], T=list(Ts), curva=Curva(raio, nos=[(28, 0), (29, "M")])),
           elemento(30, 40, [0, 0, 4000], T=list(Ts))]
    rest = [Restricao(10, "ANC"), Restricao(40, "ANC")]
    if apoio:
        rest.append(Restricao(20, "+Y", atrito=0.3))
    return modelo(els, rest)
