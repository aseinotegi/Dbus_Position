"""#306 (WCAG 2.4.11, foco no tapado): al tabular con el teclado, el elemento con el foco no queda debajo de lo que flota encima
(cabecera, barra de pestañas, hojas, píldora del bus seguido). Lo mide el humo en el navegador con `elementFromPoint`, que respeta
el apilado (la geometría sola daba falsos positivos: la hoja queda detrás de Líneas). Aquí se comprueba que el humo lo hace en
cada pasada de lengua, con letra normal y grande, en todas las pantallas con contenido que se tabula."""

import re
import unittest
from pathlib import Path

HUMO = Path(__file__).resolve().parents[3] / 'operadores' / 'dbus' / 'frontend' / 'humo' / 'humo.py'


class TestFocoTapado306(unittest.TestCase):
    def setUp(self):
        self.humo = HUMO.read_text(encoding='utf-8')

    def test_el_humo_tabula_con_letra_normal_y_grande(self):
        self.assertIn('def comprobar_foco_tapado(', self.humo, 'el humo tiene el paso del foco tapado')
        self.assertRegex(self.humo, r'for grande in \(False, True\):[^\n]*\n\s+fallos \+= comprobar_foco_tapado\(nav, base, cache, a\.lengua, a\.ancho',
                         'se llama en cada pasada de lengua, con letra normal y grande')

    def test_mira_lo_que_hay_encima_de_verdad(self):
        self.assertIn('def comprobar_foco_tapado(', self.humo)
        js = self.humo[self.humo.index('JS_FOCO_TAPADO = '):self.humo.index('def comprobar_foco_tapado(')]
        self.assertIn('document.elementFromPoint(x, y)', js, 'respeta el apilado, no solo la geometría')
        for tapa in ('.cabecera', '.barra-pestanas', '#hoja-buses', '#hoja-parada', '#pildora-bus'):
            self.assertIn(tapa, js, tapa)

    def test_recorre_todas_las_pantallas(self):
        self.assertIn('def comprobar_foco_tapado(', self.humo)
        paso = self.humo[self.humo.index('def comprobar_foco_tapado('):]
        paso = paso[:paso.index('\ndef ')]
        pantallas = re.findall(r"tabular\((?:f)?'([^']+)'", paso)
        for p in ('Cerca (hoja {objetivo})', '¿A dónde vas?', 'Líneas', 'Ficha de línea', 'Favoritos', 'Información', 'Ficha de parada',
                  'Cerca siguiendo un bus'):
            self.assertIn(p, pantallas, p)
        self.assertIn("'/api/plan/lugares': {'lugares': ADV_DESTINOS}", paso, '«¿A dónde vas?» con sugerencias que tabular')


if __name__ == '__main__':
    unittest.main()
