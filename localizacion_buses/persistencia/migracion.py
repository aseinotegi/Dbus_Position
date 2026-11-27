"""Importación repetible de SQLite: copia consistente, claves verificadas y originales intactos."""

import argparse
import hashlib
import json
import sqlite3
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

import psycopg
from psycopg import sql
from psycopg.types.json import Jsonb

from .postgres import conexion_config, inicializar, insertar, TABLAS
from ..recopilacion_red.servicios import servicio_de

CLAVES = {'consultas': ('origen', 'origen_id'), 'posiciones': ('operador', 'vehiculo_id', 'gps_utc'),
          'previsiones': ('operador', 'viaje_id', 'parada', 'recepcion_utc'),
          'alertas': ('operador', 'alerta_id', 'version'), 'gtfs_versiones': ('operador', 'sha256')}
TABLAS_DBUS = ('consultas', 'posiciones', 'retrasos', 'predicciones', 'evaluacion_posicion', 'meta')


def copia_sqlite(origen, destino):
    """SQLite backup incorpora el WAL; copiar solo el fichero .sqlite perdería datos recientes."""
    destino.parent.mkdir(parents=True, exist_ok=True)
    if destino.exists():
        raise FileExistsError(destino)
    src = sqlite3.connect(origen.resolve().as_uri() + '?mode=ro', uri=True)
    dst = sqlite3.connect(destino)
    try:
        src.backup(dst, pages=256)
        if dst.execute('PRAGMA integrity_check').fetchone()[0] != 'ok':
            raise RuntimeError('Copia SQLite no íntegra')
    finally:
        src.close()
        dst.close()
    huella = hashlib.sha256()
    with destino.open('rb') as archivo:
        for bloque in iter(lambda: archivo.read(1024 * 1024), b''):
            huella.update(bloque)
    return huella.hexdigest()


def lote_verificado(con, esquema, tabla, filas, claves, conflicto='ON CONFLICT DO NOTHING'):
    """Verifica todas las claves de cada lote, sin confundir filas antiguas con nuevas."""
    con.execute(sql.SQL('SET LOCAL search_path TO {}').format(sql.Identifier(esquema)))
    con.execute('DROP TABLE IF EXISTS pg_temp.lote_importacion')
    columnas = sql.SQL(',').join(map(sql.Identifier, filas[0]))
    con.execute(sql.SQL('CREATE TEMP TABLE lote_importacion ON COMMIT DROP AS SELECT {} FROM {} WITH NO DATA')
                .format(columnas, sql.Identifier(tabla)))
    insertar(con, 'lote_importacion', filas)
    nuevos = con.execute(sql.SQL('INSERT INTO {} ({}) SELECT {} FROM lote_importacion ').format(
        sql.Identifier(tabla), columnas, columnas) + sql.SQL(conflicto)).rowcount
    faltan = con.execute(sql.SQL('SELECT count(*) FROM (SELECT {} FROM lote_importacion EXCEPT '
                                'SELECT {} FROM {}) AS faltan').format(
        sql.SQL(',').join(map(sql.Identifier, claves)), sql.SQL(',').join(map(sql.Identifier, claves)),
        sql.Identifier(tabla))).fetchone()[0]
    if faltan:
        raise RuntimeError(f'Migración incompleta: {esquema}.{tabla}, {faltan} claves ausentes')
    return nuevos


def importar_red(ruta, con, origen):
    informe = {}
    src = sqlite3.connect(ruta)
    src.row_factory = sqlite3.Row
    try:
        for tabla in TABLAS:
            leidas = nuevas = 0
            cursor = src.execute(f'SELECT * FROM "{tabla}"')
            while bloque := cursor.fetchmany(2000):
                grupos = defaultdict(list)
                for registro in bloque:
                    fila = dict(registro)
                    servicio = servicio_de(fila['operador'].removesuffix(':netex'))
                    if tabla == 'consultas':
                        fila.update(origen=origen, origen_id=fila.pop('id'))
                    if tabla == 'alertas':
                        for campo in ('periodos', 'afectados', 'textos'):
                            fila[campo] = Jsonb(json.loads(fila[campo])) if fila[campo] else None
                    if tabla == 'gtfs_versiones':
                        fila['almacen'] = 'legado'
                    grupos[servicio].append(fila)
                for servicio, filas in grupos.items():
                    conflicto = ('ON CONFLICT (operador,alerta_id,version) DO UPDATE SET '
                                 'primera_vista_utc=LEAST(alertas.primera_vista_utc,EXCLUDED.primera_vista_utc), '
                                 'ultima_vista_utc=GREATEST(alertas.ultima_vista_utc,EXCLUDED.ultima_vista_utc)'
                                 if tabla == 'alertas' else 'ON CONFLICT DO NOTHING')
                    nuevas += lote_verificado(con, servicio, tabla, filas, CLAVES[tabla], conflicto)
                leidas += len(bloque)
            informe[tabla] = {'origen': leidas, 'claves_verificadas': leidas, 'insertadas_o_actualizadas': nuevas}
    finally:
        src.close()
    return informe


