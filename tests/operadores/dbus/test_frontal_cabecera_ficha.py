"""Propuestas del probador de #412 y de #418.

- La ventana de una parada en el ordenador: al bajar por sus filas, el nombre salía por arriba y la ✕ (44 px) quedaba sobre las filas,
  tapando la flecha de la última. La cabecera (nombre y ★) se queda fija arriba. Lo comprueba de verdad el humo
  (`comprobar_ficha_suelta_cabe`, a 1280×720, 1280×800 y 900×700); aquí, que la regla existe y es la de la parada suelta.
- La leyenda de los trenes: las muestras eran un rectángulo negro relleno (GPS) y uno blanco (estimada). Ahora son placas pequeñas en
  gris neutro, lisa y discontinua, como las del mapa.
"""

import re
import unittest
from pathlib import Path

CSS = (Path(__file__).resolve().parents[3] / 'operadores' / 'dbus' / 'frontend' / 'estilo.css').read_text(encoding='utf-8')


def reglas(selector_contiene):
    """Cuerpos de las reglas de estilo.css cuyo selector contiene todos los trozos dados (sin comentarios)."""
    css = re.sub(r'/\*.*?\*/', '', CSS, flags=re.S)
    return [cuerpo for sel, cuerpo in re.findall(r'([^{}]+)\{([^{}]*)\}', css) if all(t in sel for t in selector_contiene)]


class TestCabeceraFijaYMuestras(unittest.TestCase):
    def test_la_cabecera_de_la_ventana_de_una_parada_se_queda_arriba_al_bajar(self):
        fijas = [c for c in reglas(['.popup-parada', '.parada-card', 'h3']) if re.search(r'position:\s*sticky', c)]
        self.assertTrue(fijas, 'la cabecera (nombre y ★) de la ventana de una parada, fija al desplazar')
        self.assertTrue(any(re.search(r'top:\s*0', c) and 'background' in c for c in fijas),
                        'arriba del todo y con fondo: las filas pasan por debajo, no se ven a través')

    def test_la_cabecera_solo_es_fija_cuando_la_ventana_desplaza(self):
        # Probador de #426: en una parada de 4 líneas (sin desplazamiento) el `sticky` se medía contra el mapa y el nombre bajaba al
        # final de la ventana, tapando la última fila. Solo con `leaflet-popup-scrolled` (o con el tope de la ficha con bus)
        fijas = [sel for sel, cuerpo in re.findall(r'([^{}]+)\{([^{}]*)\}', re.sub(r'/\*.*?\*/', '', CSS, flags=re.S))
                 if 'h3' in sel and '.parada-card' in sel and re.search(r'position:\s*sticky', cuerpo)]
        self.assertTrue(fijas, 'hay cabecera fija')
        for sel in fijas:
            self.assertIn('leaflet-popup-scrolled', sel, f'la cabecera fija, solo en la ventana que desplaza: {sel.strip()}')

    def test_la_fila_con_el_foco_no_queda_bajo_la_cabecera_fija(self):
        # Revisor de #426 (WCAG 2.4.11): al subir con Shift+Tab, el navegador dejaba la fila enfocada entera bajo el nombre y la ★.
        # Un `sticky` lleva su `scroll-padding` en el contenedor que desplaza; el humo lo recorre con el teclado
        huecos = [c for c in reglas(['.popup-parada', '.leaflet-popup-content']) if re.search(r'scroll-padding-top:\s*[1-9]', c)]
        self.assertTrue(huecos, 'el contenido de la ventana reserva arriba el alto de la cabecera fija al desplazar')

    def test_la_x_queda_por_encima_de_la_cabecera_fija(self):
        # Probador del conjunto #426+#428: con la cabecera fija (z-index 2), su fondo tapaba la mitad izquierda de la ✕ y se veía «‹»
        fija = max((int(z) for c in reglas(['.parada-card', 'h3']) if 'sticky' in c for z in re.findall(r'z-index:\s*(\d+)', c)), default=None)
        self.assertIsNotNone(fija, 'hay cabecera fija, con su z-index')
        cierre = [int(z) for c in reglas(['.popup-parada', 'leaflet-popup-close-button']) for z in re.findall(r'z-index:\s*(\d+)', c)]
        self.assertTrue(cierre and max(cierre) > fija, f'la ✕ de la ventana, por encima de la cabecera fija (z-index {fija})')

    def test_las_muestras_de_la_leyenda_son_placas_grises_lisa_y_discontinua(self):
        base = ' '.join(reglas(['.ley-muestra'])).lower()
        self.assertNotIn('#1b1d1f', base, 'sin el rectángulo negro relleno')
        self.assertIn('#6b7280', base, 'gris neutro')
        estimada = ' '.join(c for c in reglas(['.ley-muestra.estimada'])).lower()
        self.assertIn('dashed', estimada, 'la estimada, discontinua')
        self.assertNotIn('background: #fff', estimada, 'la estimada también es una placa gris, no un hueco blanco')


if __name__ == '__main__':
    unittest.main()
