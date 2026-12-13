"""Buscador de lugares de «¿A dónde vas?» (#235): lugares conocidos de Donostia y nombres repetidos por cercanía.

En producción «Buen Pastor» y «Catedral» no daban nada (el callejero descartaba los templos de OSM) y «Anoeta» desde
Gros ponía primero el pueblo de Anoeta y dejaba la estación de Donostia fuera de las ocho primeras."""

import gzip
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from fastapi.testclient import TestClient

from plataforma.planificador.api import crear_app
from plataforma.planificador.servicio import Servicio
from plataforma.red_multimodal import callejero, paradas

GROS = (43.3225, -1.9750)
TOLOSA = (43.1360, -2.0780)
ZUMAIA = (43.2960, -2.2570)
BEASAIN = (43.0465, -2.2009)
ARRASATE = (43.0650, -2.4900)

OSM_LOIOLA = """<?xml version='1.0' encoding='UTF-8'?>
<osm version="0.6" generator="prueba">
  <node id="1" version="1" lat="43.1750" lon="-2.2830"/>
  <node id="2" version="1" lat="43.1750" lon="-2.2820"/>
  <node id="3" version="1" lat="43.1760" lon="-2.2820"/>
  <node id="4" version="1" lat="43.1760" lon="-2.2830"/>
  <way id="10" version="1"><nd ref="1"/><nd ref="2"/><nd ref="3"/><nd ref="4"/><nd ref="1"/></way>
  <relation id="5562813" version="1">
    <member type="way" ref="10" role="outer"/>
    <tag k="type" v="multipolygon"/><tag k="amenity" v="place_of_worship"/><tag k="building" v="yes"/>
    <tag k="historic" v="yes"/><tag k="name" v="Loiolako Basilika"/><tag k="name:es" v="Basílica de Loyola"/>
  </relation>
</osm>
"""


def catedral_osm():
    """Lo que ``leer`` saca de OSM para la catedral del Buen Pastor (vía 28211382) y una ermita de Tolosa."""
    catedral = {'amenity': 'place_of_worship', 'building': 'cathedral', 'name': 'Artzain Onaren katedrala',
                'name:es': 'Catedral del Buen Pastor', 'name:eu': 'Artzain Onaren katedrala'}
    ermita = {'amenity': 'place_of_worship', 'building': 'chapel', 'name': 'San Esteban ermita'}
    plaza = {'highway': 'pedestrian', 'name': 'Artzain Onaren plaza'}
    vias = [(catedral, (43.316887, -1.981694)), (ermita, (43.1300, -2.0700)), (plaza, (43.317207, -1.981901))]
    return [], vias, ([], {}, {})


def construir_con(osm_leido):
    with mock.patch.object(callejero, 'leer', return_value=osm_leido), \
            mock.patch.object(callejero.osm, 'fecha_datos', return_value=None), tempfile.TemporaryDirectory() as d:
        ruta = Path(d) / 'callejero.json.gz'
        callejero.guardar(callejero.construir('extracto.osm.pbf', avisar=lambda *_: None), ruta)
        return callejero.cargar(ruta)


