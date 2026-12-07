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
            paradas[f'euskotren:{n}_{q}'] = {'nombre': n, 'lat': 43.30 + k * 0.004, 'lon': -1.99, 'operador': 'euskotren',
                                             'municipio': 'Donostia'}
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


def red_lurraldebus():
    """Dos paradas en Donostia y dos en Tolosa (nombres de calle, como Lurraldebus); y un duplicado tipo Renfe."""
    paradas = {'lurraldebus-x:1': {'nombre': 'Askatasunaren Hiribidea 28', 'municipio': 'Donostia', 'lat': 43.31, 'lon': -1.98},
               'lurraldebus-x:2': {'nombre': 'Tolosa Hiribidea 5', 'municipio': 'Donostia', 'lat': 43.30, 'lon': -1.99},
               'lurraldebus-x:3': {'nombre': 'Oria Kalea, Zezen Plaza', 'municipio': 'Tolosa', 'lat': 43.13, 'lon': -2.07},
               'lurraldebus-x:4': {'nombre': 'Geltokia', 'municipio': 'Tolosa', 'lat': 43.14, 'lon': -2.07},
               'renfe:1': {'nombre': 'San Sebastián-Donostia', 'municipio': 'Donostia', 'lat': 43.32, 'lon': -1.98},
               'renfe:2': {'nombre': 'Zumarraga', 'municipio': 'Zumarraga', 'lat': 43.08, 'lon': -2.31},
               'renfe:3': {'nombre': 'Gros', 'municipio': 'Donostia', 'lat': 43.32, 'lon': -1.97}}

    def pat(i, op, linea, destino, paradas_, t, dur):
        return {'id': f'p{i}', 'operador': op, 'linea': linea, 'nombre': '', 'color': None, 'modo': 'bus', 'destino': destino,
                'paradas': paradas_, 'viajes': [{'id': f'v{i}', 'llegadas': [t + dur * k for k in range(len(paradas_))],
                                                  'salidas': [t + dur * k for k in range(len(paradas_))], 'sube': None, 'baja': None}]}
    return {'paradas': paradas, 'patrones': [
        pat(0, 'lurraldebus-x', 'BU07', 'Tolosa', ['lurraldebus-x:1', 'lurraldebus-x:2', 'lurraldebus-x:3', 'lurraldebus-x:4'], 9 * H, 900),
        pat(1, 'renfe-cercanias', 'C1', 'Legazpi', ['renfe:3', 'renfe:1', 'renfe:2'], 9 * H, 1800),
        pat(2, 'renfe-cercanias', 'Regional', 'Altsasu', ['renfe:3', 'renfe:1', 'renfe:2'], 9 * H, 1800),
    ]}


