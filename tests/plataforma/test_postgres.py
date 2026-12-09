"""Integración real: TEST_DATABASE_URL debe apuntar a una BD desechable, nunca a producción."""

import os
import tempfile
import unittest
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

DSN = os.environ.get('TEST_DATABASE_URL')


@unittest.skipUnless(DSN, 'requiere PostgreSQL de pruebas: TEST_DATABASE_URL')
class TestPostgres(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from tests.verificar import comprobar_base
        comprobar_base(DSN)
        import psycopg
        from plataforma.persistencia.postgres import inicializar
        cls.psycopg = psycopg
        inicializar(DSN)
        inicializar(DSN)  # migración de esquema repetible

    def setUp(self):
        from plataforma.persistencia.postgres import AlmacenPostgres
        self.alm = AlmacenPostgres('dbus', DSN)
        self.addCleanup(self.alm.cerrar)
        self.ahora = datetime.now(timezone.utc)
        self.operador = 'test-' + uuid.uuid4().hex

    def prevision(self):
        return {'viaje_id': 'test-viaje', 'parada': 'S1', 'ruta': '8', 'inicio': None, 'secuencia': 1,
                'vehiculo_id': 'bus', 'hora': None, 'retraso_viaje': None, 'llegada_retraso': 60,
                'llegada': None, 'salida_retraso': None, 'salida': None, 'relacion_parada': 0}

    def test_deduplicacion_persistente_y_rollback(self):
        fila = self.prevision()
        self.assertEqual(self.alm.previsiones(self.operador, self.ahora, [fila]), 1)
        from plataforma.persistencia.postgres import AlmacenPostgres
        otro = AlmacenPostgres('dbus', DSN)
        try:
            self.assertEqual(otro.previsiones(self.operador, self.ahora + timedelta(seconds=1), [fila]), 0)
            self.assertEqual(otro.previsiones(self.operador, self.ahora + timedelta(seconds=2),
                                            [dict(fila, llegada_retraso=120)]), 1)
            invalida = dict(fila, viaje_id='rollback', secuencia='no-entero')
            with self.assertRaises(self.psycopg.Error):
                otro.previsiones(self.operador, self.ahora, [invalida])
            self.assertEqual(otro.previsiones(self.operador, self.ahora, [dict(invalida, secuencia=1)]), 1)
        finally:
            otro.cerrar()

    def test_mismo_viaje_otro_dia_se_guarda(self):
        # Los operadores repiten trip_id cada día: el mismo retraso en la misma parada otro día es dato nuevo.
        lunes = dict(self.prevision(), inicio='20261130 12:44:00', salida_retraso=0)
        martes = dict(lunes, inicio='20261201 12:44:00')
        self.assertEqual(self.alm.previsiones(self.operador, self.ahora, [lunes]), 1)
        self.assertEqual(self.alm.previsiones(self.operador, self.ahora + timedelta(seconds=30), [lunes]), 0)
        self.assertEqual(self.alm.previsiones(self.operador, self.ahora + timedelta(days=1), [martes]), 1)

    def test_retraso_del_gps_y_ultimo_lote(self):
        from types import SimpleNamespace
        from psycopg.rows import dict_row
        from operadores.dbus.backend.mapa.origen_postgres import OrigenPostgres
        from plataforma.vigilancia import estado
        # Fechas del año 2001: ninguna otra prueba escribe ahí
        ahora = datetime(2001, 3, 1, 12, 0, tzinfo=timezone.utc)
        fila = {k: None for k in ('ruta', 'viaje_id', 'sentido', 'inicio', 'etiqueta', 'rumbo', 'velocidad', 'parada',
                                  'secuencia', 'estado_parada', 'ocupacion', 'ocupacion_pct')}
        for minuto in range(20, 24 * 60, 2):                     # normal: 100 s
            rec = ahora - timedelta(minutes=minuto)
            self.alm.posiciones(self.operador, rec, [dict(fila, vehiculo_id='n', lat=43.3, lon=-2.0,
                                                          gps=rec - timedelta(seconds=100))])
        for k in range(40):                                      # últimos 15 min: 200 s
            rec = ahora - timedelta(seconds=10 + 20 * k)
            self.alm.posiciones(self.operador, rec, [dict(fila, vehiculo_id=f'r{k}', lat=43.3, lon=-2.0,
                                                          gps=rec - timedelta(seconds=200))])
        with self.psycopg.connect(DSN, row_factory=dict_row) as con:
            r = estado._retraso_gps(con, 'dbus', ahora)
        self.assertGreaterEqual(r['posiciones'], 40)
        self.assertAlmostEqual(r['actual_s'], 200)
        self.assertAlmostEqual(r['normal_s'], 100)
        # El mapa ve en seguida que el recolector ha guardado un fichero nuevo de posiciones
        recien = datetime.now(timezone.utc)
        self.alm.consulta('dbus', 'posiciones', recien, 'ok')
        self.assertGreaterEqual(OrigenPostgres(SimpleNamespace(resumen={}), DSN).ultima_recepcion(), recien)

    def test_exclusion_mutua(self):
        from plataforma.persistencia.postgres import AlmacenPostgres
        self.alm.adquirir()
        otro = AlmacenPostgres('dbus', DSN)
        try:
            with self.assertRaises(RuntimeError):
                otro.adquirir()
        finally:
            otro.cerrar()

    def test_buzon_recupera_capturas_distintas_tras_fallo_y_reinicio(self):
        import argparse
        from unittest.mock import patch
        from plataforma.ingesta import recolector
        from tests.operadores.dbus.test_piloto import _gtfs
        feed = {'url': 'https://fuente.example/rt', 'operador': self.operador, 'tipo': 'posiciones'}

        def crear():
            rec = recolector.Recolector(argparse.Namespace(servicio='dbus', almacen='postgres', sin_brutos=False))
            rec.estado[feed['url']] = dict(consultas=0, cambios=0, sin_cambios=0, errores=0,
                errores_seguidos=0, etag=None, last_modified=None, sha256=None)
            return rec

        with tempfile.TemporaryDirectory() as carpeta, patch.object(recolector, 'RED', Path(carpeta)), \
             patch('plataforma.persistencia.postgres.AlmacenPostgres', return_value=self.alm):
            rec = crear()
            fila = dict(trip='T1', route='8', lat=43.3, lon=-1.9, ts=int(self.ahora.timestamp()), id='bus')
            a = _gtfs([fila])
            b = _gtfs([dict(fila, ts=fila['ts'] + 1, lat=43.301)])
            with patch.object(recolector, 'descargar_condicional', return_value=(200, a, 'a', None)), \
                 patch.object(self.alm, 'posiciones', side_effect=self.psycopg.OperationalError('base caída')):
                rec.consultar(feed)
            self.assertEqual(len(rec.buzon.pendientes()), 1)
            nuevo = crear()  # solo sobrevive el buzón en disco, no el estado de memoria
            with patch.object(recolector, 'descargar_condicional', return_value=(200, b, 'b', None)):
                nuevo.consultar(feed)
            self.assertFalse(nuevo.buzon.pendientes())
            with self.alm.transaccion() as con:
                self.assertEqual(con.execute('SELECT count(*) FROM posiciones WHERE operador=%s',
                                              (self.operador,)).fetchone()[0], 2)
            # Simular la repetición de una captura ya incorporada (caída antes de confirmar el buzón).
            nuevo.buzon.encolar(feed, a, self.ahora)
            nuevo.reprocesar()
            with self.alm.transaccion() as con:
                self.assertEqual(con.execute('SELECT count(*) FROM posiciones WHERE operador=%s',
                                              (self.operador,)).fetchone()[0], 2)

    def test_posiciones_alertas_y_estados_aislados(self):
        from plataforma.persistencia.postgres import AlmacenPostgres
        fila = dict(vehiculo_id='test-bus', gps=self.ahora, ruta='8', viaje_id='v', sentido=0,
                    inicio=None, etiqueta=None, lat=43.3, lon=-1.9, rumbo=None, velocidad=None,
                    parada=None, secuencia=1, estado_parada=None, ocupacion=None, ocupacion_pct=None)
        self.assertEqual(self.alm.posiciones(self.operador, self.ahora, [fila]), 1)
        self.assertEqual(self.alm.posiciones(self.operador, self.ahora, [fila]), 0)
        alerta = dict(alerta_id='test-alerta', causa='UNKNOWN_CAUSE', efecto='OTHER_EFFECT',
                      cabecera='Obras', descripcion='Prueba', url=None, periodos=[{'inicio': self.ahora}],
                      afectados=[], textos={})
        self.alm.alertas(self.operador, self.ahora, [alerta])
        self.alm.alertas(self.operador, self.ahora + timedelta(minutes=1), [alerta])
        with self.alm.transaccion() as con:
            total = con.execute('SELECT count(*), max(ultima_vista_utc) FROM alertas WHERE operador=%s', (self.operador,)).fetchone()
            self.assertEqual(total, (1, self.ahora + timedelta(minutes=1)))
        self.alm.guardar_estado({'servicio': 'dbus', 'prueba': True})
        otro = AlmacenPostgres('renfe', DSN)
        try:
            with otro.transaccion() as con:
                self.assertEqual(con.execute('SELECT count(*) FROM posiciones WHERE operador=%s', (self.operador,)).fetchone()[0], 0)
                self.assertIsNone(con.execute('SELECT estado FROM estado_recolector').fetchone())
        finally:
            otro.cerrar()

    def test_avisos_de_renfe_desde_la_base(self):
        # C2 (8/12/2026): el planificador lee renfe.alertas tal como las guarda el recolector
        from plataforma.persistencia.postgres import AlmacenPostgres
        from plataforma.planificador import avisos
        renfe = AlmacenPostgres('renfe', DSN)
        self.addCleanup(renfe.cerrar)
        clave = 'test-' + uuid.uuid4().hex
        base = dict(causa='UNKNOWN_CAUSE', efecto='OTHER_EFFECT', cabecera=None, url=None, textos={})
        renfe.alertas('renfe-cercanias', self.ahora, [
            dict(base, alerta_id=clave + '-a', descripcion='Igogailua // Ascensor fuera de servicio',
                 periodos=[[self.ahora - timedelta(hours=1), None]], afectados=[{'parada': '11511'}]),
            dict(base, alerta_id=clave + '-b', descripcion='Pasado', periodos=[[self.ahora - timedelta(days=2),
                 self.ahora - timedelta(days=1)]], afectados=[{'ruta': '61T0001C1'}]),
            dict(base, alerta_id=clave + '-c', descripcion='Otro núcleo', periodos=[],
                 afectados=[{'ruta': '10T0001C5', 'parada': '17000'}])])
        with renfe.transaccion() as con:
            filas = avisos.leer_renfe(con, self.ahora)
        lista = [a for a in avisos.avisos_renfe(filas, {'renfe-cercanias:11511'}, self.ahora) if clave in a['id']]
        self.assertEqual([a['id'] for a in lista], [f'renfe-{clave}-a'])
        self.assertEqual(lista[0]['titulo'], {'eu': 'Igogailua', 'es': 'Ascensor fuera de servicio'})
        with renfe.transaccion() as con:
            self.assertEqual([f for f in avisos.leer_renfe(con, self.ahora + timedelta(hours=1)) if clave in f[0]], [],
                             'lo que ya no publica el feed deja de mostrarse')

    def test_migracion_y_api(self):
        from fastapi.testclient import TestClient
        from plataforma.api.app import crear_app
        from plataforma.persistencia.migracion import migrar
        from plataforma.ingesta.almacen_red import AlmacenRed
        from operadores.dbus.backend.historico.almacen import Almacen
        with tempfile.TemporaryDirectory() as carpeta:
            raiz = Path(carpeta)
            red = AlmacenRed(raiz / 'red' / 'red.sqlite')
            red.previsiones('dbus', self.ahora, [dict(self.prevision(), viaje_id='migrado')])
            red.consulta('dbus', 'previsiones', self.ahora, 'ok')
            red.consulta('operador-desconocido', 'posiciones', self.ahora, 'ok')
            red.gtfs_version('dbus', 'abc', self.ahora, 'gtfs/dbus/a.zip', 123)
            historico = Almacen(raiz / 'historico.sqlite')
            historico.meta('prueba', 'se conserva')
            try:
                # Los originales siguen abiertos en WAL para comprobar la copia consistente.
                uno = migrar(raiz, raiz / 'copia1', DSN, origen='test')
                historico.meta('prueba', 'actualizado')
                dos = migrar(raiz, raiz / 'copia2', DSN, origen='test')
            finally:
                red.con.close()
                historico.con.close()
            self.assertTrue(uno['ok'] and dos['ok'])
            self.assertEqual(dos['tablas']['red']['consultas']['insertadas_o_actualizadas'], 0)
            self.assertEqual(uno['tablas']['red']['consultas']['claves_verificadas'], 2)
        with TestClient(crear_app(DSN)) as client:
            self.assertEqual(client.get('/salud').status_code, 200)
            self.assertEqual(client.get('/docs').status_code, 200)
            self.assertEqual(client.get('/openapi.json').status_code, 200)
            respuesta = client.get('/api/v1/servicios/dbus/previsiones?limite=1').json()
            self.assertEqual(len(respuesta['datos']), 1)
            self.assertEqual(respuesta['datos'][0]['servicio'], 'dbus')
            self.assertEqual(respuesta['siguiente_offset'], 1)
            for ruta in ('/api/v1/servicios', '/api/v1/operadores', '/api/v1/gtfs_versiones',
                         '/api/v1/legado/dbus/meta', '/api/v1/servicios/legado/consultas'):
                self.assertEqual(client.get(ruta).status_code, 200, ruta)
            self.assertEqual(client.get('/api/v1/servicios/renfe/previsiones').json()['datos'], [])
            self.assertEqual(client.get('/api/v1/legado/dbus/meta').json()['datos'][0]['valor'], 'actualizado')
            self.assertEqual(client.get('/api/v1/previsiones?operador=%27%3Bdrop+table+x').json()['datos'], [])
            self.assertEqual(client.get('/api/v1/servicios/noexiste/previsiones').status_code, 404)
            self.assertEqual(client.get('/api/v1/previsiones?limite=1001').status_code, 422)
            self.assertEqual(client.get('/api/v1/previsiones?desde=2026-01-01T00:00:00').status_code, 422)
            self.assertEqual(client.post('/api/v1/previsiones').status_code, 405)
            with client.app.state.pool.connection() as con:
                self.assertEqual(con.execute('SHOW transaction_read_only').fetchone()['transaction_read_only'], 'on')