class TestTemplosEnElCallejero(unittest.TestCase):
    def setUp(self):
        self.c = construir_con(catedral_osm())

    def test_buen_pastor_y_catedral_dan_la_catedral(self):
        """Regresión (#235): «Buen Pastor» y «Catedral» no daban ningún resultado."""
        for q in ('Buen Pastor', 'Catedral', 'catedral del buen pastor', 'Artzain Ona'):
            with self.subTest(q=q):
                r = callejero.buscar(self.c, q, 3)
                self.assertTrue(r, f'«{q}» no da nada')
                self.assertEqual(r[0]['nombre'], 'Artzain Onaren katedrala')
                self.assertEqual(r[0]['tipo'], 'catedral')

    def test_las_iglesias_no_tapan_otros_lugares(self):
        """Hay ~700 iglesias y ermitas con nombre de santo: «San Juan» sigue dando antes el hospital San Juan de Dios
        que la ermita que se llama exactamente así, y «San Esteban» sigue encontrando la ermita."""
        hospital = {'amenity': 'hospital', 'name': 'San Juan de Dios ospitalea'}
        ermita = {'amenity': 'place_of_worship', 'building': 'chapel', 'name': 'San Juan'}
        c = construir_con(([(hospital, 43.3080, -2.0110)], [(ermita, (43.2000, -2.1000))], ([], {}, {})))
        self.assertEqual([r['nombre'] for r in callejero.buscar(c, 'San Juan', 2)],
                         ['San Juan de Dios ospitalea', 'San Juan'])
        self.assertEqual(callejero.buscar(c, 'San Juan', 2)[1]['tipo'], 'iglesia')
        self.assertEqual(callejero.buscar(self.c, 'San Esteban', 1)[0]['tipo'], 'iglesia')

    def test_templos_importantes_sin_rebaja(self):
        """Revisión de #249: Arantzazu, Dorleta o Loinatz están en OSM como building=church; por el nombre o por
        wikidata no quedan rebajados como una iglesia más."""
        arantzazu = {'amenity': 'place_of_worship', 'building': 'church', 'name': 'Arantzazuko Amaren Santutegia',
                     'name:es': 'Basílica de Nuestra Señora de Aránzazu', 'wikidata': 'Q133296977'}
        dorleta = {'amenity': 'place_of_worship', 'building': 'church', 'name': 'Dorletako santutegia'}
        notable = {'amenity': 'place_of_worship', 'building': 'church', 'name': 'San Bizente eliza', 'wikidata': 'Q1'}
        eliza = {'amenity': 'place_of_worship', 'building': 'church', 'name': 'Arantzazuko Amaren Eliza'}
        ikastola = {'amenity': 'school', 'name': 'Arantzazuko Ama ikastola'}
        c = construir_con(([], [(eliza, (43.20, -2.10)), (ikastola, (43.06, -2.49)), (arantzazu, (43.0, -2.40)),
                                (dorleta, (43.02, -2.45)), (notable, (43.32, -1.98))], ([], {}, {})))
        r = callejero.buscar(c, 'Arantzazu', 3)
        self.assertEqual([(x['nombre'], x['tipo']) for x in r],
                         [('Arantzazuko Amaren Santutegia', 'basílica'), ('Arantzazuko Ama ikastola', 'colegio'),
                          ('Arantzazuko Amaren Eliza', 'iglesia')])
        self.assertEqual(callejero.buscar(c, 'Dorleta', 1)[0]['tipo'], 'santuario')
        self.assertEqual(callejero.buscar(c, 'San Bizente', 1)[0]['tipo'], 'templo')

    def test_la_basilica_de_loiola_dibujada_como_relacion(self):
        """Revisión de #249: «Loiolako basilika» no daba nada: en OSM es una relación, y no se leían."""
        with tempfile.TemporaryDirectory() as d:
            ruta = Path(d) / 'loiola.osm'
            ruta.write_text(OSM_LOIOLA, encoding='utf-8')
            c = callejero.construir(ruta, avisar=lambda *_: None)
        e = [x for x in c['entradas'] if x['n'] == 'Loiolako Basilika']
        self.assertEqual(len(e), 1)
        self.assertEqual((e[0]['t'], e[0]['s']), ('interés', 'basílica'))
        self.assertAlmostEqual(e[0]['lat'], 43.1754, places=3)          # en la media de sus nodos
        with tempfile.TemporaryDirectory() as d:
            callejero.guardar(c, Path(d) / 'c.json.gz')
            c = callejero.cargar(Path(d) / 'c.json.gz')
        for q in ('Loiolako basilika', 'Basílica de Loyola'):
            with self.subTest(q=q):
                self.assertEqual(callejero.buscar(c, q, 1)[0]['nombre'], 'Loiolako Basilika')

    def test_un_callejero_de_la_version_anterior_se_rehace(self):
        """El callejero guardado de antes no tiene los templos: se rehace aunque tenga menos de una semana."""
        with tempfile.TemporaryDirectory() as d:
            s = Servicio(carpeta_gtfs=Path(d) / 'gtfs', carpeta_red=Path(d) / 'red', tiempo_real=False)
            s.carpeta_callejero.mkdir(parents=True)
            with gzip.open(s.carpeta_callejero / 'callejero.json.gz', 'wt', encoding='utf-8') as f:
                json.dump({'version': callejero.VERSION - 1, 'entradas': []}, f)
            nuevo = {'version': callejero.VERSION, 'entradas': [
                {'n': 'Artzain Onaren katedrala', 'a': [], 't': 'interés', 's': 'catedral', 'lat': 43.3, 'lon': -1.98,
                 'm': 'Donostia'}]}
            with mock.patch.object(callejero, 'construir', return_value=nuevo) as construir, \
                    mock.patch.object(s, 'extracto', mock.Mock(**{'asegurar.return_value': Path(d) / 'x.pbf'})):
                s.actualizar_callejero()
            construir.assert_called_once()
            self.assertEqual(s.callejero['version'], callejero.VERSION)


