"""Del histórico de posiciones a pasos por parada y tiempos por tramo.

Para cada viaje:
1. Se toman sus posiciones GPS distintas (de cualquier fuente) en orden de hora.
2. Se sitúan sobre el recorrido del viaje (metros desde el origen). Se descartan los retrocesos.
3. El paso por cada parada se interpola entre los dos puntos GPS que la rodean, siempre que estén
   separados por menos de ``MAX_HUECO_S``. Con un GPS cada ~2 min el error típico es de decenas de segundos.
4. El tiempo de tramo es la diferencia entre los pasos por dos paradas consecutivas del mismo viaje.

El modelo guarda, por trazado y tramo, la mediana, p25, p75 y número de muestras por tipo de día y hora.
"""

from __future__ import annotations

import json
import math
from collections import defaultdict
from datetime import datetime, timedelta, timezone

from plataforma.ingesta.moveuskadi import iso
from ..prediccion.tiempos_de_tramo import clave_franja

MAX_HUECO_S = 330          # dos lotes de publicación (2 min) y un margen
MAX_DESVIO_M = 120         # punto demasiado lejos del recorrido: no se usa
MAX_TRAMO_S = 1800
VERSION_MODELO = 2          # 2: tramos por par de paradas ('A>B'), válido para todas las variantes de un trazado


def tramo_clave(parada_a, parada_b):
    """Clave de un tramo en el modelo: la misma en todas las variantes (paradas) de un trazado."""
    return f'{parada_a}>{parada_b}'


def parse_t(texto):
    return datetime.fromisoformat(texto.replace('Z', '+00:00')).astimezone(timezone.utc) if texto else None


def _pct(valores, q):
    s = sorted(valores)
    k = (len(s) - 1) * q
    lo, hi = math.floor(k), math.ceil(k)
    return s[lo] + (s[hi] - s[lo]) * (k - lo)


def cargar_viajes(con, desde_utc=None, lineas=None):
    """{viaje_id: {'linea', 'vehiculo', 'puntos': [(gps, lat, lon, parada_ref)]}} sin duplicados de hora."""
    sql = 'SELECT viaje_id, linea, vehiculo_id, gps_utc, lat, lon, parada_ref FROM posiciones WHERE viaje_id IS NOT NULL'
    args = []
    if desde_utc:
        sql += ' AND gps_utc >= ?'
        args.append(iso(desde_utc))
    if lineas:
        sql += f' AND linea IN ({",".join("?" * len(lineas))})'
        args.extend(lineas)
    viajes = {}
    for viaje, linea, veh, gps, lat, lon, parada in con.execute(sql + ' ORDER BY viaje_id, gps_utc', args):
        v = viajes.setdefault(viaje, {'linea': linea, 'vehiculo': veh, 'puntos': {}})
        v['puntos'].setdefault(gps, (parse_t(gps), lat, lon, parada))
    for v in viajes.values():
        v['puntos'] = sorted(v['puntos'].values())
    return viajes


def pasos_de_viaje(gtfs, viaje_id, puntos):
    """[(indice_parada, stop_id, instante_utc)] interpolados, y la lista de puntos situados.

    Cada punto es ``(gps_utc, lat, lon, parada_ref, ...)``; lo que siga a los cuatro primeros campos (p. ej. la
    hora de recepción) se conserva en ``situados``: ``[(gps_utc, metros, punto_original)]``.
    """
    info = gtfs.viaje(viaje_id)
    rec = gtfs.recorrido_de_viaje(viaje_id) if info and info['shape'] else None
    if not rec or len(rec.paradas) < 2:
        return [], []
    situados = []
    for punto in puntos:
        t, lat, lon, parada = punto[:4]
        if lat is None or lon is None:
            continue
        m, _rumbo, dist = rec.situar(lat, lon, parada)
        if dist > MAX_DESVIO_M:
            continue
        if situados and m < situados[-1][1] - 50:
            continue                     # retroceso (ruido o salto a otra parte del recorrido)
        situados.append((t, max(m, situados[-1][1]) if situados else m, punto))
    pasos = []
    for (t1, m1, _), (t2, m2, _) in zip(situados, situados[1:]):
        hueco = (t2 - t1).total_seconds()
        if hueco <= 0 or hueco > MAX_HUECO_S or m2 <= m1:
            continue
        for idx, (sid, d) in enumerate(rec.paradas):
            if m1 <= d < m2:
                pasos.append((idx, sid, t1 + timedelta(seconds=hueco * (d - m1) / (m2 - m1))))
    return pasos, situados