def importar_dbus(ruta, con):
    """Conserva íntegro el esquema especializado del antiguo mapa (incluidas evaluaciones)."""
    con.execute('CREATE SCHEMA IF NOT EXISTS legado_dbus')
    src = sqlite3.connect(ruta)
    src.row_factory = sqlite3.Row
    informe = {}
    try:
        for tabla in TABLAS_DBUS:
            columnas = src.execute(f'PRAGMA table_info("{tabla}")').fetchall()
            if not columnas:
                raise ValueError(f'Falta la tabla histórica {tabla}')
            claves = [c['name'] for c in sorted(columnas, key=lambda c: c['pk']) if c['pk']]
            tipos = {'TEXT': 'TEXT', 'INTEGER': 'BIGINT', 'REAL': 'DOUBLE PRECISION'}
            definiciones = [sql.SQL('{} {}').format(sql.Identifier(c['name']), sql.SQL(tipos[c['type']])) for c in columnas]
            definiciones.append(sql.SQL('PRIMARY KEY ({})').format(sql.SQL(',').join(map(sql.Identifier, claves))))
            con.execute(sql.SQL('CREATE TABLE IF NOT EXISTS legado_dbus.{} ({})').format(
                sql.Identifier(tabla), sql.SQL(',').join(definiciones)))
            leidas = nuevas = 0
            cursor = src.execute(f'SELECT * FROM "{tabla}"')
            while bloque := cursor.fetchmany(2000):
                filas = [dict(r) for r in bloque]
                # Algunas tablas originales (meta/evaluaciones) pueden actualizar una clave existente.
                cambios = [c['name'] for c in columnas if c['name'] not in claves]
                conflicto = sql.SQL('ON CONFLICT ({}) DO UPDATE SET {}').format(
                    sql.SQL(',').join(map(sql.Identifier, claves)),
                    sql.SQL(',').join(sql.SQL('{}=EXCLUDED.{}').format(sql.Identifier(c), sql.Identifier(c))
                                      for c in cambios)).as_string(con)
                nuevas += lote_verificado(con, 'legado_dbus', tabla, filas, claves, conflicto)
                leidas += len(filas)
            informe[tabla] = {'origen': leidas, 'claves_verificadas': leidas, 'insertadas_o_actualizadas': nuevas}
    finally:
        src.close()
    return informe


def migrar(raiz, destino, dsn=None, origen='sqlite-original'):
    inicializar(dsn)
    destino.mkdir(parents=True, exist_ok=False)
    informe = {'origen': origen, 'copias': {}, 'tablas': {}}
    trabajos = []
    for nombre, relativo, funcion in (('red', 'red/red.sqlite', importar_red),
                                      ('dbus', 'historico.sqlite', importar_dbus)):
        fuente = raiz / relativo
        if not fuente.is_file():
            continue
        copia = destino / (nombre + '.sqlite')
        informe['copias'][nombre] = {'fichero': str(copia), 'sha256': copia_sqlite(fuente, copia)}
        trabajos.append((nombre, copia, funcion))
    if not trabajos:
        raise FileNotFoundError(f'No hay históricos SQLite en {raiz}')
    with psycopg.connect(dsn or conexion_config()) as con:
        con.execute("SELECT pg_advisory_xact_lock(hashtext('transporte:importacion'))")
        for nombre, copia, funcion in trabajos:
            informe['tablas'][nombre] = funcion(copia, con, origen) if nombre == 'red' else funcion(copia, con)
    informe['ok'] = True
    (destino / 'informe.json').write_text(json.dumps(informe, ensure_ascii=False, indent=2), encoding='utf-8')
    return informe


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--datos-originales', type=Path, default=Path('/legado'))
    ap.add_argument('--copias', type=Path, default=Path('/app/datos/migraciones'))
    ap.add_argument('--origen', default='sqlite-original', help='identidad estable; mantenerla al repetir una importación')
    args = ap.parse_args()
    destino = args.copias / datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    print(json.dumps(migrar(args.datos_originales, destino, origen=args.origen), ensure_ascii=False, indent=2))
    return 0
