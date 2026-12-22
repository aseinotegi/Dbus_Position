"""#537: un tren que desaparece del feed de Renfe no sigue «en directo».

Renfe publica solo la estación siguiente de cada tren y ``renfe.previsiones`` solo guarda los cambios: el 22/12 el
tren 6155M35691C1, con 42 min de retraso, salió de TripUpdates a las 17:09 y a las 17:10 la app lo seguía dando en
directo. Con ``viajes_vistos`` (qué viajes salen en cada lectura), el tren que lleva más de 2 min sin salir, con el
feed vivo, pasa a horario y «Sin dato de puntualidad»; si vuelve a salir, se recupera.
"""

import os
import unittest
import uuid
from datetime import datetime, timedelta, timezone

from plataforma.tiempo_real import previsto
from tests.plataforma.test_planificador import H, red_prueba

DSN = os.environ.get('TEST_DATABASE_URL')


class _Cursor(list):
    def fetchone(self):
        return self[0] if self else None


class ConRenfe:
    """Conexión falsa con lo que leería ``renfe.previsiones``: la última consulta «ok», las filas de
    ``renfe.previsiones`` y ``renfe.viajes_vistos``."""

    def __init__(self, ultima, filas, vistos):
        self.ultima, self.filas, self.vistos = ultima, filas, vistos

    def execute(self, consulta, params=None):
        texto = str(consulta)
        if 'to_regclass' in texto:
            return _Cursor([('renfe.viajes_vistos',)])
        if 'viajes_vistos' in texto:
            return _Cursor(self.vistos)
        if 'consultas' in texto:
            return _Cursor([(self.ultima,)])
        return _Cursor(self.filas)


class _Base:
    def setUp(self):
        self.red = red_prueba()                    # tren C1 t1: B2 08:15, D 08:30 (fecha 2026-12-02)
        self.base = previsto.medianoche_utc(self.red['fecha'])
        self.ahora = self.base + timedelta(hours=8, minutes=20)
        # Renfe publicó B2 a las 08:37 (22 min tarde) a las 08:17:40 y no lo ha cambiado desde entonces
        self.publicada = self.ahora - timedelta(seconds=140)
        self.filas = [('t1', 'B2', self.base + timedelta(seconds=8 * H + 900 + 1320), None, self.publicada)]

    def t1(self, vistos, ultima=None):
        from operadores.renfe.backend import tiempo_real as renfe
        prev = renfe.previsiones(ConRenfe(ultima or self.ahora, self.filas, vistos), self.ahora)
        red = previsto.aplicar(self.red, {'tren': prev}, self.ahora)
        return prev, next(v for p in red['patrones'] for v in p['viajes'] if v['id'] == 't1')


class TestTrenQueDesaparece(_Base, unittest.TestCase):
    def test_a_los_dos_minutos_sin_salir_en_el_feed_pasa_a_horario(self):
        # Salió por última vez a las 08:17:40; el feed se ha leído bien a las 08:20 sin él (2 min 20 s)
        prev, t1 = self.t1([('t1', self.publicada)])
        self.assertNotIn('t1', prev)
        self.assertFalse(t1.get('tiempo_real'))
        self.assertIsNone(t1.get('retraso_s'))               # «Sin dato de puntualidad», no su último retraso
        self.assertEqual(t1['llegadas'], [8 * H + 900, 8 * H + 1800])

    def test_si_vuelve_a_salir_se_recupera(self):
        # El mismo tren, sin dejar de salir (o de vuelta en la última lectura): su previsión vale aunque no cambie
        prev, t1 = self.t1([('t1', self.ahora)])
        self.assertTrue(t1.get('tiempo_real'))
        self.assertEqual(t1['retraso_s'], 1320)


class TestTrenQueDesapareceGuardas(_Base, unittest.TestCase):
    """Lo que no cambia con #537."""

    def test_un_hueco_que_se_une_nunca_habria_caducado(self):
        from operadores.renfe.backend import tiempo_real as renfe
        from plataforma.persistencia.postgres import HUECO_VISTO
        self.assertLessEqual(HUECO_VISTO, renfe.CADUCA)

    def test_menos_de_dos_minutos_sin_salir_sigue_en_directo(self):
        prev, t1 = self.t1([('t1', self.ahora - timedelta(seconds=100))])
        self.assertEqual(t1['retraso_s'], 1320)

    def test_sin_lecturas_nuevas_no_caduca(self):
        # Si el feed no ha cambiado (304 o el mismo contenido) no hay consulta nueva: no hay con qué comparar
        prev, t1 = self.t1([('t1', self.publicada)], ultima=self.publicada)
        self.assertEqual(t1['retraso_s'], 1320)

    def test_viaje_sin_registro_de_vistos_sigue_como_antes(self):
        # Datos de antes de la versión 2 del esquema (repeticiones, base de experimentos): no se da por desaparecido
        prev, t1 = self.t1([])
        self.assertEqual(t1['retraso_s'], 1320)

    def test_feed_caido_nada_es_directo(self):
        from operadores.renfe.backend import tiempo_real as renfe

        class SinConsultas(ConRenfe):
            def execute(self, consulta, params=None):
                if 'consultas' in str(consulta):
                    return _Cursor([(None,)])
                return super().execute(consulta, params)

        self.assertEqual(renfe.previsiones(SinConsultas(None, self.filas, [('t1', self.ahora)]), self.ahora), {})