def lugar(nombre, municipio, tipo, lat, lon, importancia=1):
    return {'nombre': nombre, 'municipio': municipio, 'tipo': tipo, 'lat': lat, 'lon': lon, 'paradas': [],
            'operadores': ['euskotren' if tipo == 'estación' else 'lurraldebus'], 'modos': ['tren' if tipo == 'estación' else 'bus'],
            'importancia': importancia, 'buscar': paradas.normalizar(f'{nombre} {municipio}')}


def red_anoeta():
    """Las de producción para «Anoeta»: el pueblo (estación y paradas del municipio) y la estación de Donostia."""
    lugares = {
        'L1': lugar('Anoeta', 'Anoeta', 'estación', 43.1626, -2.0704, 20),
        'L2': lugar('Industrialdea', 'Anoeta', 'parada', 43.1577, -2.0683),
        'L3': lugar('Argoin Kalea', 'Anoeta', 'parada', 43.1614, -2.0694),
        'L4': lugar('San Juan Kalea', 'Anoeta', 'parada', 43.1627, -2.0714),
        'L5': lugar('Herriko Plaza 2, Renfeko Zubia', 'Anoeta', 'parada', 43.1619, -2.0705),
        'L6': lugar('Anoeta', 'Donostia', 'estación', 43.3021, -1.9754, 4),
        'L7': lugar('Aita Donostia Plaza, Anoeta', 'Donostia', 'parada', 43.3028, -1.9751),
        'L8': lugar('Anoeta', 'Donostia', 'parada', 43.3028, -1.9752),
        'L9': lugar('Hondarribia', 'Arrasate', 'parada', 43.0640, -2.4890),
        'L10': lugar('Sabin Arana Goiri Kalea', 'Hondarribia', 'parada', 43.3640, -1.7930, 3),
    }
    return {'fecha': '2026-12-14', 'paradas': {}, 'patrones': [], 'lugares': lugares,
            'municipios': ['Anoeta', 'Arrasate', 'Donostia', 'Hondarribia', 'Tolosa']}


def callejero_anoeta():
    entradas = [
        {'n': 'Anoeta', 'a': [], 't': 'municipio', 's': 'village', 'lat': 43.1621, 'lon': -2.0712, 'm': 'Anoeta'},
        {'n': 'Anoeta', 'a': [], 't': 'barrio', 's': 'neighbourhood', 'lat': 43.3012, 'lon': -1.9719, 'm': 'Donostia'},
        {'n': 'Anoetako udaletxea', 'a': [], 't': 'interés', 's': 'ayuntamiento', 'lat': 43.1614, 'lon': -2.0714,
         'm': 'Anoeta'},
        {'n': 'Anoetako Herri Ikastola', 'a': [], 't': 'interés', 's': 'colegio', 'lat': 43.1583, 'lon': -2.0700,
         'm': 'Anoeta'},
        {'n': 'Anoeta sakabanatua', 'a': [], 't': 'calle', 's': 'calle', 'lat': 43.1643, 'lon': -2.0724, 'm': 'Anoeta'},
        {'n': 'Kursaal Auditorium', 'a': [], 't': 'interés', 's': 'teatro', 'lat': 43.3245, 'lon': -1.9791,
         'm': 'Donostia'},
        {'n': 'Tolosa hiribidea', 'a': [], 't': 'calle', 's': 'calle', 'lat': 43.3080, 'lon': -2.0150, 'm': 'Donostia'},
        {'n': 'Tolosa', 'a': [], 't': 'municipio', 's': 'town', 'lat': 43.1360, 'lon': -2.0780, 'm': 'Tolosa'},
        {'n': 'Hondarribia', 'a': [], 't': 'municipio', 's': 'town', 'lat': 43.3620, 'lon': -1.7910,
         'm': 'Hondarribia'},
    ]
    with tempfile.TemporaryDirectory() as d:
        ruta = Path(d) / 'c.json.gz'
        with gzip.open(ruta, 'wt', encoding='utf-8') as f:
            json.dump({'version': callejero.VERSION, 'entradas': entradas}, f)
        return callejero.cargar(ruta)


