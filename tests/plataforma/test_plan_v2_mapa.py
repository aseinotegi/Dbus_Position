"""Retoques del plan en el servidor del mapa (#358, orden #371): ``MAPA_PLAN_V2`` elige la variante de
``perfil_movimiento.VARIANTES_P3`` con la que se dibuja cada bus, solo con el plan encendido.

Apagada (sin la variable, vacía, «0» o un valor desconocido), las respuestas de ``/api/datos`` son las de hoy; con
una variante, cada dibujo lleva sus ajustes y el primer GPS de otro viaje del mismo vehículo arranca donde se
dibujaba el bus con el viaje anterior, sin saltar.
"""

import json
import unittest
from datetime import timedelta

from operadores.dbus.backend.mapa.servidor import crear_parser, plan_v2_por_defecto
from operadores.dbus.backend.prediccion.perfil_movimiento import VARIANTES_P3
from plataforma.comun.geo import haversine_m
from plataforma.red_de_transporte.recorrido import Recorrido
from tests.operadores.dbus.test_prediccion import LAT, LON0, PUNTOS
from tests.plataforma.test_plan_dibujo_mapa import (GPS, RECIBIDO, RELOJ, A_250_M, Gtfs, PredictorContado, motor, poner,
                                                    vehiculo, via)

APAGADA = (None, '', '0', ' 0 ', 'no', 'V4', 'v2x', 'PLAN_V2', '1')
VALORES = {'abc': 'abc', 'ABC': 'abc', 'V1': 'V1', 'v1': 'V1', 'V2': 'V2', ' v2 ': 'V2', 'V3': 'V3'}


def opciones(plan=None, v2=None, argv=()):
    entorno = {}
    if plan is not None:
        entorno['MAPA_PLAN_DIBUJO'] = plan
    if v2 is not None:
        entorno['MAPA_PLAN_V2'] = v2
    return crear_parser(entorno).parse_args(list(argv))


def motor_con(args):
    """Motor de prueba con las opciones del parser; ``args`` None es el Motor de main (sin ``plan_v2``)."""
    if args is None:
        return motor(True)
    m = motor(args.plan_dibujo)
    m.args.plan_v2 = args.plan_v2
    return m


def recorrido(m):
    """Respuestas de un bus que avanza con GPS nuevos y cambia de viaje a mitad: todo lo que sirve ``datos()``."""
    salida = []
    poner(m, vehiculo('c1', A_250_M, GPS, RECIBIDO))
    for s in range(0, 60, 7):
        salida.append(via(m, reloj=RELOJ + timedelta(seconds=s))[0])
    nuevo = RELOJ + timedelta(seconds=60)
    poner(m, vehiculo('c1', A_250_M + 0.0015, nuevo - timedelta(seconds=40), nuevo))
    for s in range(60, 120, 7):
        salida.append(via(m, reloj=RELOJ + timedelta(seconds=s))[0])
    otro = RELOJ + timedelta(seconds=125)
    poner(m, vehiculo('c1', A_250_M + 0.003, otro - timedelta(seconds=20), otro, viaje='T2'))
    for s in range(125, 200, 9):
        salida.append(via(m, reloj=RELOJ + timedelta(seconds=s))[0])
    return json.dumps(salida, sort_keys=True, default=str)


class Registra:
    """Envuelve ``Predictor.dibujo`` y apunta los ``ajustes`` de cada llamada (ausente: 'sin')."""
    def __init__(self, m):
        self.ajustes, original = [], m.predictor.dibujo

        def dibujo(*a, **k):
            self.ajustes.append(k.get('ajustes', 'sin'))
            return original(*a, **k)
        m.predictor.dibujo = dibujo


class TestInterruptorV2(unittest.TestCase):
    def test_cada_valor_elige_su_variante_y_lo_demas_la_deja_apagada(self):
        for valor, nombre in VALORES.items():
            with self.subTest(valor=valor):
                self.assertEqual(plan_v2_por_defecto({'MAPA_PLAN_V2': valor})[0], nombre)
                self.assertEqual(opciones('1', valor).plan_v2, nombre)
        for valor in APAGADA:
            with self.subTest(valor=valor):
                self.assertIsNone(opciones('1', valor).plan_v2)
        self.assertEqual(opciones('1', None, ['--plan-v2', 'V3']).plan_v2, 'V3')

    def test_cada_variante_dibuja_con_sus_ajustes(self):
        for nombre, ajustes in VARIANTES_P3.items():
            with self.subTest(nombre=nombre):
                m = motor_con(opciones('1', nombre))
                r = Registra(m)
                recorrido(m)
                self.assertGreaterEqual(len(r.ajustes), 3)
                self.assertTrue(all(a is ajustes for a in r.ajustes), r.ajustes)

    def test_apagada_las_respuestas_son_las_de_hoy(self):
        hoy = recorrido(motor_con(None))
        self.assertIn('"plan"', hoy)
        for valor in APAGADA:
            with self.subTest(valor=valor):
                m = motor_con(opciones('1', valor))
                r = Registra(m)
                self.assertEqual(recorrido(m), hoy)
                self.assertEqual(set(r.ajustes), {'sin'})

    def test_con_el_plan_apagado_la_variante_no_hace_nada(self):
        hoy = recorrido(motor(None))
        for nombre in VARIANTES_P3:
            with self.subTest(nombre=nombre):
                m = motor_con(opciones('0', nombre))
                self.assertEqual(recorrido(m), hoy)
                self.assertEqual(m.dibujos, {})


