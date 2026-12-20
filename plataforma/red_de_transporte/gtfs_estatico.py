"""GTFS estático de Dbus: descarga con caché y extracción de viajes, trazados y paradas.

El resumen derivado se guarda en ``datos/gtfs_resumen-<líneas>.json`` para no volver a
recorrer ``stop_times.txt`` (unos 28 MB) en cada arranque.
"""

from __future__ import annotations

import csv
import io
import json
import time
import zipfile
from collections import Counter, defaultdict
from pathlib import Path

from datetime import datetime, timedelta

from ..ingesta.moveuskadi import ErrorFuente, descargar
from . import festivos
from .recorrido import Recorrido

# Dbus escribe «00:00:00», no «24:00:00», los viajes que arrancan a medianoche al final de su día de servicio (el 9
# a Okendo de las 00:00 del sábado circula el sábado por la noche; el domingo no lo tiene). Ningún otro viaje de Dbus
# arranca entre las 00:00 y las 05:00 salvo los búhos, que lo hacen de 00:05 en adelante (GTFS del 19/12/2026, #479).
MEDIANOCHE_AL_FINAL_S = 60

VERSION_RESUMEN = 4      # 4: paradas del trazado = su variante más común + todas sus paradas


def _leer_csv(zf, nombre):
    with zf.open(nombre) as raw:
        yield from csv.DictReader(io.TextIOWrapper(raw, encoding='utf-8-sig', newline=''))


def obtener_zip(carpeta, url, nombre, max_horas=24, descargar_si_falta=True, timeout=60):
    """Devuelve (ruta_zip | None, mensaje). Reutiliza la caché si es reciente o si la red falla."""
    carpeta = Path(carpeta)
    carpeta.mkdir(parents=True, exist_ok=True)
    ruta = carpeta / nombre
    edad_h = (time.time() - ruta.stat().st_mtime) / 3600 if ruta.exists() else None
    if edad_h is not None and edad_h < max_horas:
        return ruta, f'GTFS estático en caché ({edad_h:.1f} h)'
    if not descargar_si_falta:
        return (ruta, 'GTFS estático en caché (sin comprobar actualización)') if ruta.exists() \
            else (None, 'GTFS estático no disponible: no hay caché y la descarga está desactivada')
    try:
        info = descargar(url, timeout=timeout, max_bytes=60_000_000)
    except ErrorFuente as exc:
        if ruta.exists():
            return ruta, f'GTFS estático en caché antigua ({edad_h:.0f} h); descarga fallida: {exc.args[0]}'
        return None, f'GTFS estático no disponible: {exc.args[0]}'
    tmp = ruta.with_suffix('.tmp')
    tmp.write_bytes(info['cuerpo'])
    try:
        with zipfile.ZipFile(tmp) as zf:
            faltan = {'routes.txt', 'trips.txt', 'stops.txt'} - set(zf.namelist())
        if faltan:
            raise zipfile.BadZipFile(f'faltan {", ".join(sorted(faltan))}')
    except zipfile.BadZipFile as exc:
        tmp.unlink()
        if ruta.exists():
            return ruta, f'GTFS descargado no válido ({exc}); se usa la caché'
        return None, f'GTFS descargado no válido: {exc}'
    tmp.replace(ruta)
    return ruta, 'GTFS estático descargado ahora'


def _segundos(hhmmss):
    h, m, s = (int(x) for x in hhmmss.split(':'))
    return h * 3600 + m * 60 + s


def _relativos(segundos):
    if not segundos or any(x is None for x in segundos):
        return None
    return [x - segundos[0] for x in segundos]