class TestNombresRepetidosPorCercania(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.s = Servicio(carpeta_gtfs=Path(self.tmp.name) / 'gtfs', carpeta_red=Path(self.tmp.name) / 'red',
                          tiempo_real=False)
        self.s.arrancar = lambda: None
        self.s.callejero = callejero_anoeta()
        self.red = red_anoeta()
        self.s.red = lambda dia: self.red
        self.cliente = TestClient(crear_app(self.s, estaciones_bici=mock.Mock(), bidegorris=mock.Mock(),
                                            vias=mock.Mock()), raise_server_exceptions=False)
        self.addCleanup(self.cliente.close)

    def buscar(self, q, cerca=None, n=8):
        params = {'q': q, 'n': n, **({'cerca': f'{cerca[0]},{cerca[1]}'} if cerca else {})}
        r = self.cliente.get('/api/v1/lugares', params=params)
        self.assertEqual(r.status_code, 200, r.text)
        return [(l['nombre'], l['municipio'], l['tipo']) for l in r.json()['lugares']]

    def test_anoeta_desde_gros_pone_primero_la_de_donostia(self):
        """Regresión (#235): desde Gros, la estación de Euskotren de Donostia ni salía entre las ocho primeras."""
        r = self.buscar('Anoeta', GROS)
        # Las «Anoeta» de Donostia (barrio, estación y parada) primero y juntas; el pueblo sigue saliendo detrás
        self.assertEqual([x[1] for x in r[:5]], ['Donostia'] * 3 + ['Anoeta'] * 2)
        self.assertIn(('Anoeta', 'Donostia', 'estación'), r[:3])
        self.assertEqual({x[0] for x in r[:5]}, {'Anoeta'})

    def test_anoeta_desde_tolosa_pone_primero_el_pueblo(self):
        """Contrato: cerca del pueblo, el pueblo sigue primero, y la Anoeta de Donostia sigue en la lista."""
        r = self.buscar('Anoeta', TOLOSA)
        self.assertEqual([x[1] for x in r[:2]], ['Anoeta', 'Anoeta'])
        self.assertIn(('Anoeta', 'Donostia', 'barrio'), r)

    def test_sin_posicion_el_orden_no_cambia(self):
        """Contrato: sin ``cerca`` la respuesta es la de siempre (el municipio que se llama así, primero)."""
        self.assertEqual(self.buscar('Anoeta')[0], ('Anoeta', 'Anoeta', 'estación'))

    def test_la_cercania_no_quita_el_municipio_a_un_nombre_que_no_se_repite(self):
        """«Tolosa» desde Gros sigue siendo el municipio: «Tolosa hiribidea» no se llama igual."""
        self.assertEqual(self.buscar('Tolosa', GROS)[0], ('Tolosa', 'Tolosa', 'municipio'))

    def test_kursaal(self):
        self.assertEqual(self.buscar('Kursaal', GROS)[0][0], 'Kursaal Auditorium')

    def test_hondarribia_desde_lejos_es_el_municipio(self):
        """Revisión de #249: desde Zumaia o Beasain, la parada «Hondarribia» de Arrasate (25–30 km) adelantaba al
        municipio (45–55 km). Solo cuenta una cercanía real: a 5 km o menos y 3 veces más cerca que el primero."""
        for desde in (ZUMAIA, BEASAIN, GROS):
            with self.subTest(desde=desde):
                self.assertEqual(self.buscar('Hondarribia', desde)[0], ('Hondarribia', 'Hondarribia', 'municipio'))

    def test_hondarribia_en_arrasate_es_la_parada_de_al_lado(self):
        """Decisión del equipo (#235): en Arrasate, a menos de 5 km, sube la parada «Hondarribia» de su pueblo."""
        self.assertEqual(self.buscar('Hondarribia', ARRASATE)[0], ('Hondarribia', 'Arrasate', 'parada'))

    def test_cerca_invalida_da_422(self):
        for cerca in ('nan,0', 'inf,1', '91,0', '0,181', '43.3', 'a,b', '43.3,-1.9,1', '4' * 30 + ',1'):
            with self.subTest(cerca=cerca):
                r = self.cliente.get('/api/v1/lugares', params={'q': 'Anoeta', 'cerca': cerca})
                self.assertEqual(r.status_code, 422, r.text)


if __name__ == '__main__':
    unittest.main()
