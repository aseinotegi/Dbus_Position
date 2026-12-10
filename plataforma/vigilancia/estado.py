"""Estado de la recogida: qué llega, qué falta y qué está en riesgo. Lo usan el panel (/panel) y el vigilante.

Todo se calcula con consultas acotadas por índices de tiempo, para que revisar trece operadores cueste poco
aunque las tablas crezcan a millones de filas.
"""

import json
import math
import os
import shutil
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

from psycopg import sql

import operadores
from ..ingesta.salud import evaluar
from ..ingesta.servicios import SERVICIOS

# Tabla -> columna de tiempo con índice
FLUJOS = {'posiciones': 'gps_utc', 'previsiones': 'recepcion_utc'}
VENTANA = timedelta(minutes=20)  # «sin datos» si nada llega en este tiempo...
DIAS_REFERENCIA = 7              # ...y los días anteriores a esta misma hora sí llegaban
HORAS_SERIE = 48
COPIA_MAX = timedelta(hours=26)
DISCO_MAX = 0.85
COPIAS = Path(os.environ.get('COPIAS_DIR', '/app/copias'))
RESUMENES = Path(os.environ.get('RESUMENES_DIR', '/app/resumenes'))   # <operador>/*.json de los análisis diarios
# Feeds GTFS-RT que publicamos: «nombre=url_del_estado,...». Cada URL devuelve el estado.json del feed.
FEEDS_PUBLICADOS = os.environ.get('FEEDS_PUBLICADOS', '')
FEED_PARADO_S = 180              # el feed no avanza: el motor que lo genera está atascado
FEED_COBERTURA_MIN = float(os.environ.get('FEED_COBERTURA_MIN', '0.75'))
FEED_MIN_BUSES = 10              # con menos buses en ruta (noche) la cobertura no es significativa
# Retraso de publicación del GPS (recepción − hora GPS). Se compara con el propio operador en las 24 h anteriores, no
# con una cifra fija: Dbus publica con ~1:45 y otros operadores con muy distinto retraso.
RETRASO_VENTANA = timedelta(minutes=15)
RETRASO_EXTRA_S = 45             # avisar si la mediana reciente supera la normal en más de esto…
RETRASO_MIN_POSICIONES = 30      # …con suficientes posiciones recibidas para que la mediana signifique algo
# Análisis diarios que deben escribir una fila al día: «operador=ruta_de_metricas_diarias.jsonl,...». Vacío: no se vigila.
ANALISIS_DIARIOS = os.environ.get('ANALISIS_DIARIOS', '')
ANALISIS_MAX = timedelta(hours=26)   # corre a las 04:30: más de 26 h sin fila es que la pasada de hoy no terminó

try:
    from zoneinfo import ZoneInfo
    LOCAL = ZoneInfo('Europe/Madrid')
except Exception:  # Windows sin tzdata: se muestran horas UTC
    LOCAL = timezone.utc


def nombre(servicio):
    return getattr(operadores.fuentes(servicio), 'NOMBRE', servicio)


def hora_local(instante):
    return instante.astimezone(LOCAL).strftime('%H:%M') if instante else '—'


