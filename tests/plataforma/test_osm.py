"""Capas de OpenStreetMap desde el extracto semanal de Geofabrik, sin Overpass (#226).

Cada prueba escribe su propio PBF mínimo con pyosmium en un directorio temporal y sirve la descarga con un servidor
falso: sin red ni ficheros en el árbol."""

import hashlib
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

import osmium
from fastapi.testclient import TestClient

from plataforma.planificador import bici, osm, vias
from plataforma.planificador.api import crear_app

FECHA = '2026-12-12T21:21:21Z'
GIPUZKOA = [(43.20, -2.10), (43.20, -1.90), (43.40, -1.90), (43.40, -2.10)]   # cuadrado de juguete (lat, lon)


def escribir_pbf(ruta, vias_osm, limite=GIPUZKOA, fecha=FECHA, sin_nodo=()):
    """PBF con las vías ``[(etiquetas, [(lat, lon), …])]`` y, si hay ``limite``, la relación del límite de Gipuzkoa.

    Los puntos en ``sin_nodo`` se referencian pero no se escriben (vía que cruza el borde del extracto)."""
    cabecera = osmium.io.Header()
    if fecha:
        cabecera.set('osmosis_replication_timestamp', fecha)
    nodos, ways, rels = {}, [], []

    def nodo(p):
        if p not in nodos:
            nodos[p] = len(nodos) + 1
        return nodos[p]
    for etiquetas, puntos in vias_osm:
        ways.append((etiquetas, [nodo(p) for p in puntos]))
    if limite:
        ways.append(({}, [nodo(p) for p in limite] + [nodo(limite[0])]))
        rels.append(({'type': 'boundary', 'boundary': 'administrative', 'admin_level': '6', 'name': 'Gipuzkoa'},
                     [('w', len(ways), 'outer')]))
    with osmium.SimpleWriter(str(ruta), header=cabecera) as w:
        for (lat, lon), i in sorted(nodos.items(), key=lambda x: x[1]):
            if (lat, lon) not in sin_nodo:
                w.add_node(osmium.osm.mutable.Node(id=i, location=(lon, lat), version=1))
        for i, (etiquetas, refs) in enumerate(ways, 1):
            w.add_way(osmium.osm.mutable.Way(id=i, nodes=refs, tags=etiquetas, version=1))
        for i, (etiquetas, miembros) in enumerate(rels, 1):
            w.add_relation(osmium.osm.mutable.Relation(id=i, members=miembros, tags=etiquetas, version=1))
    return ruta


class Respuesta(io.BytesIO):
    def __init__(self, cuerpo, url, longitud=True):
        super().__init__(cuerpo)
        self.url = url
        self.headers = {'Content-Length': str(len(cuerpo))} if longitud else {}

    def geturl(self):
        return self.url


class Geofabrik:
    """Servidor falso: el extracto y su .md5 (o lo que se le diga)."""

    def __init__(self, cuerpo, md5=None, url_final=None, longitud=True):
        self.cuerpo, self.longitud = cuerpo, longitud
        self.md5 = md5 or hashlib.md5(cuerpo).hexdigest()
        self.url_final = url_final
        self.pedidas = []

    def __call__(self, url, timeout=None):
        self.pedidas.append(url)
        if url.endswith('.md5'):
            return Respuesta(f'{self.md5}  pais-vasco-latest.osm.pbf\n'.encode(), url)
        return Respuesta(self.cuerpo, self.url_final or url.replace('latest', '261212'), self.longitud)


def ficheros(raiz):
    return sorted(str(p.relative_to(raiz)) for p in Path(raiz).rglob('*') if p.is_file())


