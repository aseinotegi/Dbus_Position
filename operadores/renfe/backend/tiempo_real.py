"""Hora prevista de los trenes de Renfe (Cercanías y Media Distancia) para el planificador.

Renfe publica cada ~20 s un retraso por tren (TripUpdates) y, para algunas estaciones, la hora prevista de llegada.
Se usa la hora prevista de la estación cuando la hay y, si no, el último retraso del tren.

Solo se guardan los cambios, así que la previsión sigue vigente mientras no la sustituya otra, siempre que Renfe
siga publicando y el tren no haya terminado (``plataforma/tiempo_real/previsto.py``).
"""

from __future__ import annotations

from datetime import timedelta

from plataforma.tiempo_real.previsto import TERMINADO, feed_vivo

CARPETAS = ('renfe-cercanias', 'renfe-media')
ORIGEN = 'Renfe en tiempo real'
ESQUEMA = 'renfe'
MAX_RETRASO_S = None                     # publica su propio retraso: se aplica aunque pase de 2 h (#515)
HISTORIA = timedelta(hours=20)           # se publica de madrugada y solo se guardan los cambios: todo el día
SIN_HORAS = timedelta(minutes=30)        # tren sin horas por estación: vale si publicó en esta ventana


def previsiones(con, ahora, gtfs=None):
    """{trip_id: {'retraso_s', 'paradas': {stop_id: (llegada_utc, salida_utc)}, 'origen', 'edad_s'}}"""
    if not feed_vivo(con, ESQUEMA, ahora):
        return {}
    viajes = {}
    for trip, parada, llegada, retraso, recibido in con.execute(f'''SELECT DISTINCT ON (viaje_id, parada)
               viaje_id, parada, llegada_utc, coalesce(retraso_viaje, llegada_retraso, salida_retraso), recepcion_utc
        FROM {ESQUEMA}.previsiones WHERE recepcion_utc > %s AND recepcion_utc <= %s
        ORDER BY viaje_id, parada, recepcion_utc DESC''', (ahora - HISTORIA, ahora)):
        v = viajes.setdefault(trip, {'retraso_s': 0, 'paradas': {}, 'recibido': recibido, 'fin': None})
        if llegada and parada != '*':
            v['paradas'][parada] = (llegada, llegada)
            v['fin'] = max(v['fin'] or llegada, llegada)
        if recibido >= v['recibido']:
            v['recibido'] = recibido
            v['retraso_s'] = int(retraso or 0)
    salida = {}
    for trip, v in viajes.items():
        if v['fin'] is not None and v['fin'] < ahora - TERMINADO:
            continue
        if v['fin'] is None and ahora - v['recibido'] > SIN_HORAS:
            continue
        salida[trip] = {'retraso_s': v['retraso_s'], 'paradas': v['paradas'], 'origen': ORIGEN,
                        'edad_s': round((ahora - v['recibido']).total_seconds())}
    return salida
