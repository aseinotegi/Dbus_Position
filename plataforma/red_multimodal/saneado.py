"""Saneado de trazados GTFS: quita los desvíos que acaban en un salto hacia atrás (#220).

Algunos trazados de Euskotren llevan, pegado, un tramo de vía antigua: el trazado sigue por la vía vieja (el túnel de
Aiete hacia Amara, la antigua entrada a Pasaia), y al acabar ese tramo **salta en línea recta 1,8–2,4 km hacia atrás**
hasta el punto donde se separaba y sigue por la vía nueva. Quien recorra el trazado de una estación a la siguiente
mete el desvío entero (Lugaritz→Bentaberri salía de 5,2 km en vez de 1,3) y los trenes estimados se dibujaban hasta
600 m fuera de la vía.

En sentido contrario el desvío va al revés: el trazado salta **hacia delante** al comienzo de la vía vieja, la recorre
y vuelve al punto de donde saltó.

Un salto así se reconoce por su forma: un segmento mucho más largo que la separación normal de los puntos
(``SALTO_M``) cuyo destino cae sobre un punto anterior del propio trazado, o cuyo origen vuelve a aparecer más adelante
(a menos de ``CERCA_M``). Lo que queda entre las dos pasadas por el mismo sitio es el desvío y se
quita, siempre que ninguna estación de las líneas que usan el trazado se quede lejos de lo que queda (``MAX_ESTACION_M``): una línea circular cerrada con un segmento largo no pierde su vuelta.

**Espuelas y quiebros en los trazados de tren (#240).** Quitado el desvío grande queda otro más pequeño: en Amara los
trazados de E1, T1 y FCC saltan 130–160 m a la playa de vías vieja (al este de la estación) y vuelven por ella, y en
Herrera dos puntos van 20 m hacia atrás. Un tren estimado que pasa por ahí retrocede hasta 110 m entre dos refrescos
del mapa, y ``/api/plan/tramo`` puede engancharse a la vuelta (#245). Se quitan en dos pasos, con la misma protección
de las estaciones:

- **Espuela**: el mismo corte que el desvío grande pero corto: un segmento de ``ESPUELA_M`` o más que sale y vuelve a
  menos de ``CERCA_ESPUELA_M`` de donde salió en no más de ``ESPUELA_MAX_M``. Si hay dos cortes posibles se queda el
  que menos puntos quita (en Zaldibar, un punto suelto 170 m atrás; el otro corte se llevaba 300 m de vía buena), y
  ninguna estación se aleja de la vía más de ``ESTACION_ESPUELA_M`` (en Amara, otro corte se llevaba la estación).
- **Quiebro**: una vía de tren no gira más de unos grados entre dos puntos seguidos; un vértice donde el trazado da la
  vuelta (más de ``GIRO_MAX_GRADOS``) se quita, uno tras otro, hasta que no queda ninguno.

Solo en trazados que usan únicamente trenes o metros (``ferrocarril``): un autobús sí da la vuelta en una rotonda o
rodea una manzana, y un tranvía tiene su lazo de cabecera.
"""

from __future__ import annotations

import math

SALTO_M = 300           # los trazados ferroviarios traen un punto cada ~50 m; un segmento así de largo es un salto
CERCA_M = 100           # el destino del salto vuelve a un punto por el que ya pasó el trazado
MAX_ESTACION_M = 150    # tras el corte, ninguna estación puede quedar más lejos de la vía que esto (ni empeorar)
# Solo en trenes (#240):
ESPUELA_M = 100         # un segmento de dos separaciones normales que sale a una vía de al lado…
CERCA_ESPUELA_M = 70    # …y vuelve a menos de esto de donde salió…
ESPUELA_MAX_M = 600     # …recorriendo como mucho esto
GIRO_MAX_GRADOS = 90    # entre dos segmentos seguidos una vía gira ~20° (radio 150 m, un punto cada 50 m): más es volver
ESTACION_ESPUELA_M = 15  # estos cortes son pequeños: ninguna estación se aleja de la vía más que esto


