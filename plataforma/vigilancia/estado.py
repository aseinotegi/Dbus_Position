"""Estado de la recogida: qué llega, qué falta y qué está en riesgo. Lo usan el panel (/panel) y el vigilante.

Todo se calcula con consultas acotadas por índices de tiempo, para que revisar trece operadores cueste poco
aunque las tablas crezcan a millones de filas.
"""

import json
import math
import os
import shutil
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


def revisar(con, ahora=None, carpeta_copias=COPIAS):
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
            'alertas_vigentes': alertas_vigentes,
            'consultas_24h': _consultas(con, s, ahora),
            'bytes': tamanos.get(s, 0)})
    revision = {'generado_utc': ahora, 'servicios': servicios, 'base_de_datos_bytes': total_bd,
                'copias': leer_copias(carpeta_copias), 'disco': leer_disco(carpeta_copias)}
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
            lineas.append(f"{s['nombre']}: {' · '.join(partes)} (24 h)")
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
    for extra in resumenes_operadores(revision['generado_utc']):
        lineas.append(extra)
    lineas.append(f"Base de datos: {tamano(revision['base_de_datos_bytes'])}")
    if revision.get('disco'):
        lineas.append(f"Disco: {revision['disco']['fraccion']:.0%} usado")
    return '\n'.join(lineas)
