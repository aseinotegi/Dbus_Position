"""Medida de #326 (ficha E-2026-12-17-P1): bus dibujado quieto o arrastrándose fuera de paradas y semáforos.

El director quiere que el bus del mapa se pare donde se para un bus de verdad (paradas y semáforos), no en mitad de
una rotonda. Aquí se comprueba que la medida integrada da lo mismo que ``evaluar_viaje`` con el mapa actual, que
clasifica bien las zonas, que cuenta el bus quieto y el que se arrastra fuera de zona, y que el candidato no recibe
nada del futuro ni la salida dice cuántos viajes o días hay (regla de la reserva).
"""

import os
import tempfile
import unittest
from unittest import mock
from datetime import datetime, timedelta, timezone

from operadores.dbus.backend.prediccion import evaluacion_posicion as ep
from operadores.dbus.backend.prediccion.evaluacion_posicion import (MedidaPausas, cargar_candidato, dibujo_mapa,
                                                                    medir_viaje_pausas, resumen_pausas,
                                                                    semaforos_en_recorrido, zona)
from plataforma.red_de_transporte.recorrido import Recorrido

LAT, LON0 = 43.31, -1.99
PASO_LON = 0.000618                       # ~50 m
# ~5 km de recorrido recto, punto cada ~50 m y parada cada ~200 m (P0 … P24)
PUNTOS = [[LAT, LON0 + i * PASO_LON] for i in range(101)]
REC = Recorrido(PUNTOS, [(f'P{k}', {'lat': LAT, 'lon': LON0 + k * 4 * PASO_LON}) for k in range(25)])
PARADAS_M = [d for _, d in REC.paradas]
T0 = datetime(2026, 12, 9, 9, 0, tzinfo=timezone.utc)


class Pred:
    def __init__(self, m_s):
        self.m_s = m_s

    def tiempo_tramo(self, shape, rec, k, t):
        return (rec.paradas[k + 1][1] - (rec.paradas[k][1] if k >= 0 else 0.0)) / self.m_s, 'prueba'


def viaje(velocidad, cada_s, retraso_s, n, m0=10.0):
    return [(T0 + timedelta(seconds=cada_s * i), m0 + velocidad * cada_s * i,
             (None, None, None, None, T0 + timedelta(seconds=cada_s * i + retraso_s))) for i in range(n)]


def medir(fabrica, situados, pred_m_s=3.5, semaforos=(), horario=None):
    M = MedidaPausas()
    medir_viaje_pausas(M, fabrica, Pred(pred_m_s), 'S', REC, horario, situados, list(semaforos), '13', '20261209')
    return M


class TestReferencia(unittest.TestCase):
    """La medida integrada, con el mapa actual, da exactamente lo de ``evaluar_viaje`` (la cifra del registro)."""

    def comparar(self, pred_m_s, situados, horario=None):
        acc = ep.Acumulador()
        ep.evaluar_viaje(acc, Pred(pred_m_s), 'S', REC, horario, situados, linea='13')
        M = medir(dibujo_mapa, situados, pred_m_s, horario=horario)
        e = ep.ESTRATEGIA_MAPA
        self.assertEqual(M.errores, list(acc.errores[e]))
        self.assertEqual(M.saltos, list(acc.saltos[e]))
        parados, movimiento = acc.parado[e]
        self.assertGreater(movimiento, 0)
        r = resumen_pausas(M)
        self.assertEqual(r['r30']['parado_mapa_pc'], round(100 * parados / movimiento, 2))
        self.assertEqual(M.detras, acc.detras[(e, 'total', '')])

    def test_espera_para_no_retroceder(self):
        self.comparar(7, viaje(3.5, 60, 5, 12))          # tramos el doble de rápidos: espera de «nunca hacia atrás»

    def test_tope_retencion_y_cabecera(self):
        self.comparar(40, viaje(3.5, 60, 180, 10))       # tope de paradas
        self.comparar(3.2, viaje(3.2, 290, 0, 4))        # retención tras 240 s
        self.comparar(3.5, viaje(3.5, 60, 0, 6), horario=[T0 + timedelta(seconds=120)])


