"""Recorrido de un vehículo hasta tu parada, **siempre por el trazado de su viaje** (al estilo Uber).

El primer intento (v0.32.0, en el navegador) cortaba el trazado principal del sentido buscando el vértice más
cercano: en las líneas que pasan dos veces por la misma calle (ida y vuelta, lazos, fondos de saco) se enganchaba al
paso equivocado y dibujaba atajos. Aquí:

- Las paradas se sitúan sobre el trazado **en orden**, cada una a partir de la anterior: la parada de la vuelta no
  puede caer en el paso de ida aunque esté a 10 m.
- El vehículo solo se busca **entre la última parada por la que pasó y la siguiente** (según la hora prevista de su
  viaje): un bus de ida no se proyecta sobre la vuelta.
- Si el GPS queda lejos del trazado (más de ``MAX_DESVIO_M``), el recorrido sale de la última parada por la que pasó
  y se marca como aproximado.
"""

from __future__ import annotations

import math

from .lineas import aligerar

MAX_DESVIO_M = 400          # más lejos del trazado no se fía de la posición
HOLGURA_M = 100             # margen alrededor de la ventana entre paradas (la previsión no es exacta)
EMPATE_M = 25               # entre proyecciones casi igual de buenas, la primera en el recorrido
MAX_PUNTOS = 300


class Geometria:
    """Trazado en metros planos (proyección local), con la distancia acumulada de cada vértice."""

    def __init__(self, puntos):
        self.puntos = puntos
        lat0 = puntos[0][0]
        self.kx = math.cos(math.radians(lat0)) * 111320.0
        self.ky = 110574.0
        self.lat0, self.lon0 = lat0, puntos[0][1]
        self.xy = [self.a_xy(la, lo) for la, lo in puntos]
        self.acum = [0.0]
        for (x1, y1), (x2, y2) in zip(self.xy, self.xy[1:]):
            self.acum.append(self.acum[-1] + math.hypot(x2 - x1, y2 - y1))

    def a_xy(self, lat, lon):
        return ((lon - self.lon0) * self.kx, (lat - self.lat0) * self.ky)

    def proyectar(self, lat, lon, i0=0, i1=None):
        """[(distancia, metros, i)] de la proyección del punto sobre cada segmento i en [i0, i1)."""
        px, py = self.a_xy(lat, lon)
        n = len(self.xy) - 1
        salida = []
        for i in range(i0, min(n, n if i1 is None else i1)):
            (x1, y1), (x2, y2) = self.xy[i], self.xy[i + 1]
            dx, dy = x2 - x1, y2 - y1
            largo2 = dx * dx + dy * dy
            f = 0.0 if largo2 == 0 else max(0.0, min(1.0, ((px - x1) * dx + (py - y1) * dy) / largo2))
            salida.append((math.hypot(px - (x1 + f * dx), py - (y1 + f * dy)), self.acum[i] + f * math.sqrt(largo2), i))
        return salida

    def punto_en(self, metros):
        a = self.acum
        m = max(0.0, min(a[-1], metros))
        i = max(0, min(len(a) - 2, next((k for k in range(1, len(a)) if a[k] >= m), len(a) - 1) - 1))
        f = (m - a[i]) / (a[i + 1] - a[i]) if a[i + 1] > a[i] else 0.0
        (la1, lo1), (la2, lo2) = self.puntos[i], self.puntos[i + 1]
        return [round(la1 + (la2 - la1) * f, 6), round(lo1 + (lo2 - lo1) * f, 6)]


class Indice:
    """Viajes por id y geometría de cada patrón (se calcula una vez por red)."""

    def __init__(self, red):
        self.red = red
        self.viajes = {v['id']: (pat, v) for pat in red['patrones'] for v in pat['viajes']}
        self._geo = {}
        self._metros = {}

    def geometria(self, pat):
        if pat['id'] not in self._geo:
            puntos = self.red.get('trazados', {}).get(pat.get('trazado') or '')
            if not puntos or len(puntos) < 2:
                puntos = [[self.red['paradas'][p]['lat'], self.red['paradas'][p]['lon']] for p in pat['paradas']]
            self._geo[pat['id']] = Geometria(puntos)
        return self._geo[pat['id']]

    def metros_paradas(self, pat):
        """Metros de cada parada sobre el trazado, situándolas en orden (cada una a partir de la anterior)."""
        if pat['id'] not in self._metros:
            geo = self.geometria(pat)
            desde, previo, salida = 0, 0.0, []
            for pid in pat['paradas']:
                q = self.red['paradas'][pid]
                cand = geo.proyectar(q['lat'], q['lon'], desde)
                if not cand:
                    salida.append(max(previo, geo.acum[-1]))
                    continue
                mejor = min(c[0] for c in cand)
                dist, m, i = next(c for c in cand if c[0] <= mejor + EMPATE_M)     # el primer paso que sirve
                previo = max(previo, m)
                salida.append(previo)
                desde = i
            self._metros[pat['id']] = salida
        return self._metros[pat['id']]


