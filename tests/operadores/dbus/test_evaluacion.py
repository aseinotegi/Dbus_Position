"""Evaluación de previsiones con un recorrido sintético: 4 paradas cada ~500 m, 100 s por tramo en el horario."""

import unittest
from datetime import datetime, timedelta, timezone

from operadores.dbus.backend.historico import pasos_por_parada as hist
from operadores.dbus.backend.historico.postgres import Retrasos, fecha_servicio
from operadores.dbus.backend.prediccion import evaluacion as ev
from tests.operadores.dbus.test_prediccion import GtfsFalso

FECHA = '20261123'                                    # lunes
SALIDA = datetime(2026, 11, 23, 9, 0, tzinfo=ev.LOCAL or timezone.utc).astimezone(timezone.utc)


class Gtfs(GtfsFalso):
    """El GTFS falso con el resumen que usa la evaluación: el viaje T sale a las 09:00 (32400 s)."""

    def __init__(self):
        super().__init__(tiempos=[0, 100, 200, 300])
        self.resumen = {'rutas': {'99': {'corto': '99'}},
                        'tiempos': {'T': [[f'P{k}', 32400 + 100 * k] for k in range(4)]}}


def puntos_viaje(rec, retraso_s, cada_s=60, velocidad=5.0, espera_cabecera_s=0):
    """GPS de un bus que sale ``retraso_s`` tarde y va a ``velocidad`` m/s, con recepción 100 s después."""
    puntos = []
    inicio = SALIDA + timedelta(seconds=retraso_s)
    t = inicio - timedelta(seconds=espera_cabecera_s)
    while True:
        metros = max(0.0, (t - inicio).total_seconds()) * velocidad
        if metros > rec.largo:
            break
        lat, lon = rec.punto_en(metros)
        puntos.append((t, lat, lon, None, t + timedelta(seconds=100)))
        t += timedelta(seconds=cada_s)
    return puntos


class TestPiezas(unittest.TestCase):
    def setUp(self):
        self.g = Gtfs()
        self.rec = self.g._rec

    def test_horario_e_interpolacion(self):
        horario = ev.horario_del_viaje(self.g, 'T', FECHA, self.rec)
        self.assertEqual(horario[0], SALIDA)
        self.assertEqual((horario[3] - horario[0]).total_seconds(), 300)
        medio = (self.rec.paradas[1][1] + self.rec.paradas[2][1]) / 2
        self.assertAlmostEqual((ev.hora_programada_en(horario, self.rec, medio) - SALIDA).total_seconds(), 150, delta=1)
        self.assertIsNone(ev.horario_del_viaje(self.g, 'otro', FECHA, self.rec))

    def test_llegadas_por_tramos(self):
        from operadores.dbus.backend.prediccion.tiempos_de_tramo import Predictor
        llegadas = ev.llegadas_tramos(Predictor(self.g), 'S1', self.rec, self.rec.paradas[0][1], SALIDA)
        self.assertEqual(sorted(llegadas), [1, 2, 3])
        self.assertAlmostEqual((llegadas[3] - SALIDA).total_seconds(), 300, delta=2)

    def test_retraso_vigente(self):
        r = Retrasos([('T', FECHA, SALIDA, 60), ('T', FECHA, SALIDA + timedelta(minutes=3), 120)])
        clave = f'T|{FECHA}'
        self.assertIsNone(r.vigente(clave, SALIDA - timedelta(seconds=1)))
        self.assertEqual(r.vigente(clave, SALIDA + timedelta(minutes=1)), 60)
        self.assertEqual(r.vigente(clave, SALIDA + timedelta(minutes=4)), 120)
        self.assertIsNone(r.vigente(clave, SALIDA + timedelta(hours=1)))       # demasiado viejo
        self.assertIsNone(r.vigente(f'T|20261124', SALIDA + timedelta(minutes=1)))  # otro día
        self.assertEqual(fecha_servicio('20261123 09:00:00'), FECHA)


