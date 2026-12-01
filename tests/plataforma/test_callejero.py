"""Callejero (búsqueda de calles, barrios y lugares) y tramos dibujados por la calle."""

import gzip
import json
import tempfile
import unittest
from pathlib import Path

from plataforma.planificador import api
from plataforma.red_multimodal import callejero, paradas
from tests.plataforma.test_planificador import red_prueba


def callejero_prueba():
    entradas = [
        {'n': 'Bentaberri', 'a': [], 't': 'barrio', 's': 'suburb', 'lat': 43.3112, 'lon': -2.0059, 'm': 'Donostia'},
        {'n': 'Bentaberri kalea', 'a': [], 't': 'calle', 's': 'calle', 'lat': 43.2773, 'lon': -2.1720, 'm': 'Zarautz'},
        {'n': 'Easo kalea', 'a': ['Calle Easo'], 't': 'calle', 's': 'calle', 'lat': 43.3150, 'lon': -1.9850, 'm': 'Donostia'},
        {'n': 'Easo Politeknikoa', 'a': [], 't': 'interés', 's': 'colegio', 'lat': 43.3140, 'lon': -1.9860, 'm': 'Donostia'},
        {'n': 'La Concha', 'a': ['Kontxa'], 't': 'interés', 's': 'playa', 'lat': 43.3170, 'lon': -1.9900, 'm': 'Donostia'},
        {'n': 'Concha Chaos kalea', 'a': [], 't': 'calle', 's': 'calle', 'lat': 43.2900, 'lon': -1.9800, 'm': 'Donostia'},
    ]
    with tempfile.TemporaryDirectory() as d:
        ruta = Path(d) / 'c.json.gz'
        with gzip.open(ruta, 'wt', encoding='utf-8') as f:
            json.dump({'version': 1, 'entradas': entradas}, f)
        return callejero.cargar(ruta)


class TestCallejero(unittest.TestCase):
    def setUp(self):
        self.c = callejero_prueba()

    def primero(self, q):
        return callejero.buscar(self.c, q, 1)[0]

    def test_sin_espacios_y_barrio_antes_que_calle(self):
        r = self.primero('benta berri')
        self.assertEqual((r['nombre'], r['tipo']), ('Bentaberri', 'barrio'))
        self.assertEqual(r['valor'], '43.311200,-2.005900')

    def test_numero_de_portal_prioriza_la_calle(self):
        self.assertEqual(self.primero('Easo 20')['nombre'], 'Easo kalea')
        self.assertEqual(self.primero('calle Easo')['nombre'], 'Easo kalea')

    def test_articulos_y_alias(self):
        self.assertEqual(self.primero('La Concha')['tipo'], 'playa')
        self.assertEqual(self.primero('Kontxa')['nombre'], 'La Concha')

    def test_sin_callejero(self):
        self.assertEqual(callejero.buscar(None, 'Easo'), [])

    def test_punto_en_municipio(self):
        cuadrado = [(43.0, -2.0), (43.0, -1.9), (43.1, -1.9), (43.1, -2.0)]
        limites = [('Pueblo', (43.0, 43.1, -2.0, -1.9), [cuadrado])]
        self.assertEqual(callejero.municipio_de(43.05, -1.95, limites), 'Pueblo')
        self.assertIsNone(callejero.municipio_de(43.2, -1.95, limites))


class TestParadasSinEspacios(unittest.TestCase):
    def test_bentaberri(self):
        def p(nombre, lat, lon):
            return {'nombre': nombre, 'operador': 'euskotren', 'modos': ['tren'], 'lat': lat, 'lon': lon}
        red = paradas.anotar({'paradas': {'euskotren:1': p('Bentaberri-Donostia', 43.31, -2.00)}, 'patrones': []})
        self.assertEqual(paradas.buscar(red, 'benta berri', 1)[0]['nombre'], 'Bentaberri')


class TestTrazoPorCalle(unittest.TestCase):
    def test_sigue_el_trazado_entre_paradas(self):
        red = red_prueba()
        pat = red['patrones'][0]                       # bus 1: A (43.300) → B (43.310) → C (43.320)
        # trazado con un desvío al este entre A y B
        red['trazados'] = {'bus:s1': [[43.300, -1.980], [43.305, -1.978], [43.310, -1.980], [43.320, -1.980]]}
        pat['trazado'] = 'bus:s1'
        trazo = api.trazo_por_calle(red, pat, 0, 1)
        self.assertGreater(len(trazo), 2)
        self.assertIn([43.305, -1.978], [[round(a, 3), round(b, 3)] for a, b in trazo])
        pat['trazado'] = None                           # sin trazado: rectas entre paradas
        self.assertEqual(len(api.trazo_por_calle(red, pat, 0, 2)), 3)


if __name__ == '__main__':
    unittest.main()
