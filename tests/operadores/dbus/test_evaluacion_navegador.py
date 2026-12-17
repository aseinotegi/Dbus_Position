"""Medida de lo que se ve en el navegador (#334, ficha E-2026-12-17-P2).

El director ve el bus pararse a media calle aunque la medida del servidor salga bien: el navegador pregunta cada
15 s y persigue el objetivo con una constante de 3 s, así que llega pronto y espera. Aquí se comprueba que la
simulación reproduce las reglas de ``movimiento.js`` (casos calculados a mano y constantes leídas del propio
fichero), que el navegador con plan sigue el plan sin pararse ni pasar de 50 km/h, y las medidas de la ficha.
"""

import math
import re
import unittest
import zlib
from datetime import datetime, timedelta, timezone
from pathlib import Path

from operadores.dbus.backend.prediccion import evaluacion_navegador as nav
from operadores.dbus.backend.prediccion import evaluacion_posicion as ep
from operadores.dbus.backend.prediccion.evaluacion_navegador import (MedidaNavegador, paso_m, reiniciar, resumen,
                                                                     simular)
from plataforma.red_de_transporte.recorrido import Recorrido

RAIZ = Path(__file__).resolve().parents[3]
LAT, LON0 = 43.31, -1.99
PASO_LON = 0.000618
PUNTOS = [[LAT, LON0 + i * PASO_LON] for i in range(101)]
REC = Recorrido(PUNTOS, [(f'P{k}', {'lat': LAT, 'lon': LON0 + k * 4 * PASO_LON}) for k in range(25)])
PARADAS_M = [d for _, d in REC.paradas]
T0 = 1_765_270_800.0                     # 9/12/2026 09:00 UTC, en segundos


def recto(v, m0=0.0, t0=T0):
    """Dibujo del servidor a velocidad constante ``v`` m/s desde ``m0`` en ``t0``."""
    return lambda t: m0 + v * (t - t0)


def segmento(dibujo, n=8, cada=120):
    return [(T0 + cada * i, T0 + cada * (i + 1), dibujo) for i in range(n)]


class TestReglasDeMovimientoJs(unittest.TestCase):
    def test_constantes_iguales_que_el_fichero(self):
        js = (RAIZ / 'operadores/dbus/frontend/movimiento.js').read_text(encoding='utf-8')
        for nombre, valor in (('PERSECUCION_S', nav.PERSECUCION_S), ('VEL_MIN_MS', nav.VEL_MIN_MS),
                              ('VEL_MAX_MS', nav.VEL_MAX_MS)):
            self.assertEqual(float(re.search(rf'export const {nombre} = ([0-9.]+)', js).group(1)), valor, nombre)
        self.assertIn('objetivo < a.m - 150 || objetivo - a.m > 3000', js)
        self.assertIn('if (falta < 0.3) return 0;', js)
        estado = (RAIZ / 'operadores/dbus/frontend/estado.js').read_text(encoding='utf-8')
        self.assertEqual(int(re.search(r'REFRESCO_MS = (\d+)', estado).group(1)), nav.REFRESCO_S * 1000)

    def test_paso_calculado_a_mano(self):
        self.assertEqual(paso_m(300, 1), 22)                       # 300·(1 − e^(−1/3)) = 85 m: manda el tope
        self.assertEqual(paso_m(10, 1), 3)                         # 2,8 m: manda el mínimo de 3 m/s
        self.assertEqual(paso_m(1, 1), 1)                          # nunca pasa del objetivo
        self.assertEqual(paso_m(0.2, 1), 0)
        self.assertAlmostEqual(paso_m(50, 0.25), 50 * (1 - math.exp(-0.25 / 3)), places=9)
        self.assertEqual(paso_m(-40, 1), 0)                        # objetivo detrás: espera

    def test_recolocar(self):
        self.assertTrue(reiniciar(None, 100))
        self.assertFalse(reiniciar(500, 400))                      # 100 m atrás: espera
        self.assertTrue(reiniciar(500, 349))                       # más de 150 m atrás
        self.assertFalse(reiniciar(500, 3500))
        self.assertTrue(reiniciar(500, 3501))

    def test_el_navegador_actual_llega_pronto_y_espera(self):
        # Servidor a 5 m/s: cada 15 s el objetivo avanza 75 m; el navegador lo alcanza en unos 9 s y espera el resto
        muestras, peticiones, recolocaciones = simular(segmento(recto(5.0)), 'actual', 0)
        self.assertGreater(peticiones, 50)
        self.assertEqual(recolocaciones, 0)
        avances = [b - a for (_, a), (_, b) in zip(muestras, muestras[1:])]
        pausas = sum(x < nav.EN_MARCHA_M for x in avances) / len(avances)
        self.assertGreater(pausas, 0.3)
        self.assertLess(pausas, 0.6)
        self.assertLessEqual(max(avances), nav.VEL_MAX_MS + 1e-9)
        for (t, m) in muestras:
            self.assertLessEqual(m, 5.0 * (t - T0) + 1e-6, 'nunca pasa del objetivo del servidor')


