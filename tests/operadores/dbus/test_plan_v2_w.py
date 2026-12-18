"""Variante W del plan v2 (adenda 2 de P3, #358): cambios 3′, 5 y 6, con el caso de cada uno."""

import unittest
from dataclasses import replace
from datetime import timedelta

from operadores.dbus.backend.prediccion import evaluacion_navegador as nav
from operadores.dbus.backend.prediccion import perfil_movimiento as pm
from operadores.dbus.backend.prediccion.perfil_movimiento import PLAN_V2_W, VARIANTES_P3, agrupar_semaforos
from tests.operadores.dbus.test_perfil_movimiento import PARADAS_M, REC, PredictorFijo
from tests.operadores.dbus.test_prediccion import T0


class TestCambio3AbsorcionEnCadena(unittest.TestCase):
    """Un semáforo suelto a 30–70 m de una parada sigue siendo ancla y no une a nadie; la cadena, como en a+b+c."""

    def test_ejemplo_de_la_adenda_el_suelto_absorbido_no_une(self):
        # Parada en 0, suelto en 20 (absorbido) y parada en 80: dos grupos; el suelto no queda como ancla
        self.assertEqual(agrupar_semaforos([0.0, 80.0], [20.0], en_cadena=True), [])

    def test_el_suelto_a_mas_de_30_m_sigue_siendo_ancla(self):
        self.assertEqual(agrupar_semaforos([0.0, 1000.0], [60.0]), [], 'a+b+c: la parada se lo queda')
        self.assertEqual(agrupar_semaforos([0.0, 1000.0], [60.0], en_cadena=True), [60.0])

    def test_el_suelto_no_une_las_paradas_ni_cambia_los_grupos(self):
        # Paradas en 0 y 110, suelto en 60 y cadena en 170–200. En a+b+c el suelto une 0–60–110 y el grupo pasa
        # de 150 m, así que la cadena forma grupo propio (170). Sin el suelto, la cadena va con la parada de 110.
        paradas, sems = [0.0, 110.0, 1000.0], [60.0, 170.0, 200.0]
        self.assertEqual(agrupar_semaforos(paradas, sems), [170.0])
        self.assertEqual(agrupar_semaforos(paradas, sems, en_cadena=True), [60.0])

    def test_la_cadena_con_parada_se_agrupa_como_en_abc(self):
        paradas, sems = [0.0, 1000.0], [40.0, 90.0, 400.0, 450.0, 480.0]
        self.assertEqual(agrupar_semaforos(paradas, sems, en_cadena=True), agrupar_semaforos(paradas, sems))

    def test_w_deja_el_suelto_como_ancla_del_dibujo(self):
        suelto = PARADAS_M[2] + 50
        pred = PredictorFijo([suelto])
        d = pred.dibujo('S', REC, PARADAS_M[1] + 10, T0, T0, 240, limite_m=PARADAS_M[6], marcha=True,
                        ajustes=PLAN_V2_W)
        self.assertIn(suelto, d.lista_anclas)


