"""Paradas de un trazado compartido por variantes (caso real: línea 8, faltaban Zarategi 8 y Gaztelu).

GTFS mínimo en una carpeta temporal: el trazado S1 lo usan un viaje CORTO (P0, P3), que va primero en el fichero,
y dos viajes LARGOS (P0, P1, P2, P3). Antes el trazado se quedaba con las paradas del primer viaje del fichero.
Además, la variante RAMAL (otro trazado, menos viajes) para en P9: también debe dibujarse.
"""

import tempfile
import unittest
import zipfile
from pathlib import Path

from plataforma.red_de_transporte.gtfs_estatico import GtfsEstatico, construir_resumen

PARADAS = {'P0': -1.990, 'P1': -1.985, 'P2': -1.980, 'P3': -1.975, 'P9': -1.970}


def gtfs_zip():
    ficheros = {
        'routes.txt': 'route_id,route_short_name,route_long_name\nR8,8,Linea 8\n',
        'trips.txt': 'route_id,service_id,trip_id,trip_headsign,direction_id,shape_id\n'
                     'R8,S,CORTO,Este,0,S1\nR8,S,LARGO1,Este,0,S1\nR8,S,LARGO2,Este,0,S1\nR8,S,LARGO3,Este,0,S1\n'
                     'R8,S,RAMAL,Ramal,0,S2\n',
        'stops.txt': 'stop_id,stop_name,stop_lat,stop_lon\n' + ''.join(
            f'{s},Parada {s},43.31,{lon}\n' for s, lon in PARADAS.items()),
        'shapes.txt': 'shape_id,shape_pt_lat,shape_pt_lon,shape_pt_sequence\n' + ''.join(
            f'{sh},43.31,{-1.990 + k * 0.0025},{k}\n' for sh in ('S1', 'S2') for k in range(9)),
        'stop_times.txt': 'trip_id,arrival_time,departure_time,stop_id,stop_sequence\n'
                          'CORTO,09:00:00,09:00:00,P0,1\nCORTO,09:05:00,09:05:00,P3,2\n' + ''.join(
            f'{t},0{h}:0{k}:00,0{h}:0{k}:00,{s},{k + 1}\n'
            for h, t in ((6, 'LARGO1'), (7, 'LARGO2'), (8, 'LARGO3'))
            for k, s in enumerate(['P0', 'P1', 'P2', 'P3'])) + ''.join(
            f'RAMAL,10:0{k}:00,10:0{k}:00,{s},{k + 1}\n' for k, s in enumerate(['P0', 'P9'])),
    }
    ruta = Path(tempfile.mkdtemp()) / 'gtfs.zip'
    with zipfile.ZipFile(ruta, 'w') as z:
        for nombre, texto in ficheros.items():
            z.writestr(nombre, texto)
    return ruta


class TestParadasDeVariantes(unittest.TestCase):
    def setUp(self):
        self.r = construir_resumen(gtfs_zip(), ())

    def test_el_trazado_usa_la_variante_mas_comun(self):
        self.assertEqual(self.r['trazados']['S1']['paradas'], ['P0', 'P1', 'P2', 'P3'])
        self.assertEqual(self.r['trazados']['S1']['paradas_todas'], ['P0', 'P1', 'P2', 'P3'])

    def test_el_mapa_dibuja_las_paradas_de_todas_las_variantes(self):
        gj = GtfsEstatico(self.r).geojson_lineas(['8'])
        dibujadas = {f['properties']['stop_id'] for f in gj['features'] if f['properties']['tipo'] == 'parada'}
        self.assertEqual(dibujadas, set(PARADAS))                         # incluidas P1, P2 (largo) y P9 (ramal)

    def test_cada_viaje_conserva_su_horario(self):
        self.assertEqual([s for s, _ in self.r['tiempos']['CORTO']], ['P0', 'P3'])
        self.assertEqual(len(self.r['tiempos']['LARGO1']), 4)


if __name__ == '__main__':
    unittest.main()
