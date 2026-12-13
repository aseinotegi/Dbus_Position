"""Un solo extracto de OpenStreetMap para el callejero y las capas, y su estado en /api/v1/estado (#241).

Cada prueba escribe su PBF con pyosmium en un temporal y sirve la descarga con el Geofabrik falso de ``test_osm``."""

import gzip
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import osmium
from fastapi.testclient import TestClient

from plataforma.planificador import bici, osm, vias
from plataforma.planificador.api import crear_app
from plataforma.planificador.servicio import Servicio
from plataforma.red_multimodal import callejero
from tests.plataforma.test_osm import FECHA, Geofabrik, ficheros


def cuadrado(la0, lo0, la1, lo1):
    return [(la0, lo0), (la0, lo1), (la1, lo1), (la1, lo0), (la0, lo0)]


def escribir(ruta, nodos=(), vias_osm=(), municipios=()):
    """PBF con ``nodos`` [(etiquetas, (lat, lon))], ``vias_osm`` [(etiquetas, [(lat, lon)…])] y ``municipios``
    [(nombre, [(papel, [(lat, lon)…]), …])] como relaciones de límite municipal (admin_level 8)."""
    cabecera = osmium.io.Header()
    cabecera.set('osmosis_replication_timestamp', FECHA)
    ids, todos, ways, rels = {}, [], [], []

    def nuevo(etiquetas, p):
        todos.append((len(todos) + 1, etiquetas, p))
        return len(todos)

    def nodo(p):
        if p not in ids:
            ids[p] = nuevo({}, p)
        return ids[p]
    for etiquetas, p in nodos:
        nuevo(etiquetas, p)
    for etiquetas, puntos in vias_osm:
        ways.append((etiquetas, [nodo(p) for p in puntos]))
    for nombre, partes in municipios:
        miembros = []
        for papel, puntos in partes:
            ways.append(({}, [nodo(p) for p in puntos]))
            miembros.append(('w', len(ways), papel))
        rels.append(({'type': 'boundary', 'boundary': 'administrative', 'admin_level': '8', 'name': nombre}, miembros))
    with osmium.SimpleWriter(str(ruta), header=cabecera) as w:
        for i, etiquetas, (lat, lon) in todos:
            w.add_node(osmium.osm.mutable.Node(id=i, location=(lon, lat), tags=etiquetas, version=1))
        for i, (etiquetas, refs) in enumerate(ways, 1):
            w.add_way(osmium.osm.mutable.Way(id=i, nodes=refs, tags=etiquetas, version=1))
        for i, (etiquetas, miembros) in enumerate(rels, 1):
            w.add_relation(osmium.osm.mutable.Relation(id=i, members=miembros, tags=etiquetas, version=1))
    return ruta


def extracto_de_prueba(ruta):
    """Donostia con un enclave de Hernani dentro (papel «inner» en Donostia, como Ataun en Zaldibia), un pueblo, un
    hospital, una calle, un parque y un lugar fuera de la zona del callejero."""
    return escribir(ruta, nodos=[
        ({'place': 'town', 'name': 'Donostia / San Sebastián'}, (43.31, -1.98)),
        ({'amenity': 'hospital', 'name': 'Ospitalea'}, (43.32, -1.97)),
        ({'place': 'hamlet', 'name': 'Enklabea'}, (43.335, -1.935)),
        ({'place': 'town', 'name': 'Bilbo'}, (43.26, -2.93)),                  # fuera de ZONA_GIPUZKOA
        ({'amenity': 'bench'}, (43.30, -1.99)),                                   # sin nombre
    ], vias_osm=[
        ({'highway': 'residential', 'name': 'Easo kalea'}, [(43.30, -1.99), (43.301, -1.99), (43.302, -1.99)]),
        ({'leisure': 'park', 'name': 'Parkea'}, cuadrado(43.30, -1.96, 43.302, -1.958)),
    ], municipios=[
        ('Donostia', [('outer', cuadrado(43.25, -2.05, 43.40, -1.90)), ('inner', cuadrado(43.33, -1.94, 43.34, -1.93))]),
        ('Hernani', [('outer', cuadrado(43.33, -1.94, 43.34, -1.93))]),
    ])


