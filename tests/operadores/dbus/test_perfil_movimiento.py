"""Pausas del bus dibujado en paradas y semáforos, nunca en mitad del tramo (#326)."""

import random
import tempfile
import unittest
from datetime import timedelta
from pathlib import Path

from operadores.dbus.backend.historico import pasos_por_parada as hist
from operadores.dbus.backend.prediccion import perfil_movimiento as pm
from operadores.dbus.backend.prediccion import semaforos
from operadores.dbus.backend.prediccion.tiempos_de_tramo import Predictor
from plataforma.red_de_transporte.recorrido import Recorrido
from tests.operadores.dbus.test_prediccion import LAT, LON0, PUNTOS, T0, GtfsFalso

# ~1.600 m con una parada cada ~200 m (S0 … S8), como en test_posicion_mapa
REC = Recorrido(PUNTOS, [(f'S{k}', {'lat': LAT, 'lon': LON0 + k * 4 * 0.000618}) for k in range(9)])
PARADAS_M = [d for _, d in REC.paradas]


def en_ancla(m, lista, radio=pm.RADIO_ANCLA_M):
    return any(abs(m - a) <= radio for a in lista)


class PredictorFijo(Predictor):
    """Cada tramo dura 40 s; espera de 15 s en cada parada; semáforos dados en metros."""
    def __init__(self, semaforos_m=()):
        super().__init__(GtfsFalso(), None, semaforos=[])
        self._sems = list(semaforos_m)

    def tiempo_tramo(self, shape, rec, i, t_local):
        return 40.0, 'prueba'

    def semaforos_de(self, shape, rec):
        return self._sems


class TestPerfilTramo(unittest.TestCase):
    def test_espera_en_la_parada_y_llega_a_la_misma_hora(self):
        p = pm.perfil_tramo(0.0, 200.0, 60.0, 15.0, [])
        self.assertEqual(p[0], (0.0, 0.0))
        self.assertEqual(p[1], (15.0, 0.0), 'primero, la espera en la parada de salida')
        self.assertEqual(p[-1], (60.0, 200.0), 'llega a la siguiente a la hora del modelo de tramos')

    def test_si_sobra_tiempo_pausa_en_el_semaforo_y_no_en_mitad_de_la_calle(self):
        p = pm.perfil_tramo(0.0, 300.0, 120.0, 15.0, [150.0])
        pausas = [(t1, t2, m1) for (t1, m1), (t2, m2) in zip(p, p[1:]) if m1 == m2 and t2 > t1]
        self.assertEqual([m for *_t, m in pausas], [0.0, 150.0])
        self.assertLessEqual(pausas[1][1] - pausas[1][0], pm.PAUSA_SEMAFORO_MAX_S)
        self.assertEqual(p[-1], (120.0, 300.0))

    def test_tramo_rapido_recorta_la_espera_sin_pasar_de_la_velocidad_maxima(self):
        p = pm.perfil_tramo(0.0, 280.0, 25.0, 15.0, [140.0])
        self.assertLessEqual(p[1][0], 25.0 - 280.0 / pm.V_MAX_MS + 1e-6)
        self.assertEqual(p[-1], (25.0, 280.0))
        self.assertEqual(sum(1 for (t1, m1), (t2, m2) in zip(p, p[1:]) if m1 == m2 and m1 == 140.0), 0,
                         'sin tiempo de sobra no hay pausa en el semáforo')


class TestCurva(unittest.TestCase):
    def test_las_horas_de_paso_por_las_paradas_no_cambian(self):
        pred = PredictorFijo()
        curva = pred.curva('S', REC, PARADAS_M[1], T0, 300)
        for k in range(1, 6):
            self.assertAlmostEqual(curva.posicion(40.0 * k), PARADAS_M[1 + k], delta=0.5)

    def test_un_gps_en_la_parada_esta_a_mitad_de_la_espera(self):
        curva = PredictorFijo().curva('S', REC, PARADAS_M[2], T0, 300)
        self.assertAlmostEqual(curva.tiempo_de(PARADAS_M[2] + 5), 7.5, delta=0.01)

    def test_las_pausas_solo_caen_en_paradas_o_semaforos(self):
        sem = (PARADAS_M[3] + PARADAS_M[4]) / 2
        pred = PredictorFijo([sem])
        pred.tiempo_tramo = lambda *a: (90.0, 'prueba')            # tramos lentos: sobra tiempo
        curva = pred.curva('S', REC, PARADAS_M[1], T0, 900)
        lista = pm.anclas(PARADAS_M, [sem])
        self.assertTrue(curva.pausas)
        self.assertTrue(all(en_ancla(m, lista, 0.5) for _a, _b, m in curva.pausas))
        self.assertIn(round(sem, 1), [round(m, 1) for *_t, m in curva.pausas])


