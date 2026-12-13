"""Trenes estimados sobre un trazado GTFS con salto atrás (#220), de punta a punta: GTFS → red → posición.

Los trazados de Euskotren llevaban tramos de vía vieja que acaban en un salto de 1,8–2,4 km hacia atrás. Entre dos
estaciones seguidas entraba el desvío entero y el tren estimado se dibujaba cientos de metros fuera de la vía.
"""

import math
import tempfile
import unittest
import zipfile
from datetime import date
from pathlib import Path

from plataforma.planificador import vehiculos as vh
from plataforma.red_multimodal import gtfs, red as red_mod

LAT = 43.31
MIERCOLES = date(2026, 12, 2)
ESTACIONES = [('S0', -1.99), ('S1', -1.985), ('S2', -1.975), ('S3', -1.97)]
HORAS = ['08:00:00', '08:02:00', '08:06:00', '08:08:00']


def metros(a, b):
    return math.hypot((a[1] - b[1]) * 111320 * math.cos(math.radians(LAT)), (a[0] - b[0]) * 110574)


def trazado():
    """Hacia el este; en -1.98 se va 1,1 km al norte por la vía vieja, salta atrás y sigue al este."""
    via1 = [(LAT, round(-1.99 + k * 0.0005, 6)) for k in range(21)]
    vieja = [(round(LAT + k * 0.0005, 6), -1.98) for k in range(1, 21)]
    via2 = [(LAT, round(-1.98 + k * 0.0005, 6)) for k in range(21)]
    return via1 + vieja + via2


def gtfs_euskotren(ruta, puntos):
    with zipfile.ZipFile(ruta, 'w') as z:
        z.writestr('stops.txt', 'stop_id,stop_name,stop_lat,stop_lon\n'
                   + ''.join(f'{s},Estación {s},{LAT},{lon}\n' for s, lon in ESTACIONES))
        z.writestr('routes.txt', 'route_id,route_short_name,route_long_name,route_type\nE1,E1,Topo,2\n')
        z.writestr('calendar.txt', 'service_id,monday,tuesday,wednesday,thursday,friday,saturday,sunday,start_date,'
                   'end_date\nS,1,1,1,1,1,1,1,20261101,20261231\n')
        z.writestr('trips.txt', 'route_id,service_id,trip_id,trip_headsign,shape_id\nE1,S,v1,Este,F1\n')
        z.writestr('stop_times.txt', 'trip_id,arrival_time,departure_time,stop_id,stop_sequence\n'
                   + ''.join(f'v1,{h},{h},{s},{k + 1}\n' for k, ((s, _), h) in enumerate(zip(ESTACIONES, HORAS))))
        z.writestr('shapes.txt', 'shape_id,shape_pt_lat,shape_pt_lon,shape_pt_sequence\n'
                   + ''.join(f'F1,{la},{lo},{k}\n' for k, (la, lo) in enumerate(puntos)))


class TestTrazadoConSalto(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        ruta = Path(tmp.name) / 'euskotren' / 'red' / 'gtfs' / 'euskotren' / '20261201-a.zip'
        ruta.parent.mkdir(parents=True)
        gtfs_euskotren(ruta, trazado())
        self.red = red_mod.construir(gtfs.ultimo_por_carpeta(tmp.name), MIERCOLES, avisar=lambda t: None)
        self.pat = next(p for p in self.red['patrones'] if p['operador'] == 'euskotren')

    def test_entre_estaciones_seguidas_el_recorrido_es_razonable(self):
        geo = vh.geometria(self.red, self.pat, {})
        for i in range(len(ESTACIONES) - 1):
            recta = metros((LAT, ESTACIONES[i][1]), (LAT, ESTACIONES[i + 1][1]))
            recorrido = geo.estaciones[i + 1] - geo.estaciones[i]
            self.assertLessEqual(recorrido, 1.5 * recta, f'{ESTACIONES[i][0]}→{ESTACIONES[i + 1][0]}')

    def test_tren_estimado_no_entra_en_el_desvio(self):
        # Entre S1 (08:02) y S2 (08:06) el tren va siempre por la vía (lat 43,31), nunca por la vía vieja del norte
        for minuto in range(0, 5):
            t = gtfs.segundos('08:02:00') + minuto * 60 - 1
            pos = vh.estimados(self.red, t, {})
            self.assertEqual(len(pos), 1)
            self.assertLess(metros((pos[0]['lat'], pos[0]['lon']), (LAT, pos[0]['lon'])), 30, f'08:0{2 + minuto}')

    def test_trazado_guardado_sin_la_via_vieja(self):
        puntos = self.red['trazados'][self.pat['trazado']]
        self.assertFalse([p for p in puntos if abs(p[0] - LAT) > 1e-6], 'la red guarda el tramo de vía vieja')


if __name__ == '__main__':
    unittest.main()
