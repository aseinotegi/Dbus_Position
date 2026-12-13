"""Bici: estaciones de dBizi (GBFS) y bidegorris (OpenStreetMap) para el mapa (``planificador.bici``) y su API."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

from fastapi.testclient import TestClient

from plataforma.planificador import bici
from plataforma.planificador.api import crear_app

INFO = {'data': {'stations': [
    {'station_id': '2', 'name': '02 - BRETXA', 'lat': 43.322967, 'lon': -1.982296, 'address': 'Boulevard Zumardia, 2',
     'capacity': 15},
    {'station_id': '9', 'name': '09 - SIN ESTADO', 'lat': 43.31, 'lon': -1.98, 'capacity': 10},
    {'station_id': '7', 'name': 'Sin sitio', 'capacity': 10}]}}
ESTADO = {'last_updated': 1796636715, 'data': {'stations': [
    {'station_id': '2', 'num_bikes_available': 9, 'num_docks_available': 5, 'is_installed': True, 'is_renting': True,
     'is_returning': True, 'last_reported': 1796636546,
     'vehicle_types_available': [{'vehicle_type_id': 'FIT', 'count': 2}, {'vehicle_type_id': 'BOOST', 'count': 6},
                                 {'vehicle_type_id': 'COSMO', 'count': 1}]},
    {'station_id': '7', 'num_bikes_available': 1, 'num_docks_available': 1}]}}
TIPOS = {'data': {'vehicle_types': [{'vehicle_type_id': 'FIT', 'propulsion_type': 'human'},
                                    {'vehicle_type_id': 'BOOST', 'propulsion_type': 'electric_assist'},
                                    {'vehicle_type_id': 'COSMO', 'propulsion_type': 'electric_assist'}]}}


def osm(n):
    return {'elements': [{'type': 'way', 'tags': {'highway': 'cycleway', 'name': f'Bidegorri {k}'},
                          'geometry': [{'lat': 43.3, 'lon': -1.98 + k / 1000}, {'lat': 43.3, 'lon': -1.98 + k / 1000},
                                       {'lat': 43.301, 'lon': -1.98 + k / 1000}]} for k in range(n)]
            + [{'type': 'node', 'lat': 43.3, 'lon': -1.9}]}


class TestEstaciones(unittest.TestCase):
    def test_combina_informacion_y_estado(self):
        l = bici.combinar(INFO, ESTADO, bici.electricas_de(TIPOS))
        self.assertEqual(len(l), 1, 'sin estado o sin sitio no se dibuja')
        s = l[0]
        self.assertEqual((s['nombre'], s['bicis'], s['electricas'], s['mecanicas'], s['huecos']), ('Bretxa', 9, 7, 2, 5))
        self.assertEqual(s['actualizado_utc'], '2026-12-07T09:42:26+00:00')

    def test_nombre_sin_numero_delante(self):
        # Regresión 7/12/2026: «49- Altza Kiroldegia» salía con el número (solo se quitaba « - »)
        estado = {'data': {'stations': [{'station_id': k, 'num_bikes_available': 1, 'num_docks_available': 1} for k in '123']}}
        info = {'data': {'stations': [{'station_id': '1', 'name': '49- Altza Kiroldegia', 'lat': 43.3, 'lon': -1.9},
                                      {'station_id': '2', 'name': '02 - BRETXA', 'lat': 43.3, 'lon': -1.9},
                                      {'station_id': '3', 'name': 'Antso Jakituna / Sancho El Sabio', 'lat': 43.3, 'lon': -1.9}]}}
        self.assertEqual([s['nombre'] for s in bici.combinar(info, estado)],
                         ['Altza Kiroldegia', 'Bretxa', 'Antso Jakituna / Sancho El Sabio'])

    def test_electricas_segun_el_feed(self):
        # Regresión del primer borrador: con los tipos fijos (EFIT, BOOST) las COSMO contaban como mecánicas
        self.assertEqual(bici.electricas_de(TIPOS), {'BOOST', 'COSMO'})
        self.assertEqual(bici.electricas_de({}), bici.ELECTRICAS, 'sin vehicle_types, los conocidos')

    def test_cache_y_ultimo_estado_bueno(self):
        reloj = [1000.0]
        leidas = []

        def leer(url, **_):
            leidas.append(url.rsplit('/', 1)[1])
            if 'falla' in leidas:
                raise OSError('PBSC caído')
            return {'station_information': INFO, 'station_status': ESTADO, 'vehicle_types': TIPOS}[url.rsplit('/', 1)[1]]
        e = bici.Estaciones(leer=leer, reloj=lambda: reloj[0])
        self.assertEqual(e.obtener()['estaciones'][0]['bicis'], 9)
        n = len(leidas)
        reloj[0] += bici.TTL_ESTADO_S - 1
        e.obtener()
        self.assertEqual(len(leidas), n, 'dentro del TTL no se pregunta a PBSC')
        leidas.append('falla')
        reloj[0] += 60
        self.assertEqual(e.obtener()['estaciones'][0]['bicis'], 9, 'PBSC falla: último estado bueno')
        reloj[0] += bici.MAX_VIEJO_S
        with self.assertRaises(bici.NoDisponible):
            e.obtener()

    def test_sin_datos_no_disponible(self):
        e = bici.Estaciones(leer=Mock(side_effect=OSError('sin red')))
        with self.assertRaises(bici.NoDisponible):
            e.obtener()

    def test_respuesta_demasiado_grande(self):
        with self.assertRaises(ValueError):
            class R:
                def __enter__(self):
                    return self

                def __exit__(self, *a):
                    return False

                def read(self, n):
                    return b'x' * n
            from unittest.mock import patch
            with patch.object(bici, 'urlopen', return_value=R()):
                bici.leer_json('https://ejemplo/x', max_bytes=10)


class TestBidegorris(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.archivo = Path(self.dir.name) / 'bici' / 'bidegorris.geojson'

    def test_geojson_sin_puntos_repetidos(self):
        g = bici.geojson_bidegorris(osm(3))
        self.assertEqual(len(g['features']), 3)
        self.assertEqual(len(g['features'][0]['geometry']['coordinates']), 2)
        self.assertTrue(g['features'][0]['properties']['segregado'])

    def test_genera_y_si_falla_conserva_la_anterior(self):
        b = bici.Bidegorris(self.archivo, Mock(), extraer=lambda _pbf: bici.geojson_bidegorris(osm(bici.MIN_TRAMOS)))
        self.assertTrue(b.generar())
        antes = self.archivo.read_bytes()
        self.assertEqual(json.loads(antes)['fuente'], '© OpenStreetMap (ODbL)')
        rota = bici.Bidegorris(self.archivo, Mock(), extraer=lambda _pbf: bici.geojson_bidegorris(osm(3)))
        self.assertFalse(rota.generar())                         # lectura recortada: no se guarda
        caida = bici.Bidegorris(self.archivo, Mock(asegurar=Mock(side_effect=OSError('Geofabrik caído'))))
        self.assertFalse(caida.generar())
        self.assertEqual(self.archivo.read_bytes(), antes)
        self.assertFalse(self.archivo.with_suffix('.tmp').exists())

    def test_sin_capa_aun_no_disponible(self):
        b = bici.Bidegorris(self.archivo, Mock(asegurar=Mock(side_effect=OSError('sin red'))))
        b._en_segundo_plano = Mock()
        with self.assertRaises(bici.NoDisponible):
            b.obtener()
        b._en_segundo_plano.assert_called_once()


class TestAPI(unittest.TestCase):
    def test_bici_y_errores(self):
        est, vias = Mock(), Mock()
        cliente = TestClient(crear_app(Mock(), estaciones_bici=est, bidegorris=vias))
        self.addCleanup(cliente.close)
        est.obtener.return_value = {'sistema': 'dBizi', 'instante_utc': None,
                                    'estaciones': bici.combinar(INFO, ESTADO, bici.electricas_de(TIPOS))}
        self.assertEqual(cliente.get('/api/v1/bici').json()['estaciones'][0]['nombre'], 'Bretxa')
        est.obtener.side_effect = bici.NoDisponible('caído')
        r = cliente.get('/api/v1/bici')
        self.assertEqual((r.status_code, r.headers['retry-after']), (503, '60'))
        vias.obtener.return_value = json.dumps(bici.geojson_bidegorris(osm(2))).encode()
        r = cliente.get('/api/v1/bidegorris')
        self.assertEqual((r.status_code, r.json()['type']), (200, 'FeatureCollection'))
        vias.obtener.side_effect = bici.NoDisponible('generando')
        self.assertEqual(cliente.get('/api/v1/bidegorris').status_code, 503)


if __name__ == '__main__':
    unittest.main()