class TestDondeEspera(unittest.TestCase):
    """Criterio de #326: un bus que debe esperar se detiene en una parada o semáforo, no en mitad del tramo."""

    def dibujo(self, metros, base=None, semaforos_m=(), retraso_s=100):
        pred = PredictorFijo(semaforos_m)
        gps = T0
        return pred.dibujo('S', REC, metros, gps, gps + timedelta(seconds=retraso_s), 240,
                           limite_m=REC.paradas[min(len(REC.paradas) - 1, REC.tramo_de(metros) + 5)][1], base=base)

    def test_gps_nuevo_por_detras_el_bus_sigue_hasta_la_parada_y_espera_alli(self):
        # Lo dibujado iba 60 m antes de S4; el GPS nuevo deja la estimación por detrás (en S2)
        base = PARADAS_M[4] - 60
        d = self.dibujo(PARADAS_M[2] + 30, base=base, retraso_s=0)
        lista = d.lista_anclas
        quieto = []
        for s in range(0, 120, 2):
            t = d.recibido + timedelta(seconds=s)
            m, sig = d.posicion(t), d.posicion(t + timedelta(seconds=2))
            self.assertGreaterEqual(m, base - 1e-6, 'nunca hacia atrás')
            if sig - m < 0.5:
                quieto.append(m)
        self.assertTrue(quieto, 'el bus tiene que esperar a que la estimación lo alcance')
        self.assertTrue(all(en_ancla(m, lista) for m in quieto),
                        f'parado fuera de parada o semáforo: {[round(m) for m in quieto if not en_ancla(m, lista)]}')

    def test_lejos_de_toda_parada_avanza_despacio_en_vez_de_quedarse_quieto(self):
        base = PARADAS_M[4] + 40          # recién dejada atrás S4 y la siguiente, S5, lejos (160 m)
        d = self.dibujo(PARADAS_M[2] + 30, base=base, retraso_s=0)
        self.assertGreater(pm.ancla_siguiente(d.lista_anclas, base) - base, pm.HASTA_ANCLA_M)
        llegada = None
        for s in range(0, 200, 10):
            t = d.recibido + timedelta(seconds=s)
            m, sig = d.posicion(t), d.posicion(t + timedelta(seconds=10))
            self.assertGreaterEqual(m, d.crudo(t) - 1e-6, 'nunca por detrás de la estimación')
            if m < PARADAS_M[5] - 1:
                self.assertGreater(sig - m, pm.RADIO_ANCLA_M / 10, f'quieto en mitad del tramo en {m:.0f} m')
            elif llegada is None:
                llegada = s
        self.assertIsNotNone(llegada)
        self.assertLess(abs(d.crudo(d.recibido + timedelta(seconds=llegada)) - PARADAS_M[5]), 60,
                        'llega a la parada siguiente cuando llega la estimación')

    def test_si_la_estimacion_no_lo_alcanza_antes_de_retenerse_espera_donde_esta(self):
        base = PARADAS_M[8] - 150                       # más allá de todo lo que alcanzará la estimación
        d = self.dibujo(PARADAS_M[1] + 10, base=base, retraso_s=0)
        self.assertLess(d.cap, pm.ancla_siguiente(d.lista_anclas, base))
        self.assertEqual(d.posicion(d.recibido + timedelta(seconds=30)), base)

    def test_al_retenerse_se_queda_en_la_ultima_parada_o_semaforo_antes_del_punto(self):
        sem = PARADAS_M[3] + 70
        pred = PredictorFijo([sem])
        pred.tiempo_tramo = lambda *a: (100.0, 'prueba')
        gps = T0
        d = pred.dibujo('S', REC, PARADAS_M[1] + 30, gps, gps + timedelta(seconds=100), 240,
                        limite_m=PARADAS_M[7])
        sin_regla = d.curva.posicion((gps + timedelta(seconds=340) - d.origen).total_seconds())
        self.assertFalse(en_ancla(sin_regla, d.lista_anclas), 'el caso tiene que caer en mitad de un tramo')
        final = d.posicion(gps + timedelta(seconds=600))
        self.assertEqual(final, pm.ancla_anterior(d.lista_anclas, sin_regla))
        self.assertLessEqual(final, sin_regla)

    def test_si_el_gps_nuevo_no_lo_deja_detras_no_se_adelanta_a_ninguna_parada(self):
        base = PARADAS_M[2] - 20                        # lo dibujado queda por detrás del GPS nuevo
        d = self.dibujo(PARADAS_M[2] + 30, base=base, retraso_s=0)
        self.assertIsNone(d.espera_hacia)
        self.assertEqual(d.posicion(d.recibido), d.crudo(d.recibido))

    def test_nunca_va_hacia_atras_ni_pasa_del_tope(self):
        d = self.dibujo(PARADAS_M[1] + 10, base=PARADAS_M[2] - 40, semaforos_m=[PARADAS_M[2] + 90])
        anterior = None
        for s in range(0, 400, 5):
            m = d.posicion(d.recibido + timedelta(seconds=s))
            self.assertLessEqual(m, d.tope + 1e-6)
            if anterior is not None:
                self.assertGreaterEqual(m, anterior - 1e-6)
            anterior = m

    def test_plan_para_el_navegador(self):
        d = self.dibujo(PARADAS_M[1] + 10)
        plan = d.plan(d.recibido, horizonte_s=30, paso_s=5)
        self.assertEqual([s for s, _m in plan], [0, 5, 10, 15, 20, 25, 30])
        self.assertEqual([m for _s, m in plan], sorted(m for _s, m in plan))


