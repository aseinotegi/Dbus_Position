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

    def test_en_mapa_no_hay_hoja_de_vehiculos_salvo_en_diagnostico(self):
        # 7/12/2026: el recuento «107 autobuses · 11 con posición antigua» es un dato interno; el mapa, a pantalla completa
        self.assertRegex(self.css, r'body\[data-vista="mapa"\]:not\(\.diag\) \.hoja-buses\s*\{\s*display: none')
        js = (FRONTAL / 'app.js').read_text(encoding='utf-8')
        self.assertIn("document.body.dataset.vista = 'mapa';", js.split('function ')[0], 'la vista inicial debe ser Mapa')


class TestPagina(unittest.TestCase):
    def test_sin_boton_usar_mi_ubicacion(self):
        # 7/12/2026: la ubicación se pide al empezar; Cerca sin ella solo muestra una nota, sin botón que ocupe pantalla
        html = (FRONTAL / 'index.html').read_text(encoding='utf-8')
        js = (FRONTAL / 'app.js').read_text(encoding='utf-8')
        self.assertNotIn('usar-ubicacion', html + js)
        self.assertNotIn("abrirVista('cerca'); pedirUbicacion", js, '⌖ solo centra el mapa, no abre Cerca')

    def test_transportes_en_la_cabecera_y_sin_boton_de_toda_la_zona(self):
        # 7/12/2026: el icono de capas no se entendía como «qué transportes ver»; va en la cabecera con lo elegido
        html = (FRONTAL / 'index.html').read_text(encoding='utf-8')
        cabecera = html.split('<header class="cabecera">')[1].split('</header>')[0]
        self.assertIn('id="btn-operadores"', cabecera)
        self.assertNotIn('btn-norte', html)


if __name__ == '__main__':
    unittest.main()