class TestZona(unittest.TestCase):
    def test_parada_semaforo_y_fuera(self):
        p = PARADAS_M[3]
        self.assertEqual(zona(PARADAS_M, [], p + 29, 30), 'parada')
        self.assertEqual(zona(PARADAS_M, [], p - 29, 30), 'parada', 'antes y después del poste')
        self.assertEqual(zona(PARADAS_M, [], p + 60, 30), 'fuera')
        self.assertEqual(zona(PARADAS_M, [p + 100], p + 80, 30), 'semaforo')
        self.assertEqual(zona(PARADAS_M, [p + 100], p + 60, 30), 'fuera')
        self.assertEqual(zona(PARADAS_M, [p + 100], p + 60, 50), 'semaforo')

    def test_semaforos_proyectados_sobre_el_trazado(self):
        junto = (LAT + 0.0001, LON0 + 10 * PASO_LON)      # ~11 m al lado del trazado, a ~500 m del origen
        lejos = (LAT + 0.0010, LON0 + 30 * PASO_LON)      # ~110 m al lado: otra calle
        fuera = (LAT, LON0 - 0.05)                        # fuera del recorrido
        m = semaforos_en_recorrido(REC, [junto, lejos, fuera])
        self.assertTrue(m)          # en un vértice sale una vez por cada tramo que lo toca: mismo sitio
        for metros in m:
            self.assertAlmostEqual(metros, REC.acum[10], delta=2)


class TestQuietoYLentoFuera(unittest.TestCase):
    def test_quieto_a_media_calle_cuenta_y_en_la_parada_no(self):
        situados = viaje(3.5, 60, 5, 8)
        media_calle = PARADAS_M[2] + 100                 # a 100 m de las paradas de los lados
        r = resumen_pausas(medir(lambda ctx: (lambda tau: media_calle), situados))
        self.assertEqual(r['r30']['PARADO_FUERA_pc'], 100.0)
        self.assertEqual(r['r30']['LENTO_FUERA_pc'], 0.0)
        r = resumen_pausas(medir(lambda ctx: (lambda tau: PARADAS_M[2] + 10), situados))
        self.assertEqual(r['r30']['PARADO_FUERA_pc'], 0.0)
        self.assertEqual(r['r30']['quieto_pc']['parada'], 100.0)
        # con un semáforo allí, la misma espera es realista
        r = resumen_pausas(medir(lambda ctx: (lambda tau: media_calle), situados, semaforos=[media_calle + 5]))
        self.assertEqual(r['r30']['PARADO_FUERA_pc'], 0.0)

    def test_arrastrarse_fuera_de_zona_no_es_mejorar(self):
        # 1 m/s a media calle en vez de pararse: deja PARADO-FUERA en 0, pero LENTO-FUERA lo recoge
        situados = viaje(3.5, 60, 5, 8)
        inicio = PARADAS_M[2] + 50
        r = resumen_pausas(medir(lambda ctx: (lambda tau: inicio + (tau - T0).total_seconds() * 1.0), situados))
        self.assertEqual(r['r30']['PARADO_FUERA_pc'], 0.0)
        self.assertGreater(r['r30']['LENTO_FUERA_pc'], 50.0)


