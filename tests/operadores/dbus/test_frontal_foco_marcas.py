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
const registro = [];                     // lecturas (l) y escrituras (e) del DOM, en orden
let marcas, efp = 0;
const oyentes = {};
const paneles = { paradas: { z: '600' }, buses: { z: '650' } };
const marca = (nombre, r, panel = paneles.paradas, z = 0, attrs = { tabindex: '0' }) => { return { nombre, attrs, parentElement: panel, style: { zIndex: String(z) },
  getBoundingClientRect: () => { registro.push('l'); return r; }, getAttribute: (k) => attrs[k] ?? null, setAttribute: (k, v) => { registro.push('e'); attrs[k] = String(v); },
  matches: (s) => s.includes('leaflet-marker-icon') || s === ':focus-visible' }; };
// Lo que cuelga junto al mapa: visible o no, que deja pasar los toques o no
const flota = (r, { visible = true, pe = 'auto', hijos = [] } = {}) => ({ pe, children: hijos, checkVisibility: () => { registro.push('l'); return visible; },
  getBoundingClientRect: () => { registro.push('l'); return r; } });
const doc = { activeElement: null, querySelector: () => null, addEventListener: (t, f) => { (oyentes['doc:' + t] ||= []).push(f); },
  elementFromPoint: () => { efp++; return null; } };
globalThis.document = doc;
globalThis.requestAnimationFrame = (f) => { f(); return 1; };
globalThis.MutationObserver = class { observe() {} };
globalThis.ResizeObserver = class { observe() {} };
const control = flota(rect(1220, 740, 50, 50));        // un control de Leaflet abajo a la derecha
const contenedor = { querySelectorAll: (s) => (s.includes('leaflet-control') ? [control] : marcas), addEventListener: (t, f) => { (oyentes['mapa:' + t] ||= []).push(f); } };
contenedor.parentElement = { children: [
  contenedor,
  flota(rect(1090, 490, 120, 44)),                                            // la píldora «Activar ubicación»
  flota(rect(380, 70, 900, 50), { pe: 'none', hijos: [flota(rect(400, 80, 80, 30))] }),    // la fila de filtros: solo tapa su chip
  flota(rect(1210, 610, 1, 1)),                                               // un texto para lectores de pantalla (.sr)
  flota(rect(380, 0, 900, 800), { visible: false }),                          // una vista oculta
] };
const estilo = (e) => { registro.push('l'); return { zIndex: e.z ?? 'auto', pointerEvents: e.pe ?? 'auto' }; };
const pans = [];
const mapa = { on() {}, getPane: () => ({}), getContainer: () => contenedor, panBy: (p) => pans.push(p) };
const m = await import(process.argv[2] + '/focomapa.js');
// 1280×800 con Información abierta: el mapa va de x 380 a 1280 y la cabecera tapa sus 64 px de arriba
const medir = () => ({ caja: rect(380, 0, 900, 800), m: { arriba: 64, abajo: 0, izq: 0, der: 0 } });
marcas = [marca('pilaBajoCabecera', rect(991, 23, 44, 44)), marca('pilaFuera', rect(1368, 23, 44, 44)), marca('bus', rect(997, 409, 46, 46), paneles.buses),
  marca('biciBajoBus', rect(1007, 419, 26, 26), paneles.paradas, 9000), marca('bici', rect(1053, 355, 26, 26)), marca('pilaBajoPanel', rect(300, 300, 44, 44)),
  marca('biciBajoPildora', rect(1100, 500, 26, 26)), marca('biciBajoChip', rect(420, 82, 26, 26)), marca('biciBajoLaFila', rect(1150, 85, 26, 26)),
  marca('biciJuntoAlSr', rect(1200, 600, 26, 26)), marca('biciBajoControl', rect(1230, 750, 26, 26)),
  marca('paradaDebajo', rect(700, 300, 30, 30), paneles.paradas, 100), marca('paradaEncima', rect(712, 312, 30, 30), paneles.paradas, 200),
  marca('borde', rect(800, 300, 30, 30), paneles.paradas, 300), marca('pisaElBorde', rect(822, 292, 30, 30), paneles.paradas, 100),
  marca('paradaBajoEstacion', rect(910, 310, 30, 30), paneles.paradas, 100), marca('estacionSinTeclado', rect(900, 300, 30, 30), paneles.paradas, 500, {}),
  // Revisor 2 de #440: el borde de una más alta a 0,3 px del centro (x 612,5) ya tapa para el navegador; a 3,1 px, no
  marca('bordeA03', rect(600, 400, 25, 41), paneles.paradas, 637), marca('encimaA03', rect(612.8, 405, 30, 30), paneles.paradas, 1249),
  marca('bordeA3', rect(500, 400, 25, 41), paneles.paradas, 637), marca('encimaA3', rect(515.6, 405, 30, 30), paneles.paradas, 1249)];
