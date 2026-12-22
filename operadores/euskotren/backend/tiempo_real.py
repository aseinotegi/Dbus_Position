"""Hora prevista de los trenes de Euskotren (incluido el topo) para el planificador.

Euskotren no publica posiciones, pero sí la hora prevista de llegada y salida en cada estación de cada tren
(TripUpdates, ~2.800 por fichero). Se usan esas horas tal cual; para las estaciones sin dato, el último retraso.

Solo se guardan los cambios de cada previsión, así que una previsión sigue vigente mientras no la sustituya otra,
siempre que el operador siga publicando (consulta correcta en los últimos ``FEED_VIVO``) y el tren no haya
terminado (su última hora prevista no ha pasado). ``edad_s`` cuenta desde la última lectura del feed en que salió
el viaje (``viajes_vistos``, #537 D), no desde su último cambio; sin registro (datos de antes), desde el último cambio.
"""

from __future__ import annotations

from datetime import timedelta

from plataforma.tiempo_real.previsto import TERMINADO, edad_s, feed_vivo, viajes_vistos

CARPETAS = ('euskotren',)
ORIGEN = 'Euskotren en tiempo real'
ESQUEMA = 'euskotren'
MAX_RETRASO_S = None                     # publica su propio retraso: se aplica aunque pase de 2 h (#515)
HISTORIA = timedelta(hours=20)           # se publica de madrugada y solo se guardan los cambios: todo el día


def previsiones(con, ahora, gtfs=None):
    """{trip_id: {'retraso_s', 'paradas': {stop_id: (llegada_utc, salida_utc)}, 'origen', 'edad_s'}}"""
    if not feed_vivo(con, ESQUEMA, ahora):
        return {}
    viajes = {}
    for trip, parada, llegada, salida, retraso, recibido in con.execute(f'''SELECT DISTINCT ON (viaje_id, parada)
               viaje_id, parada, llegada_utc, salida_utc, coalesce(llegada_retraso, salida_retraso), recepcion_utc
        FROM {ESQUEMA}.previsiones WHERE recepcion_utc > %s AND recepcion_utc <= %s
        ORDER BY viaje_id, parada, recepcion_utc DESC''', (ahora - HISTORIA, ahora)):
        v = viajes.setdefault(trip, {'retraso_s': None, 'paradas': {}, 'origen': ORIGEN, 'recibido': recibido,
                                     'fin': None})
        if llegada or salida:
            v['paradas'][parada] = (llegada or salida, salida or llegada)
            v['fin'] = max(v['fin'] or (llegada or salida), llegada or salida)
        if recibido >= v['recibido']:
            v['recibido'] = recibido
            if retraso is not None:
                v['retraso_s'] = int(retraso)
    vistos = viajes_vistos(con, ESQUEMA, ahora, ahora - HISTORIA) if viajes else {}
    salida = {}
    for trip, v in viajes.items():
        if v['fin'] is not None and v['fin'] < ahora - TERMINADO:
            continue                                    # ya terminó
        salida[trip] = {'retraso_s': v['retraso_s'], 'paradas': v['paradas'], 'origen': ORIGEN,
                        'edad_s': edad_s(ahora, v['recibido'], vistos.get(trip))}
    return salida