class TestEvaluar(unittest.TestCase):
    def evaluar(self, puntos, retraso_dbus):
        g = Gtfs()
        viajes = {f'T|{FECHA}': {'trip': 'T', 'fecha': FECHA, 'linea': '99', 'puntos': puntos}}
        pasos = hist.calcular_pasos(g, viajes)
        retrasos = Retrasos([('T', FECHA, puntos[0][0] - timedelta(minutes=5), retraso_dbus)])
        return ev.evaluar(g, viajes, pasos, retrasos, {FECHA: None})

    def test_retraso_medido_por_gps_acierta(self):
        # El bus sale 3 min tarde y va al ritmo del horario (5 m/s ≈ 100 s por tramo de ~500 m).
        g = Gtfs()
        res = self.evaluar(puntos_viaje(g._rec, 180), retraso_dbus=0)
        self.assertGreater(res.contadores['comparadas'], 0)
        # El bus va al ritmo del horario: los dos métodos que parten de su posición real aciertan, el horario no
        self.assertLess(res.metricas('total', '', 'retraso_actual')['mae_s'], 30)
        self.assertLess(res.metricas('total', '', 'tramos')['mae_s'], 30)
        self.assertGreater(res.metricas('total', '', 'horario')['mae_s'], 150)

    def test_metodos_comparados(self):
        g = Gtfs()
        viajes = {f'T|{FECHA}': {'trip': 'T', 'fecha': FECHA, 'linea': '99', 'puntos': puntos_viaje(g._rec, 180)}}
        pasos = hist.calcular_pasos(g, viajes)
        retrasos = Retrasos([('T', FECHA, SALIDA - timedelta(minutes=5), 0)])
        modelo = hist.modelo_desde_pasos(g, viajes, pasos)
        res = ev.evaluar(g, viajes, pasos, retrasos, {FECHA: modelo})
        self.assertGreater(res.contadores['comparadas'], 0)
        gps = res.metricas('total', '', 'retraso_actual')
        horario = res.metricas('total', '', 'horario')
        dbus = res.metricas('total', '', 'dbus')
        self.assertLess(gps['mae_s'], 30)                 # medir el retraso con el GPS acierta
        self.assertAlmostEqual(horario['sesgo_mediano_s'], -180, delta=30)   # el horario va 3 min corto
        self.assertEqual(dbus['mae_s'], horario['mae_s'])  # Dbus publicó 0: igual que el horario
        self.assertIn('Resultado global', ev.construir_informe(res, {
            'desde': '', 'hasta': '', 'fechas': [FECHA], 'lineas': 'todas', 'viajes_con_pasos': 1}))

    def test_error_por_parada_de_cada_linea(self):
        # Panel de métricas: cada parada de la línea, solo con previsiones hechas a ≤ 10 min
        g = Gtfs()
        res = self.evaluar(puntos_viaje(g._rec, 180), retraso_dbus=0)
        self.assertEqual(res.valores('parada'), ['99|P1', '99|P2'])     # la parada final no se evalúa
        cercanas = sum(1 for (d, _v, m), e in res.grupos.items() for _ in e if d == 'parada' and m == 'retraso_actual')
        self.assertEqual(cercanas, res.metricas('total', '', 'retraso_actual')['n'], 'el viaje dura 5 min: todas')
        self.assertIn('parada', {f['dimension'] for f in ev.filas_resumen(res)})

    def test_regla_de_cabecera(self):
        # Llega a cabecera 4 min antes y sale en hora: no debe parecer adelantado.
        g = Gtfs()
        viajes = {f'T|{FECHA}': {'trip': 'T', 'fecha': FECHA, 'linea': '99',
                                 'puntos': puntos_viaje(g._rec, 0, espera_cabecera_s=240)}}
        pasos = hist.calcular_pasos(g, viajes)
        modelo = hist.modelo_desde_pasos(g, viajes, pasos)
        res = ev.evaluar(g, viajes, pasos, Retrasos([('T', FECHA, SALIDA - timedelta(minutes=10), 0)]),
                         {FECHA: modelo})
        cabecera = res.metricas('situacion', 'en cabecera', 'retraso_actual')
        self.assertIsNotNone(cabecera)
        self.assertLess(cabecera['mae_s'], 30)


if __name__ == '__main__':
    unittest.main()