class TestNavegadorConPlan(unittest.TestCase):
    def test_sigue_el_plan_sin_pararse(self):
        muestras, _p, recolocaciones = simular(segmento(recto(10.0)), 'plan', 0)
        avances = [b - a for (_, a), (_, b) in zip(muestras, muestras[1:])]
        self.assertEqual(recolocaciones, 0)
        for x in avances:
            self.assertAlmostEqual(x, 10.0, places=6)

    def test_no_pasa_de_50_kmh_ni_vuelve_atras(self):
        # servidor a 72 km/h durante 4 min: el navegador se queda atrás (menos de 3 km), sin recolocarse
        muestras, _p, recolocaciones = simular(segmento(recto(20.0), n=2), 'plan', 0)
        self.assertEqual(recolocaciones, 0)
        avances = [b - a for (_, a), (_, b) in zip(muestras, muestras[1:])]
        self.assertLessEqual(max(avances), nav.VEL_MAX_PLAN_MS + 1e-9)
        self.assertGreaterEqual(min(avances), 0)

    def test_plan_que_queda_detras_espera(self):
        # El servidor se corrige 100 m hacia atrás a los 120 s: el navegador espera, no retrocede ni se recoloca
        def dibujo(t):
            return 10.0 * (t - T0) - (100 if t >= T0 + 120 else 0)
        muestras, _p, recolocaciones = simular(segmento(dibujo, n=2), 'plan', 0)
        self.assertEqual(recolocaciones, 0)
        self.assertTrue(all(b >= a for (_, a), (_, b) in zip(muestras, muestras[1:])))


class TestMedidas(unittest.TestCase):
    def medir(self, dibujo, modo, semaforos=(), n=8):
        N = MedidaNavegador(modo)
        N.viaje([segmento(dibujo, n=n)], lambda t: dibujo(t), PARADAS_M, list(semaforos), '20261209', 'v|x')
        return resumen(N, por_dia=True)

    def test_parones_del_navegador_actual_y_ninguno_con_plan(self):
        actual = self.medir(recto(10.0), 'actual')
        plan = self.medir(recto(10.0), 'plan')
        self.assertGreater(actual['QUIETO_FUERA_NAV_pc'], 10)
        self.assertEqual(plan['QUIETO_FUERA_NAV_pc'], 0.0)
        self.assertEqual(plan['VEL_30_50_pc'], 100.0)              # 36 km/h
        self.assertEqual(plan['recolocaciones_pc'], 0.0)
        self.assertEqual(plan['error_mediano_m'], 0)
        self.assertEqual(set(plan['por_dia']), {'20261209'})

    def test_pausa_en_parada_no_cuenta_y_a_media_calle_si(self):
        en_parada = PARADAS_M[3] + 5
        media_calle = PARADAS_M[3] + 100
        self.assertEqual(self.medir(lambda t: en_parada, 'plan')['QUIETO_FUERA_NAV_pc'], 0.0)
        self.assertEqual(self.medir(lambda t: en_parada, 'plan')['pausa_en_zona_pc'], 100.0)
        self.assertEqual(self.medir(lambda t: media_calle, 'plan')['QUIETO_FUERA_NAV_pc'], 100.0)
        self.assertEqual(self.medir(lambda t: media_calle, 'plan', semaforos=[media_calle])['QUIETO_FUERA_NAV_pc'],
                         0.0)

    def test_arrastrarse_es_velocidad_baja(self):
        r = self.medir(recto(3.0), 'plan', n=4)                    # 10,8 km/h
        self.assertEqual(r['VEL_BAJA_pc'], 100.0)
        self.assertEqual(r['VEL_30_50_pc'], 0.0)

    def test_tramos_largos_aparte(self):
        # Paradas a 1,2 km: la marcha no cuenta como ciudad
        lejos = [0.0, 1200.0, 2400.0, 3600.0]
        N = MedidaNavegador('plan')
        N.viaje([segmento(recto(10.0), n=2)], lambda t: None, lejos, [], '20261209', 'v|y')
        r = resumen(N)
        self.assertIsNone(r['VEL_30_50_pc'])
        self.assertTrue(r['velocidad_largo_pc'])
        self.assertIsNone(r['error_mediano_m'])

    def test_muestra_y_fase_fijas(self):
        self.assertEqual(nav.en_muestra('abc|20261209'), nav.en_muestra('abc|20261209'))
        self.assertTrue(0 <= nav.fase('abc|20261209') < nav.REFRESCO_S)
        claves = [f'v{i}|20261209' for i in range(400)]
        self.assertAlmostEqual(sum(map(nav.en_muestra, claves)) / 400, 1 / nav.MUESTRA, delta=0.06)


