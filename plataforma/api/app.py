"""FastAPI: contrato versionado para futuros frontend y trabajos de análisis."""

import logging
import os
import threading
import time
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from enum import Enum
from typing import Annotated

from pathlib import Path

import psycopg
from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from psycopg import sql
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool, PoolTimeout
from pydantic import AwareDatetime

from ..comun import identidad
from ..persistencia.postgres import conexion_config
from ..ingesta.salud import evaluar
from ..ingesta.servicios import ESQUEMAS, SERVICIOS
from ..vigilancia import estado as vigilancia

PANEL = Path(__file__).resolve().parents[1] / 'vigilancia' / 'panel.html'

ORDENES = {
    'posiciones': ('gps_utc', 'operador', 'vehiculo_id'),
    'previsiones': ('recepcion_utc', 'operador', 'viaje_id', 'parada'),
    'alertas': ('ultima_vista_utc', 'operador', 'alerta_id', 'version'),
    'gtfs_versiones': ('descargado_utc', 'operador', 'sha256'),
    'consultas': ('recepcion_utc', 'id'),
}
LEGADO = {'consultas': ('id',), 'posiciones': ('gps_utc', 'fuente', 'vehiculo_id'),
          'retrasos': ('recepcion_utc', 'viaje_id'), 'predicciones': ('id',),
          'evaluacion_posicion': ('gps_utc', 'vehiculo_id'), 'meta': ('clave',)}
Recurso = Enum('Recurso', {t: t for t in ORDENES}, type=str)


