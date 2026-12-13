"""Saneado de trazados con saltos (#220): el desvío por la vía vieja que acaba en un salto se quita, lo demás no."""

import math
import unittest

LAT = 43.31
PASO_LON = 0.0005                     # ~40 m hacia el este
PASO_LAT = 0.0005                     # ~55 m hacia el norte


def sanear(puntos, estaciones=()):
    from plataforma.red_multimodal import saneado
    return saneado.sanear(puntos, estaciones)


def metros(a, b):
    return math.hypot((a[1] - b[1]) * 111320 * math.cos(math.radians(LAT)), (a[0] - b[0]) * 110574)


def este(lon0, lon1):
    n = round((lon1 - lon0) / PASO_LON)
    return [[LAT, round(lon0 + k * PASO_LON, 6)] for k in range(n + 1)]


def con_salto_atras():
    """Vía hacia el este; en -1.98 el trazado se va 1,1 km al norte por la vía vieja, salta atrás y sigue al este
    (como el túnel de Aiete en Lugaritz→Bentaberri)."""
    vieja = [[round(LAT + k * PASO_LAT, 6), -1.98] for k in range(1, 21)]
    return este(-1.99, -1.98) + vieja + este(-1.98, -1.97)


ESTACIONES = [(LAT, -1.99), (LAT, -1.985), (LAT, -1.975), (LAT, -1.97)]


def lejos_de_la_via(puntos):
    return [p for p in puntos if abs(p[0] - LAT) > 1e-6]


def largo(puntos):
    return sum(metros(a, b) for a, b in zip(puntos, puntos[1:]))


class TestSaltos(unittest.TestCase):
    def test_salto_atras_quita_el_desvio(self):
        t = sanear(con_salto_atras(), ESTACIONES)
        self.assertEqual(lejos_de_la_via(t), [], 'el tramo de vía vieja sigue en el trazado')
        self.assertLess(largo(t), 1.05 * metros(t[0], t[-1]))
        self.assertEqual((t[0], t[-1]), ([LAT, -1.99], [LAT, -1.97]))

    def test_salto_adelante_en_sentido_contrario(self):
        # El mismo trazado al revés: salta al principio de la vía vieja, la recorre y vuelve a donde saltó
        t = sanear(con_salto_atras()[::-1], ESTACIONES[::-1])
        self.assertEqual(lejos_de_la_via(t), [])
        self.assertLess(largo(t), 1.05 * metros(t[0], t[-1]))

    def test_sin_estaciones_tambien(self):
        self.assertEqual(lejos_de_la_via(sanear(con_salto_atras())), [])


class TestNoToca(unittest.TestCase):
    def test_trazado_limpio_igual(self):
        t = este(-1.99, -1.97)
        self.assertEqual(sanear(t, ESTACIONES), t)

    def test_hueco_sin_vuelta_atras(self):
        # Le faltan puntos (un segmento de 1,6 km en línea recta) pero no vuelve atrás: no hay desvío que quitar
        t = este(-1.99, -1.985) + este(-1.965, -1.96)
        self.assertEqual(sanear(t, [(LAT, -1.99), (LAT, -1.96)]), t)

    def test_circular_con_cierre_largo_conserva_la_vuelta(self):
        # Una circular cuyo último segmento (1 km) vuelve al origen: las estaciones están en la vuelta
        norte = [[round(LAT + k * PASO_LAT, 6), -1.97] for k in range(1, 21)]
        oeste = [[norte[-1][0], round(-1.97 - k * PASO_LON, 6)] for k in range(1, 21)]
        t = este(-1.99, -1.97) + norte + oeste + [[LAT, -1.99]]
        estaciones = [(LAT, -1.99), (LAT, -1.97), (norte[-1][0], -1.97), (norte[-1][0], -1.98)]
        self.assertEqual(sanear(t, estaciones), t)

    def test_estacion_en_el_desvio_lo_conserva(self):
        # Si una línea para en la vía «vieja», ese tramo no es un desvío: se conserva
        t = con_salto_atras()
        arriba = (round(LAT + 20 * PASO_LAT, 6), -1.98)
        self.assertEqual(sanear(t, ESTACIONES + [arriba]), t)

    def test_cortos(self):
        self.assertEqual(sanear([[LAT, -1.99]]), [[LAT, -1.99]])
        self.assertEqual(sanear([[LAT, -1.99], [LAT, -1.90]]), [[LAT, -1.99], [LAT, -1.90]])


if __name__ == '__main__':
    unittest.main()
