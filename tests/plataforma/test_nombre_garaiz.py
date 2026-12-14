"""Hacia fuera, el backend se llama Garaiz (#276): títulos de la documentación de las dos API y un solo User-Agent
con el nombre y la dirección en todas las peticiones a terceros."""

import unittest
from unittest.mock import Mock, patch

from plataforma.api.app import crear_app as crear_api
from plataforma.ingesta import catalogo, moveuskadi, recolector
from plataforma.planificador import avisos, bici, osm, referencia
from plataforma.planificador.api import crear_app as crear_planificador


class _Respuesta:
    status = 200
    headers = {}

    def __init__(self, cuerpo=b'{}'):
        self.cuerpo = cuerpo

    def read(self, n=-1):
        return self.cuerpo

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class TituloDeLasAPI(unittest.TestCase):
    def test_la_api_de_lectura_se_presenta_como_garaiz(self):
        app = crear_api(dsn='postgresql://nadie@localhost/test_nada')     # sin arrancar: no conecta
        self.assertEqual(app.title, 'Garaiz · API')
        self.assertEqual(app.contact['url'], 'https://gipuzkoa.garaiz.eus')

    def test_el_planificador_se_presenta_como_garaiz(self):
        app = crear_planificador(Mock(), estaciones_bici=Mock(), bidegorris=Mock(), vias=Mock())
        self.assertEqual(app.title, 'Garaiz · Planificador')
        self.assertEqual(app.contact['url'], 'https://gipuzkoa.garaiz.eus')


class UnSoloUserAgent(unittest.TestCase):
    def setUp(self):
        self.agentes = {}

    def _captura(self, fuente, cuerpo=b'{}'):
        def abrir(peticion, timeout=None):
            self.agentes[fuente] = peticion.get_header('User-agent')
            return _Respuesta(cuerpo)
        return abrir

    def test_todas_las_fuentes_piden_con_el_mismo_user_agent_de_garaiz(self):
        with patch.object(moveuskadi, 'urlopen', self._captura('moveuskadi')):
            moveuskadi.descargar('https://example.invalid/a')
        with patch.object(catalogo, 'urlopen', self._captura('catalogo')):
            catalogo.descargar_indice()
        with patch.object(recolector, 'urlopen', self._captura('recolector')):
            recolector.descargar_condicional('https://example.invalid/b')
        with patch.object(avisos, 'urlopen', self._captura('avisos')):
            avisos.descargar('https://example.invalid/c')
        with patch.object(bici, 'urlopen', self._captura('bici')):
            bici.leer_json('https://example.invalid/d')
        with patch.object(osm, '_opener', Mock(open=self._captura('osm'))):
            osm.abrir('https://download.geofabrik.de/x.osm.pbf')
        manifiesto = [{'carpeta': 'x', 'sha256': '0' * 64, 'url': 'https://example.invalid/e.zip'}]
        with patch.object(referencia, 'comprobar_destino'):
            referencia.descargar(manifiesto, '/nonexistent-garaiz', abrir=self._captura('referencia', b''),
                                 avisar=lambda *_: None)

        self.assertEqual(sorted(self.agentes), ['avisos', 'bici', 'catalogo', 'moveuskadi', 'osm', 'recolector',
                                                'referencia'])
        distintos = set(self.agentes.values())
        self.assertEqual(len(distintos), 1, f'un solo User-Agent: {self.agentes}')
        agente = distintos.pop()
        self.assertTrue(agente.startswith('Garaiz'), agente)
        self.assertIn('+https://gipuzkoa.garaiz.eus', agente)


if __name__ == '__main__':
    unittest.main()
