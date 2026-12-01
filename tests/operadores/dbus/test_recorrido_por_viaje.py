"""Paradas por viaje: variantes que comparten trazado (caso real: línea 8 desde Boulevard, 1/12/2026).

El trazado S1 va recto ~2 km con cuatro paradas posibles. El GTFS toma la lista de paradas del trazado de UN viaje
(la variante corta, P0 y P3); el viaje LARGO para en las cuatro. Antes su horario no «encajaba» y se quedaba sin
previsión; ahora cada viaje tiene sus propias paradas sobre el mismo trazado.
"""

import unittest
from datetime import timedelta

from operadores.dbus.backend.historico import pasos_por_parada as hist
from operadores.dbus.backend.prediccion import evaluacion as ev
from operadores.dbus.backend.prediccion.tiempos_de_tramo import Predictor
from plataforma.red_de_transporte.gtfs_estatico import GtfsEstatico
from tests.operadores.dbus.test_prediccion import PARADAS, PUNTOS, LAT, LON0

FECHA = '20261123'
NUEVE = 9 * 3600


def gtfs(lejos=False):
    paradas = {sid: [p['nombre'], p['lat'], p['lon']] for sid, p in PARADAS.items()}
    paradas['LEJOS'] = ['Fuera del trazado', LAT + 0.01, LON0]        # ~1,1 km al norte
    largo = ['P0', 'P1', 'P2', 'P3'] + (['LEJOS'] if lejos else [])
    return GtfsEstatico({
        'rutas': {'99': {'corto': '99', 'largo': ''}},
        'viajes': {'CORTO': ['99', 'Este', '0', 'S1', 'X'], 'LARGO': ['99', 'Este', '0', 'S1', 'X']},
        'paradas': paradas,
        'trazados': {'S1': {'puntos': PUNTOS, 'cabecera': 'Este', 'paradas': ['P0', 'P3'], 'tiempos': [0, 300]}},
        'tiempos': {'CORTO': [['P0', NUEVE], ['P3', NUEVE + 300]],
                    'LARGO': [[s, NUEVE + 100 * k] for k, s in enumerate(largo)]},
    })


class TestRecorridoDeViaje(unittest.TestCase):
    def test_cada_viaje_con_sus_paradas(self):
        g = gtfs()
        self.assertEqual([s for s, _ in g.recorrido_de_viaje('CORTO').paradas], ['P0', 'P3'])
        largo = g.recorrido_de_viaje('LARGO')
        self.assertEqual([s for s, _ in largo.paradas], ['P0', 'P1', 'P2', 'P3'])
        self.assertAlmostEqual(largo.paradas[1][1], 500, delta=15)          # proyectada sobre el mismo trazado
        self.assertIs(g.recorrido_de_viaje('CORTO'), g.recorrido('S1'))    # sin variante: el mismo objeto
        self.assertIs(g.recorrido_de_viaje('LARGO'), largo)                # en caché

    def test_regresion_el_horario_del_viaje_largo_encaja(self):
        # Antes: horario_del_viaje(LARGO, recorrido del trazado) era None → sin previsión ni viaje heredado
        g = gtfs()
        self.assertIsNone(ev.horario_del_viaje(g, 'LARGO', FECHA, g.recorrido('S1')))
        horario = ev.horario_del_viaje(g, 'LARGO', FECHA, g.recorrido_de_viaje('LARGO'))
        self.assertEqual(len(horario), 4)

    def test_no_inventa_paradas_lejos_del_trazado(self):
        g = gtfs(lejos=True)
        self.assertIs(g.recorrido_de_viaje('LARGO'), g.recorrido('S1'))
        self.assertIsNone(g.recorrido_de_viaje('NO-EXISTE'))


class TestModeloPorParadas(unittest.TestCase):
    def test_tramos_por_par_de_paradas_comunes_a_las_variantes(self):
        g = gtfs()
        rec = g.recorrido_de_viaje('LARGO')
        t0 = ev.horario_del_viaje(g, 'LARGO', FECHA, rec)[0]
        puntos = []
        for k in range(0, 420, 30):                       # 5 m/s, como el horario
            lat, lon = rec.punto_en(min(rec.largo, k * 5.0))
            puntos.append((t0 + timedelta(seconds=k), lat, lon, None))
        viajes = {f'LARGO|{FECHA}': {'trip': 'LARGO', 'fecha': FECHA, 'puntos': puntos}}
        modelo = hist.modelo_desde_pasos(g, viajes, hist.calcular_pasos(g, viajes))
        self.assertEqual(modelo['version'], hist.VERSION_MODELO)
        self.assertEqual(sorted(modelo['tramos']['S1']), ['P0>P1', 'P1>P2', 'P2>P3'])
        # El predictor lo usa con las paradas del viaje; un modelo de la versión anterior se descarta
        self.assertTrue(Predictor(g, modelo).tramos)
        self.assertEqual(Predictor(g, dict(modelo, version=1)).tramos, {})


if __name__ == '__main__':
    unittest.main()