def _flujo(con, esquema, tabla, campo, ahora):
    t = sql.SQL('{}.{}').format(sql.Identifier(esquema), sql.Identifier(tabla))
    c = sql.Identifier(campo)
    p = {'a': ahora, 'v': VENTANA}
    ultima = con.execute(sql.SQL('SELECT max({c}) AS m FROM {t} WHERE {c} <= %(a)s').format(c=c, t=t), p).fetchone()['m']
    serie = [0] * HORAS_SERIE
    for f in con.execute(sql.SQL('''SELECT floor(extract(epoch FROM %(a)s - {c}) / 3600)::int AS hace, count(*) AS n
            FROM {t} WHERE {c} > %(a)s - interval '48 hours' AND {c} <= %(a)s GROUP BY 1''').format(c=c, t=t), p):
        if 0 <= f['hace'] < HORAS_SERIE:
            serie[HORAS_SERIE - 1 - f['hace']] = f['n']
    # Días anteriores con datos en esta misma franja (solo los días en que ya se recogía)
    ref = con.execute(sql.SQL('''SELECT count(*) AS dias, count(*) FILTER (WHERE hay) AS con_datos FROM (
            SELECT EXISTS (SELECT 1 FROM {t} WHERE {c} > %(a)s - d * interval '1 day' - %(v)s
                                                AND {c} <= %(a)s - d * interval '1 day') AS hay
            FROM generate_series(1, {n}) AS d
            WHERE %(a)s - d * interval '1 day' - %(v)s >= (SELECT min({c}) FROM {t})) AS x''').format(
        c=c, t=t, n=sql.Literal(DIAS_REFERENCIA)), p).fetchone()
    reciente = bool(ultima and ultima > ahora - VENTANA)
    esperado = ref['dias'] >= 2 and ref['con_datos'] >= max(2, math.ceil(ref['dias'] * 0.6))
    return {'ultima_utc': ultima, 'ultima_hora': sum(serie[-1:]), 'ultimas_24h': sum(serie[-24:]), 'serie_48h': serie,
            'reciente': reciente, 'esperado_ahora': esperado, 'dias_referencia': ref['dias'],
            'dias_con_datos': ref['con_datos']}


def _retraso_gps(con, esquema, ahora):
    """Mediana de recepción − hora GPS de lo recibido en los últimos 15 min y en las 24 h anteriores.

    Se agrupa por la hora de recepción, no por la del GPS: las posiciones recientes que aún no han llegado
    sesgarían la mediana hacia abajo justo cuando el retraso crece."""
    t = sql.SQL('{}.posiciones').format(sql.Identifier(esquema))
    f = con.execute(sql.SQL('''SELECT
            count(*) FILTER (WHERE recepcion_utc > %(a)s - %(v)s) AS n,
            percentile_cont(0.5) WITHIN GROUP (ORDER BY extract(epoch FROM recepcion_utc - gps_utc))
                FILTER (WHERE recepcion_utc > %(a)s - %(v)s) AS actual_s,
            count(*) FILTER (WHERE recepcion_utc <= %(a)s - %(v)s) AS n_normal,
            percentile_cont(0.5) WITHIN GROUP (ORDER BY extract(epoch FROM recepcion_utc - gps_utc))
                FILTER (WHERE recepcion_utc <= %(a)s - %(v)s) AS normal_s
            FROM {t} WHERE gps_utc > %(a)s - interval '25 hours' AND gps_utc <= %(a)s
              AND recepcion_utc > %(a)s - interval '24 hours' AND recepcion_utc <= %(a)s''').format(t=t),
        {'a': ahora, 'v': RETRASO_VENTANA}).fetchone()
    return {'posiciones': f['n'], 'actual_s': f['actual_s'], 'normal_s': f['normal_s'],
            'posiciones_normal': f['n_normal']}


def minutos(segundos):
    s = int(round(segundos))
    return f'{s // 60}:{s % 60:02d}'


def _consultas(con, esquema, ahora):
    return con.execute(sql.SQL('''SELECT count(*) AS total, count(*) FILTER (WHERE estado <> 'ok') AS errores,
            max(recepcion_utc) FILTER (WHERE estado <> 'ok') AS ultimo_error_utc,
            (array_agg(operador || '/' || feed || ': ' || coalesce(error, estado) ORDER BY recepcion_utc DESC)
                FILTER (WHERE estado <> 'ok'))[1] AS ultimo_error
            FROM {}.consultas WHERE recepcion_utc > %s - interval '24 hours' AND recepcion_utc <= %s''').format(
        sql.Identifier(esquema)), (ahora, ahora)).fetchone()


