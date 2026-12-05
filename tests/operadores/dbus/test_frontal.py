"""Comprobaciones del frontal del mapa que no necesitan navegador."""

import re
import unittest
from pathlib import Path

FRONTAL = Path(__file__).resolve().parents[3] / 'operadores' / 'dbus' / 'frontend'


class TestEstilo(unittest.TestCase):
    def setUp(self):
        self.css = re.sub(r'/\*.*?\*/', '', (FRONTAL / 'estilo.css').read_text(encoding='utf-8'), flags=re.S)

    def test_llaves_equilibradas_y_sin_declaraciones_huerfanas(self):
        # Regresión 5/12/2026: al retirar un bloque quedaron un selector sin cuerpo y declaraciones sueltas; el
        # navegador descartaba la regla que oculta el panel de tus líneas en Cerca y tapaba «Usar mi ubicación»
        profundidad = 0
        for n, linea in enumerate(self.css.splitlines(), 1):
            for c in linea:
                profundidad += (c == '{') - (c == '}')
                self.assertGreaterEqual(profundidad, 0, f'cierre de más en la línea {n}')
        self.assertEqual(profundidad, 0)
        self.assertNotRegex(self.css, r',\s*\n\s*\n', 'lista de selectores sin cuerpo')

    def test_el_panel_de_tus_lineas_no_tapa_lineas_ni_cerca(self):
        self.assertRegex(self.css, r'body\[data-vista="lineas"\] \.favoritas-mapa, body\[data-vista="cerca"\] \.favoritas-mapa\s*\{\s*display: none')


if __name__ == '__main__':
    unittest.main()