def construir_resumen(ruta_zip, lineas=()):
    """Recorre el ZIP y devuelve un resumen serializable de toda la red.

    Los horarios por parada (``tiempos``) se guardan para las ``lineas`` indicadas, o para todas si no se
    indica ninguna. Cada trazado guarda además los tiempos programados de un viaje representativo."""
    with zipfile.ZipFile(ruta_zip) as zf:
        nombres = set(zf.namelist())
        info = next(_leer_csv(zf, 'feed_info.txt'), {}) if 'feed_info.txt' in nombres else {}
        rutas = {r['route_id']: {'corto': r.get('route_short_name') or r['route_id'],
                                 'largo': r.get('route_long_name', '')}
                 for r in _leer_csv(zf, 'routes.txt')}
        viajes = {}
        uso_shape = defaultdict(Counter)            # (ruta, sentido) -> Counter(shape_id)
        cabecera_shape = defaultdict(Counter)       # shape_id -> Counter(headsign)
        viaje_por_shape = {}
        for t in _leer_csv(zf, 'trips.txt'):
            shape = t.get('shape_id') or ''
            sentido = t.get('direction_id') or ''
            viajes[t['trip_id']] = [t['route_id'], t.get('trip_headsign', ''), sentido, shape,
                                    t.get('service_id', '')]
            if shape:
                uso_shape[(t['route_id'], sentido)][shape] += 1
                cabecera_shape[shape][t.get('trip_headsign', '')] += 1
                viaje_por_shape.setdefault(shape, t['trip_id'])
        paradas = {s['stop_id']: [s.get('stop_name', ''), float(s['stop_lat']), float(s['stop_lon'])]
                   for s in _leer_csv(zf, 'stops.txt') if s.get('stop_lat') and s.get('stop_lon')}
        shapes = defaultdict(list)
        if 'shapes.txt' in nombres:
            for p in _leer_csv(zf, 'shapes.txt'):
                shapes[p['shape_id']].append((int(p['shape_pt_sequence']), float(p['shape_pt_lat']),
                                              float(p['shape_pt_lon'])))
        rutas_piloto = {rid for rid, r in rutas.items() if rid in lineas or r['corto'] in lineas}
        viajes_piloto = {t for t, v in viajes.items() if not lineas or v[0] in rutas_piloto}
        paradas_shape = defaultdict(list)
        todas_shape = {}
        tiempos = defaultdict(list)
        if 'stop_times.txt' in nombres and viaje_por_shape:
            # Las paradas de cada viaje: un trazado lo comparten variantes con paradas distintas. Antes se tomaban
            # las del primer viaje del fichero, a veces una variante corta (línea 8: faltaban Zarategi y Gaztelu).
            secuencias = defaultdict(list)
            for st in _leer_csv(zf, 'stop_times.txt'):
                hora = st.get('arrival_time') or st.get('departure_time')
                secuencias[st['trip_id']].append((int(st['stop_sequence']), st['stop_id'],
                                                  _segundos(hora) if hora else None))
            patrones = defaultdict(Counter)                 # shape -> Counter(tupla de paradas)
            ejemplo = {}                                    # (shape, tupla) -> un viaje con ese patrón
            for trip, lista in secuencias.items():
                lista.sort()
                shape = viajes.get(trip, [None] * 4)[3]
                if shape:
                    patron = tuple(sid for _, sid, _ in lista)
                    patrones[shape][patron] += 1
                    ejemplo.setdefault((shape, patron), trip)
                if trip in viajes_piloto:
                    tiempos[trip] = [x for x in lista if x[2] is not None]
            for shape, cnt in patrones.items():
                principal = cnt.most_common(1)[0][0]
                paradas_shape[shape] = secuencias[ejemplo[(shape, principal)]]
                todas = list(principal)
                for patron, _n in cnt.most_common()[1:]:
                    todas += [sid for sid in patron if sid not in todas]
                todas_shape[shape] = todas
            del secuencias
        calendario = {}
        if 'calendar.txt' in nombres:
            dias = ('monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday', 'sunday')
            for c in _leer_csv(zf, 'calendar.txt'):
                calendario[c['service_id']] = [''.join(c[d] for d in dias), c['start_date'], c['end_date']]
        excepciones = defaultdict(lambda: [[], []])     # fecha -> [añadidos, quitados]
        if 'calendar_dates.txt' in nombres:
            for c in _leer_csv(zf, 'calendar_dates.txt'):
                excepciones[c['date']][0 if c['exception_type'] == '1' else 1].append(c['service_id'])
    trazados = {}
    for sid, pts in shapes.items():
        pts.sort()
        trazados[sid] = {'puntos': [[round(lat, 6), round(lon, 6)] for _, lat, lon in pts],
                         'cabecera': cabecera_shape[sid].most_common(1)[0][0] if cabecera_shape[sid] else '',
                         'paradas': [s for _, s, _ in sorted(paradas_shape.get(sid, []))],
                         'paradas_todas': todas_shape.get(sid, []),
                         'tiempos': _relativos([t for _, _, t in sorted(paradas_shape.get(sid, []))])}
    variantes = {}
    for (ruta, sentido), cnt in uso_shape.items():
        variantes.setdefault(ruta, {})[sentido] = [[s, n] for s, n in cnt.most_common()]
    return {'version_resumen': VERSION_RESUMEN, 'feed_info': info, 'rutas': rutas, 'viajes': viajes,
            'paradas': paradas, 'trazados': trazados, 'variantes': variantes,
            'ficheros': sorted(nombres), 'lineas_horario': sorted(lineas) if lineas else 'todas',
            'tiempos': {t: [[sid, sec] for _, sid, sec in sorted(v)] for t, v in tiempos.items()},
            'calendario': calendario, 'excepciones': dict(excepciones)}


