"""#306, punto 2 (WCAG 2.4.11): con el teclado, el foco no cae en marcas del mapa que no se ven.

Las pilas de paradas, los vehículos y las bicis son marcas de Leaflet con `tabindex`. Tabulando a 1280 px, el foco caía en pilas bajo la
cabecera (y 23) o fuera de la pantalla (x 1368), y a 360 px en bicis bajo un bus o bajo la píldora «Activar ubicación». Se ejecuta
`focomapa.js` de verdad en Node con un DOM de mentira y las cajas medidas en Chromium.

Y los créditos del mapa: plegados en una «i» solo en el móvil, pero se decidía al cargar. Abierta a 360 px y ensanchada a 1280, la «i» seguía
siendo un botón plegado (`aria-expanded=false`) con sus enlaces a la vista y en el orden del tabulador. Se ejecuta `crearMapa` de verdad.
"""

import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

FRONTAL = Path(__file__).resolve().parents[3] / 'operadores' / 'dbus' / 'frontend'

HARNES = r"""
const rect = (left, top, width, height) => ({ left, top, width, height, right: left + width, bottom: top + height });
let marcas;
const encima = new Map(), oyentes = {};
const marca = (nombre, r) => { const attrs = { tabindex: '0' }; return { nombre, r, attrs,
  getBoundingClientRect: () => r, getAttribute: (k) => attrs[k] ?? null, setAttribute: (k, v) => { attrs[k] = String(v); },
  contains: (o) => o === marcas.find((m) => m.nombre === nombre), matches: (s) => s.includes('leaflet-marker-icon') || s === ':focus-visible' }; };
const doc = { activeElement: null, querySelector: () => null, addEventListener: (t, f) => { (oyentes['doc:' + t] ||= []).push(f); },
  elementFromPoint: (x, y) => { for (const [m, otro] of encima) if (x >= m.r.left && x <= m.r.right && y >= m.r.top && y <= m.r.bottom) return otro; return null; } };
globalThis.document = doc;
globalThis.requestAnimationFrame = (f) => { f(); return 1; };
globalThis.MutationObserver = class { observe() {} };
globalThis.ResizeObserver = class { observe() {} };
const contenedor = { querySelectorAll: () => marcas, addEventListener: (t, f) => { (oyentes['mapa:' + t] ||= []).push(f); } };
const pans = [];
const mapa = { on() {}, getPane: () => ({}), getContainer: () => contenedor, panBy: (p) => pans.push(p) };
const m = await import(process.argv[2] + '/focomapa.js');
// 1280×800 con Información abierta: el mapa va de x 380 a 1280 y la cabecera tapa sus 64 px de arriba
const medir = () => ({ caja: rect(380, 0, 900, 800), m: { arriba: 64, abajo: 0, izq: 0, der: 0 } });
marcas = [marca('pilaBajoCabecera', rect(991, 23, 44, 44)), marca('pilaFuera', rect(1368, 23, 44, 44)), marca('bus', rect(997, 409, 46, 46)),
  marca('biciBajoBus', rect(1007, 419, 26, 26)), marca('bici', rect(1053, 355, 26, 26)), marca('pilaBajoPanel', rect(300, 300, 44, 44))];
encima.set(marcas[3], marcas[2]);                 // el bus encima de la bici
marcas.forEach((x) => { if (!encima.has(x)) encima.set(x, x); });
m.crearFocoMapa({ mapa, doc, medir });
const orden = () => Object.fromEntries(marcas.map((x) => [x.nombre, x.attrs.tabindex]));
const antes = orden();
// Un bus enfocado que se ha ido bajo la cabecera: el mapa lo trae de vuelta
const busArriba = marca('busArriba', rect(700, 40, 46, 46));
(oyentes['mapa:focusin'] || []).forEach((f) => f({ target: busArriba }));
console.log(JSON.stringify({ antes, pan: pans.at(-1) || null, mover: m.desplazamiento(rect(700, 40, 46, 46), m.visibleEnVentana(medir().caja, medir().m)) }));
"""

