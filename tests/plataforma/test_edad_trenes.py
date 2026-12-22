"""#537 D: la edad del dato de los trenes, para dejar de llamar «directo» a un dato viejo.

``renfe.previsiones`` y ``euskotren.previsiones`` solo guardan los cambios: la edad que daba la API contaba desde el
último cambio de la previsión, así que un tren que Renfe sigue dando, sin cambiar su hora, parecía viejo. Ahora cuenta
desde la última lectura del feed en que salió el viaje (``viajes_vistos``), y la API la calcula al responder.
"""

import os
import time
import unittest
import uuid
from datetime import datetime, timedelta, timezone
from unittest.mock import Mock

from fastapi.testclient import TestClient

from plataforma.planificador import paradas_mapa as pm
from plataforma.planificador import vehiculos as vh
from plataforma.planificador.api import crear_app
from plataforma.tiempo_real import previsto
from tests.plataforma.test_planificador import H, red_prueba

DSN = os.environ.get('TEST_DATABASE_URL')


class _Cursor(list):
    def fetchone(self):
        return self[0] if self else None


class ConFeed:
    """Conexión falsa: última consulta «ok», filas de ``<esquema>.previsiones`` y de ``viajes_vistos``."""

    def __init__(self, ultima, filas, vistos):
        self.ultima, self.filas, self.vistos = ultima, filas, vistos

    def execute(self, consulta, params=None):
        texto = str(consulta)
        if 'to_regclass' in texto:
            return _Cursor([('x.viajes_vistos',)])
        if 'viajes_vistos' in texto:
            return _Cursor(self.vistos)
        if 'consultas' in texto:
            return _Cursor([(self.ultima,)])
        return _Cursor(self.filas)


class TestEdadDesdeLaUltimaLectura(unittest.TestCase):
    def setUp(self):
        self.base = previsto.medianoche_utc(red_prueba()['fecha'])
        self.ahora = self.base + timedelta(hours=8, minutes=20)
        self.cambio = self.ahora - timedelta(minutes=10)     # la hora publicada no cambia desde hace 10 min
        self.visto = self.ahora - timedelta(seconds=20)      # pero el tren salió en la última lectura

    def test_renfe_cuenta_desde_la_ultima_lectura_en_que_salio(self):
        from operadores.renfe.backend import tiempo_real as renfe
        filas = [('t1', 'B2', self.base + timedelta(seconds=8 * H + 2220), None, self.cambio)]
        prev = renfe.previsiones(ConFeed(self.ahora, filas, [('t1', self.visto)]), self.ahora)
        self.assertEqual(prev['t1']['edad_s'], 20)

    def test_euskotren_cuenta_desde_la_ultima_lectura_en_que_salio(self):
        from operadores.euskotren.backend import tiempo_real as euskotren
        filas = [('t1', 'B2', self.base + timedelta(seconds=8 * H + 1500), None, 60, self.cambio)]
        prev = euskotren.previsiones(ConFeed(self.ahora, filas, [('t1', self.visto)]), self.ahora)
        self.assertEqual(prev['t1']['edad_s'], 20)

    def test_aplicar_guarda_el_instante_del_dato(self):
        # Las previsiones se calculan cada 30 s y se sirven hasta 150 s: la edad se calcula al responder
        red = red_prueba()
        base = previsto.medianoche_utc(red['fecha'])
        ahora = base + timedelta(hours=8, minutes=20)
        prev = {'t1': {'retraso_s': 60, 'paradas': {}, 'origen': 'Renfe', 'edad_s': 20}}
        t1 = next(v for p in previsto.aplicar(red, {'tren': prev}, ahora)['patrones'] for v in p['viajes']
                  if v['id'] == 't1')
        self.assertEqual(t1.get('dato_ts'), (ahora - timedelta(seconds=20)).timestamp())


def red_parada(dato_ts):
    paradas = {'renfe-cercanias:11511': {'nombre': 'Donostia', 'lat': 43.317, 'lon': -1.976,
                                         'operador': 'renfe-cercanias', 'modos': ['tren']},
               'renfe-cercanias:11600': {'nombre': 'Irun', 'lat': 43.34, 'lon': -1.80, 'operador': 'renfe-cercanias',
                                         'modos': ['tren']}}
    directo = {'id': 'd', 'llegadas': [8 * H + 600, 8 * H + 1800], 'salidas': [8 * H + 600, 8 * H + 1800],
               'salidas_prog': [8 * H + 300, 8 * H + 1500], 'sube': None, 'baja': None,
               'tiempo_real': 'Renfe en tiempo real', 'retraso_s': 300, 'dato_ts': dato_ts}
    horario = {'id': 'h', 'llegadas': [8 * H + 900, 8 * H + 2100], 'salidas': [8 * H + 900, 8 * H + 2100],
               'sube': None, 'baja': None}
    return {'paradas': paradas, 'patrones': [
        {'id': 'renfe:0', 'operador': 'renfe-cercanias', 'linea': 'C1', 'modo': 'tren', 'destino': 'Irun',
         'color': None, 'paradas': list(paradas), 'viajes': [directo, horario]}]}


