"""Vías de tren de OpenStreetMap para la red del mapa (``planificador.vias``) y su API."""

import json
import re
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

from fastapi.testclient import TestClient

from plataforma.planificador import bici, vias
from plataforma.planificador.api import crear_app


def via(tags, n=3, tunel=False):
    t = dict(tags, **({'tunnel': 'yes'} if tunel else {}))
    return {'type': 'way', 'tags': t, 'geometry': [{'lat': 43.3 + k / 1000, 'lon': -1.98} for k in range(n)]}


class TestClasificacion(unittest.TestCase):
    def test_operador_por_ancho(self):
        self.assertEqual(vias.grupo_de({'railway': 'rail', 'gauge': '1000', 'operator': 'Euskal Trenbide Sarea'}), 'euskotren')
        self.assertEqual(vias.grupo_de({'railway': 'narrow_gauge'}), 'euskotren')
        self.assertEqual(vias.grupo_de({'railway': 'rail', 'gauge': '1668', 'operator': 'Adif'}), 'renfe')
        self.assertEqual(vias.grupo_de({'railway': 'rail', 'gauge': '1435;1668'}), 'renfe', 'mixta en Irun: Renfe')

    def test_fuera_las_que_no_son_de_viajeros(self):
        # Playas de vías, apartaderos y el tren turístico del Urola daban rayas que no son la línea
        for tags in ({'gauge': '1668', 'service': 'yard'}, {'gauge': '1668', 'service': 'siding'},
                     {'gauge': '1000', 'usage': 'tourism'}, {'gauge': '1435'}):
            self.assertIsNone(vias.grupo_de(dict(tags, railway='rail')), tags)

    def test_geojson_con_grupo_y_tunel(self):
        osm = {'elements': [via({'railway': 'rail', 'gauge': '1000'}, tunel=True), via({'railway': 'rail', 'gauge': '1668'}),
                            via({'railway': 'rail', 'gauge': '1668', 'service': 'yard'}), {'type': 'node', 'lat': 0, 'lon': 0}]}
        g = vias.geojson_vias(osm)
        self.assertEqual([(f['properties']['grupo'], f['properties']['tunel']) for f in g['features']],
                         [('euskotren', True), ('renfe', False)])


class TestCobertura(unittest.TestCase):
    """#220: los trenes llegan más allá del límite de Gipuzkoa y allí no había vía que dibujar."""

    def test_consulta_cubre_hendaia_ermua_y_trana(self):
        caja = re.search(r'\]\((-?[\d.]+),(-?[\d.]+),(-?[\d.]+),(-?[\d.]+)\);', vias.CONSULTA)
        self.assertIsNotNone(caja, 'la consulta no pide un rectángulo')
        s, o, n, e = map(float, caja.groups())
        for nombre, lat, lon in (('Hendaia', 43.3525, -1.7823), ('Ermua', 43.1873, -2.5023),
                                 ('Zaldibar', 43.1700, -2.5460), ('Traña-Abadiño', 43.1651, -2.6121),
                                 ('Lugaritz', 43.3025, -2.0007)):
            self.assertTrue(s <= lat <= n and o <= lon <= e, nombre)

    def test_con_la_consulta_nueva_la_capa_vieja_solo_mientras_se_genera(self):
        # La capa guardada con la consulta anterior no se renovaría hasta pasar sus días: fichero nuevo
        self.assertNotEqual(vias.ARCHIVO, vias.ANTERIOR)
        with tempfile.TemporaryDirectory() as d:
            nuevo, viejo = Path(d) / vias.ARCHIVO, Path(d) / vias.ANTERIOR
            viejo.write_bytes(b'{"vieja": 1}')
            capa = bici.CapaOSM(nuevo, anterior=viejo, convertir=vias.geojson_vias, min_rasgos=1,
                                leer=Mock(return_value={'elements': [via({'railway': 'narrow_gauge'})]}))
            capa._en_segundo_plano = Mock()
            self.assertEqual(capa.obtener(), b'{"vieja": 1}')        # mejor la vieja que un 503
            capa._en_segundo_plano.assert_called_once()
            self.assertTrue(capa.generar())
            self.assertEqual(json.loads(capa.obtener())['features'][0]['properties']['grupo'], 'euskotren')


class TestAPI(unittest.TestCase):
    def test_vias(self):
        capa = Mock()
        cliente = TestClient(crear_app(Mock(), estaciones_bici=Mock(), bidegorris=Mock(), vias=capa))
        self.addCleanup(cliente.close)
        capa.obtener.return_value = json.dumps(vias.geojson_vias({'elements': [via({'gauge': '1000'})]})).encode()
        r = cliente.get('/api/v1/vias')
        self.assertEqual((r.status_code, r.json()['features'][0]['properties']['grupo']), (200, 'euskotren'))
        capa.obtener.side_effect = bici.NoDisponible('generando')
        self.assertEqual(cliente.get('/api/v1/vias').status_code, 503)


if __name__ == '__main__':
    unittest.main()
