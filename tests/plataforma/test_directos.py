"""«¿De dónde a dónde?» (``planificador.directos``): próximos viajes directos entre dos estaciones de un operador."""

import unittest
from unittest.mock import Mock

from fastapi.testclient import TestClient

from plataforma.planificador import directos as dr
from plataforma.planificador.api import crear_app

H = 3600


def red():
    """Euskotren de juguete: cada estación con un andén por sentido (ids distintos, mismo nombre)."""
    nombres = ['Lugaritz', 'Bentaberri', 'Amara', 'Intxaurrondo']
    paradas = {}
    for k, n in enumerate(nombres):
        for q in ('Q1', 'Q2'):
            paradas[f'euskotren:{n}_{q}'] = {'nombre': n, 'lat': 43.30 + k * 0.004, 'lon': -1.99, 'operador': 'euskotren'}
    paradas['dbus:1'] = {'nombre': 'Amara', 'lat': 43.30, 'lon': -1.98, 'operador': 'dbus'}

    def viaje(id_, t0, real=None):
        sal = [t0 + 120 * k for k in range(4)]
        v = {'id': id_, 'llegadas': [t - 30 for t in sal], 'salidas': sal, 'sube': None, 'baja': None}
        if real:
            v.update(salidas=[t + real for t in sal], llegadas=[t + real - 30 for t in sal], salidas_prog=sal, tiempo_real='GTFS-RT')
        return v
    este = [f'euskotren:{n}_Q1' for n in nombres]
    oeste = [f'euskotren:{n}_Q2' for n in reversed(nombres)]
    return {'paradas': paradas, 'patrones': [
        {'id': 'e0', 'operador': 'euskotren', 'linea': 'E1', 'nombre': '', 'color': '0055A5', 'modo': 'tren',
         'destino': 'Pasaia', 'paradas': este, 'viajes': [viaje('a', 8 * H, real=60), viaje('b', 8 * H + 900)]},
        {'id': 'e1', 'operador': 'euskotren', 'linea': 'E1', 'nombre': '', 'color': '0055A5', 'modo': 'tren',
         'destino': 'Matiko-Bilbao', 'paradas': oeste, 'viajes': [viaje('c', 8 * H + 300)]},
        {'id': 'd0', 'operador': 'dbus', 'linea': '5', 'nombre': '', 'color': None, 'modo': 'bus',
         'destino': 'X', 'paradas': ['dbus:1'], 'viajes': []},
    ]}


class TestDirectos(unittest.TestCase):
    def test_estaciones_por_nombre_y_solo_del_operador(self):
        e = dr.estaciones(red(), 'euskotren')
        self.assertEqual([x['nombre'] for x in e], ['Amara', 'Bentaberri', 'Intxaurrondo', 'Lugaritz'])   # sin andenes repetidos
        self.assertAlmostEqual(e[0]['lat'], 43.308, places=3)

    def test_de_bentaberri_a_intxaurrondo_en_su_sentido(self):
        v = dr.directos(red(), 'euskotren', 'Bentaberri', 'Intxaurrondo', 8 * H)
        self.assertEqual([(x['linea'], x['destino'], x['sale'], x['llega']) for x in v],
                         [('E1', 'Pasaia', '08:03', '08:06'), ('E1', 'Pasaia', '08:17', '08:20')])
        self.assertEqual((v[0]['minutos'], v[0]['duracion_min'], v[0]['paradas'], v[0]['tiempo_real']), (3, 4, 2, True))

    def test_el_otro_sentido_y_los_que_ya_salieron(self):
        v = dr.directos(red(), 'euskotren', 'Intxaurrondo', 'Bentaberri', 8 * H + 200)
        self.assertEqual([(x['destino'], x['sale']) for x in v], [('Matiko-Bilbao', '08:05')])
        self.assertEqual(dr.directos(red(), 'euskotren', 'Intxaurrondo', 'Bentaberri', 9 * H), [])

    def test_sin_mayusculas_ni_tildes_y_estacion_desconocida(self):
        self.assertEqual(len(dr.directos(red(), 'euskotren', 'bentaberri', 'INTXAURRONDO', 8 * H)), 2)
        self.assertEqual(dr.directos(red(), 'euskotren', 'Bentaberri', 'Zumaia', 8 * H), [])
        self.assertEqual(dr.directos(red(), 'euskotren', 'Amara', 'Amara', 8 * H), [])


class TestAPI(unittest.TestCase):
    def setUp(self):
        self.servicio = Mock()
        self.cliente = TestClient(crear_app(self.servicio))
        self.addCleanup(self.cliente.close)

    def test_estaciones_y_directos(self):
        self.servicio.estaciones.return_value = dr.estaciones(red(), 'euskotren')
        self.assertEqual(len(self.cliente.get('/api/v1/estaciones', params={'grupo': 'euskotren'}).json()['estaciones']), 4)
        self.servicio.directos.return_value = dr.directos(red(), 'euskotren', 'Bentaberri', 'Intxaurrondo', 8 * H)
        d = self.cliente.get('/api/v1/directos', params={'grupo': 'euskotren', 'desde': 'Bentaberri', 'hasta': 'Intxaurrondo'}).json()
        self.assertEqual((d['viajes'][0]['linea'], d['viajes'][0]['color']), ('E1', '#0055A5'))
        self.servicio.directos.assert_called_with('euskotren', 'Bentaberri', 'Intxaurrondo')

    def test_limites(self):
        g = lambda p: self.cliente.get('/api/v1/directos', params=p).status_code  # noqa: E731
        self.assertEqual(g({'grupo': 'metro', 'desde': 'a', 'hasta': 'b'}), 422)
        self.assertEqual(g({'grupo': 'euskotren', 'desde': '<script>', 'hasta': 'b'}), 422)
        self.assertEqual(g({'grupo': 'euskotren', 'desde': 'a' * 121, 'hasta': 'b'}), 422)


if __name__ == '__main__':
    unittest.main()
