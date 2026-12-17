"""Variantes V1–V3 del plan v2 (adenda 1 de P3, #358): cada cambio, con el caso en que a+b+c fallaba."""

import unittest
from datetime import timedelta

from operadores.dbus.backend.prediccion import perfil_movimiento as pm
from operadores.dbus.backend.prediccion.perfil_movimiento import (
    PLAN_V2, PLAN_V2_V1, PLAN_V2_V2, PLAN_V2_V3, agrupar_semaforos, velocidad_con_sobrante)
from tests.operadores.dbus.test_perfil_movimiento import PARADAS_M, REC, PredictorFijo
from tests.operadores.dbus.test_plan_v2 import esperas
from tests.operadores.dbus.test_prediccion import T0


class TestCambio1ArranqueSoloDelante(unittest.TestCase):
    """PARADO-FUERA: el bus esperaba su hora de salida en el punto de arranque, fuera de la zona de la cabecera."""

    def dibujo(self, ajustes):
        pred = PredictorFijo()
        # GPS en la cabecera; sale a las T0 + 300 s; el viaje anterior se dibujaba 60 m más allá sobre este trazado
        return pred.dibujo('S', REC, 0.0, T0 + timedelta(seconds=300), T0, 240, limite_m=PARADAS_M[6], marcha=True,
                           ajustes=ajustes, arranque=(60.0, T0 + timedelta(seconds=10)))

    def test_si_la_estimacion_va_por_detras_empieza_en_ella(self):
        t = T0 + timedelta(seconds=60)
        self.assertEqual(self.dibujo(PLAN_V2).posicion(t), 60.0, 'a+b+c espera en el punto de arranque')
        d = self.dibujo(PLAN_V2_V1)
        self.assertIsNone(d.arranque)
        self.assertEqual(d.posicion(t), d.crudo(t))
        self.assertLessEqual(d.posicion(t), 30.0, 'espera en la zona de la cabecera')

    def test_si_va_por_delante_sigue_encadenando(self):
        pred = PredictorFijo()
        visto = T0 + timedelta(seconds=120)
        d = pred.dibujo('S', REC, 150.0, T0, T0 + timedelta(seconds=107), 240, limite_m=PARADAS_M[6], marcha=True,
                        ajustes=PLAN_V2_V1, arranque=(0.0, visto))
        self.assertIsNotNone(d.arranque)
        self.assertLessEqual(d.posicion(visto), 1.0)


class TestCambio2RetencionEnParada(unittest.TestCase):
    """ESPERA-SEM-45: retenido, el bus se quedaba en un semáforo sin tope hasta el GPS siguiente."""
    SEM = PARADAS_M[3] + 100

    def dibujo(self, ajustes):
        pred = PredictorFijo([self.SEM])
        pred.tiempo_tramo = lambda *a: (110.0, 'prueba')
        return pred.dibujo('S', REC, PARADAS_M[1] + 10, T0, T0, 240, limite_m=PARADAS_M[7], marcha=True,
                           ajustes=ajustes)

    def test_retenido_espera_en_la_ultima_parada(self):
        self.assertAlmostEqual(self.dibujo(PLAN_V2).cap, self.SEM, delta=0.01,
                               msg='el caso: a+b+c se retiene en el semáforo')
        d = self.dibujo(PLAN_V2_V1)
        self.assertAlmostEqual(d.cap, PARADAS_M[3], delta=0.01)
        quietos, _serie = esperas(d, d.recibido, 400)
        self.assertFalse([s for m, s in quietos if abs(m - self.SEM) < 30], 'no espera en el semáforo')


class TestCambio3AbsorcionA30m(unittest.TestCase):
    """Error y espera en parada: la parada se quedaba con todos los semáforos de su grupo (a < 70 m encadenados)."""

    def test_cada_semaforo_por_separado_y_el_absorbido_no_une_a_sus_vecinos(self):
        self.assertEqual(agrupar_semaforos([500.0], [440.0, 490.0, 540.0]), [], 'a+b+c: la parada se los queda')
        self.assertEqual(agrupar_semaforos([500.0], [440.0, 490.0, 540.0], absorber_m=30.0), [440.0, 540.0])

    def test_los_que_quedan_se_reagrupan_con_70_y_150_m(self):
        self.assertEqual(agrupar_semaforos([0.0, 200.0], [20.0, 50.0, 90.0, 120.0, 230.0, 260.0], absorber_m=30.0),
                         [50.0, 260.0])

    def test_v2_tiene_mas_anclas_que_v1(self):
        sems = [PARADAS_M[2] + 50, PARADAS_M[2] + 100]
        pred = PredictorFijo(sems)
        v1 = pred.dibujo('S', REC, PARADAS_M[1] + 10, T0, T0, 240, limite_m=PARADAS_M[6], marcha=True,
                         ajustes=PLAN_V2_V1)
        v2 = pred.dibujo('S', REC, PARADAS_M[1] + 10, T0, T0, 240, limite_m=PARADAS_M[6], marcha=True,
                         ajustes=PLAN_V2_V2)
        self.assertNotIn(sems[0], v1.lista_anclas)
        self.assertIn(sems[0], v2.lista_anclas)


class TestCambio4SobranteALaMarcha(unittest.TestCase):
    """Espera en parada: todo lo que pasaba del tope se amontonaba en la espera siguiente."""

    def test_formula(self):
        self.assertEqual(velocidad_con_sobrante(230.0, 0.0), pm.V_MARCHA_MS)
        self.assertEqual(velocidad_con_sobrante(230.0, 44.0), pm.V_MARCHA_MIN_MS)
        self.assertAlmostEqual(velocidad_con_sobrante(300.0, 1.0), 300.0 / (300.0 / 9 + 1.0))

    def test_tras_el_tope_va_mas_despacio_y_llega_a_la_misma_hora(self):
        antes = pm.perfil_tramo_marcha(0.0, 460.0, 230.0, [230.0], tope_s=45.0)
        p = pm.perfil_tramo_marcha(0.0, 460.0, 230.0, [230.0], tope_s=45.0, marcha_sobrante=True)
        def vel_desde(perfil, m):
            return next((m2 - m1) / (t2 - t1) for (t1, m1), (t2, m2) in zip(perfil, perfil[1:]) if m1 == m and m2 > m1)
        self.assertAlmostEqual(vel_desde(antes, 230.0), pm.V_MARCHA_MS, msg='a+b+c sale a 9 m/s')
        self.assertAlmostEqual(vel_desde(p, 230.0), pm.V_MARCHA_MIN_MS)
        self.assertEqual(p[-1], (230.0, 460.0))
        espera = [t2 - t1 for (t1, m1), (t2, m2) in zip(p, p[1:]) if m1 == m2 == 230.0]
        self.assertLessEqual(max(espera), 45.0 + 1e-6)

    def test_con_gps_por_detras_tambien(self):
        pred = PredictorFijo([500.0])
        pred.tiempo_tramo = lambda *a: (90.0, 'prueba')
        d = pred.dibujo('S', REC, PARADAS_M[1] + 10, T0, T0, 240, limite_m=PARADAS_M[6], marcha=True,
                        ajustes=PLAN_V2_V3, base=480.0)
        (t1, m1), (t2, m2) = next(((a, b) for a, b in zip(d.guia, d.guia[1:]) if a[1] == 500.0 and b[1] > 500.0))
        self.assertAlmostEqual((m2 - m1) / (t2 - t1), pm.V_MARCHA_MIN_MS)
