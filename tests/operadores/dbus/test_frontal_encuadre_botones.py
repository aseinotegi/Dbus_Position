"""PR4 de #391: el viaje entero entre la cabecera y la hoja, también en euskera a 360 px sin ubicación.

Sin ubicación, arriba a la derecha va la píldora «Aktibatu kokapena» (x 172–350 a 360 px). Empieza en la mitad izquierda y
`encuadreviaje.js` la contaba como un botón de la izquierda: el margen izquierdo salía de 362 px en un mapa de 360, Leaflet no podía
encuadrar y la salida y el destino quedaban bajo la hoja (humos `¿a dónde vas?` y `a pie por la calle`, eu, 360 px, sin ubicación).
Se ejecuta `apartarBotones` de verdad en Node con las cajas medidas en Chromium.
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
// Sin la función (antes del arreglo), los márgenes que salían: el botón por su borde izquierdo, siempre de lado
const viejo = (caja, g, botones) => { let { arriba, abajo, izq, der } = g;
  for (const r of botones) { if (!r.width || r.bottom < caja.top + arriba || r.top > caja.bottom - abajo) continue;
    if (r.left > caja.left + caja.width / 2) der = Math.max(der, caja.right - r.left + 12); else izq = Math.max(izq, r.right - caja.left + 12); }
  return { arriba, abajo, izq, der }; };
const apartar = m.apartarBotones || viejo;
const caja = { top: 0, left: 0, right: 360, bottom: 800, width: 360, height: 800 };
const g = { arriba: 86, abajo: 325, izq: 30, der: 30 };
const pildoraEu = { left: 172, right: 350, top: 68, bottom: 112, width: 178, height: 44 };
const pildoraEs = { left: 182, right: 350, top: 68, bottom: 112, width: 168, height: 44 };
const info = { left: 313, right: 343, top: 126, bottom: 158, width: 30, height: 32 };
console.log(JSON.stringify({
  eu: apartar(caja, g, [pildoraEu, info]),
  es: apartar(caja, g, [pildoraEs, info]),
}));
"""


class TestEncuadreConBotones(unittest.TestCase):
    _salida = None

    @property
    def s(self):
        if TestEncuadreConBotones._salida is None:
            node = shutil.which('node')
            self.assertIsNotNone(node, 'hace falta Node (la CI de GitHub lo trae)')
            with tempfile.TemporaryDirectory() as d:
                guion = Path(d) / 'encuadre.mjs'
                guion.write_text(HARNES, encoding='utf-8')
                r = subprocess.run([node, str(guion), str(FRONTAL)], capture_output=True, text=True, timeout=60, check=False)
            self.assertEqual(r.returncode, 0, r.stderr[-2000:])
            TestEncuadreConBotones._salida = json.loads(r.stdout.strip().splitlines()[-1])
        return TestEncuadreConBotones._salida

    def test_la_pildora_en_euskera_no_se_come_el_ancho_del_mapa(self):
        eu = self.s['eu']
        self.assertLessEqual(eu['izq'] + eu['der'], 360 - 160, f'queda sitio a lo ancho para el viaje ({eu})')
        self.assertGreaterEqual(eu['arriba'], 112 + 12, f'el viaje empieza bajo la píldora, no detrás ({eu})')

    def test_en_castellano_tampoco_estrecha_el_viaje(self):
        # «Activar ubicación» (x 182–350) contaba como botón de la derecha: 190 px de margen, la mitad del mapa para el viaje
        es = self.s['es']
        self.assertLessEqual(es['izq'] + es['der'], 360 - 160, f'queda sitio a lo ancho para el viaje ({es})')
        self.assertGreaterEqual(es['arriba'], 112 + 12, f'el viaje empieza bajo la píldora ({es})')


if __name__ == '__main__':
    unittest.main()