def _plano(puntos):
    lat0 = puntos[0][0]
    kx = math.cos(math.radians(lat0)) * 111320.0
    return [((lon - puntos[0][1]) * kx, (lat - lat0) * 110574.0) for lat, lon in puntos], kx, lat0, puntos[0][1]


def _d(p, q):
    return math.hypot(p[0] - q[0], p[1] - q[1])


def _dist_seg(p, a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]
    largo2 = dx * dx + dy * dy
    f = 0.0 if largo2 == 0 else max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / largo2))
    return math.hypot(p[0] - a[0] - f * dx, p[1] - a[1] - f * dy)


def _distancia(p, xy, indices):
    """Distancia de ``p`` a la polilínea formada por los vértices ``indices`` (en orden) de ``xy``."""
    if len(indices) == 1:
        return math.hypot(p[0] - xy[indices[0]][0], p[1] - xy[indices[0]][1])
    return min(_dist_seg(p, xy[a], xy[b]) for a, b in zip(indices, indices[1:]))


def _cerca(p, xy, indices, limite):
    """¿Está ``p`` a ``limite`` metros o menos de la polilínea ``indices``? (para en el primer segmento que lo está)."""
    if len(indices) == 1:
        return math.hypot(p[0] - xy[indices[0]][0], p[1] - xy[indices[0]][1]) <= limite
    return any(_dist_seg(p, xy[a], xy[b]) <= limite for a, b in zip(indices, indices[1:]))


def _vuelta(p, q, r):
    """¿El trazado da la vuelta en ``q`` (giro de más de ``GIRO_MAX_GRADOS`` entre p→q y q→r)?"""
    ux, uy, vx, vy = q[0] - p[0], q[1] - p[1], r[0] - q[0], r[1] - q[1]
    nu, nv = math.hypot(ux, uy), math.hypot(vx, vy)
    if nu == 0 or nv == 0:
        return False
    return (ux * vx + uy * vy) / (nu * nv) < math.cos(math.radians(GIRO_MAX_GRADOS))


def _sin_quiebros(xy, vivos, est):
    """Quita los vértices donde el trazado da la vuelta, uno a uno (al quitar uno se revisa el anterior: una espuela
    de varios puntos se deshace entera). Si el siguiente también da la vuelta (un punto suelto fuera de su sitio), se
    quita el que deja menos vueltas alrededor. Ninguna estación se aleja más de ``ESTACION_ESPUELA_M`` del trazado de
    partida (el margen no se acumula paso a paso). Al quitar un vértice solo cambian sus dos segmentos: la distancia
    de una estación se recalcula entera solo si su punto más cercano estaba en ellos."""
    actual = limite = None

    def vuelta(lista, i):
        return 0 < i < len(lista) - 1 and _vuelta(xy[lista[i - 1]], xy[lista[i]], xy[lista[i + 1]])

    def sin(i):                                # (vueltas que quedan junto al hueco, lista sin el vértice i)
        nuevos = vivos[:i] + vivos[i + 1:]
        return vuelta(nuevos, i - 1) + vuelta(nuevos, i), i, nuevos

    k = 1
    while k < len(vivos) - 1:
        if not vuelta(vivos, k):
            k += 1
            continue
        if actual is None:                     # la mayoría de los trazados no tiene ninguno: solo entonces se mide
            actual = [_distancia(e, xy, vivos) for e in est]
            limite = [d + ESTACION_ESPUELA_M for d in actual]
        _, quitado, nuevos = min([sin(k)] + ([sin(k + 1)] if vuelta(vivos, k + 1) else []), key=lambda c: c[:2])
        a, b, c = xy[vivos[quitado - 1]], xy[vivos[quitado]], xy[vivos[quitado + 1]]
        distancias = []
        for e, d in zip(est, actual):
            if min(_dist_seg(e, a, b), _dist_seg(e, b, c)) <= d + 1e-6:     # su punto más cercano desaparece
                distancias.append(_distancia(e, xy, nuevos))
            else:
                distancias.append(min(d, _dist_seg(e, a, c)))
        if all(n <= lim for n, lim in zip(distancias, limite)):
            vivos, actual, k = nuevos, distancias, max(1, k - 1)
        else:
            k += 1
    return vivos


