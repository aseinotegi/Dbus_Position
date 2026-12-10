"""Paradas de todos los operadores para el mapa y salidas de una parada (``paradas_mapa`` y su API)."""

import unittest
from unittest.mock import Mock

from fastapi.testclient import TestClient

from plataforma.planificador import paradas_mapa as pm
from plataforma.planificador.api import crear_app

H = 3600


def red():
    paradas = {
        'dbus:135': {'nombre': 'Mariaren Bihotza', 'municipio': 'Donostia', 'lat': 43.3259, 'lon': -1.9708,
                     'operador': 'dbus', 'modos': ['bus']},
        'dbus:136': {'nombre': 'Final', 'municipio': 'Donostia', 'lat': 43.33, 'lon': -1.97, 'operador': 'dbus',
                     'modos': ['bus']},
        'euskotren:ES:Euskotren:Quay:2501': {'nombre': 'Amara', 'municipio': 'Donostia', 'lat': 43.31,
                                             'lon': -1.98, 'operador': 'euskotren', 'modos': ['tren']},
        'renfe-cercanias:11511': {'nombre': 'Donostia', 'lat': 43.317, 'lon': -1.976, 'operador': 'renfe-cercanias',
                                  'modos': ['tren']},
        'lurraldebus-e20:7': {'nombre': 'Oriamendi', 'lat': 43.30, 'lon': -1.99, 'operador': 'lurraldebus-e20',
                              'modos': ['bus']},
        'hernaniko-hiribusa:1': {'nombre': 'Plaza', 'lat': 43.27, 'lon': -1.97, 'operador': 'hernaniko-hiribusa',
                                 'modos': ['bus']},
    }

    def viaje(salidas, sube=None, real=None):
        v = {'id': 'x', 'llegadas': salidas, 'salidas': salidas, 'sube': sube, 'baja': None}
        if real is not None:          # como lo deja previsto.aplicar: horas previstas y las programadas aparte
            v.update(salidas=[t + real for t in salidas], salidas_prog=salidas, tiempo_real='GPS', retraso_s=real)
        return v
    patrones = [
        {'id': 'dbus:0', 'operador': 'dbus', 'linea': '24', 'modo': 'bus', 'destino': 'Gros', 'color': 'FFFFFF',
         'paradas': ['dbus:135', 'dbus:136'],
         'viajes': [viaje([8 * H + 120, 8 * H + 300], real=180), viaje([8 * H + 900, 8 * H + 1100]),
                    viaje([8 * H + 1800, 8 * H + 2000]), viaje([7 * H, 7 * H + 200])]},
        {'id': 'dbus:1', 'operador': 'dbus', 'linea': '37', 'modo': 'bus', 'destino': 'Zorroaga', 'color': None,
         'paradas': ['dbus:135', 'dbus:136'],
         'viajes': [viaje([8 * H + 60, 8 * H + 200], sube=[False, True]), viaje([8 * H + 400, 8 * H + 600])]},
        {'id': 'dbus:2', 'operador': 'dbus', 'linea': '13', 'modo': 'bus', 'destino': 'Boulevard', 'color': None,
         'paradas': ['dbus:136', 'dbus:135'], 'viajes': [viaje([8 * H + 100, 8 * H + 200])]},   # 135 es su final
    ]
    return {'fecha': '2026-12-02', 'paradas': paradas, 'patrones': patrones}


