"""Ficha de una parada sin salidas próximas o sin servicio en el día (#520).

El aviso de Garaiz «Aún no hay horarios publicados a partir del 1 de enero» se empareja por operador y línea. La ficha
solo conocía las líneas con salidas en las próximas 2 h, y una parada de un operador sin ningún viaje ese día
desaparecía de la red: desde el 1/1 los siete urbanos sin horarios se quedaban sin ficha donde poner el aviso.
"""

import tempfile
import unittest
import zipfile
from datetime import date, datetime
from pathlib import Path

from fastapi.testclient import TestClient

from plataforma.planificador import paradas_mapa
from plataforma.planificador.api import crear_app
from plataforma.planificador.servicio import Servicio
from plataforma.red_multimodal import gtfs, red as red_mod
from plataforma.tiempo_real import previsto

MIERCOLES = date(2026, 12, 2)
UNO_DE_ENERO = date(2027, 1, 1)
CALENDARIO = 'service_id,monday,tuesday,wednesday,thursday,friday,saturday,sunday,start_date,end_date\n'


def escribir_zip(ruta, ficheros):
    ruta.parent.mkdir(parents=True)
    with zipfile.ZipFile(ruta, 'w') as z:
        for nombre, texto in ficheros.items():
            z.writestr(nombre, texto)


def urbano_que_caduca(ruta):
    """Urbano cuyo GTFS acaba el 31/12/2026: la línea 1 los laborables y la 10 solo los domingos."""
    escribir_zip(ruta, {
        'stops.txt': 'stop_id,stop_name,stop_lat,stop_lon\n'
                     'A,Kale Nagusia,43.2840,-2.1700\nB,Geltokia,43.2850,-2.1690\nC,Hondartza,43.2860,-2.1680\n',
        'routes.txt': 'route_id,route_short_name,route_long_name,route_type\nR1,1,Centro,3\nR10,10,Playa,3\n',
        'calendar.txt': CALENDARIO + 'LAB,1,1,1,1,1,0,0,20261101,20261231\nDOM,0,0,0,0,0,0,1,20261101,20261231\n',
        'trips.txt': 'route_id,service_id,trip_id,trip_headsign\nR1,LAB,l1,Hondartza\nR10,DOM,d1,Hondartza\n',
        'stop_times.txt': 'trip_id,arrival_time,departure_time,stop_id,stop_sequence\n'
                          'l1,08:00:00,08:00:00,A,1\nl1,08:05:00,08:05:00,B,2\nl1,08:10:00,08:10:00,C,3\n'
                          'd1,09:00:00,09:00:00,A,1\nd1,09:10:00,09:10:00,C,2\n',
    })


def bus_que_sigue(ruta):
    """Otro operador con servicio todos los días de 2026 y 2027: la red del 1/1 no está vacía."""
    escribir_zip(ruta, {
        'stops.txt': 'stop_id,stop_name,stop_lat,stop_lon\nX,Plaza,43.3200,-1.9800\nY,Estación,43.3170,-1.9770\n',
        'routes.txt': 'route_id,route_short_name,route_long_name,route_type\n5,5,Centro,3\n',
        'calendar.txt': CALENDARIO + 'TODO,1,1,1,1,1,1,1,20261101,20271231\n',
        'trips.txt': 'route_id,service_id,trip_id,trip_headsign\n5,TODO,t1,Estación\n',
        'stop_times.txt': 'trip_id,arrival_time,departure_time,stop_id,stop_sequence\n'
                          't1,08:00:00,08:00:00,X,1\nt1,08:05:00,08:05:00,Y,2\n',
    })


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        raiz = Path(self.tmp.name)
        urbano_que_caduca(raiz / 'urbano' / 'red' / 'gtfs' / 'zarauzko-hiribusa' / '20261127-abc.zip')
        bus_que_sigue(raiz / 'bus' / 'red' / 'gtfs' / 'dbus' / '20261127-abc.zip')
        self.feeds = gtfs.ultimo_por_carpeta(raiz)

    def red(self, dia):
        return red_mod.construir(self.feeds, dia, avisar=lambda t: None)

    def cliente(self, red, hora):
        """API sobre ``red`` puesta como la de hoy, con el reloj de las salidas fijo a ``hora``."""
        s = Servicio(carpeta_gtfs=Path(self.tmp.name) / 'g', carpeta_red=Path(self.tmp.name) / 'r', tiempo_real=False)
        hoy = date.today()
        s.redes[hoy] = red
        fijo = datetime(hoy.year, hoy.month, hoy.day, hora, 0, tzinfo=previsto.LOCAL)
        salidas = s.salidas_parada
        s.salidas_parada = lambda pid: salidas(pid, ahora=fijo)
        c = TestClient(crear_app(s), raise_server_exceptions=False)
        self.addCleanup(c.close)
        return c