def _tamanos(con):
    filas = con.execute('''SELECT n.nspname AS esquema, sum(pg_total_relation_size(c.oid))::bigint AS bytes
        FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
        WHERE c.relkind IN ('r', 'm') AND n.nspname = ANY(%s) GROUP BY 1''', (list(SERVICIOS),)).fetchall()
    total = con.execute('SELECT pg_database_size(current_database()) AS b').fetchone()['b']
    return {f['esquema']: f['bytes'] for f in filas}, total


def leer_copias(carpeta=COPIAS):
    """Última copia (ultima.json, que escribe el servicio «copias») y ficheros guardados."""
    if not carpeta.is_dir():
        return {'disponible': False}
    try:
        ultima = json.loads((carpeta / 'ultima.json').read_text(encoding='utf-8'))
    except (OSError, ValueError):
        ultima = None
    externa = {'configurada': False, 'ok': False}
    if (carpeta / 'externa.json').exists():
        try:
            externa = json.loads((carpeta / 'externa.json').read_text(encoding='utf-8'))
        except (OSError, ValueError):
            externa = {'configurada': True, 'ok': False}
    ficheros = sorted(({'fichero': p.name, 'bytes': p.stat().st_size} for p in carpeta.glob('transporte-*.dump')),
                      key=lambda f: f['fichero'], reverse=True)
    return {'disponible': True, 'ultima': ultima, 'ficheros': ficheros, 'externa': externa}


def leer_disco(carpeta=COPIAS):
    if not carpeta.is_dir():
        return None
    uso = shutil.disk_usage(carpeta)
    return {'total': uso.total, 'usado': uso.used, 'libre': uso.free, 'fraccion': uso.used / uso.total}


def leer_feeds_publicados(config=None, ahora=None, abrir=urllib.request.urlopen):
    """[{'nombre', 'url', 'estado' o None, 'error' o None}] de cada feed configurado en FEEDS_PUBLICADOS."""
    config = FEEDS_PUBLICADOS if config is None else config
    salida = []
    for parte in (x.strip() for x in config.split(',') if x.strip()):
        nombre_feed, _, url = parte.partition('=')
        fila = {'nombre': nombre_feed.strip(), 'url': url.strip(), 'estado': None, 'error': None}
        try:
            with abrir(fila['url'], timeout=15) as r:
                fila['estado'] = json.loads(r.read(5_000_000))
        except (OSError, ValueError) as exc:     # URLError y timeouts son OSError
            fila['error'] = f'{type(exc).__name__}: {exc}'[:200]
        salida.append(fila)
    return salida


def alertas_feeds(feeds, ahora):
    """Feed caído, parado, inválido o con poca cobertura de los buses en ruta."""
    from ..tiempo_real.calidad_feed import describir
    lista = []
    for f in feeds:
        base = f"feed:{f['nombre']}"
        nom = f"Feed GTFS-RT {f['nombre']}"
        e = f['estado']
        if e is None:
            lista.append({'clave': f'{base}:caido', 'nivel': 'critico', 'texto': f"{nom}: no responde ({f['error']})"})
            continue
        edad = ahora.timestamp() - e['feed_timestamp'] if e.get('feed_timestamp') else None
        if edad is None or edad > FEED_PARADO_S:
            lista.append({'clave': f'{base}:parado', 'nivel': 'critico',
                          'texto': f"{nom}: no se actualiza" + (f' desde hace {int(edad // 60)} min' if edad else '')})
        v = e.get('validacion') or {}
        if v and not v.get('ok', True):
            lista.append({'clave': f'{base}:invalido', 'nivel': 'critico',
                          'texto': f"{nom}: no cumple GTFS-RT ({describir(v)})"})
        cob = e.get('cobertura')
        if cob is not None and (e.get('buses_en_ruta') or 0) >= FEED_MIN_BUSES and cob < FEED_COBERTURA_MIN:
            causa = max((e.get('fuera_del_feed') or {}).items(), key=lambda x: x[1], default=None)
            lista.append({'clave': f'{base}:cobertura', 'nivel': 'aviso',
                          'texto': f"{nom}: solo publica el {cob:.0%} de los buses en ruta"
                                   + (f' (sobre todo: {causa[0]}, {causa[1]})' if causa else '')})
    return lista


