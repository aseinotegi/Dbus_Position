"""Peticiones HTTP por trozos para el fondo de mapa (``plataforma.comun.rangos``)."""

import unittest

from plataforma.comun import rangos

TAM = 22_337_180            # tamaño real del fondo de Gipuzkoa del 2/12/2026


class TestRangos(unittest.TestCase):
    def test_formas_validas(self):
        self.assertIsNone(rangos.parsear(None, TAM))
        self.assertIsNone(rangos.parsear('', TAM))
        self.assertEqual(rangos.parsear('bytes=0-126', TAM), (0, 126))           # cabecera PMTiles
        self.assertEqual(rangos.parsear('bytes=100-', 1000), (100, 999))
        self.assertEqual(rangos.parsear('bytes=-100', 1000), (900, 999))         # los últimos 100
        self.assertEqual(rangos.parsear('bytes=900-5000', 1000), (900, 999))     # el final se recorta

    def test_formas_invalidas(self):
        for malo in ('bytes=5-1', 'bytes=1000-', 'bytes=-0', 'bytes=-', 'items=0-1', 'bytes=0-1,5-9', 'bytes=a-b'):
            with self.subTest(malo=malo):
                self.assertEqual(rangos.parsear(malo, 1000), 'invalido')
        self.assertEqual(rangos.parsear('bytes=0-1', 0), 'invalido')             # fichero vacío

    def test_trozo_maximo(self):
        self.assertEqual(rangos.parsear(f'bytes=0-{rangos.MAX_TROZO - 1}', TAM), (0, rangos.MAX_TROZO - 1))
        self.assertEqual(rangos.parsear(f'bytes=0-{rangos.MAX_TROZO}', TAM), 'invalido')


if __name__ == '__main__':
    unittest.main()
