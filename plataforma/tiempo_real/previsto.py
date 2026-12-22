"""Red con horas previstas: aplica el tiempo real de cada operador a la red del día para el planificador.

Cada operador que tiene tiempo real aporta ``operadores/<operador>/backend/tiempo_real.py`` con:

- ``CARPETAS``: las carpetas de la red multimodal a las que se aplica (p. ej. Renfe: Cercanías y Media Distancia);
- ``previsiones(con, ahora) -> {trip_id: previsión}``, donde una previsión es
  ``{'retraso_s': s, 'paradas': {stop_id: (llegada_utc, salida_utc)}, 'referencia': stop_id, 'origen': texto,
  'edad_s': s}``. ``edad_s``: segundos, en ``ahora``, desde el último dato del operador sobre ese viaje (Renfe y
  Euskotren: la última lectura del feed en que salió, de ``viajes_vistos``; Dbus: su último GPS). ``aplicar`` lo
  guarda como instante (``dato_ts``, epoch UTC) para que la API calcule la edad al responder (#537 D).
  Si una parada tiene hora prevista se usa esa; si no, la programada + ``retraso_s``. ``retraso_s`` ``None`` es «el
  operador no lo publicó» (nunca se convierte en 0): se calcula con la hora prevista de la estación ``referencia``
  (opcional; si falta, la última del viaje con hora) menos la programada y, sin ninguna, el viaje queda con
  ``retraso_s`` ``None`` y sus horas programadas (#524);
- opcional, ``MAX_RETRASO_S``: las previsiones con más retraso (o adelanto) que esto se descartan; ``None``, ninguna.
  Sin declararlo, ``MAX_RETRASO_S`` de aquí (2 h): un bus que «va» más tarde es un coche aparcado con su último
  viaje (#515). Renfe y Euskotren declaran ``None``: publican su propio retraso y un tren sí puede ir 2 h tarde.

La plataforma no sabe cómo predice cada operador (Dbus usa nuestro modelo; Renfe y Euskotren, lo que publican):
solo aplica el resultado. Los viajes sin previsión se quedan con la hora programada y así se indica.
"""

from __future__ import annotations

from collections import Counter
from datetime import datetime, timedelta, timezone
from importlib import import_module

import operadores
from ..red_multimodal.red import sin_adelantamientos

try:
    from zoneinfo import ZoneInfo
    LOCAL = ZoneInfo('Europe/Madrid')
except Exception:  # pragma: no cover
    LOCAL = timezone.utc


FEED_VIVO = timedelta(minutes=10)        # el operador tiene que seguir publicando para dar por buena su previsión
TERMINADO = timedelta(minutes=5)         # un viaje cuya última hora prevista ya pasó ha terminado
MAX_RETRASO_S = 2 * 3600                 # por defecto: más es un viaje que el vehículo ya no hace (#515)


def ultima_consulta(con, esquema, ahora, feed='previsiones'):
    """Instante de la última consulta correcta de ese feed en los últimos FEED_VIVO, o ``None``.

    El recolector solo apunta una consulta «ok» cuando el contenido cambió y ya se guardó (también los viajes vistos
    en ``viajes_vistos``, #537): es la última lectura del feed que se puede comparar con lo guardado."""
    from psycopg import sql
    return con.execute(sql.SQL('''SELECT max(recepcion_utc) FROM {}.consultas
        WHERE feed = %s AND estado = 'ok' AND recepcion_utc <= %s AND recepcion_utc > %s''').format(
        sql.Identifier(esquema)), (feed, ahora, ahora - FEED_VIVO)).fetchone()[0]


def feed_vivo(con, esquema, ahora, feed='previsiones'):
    """¿Hubo una consulta correcta de ese feed en los últimos FEED_VIVO? (los cambios se guardan solo si cambian)."""
    return ultima_consulta(con, esquema, ahora, feed) is not None


def edad_s(ahora, recibido, visto=None):
    """Segundos desde el último dato del operador sobre un viaje: el más reciente entre su último cambio
    (``recibido``) y la última lectura en que salió (``visto``, de ``viajes_vistos``), sin pasar de ``ahora`` (#537 D).

    Una lectura correcta sin cambios (304 o el mismo contenido) no avanza ninguno de los dos: el operador no ha
    vuelto a generar el fichero, así que su dato sí es así de viejo."""
    ultimo = min(max(recibido, visto) if visto is not None else recibido, ahora)
    return round((ahora - ultimo).total_seconds())


def viajes_vistos(con, esquema, ahora, desde):
    """{viaje_id: último instante en que salió en el feed de previsiones}, mirando lo visto entre ``desde`` y
    ``ahora`` (#537). Un tramo que empezó después de ``ahora`` no cuenta (repeticiones del pasado); uno que sigue
    después de ``ahora`` da un instante posterior, que es «visto». Un viaje sin tramos no se registró (datos de antes
    de la versión 2 del esquema): quien lo use debe tratarlo como antes, no como desaparecido. Sin la tabla (base
    sin migrar, copia antigua), ``{}``: sin un error que deje al operador sin tiempo real."""
    from psycopg import sql
    if con.execute('SELECT to_regclass(%s)', (f'{esquema}.viajes_vistos',)).fetchone()[0] is None:
        return {}
    return dict(con.execute(sql.SQL('''SELECT viaje_id, max(ultima_vista_utc) FROM {}.viajes_vistos
        WHERE primera_vista_utc <= %s AND ultima_vista_utc > %s GROUP BY viaje_id''').format(
        sql.Identifier(esquema)), (ahora, desde)))


