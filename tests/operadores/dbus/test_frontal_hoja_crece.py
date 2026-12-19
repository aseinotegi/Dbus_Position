"""#431: con la hoja crecida (una opción abierta a 360×640), el viaje sigue entero encima de la hoja.

`encuadreviaje.js` dejaba 30 px de holgura arriba y abajo y, si no quedaban 160 px para el viaje, recortaba el margen de abajo a
160 px: el encuadre se metía bajo la hoja y el destino quedaba tapado (humo `¿a dónde vas?`, 360×640). Se ejecuta
`margenesVerticales` de verdad en Node con las medidas de Chromium (mapa de 696 px: 640 más los 56 de la cabecera, que lo solapa).
"""

import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

FRONTAL = Path(__file__).resolve().parents[3] / 'operadores' / 'dbus' / 'frontend'

HARNES = r"""
const m = await import(process.argv[2] + '/encuadreviaje.js');
// Sin la función (antes del arreglo), los márgenes que salían
const viejo = (alto, t) => { const arriba = t.arriba + 30; let abajo = t.abajo + 30;
  if (alto - arriba - abajo < 160) abajo = Math.min(alto * 0.3, 160);
  return { arriba, abajo }; };
const margenes = m.margenesVerticales || viejo;
console.log(JSON.stringify({
  crecida: margenes(696, { arriba: 94, abajo: 416 }),
  arriba: margenes(696, { arriba: 94, abajo: 500 }),
}));
"""


class TestHojaCrecida(unittest.TestCase):
    _salida = None

    @property
    def s(self):
        if TestHojaCrecida._salida is None:
            node = shutil.which('node')
            self.assertIsNotNone(node, 'hace falta Node (la CI de GitHub lo trae)')
            with tempfile.TemporaryDirectory() as d:
                guion = Path(d) / 'hoja.mjs'
                guion.write_text(HARNES, encoding='utf-8')
                r = subprocess.run([node, str(guion), str(FRONTAL)], capture_output=True, text=True, timeout=60, check=False)
            self.assertEqual(r.returncode, 0, r.stderr[-2000:])
            TestHojaCrecida._salida = json.loads(r.stdout.strip().splitlines()[-1])
        return TestHojaCrecida._salida

    def test_con_la_hoja_crecida_el_viaje_no_se_mete_debajo(self):
        g = self.s['crecida']
        self.assertGreaterEqual(g['abajo'], 416, f'el encuadre acaba encima de la hoja, no debajo ({g})')
        self.assertGreaterEqual(g['arriba'], 94, f'ni bajo la cabecera ({g})')
        self.assertGreaterEqual(696 - g['arriba'] - g['abajo'], 160, f'encogiendo la holgura, quedan 160 px para el viaje ({g})')

    def test_sin_sitio_la_holgura_encoge_pero_no_pasa_de_la_hoja(self):
        # Con un aviso largo la hoja sube más y quedan 102 px: el viaje se queda en ellos (alejando un zoom si hace falta) y la hoja
        # no se baja por eso, que las opciones van primero (#387, humo «opciones primero»)
        g = self.s['arriba']
        self.assertGreaterEqual(g['abajo'], 500, f'tampoco aquí se mete bajo la hoja ({g})')
        self.assertEqual(696 - g['arriba'] - g['abajo'], 102 - 16, f'holgura mínima de 8 px arriba y abajo ({g})')


if __name__ == '__main__':
    unittest.main()
