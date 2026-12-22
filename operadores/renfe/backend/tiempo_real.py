"""Hora prevista de los trenes de Renfe (Cercanías y Media Distancia) para el planificador.

Renfe publicaba cada ~20 s un retraso por tren (TripUpdates) y, para algunas estaciones, la hora prevista de llegada.
Desde después del 16/12/2026 ya no publica ``delay``: solo ``arrival.time`` de una estación por tren (#524). Se usa la
hora prevista de la estación cuando la hay y, si no, el último retraso del tren; sin retraso publicado, ``retraso_s``
es ``None`` (nunca 0) y ``referencia`` es la estación de la última hora publicada: ``previsto.aplicar`` saca de ella
el retraso (publicada menos programada del GTFS) y lo aplica a las demás estaciones.

Solo se guardan los cambios, así que la previsión sigue vigente mientras no la sustituya otra, siempre que Renfe
siga publicando, siga dando ese tren y el tren no haya terminado (``plataforma/tiempo_real/previsto.py``). Que lo
siga dando se sabe por ``viajes_vistos`` (#537): el recolector apunta en cada lectura qué viajes salen, aunque no
cambie nada. Un tren que lleva más de ``CADUCA`` sin salir en el feed, con lecturas posteriores, deja de tener
previsión: horario y «Sin dato de puntualidad». Renfe publica solo la estación siguiente, así que su última hora
siempre está cerca y ``TERMINADO`` no sirve de límite (el 22/12 un tren con 42 min de retraso desapareció del feed y
siguió «en directo»). El GPS (``posiciones``) no cuenta como visto: la previsión sale solo de TripUpdates.
"""

from __future__ import annotations

from datetime import timedelta

from plataforma.tiempo_real.previsto import TERMINADO, edad_s, ultima_consulta, viajes_vistos

CARPETAS = ('renfe-cercanias', 'renfe-media')
ORIGEN = 'Renfe en tiempo real'
ESQUEMA = 'renfe'
MAX_RETRASO_S = None                     # publica su propio retraso: se aplica aunque pase de 2 h (#515)
HISTORIA = timedelta(hours=20)           # se publica de madrugada y solo se guardan los cambios: todo el día
SIN_HORAS = timedelta(minutes=30)        # tren sin horas por estación: vale si publicó en esta ventana
CADUCA = timedelta(minutes=2)            # tren que no sale en el feed desde hace esto (con el feed vivo): sin dato


def previsiones(con, ahora, gtfs=None):
    """{trip_id: {'retraso_s', 'paradas': {stop_id: (llegada_utc, salida_utc)}, 'referencia', 'origen', 'edad_s'}}"""
    ultima = ultima_consulta(con, ESQUEMA, ahora)
    if ultima is None:                     # feed caído: nada de Renfe es directo
        return {}
    viajes = {}
    for trip, parada, llegada, retraso, recibido in con.execute(f'''SELECT DISTINCT ON (viaje_id, parada)
               viaje_id, parada, llegada_utc, coalesce(retraso_viaje, llegada_retraso, salida_retraso), recepcion_utc
        FROM {ESQUEMA}.previsiones WHERE recepcion_utc > %s AND recepcion_utc <= %s
        ORDER BY viaje_id, parada, recepcion_utc DESC''', (ahora - HISTORIA, ahora)):
        v = viajes.setdefault(trip, {'retraso_s': None, 'paradas': {}, 'recibido': recibido, 'fin': None,
                                     'referencia': None})
        if llegada and parada != '*':
            v['paradas'][parada] = (llegada, llegada)
            v['fin'] = max(v['fin'] or llegada, llegada)
        if recibido >= v['recibido']:
            v['recibido'] = recibido
            v['retraso_s'] = int(retraso) if retraso is not None else None    # vacío no es «en hora»
            v['referencia'] = parada if llegada and parada != '*' else v['referencia']
    vistos = viajes_vistos(con, ESQUEMA, ahora, ahora - HISTORIA) if viajes else {}
    salida = {}
    for trip, v in viajes.items():
        visto = vistos.get(trip)
        if visto is not None and visto < ultima - CADUCA:
            continue                       # Renfe ya no da este tren: horario, no su último retraso (#537)
        if v['fin'] is not None and v['fin'] < ahora - TERMINADO:
            continue
        if v['fin'] is None and ahora - v['recibido'] > SIN_HORAS:
            continue
        salida[trip] = {'retraso_s': v['retraso_s'], 'paradas': v['paradas'], 'referencia': v['referencia'],
                        'origen': ORIGEN,
                        'edad_s': edad_s(ahora, v['recibido'], visto)}        # desde que salió por última vez
    return salida
