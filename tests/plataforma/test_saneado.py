"""Saneado de trazados con saltos (#220): el desvío por la vía vieja que acaba en un salto se quita, lo demás no.

Trenes (#240): tampoco quedan espuelas (la de Amara: salto de 130–160 m a la playa de vías vieja y vuelta) ni
quiebros (Herrera); un tren estimado no retrocede entre dos refrescos del mapa. Un autobús conserva su vuelta."""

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



# --- Trenes (#240): en metros sobre una vía recta hacia el este (x) con la vía vieja al lado (y > 0) ---
KX = 111320 * math.cos(math.radians(LAT))
KY = 110574
REFRESCO_S = 30
VELOCIDAD_MS = 12


def ll(x, y=0.0):
    return [round(LAT + y / KY, 6), round(-1.98 + x / KX, 6)]


def recta(x0, x1, paso=40):
    return [ll(x) for x in range(x0, x1, paso)] + [ll(x1)]


def espuela_tras_la_estacion():
    """Como E1→Pasaia en Amara: llega a la estación (x=0), salta 130 m atrás y al lado a la playa de vías vieja y
    vuelve por una vía paralela (y=55) que se junta con la buena 260 m más adelante."""
    return (recta(-1000, 0) + [ll(-110, 70)] + [ll(x, 55) for x in range(-100, 101, 40)]
            + [ll(140, 40), ll(180, 25), ll(220, 10)] + recta(260, 1000))


def espuela_antes_de_la_estacion():
    """Como T1→Lasarte en Amara: llega por la vía paralela, se pasa 110 m de la estación y salta atrás a ella."""
    return (recta(-1000, -300) + [ll(-260, 10), ll(-220, 25), ll(-180, 40)]
            + [ll(x, 55) for x in range(-140, 111, 40)] + [ll(0)] + recta(40, 1000))


def quiebros():
    """Como Herrera: dos puntos que van 20 m hacia atrás."""
    return recta(-1000, 0) + [ll(80), ll(60), ll(120), ll(100)] + recta(160, 1000)


def con_tunel_viejo_y_espuela():
    """Las dos cosas de E1→Pasaia: el túnel viejo de Lugaritz (1,1 km al norte y salto atrás) y la espuela de Amara."""
    tunel = [ll(-2000, y) for y in range(50, 1101, 50)]
    return recta(-3000, -2000) + tunel + recta(-2000, -1040) + espuela_tras_la_estacion()


ESTACIONES_TREN = [(LAT, round(-1.98 + x / KX, 6)) for x in (-1000, 0, 1000)]


def sanear_red(puntos, estaciones, modo):
    """Sanea como la red del día: ``red.sanear_trazados`` con un patrón de ese modo."""
    from plataforma.red_multimodal import red
    paradas = {f'p{i}': {'lat': la, 'lon': lo} for i, (la, lo) in enumerate(estaciones)}
    trazados = {'op:t': puntos}
    red.sanear_trazados(trazados, [{'trazado': 'op:t', 'paradas': list(paradas), 'modo': modo}], paradas)
    return trazados['op:t']


def x_de(p):
    return (p[1] + 1.98) * KX