def crear_app(dsn=None):
    @asynccontextmanager
    async def lifespan(app):
        # Pool acotado por proceso. Sin conexiones ni efectos laterales al importar el módulo.
        with ConnectionPool(dsn or conexion_config(), min_size=1, max_size=8, timeout=10,
                            kwargs={'row_factory': dict_row, 'options':
                                    '-c default_transaction_read_only=on -c statement_timeout=15000 -c timezone=UTC'}) as pool:
            pool.wait(timeout=30)
            app.state.pool = pool
            yield

    app = FastAPI(title=f'{identidad.NOMBRE} · API', version='1.0.0', lifespan=lifespan, contact=identidad.CONTACTO,
                  description=f'API de lectura de {identidad.NOMBRE}, el transporte de Gipuzkoa ({identidad.WEB}). Horas UTC; fuentes identificadas por servicio y operador. '
                  'Las alertas son versiones históricas, no una afirmación de vigencia actual.')
    origins = [s.strip() for s in os.environ.get('CORS_ORIGINS', '').split(',') if s.strip()]
    if origins:
        app.add_middleware(CORSMiddleware, allow_origins=origins, allow_methods=['GET'], allow_headers=['*'])

    def conexion(request: Request):
        with request.app.state.pool.connection() as con:
            yield con

    Conexion = Annotated[psycopg.Connection, Depends(conexion)]

    def servicio_valido(servicio):
        if servicio not in ESQUEMAS:
            raise HTTPException(404, 'Servicio desconocido')
        return servicio

    async def error_bd(request, exc):
        logging.getLogger(__name__).error('Consulta PostgreSQL fallida: %s', type(exc).__name__)
        return JSONResponse(status_code=503, content={'detail': 'Datos temporalmente no disponibles'})

    app.add_exception_handler(psycopg.Error, error_bd)
    app.add_exception_handler(PoolTimeout, error_bd)

    @app.get('/salud', tags=['Estado'])
    def salud(con: Conexion):
        preparados = con.execute("SELECT count(*) AS n FROM information_schema.tables "
                                 "WHERE table_name='version_esquema' AND table_schema=ANY(%s)",
                                 (list(ESQUEMAS),)).fetchone()['n']
        if preparados != len(ESQUEMAS):
            raise HTTPException(503, 'Faltan migraciones de la base de datos')
        return {'ok': True, 'base_de_datos': 'postgresql', 'version_api': 'v1'}

    @app.get('/api/v1/servicios', tags=['Estado'])
    def servicios(con: Conexion):
        resultado = []
        for servicio in ESQUEMAS:
            fila = con.execute(sql.SQL('SELECT estado FROM {}.estado_recolector WHERE id=1')
                               .format(sql.Identifier(servicio))).fetchone()
            estado = fila['estado'] if fila else None
            resultado.append({'servicio': servicio, 'habitual': servicio in SERVICIOS,
                              'salud': evaluar(estado) if estado else {'ok': False, 'motivos': ['sin estado']},
                              'estado': estado})
        return {'datos': resultado}

    cache = {'instante': 0.0, 'datos': None}
    candado = threading.Lock()

    @app.get('/panel', include_in_schema=False)
    def panel():
        return FileResponse(PANEL, media_type='text/html; charset=utf-8', headers={'Cache-Control': 'no-cache'})

    @app.get('/api/v1/panel', tags=['Estado'])
    def estado_panel(con: Conexion):
        """Estado de la recogida por operador, copias, disco y alertas activas (caché de 30 s)."""
        with candado:
            if cache['datos'] is None or time.monotonic() - cache['instante'] > 30:
                cache['datos'] = vigilancia.revisar(con)
                cache['instante'] = time.monotonic()
            return cache['datos']

    @app.get('/api/v1/operadores', tags=['Catálogo'])
    def operadores(con: Conexion):
        salida = []
        for servicio in ESQUEMAS:
            consulta = sql.SQL('SELECT DISTINCT operador FROM ({} ) AS ops ORDER BY operador').format(
                sql.SQL(' UNION ').join(sql.SQL('SELECT operador FROM {}.{}').format(
                    sql.Identifier(servicio), sql.Identifier(t)) for t in ORDENES))
            salida.extend({'servicio': servicio, 'operador': f['operador']} for f in con.execute(consulta))
        return {'datos': salida}

    @app.get('/api/v1/legado/dbus/{tabla}', tags=['Histórico original'])
    def legado(tabla: str, con: Conexion, limite: int = Query(100, ge=1, le=1000),
               offset: int = Query(0, ge=0, le=100000)):
        if tabla not in LEGADO:
            raise HTTPException(404, 'Tabla histórica desconocida')
        existe = con.execute('SELECT to_regclass(%s) AS tabla', ('legado_dbus.' + tabla,)).fetchone()['tabla']
        if not existe:
            raise HTTPException(404, 'Histórico de Dbus todavía no importado')
        filas = con.execute(sql.SQL('SELECT * FROM legado_dbus.{} ORDER BY {} LIMIT %s OFFSET %s').format(
            sql.Identifier(tabla), sql.SQL(',').join(sql.Identifier(c) for c in LEGADO[tabla])),
            (limite + 1, offset)).fetchall()
        return pagina(filas, limite, offset)

    def pagina(filas, limite, offset):
        return {'datos': filas[:limite], 'limite': limite, 'offset': offset,
                'siguiente_offset': offset + limite if len(filas) > limite else None}

    def consultar(recurso, servicio, con, operador, desde, hasta, limite, offset):
        tabla = recurso.value
        seleccion = [servicio_valido(servicio)] if servicio else list(SERVICIOS)
        if desde and hasta and desde > hasta:
            raise HTTPException(422, 'desde debe ser anterior o igual a hasta')
        # Evitar respuestas/costes sin límite. Los GTFS incluyen todo el catálogo por defecto.
        hasta = hasta or datetime.now(timezone.utc)
        desde = desde or (hasta - timedelta(days=1) if tabla != 'gtfs_versiones' else None)
        campo = ORDENES[tabla][0]
        filtros = [sql.SQL('{} <= %s').format(sql.Identifier(campo))]
        valores = [hasta]
        if desde:
            filtros.append(sql.SQL('{} >= %s').format(sql.Identifier(campo)))
            valores.append(desde)
        if operador:
            filtros.append(sql.SQL('operador = %s'))
            valores.append(operador)
        partes, parametros = [], []
        for s in seleccion:
            partes.append(sql.SQL('SELECT %s::text AS servicio, * FROM {}.{} WHERE {}').format(
                sql.Identifier(s), sql.Identifier(tabla), sql.SQL(' AND ').join(filtros)))
            parametros.extend([s, *valores])
        orden = sql.SQL(',').join(sql.SQL('{} DESC').format(sql.Identifier(c)) for c in ORDENES[tabla])
        query = sql.SQL('SELECT * FROM ({}) AS datos ORDER BY {}, servicio LIMIT %s OFFSET %s').format(
            sql.SQL(' UNION ALL ').join(partes), orden)
        filas = con.execute(query, [*parametros, limite + 1, offset]).fetchall()
        return {**pagina(filas, limite, offset), 'desde': desde, 'hasta': hasta}

    @app.get('/api/v1/servicios/{servicio}/{recurso}', tags=['Datos por servicio'])
    def por_servicio(servicio: str, recurso: Recurso, con: Conexion, operador: str | None = None,
                     desde: AwareDatetime | None = None, hasta: AwareDatetime | None = None,
                     limite: int = Query(100, ge=1, le=1000), offset: int = Query(0, ge=0, le=100000)):
        return consultar(recurso, servicio, con, operador, desde, hasta, limite, offset)

    @app.get('/api/v1/{recurso}', tags=['Datos multimodales'])
    def multimodal(recurso: Recurso, con: Conexion, servicio: str | None = None, operador: str | None = None,
                   desde: AwareDatetime | None = None, hasta: AwareDatetime | None = None,
                   limite: int = Query(100, ge=1, le=1000), offset: int = Query(0, ge=0, le=100000)):
        return consultar(recurso, servicio, con, operador, desde, hasta, limite, offset)

    return app


app = crear_app()
