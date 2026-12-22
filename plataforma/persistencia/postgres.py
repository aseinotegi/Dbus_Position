"""Almacén de ingestión. Un esquema por servicio, transacciones y deduplicación persistente."""

import os
import json
from datetime import timedelta
from contextlib import contextmanager
from pathlib import Path

import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo
from psycopg.types.json import Jsonb
from psycopg_pool import ConnectionPool

from ..ingesta.almacen_red import _hash
from ..ingesta.moveuskadi import iso
from ..ingesta.servicios import ESQUEMAS

TABLAS = ('posiciones', 'previsiones', 'alertas', 'gtfs_versiones', 'consultas')
# Qué viajes salen en cada lectura del feed de previsiones (#537), para los servicios cuyo tiempo real lo usa: Renfe
# publica solo la estación siguiente y sin esto no se distingue «no ha cambiado nada» de «ya no da este tren»; con
# Renfe y Euskotren, además, la edad del dato es desde la última vez que el operador dio el viaje (#537 D).
CON_VIAJES_VISTOS = ('renfe', 'euskotren')
# Un viaje que vuelve a salir antes de HUECO_VISTO alarga su tramo; después, abre otro. No más que el CADUCA de quien
# lo lee (Renfe: 2 min): así un hueco que se une nunca habría caducado y repetir un instante pasado da lo mismo.
HUECO_VISTO = timedelta(minutes=2)
# Alarga el último tramo de cada viaje o abre uno nuevo. Repetir la misma captura no cambia nada (GREATEST y
# ON CONFLICT), y una captura antigua dentro de un tramo ya lo encuentra.
VISTOS = '''WITH v AS (SELECT DISTINCT unnest(%(viajes)s::text[]) AS viaje_id),
alargados AS (
    UPDATE viajes_vistos t SET ultima_vista_utc = GREATEST(t.ultima_vista_utc, %(r)s)
    FROM v WHERE t.operador = %(op)s AND t.viaje_id = v.viaje_id AND t.primera_vista_utc <= %(r)s
      AND t.ultima_vista_utc >= %(r)s - %(hueco)s
    RETURNING t.viaje_id)
INSERT INTO viajes_vistos (operador, viaje_id, primera_vista_utc, ultima_vista_utc)
SELECT %(op)s, viaje_id, %(r)s, %(r)s FROM v WHERE viaje_id NOT IN (SELECT viaje_id FROM alargados)
ON CONFLICT DO NOTHING'''


def conexion_config():
    """Parámetros separados: las contraseñas no necesitan escapar caracteres de una URL."""
    fichero = os.environ.get('PGPASSWORD_FILE')
    password = Path(fichero).read_text(encoding='utf-8').strip() if fichero else os.environ.get('PGPASSWORD', '')
    return os.environ.get('DATABASE_URL') or make_conninfo(
        host=os.environ.get('PGHOST', 'postgres'), port=os.environ.get('PGPORT', '5432'),
        dbname=os.environ.get('PGDATABASE', 'transporte'), user=os.environ.get('PGUSER', 'transporte'),
        password=password, connect_timeout=10)


def inicializar(dsn=None):
    with psycopg.connect(dsn or conexion_config()) as con:
        con.execute("SELECT pg_advisory_xact_lock(hashtext('transporte:migraciones'))")
        for esquema in ESQUEMAS:
            con.execute(sql.SQL('CREATE SCHEMA IF NOT EXISTS {}').format(sql.Identifier(esquema)))
            con.execute(sql.SQL('SET LOCAL search_path TO {}').format(sql.Identifier(esquema)))
            con.execute(Path(__file__).with_name('esquema.sql').read_text(encoding='utf-8'))
        if os.environ.get('PG_ROLES_DIR'):
            from .permisos import configurar
            configurar(con, os.environ['PG_ROLES_DIR'])