def tramo(red, indice, viaje, parada, lat, lon, ahora_s, desde=None):
    """Como ``_tramo``; con ``desde`` (el viaje que hace ahora el vehículo, el anterior de su coche), el recorrido
    sigue hasta el final de ese viaje y, tras la vuelta en cabecera, desde el principio de ``viaje`` hasta la parada."""
    if not desde or desde == viaje:
        return _tramo(red, indice, viaje, parada, lat, lon, ahora_s)
    pa, pv = indice.viajes.get(desde), indice.viajes.get(viaje)
    if pa is None or pv is None:
        return None
    t1 = _tramo(red, indice, desde, pa[0]['paradas'][-1], lat, lon, ahora_s)
    if t1 is None:
        return None
    pat = pv[0]
    k = next((i for i, p in enumerate(pat['paradas']) if p == parada), None)
    if k is None:
        return None
    geo, ms = indice.geometria(pat), indice.metros_paradas(pat)
    puntos = [geo.punto_en(0)] + [p for p, a in zip(geo.puntos, geo.acum) if 0 < a < ms[k]] + [geo.punto_en(ms[k])]
    return {'puntos': aligerar(t1['puntos'] + puntos, MAX_PUNTOS), 'metros': t1['metros'] + round(ms[k]),
            'paradas': t1['paradas'] + k, 'aproximado': t1['aproximado'], 'encadenado': True, 'programado': False}


def programado(red, indice, viaje, parada, ahora_s):
    """Recorrido **según horario** (sin posición del vehículo): desde la última parada por la que debería haber
    pasado el viaje hasta ``parada``. None si el viaje no se conoce, no para ahí o ya pasó. Sin red ni cálculo nuevo:
    solo el trazado y las paradas ya indexados."""
    pv = indice.viajes.get(viaje)
    if pv is None:
        return None
    pat, v = pv
    ocurrencias = [i for i, p in enumerate(pat['paradas']) if p == parada]
    j = next((i for i, t in enumerate(v['salidas']) if t >= ahora_s), None)
    k = next((i for i in ocurrencias if j is not None and i >= j), None)
    if k is None:
        return None
    geo, ms = indice.geometria(pat), indice.metros_paradas(pat)
    m_bus = ms[j - 1] if j > 0 else ms[0]
    m_bus = min(m_bus, ms[k])
    puntos = ([geo.punto_en(m_bus)] + [p for p, a in zip(geo.puntos, geo.acum) if m_bus < a < ms[k]]
              + [geo.punto_en(ms[k])])
    return {'puntos': aligerar(puntos, MAX_PUNTOS), 'metros': round(ms[k] - m_bus),
            'paradas': max(1, k - j + 1), 'aproximado': True, 'programado': True}


def _tramo(red, indice, viaje, parada, lat, lon, ahora_s):
    """{puntos, metros, paradas, aproximado} desde el vehículo del ``viaje`` hasta ``parada``; None si ya pasó por
    ella o si el viaje no se conoce.

    Manda la **posición** del vehículo: la hora prevista solo sirve para desempatar cuando el trazado pasa dos veces
    cerca (ida y vuelta por la misma calle). Un bus retrasado respecto a su horario sigue teniendo recorrido.
    """
    pv = indice.viajes.get(viaje)
    if pv is None:
        return None
    pat, v = pv
    geo = indice.geometria(pat)
    ms = indice.metros_paradas(pat)
    ocurrencias = [i for i, p in enumerate(pat['paradas']) if p == parada]
    if not ocurrencias:
        return None
    cand = geo.proyectar(lat, lon)
    # 1) Según la hora: entre la última parada por la que debería haber pasado y la siguiente
    j = next((i for i, t in enumerate(v['salidas']) if t >= ahora_s), None)
    k = next((i for i in ocurrencias if j is not None and i >= j), None)
    mejor = None
    if k is not None:
        m_lo = ms[max(j - 2, 0)] - HOLGURA_M if j > 0 else -HOLGURA_M
        m_hi = min(ms[j] + HOLGURA_M, ms[k])
        en_ventana = [c for c in cand if m_lo <= c[1] <= m_hi]
        if en_ventana and min(en_ventana)[0] <= MAX_DESVIO_M:
            mejor = min(en_ventana)
    # 2) Si no cuadra con la hora (retraso, adelanto, sin tiempo real): donde esté sobre el trazado
    if mejor is None and cand:
        minimo = min(c[0] for c in cand)
        if minimo <= MAX_DESVIO_M:
            mejor = next(c for c in cand if c[0] <= minimo + EMPATE_M)       # el primer paso que sirve
            k = next((i for i in ocurrencias if ms[i] >= mejor[1] - EMPATE_M), None)
            if k is None:
                return None                                                    # ya pasó por tu parada
            j = next((i for i, m in enumerate(ms) if m >= mejor[1]), len(ms) - 1)
    if mejor is None:                   # GPS lejos del trazado: desde la última parada por la que pasó (según la hora)
        if k is None:
            return None
        m_bus, aproximado = (ms[j - 1] if j > 0 else ms[0]), True
    else:
        m_bus, aproximado = min(mejor[1], ms[k]), False
    puntos = ([geo.punto_en(m_bus)] + [p for p, a in zip(geo.puntos, geo.acum) if m_bus < a < ms[k]]
              + [geo.punto_en(ms[k])])
    return {'puntos': aligerar(puntos, MAX_PUNTOS), 'metros': round(ms[k] - m_bus),
            'paradas': max(1, k - (j or 0) + 1), 'aproximado': aproximado, 'programado': False}
