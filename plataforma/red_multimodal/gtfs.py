"""Lectura tolerante de GTFS de cualquier operador para la red multimodal.

Cada operador publica a su manera: Renfe rellena campos y cabeceras con espacios, Media Distancia escribe horas sin
cero inicial («8:30:00»), Euskotren distingue estaciones (``location_type`` 1) de andenes. Aquí se normaliza todo.
"""

from __future__ import annotations

import csv
import io
import zipfile
from datetime import date, timedelta
from pathlib import Path

from ..red_de_transporte import festivos

MEDIANOCHE_AL_FINAL_S = 60     # con ``medianoche_al_final``: arranque antes de las 00:01 = 24:00 del día de servicio

DIAS = ('monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday', 'sunday')
MODOS = {0: 'tranvía', 1: 'metro', 2: 'tren', 3: 'bus', 4: 'barco', 5: 'teleférico', 6: 'teleférico', 7: 'funicular',
         11: 'trolebús', 12: 'monorraíl'}


def filas(zf, nombre):
    """Filas como diccionarios con claves y valores sin espacios sobrantes. Vacío si el fichero no existe."""
    if nombre not in zf.namelist():
        return
    with zf.open(nombre) as f:
        lector = csv.reader(io.TextIOWrapper(f, 'utf-8-sig', newline=''))
        cabecera = [c.strip() for c in next(lector, [])]
        for fila in lector:
            if fila:
                yield {c: (v.strip() if v else '') for c, v in zip(cabecera, fila)}


def segundos(hora):
    """'8:30:00' o '25:10:00' -> segundos desde la medianoche del día de servicio; None si vacía."""
    if not hora:
        return None
    h, m, s = hora.split(':')
    return int(h) * 3600 + int(m) * 60 + int(s)


def calendario(zf):
    """(calendario, excepciones) de calendar.txt y calendar_dates.txt, en la forma de ``festivos.servicios_del_dia``."""
    cal = {c['service_id']: (''.join('1' if c.get(d) == '1' else '0' for d in DIAS), c.get('start_date', ''),
                             c.get('end_date', ''))
           for c in filas(zf, 'calendar.txt') if c.get('service_id')}
    excepciones = {}
    for c in filas(zf, 'calendar_dates.txt'):
        if c.get('date'):
            mas, menos = excepciones.setdefault(c['date'], ([], []))
            if c.get('exception_type') == '1':
                mas.append(c.get('service_id'))
            elif c.get('exception_type') == '2':
                menos.append(c.get('service_id'))
    return cal, excepciones


def servicio_del_dia(zf, dia: date):
    """(service_id que circulan ``dia``, estimado): la regla común de ``festivos`` (#494)."""
    return festivos.servicios_del_dia(*calendario(zf), dia)


def servicios_activos(zf, dia: date):
    """service_id que circulan ``dia`` según calendar.txt y calendar_dates.txt (y los festivos, #494)."""
    return servicio_del_dia(zf, dia)[0]


def servicio_estimado(ruta_zip, dia: date):
    """``'festivo'`` si ``dia`` se lee con el servicio de domingo porque el operador no marca ese festivo; si no, None."""
    with zipfile.ZipFile(ruta_zip) as zf:
        return servicio_del_dia(zf, dia)[1]


def ultimo_por_carpeta(raiz):
    """{carpeta: (servicio, ruta_zip)} con el GTFS más reciente de cada carpeta de Moveuskadi.

    Estructura que dejan los recolectores: <raiz>/<servicio>/red/gtfs/<carpeta>/<AAAAMMDD>-<hash>.zip
    """
    salida = {}
    for z in sorted(Path(raiz).glob('*/red/gtfs/*/*.zip')):
        salida[z.parent.name] = (z.parents[3].name, z)          # orden por nombre = orden por fecha
    return salida


def leer_trazados(ruta_zip, ids):
    """{shape_id: [[lat, lon], …]} de los trazados pedidos (para dibujar los tramos por la calle)."""
    if not ids:
        return {}
    puntos = {}
    with zipfile.ZipFile(ruta_zip) as zf:
        for p in filas(zf, 'shapes.txt'):
            sid = p.get('shape_id')
            if sid in ids:
                try:
                    puntos.setdefault(sid, []).append((int(float(p['shape_pt_sequence'])), float(p['shape_pt_lat']),
                                                       float(p['shape_pt_lon'])))
                except (KeyError, ValueError):
                    continue
    return {sid: [[round(a, 5), round(b, 5)] for _n, a, b in sorted(v)] for sid, v in puntos.items()}


