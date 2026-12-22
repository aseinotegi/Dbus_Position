"""#524: Renfe dejó de publicar ``delay`` y solo da ``arrival.time`` de una estación; el mapa decía «En hora».

El retraso sale de la hora publicada menos la programada del GTFS en esa estación; sin dato, ``None``, nunca 0.
"""

import unittest
from datetime import timedelta
from unittest import mock

from plataforma.planificador import vehiculos as vh
from plataforma.tiempo_real import previsto
from tests.plataforma.test_planificador import H, red_prueba


class _Cursor(list):
    def fetchone(self):
        return self[0] if self else None


class ConFalsa:
    """Conexión que devuelve las filas de ``renfe.previsiones`` (o ``euskotren.previsiones``) ya elegidas; sin
    tabla ``viajes_vistos`` (#537), como una base de antes de la versión 2."""

    def __init__(self, filas):
        self.filas = filas

    def execute(self, sql, params=None):
        if 'to_regclass' in str(sql):
            return _Cursor([(None,)])
        return _Cursor(self.filas)


class TestRetrasoRenfe(unittest.TestCase):
    def setUp(self):
        self.red = red_prueba()                    # tren C1 t1: B2 08:15, D 08:30 (fecha 2026-12-02)
        self.base = previsto.medianoche_utc(self.red['fecha'])
        self.ahora = self.base + timedelta(hours=8, minutes=20)

    def utc(self, segundos):
        return self.base + timedelta(seconds=segundos)

    def renfe(self, filas):
        from operadores.renfe.backend import tiempo_real as renfe
        with mock.patch.object(renfe, 'ultima_consulta', return_value=self.ahora):
            return renfe.previsiones(ConFalsa(filas), self.ahora)

    def viaje(self, red, vid):
        return next(v for p in red['patrones'] for v in p['viajes'] if v['id'] == vid)

    def tren_en_mapa(self, red):
        filas = [('renfe', '26712', 't1', 43.35, -1.95, self.ahora)]
        return vh.con_gps(red, filas, self.ahora, 8 * H + 1200)[0]

    def test_formato_nuevo_sin_delay_da_el_retraso_de_la_hora_publicada(self):
        # Solo arrival.time en B2, 22 min después de las 08:15 programadas; ningún campo de retraso
        prev = self.renfe([('t1', 'B2', self.utc(8 * H + 900 + 1320), None, self.ahora - timedelta(seconds=20))])
        self.assertIsNone(prev['t1']['retraso_s'])           # Renfe no lo dio: no es 0
        red = previsto.aplicar(self.red, {'tren': prev}, self.ahora)
        t1 = self.viaje(red, 't1')
        self.assertEqual(t1['retraso_s'], 1320)
        self.assertEqual(t1['llegadas'], [8 * H + 900 + 1320, 8 * H + 1800 + 1320])   # D: programada + retraso
        self.assertEqual(self.tren_en_mapa(red)['retraso_s'], 1320)

    def test_formato_antiguo_con_delay_sigue_igual(self):
        prev = self.renfe([('t1', '*', None, 300, self.ahora - timedelta(seconds=20))])
        self.assertEqual(prev['t1']['retraso_s'], 300)
        t1 = self.viaje(previsto.aplicar(self.red, {'tren': prev}, self.ahora), 't1')
        self.assertEqual(t1['retraso_s'], 300)
        self.assertEqual(t1['llegadas'], [8 * H + 1200, 8 * H + 2100])

    def test_delay_publicado_gana_a_la_hora(self):
        prev = self.renfe([('t1', 'B2', self.utc(8 * H + 900 + 120), 120, self.ahora - timedelta(seconds=20))])
        t1 = self.viaje(previsto.aplicar(self.red, {'tren': prev}, self.ahora), 't1')
        self.assertEqual(t1['retraso_s'], 120)
        self.assertEqual(t1['llegadas'], [8 * H + 1020, 8 * H + 1920])

    def test_la_hora_mas_reciente_manda(self):
        # Primero publicó D con 5 min y, más tarde, B2 con 22 min: vale lo último que dijo Renfe
        prev = self.renfe([('t1', 'B2', self.utc(8 * H + 900 + 1320), None, self.ahora - timedelta(seconds=20)),
                           ('t1', 'D', self.utc(8 * H + 1800 + 300), None, self.ahora - timedelta(minutes=9))])
        t1 = self.viaje(previsto.aplicar(self.red, {'tren': prev}, self.ahora), 't1')
        self.assertEqual(t1['retraso_s'], 1320)

    def test_sin_delay_ni_hora_el_retraso_es_none(self):
        prev = self.renfe([('t1', '*', None, None, self.ahora - timedelta(seconds=20))])
        self.assertIsNone(prev['t1']['retraso_s'])
        red = previsto.aplicar(self.red, {'tren': prev}, self.ahora)
        t1 = self.viaje(red, 't1')
        self.assertIsNone(t1['retraso_s'])                   # «Sin dato de puntualidad», no «En hora»
        self.assertEqual(t1['llegadas'], [8 * H + 900, 8 * H + 1800])
        self.assertIsNone(self.tren_en_mapa(red)['retraso_s'])

    def test_euskotren_sin_retraso_publicado_tampoco_es_cero(self):
        from operadores.euskotren.backend import tiempo_real as euskotren
        filas = [('t1', 'B2', self.utc(8 * H + 900 + 240), None, None, self.ahora - timedelta(seconds=20))]
        with mock.patch.object(euskotren, 'feed_vivo', return_value=True):
            prev = euskotren.previsiones(ConFalsa(filas), self.ahora)
        self.assertIsNone(prev['t1']['retraso_s'])
        t1 = self.viaje(previsto.aplicar(self.red, {'tren': prev}, self.ahora), 't1')
        self.assertEqual(t1['retraso_s'], 240)


if __name__ == '__main__':
    unittest.main()
