"""Red multimodal con dos GTFS sintéticos: un bus y un tren (este último con el formato «a lo Renfe»)."""

import tempfile
import unittest
import zipfile
from datetime import date
from pathlib import Path

from plataforma.red_multimodal import gtfs, red

MIERCOLES = date(2026, 12, 2)


def escribir_zip(ruta, ficheros):
    with zipfile.ZipFile(ruta, 'w') as z:
        for nombre, texto in ficheros.items():
            z.writestr(nombre, texto)


def gtfs_bus(ruta):
    escribir_zip(ruta, {
        'stops.txt': 'stop_id,stop_name,stop_lat,stop_lon\n'
                     'A,Plaza,43.3200,-1.9800\nB,Estación bus,43.3170,-1.9770\nC,Lejos,43.3000,-1.9500\n'
                     'X,Fuera de la zona,40.4,-3.7\n',
        'routes.txt': 'route_id,route_short_name,route_long_name,route_type\n5,5,Centro,3\n',
        'calendar.txt': 'service_id,monday,tuesday,wednesday,thursday,friday,saturday,sunday,start_date,end_date\n'
                        'LAB,1,1,1,1,1,0,0,20261101,20261231\nFES,0,0,0,0,0,0,1,20261101,20261231\n',
        'calendar_dates.txt': 'service_id,date,exception_type\nLAB,20261208,2\n',
        'trips.txt': 'route_id,service_id,trip_id,trip_headsign\n'
                     '5,LAB,t1,Lejos\n5,LAB,t2,Lejos\n5,LAB,t3,Lejos\n5,FES,domingo,Lejos\n5,LAB,noche,Lejos\n',
        'stop_times.txt': 'trip_id,arrival_time,departure_time,stop_id,stop_sequence\n'
                          't1,08:00:00,08:00:00,A,1\nt1,08:05:00,08:05:00,B,2\nt1,08:20:00,08:20:00,C,3\n'
                          't2,08:10:00,08:10:00,A,1\nt2,08:15:00,08:15:00,B,2\nt2,08:30:00,08:30:00,C,3\n'
                          # t3 sale después que t2 pero llega antes a C: adelantamiento
                          't3,08:12:00,08:12:00,A,1\nt3,08:14:00,08:14:00,B,2\nt3,08:25:00,08:25:00,C,3\n'
                          'domingo,09:00:00,09:00:00,A,1\ndomingo,09:05:00,09:05:00,B,2\n'
                          'noche,23:50:00,23:50:00,A,1\nnoche,24:10:00,24:10:00,B,2\n',
    })


def gtfs_tren(ruta):
    # Como Renfe: espacios de relleno en cabeceras y valores, horas sin cero inicial, estación padre
    escribir_zip(ruta, {
        'stops.txt': 'stop_id,stop_name,stop_lat,stop_lon,location_type,parent_station   \n'
                     'EST,Estación,43.3172,-1.9768,1,   \nE1,Estación andén 1,43.3171,-1.9769,0,EST   \n'
                     'E2,Otra estación,43.2500,-1.9000,0,   \n',
        'routes.txt': 'route_id,route_short_name,route_long_name,route_type  \nC1  ,C1  ,Cercanías  ,2  \n',
        'calendar.txt': 'service_id,monday,tuesday,wednesday,thursday,friday,saturday,sunday,start_date,end_date    \n'
                        'S1,1,1,1,1,1,1,1,20261101,20261231   \n',
        'trips.txt': 'route_id,service_id,trip_id,trip_headsign  \nC1  ,S1,r1,Otra  \n',
        'stop_times.txt': 'trip_id,arrival_time,departure_time,stop_id,stop_sequence    \n'
                          'r1,8:30:00,8:31:00,E1,001    \nr1,8:50:00,8:50:00,E2,002    \n',
    })