def posiciones_en_refrescos(puntos, estaciones):
    """Posición estimada (``vehiculos``) de un tren a 12 m/s, refrescada cada 30 s desde cualquier instante."""
    from plataforma.planificador.vehiculos import Geometria
    g = Geometria(puntos, estaciones)
    paso = REFRESCO_S * VELOCIDAD_MS
    return [[g.punto(d0 + k * paso) for k in range(int(g.acum[-1] // paso) + 1)] for d0 in range(0, paso, 20)]


class TestTrenSinVueltas(unittest.TestCase):
    def assert_avanza(self, puntos):
        atras = [round(x_de(a) - x_de(b)) for a, b in zip(puntos, puntos[1:]) if x_de(b) < x_de(a) - 5]
        self.assertEqual(atras, [], 'el trazado va hacia atrás (m)')
        for serie in posiciones_en_refrescos(puntos, ESTACIONES_TREN):
            retroceso = max(x_de(a) - x_de(b) for a, b in zip(serie, serie[1:]))
            self.assertLessEqual(retroceso, 5, f'el tren retrocede {retroceso:.0f} m entre dos refrescos')

    def assert_estacion_en_la_via(self, puntos):
        from plataforma.red_multimodal.saneado import _distancia, _plano
        xy, kx, lat0, lon0 = _plano(puntos)
        for la, lo in ESTACIONES_TREN:
            e = ((lo - lon0) * kx, (la - lat0) * 110574.0)
            self.assertLess(_distancia(e, xy, list(range(len(xy)))), 5)

    def test_espuela_tras_la_estacion(self):
        t = sanear_red(espuela_tras_la_estacion(), ESTACIONES_TREN, 'tren')
        self.assert_avanza(t)
        self.assert_estacion_en_la_via(t)

    def test_espuela_antes_de_la_estacion(self):
        t = sanear_red(espuela_antes_de_la_estacion(), ESTACIONES_TREN, 'tren')
        self.assert_avanza(t)
        self.assert_estacion_en_la_via(t)

    def test_quiebros(self):
        self.assert_avanza(sanear_red(quiebros(), ESTACIONES_TREN, 'tren'))

    def test_tunel_viejo_y_espuela_sin_saltos_atras(self):
        t = sanear_red(con_tunel_viejo_y_espuela(), ESTACIONES_TREN, 'tren')
        saltos = [round(x_de(a) - x_de(b)) for a, b in zip(t, t[1:]) if x_de(a) - x_de(b) > 200]
        self.assertEqual(saltos, [], 'salto atrás de más de 200 m')
        self.assertEqual(lejos_de_la_via([p for p in t if x_de(p) < -1100]), [], 'sigue el túnel viejo')
        self.assert_avanza(t)


class TestVueltasQueSeConservan(unittest.TestCase):
    def test_autobus_conserva_su_vuelta(self):
        # Un autobús sí puede ir y volver por la misma calle (una rotonda, un fondo de saco): no se toca
        t = espuela_tras_la_estacion()
        self.assertEqual(sanear_red(t, ESTACIONES_TREN, 'bus'), t)
        self.assertEqual(sanear_red(quiebros(), ESTACIONES_TREN, 'bus'), quiebros())

    def test_estacion_en_la_espuela_la_conserva(self):
        t = espuela_tras_la_estacion()
        self.assertEqual(sanear_red(t, ESTACIONES_TREN + [tuple(ll(-110, 70))], 'tren'), t)

    def test_herradura_con_estaciones_igual(self):
        # Como Ermua: la vía da media vuelta en una curva amplia (radio 150 m); no hay ningún quiebro que quitar
        curva = [ll(150 * math.sin(math.radians(a)), 150 - 150 * math.cos(math.radians(a))) for a in range(0, 181, 15)]
        t = recta(-1000, 0) + curva[1:] + [ll(x, 300) for x in range(-40, -1001, -40)]
        estaciones = [(LAT, -1.98 - 1000 / KX), tuple(ll(150, 150)), tuple(ll(-1000, 300))]
        self.assertEqual(sanear_red(t, estaciones, 'tren'), t)

    def test_trazado_compartido_con_autobus_no_se_toca(self):
        from plataforma.red_multimodal import red
        t = espuela_tras_la_estacion()
        paradas = {f'p{i}': {'lat': la, 'lon': lo} for i, (la, lo) in enumerate(ESTACIONES_TREN)}
        trazados = {'op:t': t}
        red.sanear_trazados(trazados, [{'trazado': 'op:t', 'paradas': list(paradas), 'modo': m}
                                       for m in ('tren', 'bus')], paradas)
        self.assertEqual(trazados['op:t'], t)


if __name__ == '__main__':
    unittest.main()
