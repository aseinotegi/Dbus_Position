"""Letreros: nunca «ha pasado» sin un GPS que lo confirme (``planificador.pasos``), 7/12/2026.

Regresión: con la hora prevista + 60 s el letrero daba el bus por pasado antes de tiempo el 7,9 % de las veces
(312.986 pasos de Dbus, 29/11–7/12); esperando a un GPS más allá de la parada, ninguna."""

import unittest
from datetime import datetime, timezone

from plataforma.planificador import lineas as ln
from plataforma.planificador import paradas_mapa
from plataforma.planificador.pasos import PASADAS_S, estado
from plataforma.tiempo_real import previsto
from tests.plataforma.test_lineas import H, red

AHORA = 9 * H


class TestEstado(unittest.TestCase):
    def test_sin_gps_como_siempre(self):
        v = {'id': 'x'}
        self.assertEqual(estado(v, 1, AHORA - 30, AHORA), 'previsto')
        self.assertIsNone(estado(v, 1, AHORA - PASADAS_S - 1, AHORA))

    def test_con_gps_pasando_hasta_que_se_confirma(self):
        v = {'id': 'x', 'confirmado_hasta': 0}
        self.assertEqual(estado(v, 2, AHORA + 120, AHORA), 'previsto')
        self.assertEqual(estado(v, 2, AHORA - 180, AHORA), 'pasando', 'su hora pasó hace 3 min: no se quita')
        self.assertIsNone(estado(v, 0, AHORA + 60, AHORA), 'un GPS ya la dejó atrás')


def red_con_gps(confirmado_hasta):
    r = red()
    pat = r['patrones'][0]                                   # línea 5: paradas dbus:0 … dbus:3
    v = pat['viajes'][1]                                     # ida9: a las 9:00, 9:01, 9:02, 9:03
    v.update(tiempo_real='GPS · modelo propio', confirmado_hasta=confirmado_hasta, salidas_prog=list(v['salidas']))
    return r


class TestLetreros(unittest.TestCase):
    def test_ficha_de_linea_dice_pasando_hasta_confirmar(self):
        ahora = 9 * H + 240                                  # 9:04: la parada 2 (9:02) quedó atrás hace 2 min
        d = ln.detalle(red_con_gps(confirmado_hasta=1), 'dbus', '5', ahora)
        prox = next(p for p in d['sentidos'][0]['paradas'] if p['id'] == 'dbus:2')['proximas']
        self.assertEqual((prox[0]['viaje'], prox[0]['pasando']), ('ida9', True))
        d = ln.detalle(red_con_gps(confirmado_hasta=2), 'dbus', '5', ahora)
        prox = next(p for p in d['sentidos'][0]['paradas'] if p['id'] == 'dbus:2')['proximas']
        self.assertNotIn('ida9', [x['viaje'] for x in prox], 'confirmado por GPS: ya no se enseña')

    def test_tarjeta_de_parada_igual(self):
        ahora = 9 * H + 240
        grupos = paradas_mapa.salidas(red_con_gps(confirmado_hasta=1), 'dbus:2', ahora)
        pasos = next(g for g in grupos if g['linea'] == '5' and g['destino'] == 'Benta Berri')['pasos']
        self.assertTrue(pasos[0]['pasando'])


class TestConfirmadas(unittest.TestCase):
    def test_aplicar_marca_hasta_donde_llego_el_gps(self):
        r = red()
        r['fecha'] = '2026-12-08'
        prevs = {'dbus': {'ida9': {'retraso_s': 0, 'origen': 'GPS', 'pasadas': ['0', '1']}}}
        nueva = previsto.aplicar(r, prevs, datetime(2026, 12, 8, 8, 0, tzinfo=timezone.utc))
        v = next(v for p in nueva['patrones'] for v in p['viajes'] if v['id'] == 'ida9' and p['linea'] == '5'
                 and p['paradas'][0] == 'dbus:0')
        self.assertEqual(v['confirmado_hasta'], 1)
        sin = next(v for p in nueva['patrones'] for v in p['viajes'] if v['id'] == 'ida8')
        self.assertNotIn('confirmado_hasta', sin, 'sin previsión con GPS: sin marca (reglas de siempre)')


if __name__ == '__main__':
    unittest.main()