def leer_analisis(config=None):
    """[{'nombre', 'ruta', 'ultima_utc' o None, 'error' o None}] de cada análisis diario configurado.

    Se queda con el ``generado_utc`` más reciente de las filas válidas. Una línea rota (un apagón a mitad de
    escritura) se salta, como hace ``leer_metricas`` del análisis: no debe tapar las filas buenas."""
    config = ANALISIS_DIARIOS if config is None else config
    salida = []
    for parte in (x.strip() for x in config.split(',') if x.strip()):
        nombre_analisis, _, ruta = parte.partition('=')
        fila = {'nombre': nombre_analisis.strip(), 'ruta': ruta.strip(), 'ultima_utc': None, 'error': None}
        try:
            texto = Path(fila['ruta']).read_text(encoding='utf-8', errors='replace')
        except OSError as exc:
            fila['error'] = 'no existe' if isinstance(exc, FileNotFoundError) else f'no se puede leer ({type(exc).__name__})'
            salida.append(fila)
            continue
        for linea in texto.splitlines():
            try:
                dato = json.loads(linea)
                generado = datetime.fromisoformat(str(dato['generado_utc']).replace('Z', '+00:00'))
            except (ValueError, KeyError, TypeError):
                continue
            if generado.tzinfo is None:
                generado = generado.replace(tzinfo=timezone.utc)
            if fila['ultima_utc'] is None or generado > fila['ultima_utc']:
                fila['ultima_utc'] = generado
        if fila['ultima_utc'] is None:
            fila['error'] = 'sin ninguna fila válida'
        salida.append(fila)
    return salida


def alertas_analisis(analisis, ahora):
    """El análisis diario no escribe su fila de métricas: el proceso muere (p. ej. sin memoria) o está parado."""
    lista = []
    for a in analisis:
        nom = f"Análisis diario {a['nombre']}"
        if a['ultima_utc'] is None:
            texto = f"{nom}: metricas_diarias.jsonl {a['error'] or 'sin datos'}"
        elif ahora - a['ultima_utc'] > ANALISIS_MAX:
            texto = (f"{nom}: sin fila nueva desde hace {int((ahora - a['ultima_utc']).total_seconds() // 3600)} h "
                     f"(la última, {a['ultima_utc'].astimezone(LOCAL):%d/%m %H:%M})")
        else:
            continue
        lista.append({'clave': f"analisis:{a['nombre']}", 'nivel': 'critico', 'texto': texto})
    return lista


def revisar(con, ahora=None, carpeta_copias=COPIAS, feeds=None, analisis=None):
    """Instantánea completa. ``con`` debe devolver filas como diccionarios (row_factory=dict_row)."""
    ahora = ahora or datetime.now(timezone.utc)
    tamanos, total_bd = _tamanos(con)
    servicios = []
    for s in SERVICIOS:
        fila = con.execute(sql.SQL('SELECT estado FROM {}.estado_recolector WHERE id = 1').format(
            sql.Identifier(s))).fetchone()
        estado = fila['estado'] if fila else None
        alertas_vigentes = con.execute(sql.SQL('''SELECT count(DISTINCT alerta_id) AS n FROM {}.alertas
            WHERE ultima_vista_utc > %s - interval '15 minutes' ''').format(sql.Identifier(s)), (ahora,)).fetchone()['n']
        servicios.append({
            'servicio': s, 'nombre': nombre(s),
            'salud': evaluar(estado, ahora) if estado else {'ok': False, 'motivos': ['sin estado del recolector']},
            'feeds': estado.get('feeds_total') if estado else None,
            'feeds_ok_10min': estado.get('feeds_ok_10min') if estado else None,
            'flujos': {t: _flujo(con, s, t, c, ahora) for t, c in FLUJOS.items()},
            'cola': (estado or {}).get('cola') or {},
            'alertas_vigentes': alertas_vigentes,
            'consultas_24h': _consultas(con, s, ahora),
            'retraso_gps': _retraso_gps(con, s, ahora),
            'bytes': tamanos.get(s, 0)})
    revision = {'generado_utc': ahora, 'servicios': servicios, 'base_de_datos_bytes': total_bd,
                'copias': leer_copias(carpeta_copias), 'disco': leer_disco(carpeta_copias),
                'feeds_publicados': leer_feeds_publicados(ahora=ahora) if feeds is None else feeds,
                'analisis': leer_analisis() if analisis is None else analisis}
    revision['alertas'] = alertas(revision)
    return revision


