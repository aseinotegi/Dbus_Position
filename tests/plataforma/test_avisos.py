import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import Mock

from fastapi.testclient import TestClient

from plataforma.planificador import avisos
from plataforma.planificador.api import crear_app

AHORA = datetime(2026, 12, 8, 10, 0, tzinfo=timezone.utc)


def rss(*items):
    cuerpo = ''.join(
        f'<item><title>{t}</title><link>{u}</link><pubDate>{f}</pubDate>'
        + ''.join(f'<category><![CDATA[{c}]]></category>' for c in cats) + '</item>'
        for t, u, f, cats in items)
    return f'<?xml version="1.0"?><rss version="2.0"><channel><title>x</title>{cuerpo}</channel></rss>'.encode()


ES = rss(('Desvío  de la línea 13', 'https://dbus.eus/es/desvio-13/', 'Mon, 07 Dec 2026 08:00:00 +0000',
          ['Avisos', 'Linea 13', 'Linea 05']),
         ('Aviso antiguo', 'https://dbus.eus/es/viejo/', 'Mon, 01 Jun 2026 08:00:00 +0000', ['Linea 28']))
EU = rss(('13 linearen desbideratzea', 'https://dbus.eus/desbideratzea-13/', 'Mon, 07 Dec 2026 07:51:12 +0000',
          ['Oharrak', 'Linea 13 eu', 'B6 eu']))


class LineasDbus(unittest.TestCase):
    def test_categorias(self):
        self.assertEqual(avisos.linea_dbus('Linea 05'), '5')
        self.assertEqual(avisos.linea_dbus('Línea 13 eu'), '13')
        self.assertEqual(avisos.linea_dbus('B6 eu'), 'B6')
        self.assertIsNone(avisos.linea_dbus('Avisos'))
        self.assertIsNone(avisos.linea_dbus('Oharrak'))
        self.assertIsNone(avisos.linea_dbus(None))


class RssDbus(unittest.TestCase):
    def test_une_idiomas_por_instante_y_descarta_lo_antiguo(self):
        lista = avisos.combinar_dbus({'es': avisos.leer_rss(ES), 'eu': avisos.leer_rss(EU)}, AHORA)
        self.assertEqual(len(lista), 1)
        a = lista[0]
        self.assertEqual(a['lineas'], ['13', '5', 'B6'])
        self.assertEqual(a['titulo'], {'es': 'Desvío de la línea 13', 'eu': '13 linearen desbideratzea'})
        self.assertEqual(a['url']['eu'], 'https://dbus.eus/desbideratzea-13/')
        self.assertEqual(a['fecha_utc'], '2026-12-07T08:00:00+00:00')
        self.assertEqual(a['operador'], 'dbus')

    def test_no_empareja_avisos_distintos(self):
        eu = rss(('Beste ohar bat', 'u', 'Mon, 07 Dec 2026 08:01:00 +0000', ['Linea 28 eu']))
        lista = avisos.combinar_dbus({'es': avisos.leer_rss(ES), 'eu': avisos.leer_rss(eu)}, AHORA)
        self.assertEqual(sorted(tuple(a['titulo']) for a in lista), [('es',), ('eu',)])

    def test_item_sin_fecha_o_titulo_se_ignora(self):
        cuerpo = rss(('', 'u', 'Mon, 07 Dec 2026 08:00:00 +0000', []), ('Sin fecha', 'u', 'mañana', []))
        self.assertEqual(avisos.leer_rss(cuerpo), [])

    def test_rss_roto_lanza(self):
        with self.assertRaises(Exception):
            avisos.leer_rss(b'<html>error')


class Renfe(unittest.TestCase):
    RED = {'renfe-cercanias:11511', 'renfe-cercanias:11600'}

    def test_textos_bilingues(self):
        self.assertEqual(avisos.textos_renfe('Igogailua ez dabil  //  Ascensor fuera de servicio'),
                         {'eu': 'Igogailua ez dabil', 'es': 'Ascensor fuera de servicio'})
        self.assertEqual(avisos.textos_renfe('Solo castellano'), {'es': 'Solo castellano'})

    def test_solo_gipuzkoa_y_vigentes(self):
        filas = [
            ('A1', 'Igogailua // Ascensor', None, [{'parada': '11511'}], None, AHORA - timedelta(days=2)),
            ('A2', 'Obras C1', None, [{'ruta': '61T0001C1'}, {'ruta': '61T0002C1', 'parada': '99999'}],
             [['2026-12-01T00:00:00Z', None]], AHORA - timedelta(hours=1)),
            ('A3', 'Madrid', None, [{'ruta': '10T0001C5', 'parada': '17000'}], None, AHORA),
            ('A4', 'Pasado', None, [{'ruta': '61T0001C1'}], [['2026-11-01T00:00:00Z', '2026-11-02T00:00:00Z']],
             AHORA),
        ]
        lista = avisos.avisos_renfe(filas, self.RED, AHORA)
        self.assertEqual([a['id'] for a in lista], ['renfe-A2', 'renfe-A1'])
        self.assertEqual(lista[0]['lineas'], ['C1'])
        self.assertEqual(lista[0]['paradas'], [])
        self.assertEqual(lista[1]['paradas'], ['renfe-cercanias:11511'])
        self.assertEqual(lista[1]['titulo']['eu'], 'Igogailua')