class GtfsEstatico:
    """Acceso al resumen. ``disponible`` es False si no hubo GTFS; ``mensaje`` explica el estado."""

    def __init__(self, resumen=None, mensaje=''):
        self.resumen = resumen or {}
        self.mensaje = mensaje
        self.disponible = bool(resumen)
        self._por_parada = None
        self._recorridos = {}
        self._recorridos_viaje = {}
        self._servicios = {}

    @classmethod
    def cargar(cls, carpeta_datos, url, nombre, descargar_si_falta=True, max_horas=24, lineas=()):
        """GTFS de ``url`` guardado en ``carpeta_datos/nombre``. Cada operador indica su URL y su fichero."""
        carpeta = Path(carpeta_datos)
        ruta, mensaje = obtener_zip(carpeta, url, nombre, max_horas=max_horas, descargar_si_falta=descargar_si_falta)
        if ruta is None:
            return cls(None, mensaje)
        clave = '-'.join(sorted(lineas)) if lineas else 'todas'
        cache = carpeta / f'gtfs_resumen-{clave}.json'
        firma = f'{ruta.stat().st_size}-{int(ruta.stat().st_mtime)}-{",".join(sorted(lineas)) or "todas"}'
        if cache.exists():
            try:
                datos = json.loads(cache.read_text(encoding='utf-8'))
                if datos.get('firma') == firma and datos.get('version_resumen') == VERSION_RESUMEN:
                    return cls(datos, mensaje)
            except (OSError, ValueError):
                pass
        try:
            datos = construir_resumen(ruta, tuple(lineas))
        except (OSError, KeyError, ValueError, zipfile.BadZipFile) as exc:
            return cls(None, f'{mensaje}; no se pudo leer el GTFS: {type(exc).__name__}: {exc}')
        datos['firma'] = firma
        cache.write_text(json.dumps(datos, ensure_ascii=False), encoding='utf-8')
        return cls(datos, mensaje)

    # ---- consultas
    def viaje(self, trip_id):
        """{'ruta','destino','sentido','shape'} o None si el viaje no figura en el GTFS."""
        v = self.resumen.get('viajes', {}).get(trip_id or '')
        if not v:
            return None
        return {'ruta': v[0], 'destino': v[1], 'sentido': v[2], 'shape': v[3], 'servicio': v[4]}

    def parada(self, stop_id):
        p = self.resumen.get('paradas', {}).get(stop_id or '')
        return {'nombre': p[0], 'lat': p[1], 'lon': p[2]} if p else None

    def trazado(self, shape_id):
        return self.resumen.get('trazados', {}).get(shape_id or '')

    def ruta_de_linea(self, linea):
        for rid, r in self.resumen.get('rutas', {}).items():
            if rid == linea or r['corto'] == linea:
                return rid, r
        return None, None

    def geojson_lineas(self, lineas):
        """FeatureCollection con el trazado principal por sentido, variantes y paradas."""
        features = []
        for linea in lineas:
            rid, ruta = self.ruta_de_linea(linea)
            if not rid:
                continue
            paradas_vistas = set()
            for sentido, lista in sorted(self.resumen.get('variantes', {}).get(rid, {}).items()):
                total = sum(n for _, n in lista)
                for orden, (shape_id, n) in enumerate(lista):
                    tr = self.trazado(shape_id)
                    if not tr or len(tr['puntos']) < 2:
                        continue
                    features.append({'type': 'Feature', 'properties': {
                        'tipo': 'trazado', 'linea': linea, 'sentido': sentido, 'shape_id': shape_id,
                        'destino': tr['cabecera'], 'principal': orden == 0, 'viajes': n,
                        'cuota': round(n / total, 3) if total else None},
                        'geometry': {'type': 'LineString',
                                     'coordinates': [[lon, lat] for lat, lon in tr['puntos']]}})
                    # Paradas de todas las variantes de la línea (ramales y viajes con paradas distintas)
                    for sid in tr.get('paradas_todas') or tr['paradas']:
                        p = self.parada(sid)
                        if p and (sid, sentido) not in paradas_vistas:
                            paradas_vistas.add((sid, sentido))
                            features.append({'type': 'Feature', 'properties': {
                                'tipo': 'parada', 'linea': linea, 'sentido': sentido,
                                'stop_id': sid, 'nombre': p['nombre'], 'destino': tr['cabecera']},
                                'geometry': {'type': 'Point', 'coordinates': [p['lon'], p['lat']]}})
        return {'type': 'FeatureCollection', 'features': features}

    # ---- horarios
    def servicio_del_dia(self, dia):
        """(service_id que circulan el ``dia``, estimado): la regla común de ``festivos`` (#494)."""
        if dia not in self._servicios:
            self._servicios[dia] = festivos.servicios_del_dia(self.resumen.get('calendario', {}),
                                                              self.resumen.get('excepciones', {}), dia)
        return self._servicios[dia]

    def servicios_activos(self, dia):
        """service_id que circulan el ``dia`` (date) según calendar.txt, calendar_dates.txt y los festivos."""
        return self.servicio_del_dia(dia)[0]

    def _indice_paradas(self):
        """{parada: [(segundos del día de servicio, trip)]}; los viajes que Dbus escribe a las 00:00 van al final."""
        if self._por_parada is None:
            idx = defaultdict(list)
            for trip, lista in self.resumen.get('tiempos', {}).items():
                extra = 86400 if lista and lista[0][1] < MEDIANOCHE_AL_FINAL_S else 0
                for i, (sid, sec) in enumerate(lista):
                    if i < len(lista) - 1:          # en la última parada no se sube nadie
                        idx[sid].append((sec + extra, trip))
            for v in idx.values():
                v.sort()
            self._por_parada = idx
        return self._por_parada

    def tiene_horario(self, stop_id):
        return stop_id in self._indice_paradas()

    def tiempo_en_parada(self, trip_id, stop_id):
        for sid, sec in self.resumen.get('tiempos', {}).get(trip_id or '', []):
            if sid == stop_id:
                return sec
        return None

    def salidas(self, stop_id, ahora_local, rutas=None, antes_min=5, despues_min=90):
        """Pasos programados por ``stop_id`` en la ventana [ahora-antes, ahora+despues].

        Devuelve [(datetime_local_programado, trip_id)] ordenados. Mira el día de servicio de ayer (horas de más de
        24:00), el de hoy y el de mañana: Dbus pone los búhos de la noche en el servicio del día siguiente (el B3 de
        las 00:21 del sábado por la noche es del domingo), y desde las 22:00 la ventana ya los alcanza (#479). Un
        viaje no sale dos veces: en cada día de servicio cae 24 h más tarde y la ventana es mucho más corta.
        """
        salida = []
        naive = ahora_local.replace(tzinfo=None)
        for desfase in (-1, 0, 1):
            dia = (naive + timedelta(days=desfase)).date()
            base = datetime(dia.year, dia.month, dia.day)
            activos = self.servicios_activos(dia)
            for sec, trip in self._indice_paradas().get(stop_id, []):
                t = base + timedelta(seconds=sec)
                if not (naive - timedelta(minutes=antes_min) <= t <= naive + timedelta(minutes=despues_min)):
                    continue
                v = self.viaje(trip)
                if v and v['servicio'] in activos and (rutas is None or v['ruta'] in rutas):
                    salida.append((t.replace(tzinfo=ahora_local.tzinfo), trip))
        return sorted(salida)

    # ---- posición a lo largo del recorrido
    def recorrido(self, shape_id):
        """Recorrido en metros con la posición de sus paradas (en caché)."""
        if shape_id in self._recorridos:
            return self._recorridos[shape_id]
        tr = self.trazado(shape_id)
        r = None
        if tr and len(tr['puntos']) >= 2:
            r = Recorrido(tr['puntos'], [(s, self.parada(s)) for s in tr['paradas']])
        self._recorridos[shape_id] = r
        return r

    def recorrido_de_viaje(self, trip_id, max_desvio_m=80):
        """Recorrido con las paradas del horario de ESE viaje, proyectadas sobre su trazado.

        Varios viajes comparten trazado con paradas distintas (variantes cortas o largas) y ``recorrido(shape)``
        toma las de uno solo: en Dbus el horario de 4.861 de 34.308 viajes (14 %) no encajaba y se quedaban sin
        previsión (p. ej. la línea 8 desde Boulevard, 1/12/2026). Si alguna parada del viaje queda a más de
        ``max_desvio_m`` del trazado, no se inventa su posición: se devuelve el recorrido del trazado.
        """
        info = self.viaje(trip_id)
        base = self.recorrido(info['shape']) if info and info['shape'] else None
        paradas = [sid for sid, _ in self.resumen.get('tiempos', {}).get(trip_id or '', [])]
        if base is None or not paradas or paradas == [sid for sid, _ in base.paradas]:
            return base
        clave = (info['shape'], tuple(paradas))
        if clave not in self._recorridos_viaje:
            if len(self._recorridos_viaje) > 5000:
                self._recorridos_viaje.clear()
            coords = [(sid, self.parada(sid)) for sid in paradas]
            cerca = all(p and min(d for _a, _r, d in base.candidatos(p['lat'], p['lon'])) <= max_desvio_m
                        for _sid, p in coords)
            self._recorridos_viaje[clave] = (Recorrido(self.trazado(info['shape'])['puntos'], coords)
                                             if cerca else base)
        return self._recorridos_viaje[clave]
