"""#439: con un viaje largo (Oñati) a 360×640, la hoja bajaba («baja», 34 %) para que cupieran la salida y el destino y la primera opción
salía cortada por la mitad. Ahora hoja.js mide hasta el final de la fila de la primera opción (--alto-baja, sin su detalle abierto) y la
hoja baja como mucho hasta ahí; el mapa aleja un zoom más (encuadreviaje.js ya lo hace con la hoja «baja»)."""

import json
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

FRONTAL = Path(__file__).resolve().parents[3] / 'operadores' / 'dbus' / 'frontend'

# crearHoja de verdad con un documento de mentira: la fila de la primera opción acaba 180 px por debajo del cuerpo; su detalle abierto, más
ARNES = r"""
const url = await import('node:url');
const dir = process.argv[2];
globalThis.t = (x) => x;
const caja = (top, bottom) => ({ top, bottom, height: bottom - top, left: 0, right: 360, width: 360 });
const props = {};
const els = {};
const el = (s) => (els[s] ||= { s, hidden: false, dataset: {}, style: { setProperty(k, v) { props[k] = v; } }, classList: { contains: () => false, remove() {}, add() {}, toggle() {} },
  offsetHeight: 24, scrollTop: 0, children: [], textContent: '', getBoundingClientRect: () => caja(0, 0), addEventListener() {}, setAttribute() {}, removeAttribute() {} });
el('#hoja-cuerpo').getBoundingClientRect = () => caja(300, 640);
el('#hoja-cuerpo').offsetHeight = 340;
el('#adv-lista > li:first-child .adv-fila').getBoundingClientRect = () => caja(400, 480);
el('#adv-lista > li:first-child').getBoundingClientRect = () => caja(400, 700);      // con el detalle abierto
el('#adv-lista > li:nth-child(3)').getBoundingClientRect = () => caja(600, 680);
el('#panel-cerca').hidden = true;
const vacios = new Set(['.adv-aprox-fila', '#adv-recientes:not([hidden]) > li:nth-child(2)', '#adv-recientes:not([hidden]) > li', '#cerca-lista .cerca-tarjeta .llegadas > li']);
globalThis.document = { querySelector: (s) => (vacios.has(s) ? null : el(s)), querySelectorAll: () => [], body: { dataset: {} }, addEventListener() {}, activeElement: null };
globalThis.matchMedia = () => ({ matches: false, addEventListener() {} });
globalThis.getComputedStyle = (e) => ({ marginTop: e === els['#hoja-asa'] ? '-20' : '0', rowGap: '0' });
globalThis.innerHeight = 640;
globalThis.requestAnimationFrame = () => 0;
const { crearHoja } = await import(url.pathToFileURL(dir + '/hoja.js'));
const h = crearHoja({ estado: {}, mapa: { on() {} }, vl: {}, visible: () => true, pintarLista() {}, cerrarTarjeta() {}, fuera: {} });
h.ponerPos('reposo');
console.log(JSON.stringify(props));
process.exit(0);
"""


class TestViajeLargo439(unittest.TestCase):
    def test_la_hoja_baja_como_mucho_hasta_el_final_de_la_primera_opcion(self):
        node = shutil.which('node')
        self.assertIsNotNone(node, 'hace falta Node (la CI de GitHub lo trae)')
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / 'arnes.mjs'
            f.write_text(ARNES, encoding='utf-8')
            r = subprocess.run([node, str(f), str(FRONTAL)], capture_output=True, text=True, timeout=60, check=False)
        self.assertEqual(r.returncode, 0, r.stderr[-2000:])
        props = json.loads(r.stdout.strip().splitlines()[-1])
        # 480 − 300 (cuerpo) + 24 − 20 (el asa dentro de la hoja) + 12 de holgura; el detalle abierto no cuenta
        self.assertEqual(props.get('--alto-baja'), '196px', props)
        css = (FRONTAL / 'estilo.css').read_text(encoding='utf-8')
        regla = re.findall(r'\.hoja-buses\.viajando\.mitad\.baja\[data-abierta="true"\] \{ max-height: ([^;]+);', css)
        self.assertIn('var(--alto-baja', regla[-1], 'la última regla de la hoja «baja» manda y usa --alto-baja')


if __name__ == '__main__':
    unittest.main()
