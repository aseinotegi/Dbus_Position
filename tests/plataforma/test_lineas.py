"""Líneas para la pestaña «Líneas» (``planificador.lineas``) y su API."""

import unittest
from unittest.mock import Mock

from fastapi.testclient import TestClient

from plataforma.planificador import lineas as ln
from plataforma.planificador.api import crear_app

H = 3600


def red():
    paradas = {f'dbus:{k}': {'nombre': f'Parada {k}', 'lat': 43.31 + k / 1000, 'lon': -1.98, 'operador': 'dbus',
                             'modos': ['bus']} for k in range(4)}
    paradas['lurraldebus-x:9'] = {'nombre': 'Tolosa', 'lat': 43.13, 'lon': -2.07, 'operador': 'lurraldebus-x',
                                  'modos': ['bus']}

    def viaje(salidas, real=None):
        v = {'id': 'v', 'llegadas': salidas, 'salidas': salidas, 'sube': None, 'baja': None}
        if real is not None:
            v.update(salidas=[t + real for t in salidas], salidas_prog=salidas, tiempo_real='GPS')
        return v
    ida = ['dbus:0', 'dbus:1', 'dbus:2', 'dbus:3']
    return {'paradas': paradas, 'trazados': {'dbus:S': [[43.31, -1.98], [43.313, -1.98]]}, 'patrones': [
        {'id': 'dbus:0', 'operador': 'dbus', 'linea': '5', 'nombre': 'Benta Berri', 'color': None, 'modo': 'bus',
         'destino': 'Benta Berri', 'trazado': 'dbus:S', 'paradas': ida,
         'viajes': [viaje([8 * H, 8 * H + 60, 8 * H + 120, 8 * H + 180], real=120),
                    viaje([9 * H, 9 * H + 60, 9 * H + 120, 9 * H + 180])]},
        {'id': 'dbus:1', 'operador': 'dbus', 'linea': '5', 'nombre': 'Benta Berri', 'color': None, 'modo': 'bus',
         'destino': 'Benta Berri', 'trazado': None, 'paradas': ida[1:],               # variante corta
         'viajes': [viaje([8 * H + 600, 8 * H + 660, 8 * H + 720])]},
        {'id': 'dbus:2', 'operador': 'dbus', 'linea': '5', 'nombre': 'Benta Berri', 'color': None, 'modo': 'bus',
         'destino': 'Boulevard', 'trazado': None, 'paradas': ida[::-1], 'viajes': [viaje([8 * H + 300] * 4)]},
        {'id': 'dbus:3', 'operador': 'dbus', 'linea': '10', 'nombre': '', 'color': None, 'modo': 'bus',
         'destino': 'Altza', 'trazado': None, 'paradas': ida[:2], 'viajes': [viaje([7 * H, 7 * H + 60])]},
        {'id': 'lu:0', 'operador': 'lurraldebus-x', 'linea': 'E20', 'nombre': '', 'color': '00A650', 'modo': 'bus',
         'destino': 'Tolosa', 'trazado': None, 'paradas': ['dbus:0', 'lurraldebus-x:9'],
         'viajes': [viaje([8 * H, 8 * H + 1800])]},
    ]}


class TestLista(unittest.TestCase):
    def test_orden_natural_y_destinos(self):
        lineas = ln.lista(red(), 'dbus')
        self.assertEqual([l['linea'] for l in lineas], ['5', '10'])          # 5 antes que 10
        self.assertEqual(lineas[0]['destinos'], ['Benta Berri', 'Boulevard'])  # el de más viajes primero
        self.assertEqual(lineas[0]['viajes'], 4)
        self.assertEqual({l['grupo'] for l in ln.lista(red())}, {'dbus', 'lurraldebus'})

    def test_orden_natural(self):
        self.assertEqual(sorted(['10', 'B1', '2', 'A1', '1'], key=ln.orden_natural), ['1', '2', '10', 'A1', 'B1'])


class TestDetalle(unittest.TestCase):
    def test_sentidos_paradas_proximas_y_horario(self):
        d = ln.detalle(red(), 'dbus', '5', 8 * H)
        self.assertEqual([s['destino'] for s in d['sentidos']], ['Benta Berri', 'Boulevard'])
        ida = d['sentidos'][0]
        self.assertEqual([p['id'] for p in ida['paradas']], ['dbus:0', 'dbus:1', 'dbus:2', 'dbus:3'])
        self.assertEqual(ida['trazado'], [[43.31, -1.98], [43.313, -1.98]])
        self.assertEqual(ida['horario'], ['08:00', '08:10', '09:00'])        # programadas, también la variante
        p0 = ida['paradas'][0]['proximas']
        self.assertEqual([(x['hora'], x['minutos'], x['tiempo_real']) for x in p0], [('08:02', 2, True), ('09:00', 60, False)])
        # En la parada 1 pasan las dos variantes: la prevista de las 8:03 y la corta de las 8:10
        self.assertEqual([x['hora'] for x in ida['paradas'][1]['proximas']], ['08:03', '08:10'])
        self.assertEqual(ida['paradas'][3]['proximas'], [])                  # final: no se sube

    def test_trazado_aligerado(self):
        puntos = [[43.0 + i / 1e4, -2.0] for i in range(1000)]
        corto = ln.aligerar(puntos, 400)
        self.assertEqual((len(corto), corto[0], corto[-1]), (400, puntos[0], puntos[-1]))
        self.assertEqual(len(ln.aligerar(puntos[:10])), 10)

    def test_sin_trazado_usa_las_paradas_y_linea_desconocida(self):
        d = ln.detalle(red(), 'dbus', '10', 8 * H)
        self.assertEqual(len(d['sentidos'][0]['trazado']), 2)
        self.assertIsNone(ln.detalle(red(), 'dbus', '99', 8 * H))


class TestAPI(unittest.TestCase):
    def setUp(self):
        self.servicio = Mock()
        self.cliente = TestClient(crear_app(self.servicio))
        self.addCleanup(self.cliente.close)

    def test_lineas_y_linea(self):
        self.servicio.lineas.return_value = ('2026-12-02', ln.lista(red(), 'lurraldebus'))
        d = self.cliente.get('/api/v1/lineas', params={'grupo': 'lurraldebus'}).json()
        self.assertEqual((d['lineas'][0]['linea'], d['lineas'][0]['operador_nombre'], d['lineas'][0]['color']),
                         ('E20', 'Lurraldebus', '#00A650'))
        self.servicio.linea.return_value = ln.detalle(red(), 'dbus', '5', 8 * H)
        d = self.cliente.get('/api/v1/linea', params={'operador': 'dbus', 'linea': '5'}).json()
        self.assertEqual((d['operador_nombre'], len(d['sentidos'])), ('Dbus', 2))

    def test_entradas_invalidas_y_desconocida(self):
        self.assertEqual(self.cliente.get('/api/v1/lineas', params={'grupo': 'metro'}).status_code, 422)
        self.assertEqual(self.cliente.get('/api/v1/linea', params={'operador': 'dbus', 'linea': '<x>'}).status_code, 422)
        self.servicio.linea.return_value = None
        self.assertEqual(self.cliente.get('/api/v1/linea', params={'operador': 'dbus', 'linea': '99'}).status_code, 404)


if __name__ == '__main__':
    unittest.main()