class TestPueblosYNombres(unittest.TestCase):
    def test_estaciones_incluyen_los_pueblos(self):
        e = dr.estaciones(red_lurraldebus(), 'lurraldebus')
        pueblos = [x['nombre'] for x in e if x.get('pueblo')]
        self.assertEqual(pueblos, ['Donostia', 'Tolosa'])
        self.assertEqual(next(x for x in e if x['nombre'] == 'Geltokia')['municipio'], 'Tolosa')

    def test_de_pueblo_a_pueblo_dice_desde_que_parada(self):
        # Regresión 5/12/2026: «Donostia → Tolosa» no daba nada (solo conocía nombres de calle)
        r = dr.buscar(red_lurraldebus(), 'lurraldebus', 'Donostia', 'Tolosa', 8 * H)
        v = r['viajes'][0]
        self.assertEqual((v['linea'], v['desde_parada'], v['hasta_parada'], v['sale']), ('BU07', 'Askatasunaren Hiribidea 28', 'Geltokia', '09:00'))   # en el destino, su última parada del pueblo

    def test_nombre_aproximado_unico_o_sugerencias(self):
        # «Donostia» en Renfe es «San Sebastián-Donostia»: si solo hay una que lo contiene, se usa
        r = dr.buscar(red_lurraldebus(), 'renfe', 'donostia', 'Zumarraga', 8 * H)
        self.assertEqual(r['desde']['nombre'], 'San Sebastián-Donostia')
        self.assertEqual(len(r['viajes']), 1)                      # C1 y Regional a la misma hora: el mismo tren
        r = dr.buscar(red_lurraldebus(), 'renfe', 'Zumaia', 'Gros', 8 * H)
        self.assertIsNone(r['desde']['nombre'])
        self.assertEqual(r['viajes'], [])
        r = dr.buscar(red_lurraldebus(), 'renfe', 'o', 'Gros', 8 * H)          # demasiado vago: sugerencias
        self.assertGreater(len(r['desde']['sugerencias']), 1)

    def test_desde_un_pueblo_sale_de_tu_parada_mas_cercana(self):
        # Regresión 7/12/2026 (tester): en la estación de Renfe de Donostia proponía el BI02 desde Gipuzkoa Plaza
        # (la primera parada del autobús en Donostia) con el mismo autobús pasando a 30 m
        v = dr.buscar(red_lurraldebus(), 'lurraldebus', 'Donostia', 'Tolosa', 8 * H, cerca=(43.3001, -1.9901))['viajes'][0]
        self.assertEqual((v['desde_parada'], v['sale']), ('Tolosa Hiribidea 5', '09:15'))
        self.assertLess(v['a_pie_m'], 30)

    def test_no_propone_lo_que_sale_antes_de_que_llegues_andando(self):
        lejos = (43.3072, -1.99)                                   # ~800 m de la parada: 10 min andando
        self.assertEqual(dr.buscar(red_lurraldebus(), 'lurraldebus', 'Donostia', 'Tolosa', 9 * H + 600, cerca=lejos)['viajes'], [])
        self.assertEqual(len(dr.buscar(red_lurraldebus(), 'lurraldebus', 'Donostia', 'Tolosa', 9 * H + 200, cerca=lejos)['viajes']), 1)

    def test_cada_viaje_dice_su_operador_para_el_color(self):
        v = dr.buscar(red_lurraldebus(), 'lurraldebus', 'Donostia', 'Tolosa', 8 * H)['viajes'][0]
        self.assertEqual(v['grupo'], 'lurraldebus')               # antes las placas salían grises (sin color)

    def test_estacion_de_otro_operador(self):
        # «Amara» en Renfe: no existe, pero es de Euskotren; se dice en vez de «no encuentro la estación»
        otros = {'euskotren': dr.estaciones(red(), 'euskotren')}
        r = dr.buscar(red_lurraldebus(), 'renfe', 'Amara', 'Gros', 8 * H, otros=otros)
        self.assertIsNone(r['desde']['nombre'])
        self.assertEqual(r['desde']['en_otro'], 'euskotren')


class TestAPI(unittest.TestCase):
    def setUp(self):
        self.servicio = Mock()
        self.cliente = TestClient(crear_app(self.servicio))
        self.addCleanup(self.cliente.close)

    def test_estaciones_y_directos(self):
        self.servicio.estaciones.return_value = dr.estaciones(red(), 'euskotren')
        self.assertEqual(len(self.cliente.get('/api/v1/estaciones', params={'grupo': 'euskotren'}).json()['estaciones']), 4)
        self.servicio.directos.return_value = dr.buscar(red(), 'euskotren', 'Bentaberri', 'Intxaurrondo', 8 * H)
        d = self.cliente.get('/api/v1/directos', params={'grupo': 'euskotren', 'desde': 'Bentaberri', 'hasta': 'Intxaurrondo'}).json()
        self.assertEqual((d['viajes'][0]['linea'], d['viajes'][0]['color']), ('E1', '#0055A5'))
        self.servicio.directos.assert_called_with('euskotren', 'Bentaberri', 'Intxaurrondo', cerca=None)
        self.cliente.get('/api/v1/directos', params={'grupo': 'lurraldebus', 'desde': 'Donostia', 'hasta': 'Tolosa', 'lat': 43.3, 'lon': -1.99})
        self.servicio.directos.assert_called_with('lurraldebus', 'Donostia', 'Tolosa', cerca=(43.3, -1.99))

    def test_limites(self):
        g = lambda p: self.cliente.get('/api/v1/directos', params=p).status_code  # noqa: E731
        self.assertEqual(g({'grupo': 'metro', 'desde': 'a', 'hasta': 'b'}), 422)
        self.assertEqual(g({'grupo': 'euskotren', 'desde': '<script>', 'hasta': 'b'}), 422)
        self.assertEqual(g({'grupo': 'euskotren', 'desde': 'a' * 121, 'hasta': 'b'}), 422)
        self.assertEqual(g({'grupo': 'euskotren', 'desde': 'a', 'hasta': 'b', 'lat': 43.3}), 422)


if __name__ == '__main__':
    unittest.main()