def proveedores():
    """[(carpetas, módulo)] de los operadores con ``backend/tiempo_real.py``."""
    salida = []
    for nombre in operadores.NOMBRES:
        try:
            modulo = import_module(f'operadores.{nombre}.backend.tiempo_real')
        except ModuleNotFoundError:
            continue
        salida.append((tuple(modulo.CARPETAS), modulo))
    return salida


def recoger(con, ahora, avisar=lambda t: None):
    """{carpeta: {trip_id: previsión}} de todos los operadores con tiempo real, en el instante ``ahora`` (UTC)."""
    por_carpeta = {}
    for carpetas, modulo in proveedores():
        try:
            prev = modulo.previsiones(con, ahora)
        except Exception as exc:   # noqa: BLE001 - un operador caído no debe tumbar el planificador
            avisar(f'Tiempo real de {modulo.__name__}: {type(exc).__name__}: {exc}')
            con.rollback() if hasattr(con, 'rollback') else None
            continue
        limite = getattr(modulo, 'MAX_RETRASO_S', MAX_RETRASO_S)
        if limite is not None:
            prev = {t: p for t, p in prev.items() if abs(p.get('retraso_s') or 0) <= limite}
        for c in carpetas:
            por_carpeta[c] = prev
    return por_carpeta


def medianoche_utc(fecha_iso):
    d = datetime.strptime(fecha_iso, '%Y-%m-%d')
    return d.replace(tzinfo=LOCAL).astimezone(timezone.utc)


def _retraso_por_hora(paradas, viaje, por_parada, referencia, relativo):
    """Retraso (s) de un viaje sin retraso publicado: hora publicada menos programada en la estación ``referencia``
    (la de la última hora recibida) o, si no está en el viaje, en la última del viaje con hora. ``None`` si no hay
    ninguna (#524: Renfe solo publica ``arrival.time`` de una estación; un vacío no es «en hora»)."""
    sids = [pid.split(':', 1)[1] for pid in paradas]
    if referencia not in por_parada or referencia not in sids:
        referencia = next((s for s in reversed(sids) if s in por_parada), None)
    if referencia is None:
        return None
    i = sids.index(referencia)
    llegada, salida = por_parada[referencia]
    if llegada is not None:
        return relativo(llegada) - viaje['llegadas'][i]
    return relativo(salida) - viaje['salidas'][i] if salida is not None else None


def aplicar(red, previsiones, ahora):
    """Copia de la red con las horas previstas. Los viajes cambiados conservan las programadas en
    ``llegadas_prog``/``salidas_prog`` y llevan ``tiempo_real`` (origen del dato) y ``retraso_s``."""
    base = medianoche_utc(red['fecha'])

    def relativo(t):
        return round((t - base).total_seconds())

    patrones, aplicados = [], Counter()
    for pat in red['patrones']:
        prevs = previsiones.get(pat['operador'])
        if not prevs:
            patrones.append(pat)
            continue
        viajes, cambiado = [], False
        for v in pat['viajes']:
            p = prevs.get(v['id'].split('@')[0])
            if not p:
                viajes.append(v)
                continue
            llegadas, salidas = list(v['llegadas']), list(v['salidas'])
            por_parada = p.get('paradas') or {}
            retraso = p.get('retraso_s')
            if retraso is None:
                retraso = _retraso_por_hora(pat['paradas'], v, por_parada, p.get('referencia'), relativo)
            for i, pid in enumerate(pat['paradas']):
                sid = pid.split(':', 1)[1]
                if sid in por_parada:
                    a, d = por_parada[sid]
                    llegadas[i], salidas[i] = relativo(a), relativo(d or a)
                else:
                    llegadas[i] += retraso or 0         # sin dato, la programada; el viaje dice retraso None
                    salidas[i] += retraso or 0
            for i in range(len(llegadas)):                # un viaje no puede ir hacia atrás en el tiempo
                if i:
                    llegadas[i] = max(llegadas[i], salidas[i - 1])
                salidas[i] = max(salidas[i], llegadas[i])
            nuevo = dict(v, llegadas=llegadas, salidas=salidas, llegadas_prog=v['llegadas'],
                         salidas_prog=v['salidas'], tiempo_real=p.get('origen', 'tiempo real'),
                         retraso_s=retraso, edad_s=p.get('edad_s'),
                         dato_ts=(ahora.timestamp() - p['edad_s']) if p.get('edad_s') is not None else None)
            if 'pasadas' in p:              # con GPS: la última parada que un GPS ya dejó atrás (-1 si ninguna)
                pasadas = set(p['pasadas'])
                nuevo['confirmado_hasta'] = max((i for i, pid in enumerate(pat['paradas'])
                                                 if pid.split(':', 1)[1] in pasadas), default=-1)
            viajes.append(nuevo)
            cambiado = True
            aplicados[pat['operador']] += 1
        if not cambiado:
            patrones.append(pat)
            continue
        for k, grupo in enumerate(sin_adelantamientos(viajes)):     # un retraso puede hacer que uno adelante a otro
            patrones.append(dict(pat, id=pat['id'] if not k else f"{pat['id']}~{k}", viajes=grupo))
    return dict(red, patrones=patrones,
                tiempo_real={'instante_utc': ahora.isoformat(timespec='seconds'), 'viajes': dict(aplicados),
                             'operadores_con_datos': sorted(c for c, p in previsiones.items() if p)})