class TestCambio5ContinuidadDeLaEspera(unittest.TestCase):
    """El caso de 47 s: un GPS nuevo adelanta el plan unos metros dentro de la zona y el tope volvía a empezar."""

    def esperas(self, ajustes):
        pred = PredictorFijo([500.0])
        pred.tiempo_tramo = lambda *a: (150.0, 'prueba')           # tramo lento: el perfil espera el tope entero
        lim = PARADAS_M[6]
        d1 = pred.dibujo('S', REC, 210.0, T0, T0, 240, limite_m=lim, marcha=True, ajustes=ajustes)
        t1 = next(a for a, _b, m in d1.curva.pausas if abs(m - 500.0) < 1)
        v2 = d1.origen + timedelta(seconds=t1 + 20.3)              # GPS nuevo a mitad de la espera: +1,5 m
        d2 = pred.dibujo('S', REC, 501.5, v2, v2, 240, limite_m=lim, marcha=True, ajustes=ajustes,
                         base=d1.posicion(v2), espera_desde=d1.quieto_desde(v2))
        v3 = v2 + timedelta(seconds=10)                            # y otro: +1 m más
        d3 = pred.dibujo('S', REC, 502.5, v3, v3, 240, limite_m=lim, marcha=True, ajustes=ajustes,
                         base=d2.posicion(v3), espera_desde=d2.quieto_desde(v3))
        fin = v3 + timedelta(seconds=150)

        def f(d):
            return lambda t: d.posicion(T0 + timedelta(seconds=t - T0.timestamp()))
        seg = [(T0.timestamp(), v2.timestamp(), f(d1), T0.timestamp()),
               (v2.timestamp(), v3.timestamp(), f(d2), v2.timestamp()),
               (v3.timestamp(), fin.timestamp(), f(d3), v3.timestamp())]
        N = nav.MedidaNavegador('plan')
        N.viaje([seg], lambda t: None, PARADAS_M, [500.0], '20261216', 'x')
        return N.esperas_s['semaforo'], d2, d3

    def test_la_espera_no_pasa_de_46_s_en_la_medida_con_gps_nuevos(self):
        sin, _d2, _d3 = self.esperas(replace(PLAN_V2_W, continuidad_espera=False))
        self.assertGreater(max(sin), 46, 'el caso tiene que reproducir el reinicio del tope')
        con, d2, d3 = self.esperas(PLAN_V2_W)
        self.assertLessEqual(max(con), 46)
        self.assertEqual(d3.espera_desde, d2.espera_desde, 'el dibujo nuevo hereda el inicio de la espera')

    def test_el_inicio_se_redondea_hacia_abajo_al_segundo(self):
        _e, d2, d3 = self.esperas(PLAN_V2_W)
        self.assertEqual(d3.espera_desde.microsecond, 0)


class TestCambio6ArranqueAcotado(unittest.TestCase):
    """El salto al encadenar viajes queda en ≤ 200 m sobre el trazado: dibujo = mín(e, p + 200 m)."""

    def dibujo(self, ajustes, m0=150.0, retraso=107):
        pred = PredictorFijo()
        self.visto = T0 + timedelta(seconds=retraso + 13)
        return pred.dibujo('S', REC, m0, T0, T0 + timedelta(seconds=retraso), 240, limite_m=PARADAS_M[7],
                           marcha=True, ajustes=ajustes, arranque=(0.0, self.visto))

    def test_estimacion_lejos_salta_200_m_y_persigue_el_resto(self):
        d = self.dibujo(PLAN_V2_W)
        e = d.crudo(self.visto)
        self.assertGreater(e, 300, 'el caso: la estimación va a más de 300 m del punto de arranque')
        self.assertAlmostEqual(d.posicion(self.visto), 200.0, delta=0.01)
        sin = self.dibujo(replace(PLAN_V2_W, arranque_salto_max_m=None))
        self.assertAlmostEqual(sin.posicion(self.visto), 0.0, delta=0.01, msg='sin el cambio 6 sale del punto')
        anterior = d.posicion(self.visto)
        for s in range(1, 120):
            x = d.posicion(self.visto + timedelta(seconds=s))
            self.assertLessEqual(x - anterior, PLAN_V2_W.v_alcance + 1e-6)
            anterior = x

    def test_estimacion_cerca_empieza_en_ella(self):
        d = self.dibujo(PLAN_V2_W, m0=20.0, retraso=0)
        e = d.crudo(self.visto)
        self.assertLess(e, 200)
        self.assertAlmostEqual(d.posicion(self.visto), e, delta=0.01)


class TestLasDemasNoCambian(unittest.TestCase):
    def test_abc_y_v1_v3_tienen_apagados_los_cambios_de_w(self):
        for nombre in ('abc', 'V1', 'V2', 'V3'):
            a = VARIANTES_P3[nombre]
            self.assertFalse(a.absorcion_en_cadena or a.continuidad_espera, nombre)
            self.assertIsNone(a.arranque_salto_max_m, nombre)
        self.assertEqual((PLAN_V2_W.arranque_solo_delante, PLAN_V2_W.retencion_en_parada,
                          PLAN_V2_W.absorber_parada_m, PLAN_V2_W.marcha_sobrante), (True, False, None, False))
        self.assertEqual(pm.ARRANQUE_SALTO_MAX_M, 200.0)
