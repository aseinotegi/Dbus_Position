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

    def test_sin_parada_cerca_espera_donde_esta_como_antes(self):
        base = PARADAS_M[4] + 40          # recién dejada atrás S4 y la siguiente, S5, lejos (160 m)
        d = self.dibujo(PARADAS_M[2] + 30, base=base, retraso_s=0)
        self.assertGreater(pm.ancla_siguiente(d.lista_anclas, base) - base, pm.HASTA_ANCLA_M)
        self.assertEqual(d.posicion(d.recibido + timedelta(seconds=10)), base)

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
        # Contrato de la ficha del candidato M (#334): 31 valores, uno por segundo, monótonos; el primero es lo dibujado
        d = self.dibujo(PARADAS_M[1] + 10)
        plan = d.plan(d.recibido)
        self.assertEqual(plan['paso_s'], 1)
        self.assertEqual(len(plan['metros']), 31)
        self.assertEqual(plan['metros'], sorted(plan['metros']))
        self.assertAlmostEqual(plan['metros'][0], d.posicion(d.recibido), delta=0.05)
        self.assertAlmostEqual(plan['metros'][30], d.posicion(d.recibido + timedelta(seconds=30)), delta=0.05)


class TestMarcha(unittest.TestCase):
    """Orden #334: en marcha siempre a la misma velocidad (30–50 km/h); solo para en paradas y semáforos."""

    def tramos(self, puntos):
        return [((t2 - t1), (m2 - m1)) for (t1, m1), (t2, m2) in zip(puntos, puntos[1:]) if t2 > t1]

    def test_va_a_velocidad_de_marcha_y_espera_solo_en_las_anclas(self):
        p = pm.perfil_tramo_marcha(0.0, 300.0, 90.0, [80.0, 190.0])
        self.assertEqual(p[0], (0.0, 0.0))
        self.assertEqual(p[-1], (90.0, 300.0), 'llega a la parada siguiente a la hora del modelo')
        for (t1, m1), (t2, m2) in zip(p, p[1:]):
            if m2 > m1:
                self.assertAlmostEqual((m2 - m1) / (t2 - t1), pm.V_MARCHA_MS, delta=1e-6)
            else:
                self.assertIn(m1, (0.0, 80.0, 190.0, 300.0), 'solo espera en una parada o semáforo')

    def test_sale_a_la_par_de_la_recta_a_mitad_de_camino(self):
        dur, largo = 90.0, 300.0
        p = pm.perfil_tramo_marcha(0.0, largo, dur, [80.0, 190.0])
        curva = pm.Curva(ts=[t for t, _ in p], ms=[m for _, m in p])
        for x1, x2 in ((0.0, 80.0), (80.0, 190.0), (190.0, 300.0)):
            mitad = (dur * x1 / largo + dur * x2 / largo) / 2
            self.assertAlmostEqual(curva.posicion(mitad), (x1 + x2) / 2, delta=0.5)

    def test_tramo_rapido_a_ritmo_uniforme(self):
        self.assertEqual(pm.perfil_tramo_marcha(0.0, 300.0, 20.0, [150.0]), [(0.0, 0.0), (20.0, 300.0)])

    def test_gps_nuevo_por_detras_sigue_a_la_siguiente_parada_aunque_este_lejos(self):
        pred = PredictorFijo()
        pred.tiempo_tramo = lambda *a: (60.0, 'prueba')
        base = PARADAS_M[4] + 40                     # en marcha, con S5 a 160 m (más que los 100 m de A)
        d = pred.dibujo('S', REC, PARADAS_M[2] + 30, T0, T0, 240, limite_m=PARADAS_M[7], base=base, marcha=True)
        self.assertEqual(d.espera_hacia, PARADAS_M[5])
        anterior = d.posicion(d.recibido)
        for s in range(1, 200):
            m = d.posicion(d.recibido + timedelta(seconds=s))
            v = m - anterior
            if v < 0.5:
                self.assertTrue(en_ancla(m, d.lista_anclas), f'quieto a media calle en {m:.0f} m (s={s})')
            elif v < pm.V_MARCHA_MS - 0.5:                # solo en el segundo en que llega o sale de un ancla
                self.assertTrue(en_ancla(m, d.lista_anclas) or en_ancla(anterior, d.lista_anclas),
                                f'se arrastra a {v:.1f} m/s en {m:.0f} m')
            anterior = m

    def test_entre_dos_gps_en_marcha_o_en_un_ancla(self):
        sem = [PARADAS_M[2] + 90, PARADAS_M[4] + 120]
        pred = PredictorFijo(sem)
        pred.tiempo_tramo = lambda *a: (70.0, 'prueba')            # ~10 km/h de media: sobra tiempo
        d = pred.dibujo('S', REC, PARADAS_M[1] + 60, T0, T0 + timedelta(seconds=100), 240,
                        limite_m=PARADAS_M[7], marcha=True)
        anterior = d.posicion(d.recibido)
        for s in range(1, 120):
            m = d.posicion(d.recibido + timedelta(seconds=s))
            if m - anterior < 0.5:
                self.assertTrue(en_ancla(m, d.lista_anclas) or abs(m - d.m0) < 1e-6, f'quieto en {m:.0f} m')
            elif m - anterior < pm.V_MARCHA_MS - 0.5:     # solo en el segundo en que llega o sale de un ancla
                self.assertTrue(en_ancla(m, d.lista_anclas) or en_ancla(anterior, d.lista_anclas)
                                or abs(anterior - d.m0) < 1e-6, f'se arrastra en {m:.0f} m')
            anterior = m


