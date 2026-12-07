"""Medición diaria de «ha pasado» antes de tiempo (``prediccion.evaluacion_pasos``)."""

import unittest

from operadores.dbus.backend.prediccion.evaluacion_pasos import Histograma


class TestHistograma(unittest.TestCase):
    def test_resumen(self):
        h = Histograma()
        for x in [-200, -60, -10, 20, 180, 190, 200, 210, 220, 230]:
            h.add(x)
        r = h.resumen()
        self.assertEqual(r['n'], 10)
        self.assertEqual(r['antes_30s'], 0.2, 'dos de diez, 30 s o más antes')
        self.assertEqual(r['antes_2min'], 0.1)
        self.assertEqual(r['mediana_s'], 180)

    def test_valores_extremos_acotados(self):
        h = Histograma()
        h.add(99999)
        h.add(-99999)
        self.assertEqual((h.q(0), h.q(1)), (-3600, 3600))


if __name__ == '__main__':
    unittest.main()