class TestParadasMapa(unittest.TestCase):
    def test_grupos_de_estilo(self):
        self.assertEqual([pm.grupo(o) for o in ('dbus', 'euskotren', 'renfe-cercanias', 'renfe-media',
                                                 'lurraldebus-e20', 'hernaniko-hiribusa')],
                         ['dbus', 'euskotren', 'renfe', 'renfe', 'lurraldebus', 'urbano'])

    def test_lista_compacta_de_todas_las_paradas(self):
        filas = {f[0]: f for f in pm.lista(red())}
        self.assertEqual(len(filas), 6)
        self.assertEqual(filas['dbus:135'][1:], ['Mariaren Bihotza', 'Donostia', 43.3259, -1.9708, 'dbus', 'bus'])
        self.assertEqual(filas['renfe-cercanias:11511'][5:], ['renfe', 'tren'])
        self.assertIsNone(filas['lurraldebus-e20:7'][2])                     # sin municipio conocido

    def test_salidas_por_linea_con_tiempo_real(self):
        lineas = pm.salidas(red(), 'dbus:135', 8 * H)
        self.assertEqual([g['linea'] for g in lineas], ['24', '37'])      # la 24 sale antes (8:05 prevista)
        l24 = lineas[0]
        self.assertEqual(len(l24['pasos']), 2)                                # las dos próximas, no la tercera
        self.assertEqual((l24['pasos'][0]['salida_s'], l24['pasos'][0]['programada_s']), (8 * H + 300, 8 * H + 120))
        self.assertEqual(l24['pasos'][0]['tiempo_real'], 'GPS')
        self.assertIsNone(l24['pasos'][1]['tiempo_real'])                    # solo horario
        # La 37 de las 8:01 no admite subir aquí; la siguiente sí
        self.assertEqual(lineas[1]['pasos'][0]['salida_s'], 8 * H + 400)

    def test_ventana_y_paradas_finales(self):
        self.assertEqual(pm.salidas(red(), 'dbus:135', 10 * H + 1), [])     # nada en las próximas 2 h
        # 136 es el final de la 24 y la 37 (no se sube) y el principio de la 13
        self.assertEqual([g['linea'] for g in pm.salidas(red(), 'dbus:136', 8 * H)], ['13'])
        self.assertEqual(pm.salidas(red(), 'no:existe', 8 * H), [])


class TestAPI(unittest.TestCase):
    def setUp(self):
        self.servicio = Mock()
        self.cliente = TestClient(crear_app(self.servicio))
        self.addCleanup(self.cliente.close)

    def test_todas_las_paradas_comprimidas(self):
        self.servicio.paradas_mapa.return_value = ('2026-12-02', pm.lista(red()) * 50)
        r = self.cliente.get('/api/v1/paradas', headers={'Accept-Encoding': 'gzip'})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.headers.get('content-encoding'), 'gzip')
        self.assertEqual(r.json()['campos'][5], 'grupo')
        self.assertEqual(len(r.json()['paradas']), 300)

    def test_parada(self):
        self.servicio.salidas_parada.return_value = (red()['paradas']['dbus:135'], pm.salidas(red(), 'dbus:135', 8 * H),
                                                     8 * H)
        r = self.cliente.get('/api/v1/parada', params={'id': 'dbus:135'})
        self.assertEqual(r.status_code, 200)
        d = r.json()
        self.assertEqual((d['nombre'], d['operador'], d['hora_local']), ('Mariaren Bihotza', 'Dbus', '08:00'))
        paso = d['lineas'][0]['pasos'][0]
        self.assertEqual((paso['minutos'], paso['hora'], paso['programada'], paso['retraso_s'], paso['tiempo_real']),
                         (5, '08:05', '08:02', 180, True))
        self.assertEqual((paso.get('viaje'), paso.get('posicion')), ('x', True))   # viaje para seguirlo; posición en directo
        sin = [p for g in d['lineas'] for p in g['pasos'] if not p['tiempo_real']]
        self.assertTrue(sin and all(p.get('viaje') and p.get('posicion') is False for p in sin))   # solo horario
        self.assertIsNone(d['lineas'][0]['color'])                         # Dbus declara blanco: no sirve para pintar

    def test_parada_desconocida_o_id_invalido(self):
        self.servicio.salidas_parada.return_value = None
        self.assertEqual(self.cliente.get('/api/v1/parada', params={'id': 'dbus:999'}).status_code, 404)
        for malo in ('x', 'sin-dos-puntos', 'a:b<script>', 'a:' + 'b' * 200):
            with self.subTest(malo=malo):
                self.assertEqual(self.cliente.get('/api/v1/parada', params={'id': malo}).status_code, 422)
        # Formato real de Euskotren: dos puntos dentro y al final del identificador
        for valido in ('euskotren:ES:Euskotren:Quay:2501', 'euskotren:ES:Euskotren:Quay:2632_Plataforma_Q2:'):
            with self.subTest(valido=valido):
                self.assertEqual(self.cliente.get('/api/v1/parada', params={'id': valido}).status_code, 404)


if __name__ == '__main__':
    unittest.main()