@unittest.skipUnless(DSN, 'requiere PostgreSQL de pruebas: TEST_DATABASE_URL')
class TestTrenQueDesapareceEnLaBase(unittest.TestCase):
    """De punta a punta: lecturas del recolector guardadas con ``AlmacenPostgres`` y leídas por el planificador."""

    @classmethod
    def setUpClass(cls):
        from tests.verificar import comprobar_base
        comprobar_base(DSN)
        from plataforma.persistencia.postgres import inicializar
        inicializar(DSN)

    def setUp(self):
        from plataforma.persistencia.postgres import AlmacenPostgres
        self.alm = AlmacenPostgres('renfe', DSN)
        self.addCleanup(self.alm.cerrar)
        # Año 2003 y viajes propios: ninguna otra prueba escribe ahí
        self.t0 = datetime(2003, 5, 6, 15, 0, tzinfo=timezone.utc)
        self.tren, self.otro = 'test-' + uuid.uuid4().hex[:8], 'test-' + uuid.uuid4().hex[:8]

    def fila(self, viaje, llegada):
        return {'viaje_id': viaje, 'parada': '11511', 'ruta': 'C1', 'inicio': None, 'secuencia': None,
                'vehiculo_id': None, 'hora': None, 'retraso_viaje': None, 'llegada_retraso': None,
                'llegada': llegada, 'salida_retraso': None, 'salida': None, 'relacion_parada': 0}

    def leer(self, segundos, viajes):
        """Una lectura del feed a t0 + segundos con esos viajes (siempre la misma hora publicada), como el recolector:
        primero lo interpretado y después la consulta «ok»."""
        rec = self.t0 + timedelta(seconds=segundos)
        llegada = self.t0 + timedelta(minutes=50)
        self.alm.previsiones('renfe-cercanias-rt', rec, [self.fila(v, llegada) for v in viajes])
        self.alm.consulta('renfe-cercanias-rt', 'previsiones', rec, 'ok')

    def previsiones(self, segundos):
        import psycopg
        from operadores.renfe.backend import tiempo_real as renfe
        with psycopg.connect(DSN) as con:
            return renfe.previsiones(con, self.t0 + timedelta(seconds=segundos))

    def test_desaparece_caduca_a_los_dos_minutos_y_vuelve(self):
        for s in range(0, 61, 20):
            self.leer(s, [self.tren, self.otro])
        for s in range(80, 241, 20):                  # desde 01:20 solo sale el otro
            self.leer(s, [self.otro])
        self.assertIn(self.tren, self.previsiones(170))          # 1 min 50 s sin salir: aún en directo
        ahora = self.previsiones(200)                            # 2 min 20 s
        self.assertNotIn(self.tren, ahora)
        self.assertIn(self.otro, ahora)
        self.leer(260, [self.tren, self.otro])                   # vuelve, con la misma hora publicada
        self.assertIn(self.tren, self.previsiones(265))
        # Repetir una captura ya guardada no cambia nada (idempotencia del recolector)
        self.leer(260, [self.tren, self.otro])
        self.assertIn(self.tren, self.previsiones(265))
        # Lo de antes no se reescribe: a los 200 s el tren sigue sin dato al repetir ese instante
        self.assertNotIn(self.tren, self.previsiones(200))


@unittest.skipUnless(DSN, 'requiere PostgreSQL de pruebas: TEST_DATABASE_URL')
class TestMigracionVersion2(unittest.TestCase):
    """La versión 2 del esquema solo añade ``viajes_vistos``: sobre una base en la versión 1 con datos, no toca nada."""

    def test_desde_la_version_1_con_datos(self):
        import psycopg
        from pathlib import Path
        from psycopg import sql
        from tests.verificar import comprobar_base
        comprobar_base(DSN)
        texto = (Path(__file__).resolve().parents[2] / 'plataforma/persistencia/esquema.sql').read_text(encoding='utf-8')
        v1 = texto.split('-- Versión 2')[0]
        esquema = 'test_v1_' + uuid.uuid4().hex[:8]
        t = datetime(2003, 5, 6, 15, 0, tzinfo=timezone.utc)
        with psycopg.connect(DSN, autocommit=True) as con:
            try:
                con.execute(sql.SQL('CREATE SCHEMA {}').format(sql.Identifier(esquema)))
                con.execute(sql.SQL('SET search_path TO {}').format(sql.Identifier(esquema)))
                con.execute(v1)
                con.execute("INSERT INTO previsiones (operador, viaje_id, parada, recepcion_utc, llegada_utc) "
                            "VALUES ('renfe-cercanias-rt', 'v', 'p', %s, %s)", (t, t))
                con.execute("INSERT INTO consultas (operador, feed, recepcion_utc, estado) "
                            "VALUES ('renfe-cercanias-rt', 'previsiones', %s, 'ok')", (t,))
                antes = con.execute('SELECT * FROM previsiones').fetchall()
                con.execute(texto)
                con.execute(texto)                                   # repetible
                self.assertEqual(con.execute('SELECT * FROM previsiones').fetchall(), antes)
                self.assertEqual(con.execute('SELECT count(*) FROM consultas').fetchone()[0], 1)
                self.assertEqual([v for (v,) in con.execute('SELECT version FROM version_esquema ORDER BY 1')],
                                 [1, 2])
                self.assertEqual(con.execute('SELECT count(*) FROM viajes_vistos').fetchone()[0], 0)
            finally:
                con.execute(sql.SQL('DROP SCHEMA IF EXISTS {} CASCADE').format(sql.Identifier(esquema)))


if __name__ == '__main__':
    unittest.main()