class TestApiParada(unittest.TestCase):
    def test_cada_paso_con_tiempo_real_lleva_su_edad_y_el_de_horario_no(self):
        servicio = Mock()
        r = red_parada(time.time() - 40)
        servicio.salidas_parada.return_value = (r['paradas']['renfe-cercanias:11511'],
                                                pm.salidas(r, 'renfe-cercanias:11511', 8 * H), 8 * H)
        with TestClient(crear_app(servicio)) as cliente:
            pasos = cliente.get('/api/v1/parada', params={'id': 'renfe-cercanias:11511'}).json()['lineas'][0]['pasos']
        directo, horario = pasos
        self.assertTrue(directo['tiempo_real'])
        self.assertIn(directo.get('edad_s'), (40, 41))
        self.assertFalse(horario['tiempo_real'])
        self.assertIn('edad_s', horario)
        self.assertIsNone(horario['edad_s'])


class TestVehiculos(unittest.TestCase):
    def test_tren_con_gps_lleva_la_edad_de_la_prevision_aparte(self):
        ahora = datetime(2026, 12, 2, 10, tzinfo=timezone.utc)
        r = red_parada((ahora - timedelta(seconds=75)).timestamp())
        filas = [('renfe', '26722', 'd', 43.32, -1.96, ahora - timedelta(seconds=15)),
                 ('renfe', '26724', 'h', 43.33, -1.95, ahora - timedelta(seconds=15))]
        directo, horario = vh.con_gps(r, filas, ahora, 8 * H + 700)
        self.assertEqual(directo['edad_s'], 15)                       # la del GPS no cambia
        self.assertEqual(directo.get('edad_prevision_s'), 75)
        self.assertIsNone(horario.get('edad_prevision_s', 'falta'))   # sin tiempo real, vacío


class TestEdadGuardas(unittest.TestCase):
    """Lo que no cambia o los bordes."""

    def test_tren_estimado_lleva_la_edad_de_su_prevision(self):
        ahora = datetime(2026, 12, 2, 8, 20, tzinfo=timezone.utc)
        r = red_parada((ahora - timedelta(seconds=30)).timestamp())
        r['trazados'] = {}
        for p in r['patrones']:
            p['trazado'] = None
        trenes = vh.estimados(r, 8 * H + 700, {}, operadores=('renfe-cercanias',), ahora=ahora)
        self.assertEqual({t['viaje']: t['edad_prevision_s'] for t in trenes}, {'d': 30})
        self.assertIsNone(vh.estimados(r, 8 * H + 700, {}, operadores=('renfe-cercanias',))[0]['edad_prevision_s'])

    def test_sin_registro_de_vistos_cuenta_desde_el_ultimo_cambio(self):
        from operadores.renfe.backend import tiempo_real as renfe
        base = previsto.medianoche_utc(red_prueba()['fecha'])
        ahora = base + timedelta(hours=8, minutes=20)
        filas = [('t1', 'B2', base + timedelta(seconds=8 * H + 2220), None, ahora - timedelta(seconds=90))]
        self.assertEqual(renfe.previsiones(ConFeed(ahora, filas, []), ahora)['t1']['edad_s'], 90)

    def test_un_visto_posterior_a_ahora_no_da_edad_negativa(self):
        # Repetir un instante pasado: el tramo de viajes_vistos sigue después de ``ahora``
        ahora = datetime(2026, 12, 2, 8, tzinfo=timezone.utc)
        self.assertEqual(previsto.edad_s(ahora, ahora - timedelta(minutes=5), ahora + timedelta(minutes=3)), 0)

    def test_dbus_sigue_contando_desde_su_gps(self):
        red = red_prueba()
        ahora = previsto.medianoche_utc(red['fecha']) + timedelta(hours=8)
        prev = {'t1': {'retraso_s': 60, 'origen': 'GPS', 'edad_s': None}}
        t1 = next(v for p in previsto.aplicar(red, {'tren': prev}, ahora)['patrones'] for v in p['viajes']
                  if v['id'] == 't1')
        self.assertIsNone(t1['dato_ts'])                               # sin edad, sin instante: la API da None


@unittest.skipUnless(DSN, 'requiere PostgreSQL de pruebas: TEST_DATABASE_URL')
class TestEuskotrenApuntaLosViajesVistos(unittest.TestCase):
    def test_cada_lectura_alarga_el_tramo_aunque_no_cambie_nada(self):
        import psycopg
        from tests.verificar import comprobar_base
        from plataforma.persistencia.postgres import AlmacenPostgres, inicializar
        comprobar_base(DSN)
        inicializar(DSN)
        alm = AlmacenPostgres('euskotren', DSN)
        self.addCleanup(alm.cerrar)
        t0 = datetime(2004, 2, 3, 9, tzinfo=timezone.utc)
        viaje = 'test-' + uuid.uuid4().hex[:8]
        fila = {'viaje_id': viaje, 'parada': 'E1', 'ruta': 'E2', 'inicio': None, 'secuencia': 1,
                'vehiculo_id': None, 'hora': None, 'retraso_viaje': None, 'llegada_retraso': 60,
                'llegada': t0 + timedelta(minutes=30), 'salida_retraso': None, 'salida': None, 'relacion_parada': 0}
        self.assertEqual(alm.previsiones('euskotren', t0, [fila]), 1)
        self.assertEqual(alm.previsiones('euskotren', t0 + timedelta(seconds=30), [fila]), 0)    # sin cambios
        with psycopg.connect(DSN) as con:
            vistos = con.execute('SELECT primera_vista_utc, ultima_vista_utc FROM euskotren.viajes_vistos '
                                 'WHERE viaje_id = %s', (viaje,)).fetchall()
        self.assertEqual(vistos, [(t0, t0 + timedelta(seconds=30))])


if __name__ == '__main__':
    unittest.main()
