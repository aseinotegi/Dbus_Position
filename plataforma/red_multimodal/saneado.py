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
"""

from __future__ import annotations

import math

SALTO_M = 300           # los trazados ferroviarios traen un punto cada ~50 m; un segmento así de largo es un salto
CERCA_M = 100           # el destino del salto vuelve a un punto por el que ya pasó el trazado
MAX_ESTACION_M = 150    # tras el corte, ninguna estación puede quedar más lejos de la vía que esto (ni empeorar)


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


def sanear(puntos, estaciones=()):
    """``puntos`` ([[lat, lon], …]) sin los desvíos que terminan en un salto hacia atrás. ``estaciones``
    ([(lat, lon)]) protegen el corte: si alguna quedaría lejos de la vía que queda, ese salto no se toca.
    Devuelve una lista nueva (o la misma si no hay nada que quitar)."""
    if len(puntos) < 3:
        return puntos
    xy, kx, lat0, lon0 = _plano(puntos)
    est = [((lon - lon0) * kx, (lat - lat0) * 110574.0) for lat, lon in estaciones]
    vivos = list(range(len(puntos)))           # índices de los vértices que se conservan, en orden

    def aceptable(nuevos):
        return all(_distancia(e, xy, nuevos) <= max(MAX_ESTACION_M, _distancia(e, xy, vivos) + 30) for e in est)

    k = 1
    while k < len(vivos):
        a, b = xy[vivos[k - 1]], xy[vivos[k]]
        if _d(a, b) < SALTO_M:
            k += 1
            continue
        candidatos = []
        # Salto atrás: el destino vuelve a un punto anterior; el desvío es lo que hay entre ese punto y el salto
        atras = [(_d(b, xy[vivos[j]]), j) for j in range(k - 1)]
        if atras and min(atras)[0] <= CERCA_M:
            candidatos.append(vivos[:min(atras)[1] + 1] + vivos[k:])
        # Salto adelante al comienzo de un desvío que termina donde empezó el salto
        m = next((j for j in range(k + 1, len(vivos)) if _d(a, xy[vivos[j]]) <= CERCA_M), None)
        if m is not None:
            while m + 1 < len(vivos) and _d(a, xy[vivos[m + 1]]) < _d(a, xy[vivos[m]]):
                m += 1
            candidatos.append(vivos[:k] + vivos[m:])
        nuevos = next((c for c in candidatos if aceptable(c)), None)
        if nuevos is not None:
            vivos, k = nuevos, max(1, min(k, len(nuevos) - 1))
        else:
            k += 1
    return puntos if len(vivos) == len(puntos) else [puntos[j] for j in vivos]
