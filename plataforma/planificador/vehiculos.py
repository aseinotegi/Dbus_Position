"""Posición de los trenes para el mapa: su GPS donde lo publican y, donde no, estimada con su horario y retraso real.

- **GPS** (Renfe): última posición de cada tren en los últimos ``MAX_EDAD_GPS``; línea, destino, retraso y próxima
  estación salen de su viaje en la red con previsiones.
- **Estimada** (Euskotren): con las horas de paso previstas (horario + retraso real) se sabe entre qué dos estaciones
  va; se interpola por el trazado de la vía (si no hay trazado, en línea recta). Parado en una estación, se dibuja en ella.
  Los trazados llegan saneados desde la red (``red_multimodal.saneado``, #220): sin los tramos de vía vieja que acaban
  en un salto atrás, que metían el desvío entero entre dos estaciones seguidas.

Trabaja sobre la red del día (``red_multimodal``) y la red con previsiones de ``Servicio.con_previsiones``.
"""

from __future__ import annotations

import bisect
import math
from datetime import timedelta

from .paradas_mapa import grupo

ESQUEMAS_GPS = ('renfe',)              # esquemas PostgreSQL con posiciones de trenes
ESTIMADOS = ('euskotren',)             # operadores que se dibujan con su horario y retraso real
MAX_EDAD_GPS = timedelta(minutes=10)
ZONA = (42.9, 43.45, -2.65, -1.7)      # Gipuzkoa y alrededores (lat_min, lat_max, lon_min, lon_max)


def _xy(lat, lon, lat0):
    return lon * 111320 * math.cos(math.radians(lat0)), lat * 110540


class Geometria:
    """Trazado de un patrón en metros, con la distancia de cada estación desde el origen."""

    def __init__(self, puntos, estaciones):
        self.puntos = puntos
        lat0 = puntos[0][0]
        self.xy = [_xy(a, b, lat0) for a, b in puntos]
        self.acum = [0.0]
        for (ax, ay), (bx, by) in zip(self.xy, self.xy[1:]):
            self.acum.append(self.acum[-1] + math.hypot(bx - ax, by - ay))
        self.estaciones = []
        minimo = 0
        for lat, lon in estaciones:           # cada estación, en el punto más cercano por delante de la anterior
            px, py = _xy(lat, lon, lat0)
            k = min(range(minimo, len(self.xy)), key=lambda i: math.hypot(self.xy[i][0] - px, self.xy[i][1] - py))
            self.estaciones.append(self.acum[k])
            minimo = k

    def punto(self, d):
        d = max(0.0, min(d, self.acum[-1]))
        i = max(0, min(bisect.bisect_right(self.acum, d) - 1, len(self.puntos) - 2))
        tramo = self.acum[i + 1] - self.acum[i]
        f = (d - self.acum[i]) / tramo if tramo > 0 else 0.0
        (a1, o1), (a2, o2) = self.puntos[i], self.puntos[i + 1]
        return a1 + (a2 - a1) * f, o1 + (o2 - o1) * f


def geometria(red, pat, cache):
    clave = (pat.get('trazado'), tuple(pat['paradas']))   # el id del patrón cambia al repartir viajes
    if clave not in cache:
        estaciones = [(red['paradas'][p]['lat'], red['paradas'][p]['lon']) for p in pat['paradas']]
        puntos = red.get('trazados', {}).get(pat.get('trazado') or '') or estaciones
        cache[clave] = Geometria(puntos if len(puntos) >= 2 else estaciones, estaciones)
    return cache[clave]


def _proxima(red, pat, v, ahora_s):
    pid = _proxima_id(pat, v, ahora_s)
    return red['paradas'][pid]['nombre'] if pid else None


def _proxima_id(pat, v, ahora_s):
    for i, t in enumerate(v['llegadas']):
        if t >= ahora_s:
            return pat['paradas'][i]
    return None


PUNTOS_SIGUIENTE = 60       # el tramo hasta la siguiente estación, aligerado (va en cada refresco del mapa)


def con_siguiente(red, indice, trenes, ahora_s):
    """Añade a cada tren ``proxima_id`` y ``hacia_siguiente``: su recorrido por el trazado hasta la próxima estación
    (para pintarlo claro en el mapa; el resto de la línea va sutil). Sin viaje conocido, None."""
    from .lineas import aligerar
    from .tramos import tramo
    for t in trenes:
        pv = indice.viajes.get(t.get('viaje')) if t.get('viaje') else None
        pid = _proxima_id(pv[0], pv[1], ahora_s) if pv else None
        t['proxima_id'] = pid
        # Sin trazado propio el tramo uniría estaciones en línea recta: eso no es la vía y no se da
        con_trazado = bool(pv and len(red.get('trazados', {}).get(pv[0].get('trazado') or '') or []) > 1)
        tr = tramo(red, indice, t['viaje'], pid, t['lat'], t['lon'], ahora_s) if pid and con_trazado else None
        t['hacia_siguiente'] = aligerar(tr['puntos'], PUNTOS_SIGUIENTE) if tr else None
    return trenes