class RenfeVacios(unittest.TestCase):
    def test_aviso_sin_texto_no_se_enseña(self):
        # Producción (8/12/2026): Renfe publica AVISO_529731 con descripción «\r\n» en la estación 11405
        filas = [('V', '\r\n', {'cabecera': {}, 'descripcion': {'es': '\r\n'}}, [{'parada': '11511'}], [], AHORA)]
        self.assertEqual(avisos.avisos_renfe(filas, {'renfe-cercanias:11511'}, AHORA), [])

    def test_sin_descripcion_usa_la_cabecera(self):
        filas = [('C', None, {'cabecera': {'es': 'Obras en Irun'}, 'descripcion': {}}, [{'parada': '11511'}], [], AHORA)]
        self.assertEqual(avisos.avisos_renfe(filas, {'renfe-cercanias:11511'}, AHORA)[0]['titulo'], {'es': 'Obras en Irun'})


class Cache(unittest.TestCase):
    def setUp(self):
        self.t = AHORA.timestamp()
        self.pedidas = []
        self.caido = False

        def leer(url):
            self.pedidas.append(url)
            if self.caido:
                raise OSError('caído')
            return ES if '/es/' in url else EU
        self.dir = tempfile.TemporaryDirectory()
        self.av = avisos.Avisos(originales=self.dir.name, leer=leer, reloj=lambda: self.t)

    def tearDown(self):
        self.dir.cleanup()

    def test_consulta_a_dbus_como_mucho_cada_ttl(self):
        self.assertEqual(len(self.av.obtener()['avisos']), 1)
        self.t += avisos.TTL_S - 1
        self.av.obtener()
        self.assertEqual(len(self.pedidas), 2)
        self.t += 2
        self.av.obtener()
        self.assertEqual(len(self.pedidas), 4)

    def test_guarda_el_original_solo_cuando_cambia(self):
        self.av.obtener()
        self.t += avisos.TTL_S + 1
        self.av.obtener()
        guardados = sorted(p.name for p in (Path(self.dir.name) / 'dbus').iterdir())
        self.assertEqual(len(guardados), 2)
        self.assertEqual((Path(self.dir.name) / 'dbus' / guardados[0]).read_bytes()[:5], b'<?xml')

    def test_si_dbus_cae_sirve_la_ultima_copia_y_espera_para_reintentar(self):
        self.av.obtener()
        self.caido = True
        self.t += avisos.TTL_S + 1
        self.assertEqual(len(self.av.obtener()['avisos']), 1)
        n = len(self.pedidas)
        self.t += 10
        self.av.obtener()
        self.assertEqual(len(self.pedidas), n, 'no se reintenta antes de REINTENTO_S')
        self.t += avisos.MAX_VIEJO_S
        self.assertEqual(self.av.obtener()['avisos'], [], 'una copia demasiado vieja no se enseña')

    def test_renfe_se_suma(self):
        self.caido = True
        self.av.poner_renfe([{'id': 'renfe-A1', 'operador': 'renfe-cercanias'}])
        self.assertEqual([a['id'] for a in self.av.obtener()['avisos']], ['renfe-A1'])


class Api(unittest.TestCase):
    def test_endpoint_nombra_el_operador(self):
        servicio = Mock()
        servicio.avisos.obtener.return_value = {'instante_utc': 'x', 'avisos': [
            {'id': 'dbus-1', 'operador': 'dbus', 'lineas': ['13']}]}
        r = TestClient(crear_app(servicio)).get('/api/v1/avisos')
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()['avisos'][0]['operador_nombre'], 'Dbus')
        self.assertEqual(r.json()['avisos'][0]['lineas'], ['13'])


if __name__ == '__main__':
    unittest.main()
