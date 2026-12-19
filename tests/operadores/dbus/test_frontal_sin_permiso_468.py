"""#468 (probador de #467): en Cerca sin permiso de ubicación,
1. la píldora decía «Activar ubicación» aunque el permiso ya estaba denegado y tocarla no podía activarla (abre los pasos de los ajustes).
   Ahora dice «Sin permiso de ubicación»; si tocarla sí puede preguntar (por preguntar, o un «no» deducido que se olvida al volver a la
   app), sigue diciendo «Activar ubicación».
2. el asa no recogía la hoja: todo cabía en el reposo, el primer toque iba a «entera», que medía lo mismo, y no pasaba nada a la vista.
   Si todo cabe en el reposo, del reposo baja a la barra."""

import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

FRONTAL = Path(__file__).resolve().parents[3] / 'operadores' / 'dbus' / 'frontend'

ARNES = r"""
const url = await import('node:url'), vm = await import('node:vm'), fs = await import('node:fs');
const dir = process.argv[2];
globalThis.t = (x) => x;
const { crearBotonUbicacion } = await import(url.pathToFileURL(dir + '/centrar.js'));
const { siguientePos } = await import(url.pathToFileURL(dir + '/hoja.js'));
function montar(permiso, ubicacion) {
  const els = {};
  const el = (id) => (els[id] ||= { id, hidden: id === 'nota-ubicacion', textContent: '', ariaLabel: '', onclick: null, isConnected: true,
    classList: { toggle() {} }, addEventListener() {}, querySelector: () => el('texto'), contains: () => false, focus() {} });
  const doc = { getElementById: el, activeElement: null, visibilityState: 'visible', body: el('body'), l: {}, addEventListener(tp, fn) { this.l[tp] = fn; } };
  const estado = { yo: null, aprox: null, ubicacion };
  const b = crearBotonUbicacion({ estado, tocar() {}, permiso: { estado: () => permiso }, doc, almacen: { getItem: () => null, setItem() {} } });
  return { b, doc, estado, leer: () => ({ texto: el('texto').textContent, etiqueta: el('btn-ubicacion').ariaLabel }) };
}
const out = {};
out.denegado = montar('denied', 'denegada').leer();
out.preguntar = montar('prompt', 'sin-pedir').leer();
// Sin API de permisos (WebView): el «no» del navegador cuenta como denegado…, y se olvida al volver a la app (se puede volver a preguntar)
const m = montar(null, 'sin-pedir');
m.estado.ubicacion = 'denegada'; m.b.pintar();
out.sinApiNo = m.leer();
m.doc.l.visibilitychange?.(); m.b.pintar();
out.sinApiAlVolver = m.leer();
// Textos en eu y en
const ctx = {}; vm.createContext(ctx);
vm.runInContext(['i18n-eu.js', 'i18n-en.js'].map((f) => fs.readFileSync(dir + '/' + f, 'utf8')).join('\n') + '\nglobalThis.__d = { eu: EU, en: EN };', ctx);
out.eu = ctx.__d.eu['Sin permiso de ubicación'] ?? null;
out.en = ctx.__d.en['Sin permiso de ubicación'] ?? null;
// El asa: del reposo, con todo a la vista, a la barra; si no cabe, a «entera» como siempre; con un viaje, sus dos alturas
out.asa = { cabe: siguientePos('reposo', false, true), noCabe: siguientePos('reposo', false, false), barraCabe: siguientePos('barra', false, true),
  viaje: siguientePos('barra', true, true) };
console.log(JSON.stringify(out));
process.exit(0);
"""


def ejecutar(test):
    node = shutil.which('node')
    test.assertIsNotNone(node, 'hace falta Node (la CI de GitHub lo trae)')
    with tempfile.TemporaryDirectory() as d:
        f = Path(d) / 'arnes.mjs'
        f.write_text(ARNES, encoding='utf-8')
        r = subprocess.run([node, str(f), str(FRONTAL)], capture_output=True, text=True, timeout=60, check=False)
    test.assertEqual(r.returncode, 0, r.stderr[-2000:])
    return json.loads(r.stdout.strip().splitlines()[-1])


class TestSinPermiso468(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.s = ejecutar(cls())

    def test_con_el_permiso_denegado_la_pildora_no_promete_activar(self):
        self.assertEqual(self.s['denegado'], {'texto': 'Sin permiso de ubicación', 'etiqueta': 'Sin permiso de ubicación'})
        # por preguntar, tocarla sí la pide
        self.assertEqual(self.s['preguntar'], {'texto': 'Activar ubicación', 'etiqueta': 'Activar ubicación'})

    def test_sin_api_el_no_cambia_el_texto_y_al_volver_a_la_app_vuelve_activar(self):
        self.assertEqual(self.s['sinApiNo']['texto'], 'Sin permiso de ubicación')
        self.assertEqual(self.s['sinApiAlVolver']['texto'], 'Activar ubicación')

    def test_texto_en_euskera_e_ingles(self):
        self.assertEqual((self.s['eu'], self.s['en']), ('Kokapen-baimenik ez', 'No location permission'))

    def test_el_asa_recoge_la_hoja_si_todo_cabe_en_el_reposo(self):
        self.assertEqual(self.s['asa'], {'cabe': 'barra', 'noCabe': 'entera', 'barraCabe': 'reposo', 'viaje': 'entera'})


if __name__ == '__main__':
    unittest.main()