def alertas(revision):
    """Lista de problemas. Cada uno lleva una clave estable para no avisar dos veces del mismo."""
    ahora = revision['generado_utc']
    lista = []
    for s in revision['servicios']:
        if not s['salud']['ok']:
            motivos = s['salud']['motivos']
            texto = '; '.join(motivos[:2]) + (f' (y {len(motivos) - 2} más)' if len(motivos) > 2 else '')
            lista.append({'clave': f"salud:{s['servicio']}", 'nivel': 'critico', 'servicio': s['servicio'],
                          'texto': f"{s['nombre']}: {texto}"})
        for tabla, f in s['flujos'].items():
            if f['esperado_ahora'] and not f['reciente']:
                desde = f"desde las {hora_local(f['ultima_utc'])}" if f['ultima_utc'] else 'nunca'
                lista.append({'clave': f"sin-datos:{s['servicio']}:{tabla}", 'nivel': 'critico',
                              'servicio': s['servicio'],
                              'texto': f"{s['nombre']}: sin {tabla} {desde}; los días anteriores a esta hora sí llegaban"})
        r = s.get('retraso_gps') or {}
        if (r.get('actual_s') is not None and r.get('normal_s') is not None
                and r['posiciones'] >= RETRASO_MIN_POSICIONES and r['posiciones_normal'] >= RETRASO_MIN_POSICIONES
                and r['actual_s'] - r['normal_s'] > RETRASO_EXTRA_S):
            lista.append({'clave': f"retraso-gps:{s['servicio']}", 'nivel': 'aviso', 'servicio': s['servicio'],
                          'texto': f"{s['nombre']}: el GPS llega con {minutos(r['actual_s'])} de retraso "
                                   f"(lo normal en las 24 h anteriores, {minutos(r['normal_s'])})"})
    copias = revision.get('copias') or {}
    if copias.get('disponible'):
        ultima = copias.get('ultima')
        if not ultima:
            lista.append({'clave': 'copia:ninguna', 'nivel': 'aviso', 'texto': 'Todavía no hay ninguna copia de la base'})
        else:
            fin = datetime.fromisoformat(ultima['fin_utc'].replace('Z', '+00:00'))
            if not ultima.get('ok'):
                lista.append({'clave': 'copia:fallida', 'nivel': 'critico',
                              'texto': f"La última copia falló: {ultima.get('error') or 'sin detalle'}"})
            elif ahora - fin > COPIA_MAX:
                lista.append({'clave': 'copia:antigua', 'nivel': 'critico',
                              'texto': f'La última copia correcta tiene {int((ahora - fin).total_seconds() // 3600)} h'})
    disco = revision.get('disco')
    externa = copias.get('externa', {})
    if externa.get('configurada'):
        try:
            fin = datetime.fromisoformat(externa['fin_utc'].replace('Z', '+00:00'))
            sana = externa.get('ok') and timedelta(0) <= ahora - fin <= COPIA_MAX
        except (KeyError, ValueError, TypeError):
            sana = False
        if not sana:
            lista.append({'clave': 'copia:externa', 'nivel': 'critico',
                          'texto': 'La copia externa configurada está fallida, caducada o sin estado válido'})
    if disco and disco['fraccion'] > DISCO_MAX:
        lista.append({'clave': 'disco', 'nivel': 'critico', 'texto': f"Disco al {disco['fraccion']:.0%}"})
    lista += alertas_feeds(revision.get('feeds_publicados') or [], ahora)
    lista += alertas_analisis(revision.get('analisis') or [], ahora)
    return lista