class TestParadaSinSalidasProximas(Base):
    def test_da_todas_sus_lineas_aunque_no_salga_ninguna(self):
        c = self.cliente(self.red(MIERCOLES), hora=20)          # el último sale a las 08:10
        d = c.get('/api/v1/parada', params={'id': 'zarauzko-hiribusa:A'}).json()
        self.assertEqual(d['lineas'], [])
        self.assertIn('lineas_parada', d)
        self.assertEqual(d['lineas_parada'], [
            {'operador_id': 'zarauzko-hiribusa', 'grupo': 'urbano', 'linea': '1'},
            {'operador_id': 'zarauzko-hiribusa', 'grupo': 'urbano', 'linea': '10'}],
            'la 10 solo circula los domingos y también es de la parada; orden natural')
        self.assertEqual(c.get('/api/v1/parada', params={'id': 'zarauzko-hiribusa:NO'}).status_code, 404)

    def test_con_salidas_tambien_vienen_todas(self):
        c = self.cliente(self.red(MIERCOLES), hora=7)
        d = c.get('/api/v1/parada', params={'id': 'zarauzko-hiribusa:A'}).json()
        self.assertEqual([g['linea'] for g in d['lineas']], ['1'])
        self.assertIn('lineas_parada', d)
        self.assertEqual([x['linea'] for x in d['lineas_parada']], ['1', '10'])


class TestOperadorSinServicioElDia(Base):
    """El 1/1/2027 el urbano no tiene ningún viaje (su GTFS acaba el 31/12)."""

    def test_sus_paradas_siguen_en_la_lista_del_mapa(self):
        red = self.red(UNO_DE_ENERO)
        ids = {fila[0] for fila in paradas_mapa.lista(red)}
        self.assertTrue({'zarauzko-hiribusa:A', 'zarauzko-hiribusa:B', 'zarauzko-hiribusa:C'} <= ids)
        self.assertIn('dbus:X', ids)
        fila = next(f for f in paradas_mapa.lista(red) if f[0] == 'zarauzko-hiribusa:A')
        self.assertEqual((fila[5], fila[6]), ('urbano', 'bus'))
        # sin viajes no son nodos de RAPTOR ni lugares del buscador: solo ficha y mapa
        self.assertNotIn('zarauzko-hiribusa:A', red['paradas'])
        self.assertFalse(any('zarauzko-hiribusa:A' in l['paradas'] for l in red['lugares'].values()))

    def test_ficha_sin_salidas_y_con_sus_lineas(self):
        c = self.cliente(self.red(UNO_DE_ENERO), hora=8)
        r = c.get('/api/v1/parada', params={'id': 'zarauzko-hiribusa:B'})
        self.assertEqual(r.status_code, 200)
        d = r.json()
        self.assertEqual(d['lineas'], [])
        self.assertEqual(d['lineas_parada'], [{'operador_id': 'zarauzko-hiribusa', 'grupo': 'urbano', 'linea': '1'}])
        self.assertEqual(d['nombre'], 'Geltokia')
        ids = {f[0] for f in c.get('/api/v1/paradas').json()['paradas']}
        self.assertIn('zarauzko-hiribusa:B', ids)

    def test_la_red_guardada_las_conserva(self):
        ruta = Path(self.tmp.name) / 'red.json.gz'
        red_mod.guardar(self.red(UNO_DE_ENERO), ruta)
        red = red_mod.cargar(ruta)
        self.assertIsNotNone(paradas_mapa.parada(red, 'zarauzko-hiribusa:C'))
        self.assertEqual([x['linea'] for x in paradas_mapa.lineas_parada(red, 'zarauzko-hiribusa:C')], ['1', '10'])


if __name__ == '__main__':
    unittest.main()