def insertar(con, tabla, filas, conflicto='ON CONFLICT DO NOTHING'):
    if not filas:
        return 0
    columnas = list(filas[0])
    consulta = sql.SQL('INSERT INTO {} ({}) VALUES ({}) ').format(
        sql.Identifier(tabla), sql.SQL(',').join(map(sql.Identifier, columnas)),
        sql.SQL(',').join(sql.Placeholder() for _ in columnas)) + sql.SQL(conflicto)
    with con.cursor() as cur:
        cur.executemany(consulta, [[fila[c] for c in columnas] for fila in filas])
        return cur.rowcount


class AlmacenPostgres:
    def __init__(self, servicio, dsn=None):
        if servicio not in ESQUEMAS:
            raise ValueError('Esquema desconocido')
        self.servicio = servicio
        self.dsn = dsn or conexion_config()
        self.pool = ConnectionPool(self.dsn, min_size=1, max_size=2, timeout=15,
                                   kwargs={'options': f'-c search_path={servicio} -c timezone=UTC'}, open=True)
        self.pool.wait(timeout=30)
        self.exclusiva = None

    @contextmanager
    def transaccion(self):
        with self.pool.connection() as con:
            yield con

    def adquirir(self):
        """Una única instancia por servicio, también si se arranca otro proyecto Compose."""
        self.exclusiva = psycopg.connect(self.dsn, autocommit=True)
        ok = self.exclusiva.execute('SELECT pg_try_advisory_lock(hashtext(%s))',
                                    ('recolector:' + self.servicio,)).fetchone()[0]
        if not ok:
            self.exclusiva.close()
            self.exclusiva = None
            raise RuntimeError(f'Ya hay un recolector activo para {self.servicio}')

    def comprobar_exclusiva(self):
        if self.exclusiva:
            self.exclusiva.execute('SELECT 1')  # Si se perdió la sesión, salir y readquirir al reiniciar.

    def cerrar(self):
        if self.exclusiva:
            self.exclusiva.close()
        self.pool.close()

    def consulta(self, operador, feed, recepcion, estado, http=None, bytes_=None, sha256=None, hora_feed=None,
                 entidades=None, nuevas=None, duracion_ms=None, error=None):
        with self.transaccion() as con:
            insertar(con, 'consultas', [dict(operador=operador, feed=feed, recepcion_utc=recepcion, estado=estado,
                      http=http, bytes=bytes_, sha256=sha256, hora_feed_utc=hora_feed, entidades=entidades,
                      nuevas=nuevas, duracion_ms=duracion_ms, error=error)])

    def posiciones(self, operador, recepcion, filas):
        datos = []
        for f in filas:
            if not f['vehiculo_id'] or f['lat'] is None:
                continue
            fila = {k: f[k] for k in ('vehiculo_id', 'ruta', 'viaje_id', 'sentido', 'inicio', 'etiqueta',
                    'lat', 'lon', 'rumbo', 'velocidad', 'parada', 'secuencia', 'estado_parada',
                    'ocupacion', 'ocupacion_pct')}
            fila.update(operador=operador, gps_utc=f['gps'] or recepcion, recepcion_utc=recepcion)
            datos.append(fila)
        with self.transaccion() as con:
            return insertar(con, 'posiciones', datos)

    def previsiones(self, operador, recepcion, filas):
        nuevas = []
        with self.transaccion() as con:
            for f in filas:
                if not f['viaje_id']:
                    continue
                parada = f['parada'] or '*'
                # «inicio» (fecha y hora de salida) distingue el mismo trip_id en días distintos: varios
                # operadores repiten los trip_id cada día y, sin él, el mismo retraso de otro día no se guardaría.
                huella = _hash([f[k] for k in ('llegada_retraso', 'llegada', 'salida_retraso', 'salida',
                                               'retraso_viaje', 'relacion_parada', 'inicio')])
                cambio = con.execute('''INSERT INTO previsiones_actuales VALUES (%s,%s,%s,%s)
                    ON CONFLICT (operador,viaje_id,parada) DO UPDATE SET huella=EXCLUDED.huella
                    WHERE previsiones_actuales.huella <> EXCLUDED.huella RETURNING 1''',
                    (operador, f['viaje_id'], parada, huella)).fetchone()
                if not cambio:
                    continue
                fila = {k: f[k] for k in ('viaje_id', 'ruta', 'inicio', 'secuencia', 'vehiculo_id',
                        'retraso_viaje', 'llegada_retraso', 'salida_retraso')}
                fila.update(operador=operador, parada=parada, recepcion_utc=recepcion, hora_utc=f['hora'],
                            llegada_utc=f['llegada'], salida_utc=f['salida'], relacion=f['relacion_parada'])
                nuevas.append(fila)
            viajes = sorted({f['viaje_id'] for f in filas if f['viaje_id']})
            if viajes and self.servicio in CON_VIAJES_VISTOS:
                con.execute(VISTOS, {'viajes': viajes, 'r': recepcion, 'op': operador, 'hueco': HUECO_VISTO})
            return insertar(con, 'previsiones', nuevas)

    def alertas(self, operador, recepcion, lista):
        datos = []
        for a in lista:
            contenido = {k: a[k] for k in ('causa', 'efecto', 'cabecera', 'descripcion', 'url', 'periodos', 'afectados')}
            version = _hash(contenido)
            fila = {k: a[k] for k in ('causa', 'efecto', 'cabecera', 'descripcion', 'url')}
            # Los lectores expresan los periodos como fechas; JSON usa el mismo ISO del archivo histórico.
            fila.update({k: Jsonb(json.loads(json.dumps(a[k], default=iso))) for k in ('periodos', 'afectados', 'textos')})
            fila.update(operador=operador, alerta_id=a['alerta_id'] or version, version=version,
                        primera_vista_utc=recepcion, ultima_vista_utc=recepcion)
            datos.append(fila)
        with self.transaccion() as con:
            return insertar(con, 'alertas', datos, '''ON CONFLICT (operador,alerta_id,version) DO UPDATE
                SET ultima_vista_utc=GREATEST(alertas.ultima_vista_utc,EXCLUDED.ultima_vista_utc)''')

    def gtfs_version(self, operador, sha256, recepcion, fichero, bytes_):
        with self.transaccion() as con:
            return insertar(con, 'gtfs_versiones', [dict(operador=operador, sha256=sha256,
                descargado_utc=recepcion, fichero=fichero, bytes=bytes_, almacen='operador')],
                '''ON CONFLICT (operador,sha256) DO UPDATE SET fichero=EXCLUDED.fichero, almacen=EXCLUDED.almacen''')

    def guardar_estado(self, estado):
        with self.transaccion() as con:
            con.execute('''INSERT INTO estado_recolector VALUES (1,%s)
                ON CONFLICT (id) DO UPDATE SET estado=EXCLUDED.estado''', (Jsonb(estado),))

    def resumen(self):
        """Filas aproximadas por tabla según las estadísticas de PostgreSQL (``reltuples``).

        Se llama cada pocos minutos desde cada recolector: un COUNT(*) recorrería tablas que crecen a millones de
        filas. La cifra la actualiza autovacuum/ANALYZE; -1 (tabla aún sin analizar) se muestra como 0.
        """
        with self.transaccion() as con:
            filas = con.execute('''SELECT c.relname, GREATEST(c.reltuples, 0)::bigint FROM pg_class c
                JOIN pg_namespace n ON n.oid = c.relnamespace
                WHERE n.nspname = %s AND c.relkind = 'r' AND c.relname = ANY(%s)''',
                (self.servicio, [t for t in TABLAS if t != 'consultas'])).fetchall()
        return {tabla: {'aprox.': n} for tabla, n in filas}


def main():
    inicializar()
    print('PostgreSQL: esquemas de los servicios preparados (versión 1).')
    return 0