def miles(n):
    return f'{n:,}'.replace(',', '.')


def tamano(b):
    for unidad in ('B', 'KB', 'MB', 'GB'):
        if b < 1024 or unidad == 'GB':
            return f'{b:.0f} {unidad}' if unidad in ('B', 'KB', 'MB') else f'{b:.1f} {unidad}'
        b /= 1024


def resumenes_operadores(ahora, carpeta=RESUMENES, max_horas=30):
    """Textos recientes que dejan los análisis diarios de los operadores ({'texto', 'generado_utc'})."""
    textos = []
    for ruta in sorted(carpeta.glob('*/*.json')) if carpeta.is_dir() else []:
        try:
            datos = json.loads(ruta.read_text(encoding='utf-8'))
            generado = datetime.fromisoformat(datos['generado_utc'].replace('Z', '+00:00'))
        except (OSError, ValueError, KeyError):
            continue
        if ahora - generado <= timedelta(hours=max_horas) and datos.get('texto'):
            textos.append(datos['texto'])
    return textos


def resumen(revision):
    """Texto corto para el resumen diario."""
    lineas = []
    n = len(revision['alertas'])
    lineas.append('Todo en orden.' if not n else f'{n} alerta(s) activa(s):')
    lineas += [f"· {a['texto']}" for a in revision['alertas']]
    for s in revision['servicios']:
        partes = [f"{miles(f['ultimas_24h'])} {t}" for t, f in s['flujos'].items() if f['ultimas_24h']]
        if partes:
            r = s.get('retraso_gps') or {}
            retraso = (f", GPS publicado con {minutos(r['normal_s'])} de retraso"
                       if r.get('normal_s') is not None and r.get('posiciones_normal', 0) >= RETRASO_MIN_POSICIONES else '')
            lineas.append(f"{s['nombre']}: {' · '.join(partes)} (24 h){retraso}")
    for s in revision['servicios']:
        n = (s.get('cola') or {}).get('cuarentena_fuente')
        if n:
            lineas.append(f"{s['nombre']}: {n} ficheros inválidos publicados por la fuente (conservados en cuarentena)")
    silenciosos = [s['nombre'] for s in revision['servicios']
                   if not any(f['ultimas_24h'] for f in s['flujos'].values())]
    if silenciosos:
        lineas.append(f"Sin datos publicados (feeds vacíos): {len(silenciosos)} operadores")
    ultima = (revision.get('copias') or {}).get('ultima')
    externa = (revision.get('copias') or {}).get('externa', {})
    if not externa.get('configurada'):
        lineas.append('Copia externa: sin configurar; las copias locales no cubren la pérdida del equipo.')
    if ultima and ultima.get('ok'):
        fin = datetime.fromisoformat(ultima['fin_utc'].replace('Z', '+00:00'))
        lineas.append(f"Copia: {fin.astimezone(LOCAL):%d/%m %H:%M}, {tamano(ultima['bytes'])}, "
                      f"restauración verificada ({miles(ultima['total'])} filas)")
    for f in revision.get('feeds_publicados') or []:
        e = f['estado']
        if e:
            cob = f", {e['cobertura']:.0%} de los buses en ruta" if e.get('cobertura') is not None else ''
            valido = 'válido' if (e.get('validacion') or {}).get('ok', True) else 'con errores'
            lineas.append(f"Feed GTFS-RT {f['nombre']}: {e.get('viajes_con_bus', 0)} viajes en ruta y "
                          f"{e.get('viajes_sin_salir', 0)} sin salir{cob}, {valido}")
    for extra in resumenes_operadores(revision['generado_utc']):
        lineas.append(extra)
    lineas.append(f"Base de datos: {tamano(revision['base_de_datos_bytes'])}")
    if revision.get('disco'):
        lineas.append(f"Disco: {revision['disco']['fraccion']:.0%} usado")
    return '\n'.join(lineas)
