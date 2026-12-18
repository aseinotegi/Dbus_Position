"""Plan v2 del dibujo en marcha (#358): lo que vio el probador con el plan encendido (#350), caso por caso."""

import unittest
from datetime import timedelta

from operadores.dbus.backend.prediccion import perfil_movimiento as pm
from operadores.dbus.backend.prediccion.perfil_movimiento import PLAN_V2, agrupar_semaforos, arranque_encadenado
from tests.operadores.dbus.test_perfil_movimiento import PARADAS_M, REC, PredictorFijo, en_ancla
from tests.operadores.dbus.test_prediccion import T0


def esperas(dibujo, desde, segundos, lo=None, hi=None):
    """[(metros, duración)] de cada vez que el bus se queda quieto (≥ 2 s) entre ``lo`` y ``hi`` metros."""
    serie = [dibujo.posicion(desde + timedelta(seconds=s)) for s in range(segundos)]
    salida, i = [], 0
    while i < len(serie) - 1:
        j = i
        while j + 1 < len(serie) and abs(serie[j + 1] - serie[i]) < 0.5:
            j += 1
        if j - i >= 2 and (lo is None or lo <= serie[i] <= hi):
            salida.append((serie[i], j - i))
        i = j + 1
    return salida, serie


class TestSemaforosSeguidos(unittest.TestCase):
    """Bajada de Herrera (línea 13): el mismo bus paraba 5 veces en 250 m, una en cada semáforo."""
    SEMS = [685.0, 715.0]                             # a 30 m entre sí y a 85 m de S3 y de S4

    def dibujo(self, ajustes):
        pred = PredictorFijo(self.SEMS)
        pred.tiempo_tramo = lambda *a: (90.0, 'prueba')            # ~8 km/h de media: sobra tiempo
        return pred.dibujo('S', REC, PARADAS_M[1] + 10, T0, T0, 900, limite_m=PARADAS_M[6], marcha=True,
                           ajustes=ajustes)

    def test_una_sola_espera_en_los_semaforos_a_30_m(self):
        antes, _ = esperas(self.dibujo(None), T0, 600, 640, 760)
        self.assertEqual(len(antes), 2, 'el caso tiene que reproducir el problema: una espera por semáforo')
        d = self.dibujo(PLAN_V2)
        ahora, serie = esperas(d, T0, 600, 640, 760)
        self.assertEqual(len(ahora), 1, f'paradas en el grupo de semáforos: {ahora}')
        self.assertTrue(all(en_ancla(m, self.SEMS + PARADAS_M, 30) for m, _s in esperas(d, T0, 600)[0]),
                        'nunca quieto fuera de una parada o un semáforo')
        self.assertEqual(serie, sorted(serie), 'nunca hacia atrás')

    def test_el_grupo_que_tiene_una_parada_espera_en_la_parada(self):
        self.assertEqual(agrupar_semaforos([0.0, 200.0], [40.0, 90.0, 120.0, 260.0, 400.0], 70.0), [400.0])
        self.assertEqual(agrupar_semaforos([0.0, 500.0], [100.0, 130.0, 160.0, 300.0]), [100.0, 300.0])

    def test_una_racha_larga_se_parte_en_grupos_de_150_m(self):
        racha = [1000.0 + 50 * k for k in range(15)]                 # 700 m de semáforos cada 50 m
        self.assertEqual(agrupar_semaforos([0.0, 3000.0], racha), [1000.0, 1200.0, 1400.0, 1600.0])


