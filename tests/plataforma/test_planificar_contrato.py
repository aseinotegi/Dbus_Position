"""Contrato de planificar (#202) que ya se cumplía antes del arreglo: se conserva."""

import unittest
from datetime import timedelta

from tests.plataforma.test_planificar_madrugada import Base, H, patron, red_dia, viaje


class TestContratoMadrugada(Base):
    def setUp(self):
        super().setUp()
        self.sabado, self.domingo = self.hoy + timedelta(days=1), self.hoy + timedelta(days=2)
        self.s.redes[self.sabado] = red_dia(self.sabado, [patron('8', [viaje('d1', 8 * H)])])
        self.s.redes[self.domingo] = red_dia(self.domingo, [patron('B1', [viaje('n1', 5 * 60), viaje('n2', 5 * H)])])

    def test_domingo_a_la_01_sale_el_buho_de_la_noche_del_sabado(self):
        """Contrato: los dos modos de codificar el búho de la noche del sábado salen el domingo a la 01:00. Dbus lo
        pone en el servicio del domingo (01:10); otros, en el del sábado a las 25:20, que la red del domingo trae
        como ``@ayer`` a las 01:20."""
        for linea, viaje_ in (('B1', viaje('n3', H + 600)), ('B2', viaje('s1@ayer', H + 1200))):
            with self.subTest(linea=linea):
                self.s.redes[self.domingo] = red_dia(self.domingo, [patron(linea, [viaje_])])
                self.s.planes.pop(self.domingo, None)
                r = self.planificar(self.domingo, '01:00')
                self.assertEqual(r.status_code, 200, r.text)
                self.assertIn([(linea, f'01:{viaje_["salidas"][0] % 3600 // 60:02d}')], self.lineas(r))

    def test_de_dia_no_se_mezcla_el_dia_siguiente(self):
        r = self.planificar(self.sabado, '07:30')
        self.assertEqual(self.lineas(r), [[('8', '08:00')]])


if __name__ == '__main__':
    unittest.main()