class TestGtfs(unittest.TestCase):
    def test_horas_y_calendario(self):
        self.assertEqual(gtfs.segundos('8:30:00'), 30600)
        self.assertEqual(gtfs.segundos('25:10:00'), 90600)
        with tempfile.TemporaryDirectory() as d:
            ruta = Path(d) / 'bus.zip'
            gtfs_bus(ruta)
            with zipfile.ZipFile(ruta) as z:
                self.assertEqual(gtfs.servicios_activos(z, MIERCOLES), {'LAB'})
                self.assertEqual(gtfs.servicios_activos(z, date(2026, 12, 8)), set())     # festivo
                self.assertEqual(gtfs.servicios_activos(z, date(2026, 12, 5)), set())     # sábado
                self.assertEqual(gtfs.servicios_activos(z, date(2026, 12, 6)), {'FES'})   # domingo


class TestRed(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        raiz = Path(self.tmp.name)
        for servicio, carpeta, crear in (('bus', 'bus', gtfs_bus), ('tren', 'tren', gtfs_tren)):
            ruta = raiz / servicio / 'red' / 'gtfs' / carpeta / '20261127-abc.zip'
            ruta.parent.mkdir(parents=True)
            crear(ruta)
        self.feeds = gtfs.ultimo_por_carpeta(raiz)
        self.red = red.construir(self.feeds, MIERCOLES, avisar=lambda t: None)

    def tearDown(self):
        self.tmp.cleanup()

    def test_paradas_y_zona(self):
        self.assertEqual(set(self.feeds), {'bus', 'tren'})
        p = self.red['paradas']
        self.assertIn('bus:A', p)
        self.assertNotIn('bus:X', p)                 # fuera de Gipuzkoa
        self.assertNotIn('tren:EST', p)              # estación (location_type 1): no se sube ahí
        self.assertEqual(p['tren:E1']['modos'], ['tren'])

    def test_patrones_sin_adelantamientos(self):
        bus = [pt for pt in self.red['patrones'] if pt['operador'] == 'bus' and len(pt['paradas']) == 3]
        self.assertEqual(len(bus), 2)                # t3 adelanta a t2: va en otro patrón
        for pt in bus:
            for a, b in zip(pt['viajes'], pt['viajes'][1:]):
                self.assertTrue(all(x <= y for x, y in zip(a['llegadas'], b['llegadas'])))

    def test_nocturno_del_dia_anterior_y_domingo(self):
        ids = {v['id'] for pt in self.red['patrones'] for v in pt['viajes']}
        self.assertIn('noche', ids)
        self.assertIn('noche@ayer', ids)             # el del martes que pasa de las 24:00
        self.assertNotIn('domingo', ids)
        noche = next(v for pt in self.red['patrones'] for v in pt['viajes'] if v['id'] == 'noche@ayer')
        self.assertEqual(noche['llegadas'], [23 * 3600 + 50 * 60 - 86400, 10 * 60])

    def test_tren_con_formato_renfe(self):
        tren = next(pt for pt in self.red['patrones'] if pt['operador'] == 'tren')
        self.assertEqual(tren['linea'], 'C1')
        self.assertEqual(tren['viajes'][0]['salidas'], [8 * 3600 + 31 * 60, 8 * 3600 + 50 * 60])

    def test_transbordos_a_pie(self):
        t = {b: (s, m) for b, s, m in self.red['transbordos']['bus:B']}
        self.assertIn('tren:E1', t)                  # ~30 m: transbordo bus ↔ tren
        segundos, metros = t['tren:E1']
        self.assertLess(metros, 50)
        self.assertAlmostEqual(segundos, red.tiempo_a_pie(metros), delta=1)
        self.assertNotIn('bus:C', t)                 # a más de 400 m

    def test_guardar_cargar_e_informe(self):
        ruta = Path(self.tmp.name) / 'red.json.gz'
        red.guardar(self.red, ruta)
        self.assertEqual(red.cargar(ruta)['fecha'], '2026-12-02')
        self.assertEqual(red.componentes(self.red)[0], len(self.red['paradas']))   # todo conectado
        texto = red.informe(self.red)
        self.assertIn('Red multimodal del 2026-12-02', texto)
        self.assertIn('(víspera)', texto)


if __name__ == '__main__':
    unittest.main()