class TestCandidato(unittest.TestCase):
    def test_el_candidato_no_recibe_el_futuro(self):
        vistos = []

        def fabrica(ctx):
            vistos.append(ctx)
            return dibujo_mapa(ctx)
        medir(fabrica, viaje(3.5, 60, 5, 6))
        self.assertTrue(vistos)
        for ctx in vistos:
            self.assertEqual(set(ctx), {'rec', 'pred', 'shape', 'm0', 't_gps', 'recibido', 'salida', 'curva', 'tope',
                                        'base', 'semaforos', 'retener_s', 'visto', 'punto_anterior'})
            self.assertLessEqual(ctx['t_gps'], ctx['recibido'])
            self.assertLessEqual(ctx['recibido'], ctx['visto'])      # cuándo lo ve el servidor: nunca el futuro

    def test_salida_sin_viajes_ni_dias(self):
        r = resumen_pausas(medir(dibujo_mapa, viaje(3.5, 60, 5, 6)))
        for clave in ('viajes', 'instantes', 'por_dia'):
            self.assertNotIn(clave, r)
        self.assertIn('por_dia', resumen_pausas(medir(dibujo_mapa, viaje(3.5, 60, 5, 6)), por_dia=True))

    def test_cargar_candidato_de_un_fichero(self):
        with tempfile.TemporaryDirectory() as d:
            ruta = os.path.join(d, 'cand.py')
            with open(ruta, 'w', encoding='utf-8') as f:
                f.write('def fabrica(ctx):\n    return lambda tau: ctx["m0"]\n')
            fabrica = cargar_candidato(f'{ruta}:fabrica')
        r = resumen_pausas(medir(fabrica, viaje(3.5, 60, 5, 6)))
        self.assertGreater(r['salto_p50_m'], 0, 'quieto en cada GPS: salta al llegar el siguiente')



class TestGuardasDesglosadas(unittest.TestCase):
    """Las guardas de la ficha piden MAPA-DETRÁS por día, línea y franja y saltos > 300 m por día (#264)."""

    @mock.patch.object(ep, 'MIN_INSTANTES_LINEA_PAUSAS', 10)
    @mock.patch.object(ep, 'MIN_PASOS_LINEA_PAUSAS', 10)
    def test_por_dia_linea_y_franja(self):
        M = MedidaPausas()
        lento = lambda ctx: (lambda tau: ctx['m0'])      # noqa: E731 - quieto en el GPS: se queda atrás y salta
        for linea, fecha in (('13', '20261209'), ('5', '20261210')):
            medir_viaje_pausas(M, lento, Pred(3.5), 'S', REC, None, viaje(3.5, 60, 5, 8), [], linea, fecha)
        r = resumen_pausas(M, por_dia=True)
        self.assertEqual(set(r['por_dia']), {'20261209', '20261210'})
        for d in r['por_dia'].values():
            self.assertEqual(d['saltos_300_pc'], 0.0)
            self.assertGreater(d['mapa_detras_pc'], 20)
        self.assertEqual(set(r['por_linea']), {'13', '5'})
        self.assertTrue(r['por_linea']['13']['prioritaria'])
        self.assertFalse(r['por_linea']['5']['prioritaria'])
        self.assertEqual(r['por_linea']['13']['mapa_detras_pc'], r['mapa_detras_pc'], 'los dos viajes son iguales')
        self.assertEqual(list(r['por_franja']), ['10–13'], '9:00 UTC son las 10:00 en Madrid')
        self.assertNotIn('instantes', r['por_linea']['13'])
        self.assertNotIn('pasos', r['por_linea']['13'])

    def test_saltos_grandes_por_dia(self):
        M = MedidaPausas()
        # dibujo 800 m por delante entre GPS: cada GPS nuevo lo devuelve atrás de golpe (salto > 300 m)
        medir_viaje_pausas(M, lambda ctx: (lambda tau: ctx['m0'] if tau == ctx['recibido'] else ctx['m0'] + 800),
                           Pred(3.5), 'S', REC, None, viaje(3.5, 60, 5, 6), [], '13', '20261209')
        r = resumen_pausas(M, por_dia=True)
        self.assertEqual(r['por_dia']['20261209']['saltos_300_pc'], r['saltos_300_pc'])
        self.assertEqual(r['saltos_300_pc'], 100.0)


if __name__ == '__main__':
    unittest.main()
