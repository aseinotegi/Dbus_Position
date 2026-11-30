"""Histórico de Dbus en PostgreSQL (esquema ``dbus``), en el formato que usan los pasos por parada y el modelo.

Los trip_id del GTFS de Dbus se repiten cada día: un viaje real es (trip_id, fecha de servicio). Por eso la clave
de cada viaje es ``'<trip_id>|<AAAAMMDD>'`` y ``v['trip']`` guarda el trip_id para consultar el GTFS.
"""

from __future__ import annotations

from bisect import bisect_right
from datetime import timedelta

import psycopg

from plataforma.persistencia.postgres import conexion_config

ESQUEMA = 'dbus'


def conectar(dsn=None):
    return psycopg.connect(dsn or conexion_config(), autocommit=True,
                           options='-c default_transaction_read_only=on -c timezone=UTC')


def fecha_servicio(inicio, gps_utc=None):
    """'20261130 12:44:00' -> '20261130'. Sin ``inicio``, la fecha UTC del GPS (aproximación)."""
    if inicio and len(inicio) >= 8 and inicio[:8].isdigit():
        return inicio[:8]
    return gps_utc.strftime('%Y%m%d') if gps_utc else ''


def cargar_viajes(con, desde, hasta):
    """{clave: {'trip', 'fecha', 'linea', 'vehiculo', 'puntos': [(gps, lat, lon, parada, recepcion)]}}"""
    viajes = {}
    filas = con.execute(f'''SELECT viaje_id, ruta, vehiculo_id, inicio, gps_utc, lat, lon, parada, recepcion_utc
        FROM {ESQUEMA}.posiciones
        WHERE viaje_id IS NOT NULL AND lat IS NOT NULL AND gps_utc >= %s AND gps_utc < %s
        ORDER BY viaje_id, gps_utc''', (desde, hasta))
    for trip, ruta, veh, inicio, gps, lat, lon, parada, recepcion in filas:
        fecha = fecha_servicio(inicio, gps)
        v = viajes.setdefault(f'{trip}|{fecha}', {'trip': trip, 'fecha': fecha, 'linea': ruta, 'vehiculo': veh,
                                                  'puntos': {}})
        v['puntos'].setdefault(gps, (gps, lat, lon, parada, recepcion))
    for v in viajes.values():
        v['puntos'] = sorted(v['puntos'].values())
    return viajes


class Retrasos:
    """Retraso publicado por Dbus (TripUpdates) para cada viaje y momento.

    Solo se guardan los cambios, así que el valor vigente en un instante es el último recibido antes de él.
    Dbus lo publica como retraso de salida, en minutos enteros, para la próxima parada del viaje.
    """

    def __init__(self, filas=()):
        self.por_viaje = {}
        for trip, fecha, recepcion, retraso in filas:
            self.por_viaje.setdefault(f'{trip}|{fecha}', ([], []))
            tiempos, valores = self.por_viaje[f'{trip}|{fecha}']
            tiempos.append(recepcion)
            valores.append(retraso)

    def vigente(self, clave, instante, max_edad=timedelta(minutes=15)):
        """Último retraso publicado no más tarde de ``instante`` (y no más viejo que ``max_edad``), o None."""
        datos = self.por_viaje.get(clave)
        if not datos:
            return None
        i = bisect_right(datos[0], instante) - 1
        if i < 0 or instante - datos[0][i] > max_edad:
            return None
        return datos[1][i]


def cargar_retrasos(con, desde, hasta):
    filas = con.execute(f'''SELECT viaje_id, inicio, recepcion_utc,
               coalesce(salida_retraso, llegada_retraso, retraso_viaje)
        FROM {ESQUEMA}.previsiones
        WHERE recepcion_utc >= %s AND recepcion_utc < %s
          AND coalesce(salida_retraso, llegada_retraso, retraso_viaje) IS NOT NULL
        ORDER BY viaje_id, inicio, recepcion_utc''', (desde - timedelta(hours=3), hasta))
    return Retrasos((trip, fecha_servicio(inicio, recepcion), recepcion, retraso)
                    for trip, inicio, recepcion, retraso in filas)