class Temporal(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.raiz = Path(d.name)


class TestCallejeroSinCache(Temporal):
    def test_callejero_desde_el_extracto_con_enclaves_y_fechas(self):
        c = callejero.construir(extracto_de_prueba(self.raiz / 'a.osm.pbf'), avisar=lambda _t: None)
        por_nombre = {e['n']: e for e in c['entradas']}
        self.assertEqual(set(por_nombre), {'Donostia / San Sebastián', 'Ospitalea', 'Enklabea', 'Easo kalea', 'Parkea'})
        self.assertEqual((por_nombre['Easo kalea']['lat'], por_nombre['Easo kalea']['t']), (43.301, 'calle'),
                         'una calle, en su nodo central')
        self.assertEqual((round(por_nombre['Parkea']['lat'], 4), por_nombre['Parkea']['s']), (43.3008, 'parque'))
        self.assertEqual(por_nombre['Ospitalea']['m'], 'Donostia')
        self.assertEqual(por_nombre['Enklabea']['m'], 'Hernani', 'el enclave no es de Donostia')
        self.assertEqual(c.get('datos_osm_utc'), FECHA)
        self.assertTrue(c.get('generado_utc'))

    def test_anillos_de_dos_terminos_que_se_tocan_en_un_punto(self):
        # Cuatro tramos se juntan en (1, 1): no se mezclan los dos cuadrados en un anillo que se cruza
        tramos = [[(0, 0), (0, 1), (1, 1)], [(1, 1), (1, 2), (2, 2)], [(2, 2), (2, 1), (1, 1)], [(1, 1), (1, 0), (0, 0)]]
        self.assertEqual(sorted(len(a) for a in osm.anillos(tramos)), [5, 5])
        b1, b2, a2, a1 = tramos[1], tramos[2], tramos[3], tramos[0]
        self.assertEqual(sorted(len(a) for a in osm.anillos([b1, b2, a2, a1])), [5, 5], 'no un ocho de 9 puntos')

    def test_sin_url_propia_ni_descarga_propia(self):
        self.assertFalse(hasattr(callejero, 'URL_EXTRACTO'), 'la ruta antigua de Geofabrik (301) y sin md5')
        self.assertFalse(hasattr(callejero, 'descargar_extracto'))


class TestServicio(Temporal):
    def servicio(self, servidor):
        s = Servicio(carpeta_gtfs=self.raiz / 'gtfs', carpeta_red=self.raiz / 'red_multimodal', tiempo_real=False)
        self.assertIsInstance(getattr(s, 'extracto', None), osm.Extracto, 'el servicio tiene el extracto compartido')
        self.assertEqual(s.extracto.carpeta, self.raiz / 'osm')
        s.extracto = osm.Extracto(self.raiz / 'osm', abrir=servidor, dormir=Mock())
        return s

    def test_callejero_y_capas_con_una_sola_descarga(self):
        cuerpo = extracto_de_prueba(self.raiz / 'x.osm.pbf').read_bytes()
        (self.raiz / 'x.osm.pbf').unlink()
        servidor = Geofabrik(cuerpo)
        s = self.servicio(servidor)
        viejo = self.raiz / 'callejero' / 'pais-vasco.osm.pbf'
        viejo.parent.mkdir()
        viejo.write_bytes(b'copia propia de antes')
        s.actualizar_callejero()
        self.assertIsNotNone(s.callejero)
        self.assertFalse(viejo.exists(), 'la copia propia del callejero sobra')
        capa = bici.CapaOSM(self.raiz / 'vias' / vias.ARCHIVO, s.extracto, extraer=lambda _p: {'features': [1]},
                            min_rasgos=1)
        self.assertTrue(capa.generar())
        self.assertEqual(len([u for u in servidor.pedidas if u.endswith('.pbf')]), 1, 'una descarga para todo')
        self.assertEqual(ficheros(self.raiz), ['callejero/callejero.json.gz', 'osm/pais-vasco.osm.pbf',
                                               'osm/pais-vasco.osm.pbf.md5', f'vias/{vias.ARCHIVO}'])
        with patch.object(osm, 'Extracto', side_effect=AssertionError('segundo extracto')):
            crear_app(s, estaciones_bici=Mock())                 # las capas usan el del servicio

    def test_estado_con_fechas_y_ultimo_error(self):
        s = self.servicio(Mock(side_effect=OSError('sin red')))
        ruta = self.raiz / 'callejero' / 'callejero.json.gz'
        ruta.parent.mkdir()
        with gzip.open(ruta, 'wt', encoding='utf-8') as f:     # un callejero de antes de #241: sin fechas dentro
            json.dump({'version': 1, 'entradas': []}, f)
        os.utime(ruta, (0, 0))
        s.actualizar_callejero()
        self.assertEqual(s.callejero['entradas'], [], 'se sigue usando el que había')
        vias_capa = bici.CapaOSM(self.raiz / 'vias' / vias.ARCHIVO, s.extracto, min_rasgos=1)
        vias_capa.archivo.parent.mkdir()
        vias_capa.archivo.write_text(json.dumps({'features': [], 'generado_utc': '2026-12-13T04:00:00+00:00',
                                                 'datos_osm_utc': FECHA}))
        bide = bici.Bidegorris(self.raiz / 'bici' / 'bidegorris.geojson', s.extracto)
        bide.ultimo_error = 'ExtractoNoDisponible: sin red'
        cliente = TestClient(crear_app(s, estaciones_bici=Mock(), bidegorris=bide, vias=vias_capa))
        self.addCleanup(cliente.close)
        e = cliente.get('/api/v1/estado').json()['osm']
        self.assertEqual(e['vias'], {'generado_utc': '2026-12-13T04:00:00+00:00', 'datos_osm_utc': FECHA,
                                     'ultimo_error': None, 'archivo': vias.ARCHIVO})
        self.assertEqual(e['bidegorris'], {'generado_utc': None, 'datos_osm_utc': None,
                                           'ultimo_error': 'ExtractoNoDisponible: sin red', 'archivo': None})
        self.assertEqual(e['callejero']['generado_utc'], '1970-01-01T00:00:00+00:00', 'del fichero, si no lo lleva')
        self.assertIn('ExtractoNoDisponible', e['callejero']['ultimo_error'])


class TestFechaDatos(Temporal):
    def test_cierra_el_lector(self):
        lector = Mock()
        lector.header.return_value.get.return_value = FECHA
        with patch.object(osmium.io, 'Reader', return_value=lector):
            self.assertEqual(osm.fecha_datos(self.raiz / 'x.osm.pbf'), FECHA)
        lector.close.assert_called_once()


if __name__ == '__main__':
    unittest.main()