def construir(con, gtfs, dias=28, lineas=None, ahora=None):
    """Devuelve (modelo, pasos_por_viaje). ``pasos_por_viaje``: {viaje: [(idx, stop, t)]}."""
    ahora = ahora or datetime.now(timezone.utc)
    viajes = cargar_viajes(con, ahora - timedelta(days=dias), lineas)
    pasos_por_viaje = calcular_pasos(gtfs, viajes)
    return modelo_desde_pasos(gtfs, viajes, pasos_por_viaje, ahora, dias), pasos_por_viaje


def calcular_pasos(gtfs, viajes):
    """{clave: [(idx, stop, t)]} de los viajes con algún paso. ``v['trip']`` (si existe) es el trip_id del GTFS;
    si no, la propia clave (el histórico SQLite usa el trip_id como clave)."""
    salida = {}
    for clave, v in viajes.items():
        pasos, _ = pasos_de_viaje(gtfs, v.get('trip', clave), v['puntos'])
        if pasos:
            salida[clave] = pasos
    return salida


def modelo_desde_pasos(gtfs, viajes, pasos_por_viaje, ahora=None, dias=None):
    """Medianas por trazado, tramo, tipo de día y hora a partir de los pasos ya calculados."""
    ahora = ahora or datetime.now(timezone.utc)
    muestras = defaultdict(lambda: defaultdict(list))   # shape -> 'parada>parada' -> [(clave_franja, segundos)]
    desde = hasta = None
    total_pasos = 0
    for clave, pasos in pasos_por_viaje.items():
        v = viajes[clave]
        total_pasos += len(pasos)
        shape = gtfs.viaje(v.get('trip', clave))['shape']
        for (i1, s1, t1), (i2, s2, t2) in zip(pasos, pasos[1:]):
            dur = (t2 - t1).total_seconds()
            if i2 == i1 + 1 and 0 < dur < MAX_TRAMO_S:
                muestras[shape][tramo_clave(s1, s2)].append((clave_franja(t1.astimezone()), dur))
        t0, t1 = v['puntos'][0][0], v['puntos'][-1][0]
        desde = t0 if desde is None or t0 < desde else desde
        hasta = t1 if hasta is None or t1 > hasta else hasta
    tramos = {}
    for shape, por_tramo in muestras.items():
        for tramo, lista in por_tramo.items():
            grupos = defaultdict(list)
            for clave, dur in lista:
                grupos[clave].append(dur)
            fila = {k: [round(_pct(vs, .5), 1), round(_pct(vs, .25), 1), round(_pct(vs, .75), 1), len(vs)]
                    for k, vs in grupos.items()}
            todos = [d for _, d in lista]
            fila['*'] = [round(_pct(todos, .5), 1), round(_pct(todos, .25), 1), round(_pct(todos, .75), 1), len(todos)]
            tramos.setdefault(shape, {})[tramo] = fila
    modelo = {'version': VERSION_MODELO, 'generado_utc': iso(ahora), 'dias': dias,
              'desde': iso(desde), 'hasta': iso(hasta), 'viajes': len(pasos_por_viaje), 'pasos': total_pasos,
              'tramos': tramos}
    return modelo


def guardar_modelo(modelo, ruta):
    tmp = ruta.with_suffix('.tmp')
    tmp.write_text(json.dumps(modelo, ensure_ascii=False), encoding='utf-8')
    tmp.replace(ruta)
