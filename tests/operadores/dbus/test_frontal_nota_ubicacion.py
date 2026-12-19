"""#429: con el permiso de ubicación denegado, la nota «Ubicación desactivada» se quedaba encima en todas las pestañas tras tocar ⌖ y
tapaba la primera sugerencia de «¿A dónde vas?» y la primera línea de Líneas. Solo se iba con «Cerrar», Escape o ⌖. Ahora se cierra
también al tocar fuera de ella (otra pestaña, el mapa, un campo) o al llevar el foco a otra parte, sin robar ese foco. Se prueba
crearBotonUbicacion de verdad (centrar.js) en Node con un documento de mentira."""

import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

FRONTAL = Path(__file__).resolve().parents[3] / 'operadores' / 'dbus' / 'frontend'

ARNES = r"""
const url = await import('node:url');
const dir = process.argv[2];
globalThis.t = (x) => x;
const { crearBotonUbicacion } = await import(url.pathToFileURL(dir + '/centrar.js'));
const els = {};
const hijos = { 'nota-ubicacion': ['nota-ubicacion-pasos', 'nota-ubicacion-cerrar'], 'btn-ubicacion': ['texto'] };
const el = (id) => (els[id] ||= { id, hidden: id === 'nota-ubicacion', textContent: '', ariaLabel: '', onclick: null, isConnected: true,
  classList: { toggle() {} }, addEventListener() {}, querySelector: () => el('texto'),
  contains: (o) => o === els[id] || (hijos[id] || []).some((h) => el(h) === o), focus() { doc.activeElement = this; } });
const oyentes = {};
const doc = { getElementById: el, activeElement: null, visibilityState: 'visible', body: el('body'),
  addEventListener(tp, fn) { (oyentes[tp] ||= []).push(fn); } };
const lanzar = (tp, objetivo) => (oyentes[tp] || []).forEach((f) => f({ target: objetivo, type: tp }));
const b = crearBotonUbicacion({ estado: { yo: null, aprox: null, ubicacion: 'denegada' }, tocar() {}, permiso: { estado: () => 'denied' }, doc,
  almacen: { getItem: () => null, setItem() {} } });
const abierta = () => !el('nota-ubicacion').hidden;
const out = {};
const abrir = () => { if (!abierta()) el('btn-ubicacion').onclick(); };
abrir();
out.abiertaAlTocar = abierta();
// Tocar dentro de la nota (sus pasos) no la cierra
lanzar('pointerdown', el('nota-ubicacion-pasos'));
out.tocarDentro = abierta();
// Tocar otra pestaña (Líneas): se cierra, y el foco no salta a ⌖
doc.activeElement = null;
lanzar('pointerdown', el('pestana-lineas'));
out.tocarPestana = { abierta: abierta(), foco: doc.activeElement?.id ?? null };
// Tocar el campo de «¿A dónde vas?» (pointerdown y luego el foco)
abrir();
lanzar('pointerdown', el('adv-hasta'));
el('adv-hasta').focus(); lanzar('focusin', el('adv-hasta'));
out.tocarCampo = { abierta: abierta(), foco: doc.activeElement?.id ?? null };
// Con el teclado: el foco sale de la nota a otro sitio
abrir();
el('pestana-cerca').focus(); lanzar('focusin', el('pestana-cerca'));
out.focoFuera = { abierta: abierta(), foco: doc.activeElement?.id ?? null };
// El dedo en ⌖ no la cierra por fuera: su clic la cierra (y no la vuelve a abrir)
abrir();
lanzar('pointerdown', el('btn-ubicacion'));
out.pointerEnBoton = abierta();
el('btn-ubicacion').onclick();
out.clicEnBoton = abierta();
// «Cerrar» sigue devolviendo el foco a quien la abrió
abrir();
el('nota-ubicacion-cerrar').onclick();
out.cerrar = { abierta: abierta(), foco: doc.activeElement?.id ?? null };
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


class TestNotaUbicacionNoSeQuedaEncima429(unittest.TestCase):
    def test_la_nota_se_cierra_al_tocar_fuera_o_mover_el_foco(self):
        r = ejecutar(self)
        self.assertTrue(r['abiertaAlTocar'], 'denegado: tocar ⌖ abre la nota')
        self.assertTrue(r['tocarDentro'], 'tocar la propia nota no la cierra')
        self.assertEqual(r['tocarPestana'], {'abierta': False, 'foco': None}, 'tocar otra pestaña la cierra sin mover el foco a ⌖')
        self.assertEqual(r['tocarCampo'], {'abierta': False, 'foco': 'adv-hasta'}, 'tocar «¿A dónde vas?» la cierra y el campo conserva el foco')
        self.assertEqual(r['focoFuera'], {'abierta': False, 'foco': 'pestana-cerca'}, 'con el teclado, salir de la nota la cierra sin robar el foco')
        self.assertTrue(r['pointerEnBoton'], 'el dedo en ⌖ no cuenta como fuera')
        self.assertFalse(r['clicEnBoton'], 'y su clic la cierra, sin volver a abrirla')
        self.assertEqual(r['cerrar'], {'abierta': False, 'foco': 'btn-ubicacion'}, '«Cerrar» devuelve el foco a ⌖')


if __name__ == '__main__':
    unittest.main()