def _sin_saltos(xy, vivos, aceptable, salto, cerca, max_m=None):
    """Quita los desvíos que empiezan o acaban en un segmento de ``salto`` metros o más. Sin ``max_m`` (los grandes,
    de cualquier trazado) se queda el primer corte aceptable; con ``max_m`` (las espuelas de tren, como mucho de esos
    metros) el que menos puntos quita."""
    k = 1
    while k < len(vivos):
        a, b = xy[vivos[k - 1]], xy[vivos[k]]
        if _d(a, b) < salto:
            k += 1
            continue
        candidatos = []
        # Salto atrás: el destino vuelve a un punto anterior; el desvío es lo que hay entre ese punto y el salto
        desde, recorrido = k - 1, 0.0
        while desde > 0 and (max_m is None or recorrido <= max_m):
            recorrido += _d(xy[vivos[desde - 1]], xy[vivos[desde]])
            desde -= 1
        atras = [(_d(b, xy[vivos[j]]), j) for j in range(desde, k - 1)]
        if atras and min(atras)[0] <= cerca:
            candidatos.append(vivos[:min(atras)[1] + 1] + vivos[k:])
        # Salto adelante al comienzo de un desvío que termina donde empezó el salto
        hasta, recorrido = k + 1, 0.0
        while hasta < len(vivos) and (max_m is None or recorrido <= max_m):
            recorrido += _d(xy[vivos[hasta - 1]], xy[vivos[hasta]])
            hasta += 1
        m = next((j for j in range(k + 1, hasta) if _d(a, xy[vivos[j]]) <= cerca), None)
        if m is not None:
            while m + 1 < len(vivos) and _d(a, xy[vivos[m + 1]]) < _d(a, xy[vivos[m]]):
                m += 1
            candidatos.append(vivos[:k] + vivos[m:])
        if max_m is not None:              # el corte que menos puntos quita (un punto suelto antes que la vía buena)
            candidatos.sort(key=len, reverse=True)
        nuevos = next((c for c in candidatos if aceptable(c, vivos)), None)
        if nuevos is not None:
            vivos, k = nuevos, max(1, min(k, len(nuevos) - 1))
        else:
            k += 1
    return vivos


def sanear(puntos, estaciones=(), ferrocarril=False):
    """``puntos`` ([[lat, lon], …]) sin los desvíos que terminan en un salto hacia atrás y, si es un trazado de tren
    (``ferrocarril``), sin espuelas ni vértices donde da la vuelta. ``estaciones`` ([(lat, lon)]) protegen el corte: si
    alguna quedaría lejos de la vía que queda, ese corte no se hace.
    Devuelve una lista nueva (o la misma si no hay nada que quitar)."""
    if len(puntos) < 3:
        return puntos
    xy, kx, lat0, lon0 = _plano(puntos)
    est = [((lon - lon0) * kx, (lat - lat0) * 110574.0) for lat, lon in estaciones]

    def aceptable(nuevos, actuales):
        # Cada estación a menos de MAX_ESTACION_M de lo que queda, o sin empeorar más de 30 m. Basta con encontrar un
        # segmento cerca (casi todas lo tienen): la distancia exacta solo se mide para las que no.
        return all(_cerca(e, xy, nuevos, MAX_ESTACION_M)
                   or _distancia(e, xy, nuevos) <= _distancia(e, xy, actuales) + 30 for e in est)

    vivos = _sin_saltos(xy, list(range(len(puntos))), aceptable, SALTO_M, CERCA_M)
    base = {}

    def sin_alejar(nuevos, actuales):          # respecto al trazado antes de las espuelas: el margen no se acumula
        if not base:
            base.update((i, _distancia(e, xy, vivos)) for i, e in enumerate(est))
        return all(_distancia(e, xy, nuevos) <= base[i] + ESTACION_ESPUELA_M for i, e in enumerate(est))

    if ferrocarril:
        vivos = _sin_saltos(xy, vivos, sin_alejar, ESPUELA_M, CERCA_ESPUELA_M, ESPUELA_MAX_M)
        vivos = _sin_quiebros(xy, vivos, est)
    return puntos if len(vivos) == len(puntos) else [puntos[j] for j in vivos]