m.crearFocoMapa({ mapa, doc, medir, estilo });
const orden = () => Object.fromEntries(marcas.map((x) => [x.nombre, x.attrs.tabindex ?? null]));
const antes = orden();
// Un bus enfocado que se ha ido bajo la cabecera: el mapa lo trae de vuelta
const busArriba = marca('busArriba', rect(700, 40, 46, 46));
(oyentes['mapa:focusin'] || []).forEach((f) => f({ target: busArriba }));
console.log(JSON.stringify({ antes, efp, registro: registro.join(''), pan: pans.at(-1) || null, mover: m.desplazamiento(rect(700, 40, 46, 46), m.visibleEnVentana(medir().caja, medir().m)) }));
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

# El repaso de cada Tab (revisor de #440): con 603 marcas costaba 140–300 ms en la Raspberry y corría con cualquier Tab de la app. Se
# cuentan los repasos (llamadas a `medir`) con un reloj de mentira
HARNES_TAB = r"""
let ahora = 0, repasos = 0;
const oyentes = {};
const fuera = (sigue) => ({ nombre: sigue ? 'hoja' : 'cabecera', sigue });
const contenedor = { querySelectorAll: () => [], addEventListener() {}, contains: (e) => e === contenedor || e?.enMapa,
  compareDocumentPosition: (e) => (e.sigue ? 4 : 2) };
globalThis.requestAnimationFrame = (f) => { f(); return 0; };   // en el acto (0: nada pendiente después)
globalThis.MutationObserver = class { observe() {} };
globalThis.ResizeObserver = class { observe() {} };
const doc = { activeElement: null, querySelector: () => null, addEventListener: (t, f) => { (oyentes[t] ||= []).push(f); } };
const mapa = { on: (t, f) => { oyentes.mapa = f; }, getPane: () => ({}), getContainer: () => contenedor };
const m = await import(process.argv[2] + '/focomapa.js');
m.crearFocoMapa({ mapa, doc, reloj: () => ahora, medir: () => { repasos++; return { caja: { left: 0, top: 0, right: 900, bottom: 800 }, m: { arriba: 0, abajo: 0, izq: 0, der: 0 } }; } });
const tab = (foco, shiftKey = false, en = 0) => { ahora += en; doc.activeElement = foco; const antes = repasos;
  (oyentes.keydown || []).forEach((f) => f({ key: 'Tab', shiftKey })); return repasos - antes; };
const r = {
  alEmpezar: repasos,
  tabEnLaHoja: tab(fuera(true), false, 1000),
  tabEnLaCabecera: tab(fuera(false), false, 1000),
  mayusTabEnLaCabecera: tab(fuera(false), true, 1000),
  mayusTabDesdeLaHoja: tab(fuera(true), true, 1000),
  tabEnElMapa: tab(contenedor, false, 1000),
  otroTabEnseguida: tab({ enMapa: true }, false, 50),
  pasados250ms: tab({ enMapa: true }, false, 250),
};
oyentes.mapa();                                   // el mapa se mueve: el repaso de después de moverlo ya cuenta
r.alMoverse = repasos;
r.tabTrasMoverse = tab({ enMapa: true }, false, 10);
console.log(JSON.stringify(r));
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


class TestRepasoAcotado(unittest.TestCase):
    def test_el_tab_solo_repasa_las_marcas_cerca_del_mapa_y_no_dos_veces_seguidas(self):
        r = _node(HARNES_TAB, str(FRONTAL))
        self.assertEqual(r.returncode, 0, r.stderr[-2000:])
        s = json.loads(r.stdout.strip().splitlines()[-1])
        self.assertEqual(s['alEmpezar'], 1, s)
        self.assertEqual((s['tabEnLaHoja'], s['tabEnLaCabecera'], s['mayusTabEnLaCabecera']), (0, 0, 0),
                         f'tabulando por la hoja o la cabecera no se mira el mapa: no se puede llegar a una marca ({s})')
        self.assertEqual(s['mayusTabDesdeLaHoja'], 1, f'con Mayús+Tab desde lo de detrás sí (la última marca es la anterior) ({s})')
        self.assertEqual(s['tabEnElMapa'], 1, s)
        self.assertEqual(s['otroTabEnseguida'], 0, f'sin cambios, no otra vez antes de 250 ms ({s})')
        self.assertEqual(s['pasados250ms'], 1, f'pasado el plazo, sí: un bus que se mueve no avisa ({s})')
        self.assertEqual((s['alMoverse'], s['tabTrasMoverse']), (5, 0), f'el repaso al mover el mapa sirve al Tab siguiente ({s})')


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
                                 'pilaBajoPanel': '-1', 'biciBajoPildora': '-1', 'biciBajoChip': '-1', 'biciBajoLaFila': '0',
                                 'biciJuntoAlSr': '0', 'biciBajoControl': '-1', 'paradaDebajo': '-1', 'paradaEncima': '0',
                                 'borde': '0', 'pisaElBorde': '0', 'paradaBajoEstacion': '-1', 'estacionSinTeclado': None,
                                 'bordeA03': '-1', 'encimaA03': '0', 'bordeA3': '0', 'encimaA3': '0'},
                         'fuera del tabulador lo que tapa la cabecera, el panel, la píldora, un chip, un control, otra marca más alta '
                         '(también una estación que solo se toca; y a esa no se le pone tabindex) (el panel de los buses va sobre el de las paradas, aunque la bici lleve más z) o el borde; no lo que deja pasar '
                         'los toques ni un texto para lectores, ni otra marca que solo pisa un borde; ante la duda (el borde de la otra a 0,3 px '
                         'del centro), tapada')

    def test_el_repaso_lee_todo_antes_de_escribir_y_no_prueba_toques(self):
        # Probador de #440: 225 ms por Tab con 120 marcas en la Raspberry. Cada elementFromPoint costaba 0,1–1,5 ms (cinco por marca) y
        # escribir un tabindex entre medida y medida obligaba a recalcular la página
        reg = self.s['registro']
        self.assertEqual(self.s['efp'], 0, 'sin elementFromPoint: lo tapado sale de las cajas ya medidas')
        primero = reg.index('e')
        self.assertNotIn('l', reg[primero:reg.rindex('e')], f'una escritura entre lecturas del mismo repaso: {reg}')
        # 21 cajas de marcas, 2 paneles y 13 lecturas de lo que flota (5 hermanos del mapa, un hijo de la fila y el control)
        self.assertLessEqual(reg[:primero].count('l'), 21 + 2 + 13, f'una caja por marca y lo que flota: {reg[:primero]}')

    def test_una_marca_enfocada_bajo_la_cabecera_trae_el_mapa(self):
        self.assertEqual(self.s['pan'], [0, -32], f'el mapa baja lo justo para que el bus salga entero bajo la cabecera ({self.s})')


if __name__ == '__main__':
    unittest.main()
