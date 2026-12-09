"""Dónde dibuja el mapa el bus entre dos GPS (Motor.estimacion) y cómo lo mide evaluar-posicion."""

import unittest
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from operadores.dbus.backend.mapa.servidor import Motor
from operadores.dbus.backend.prediccion import evaluacion_posicion as ep
from operadores.dbus.backend.prediccion.tiempos_de_tramo import MAX_PARADAS_ADELANTE
from plataforma.red_de_transporte.recorrido import Recorrido
from tests.operadores.dbus.test_prediccion import LAT, LON0, PUNTOS

# ~1.600 m de recorrido con una parada cada ~200 m (S0 … S8)
REC = Recorrido(PUNTOS, [(f'S{k}', {'lat': LAT, 'lon': LON0 + k * 4 * 0.000618}) for k in range(9)])
RELOJ = datetime(2026, 12, 9, 9, 0, tzinfo=timezone.utc)


class PredictorConstante:
    """8 m/s sin pasar del límite que le marque el mapa."""
    def avanzar(self, shape, rec, metros, inicio, segundos, factor=1.0, limite_m=None):
        return min(metros + 8 * segundos, limite_m if limite_m is not None else rec.largo), 'prueba'


def motor():
    return SimpleNamespace(args=SimpleNamespace(estimacion_desde='gps'), mostrado={}, predictor=PredictorConstante(),
                           salida_programada=lambda *a: None, factor=lambda *a: 1.0)


class TestTope(unittest.TestCase):
    def test_con_el_gps_de_tres_minutos_el_bus_no_se_queda_en_la_segunda_parada(self):
        # Usuario (9/12/2026): el bus se quedaba quieto 1–2 min y luego avanzaba de golpe. El GPS de Dbus llega con
        # ~3 min y la estimación no podía pasar de la 2.ª parada por delante: se quedaba ahí el 52 % del tiempo.
        self.assertEqual(MAX_PARADAS_ADELANTE, 5)
        metros = REC.paradas[1][1] + 10                        # recién pasada S1
        v = {'vehiculo_id': 'c1', 'viaje_id': 'T', 'gps': RELOJ - timedelta(seconds=180),
             'recepcion': RELOJ - timedelta(seconds=5)}
        e = Motor.estimacion(motor(), v, {'shape': 'S'}, REC, metros, RELOJ)
        quinta = REC.paradas[1 + MAX_PARADAS_ADELANTE][1]
        self.assertAlmostEqual(metros + e['avance_m'], quinta, delta=1, msg='llega hasta la 5.ª parada por delante')
        self.assertTrue(e['tope_paradas'])
        self.assertGreater(metros + e['avance_m'], REC.paradas[3][1] + 100, 'más allá del tope antiguo (2 paradas)')

    def test_por_debajo_del_tope_avanza_con_el_tiempo(self):
        metros = REC.paradas[1][1] + 10
        v = {'vehiculo_id': 'c1', 'viaje_id': 'T', 'gps': RELOJ - timedelta(seconds=30), 'recepcion': RELOJ}
        e = Motor.estimacion(motor(), v, {'shape': 'S'}, REC, metros, RELOJ)
        self.assertAlmostEqual(e['avance_m'], 240, delta=1)
        self.assertFalse(e['tope_paradas'])


class TestEvaluacion(unittest.TestCase):
    def test_el_mapa_se_para_menos_con_el_tope_nuevo(self):
        # Bus real a 3,5 m/s; GPS cada 60 s que llega 180 s tarde, como en producción. Con el tope antiguo de 2
        # paradas el dibujo se queda clavado esperando el GPS siguiente; con el del mapa sigue moviéndose
        class Pred:
            def tiempo_tramo(self, shape, rec, k, t):
                return 200 / 3.5, 'prueba'
        situados = []
        for i in range(8):
            t = RELOJ + timedelta(seconds=60 * i)
            situados.append((t, 10 + 210.0 * i, (None, None, None, None, t + timedelta(seconds=180))))
        acc = ep.Acumulador()
        ep.evaluar_viaje(acc, Pred(), 'S', REC, None, situados)
        parado = {e: acc.parado[e][0] / acc.parado[e][1] for e in ('quieto', 'tope2_sin_retroceso', ep.ESTRATEGIA_MAPA)}
        self.assertEqual(parado['quieto'], 1.0, 'la métrica cuenta como parado al bus que no se mueve')
        self.assertGreater(parado['tope2_sin_retroceso'], 0.5)
        self.assertLess(parado[ep.ESTRATEGIA_MAPA], parado['tope2_sin_retroceso'] / 2)


if __name__ == '__main__':
    unittest.main()