class TestSemaforos(unittest.TestCase):
    def test_se_situan_en_el_trazado_se_juntan_y_se_quitan_los_de_las_paradas(self):
        en = lambda m: REC.punto_en(m)                        # noqa: E731
        lejos = (LAT + 0.01, LON0)                            # ~1 km al norte: no está en el camino
        pts = [en(500), en(510), en(PARADAS_M[2] + 5), lejos, en(900)]
        m = pm.semaforos_en_recorrido(REC, pts, PARADAS_M)
        self.assertEqual([round(x) for x in m], [500, 900])

    def test_sin_fichero_no_hay_semaforos_y_se_avisa_una_vez(self):
        avisos = []
        with tempfile.TemporaryDirectory() as tmp:
            ruta = Path(tmp) / 'semaforos.json'
            self.assertEqual(semaforos.cargar(ruta, avisar=lambda *a, **k: avisos.append(a[0])), [])
            self.assertEqual(semaforos.cargar(ruta, avisar=lambda *a, **k: avisos.append(a[0])), [])
            ruta.write_text('{roto', encoding='utf-8')
            self.assertEqual(semaforos.cargar(ruta, avisar=lambda *a, **k: None), [])
        self.assertEqual(len(avisos), 1)
        self.assertIn('solo esperará en las paradas', avisos[0])

    def test_se_guardan_fuera_del_arbol_con_atribucion_y_se_leen(self):
        with tempfile.TemporaryDirectory() as tmp:
            ruta = Path(tmp) / 'datos' / 'semaforos.json'
            semaforos.guardar([(43.31, -1.98), (43.32, -1.97)], ruta)
            self.assertEqual(semaforos.cargar(ruta), [(43.31, -1.98), (43.32, -1.97)])
            texto = ruta.read_text(encoding='utf-8')
        self.assertIn('OpenStreetMap contributors', texto)
        self.assertIn('odbl', texto)

    def test_por_defecto_se_leen_de_la_carpeta_de_datos_y_solo_si_hacen_falta(self):
        from plataforma.comun.config import DATOS
        self.assertEqual(semaforos.RUTA, DATOS / 'semaforos.json')
        pred = Predictor(GtfsFalso(), None)
        self.assertIsNone(pred._semaforos, 'construir el Predictor no lee ningún fichero')


class TestPorDefectoNoCambia(unittest.TestCase):
    def test_el_avance_del_mapa_da_lo_mismo_que_en_main(self):
        # El dibujo en marcha solo se usa si el servidor lo pide (--plan-dibujo, #337). Predictor.avanzar, el que usa
        # estimacion, debe dar exactamente lo de main (valores sacados de main, 230028a, con el mismo escenario)
        from operadores.dbus.backend.historico.pasos_por_parada import VERSION_MODELO
        gtfs = GtfsFalso(tiempos=[0, 100, 250, 400])
        rec = gtfs.recorrido('S1')
        modelo = {'version': VERSION_MODELO,
                  'tramos': {'S1': {'P0>P1': {'L|09': [80.0, 70.0, 90.0, 6], '*': [85.0, 70, 95, 20]}}}}
        pred = Predictor(gtfs, modelo, semaforos=[rec.punto_en(250), rec.punto_en(750)])
        de_main = {(0.0, 10): (62.504, 'histórico'), (0.0, 75): (468.781, 'histórico'),
                   (0.0, 240): (1033.421, 'histórico'), (120.0, 10): (182.504, 'histórico'),
                   (120.0, 75): (547.375, 'histórico'), (120.0, 240): (1097.421, 'histórico'),
                   (600.0, 10): (633.336, 'horario'), (600.0, 75): (850.016, 'horario'),
                   (600.0, 240): (1400, 'horario'), (990.0, 10): (1023.346, 'horario'),
                   (990.0, 75): (1240.026, 'horario'), (990.0, 240): (1400, 'horario')}
        for (metros, segundos), (esperado, fuente) in de_main.items():
            m, f = pred.avanzar('S1', rec, metros, T0, segundos, limite_m=1400)
            self.assertAlmostEqual(m, esperado, delta=0.001, msg=(metros, segundos))
            self.assertEqual(f, fuente)

    def test_el_modelo_de_tramos_no_mide_esperas_salvo_que_se_pida(self):
        import inspect
        self.assertIs(inspect.signature(hist.construir).parameters['con_esperas'].default, False)

    def test_un_fallo_al_medir_esperas_no_tira_el_modelo(self):
        class Rota:
            def anadir(self, *a):
                raise ValueError('prueba')
        gtfs = GtfsFalso()
        rec = gtfs.recorrido('S1')
        puntos = [(T0 + timedelta(seconds=120 * k), *rec.punto_en(min(rec.largo, 500 * k)), None) for k in range(4)]
        pasos = hist.calcular_pasos(gtfs, {'T0': {'puntos': puntos}}, Rota())
        self.assertIn('T0', pasos)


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