class TestSemaforos(unittest.TestCase):
    def test_se_situan_en_el_trazado_se_juntan_y_se_quitan_los_de_las_paradas(self):
        en = lambda m: REC.punto_en(m)                        # noqa: E731
        lejos = (LAT + 0.01, LON0)                            # ~1 km al norte: no está en el camino
        pts = [en(500), en(510), en(PARADAS_M[2] + 5), lejos, en(900)]
        m = pm.semaforos_en_recorrido(REC, pts, PARADAS_M)
        self.assertEqual([round(x) for x in m], [500, 900])

    def test_fichero_ilegible_no_hay_semaforos(self):
        with tempfile.TemporaryDirectory() as tmp:
            ruta = Path(tmp) / 'semaforos.json'
            ruta.write_text('{roto', encoding='utf-8')
            self.assertEqual(semaforos.cargar(ruta), [])
        self.assertEqual(semaforos.cargar(Path('/no/existe.json')), [])

    def test_el_fichero_del_repositorio_tiene_semaforos_de_donostia(self):
        lista = semaforos.cargar()
        self.assertGreater(len(lista), 300)
        self.assertTrue(all(semaforos.en_zona(a, b) for a, b in lista))


class TestEsperas(unittest.TestCase):
    def test_estima_la_espera_en_parada_con_un_gps_cada_dos_minutos(self):
        # Bus a 6 m/s que espera 20 s en cada parada intermedia; GPS cada 120 s con fase al azar. Como en la calle,
        # el viaje empieza y acaba con el bus esperando en cabecera (aquí 5 min), lejos de las paradas que se miden
        azar = random.Random(326)
        esperas = hist.Esperas()
        paradas = PARADAS_M
        cabecera = 300.0

        def metros_en(s):
            m, t = 0.0, cabecera
            if s <= t:
                return m
            for d in paradas[1:]:
                viaje = (d - m) / 6.0
                if s <= t + viaje:
                    return m + 6.0 * (s - t)
                t += viaje
                m = d
                if d == paradas[-1]:
                    return m
                if s <= t + 20:
                    return m
                t += 20
            return m
        total = 2 * cabecera + (paradas[-1] - paradas[0]) / 6.0 + 20 * (len(paradas) - 2)
        for _ in range(400):
            fase = azar.uniform(0, 120)
            situados = [(T0 + timedelta(seconds=s), metros_en(s), None) for s in
                        [fase + 120 * k for k in range(int((total - fase) // 120) + 1)]]
            esperas.anadir(REC, situados)
        res = esperas.resultado()
        medias = [res[s]['*'][0] for s, _d in REC.paradas[1:-1]]
        self.assertTrue(all(res[s]['*'][1] >= 390 for s, _d in REC.paradas[1:-1]))
        self.assertAlmostEqual(sum(medias) / len(medias), 20, delta=2)
        self.assertTrue(all(12 <= m <= 28 for m in medias), medias)

    def test_el_predictor_usa_la_espera_medida_si_hay_pasos_suficientes(self):
        from operadores.dbus.backend.historico.pasos_por_parada import VERSION_MODELO
        franja = '*'
        modelo = {'version': VERSION_MODELO, 'tramos': {},
                  'esperas': {'S3': {franja: [31.0, 50]}, 'S4': {franja: [44.0, 3]}}}
        pred = Predictor(GtfsFalso(), modelo, semaforos=[])
        self.assertEqual(pred.espera_parada(REC, 3, T0), 31.0)
        self.assertEqual(pred.espera_parada(REC, 4, T0), pm.ESPERA_PARADA_S, 'con 3 pasos no se fía')
        self.assertEqual(pred.espera_parada(REC, 5, T0), pm.ESPERA_PARADA_S)


if __name__ == '__main__':
    unittest.main()
