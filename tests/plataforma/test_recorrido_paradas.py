"""Dónde queda cada parada sobre su trazado (Recorrido.__init__, #326).

Se elegía, entre las proyecciones a ≤ 40 m, la de menos metros: con un punto del trazado cada 20–35 m, el final de un
tramo anterior, hasta 40 m antes de la parada (en Dbus el 26 % de las paradas a más de 30 m). El bus se dibujaba
esperando antes de la marca y la zona de la parada de la medida se desplazaba con él.
"""

import unittest

from plataforma.comun.geo import haversine_m
from plataforma.red_de_transporte.recorrido import Recorrido

LAT, LON0 = 43.31, -1.99
GRADO_M = haversine_m(LAT, LON0, LAT, LON0 + 1.0)          # metros por grado de longitud a esta latitud
NORTE_M = haversine_m(LAT, LON0, LAT + 1.0, LON0)


def punto(x, y=0.0):
    """(lat, lon) a ``x`` m al este y ``y`` m al norte del origen."""
    return (LAT + y / NORTE_M, LON0 + x / GRADO_M)


def parada(x, y=0.0):
    la, lo = punto(x, y)
    return {'lat': la, 'lon': lo}


class TestRecta(unittest.TestCase):
    def test_en_una_recta_con_un_punto_cada_20_m_la_parada_queda_donde_esta(self):
        puntos = [punto(x) for x in range(0, 501, 20)]
        rec = Recorrido(puntos, [('A', parada(250, 4)), ('B', parada(410, -3))])
        self.assertAlmostEqual(rec.posicion_parada('A'), 250, delta=1, msg='no 219,8 m (el final de un tramo anterior)')
        self.assertAlmostEqual(rec.posicion_parada('B'), 410, delta=1)

    def test_con_puntos_cada_35_m_tampoco_se_adelanta(self):
        puntos = [punto(x) for x in range(0, 701, 35)]
        rec = Recorrido(puntos, [('A', parada(330, 5))])
        self.assertAlmostEqual(rec.posicion_parada('A'), 330, delta=1)


class TestDosPasadas(unittest.TestCase):
    def test_ida_y_vuelta_por_la_misma_calle_cada_parada_en_su_pasada(self):
        # Este hasta 600 m y vuelta por la acera de enfrente (6 m al norte): las paradas de la vuelta no se
        # sitúan en la ida aunque estén a pocos metros de ella
        ida = [punto(x) for x in range(0, 601, 20)]
        vuelta = [punto(x, 6) for x in range(600, -1, -20)]
        rec = Recorrido(ida + vuelta, [('A', parada(210, -3)), ('B', parada(450, -3)),
                                       ('C', parada(330, 9)), ('D', parada(90, 9))])
        largo_ida = 600
        self.assertAlmostEqual(rec.posicion_parada('A'), 210, delta=1)
        self.assertAlmostEqual(rec.posicion_parada('B'), 450, delta=1)
        self.assertAlmostEqual(rec.posicion_parada('C'), largo_ida + 6 + (600 - 330), delta=1)
        self.assertAlmostEqual(rec.posicion_parada('D'), largo_ida + 6 + (600 - 90), delta=1)

    def test_junto_al_giro_no_salta_a_la_vuelta(self):
        # Parada a 10 m del final de la calle, donde el bus da la vuelta y vuelve a pasar por delante: es la de ida
        ida = [punto(x) for x in range(0, 601, 20)]
        vuelta = [punto(x, 4) for x in range(600, -1, -20)]
        rec = Recorrido(ida + vuelta, [('A', parada(100)), ('Z', parada(590, 1))])
        self.assertAlmostEqual(rec.posicion_parada('Z'), 590, delta=1)

    def test_puntos_repetidos_en_el_trazado(self):
        puntos = [punto(x) for x in range(0, 241, 20)]
        puntos[6:6] = [punto(120)] * 2                         # el trazado repite un punto (tramos de largo cero)
        rec = Recorrido(puntos, [('A', parada(150, 3))])
        self.assertAlmostEqual(rec.posicion_parada('A'), 150, delta=1)


class TestSituarConParadaDeReferencia(unittest.TestCase):
    """``situar`` usa la parada de referencia del GPS como pista (así lo llaman el mapa, el tiempo real y los pasos
    por parada): entre las proyecciones a ≤ 60 m elige la más cercana a esa parada. Si la parada estaba 30 m antes
    de su sitio, el bus parado en ella también se situaba 30 m antes (revisor del PR #343)."""

    def setUp(self):
        puntos = [punto(x) for x in range(0, 1001, 20)]
        self.rec = Recorrido(puntos, [('A', parada(250)), ('B', parada(500)), ('C', parada(750))])

    def test_un_gps_en_la_parada_de_referencia_queda_en_la_parada(self):
        la, lo = punto(250)
        self.assertAlmostEqual(self.rec.situar(la, lo, 'A')[0], 250, delta=1, msg='no 220 m')
        la, lo = punto(495)
        self.assertAlmostEqual(self.rec.situar(la, lo, 'B')[0], 500, delta=1, msg='no 480 m')

    def test_sin_parada_de_referencia_el_gps_se_proyecta_donde_esta(self):
        la, lo = punto(300)
        self.assertAlmostEqual(self.rec.situar(la, lo)[0], 300, delta=1)


class TestOrden(unittest.TestCase):
    def test_el_ajuste_no_desordena_paradas_que_estaban_en_orden(self):
        # Horario y trazado que no cuadran (como 50 y 46 del trazado 350202 de Dbus): P va antes en el horario pero
        # está 10 m después en la calle. Antes quedaban las dos en el mismo punto; ahora no se cruzan
        puntos = [punto(x) for x in range(0, 601, 40)]
        rec = Recorrido(puntos, [('P', parada(330, 3)), ('Q', parada(320)), ('R', parada(500))])
        metros = [m for _s, m in rec.paradas]
        self.assertEqual(metros, sorted(metros), rec.paradas)
        self.assertEqual(rec.ajustadas_por_orden, 1)


if __name__ == '__main__':
    unittest.main()
