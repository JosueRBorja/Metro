"""Probabilidad de que una falla vuelva a ocurrir en las próximas semanas.

Modelo (predecir_dias): se cuenta en cuántos días del libro hubo al menos un aviso de la
falla. Contar días y no avisos evita que una falla que dispara diez avisos en una mañana
parezca diez veces más probable. A esa proporción se le suman 14 días ficticios con una
probabilidad base de 5 %, para no dar por segura una falla vista una sola vez.
La probabilidad de al menos un día con aviso en una semana es 1 - (1 - q)^7.

Usa todos los días del libro, incluidas las semanas que el corte deja a medias.
Se eligió comparando, con origen móvil día por día sobre el libro real, contra la media
móvil semanal de Poisson (versión anterior, que se conserva en `predecir`) y contra el
modelo ingenuo «si ocurrió en los últimos 7 días, ocurre».
"""

from itertools import accumulate
from math import exp

ALFA = 0.5
P_MIN, P_MAX = 0.02, 0.98
DIAS_BASE, Q_BASE = 14, 0.05  # días ficticios y probabilidad diaria base del ajuste
VIDA_MEDIA = 14  # días en que el peso de un día en los avisos esperados se reduce a la mitad
INICIO_BACKTEST = 14  # días mínimos de historia antes del primer corte


def limitar(p, p_min=P_MIN, p_max=P_MAX):
    """Nunca 0 ni 1: con tan poco historial ninguna certeza está justificada."""
    return min(max(p, p_min), p_max)


def tasa(conteos, alfa=ALFA):
    """Media móvil exponencial de los conteos semanales, de la más antigua a la más reciente."""
    if not conteos:
        return 0.0
    valor = float(conteos[0])
    for c in conteos[1:]:
        valor = alfa * c + (1 - alfa) * valor
    return valor


def predecir(conteos, horizonte=2, alfa=ALFA, p_min=P_MIN, p_max=P_MAX):
    """Probabilidad de al menos una ocurrencia en cada una de las próximas `horizonte` semanas.

    Con un proceso de Poisson de tasa constante la probabilidad es la misma para cada semana
    futura; se devuelve una por semana para que el contrato no cambie si mañana se agrega
    tendencia.
    """
    p = limitar(1 - exp(-tasa(conteos, alfa)), p_min, p_max)
    return [p] * horizonte


def ingenuo(conteos, p_min=P_MIN, p_max=P_MAX):
    """Modelo de referencia: si ocurrió la semana anterior, ocurre; si no, no."""
    return limitar(1.0 if conteos and conteos[-1] > 0 else 0.0, p_min, p_max)


def brier(pares):
    """Error cuadrático medio entre la probabilidad y lo que pasó (1 ocurrió, 0 no). Menor es mejor."""
    pares = list(pares)
    return sum((p - y) ** 2 for p, y in pares) / len(pares) if pares else None


def backtest(series, semanas, alfa=ALFA):
    """Esconde la última semana, predice con las anteriores y mide el acierto.

    `series` es un dict falla -> lista de conteos alineada con `semanas`.
    Devuelve la semana evaluada y el Brier del modelo y del ingenuo sobre todas las fallas.
    """
    if len(semanas) < 2 or not series:
        return dict(semana_evaluada=None, brier=None, brier_base=None)
    modelo, base = [], []
    for conteos in series.values():
        historia, real = conteos[:-1], 1 if conteos[-1] > 0 else 0
        modelo.append((predecir(historia, 1, alfa)[0], real))
        base.append((ingenuo(historia), real))
    return dict(semana_evaluada=semanas[-1], brier=round(brier(modelo), 4), brier_base=round(brier(base), 4))


def q_diaria(dias):
    """Probabilidad de que la falla tenga avisos un día cualquiera, ajustada hacia la base."""
    activos = sum(1 for c in dias if c)
    return (activos + DIAS_BASE * Q_BASE) / (len(dias) + DIAS_BASE)


def predecir_dias(dias, horizonte=2, p_min=P_MIN, p_max=P_MAX):
    """Probabilidad de al menos un aviso en cada una de las próximas `horizonte` semanas.

    `dias` son los avisos de la falla por día, del más antiguo al más reciente.
    """
    p = limitar(1 - (1 - q_diaria(dias)) ** 7, p_min, p_max)
    return [p] * horizonte


def esperados_semana(dias, vida=VIDA_MEDIA):
    """Avisos por semana al ritmo observado, con más peso para los días recientes.

    Con media simple, una falla que cambió de ritmo arrastra semanas viejas; con la
    ponderación el error medio en avisos bajó, sobre todo en las fallas que crecen.
    """
    if not dias:
        return 0.0
    pesos = [0.5 ** ((len(dias) - 1 - i) / vida) for i in range(len(dias))]
    return 7 * sum(p * c for p, c in zip(pesos, dias)) / sum(pesos)


def aciertos(pares):
    """Fracción de pronósticos que aciertan sí o no, con el corte en 50 %."""
    pares = list(pares)
    return sum((p >= 0.5) == bool(y) for p, y in pares) / len(pares) if pares else None


def backtest_dias(series, inicio=INICIO_BACKTEST):
    """Evalúa las dos semanas por separado desde cada corte con historia suficiente."""
    largo = len(next(iter(series.values()))) if series else 0
    acumuladas = [list(accumulate(map(bool, dias), initial=0)) for dias in series.values()]
    primera, segunda = [], []
    for t in range(inicio, largo - 6):
        for dias in acumuladas:
            if not dias[t]:
                continue
            q = (dias[t] + DIAS_BASE * Q_BASE) / (t + DIAS_BASE)
            probabilidad = limitar(1 - (1 - q) ** 7)
            referencia = limitar(float(dias[t] > dias[max(0, t - 7)]))
            primera.append((t, probabilidad, referencia, dias[t + 7] > dias[t]))
            if t + 14 <= largo:
                segunda.append((t, probabilidad, referencia, dias[t + 14] > dias[t + 7]))

    def metricas(filas):
        if not filas:
            return dict(brier=None, brier_base=None, aciertos=None, aciertos_base=None, pronosticos=0)
        modelo = [(p, real) for _, p, _, real in filas]
        base = [(p, real) for _, _, p, real in filas]
        return dict(brier=round(brier(modelo), 4), brier_base=round(brier(base), 4),
                    aciertos=round(aciertos(modelo), 4), aciertos_base=round(aciertos(base), 4),
                    pronosticos=len(filas))

    def por_corte(filas):
        grupos = {}
        for fila in filas:
            grupos.setdefault(fila[0], []).append(fila)
        return [dict(indice=indice, **metricas(grupo)) for indice, grupo in grupos.items()]

    return dict(**metricas(primera), cortes=por_corte(primera),
                segunda_semana=dict(**metricas(segunda), cortes=por_corte(segunda)))