class TestTopeEnSemaforo(unittest.TestCase):
    """Gros: esperas de 90, 90 y 67 s en un semáforo."""

    def test_el_perfil_no_espera_90_s_en_un_semaforo(self):
        sin_tope = pm.perfil_tramo_marcha(0.0, 460.0, 230.0, [230.0])
        espera = [t2 - t1 for (t1, m1), (t2, m2) in zip(sin_tope, sin_tope[1:]) if m1 == m2 == 230.0]
        self.assertGreater(espera[0], 85, 'el caso tiene que dar unos 90 s sin tope')
        p = pm.perfil_tramo_marcha(0.0, 460.0, 230.0, [230.0], tope_s=PLAN_V2.tope_semaforo_s)
        for (t1, m1), (t2, m2) in zip(p, p[1:]):
            if m1 == m2 == 230.0:
                self.assertLessEqual(t2 - t1, PLAN_V2.tope_semaforo_s + 1e-6)
            elif m2 > m1:
                self.assertAlmostEqual((m2 - m1) / (t2 - t1), pm.V_MARCHA_MS, delta=1e-6)
        self.assertEqual(p[-1], (230.0, 460.0), 'llega a la parada siguiente a la misma hora; allí espera el resto')

    def gps_detras(self, **extra):
        pred = PredictorFijo([500.0])
        pred.tiempo_tramo = lambda *a: (90.0, 'prueba')
        return pred.dibujo('S', REC, PARADAS_M[1] + 10, T0, T0, 240, limite_m=PARADAS_M[6], marcha=True,
                           ajustes=PLAN_V2, **extra)

    def test_gps_por_detras_espera_como_mucho_el_tope_y_sigue_hasta_la_parada(self):
        d = self.gps_detras(base=480.0)
        self.assertEqual(d.espera_hacia, 500.0)
        quietos, serie = esperas(d, d.recibido, 240)
        self.assertEqual(serie, sorted(serie), 'nunca hacia atrás')
        en_sem = [s for m, s in quietos if abs(m - 500.0) < 1]
        self.assertTrue(en_sem, 'tiene que esperar en el semáforo')
        self.assertLessEqual(max(en_sem), PLAN_V2.tope_semaforo_s + 1)
        self.assertTrue(any(abs(m - PARADAS_M[3]) < 1 for m, _s in quietos), 'el resto, en la parada siguiente')
        self.assertTrue(all(en_ancla(m, d.lista_anclas) for m, _s in quietos))

    def test_la_espera_sigue_contando_con_el_gps_siguiente(self):
        # Ya llevaba 40 s quieto en el semáforo con el dibujo anterior: sale a los 5 s, no a los 45
        d = self.gps_detras(base=500.0, espera_desde=T0 - timedelta(seconds=40))
        self.assertEqual(d.posicion(T0 + timedelta(seconds=4)), 500.0)
        self.assertGreater(d.posicion(T0 + timedelta(seconds=7)), 500.0)
        anterior = self.gps_detras(base=480.0)
        t = anterior.recibido + timedelta(seconds=30)
        self.assertEqual(anterior.quieto_desde(t), anterior.recibido + timedelta(seconds=3))


class TestArranqueEncadenado(unittest.TestCase):
    """Larratxo: tras 215 s esperando al final de su viaje, el bus saltó 469 m al empezar el siguiente."""

    def primer_gps(self, **extra):
        # El viaje anterior acabó en la cabecera de este; el primer GPS (ya a 150 m) llega 107 s tarde
        pred = PredictorFijo()
        return pred.dibujo('S', REC, 150.0, T0, T0 + timedelta(seconds=107), 240, limite_m=PARADAS_M[6],
                           marcha=True, ajustes=PLAN_V2, **extra)

    def test_sale_de_donde_estaba_y_alcanza_la_estimacion_sin_salto(self):
        visto = T0 + timedelta(seconds=120)
        sin = self.primer_gps()
        self.assertGreater(sin.posicion(visto), 300, 'el caso tiene que reproducir el salto')
        la, lo = REC.punto_en(0.0)
        m = arranque_encadenado(REC, la, lo)
        self.assertAlmostEqual(m, 0.0, delta=1)
        d = self.primer_gps(arranque=(m, visto))
        self.assertLessEqual(d.posicion(visto), 1.0, 'empieza donde estaba el bus')
        anterior = d.posicion(visto)
        for s in range(1, 180):
            x = d.posicion(visto + timedelta(seconds=s))
            self.assertGreaterEqual(x, anterior - 1e-6)
            self.assertLessEqual(x - anterior, PLAN_V2.v_alcance + 1e-6, 'como mucho a 45 km/h')
            anterior = x
        fin = visto + timedelta(seconds=150)
        self.assertAlmostEqual(d.posicion(fin), d.crudo(fin), delta=0.01, msg='después sigue la estimación')

    def test_lejos_del_trazado_nuevo_no_se_encadena(self):
        la, lo = REC.punto_en(0.0)
        self.assertIsNone(arranque_encadenado(REC, la + 0.0018, lo))        # ~200 m al norte


class TestSinAjustesNoCambia(unittest.TestCase):
    def test_sin_ajustes_espera_y_arranque_no_se_usan(self):
        pred = PredictorFijo([500.0])
        pred.tiempo_tramo = lambda *a: (90.0, 'prueba')
        a = pred.dibujo('S', REC, PARADAS_M[1] + 10, T0, T0, 240, limite_m=PARADAS_M[6], base=480.0, marcha=True)
        b = pred.dibujo('S', REC, PARADAS_M[1] + 10, T0, T0, 240, limite_m=PARADAS_M[6], base=480.0, marcha=True,
                        espera_desde=T0 - timedelta(seconds=40), arranque=(0.0, T0))
        for s in range(0, 300, 7):
            t = T0 + timedelta(seconds=s)
            self.assertEqual(a.posicion(t), b.posicion(t))
        self.assertIsNone(b.guia)