def edad_prevision(v, ahora):
    """Segundos desde el último dato de la previsión del viaje ``v`` (#537 D); None sin tiempo real o sin ``ahora``."""
    if not v or not v.get('tiempo_real') or v.get('dato_ts') is None or ahora is None:
        return None
    return max(0, round(ahora.timestamp() - v['dato_ts']))


def estimados(red, ahora_s, cache, operadores=ESTIMADOS, incoherentes=None, ahora=None):
    """Trenes de ``operadores`` en marcha ahora, con posición estimada por sus horas de paso (previstas si las hay).
    Un viaje con llegadas y salidas de distinta longitud (o vacías) se salta y se anota en ``incoherentes``."""
    salida = []
    for pat in red['patrones']:
        if pat['operador'] not in operadores:
            continue
        for v in pat['viajes']:
            lleg, sal = v['llegadas'], v['salidas']
            if len(lleg) != len(sal) or not sal:
                if incoherentes is not None:
                    incoherentes.append((pat['operador'], v['id']))
                continue
            if not sal[0] <= ahora_s <= lleg[-1]:
                continue
            geo = geometria(red, pat, cache)
            i = bisect.bisect_right(lleg, ahora_s) - 1          # última estación a la que ha llegado
            if i >= len(lleg) - 1 or (i < len(sal) - 1 and ahora_s <= sal[i]):
                d = geo.estaciones[i]                          # parado en la estación (o recién llegado a la última)
            else:
                tramo = lleg[i + 1] - sal[i]
                f = (ahora_s - sal[i]) / tramo if tramo > 0 else 0.0
                d = geo.estaciones[i] + (geo.estaciones[i + 1] - geo.estaciones[i]) * min(1.0, max(0.0, f))
            lat, lon = geo.punto(d)
            salida.append({'id': v['id'], 'viaje': v['id'], 'grupo': grupo(pat['operador']), 'operador': pat['operador'],
                           'linea': pat['linea'], 'destino': pat['destino'], 'lat': round(lat, 6),
                           'lon': round(lon, 6), 'fuente': 'estimada', 'tiempo_real': bool(v.get('tiempo_real')),
                           'retraso_s': v.get('retraso_s'), 'edad_prevision_s': edad_prevision(v, ahora),
                           'proxima': _proxima(red, pat, v, ahora_s)})
    return salida


def leer_gps(con, ahora, esquemas=ESQUEMAS_GPS):
    """[(esquema, vehículo, viaje, lat, lon, gps_utc)] de la última posición reciente de cada vehículo."""
    filas = []
    for esquema in esquemas:
        filas += [(esquema, *f) for f in con.execute(f'''SELECT DISTINCT ON (vehiculo_id) vehiculo_id, viaje_id,
                lat, lon, gps_utc FROM {esquema}.posiciones
            WHERE gps_utc > %s AND gps_utc <= %s AND lat IS NOT NULL
            ORDER BY vehiculo_id, gps_utc DESC''', (ahora - MAX_EDAD_GPS, ahora + timedelta(minutes=2)))]
    return filas


def con_gps(red, filas, ahora, ahora_s):
    """Trenes con GPS: su posición y, si su viaje está en la red, línea, destino, retraso y próxima estación."""
    viajes = {v['id']: (pat, v) for pat in red['patrones'] for v in pat['viajes']}
    la0, la1, lo0, lo1 = ZONA
    salida = []
    for esquema, vehiculo, viaje, lat, lon, gps in filas:
        if not (la0 <= lat <= la1 and lo0 <= lon <= lo1):
            continue
        pat, v = viajes.get(viaje, (None, None))
        salida.append({'id': f'{esquema}:{vehiculo}', 'viaje': v['id'] if v else None,
                       'grupo': grupo(pat['operador'] if pat else esquema),
                       'operador': pat['operador'] if pat else esquema,
                       'linea': pat['linea'] if pat else None, 'destino': pat['destino'] if pat else None,
                       'lat': round(lat, 6), 'lon': round(lon, 6), 'fuente': 'gps',
                       'tiempo_real': bool(v and v.get('tiempo_real')), 'retraso_s': v.get('retraso_s') if v else None,
                       'proxima': _proxima(red, pat, v, ahora_s) if pat else None,
                       'edad_s': round((ahora - gps).total_seconds()),          # del GPS
                       'edad_prevision_s': edad_prevision(v, ahora)})           # de la hora prevista (#537 D)
    return salida
