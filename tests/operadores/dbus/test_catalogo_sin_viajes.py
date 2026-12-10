"""El catálogo de líneas del mapa marca las rutas del GTFS que no tienen ningún viaje (B5, B7, B11–B14, #111)."""

import unittest

from operadores.dbus.backend.mapa.servidor import catalogo_lineas


class Gtfs:
    disponible = True
    resumen = {'rutas': {'1': {'corto': 'B1', 'largo': 'x'}, '2': {'corto': 'B5', 'largo': 'y'}},
               'viajes': {'t1': ['1', '', '', '', '1805']}}


class TestCatalogo(unittest.TestCase):
    def test_marca_rutas_sin_viajes(self):
        por = {c['linea']: c for c in catalogo_lineas(Gtfs, ())}
        self.assertFalse(por['B1']['sin_viajes'])
        self.assertTrue(por['B5']['sin_viajes'])


if __name__ == '__main__':
    unittest.main()
