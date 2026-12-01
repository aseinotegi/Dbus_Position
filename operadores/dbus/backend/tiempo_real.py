"""Hora prevista de los viajes de Dbus para el planificador: nuestro modelo (retraso medido por GPS).

Para cada bus con posición reciente: se sitúa en su recorrido, se compara con la hora programada en ese punto y ese
retraso (en segundos, con la regla de cabecera: en la primera parada no sale antes de su hora) se aplica a las
paradas que le quedan. Es el método que mejor acierta (1:14 de error medio frente a 2:40 de Dbus; ver
docs/modelos/02-prevision-de-llegada.md).
"""

from __future__ import annotations

from datetime import timedelta

CARPETAS = ('dbus',)
ORIGEN = 'GPS · modelo propio'
VENTANA = timedelta(minutes=10)          # posiciones más viejas no se usan
MAX_DESVIO_M = 120

_gtfs = None


def _cargar_gtfs():
    global _gtfs
    if _gtfs is None:
        from operadores.dbus.backend.fuentes import cargar_gtfs
        from plataforma.comun.config import DATOS
        _gtfs = cargar_gtfs(DATOS)
    return _gtfs


def previsiones(con, ahora, gtfs=None):
    """{trip_id: {'retraso_s', 'origen', 'edad_s'}} de los buses con GPS en los últimos 10 min."""
    from operadores.dbus.backend.historico.postgres import fecha_servicio
    from operadores.dbus.backend.prediccion import evaluacion as ev
    gtfs = gtfs or _cargar_gtfs()
    if not gtfs.disponible:
        return {}
    filas = con.execute('''SELECT DISTINCT ON (vehiculo_id) viaje_id, inicio, gps_utc, recepcion_utc, lat, lon, parada
        FROM dbus.posiciones
        WHERE gps_utc > %s AND gps_utc <= %s AND recepcion_utc <= %s AND viaje_id IS NOT NULL AND lat IS NOT NULL
        ORDER BY vehiculo_id, gps_utc DESC''', (ahora - VENTANA, ahora, ahora)).fetchall()
    salida = {}
    for trip, inicio, gps, recibido, lat, lon, parada in filas:
        info = gtfs.viaje(trip)
        rec = gtfs.recorrido(info['shape']) if info and info['shape'] else None
        if not rec:
            continue
        metros, _rumbo, dist = rec.situar(lat, lon, parada)
        horario = ev.horario_del_viaje(gtfs, trip, fecha_servicio(inicio, gps), rec)
        if dist > MAX_DESVIO_M or not horario:
            continue
        retraso = (gps - ev.hora_programada_en(horario, rec, metros)).total_seconds()
        if metros <= rec.paradas[0][1] + ev.CABECERA_M:
            retraso = max(0.0, retraso)
        salida[trip] = {'retraso_s': round(retraso), 'origen': ORIGEN, 'edad_s': round((ahora - recibido).total_seconds())}
    return salida