def leer(ruta_zip, dia: date, dentro, medianoche_al_final=False, lineas=None):
    """Viajes que circulan ``dia`` (incluidos los nocturnos del día anterior que pasan de las 24:00).

    ``medianoche_al_final``: el feed escribe «00:00» en vez de «24:00» los viajes que arrancan a medianoche al final
    de su día de servicio (Dbus, #479); los que arrancan antes de las 00:01 se leen 24 h más tarde.

    ``dentro(lat, lon)`` decide qué paradas pertenecen a la zona. Devuelve
    (paradas, rutas, viajes): paradas {stop_id: {...}}, rutas {route_id: {...}},
    viajes [{'trip_id', 'route_id', 'destino', 'paradas': [stop_id], 'llegadas': [s], 'salidas': [s]}].

    ``lineas`` (opcional, un dict): se llena con {stop_id: {route_id}} de las paradas de la zona por las que pasa
    algún viaje del feed, circule o no ``dia`` (#520: la ficha de una parada sin servicio ese día sigue sabiendo
    qué líneas tiene). Sale de la misma lectura de ``stop_times.txt``.
    """
    with zipfile.ZipFile(ruta_zip) as zf:
        paradas = {}
        for p in filas(zf, 'stops.txt'):
            if p.get('location_type', '') not in ('', '0') or not p.get('stop_lat') or not p.get('stop_lon'):
                continue                                       # estaciones, vestíbulos, accesos: no se sube ahí
            lat, lon = float(p['stop_lat']), float(p['stop_lon'])
            if dentro(lat, lon):
                paradas[p['stop_id']] = {'nombre': p.get('stop_name', ''), 'lat': lat, 'lon': lon,
                                         'estacion': p.get('parent_station') or None}
        rutas = {}
        for r in filas(zf, 'routes.txt'):
            try:
                tipo = int(r.get('route_type') or 3)
            except ValueError:
                tipo = 3
            tipo = tipo if tipo < 100 else {1: 2, 4: 3, 7: 3, 9: 0, 13: 6, 14: 7}.get(tipo // 100, 3)  # tipos extendidos
            rutas[r['route_id']] = {'linea': r.get('route_short_name') or r.get('route_long_name') or r['route_id'],
                                    'nombre': r.get('route_long_name', ''), 'modo': MODOS.get(tipo, 'bus'),
                                    'color': r.get('route_color') or None}
        cal = calendario(zf)
        hoy = festivos.servicios_del_dia(*cal, dia)[0]
        ayer = festivos.servicios_del_dia(*cal, dia - timedelta(days=1))[0]
        viajes, ruta_de = {}, {}
        for t in filas(zf, 'trips.txt'):
            sid = t.get('service_id')
            if lineas is not None and t.get('route_id'):
                ruta_de[t['trip_id']] = t['route_id']
            if sid in hoy or sid in ayer:
                viajes[t['trip_id']] = {'route_id': t.get('route_id'), 'destino': t.get('trip_headsign', ''),
                                        'hoy': sid in hoy, 'ayer': sid in ayer, 'paradas': [],
                                        'shape': t.get('shape_id') or None}
        for st in filas(zf, 'stop_times.txt'):
            if lineas is not None and st.get('stop_id') in paradas and (r := ruta_de.get(st.get('trip_id'))):
                lineas.setdefault(st['stop_id'], set()).add(r)
            v = viajes.get(st.get('trip_id'))
            if v is None:
                continue
            llegada = segundos(st.get('arrival_time')) if st.get('arrival_time') else None
            salida = segundos(st.get('departure_time')) if st.get('departure_time') else None
            if llegada is None and salida is None:
                continue                                       # parada sin hora (se interpolaría): se omite
            v['paradas'].append((int(float(st.get('stop_sequence') or 0)), st['stop_id'],
                                 llegada if llegada is not None else salida, salida if salida is not None else llegada,
                                 st.get('pickup_type', '0') != '1', st.get('drop_off_type', '0') != '1'))
    salida = []
    for trip_id, v in viajes.items():
        secuencia = sorted(v['paradas'])
        if medianoche_al_final and secuencia and secuencia[0][3] < MEDIANOCHE_AL_FINAL_S:
            secuencia = [(n, sid, ll + 86400, sa + 86400, sube, baja) for n, sid, ll, sa, sube, baja in secuencia]
        for desfase, vale in ((0, v['hoy']), (-86400, v['ayer'])):
            if not vale or (desfase and (not secuencia or secuencia[-1][3] < 86400)):
                continue                                       # del día anterior solo lo que pasa de las 24:00
            tramo = [s for s in secuencia if s[1] in paradas]  # solo la parte dentro de la zona
            if len(tramo) < 2:
                continue
            salida.append({'trip_id': trip_id if not desfase else trip_id + '@ayer', 'route_id': v['route_id'],
                           'shape': v['shape'],
                           'destino': v['destino'], 'paradas': [s[1] for s in tramo],
                           'llegadas': [s[2] + desfase for s in tramo], 'salidas': [s[3] + desfase for s in tramo],
                           'sube': [s[4] for s in tramo], 'baja': [s[5] for s in tramo]})
    return paradas, rutas, salida
