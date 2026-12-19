"""#306, punto 1 (probador de #416): con Líneas, Favoritos o Información abiertas, el tabulador acababa en lo que queda detrás y no se
ve. A 360, «Activar ubicación», el asa de la hoja, los créditos y las marcas del mapa; a 1280, los campos de Cerca detrás del panel.
Ahora eso queda `inert`: en el móvil, el mapa, sus botones y las hojas; en el ordenador, solo las hojas (el mapa de la derecha se
sigue usando). Se prueba la hoja de verdad (hoja.js, abrirVista) en Node con un DOM de mentira."""

import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

FRONTAL = Path(__file__).resolve().parents[3] / 'operadores' / 'dbus' / 'frontend'

ARNES = r"""
const url = await import('node:url');
const [dir] = process.argv.slice(2);
const els = new Map();
const nodo = (sel) => {
  if (!els.has(sel)) els.set(sel, { sel, inert: false, hidden: false, dataset: {}, style: { setProperty() {} }, tabIndex: 0, textContent: '',
    classList: { contains: () => false, remove() {}, add() {}, toggle() {} }, children: [],
    addEventListener() {}, setAttribute() {}, removeAttribute() {}, querySelector: () => null, contains: () => false,
    getBoundingClientRect: () => ({ top: 0, bottom: 0 }), offsetHeight: 0 });
  return els.get(sel);
};
const VARIOS = { '.controles': ['.controles-arriba', '.controles-abajo'] };
let esAncho = false;
const oyentes = [];
globalThis.document = { body: { dataset: { vista: 'mapa' } }, querySelector: nodo, addEventListener() {},
  querySelectorAll: (sel) => (VARIOS[sel] ? VARIOS[sel].map(nodo) : sel.startsWith('#') ? [nodo(sel)] : []) };
globalThis.matchMedia = () => ({ get matches() { return esAncho; }, addEventListener: (e, f) => oyentes.push(f) });
globalThis.t = (s) => s;
globalThis.window = globalThis;
globalThis.requestAnimationFrame = () => 0;
const h = await import(url.pathToFileURL(dir + '/hoja.js'));
const fuera = new Proxy({}, { get: () => () => {} });
const hoja = h.crearHoja({ estado: { capaCerca: { addTo() {}, remove() {} } }, mapa: { on() {}, invalidateSize() {} }, vl: {},
  visible: () => true, pintarLista() {}, cerrarTarjeta() {}, fuera });
const SELS = ['#mapa', '.controles-arriba', '.controles-abajo', '#hoja-buses', '#hoja-parada', '#pildora-bus', '#chip-lineas', '#vista-lineas', '#vista-favoritos', '#vista-info'];
const foto = () => Object.fromEntries(SELS.map((s) => [s, nodo(s).inert]));
const r = {};
for (const ancho of [false, true]) {
  esAncho = ancho;
  for (const v of ['lineas', 'favoritos', 'info', 'cerca', 'mapa']) { hoja.abrirVista(v); r[`${ancho ? 1280 : 360}-${v}`] = foto(); }
}
// Con Líneas abierta, pasar del ordenador al móvil: el mapa queda detrás
esAncho = true; hoja.abrirVista('lineas'); esAncho = false; oyentes.forEach((f) => f());
r['1280a360-lineas'] = foto();
console.log(JSON.stringify(r));
"""

MOVIL_DETRAS = ('#mapa', '.controles-arriba', '.controles-abajo', '#hoja-buses', '#hoja-parada', '#pildora-bus', '#chip-lineas')
VISTAS = ('#vista-lineas', '#vista-favoritos', '#vista-info')


def ejecutar(test):
    node = shutil.which('node')
    test.assertIsNotNone(node, 'hace falta Node (la CI de GitHub lo trae)')
    with tempfile.TemporaryDirectory() as d:
        f = Path(d) / 'arnes.mjs'
        f.write_text(ARNES, encoding='utf-8')
        r = subprocess.run([node, str(f), str(FRONTAL)], capture_output=True, text=True, timeout=60, check=False)
    test.assertEqual(r.returncode, 0, r.stderr[-2000:])
    return json.loads(r.stdout.strip().splitlines()[-1])


class TestDetrasDeLaVistaInert306(unittest.TestCase):
    def test_lo_de_detras_de_la_vista_abierta_no_recibe_foco(self):
        r = ejecutar(self)
        for v in ('lineas', 'favoritos', 'info'):
            with self.subTest(ancho=360, vista=v):
                for sel in MOVIL_DETRAS:
                    self.assertTrue(r[f'360-{v}'][sel], f'360, {v}: {sel} está detrás y no debe recibir foco')
                for sel in VISTAS:
                    self.assertFalse(r[f'360-{v}'][sel], f'360, {v}: {sel} no se aparta nunca')
            with self.subTest(ancho=1280, vista=v):
                for sel in ('#hoja-buses', '#hoja-parada'):
                    self.assertTrue(r[f'1280-{v}'][sel], f'1280, {v}: {sel} queda tras el panel')
                for sel in ('#mapa', '.controles-arriba', '.controles-abajo'):
                    self.assertFalse(r[f'1280-{v}'][sel], f'1280, {v}: el mapa de la derecha se sigue usando ({sel})')
        for ancho in (360, 1280):
            for v in ('cerca', 'mapa'):
                with self.subTest(ancho=ancho, vista=v):
                    self.assertFalse(any(r[f'{ancho}-{v}'].values()), f'{ancho}, {v}: al volver, nada queda apartado')
        self.assertTrue(r['1280a360-lineas']['#mapa'], 'al estrechar la ventana con Líneas abierta, el mapa pasa a estar detrás')


if __name__ == '__main__':
    unittest.main()