class TestRetrasoDeConsulta(unittest.TestCase):
    """Adenda 1 de P2: el servidor ve cada GPS 0–20 s tarde (consulta cada 20 s), sin desordenarlos."""

    def test_retraso_fijo_en_milesimas_y_con_su_clave(self):
        r = nav.retraso_consulta('v|20261209', T0 + 0.7)
        esperado = (zlib.crc32(f'retraso|v|20261209|{int(T0)}'.encode()) % 20001) / 1000
        self.assertEqual(r, esperado)
        self.assertEqual(r, nav.retraso_consulta('v|20261209', T0 + 0.7))
        valores = [nav.retraso_consulta(f'v{i}|x', T0 + i) for i in range(2000)]
        self.assertGreaterEqual(min(valores), 0)
        self.assertLessEqual(max(valores), 20)
        self.assertAlmostEqual(sum(valores) / len(valores), 10, delta=0.6)

    def test_un_gps_posterior_nunca_se_ve_antes(self):
        # Buscar dos GPS a 5 s cuyo retraso los invertiría y comprobar que se ven en orden
        clave = 'orden|20261209'
        for k in range(500):
            t1 = T0 + 1000 * k
            if t1 + 5 + nav.retraso_consulta(clave, t1 + 5) < t1 + nav.retraso_consulta(clave, t1):
                break
        else:
            self.fail('sin caso de inversión')
        seg = [(t1, t1 + 5, None), (t1 + 5, t1 + 125, None)]
        v1, v2 = nav.visibles(seg, clave)
        self.assertEqual(v1, t1 + nav.retraso_consulta(clave, t1))
        self.assertEqual(v2, v1, 'el posterior se ve a la vez que el anterior, no antes')

    def test_la_peticion_recibe_el_dibujo_del_ultimo_gps_visto(self):
        viejo, nuevo = (lambda t: 100.0), (lambda t: 900.0)
        seg = [(T0, T0 + 60, viejo), (T0 + 60, T0 + 180, nuevo)]
        # GPS nuevo recibido a los 60 s pero visto a los 75 s: la petición de los 60 s aún da el dibujo viejo
        muestras, _p, _r = simular(seg, 'plan', 0, vistos=[T0, T0 + 75])
        en = dict(muestras)
        self.assertEqual(en[T0 + 70], 100.0)
        self.assertGreater(en[T0 + 80], 100.0)


class TestIntegracion(unittest.TestCase):
    def test_segmentos_desde_la_medida_del_servidor(self):
        # Los intervalos entre GPS llegan a la medida del navegador tal y como los dibuja el servidor
        situados = [(datetime.fromtimestamp(T0, timezone.utc) + timedelta(seconds=60 * i), 10.0 + 210 * i,
                     (None,) * 4 + (datetime.fromtimestamp(T0 + 60 * i + 5, timezone.utc),)) for i in range(6)]

        class Pred:
            def tiempo_tramo(self, shape, rec, k, t):
                return (rec.paradas[k + 1][1] - (rec.paradas[k][1] if k >= 0 else 0.0)) / 3.5, 'prueba'
        segmentos = []
        M = ep.MedidaPausas()
        ep.medir_viaje_pausas(M, ep.dibujo_mapa, Pred(), 'S', REC, None, situados, [], '13', '20261209',
                              segmentos=segmentos)
        self.assertEqual(len(segmentos), 1)
        self.assertEqual(len(segmentos[0]), 5)
        recibido, siguiente, dibujo = segmentos[0][1]
        self.assertEqual(siguiente - recibido, 60)
        self.assertGreaterEqual(dibujo(recibido + 30), dibujo(recibido))
        real = ep.real_en(situados)
        self.assertAlmostEqual(real(T0 + 30), 10.0 + 105, places=6)
        self.assertIsNone(real(T0 - 10))

    def test_la_medida_del_servidor_no_cambia_con_el_navegador(self):
        # Pasar ``segmentos`` solo añade listas: el resumen del servidor sale idéntico con y sin la medida nueva
        situados = [(datetime.fromtimestamp(T0, timezone.utc) + timedelta(seconds=60 * i), 10.0 + 150 * i,
                     (None,) * 4 + (datetime.fromtimestamp(T0 + 60 * i + 5, timezone.utc),)) for i in range(10)]

        class Pred:
            def tiempo_tramo(self, shape, rec, k, t):
                return (rec.paradas[k + 1][1] - (rec.paradas[k][1] if k >= 0 else 0.0)) / 5.0, 'prueba'
        resumenes = []
        for segmentos in (None, []):
            M = ep.MedidaPausas()
            ep.medir_viaje_pausas(M, ep.dibujo_mapa, Pred(), 'S', REC, None, situados, [PARADAS_M[2] + 100], '13',
                                  '20261209', segmentos=segmentos)
            resumenes.append(ep.resumen_pausas(M, por_dia=True))
        self.assertEqual(resumenes[0], resumenes[1])


if __name__ == '__main__':
    unittest.main()