# Créditos: un control de atribución como el de Leaflet (setPosition rehace la caja) y un matchMedia que cambia
HARNES_CREDITOS = r"""
let ancho = 360;
const oyentesMedia = [];
Object.assign(globalThis, { t: (k) => k, addEventListener() {},
  matchMedia: () => ({ get matches() { return ancho < 900; }, addEventListener: (t, f) => oyentesMedia.push(f) }) });
Object.defineProperty(globalThis, 'navigator', { value: { userAgent: '', platform: '', maxTouchPoints: 0 }, configurable: true });
const caja = () => { const clases = new Set(); return { clases, attrs: {}, style: { setProperty() {} },
  classList: { add: (c) => clases.add(c), remove: (c) => clases.delete(c), toggle: (c, si) => (si ?? !clases.has(c)) ? clases.add(c) : clases.delete(c), contains: (c) => clases.has(c) },
  setAttribute(k, v) { this.attrs[k] = String(v); }, removeAttribute(k) { delete this.attrs[k]; }, getAttribute(k) { return this.attrs[k] ?? null; },
  set tabIndex(v) { this.attrs.tabindex = String(v); }, addEventListener() {} }; };
globalThis.document = { getElementById: () => caja() };
const control = { pos: 'bottomright', c: caja(), getContainer() { return this.c; }, setPosition(p) { this.pos = p; this.c = caja(); return this; },
  addAttribution() { return this; }, removeAttribution() { return this; } };
const mapa = { attributionControl: control, setView() { return this; }, createPane: () => ({ style: {} }), on() {}, getZoom: () => 14 };
const L = { map: () => mapa, tileLayer: () => ({ addTo() {} }), DomEvent: { on() {}, stop() {} } };
const m = await import(process.argv[2] + '/mapa.js');
m.crearMapa(L, new URLSearchParams('fondo=osm'), { abrirVista() {} });
const foto = () => ({ pos: control.pos, plegada: control.c.clases.has('compacta'), role: control.c.attrs.role ?? null,
  expandida: control.c.attrs['aria-expanded'] ?? null, tabindex: control.c.attrs.tabindex ?? null });
const r = { movil: foto() };
ancho = 1280; oyentesMedia.forEach((f) => f());
r.ancho = foto();
ancho = 390; oyentesMedia.forEach((f) => f());
r.otraVez = foto();
console.log(JSON.stringify(r));
process.exit(0);
"""


def _node(harnes, *args):
    node = shutil.which('node')
    assert node, 'hace falta Node (la CI de GitHub lo trae)'
    with tempfile.TemporaryDirectory() as d:
        guion = Path(d) / 'arnes.mjs'
        guion.write_text(harnes, encoding='utf-8')
        return subprocess.run([node, str(guion), *args], capture_output=True, text=True, timeout=60, check=False)


class TestCreditosAlCambiarDeAncho(unittest.TestCase):
    def test_ensanchada_la_i_deja_de_ser_un_boton_plegado_y_vuelve_al_estrechar(self):
        r = _node(HARNES_CREDITOS, str(FRONTAL))
        self.assertEqual(r.returncode, 0, r.stderr[-2000:])
        s = json.loads(r.stdout.strip().splitlines()[-1])
        self.assertEqual(s['movil'], {'pos': 'topright', 'plegada': True, 'role': 'button', 'expandida': 'false', 'tabindex': '0'})
        self.assertEqual(s['ancho'], {'pos': 'bottomright', 'plegada': False, 'role': None, 'expandida': None, 'tabindex': None},
                         'a 1280 px los créditos son texto con enlaces, abajo a la derecha: ni botón ni «plegados»')
        self.assertEqual(s['otraVez'], s['movil'], 'al estrechar otra vez, la «i» plegada arriba a la derecha')


class TestFocoMarcas(unittest.TestCase):
    _salida = None

    @property
    def s(self):
        if TestFocoMarcas._salida is None:
            node = shutil.which('node')
            self.assertIsNotNone(node, 'hace falta Node (la CI de GitHub lo trae)')
            with tempfile.TemporaryDirectory() as d:
                guion = Path(d) / 'foco.mjs'
                guion.write_text(HARNES, encoding='utf-8')
                r = subprocess.run([node, str(guion), str(FRONTAL)], capture_output=True, text=True, timeout=60, check=False)
            self.assertEqual(r.returncode, 0, r.stderr[-2000:])
            TestFocoMarcas._salida = json.loads(r.stdout.strip().splitlines()[-1])
        return TestFocoMarcas._salida

    def test_solo_las_marcas_que_se_ven_enteras_reciben_el_foco(self):
        orden = self.s['antes']
        self.assertEqual(orden, {'pilaBajoCabecera': '-1', 'pilaFuera': '-1', 'bus': '0', 'biciBajoBus': '-1', 'bici': '0',
                                 'pilaBajoPanel': '-1'}, 'fuera del tabulador lo que tapa la cabecera, el panel, otra marca o el borde')

    def test_una_marca_enfocada_bajo_la_cabecera_trae_el_mapa(self):
        self.assertEqual(self.s['pan'], [0, -32], f'el mapa baja lo justo para que el bus salga entero bajo la cabecera ({self.s})')


if __name__ == '__main__':
    unittest.main()
