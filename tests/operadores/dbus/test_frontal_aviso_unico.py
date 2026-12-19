"""#446 (orden de la dirección; repaso como usuario nuevo de #415, punto 5): en Cerca sin permiso de ubicación, el mismo aviso salía dos
veces. La hoja decía «No tenemos permiso… Puedes darlo en los ajustes…» y, al tocar «Activar ubicación» o ⌖, encima del mapa se abría
además la nota «Ubicación desactivada» con los pasos. Ahora sale uno solo, el de la hoja, que no tapa el mapa y lleva los mismos pasos.
centrar.js pregunta antes de abrir la nota (`garaiz:aviso-ubicacion`); si la hoja de Cerca lo atiende, la nota no sale. Fuera de Cerca, la
nota sigue saliendo como antes."""

import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

FRONTAL = Path(__file__).resolve().parents[3] / 'operadores' / 'dbus' / 'frontend'

# crearBotonUbicacion de verdad (centrar.js) en Node, con un documento de mentira y el aviso atendido o no
ARNES_CENTRAR = r"""
const url = await import('node:url');
const dir = process.argv[2];
globalThis.t = (x) => x;
const oyentesG = {};
globalThis.addEventListener = (tp, fn) => { (oyentesG[tp] ||= []).push(fn); };
globalThis.dispatchEvent = (e) => { (oyentesG[e.type] || []).forEach((f) => f(e)); return true; };
globalThis.CustomEvent = class { constructor(tipo, o) { this.type = tipo; this.detail = o?.detail; } };
const { crearBotonUbicacion } = await import(url.pathToFileURL(dir + '/centrar.js'));
const out = {};
for (const caso of ['hoja', 'nadie', 'noAtiende']) {
  oyentesG['garaiz:aviso-ubicacion'] = [];
  let preguntas = 0;
  if (caso !== 'nadie') globalThis.addEventListener('garaiz:aviso-ubicacion', (e) => { preguntas++; if (caso === 'hoja') e.detail.atendido = true; });
  const els = {}, guardado = {};
  const el = (id) => (els[id] ||= { id, hidden: id === 'nota-ubicacion', textContent: '', ariaLabel: '', onclick: null, isConnected: true,
    classList: { toggle() {} }, addEventListener() {}, querySelector: () => el('texto'), contains: (o) => o === els[id], focus() { doc.activeElement = this; } });
  const doc = { getElementById: el, activeElement: null, visibilityState: 'visible', body: el('body'), addEventListener() {} };
  const b = crearBotonUbicacion({ estado: { yo: null, aprox: null, ubicacion: 'denegada' }, tocar() {}, permiso: { estado: () => 'denied' }, doc,
    almacen: { getItem: (k) => guardado[k] ?? null, setItem: (k, v) => { guardado[k] = v; } } });
  el('btn-ubicacion').onclick();
  out[caso] = { nota: !el('nota-ubicacion').hidden, preguntas, foco: doc.activeElement?.id ?? null, vista: Object.values(guardado).includes('si') };
}
console.log(JSON.stringify(out));
process.exit(0);
"""


def ejecutar(test, arnes):
    node = shutil.which('node')
    test.assertIsNotNone(node, 'hace falta Node (la CI de GitHub lo trae)')
    with tempfile.TemporaryDirectory() as d:
        f = Path(d) / 'arnes.mjs'
        f.write_text(arnes, encoding='utf-8')
        r = subprocess.run([node, str(f), str(FRONTAL)], capture_output=True, text=True, timeout=60, check=False)
    test.assertEqual(r.returncode, 0, r.stderr[-2000:])
    return json.loads(r.stdout.strip().splitlines()[-1])


class TestAvisoUnicoSinPermiso446(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.c = ejecutar(cls(), ARNES_CENTRAR)

    def test_si_la_hoja_atiende_el_aviso_la_nota_flotante_no_sale(self):
        # antes: nadie preguntaba (0) y la nota salía encima del aviso de la hoja
        self.assertEqual(self.c['hoja'], {'nota': False, 'preguntas': 1, 'foco': None, 'vista': True})

    def test_sin_nadie_que_lo_atienda_la_nota_sale_como_siempre(self):
        # fuera de Cerca (nadie escucha, o la hoja no enseña el aviso), los pasos siguen en la nota de ⌖
        self.assertEqual((self.c['nadie'], self.c['noAtiende']),
                         ({'nota': True, 'preguntas': 0, 'foco': 'nota-ubicacion', 'vista': True},
                          {'nota': True, 'preguntas': 1, 'foco': 'nota-ubicacion', 'vista': True}))


if __name__ == '__main__':
    unittest.main()