class Temporal(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.raiz = Path(d.name)
        self.pbf = escribir_pbf(self.raiz / 'fuente.osm.pbf', [({'railway': 'narrow_gauge'}, [(43.3, -1.98), (43.31, -1.98)])])
        self.cuerpo = self.pbf.read_bytes()
        self.pbf.unlink()


class TestDescarga(Temporal):
    def test_descarga_con_md5_y_no_repite_en_la_semana(self):
        servidor = Geofabrik(self.cuerpo)
        e = osm.Extracto(self.raiz / 'osm', abrir=servidor, dormir=Mock())
        ruta = e.asegurar()
        self.assertEqual(ruta.read_bytes(), self.cuerpo)
        self.assertEqual(servidor.pedidas, [osm.URL_EXTRACTO + '.md5', osm.URL_EXTRACTO])
        e.asegurar()
        self.assertEqual(len(servidor.pedidas), 2, 'reciente: sin red')

    def test_md5_distinto_reintenta_con_espera_y_conserva_el_anterior(self):
        carpeta = self.raiz / 'osm'
        carpeta.mkdir()
        viejo = carpeta / osm.ARCHIVO
        viejo.write_bytes(b'extracto de la semana pasada')
        os.utime(viejo, (0, 0))
        dormir = Mock()
        e = osm.Extracto(carpeta, abrir=Geofabrik(self.cuerpo, md5='0' * 32), dormir=dormir)
        with self.assertRaises(osm.ExtractoNoDisponible):
            e.asegurar()
        self.assertEqual([c.args[0] for c in dormir.call_args_list], list(osm.ESPERAS_S))
        self.assertEqual(viejo.read_bytes(), b'extracto de la semana pasada')
        self.assertEqual(ficheros(carpeta), [osm.ARCHIVO], 'sin temporales a medias')

    def test_tamano_acotado(self):
        for longitud in (True, False):           # anunciado en Content-Length o descubierto al leer
            with self.subTest(longitud=longitud):
                carpeta = self.raiz / f'osm-{longitud}'
                e = osm.Extracto(carpeta, abrir=Geofabrik(self.cuerpo, longitud=longitud), dormir=Mock(),
                                 max_bytes=len(self.cuerpo) - 1)
                with self.assertRaisesRegex(osm.ExtractoNoDisponible, 'demasiado grande'):
                    e.asegurar()
                self.assertEqual(ficheros(carpeta) if carpeta.exists() else [], [])

    def test_mismo_md5_no_vuelve_a_bajar(self):
        servidor = Geofabrik(self.cuerpo)
        reloj = Mock(return_value=1e10)
        e = osm.Extracto(self.raiz / 'osm', abrir=servidor, dormir=Mock(), reloj=reloj)
        e.asegurar()
        os.utime(e.ruta, (0, 0))                  # ya tiene más de una semana
        e.asegurar()
        self.assertEqual(servidor.pedidas[2:], [osm.URL_EXTRACTO + '.md5'], 'solo el md5')
        self.assertGreater(e.ruta.stat().st_mtime, 0)

    def test_solo_de_geofabrik(self):
        self.assertEqual(osm.URL_EXTRACTO.split('/')[2], 'download.geofabrik.de')
        self.assertFalse(hasattr(bici, 'OVERPASS'), 'sin Overpass')
        self.assertFalse(hasattr(vias, 'CONSULTA'))
        with self.assertRaises(osm.ExtractoNoDisponible):        # ni se intenta conectar
            osm.abrir('https://overpass-api.de/api/interpreter')
        with self.assertRaises(osm.ExtractoNoDisponible):
            osm.abrir('http://download.geofabrik.de/x.osm.pbf')
        with self.assertRaises(osm.ExtractoNoDisponible):        # «latest» redirige: solo dentro de Geofabrik
            osm._SoloGeofabrik().redirect_request(Mock(), None, 302, 'Found', {}, 'https://otro.example/x.pbf')
        e = osm.Extracto(self.raiz / 'osm', abrir=Geofabrik(self.cuerpo, url_final='https://otro.example/x'),
                         dormir=Mock())
        with self.assertRaises(osm.ExtractoNoDisponible):
            e.asegurar()
        self.assertFalse((self.raiz / 'osm' / osm.ARCHIVO).exists())


class TestCapas(Temporal):
    def capas(self, servidor):
        extracto = osm.Extracto(self.raiz / 'osm', abrir=servidor, dormir=Mock())
        return (bici.CapaOSM(self.raiz / 'vias' / vias.ARCHIVO, extracto, extraer=vias.vias_de_pbf, min_rasgos=1),
                bici.Bidegorris(self.raiz / 'bici' / 'bidegorris.geojson', extracto, min_rasgos=1))

    def test_vias_de_toda_la_red_desde_el_extracto(self):
        # #220: los trenes llegan más allá del límite de Gipuzkoa (Topo a Hendaia, E1 hasta Traña)
        sitios = {'Hendaia': (43.3525, -1.7823), 'Ermua': (43.1873, -2.5023), 'Traña-Abadiño': (43.1651, -2.6121),
                  'Lugaritz': (43.3025, -2.0007)}
        pbf = escribir_pbf(self.raiz / 'a.osm.pbf', [
            *[({'railway': 'narrow_gauge', 'name': n}, [(la, lo), (la + .001, lo)]) for n, (la, lo) in sitios.items()],
            ({'railway': 'rail', 'gauge': '1668', 'tunnel': 'yes'}, [(43.33, -1.80), (43.34, -1.80)]),
            ({'railway': 'rail', 'gauge': '1668', 'service': 'yard'}, [(43.33, -1.81), (43.34, -1.81)]),
            ({'railway': 'narrow_gauge'}, [(43.26, -2.93), (43.27, -2.93)]),          # Bilbao: fuera de la red
            ({'railway': 'abandoned'}, [(43.30, -1.99), (43.31, -1.99)]),
            ({'railway': 'light_rail', 'gauge': '1000'}, [(43.30, -1.95), (43.30, -1.951), (43.30, -1.6)]),  # sale del extracto
        ], sin_nodo={(43.30, -1.6)})
        capa = vias.vias_de_pbf(pbf)
        props = [(f['properties']['grupo'], f['properties']['tunel']) for f in capa['features']]
        self.assertEqual(props, [('euskotren', False)] * 4 + [('renfe', True), ('euskotren', False)])
        coords = [f['geometry']['coordinates'] for f in capa['features']]
        for nombre, (la, lo) in sitios.items():
            self.assertIn([round(lo, 5), round(la, 5)], [c[0] for c in coords], nombre)
        self.assertEqual(coords[-1], [[-1.95, 43.3], [-1.951, 43.3]], 'sin el nodo que falta')

    def test_bidegorris_dentro_de_gipuzkoa_con_las_etiquetas_de_overpass(self):
        pbf = escribir_pbf(self.raiz / 'b.osm.pbf', [
            ({'highway': 'cycleway', 'name': 'Bidegorri'}, [(43.30, -2.00), (43.301, -2.00)]),
            ({'highway': 'path', 'bicycle': 'designated'}, [(43.31, -2.00), (43.311, -2.00)]),
            ({'highway': 'path'}, [(43.32, -2.00), (43.321, -2.00)]),                  # sin bici señalizada
            ({'highway': 'residential', 'bicycle': 'designated'}, [(43.33, -2.00), (43.331, -2.00)]),
            ({'highway': 'cycleway'}, [(43.30, -2.20), (43.301, -2.20)]),               # fuera de Gipuzkoa
            ({'highway': 'footway', 'bicycle': 'designated'}, [(43.35, -2.15), (43.35, -2.05)]),   # cruza el límite
        ])
        capa = bici.bidegorris_de_pbf(pbf)
        self.assertEqual([(f['properties']['nombre'], f['properties']['segregado']) for f in capa['features']],
                         [('Bidegorri', True), (None, False), (None, False)])
        self.assertEqual(capa['features'][2]['geometry']['coordinates'], [[-2.15, 43.35], [-2.05, 43.35]],
                         'la vía entera, como Overpass')
        sin_limite = escribir_pbf(self.raiz / 'c.osm.pbf', [({'highway': 'cycleway'}, [(43.3, -2.0), (43.31, -2.0)])],
                                  limite=None)
        with self.assertRaisesRegex(ValueError, 'límite'):
            bici.bidegorris_de_pbf(sin_limite)

    def test_anillos_de_tramos_sueltos_y_al_reves(self):
        # El límite de Gipuzkoa son muchas vías, en cualquier orden y sentido; lo que no cierra se descarta
        tramos = [[(0, 0), (0, 5)], [(10, 10), (0, 10), (0, 5)], [(10, 10), (10, 0)], [(10, 0), (0, 0)],
                  [(20, 20), (21, 21)]]
        (anillo,) = osm.anillos(tramos)
        self.assertEqual((anillo[0], len(anillo)), (anillo[-1], 6))
        self.assertTrue(osm.Dentro([anillo])(5, 5))

    def test_poligono_con_agujero(self):
        dentro = osm.Dentro([[(0, 0), (0, 10), (10, 10), (10, 0), (0, 0)], [(4, 4), (4, 6), (6, 6), (6, 4), (4, 4)]])
        self.assertEqual([dentro(1, 1), dentro(5, 5), dentro(11, 5), dentro(9.9, 9.9)], [True, False, False, True])

    def test_genera_las_dos_capas_con_una_descarga_y_sin_escribir_fuera_de_su_cache(self):
        cuerpo = escribir_pbf(self.raiz / 'd.osm.pbf', [
            ({'railway': 'rail', 'gauge': '1668'}, [(43.33, -1.80), (43.34, -1.80)]),
            ({'highway': 'cycleway'}, [(43.30, -2.00), (43.301, -2.00)])]).read_bytes()
        (self.raiz / 'd.osm.pbf').unlink()
        gtfs = self.raiz / 'red' / 'gtfs'
        gtfs.mkdir(parents=True)
        (gtfs / 'feed.zip').write_bytes(b'gtfs')
        trabajo = self.raiz / 'cwd'
        trabajo.mkdir()
        antes = os.getcwd()
        os.chdir(trabajo)
        self.addCleanup(os.chdir, antes)
        servidor = Geofabrik(cuerpo)
        capa_vias, capa_bici = self.capas(servidor)
        self.assertTrue(capa_vias.generar())
        self.assertTrue(capa_bici.generar())
        self.assertEqual(len([u for u in servidor.pedidas if u.endswith('.pbf')]), 1, 'una descarga para las dos')
        self.assertEqual(ficheros(self.raiz), ['bici/bidegorris.geojson', 'osm/pais-vasco.osm.pbf',
                                               'osm/pais-vasco.osm.pbf.md5', 'red/gtfs/feed.zip', f'vias/{vias.ARCHIVO}'])
        self.assertEqual((gtfs / 'feed.zip').read_bytes(), b'gtfs')
        capa = json.loads(capa_vias.obtener())
        self.assertEqual((capa['fuente'], capa['datos_osm_utc']), ('© OpenStreetMap (ODbL)', FECHA))

    def test_si_falla_sirve_la_anterior_y_espera_para_reintentar(self):
        reloj = Mock(return_value=1e10)
        archivo = self.raiz / 'vias' / vias.ARCHIVO
        archivo.parent.mkdir()
        archivo.write_bytes(b'{"capa": "vieja"}')
        os.utime(archivo, (0, 0))
        extracto = osm.Extracto(self.raiz / 'osm', abrir=Mock(side_effect=OSError('sin red')), dormir=Mock(), reloj=reloj)
        capa = bici.CapaOSM(archivo, extracto, extraer=vias.vias_de_pbf, min_rasgos=1, reloj=reloj)
        capa._en_segundo_plano = Mock(side_effect=capa.generar)
        self.assertEqual(capa.obtener(), b'{"capa": "vieja"}', 'nunca un 503 por esto')
        self.assertIn('ExtractoNoDisponible', capa.ultimo_error)
        capa.obtener()
        self.assertEqual(capa._en_segundo_plano.call_count, 1, 'sin martillear a Geofabrik en cada petición')
        reloj.return_value += bici.ESPERA_FALLO_S
        capa.obtener()
        self.assertEqual(capa._en_segundo_plano.call_count, 2)
        self.assertEqual(archivo.read_bytes(), b'{"capa": "vieja"}')

    def test_contrato_de_la_api(self):
        cuerpo = escribir_pbf(self.raiz / 'e.osm.pbf', [
            ({'railway': 'narrow_gauge', 'tunnel': 'yes'}, [(43.30, -2.00), (43.31, -2.00)]),
            ({'highway': 'cycleway', 'name': 'Bidegorri'}, [(43.30, -2.00), (43.301, -2.00)])]).read_bytes()
        capa_vias, capa_bici = self.capas(Geofabrik(cuerpo))
        capa_vias.generar()
        capa_bici.generar()
        cliente = TestClient(crear_app(Mock(), estaciones_bici=Mock(), bidegorris=capa_bici, vias=capa_vias))
        self.addCleanup(cliente.close)
        v, b = cliente.get('/api/v1/vias'), cliente.get('/api/v1/bidegorris')
        self.assertEqual((v.status_code, b.status_code), (200, 200))
        self.assertEqual(v.json()['features'][0], {'type': 'Feature', 'properties': {'grupo': 'euskotren', 'tunel': True},
                                                   'geometry': {'type': 'LineString',
                                                                'coordinates': [[-2.0, 43.3], [-2.0, 43.31]]}})
        self.assertEqual(b.json()['features'][0]['properties'], {'nombre': 'Bidegorri', 'segregado': True})
        self.assertEqual(b.json()['type'], 'FeatureCollection')


if __name__ == '__main__':
    unittest.main()