class GtfsDos(Gtfs):
    """El recorrido de prueba (S1, viaje T1) y otro (S2, viaje T2) que sale de donde acaba S1 hacia el este: el bus
    termina T1 y empieza T2 en el mismo sitio, como en una cabecera."""
    def __init__(self):
        super().__init__()
        fin = PUNTOS[-1][1]
        self._puntos2 = [[LAT, fin + i * 0.000618] for i in range(33)]
        self._rec2 = Recorrido(self._puntos2, [(f'Q{k}', {'nombre': f'Q{k}', 'lat': LAT, 'lon': fin + k * 10 * 0.000618})
                                        for k in range(4)])

    def viaje(self, trip):
        v = super().viaje(trip)
        if v and trip == 'T2':
            v = dict(v, shape='S2')
        return v

    def recorrido(self, shape):
        return self._rec2 if shape == 'S2' else super().recorrido(shape)

    def recorrido_de_viaje(self, trip):
        return self._rec2 if trip == 'T2' else super().recorrido_de_viaje(trip)

    def trazado(self, shape):
        t = super().trazado('S1')
        return dict(t, puntos=self._puntos2) if shape == 'S2' else super().trazado(shape)


class TestEncadenado(unittest.TestCase):
    def cambio_de_viaje(self, args, hueco_s=10):
        """Bus al final de T1; ``hueco_s`` después llega el primer GPS de T2, 150 m después de su salida (donde acabó
        T1). Devuelve (punto dibujado con T1 en ese instante, via del primer plan de T2, motor)."""
        m = motor_con(args)
        m.gtfs = GtfsDos()
        m.predictor = PredictorContado(m.gtfs)
        rec1, rec2 = m.gtfs._rec, m.gtfs._rec2
        la, lo = rec1.punto_en(rec1.largo - 5)
        poner(m, vehiculo('c1', lo - LON0, RELOJ - timedelta(seconds=10), RELOJ - timedelta(seconds=2)))
        via(m, reloj=RELOJ)
        cambio = RELOJ + timedelta(seconds=hueco_s)
        punto = rec1.punto_en(m.dibujos['c1']['dibujo'].posicion(cambio))
        la, lo = rec2.punto_en(150)
        poner(m, vehiculo('c1', lo - LON0, cambio - timedelta(seconds=3), cambio, viaje='T2'))
        _d, v = via(m, reloj=cambio)
        self.assertEqual(v['shape'], 'S2')
        return punto, v, m

    def salto(self, punto, v, m):
        return haversine_m(*punto, *m.gtfs._rec2.punto_en(v['m']))

    def test_un_cambio_de_viaje_a_menos_de_150_m_no_salta(self):
        for nombre in VARIANTES_P3:
            with self.subTest(nombre=nombre):
                punto, v, m = self.cambio_de_viaje(opciones('1', nombre))
                self.assertLess(self.salto(punto, v, m), 2.0, v)
                metros = v['plan']['metros']
                self.assertGreater(metros[-1], metros[0], 'alcanza la estimación')
                pasos = [b - a for a, b in zip(metros, metros[1:])]
                self.assertLessEqual(max(pasos), 12.5 + 0.2, f'a 45 km/h como mucho: {pasos}')

    def test_sin_variante_el_mismo_cambio_salta(self):
        punto, v, m = self.cambio_de_viaje(opciones('1'))
        self.assertGreater(self.salto(punto, v, m), 100)

    def test_pasado_el_hueco_no_se_encadena(self):
        punto, v, m = self.cambio_de_viaje(opciones('1', 'V2'), hueco_s=901)
        self.assertGreater(self.salto(punto, v, m), 100)


if __name__ == '__main__':
    unittest.main()
