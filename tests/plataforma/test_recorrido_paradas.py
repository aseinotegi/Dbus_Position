"""Dónde queda cada parada sobre su trazado (Recorrido.__init__, #326, #343).

Se elegía, entre las proyecciones a ≤ 40 m, la de menos metros: con un punto del trazado cada 20–35 m, el final de un
tramo anterior, hasta 40 m antes de la parada (en Dbus el 26 % de las paradas a más de 30 m). El bus se dibujaba
esperando antes de la marca y la zona de la parada de la medida se desplazaba con él.

Moverla para todo retrasaba la llegada de producción (C) unos 2 s de media y no pasaba la guarda LL-ANTES. Por eso hay
dos posiciones: ``marcas`` (la marca real, para dibujar) y ``paradas`` (la de siempre, referencia de la llegada, de
«ya ha pasado», de la pista de ``situar``, de los pasos y de los tramos), que no cambia.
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


def marca(rec, stop_id):
    """Metros de la marca de la parada (``Recorrido.posicion_marca``)."""
    return Recorrido.posicion_marca(rec, stop_id)


class TestRecta(unittest.TestCase):
    def test_en_una_recta_con_un_punto_cada_20_m_la_parada_queda_donde_esta(self):
        puntos = [punto(x) for x in range(0, 501, 20)]
        rec = Recorrido(puntos, [('A', parada(250, 4)), ('B', parada(410, -3))])
        self.assertAlmostEqual(marca(rec, 'A'), 250, delta=1, msg='no 219,8 m (el final de un tramo anterior)')
        self.assertAlmostEqual(marca(rec, 'B'), 410, delta=1)

    def test_con_puntos_cada_35_m_tampoco_se_adelanta(self):
        puntos = [punto(x) for x in range(0, 701, 35)]
        rec = Recorrido(puntos, [('A', parada(330, 5))])
        self.assertAlmostEqual(marca(rec, 'A'), 330, delta=1)


class TestDosPasadas(unittest.TestCase):
    def test_ida_y_vuelta_por_la_misma_calle_cada_parada_en_su_pasada(self):
        # Este hasta 600 m y vuelta por la acera de enfrente (6 m al norte): las paradas de la vuelta no se
        # sitúan en la ida aunque estén a pocos metros de ella
        ida = [punto(x) for x in range(0, 601, 20)]
        vuelta = [punto(x, 6) for x in range(600, -1, -20)]
        rec = Recorrido(ida + vuelta, [('A', parada(210, -3)), ('B', parada(450, -3)),
                                       ('C', parada(330, 9)), ('D', parada(90, 9))])
        largo_ida = 600
        self.assertAlmostEqual(marca(rec, 'A'), 210, delta=1)
        self.assertAlmostEqual(marca(rec, 'B'), 450, delta=1)
        self.assertAlmostEqual(marca(rec, 'C'), largo_ida + 6 + (600 - 330), delta=1)
        self.assertAlmostEqual(marca(rec, 'D'), largo_ida + 6 + (600 - 90), delta=1)

    def test_junto_al_giro_no_salta_a_la_vuelta(self):
        # Parada a 10 m del final de la calle, donde el bus da la vuelta y vuelve a pasar por delante: es la de ida
        ida = [punto(x) for x in range(0, 601, 20)]
        vuelta = [punto(x, 4) for x in range(600, -1, -20)]
        rec = Recorrido(ida + vuelta, [('A', parada(100)), ('Z', parada(590, 1))])
        self.assertAlmostEqual(marca(rec, 'Z'), 590, delta=1)

    def test_puntos_repetidos_en_el_trazado(self):
        puntos = [punto(x) for x in range(0, 241, 20)]
        puntos[6:6] = [punto(120)] * 2                         # el trazado repite un punto (tramos de largo cero)
        rec = Recorrido(puntos, [('A', parada(150, 3))])
        self.assertAlmostEqual(marca(rec, 'A'), 150, delta=1)


class TestLaLlegadaNoCambia(unittest.TestCase):
    """``paradas``, ``posicion_parada`` y ``situar`` dan lo mismo que antes de las marcas: la llegada de producción
    (C), «ya ha pasado» y los pasos por parada no se mueven ni un segundo. Valores de ``main`` (``ca4ba37``)."""

    def setUp(self):
        puntos = [punto(x) for x in range(0, 1001, 20)]
        self.rec = Recorrido(puntos, [('A', parada(250)), ('B', parada(500)), ('C', parada(750))])

    def test_la_parada_de_la_llegada_sigue_en_la_proyeccion_de_siempre(self):
        self.assertEqual([round(m, 1) for _s, m in self.rec.paradas], [220.0, 480.0, 720.0])
        self.assertAlmostEqual(self.rec.posicion_parada('B'), 480, delta=0.1)

    def test_la_marca_queda_donde_esta_la_parada(self):
        self.assertEqual([round(marca(self.rec, s), 1) for s in 'ABC'], [250.0, 500.0, 750.0])
        self.assertEqual([s for s, _m in self.rec.marcas], [s for s, _m in self.rec.paradas])

    def test_situar_con_parada_de_referencia_igual_que_antes(self):
        # La pista de ``situar`` es la parada de la llegada, no la marca (#344 sigue abierto aparte)
        for x, ref, esperado in ((250, 'A', 220), (495, 'B', 480), (300, 'B', 340), (300, 'A', 260)):
            la, lo = punto(x)
            self.assertAlmostEqual(self.rec.situar(la, lo, ref)[0], esperado, delta=0.1, msg=(x, ref))

    def test_sin_parada_de_referencia_el_gps_se_proyecta_donde_esta(self):
        la, lo = punto(300)
        self.assertAlmostEqual(self.rec.situar(la, lo)[0], 300, delta=1)

    def test_tramos_y_paradas_entre_con_la_parada_de_la_llegada(self):
        self.assertEqual(self.rec.tramo_de(230), 0)          # pasada la parada A de la llegada (220), aún antes de su marca
        self.assertEqual(self.rec.paradas_entre(0, 225), 1)


class TestOrden(unittest.TestCase):
    def test_el_ajuste_no_desordena_paradas_que_estaban_en_orden(self):
        # Horario y trazado que no cuadran (como 50 y 46 del trazado 350202 de Dbus): P va antes en el horario pero
        # está 10 m después en la calle. Antes quedaban las dos en el mismo punto; ahora no se cruzan
        puntos = [punto(x) for x in range(0, 601, 40)]
        rec = Recorrido(puntos, [('P', parada(330, 3)), ('Q', parada(320)), ('R', parada(500))])
        metros = [marca(rec, s) for s in 'PQR']
        self.assertEqual(metros, sorted(metros), rec.marcas)
        self.assertEqual(rec.ajustadas_por_orden, 1)


if __name__ == '__main__':
    unittest.main()
