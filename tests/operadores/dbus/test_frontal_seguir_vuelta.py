"""#458: al cerrar Seguir en Cerca, la lista de la hoja vuelve a su scroll aunque la fila de la que venías asome cortada.

Con el texto grande (zoom 1,2) la fila tocada quedaba en parte bajo el borde de la hoja; al cerrar, el foco volvía a ella con un focus()
que la subía unos px y la lista no quedaba como estaba (el humo veía 33–39 px en lugar de 30). Se ejecuta seguir.js de verdad en Node:
la fila hace lo que el navegador con focus() (desplazar la lista hasta verla entera salvo con preventScroll).
"""

import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

FRONTAL = Path(__file__).resolve().parents[3] / 'operadores' / 'dbus' / 'frontend'

HARNES = r"""
const dir = process.argv[2];
globalThis.t = (k) => k;
globalThis.addEventListener = () => {};
globalThis.history = { state: null, length: 2, pushState() {}, replaceState() {}, back() {} };
const ANCHO = 360, ALTO = 640;
globalThis.innerWidth = ANCHO; globalThis.innerHeight = ALTO;
const caja = (left, top, right, bottom) => ({ left, top, right, bottom, width: right - left, height: bottom - top });
const elem = (extra) => ({ hidden: false, dataset: {}, style: { setProperty() {} }, textContent: '', addEventListener() {},
  focus() { document.activeElement = this; }, getBoundingClientRect: () => caja(0, 0, 0, 0), ...extra });
// La lista de la hoja se ve de 440 a 736; la fila E1 va de 305 a 362 en el contenido: con el scroll en 30, de 715 a 772 en pantalla,
// cortada (su fondo, 36 px bajo el borde), como la medida del humo con el texto grande
const cuerpo = { scrollTop: 30, getBoundingClientRect: () => caja(0, 440, ANCHO, 736) };
const filaRect = () => caja(0, 440 + 305 - cuerpo.scrollTop, ANCHO, 440 + 362 - cuerpo.scrollTop);
const boton = elem({ id: 'fila-e1', getBoundingClientRect: filaRect,
  focus(o) {                       // como el navegador: sin preventScroll, la lista se desplaza lo justo para verla entera
    if (!o?.preventScroll) { const r = filaRect(), c = cuerpo.getBoundingClientRect(); if (r.bottom > c.bottom) cuerpo.scrollTop += r.bottom - c.bottom; else if (r.top < c.top) cuerpo.scrollTop -= c.top - r.top; }
    document.activeElement = this;
  } });
const li = { dataset: { parada: 'euskotren:1', viaje: 'v1', linea: 'E1' }, querySelector: (q) => (q === '.salida-fila' ? boton : null) };
let filas = [li];
const e = {};
for (const id of ['#vista-favoritos', '#pb-linea', '#pb-destino', '#pb-cuando', '#pb-etiqueta', '#pb-aviso', '#pb-siguiente', '#pb-abrir', '#pb-cerrar', '#hoja-asa']) e[id] = elem({ id: id.slice(1) });
e['#panel-cerca'] = elem({ querySelectorAll: (q) => (q === 'li.salida' ? filas : []) });
e['#hoja-cuerpo'] = cuerpo;
e['#pildora-bus'] = elem({ hidden: true });
e['#hoja-buses'] = elem({ dataset: { pos: 'reposo' }, parentElement: { getBoundingClientRect: () => caja(0, 0, ANCHO, ALTO) }, getBoundingClientRect: () => caja(0, 420, ANCHO, ALTO) });
e['.cabecera'] = elem({ getBoundingClientRect: () => caja(0, 0, ANCHO, 56) });
globalThis.document = { querySelector: (s) => e[s] || null, querySelectorAll: () => [], addEventListener() {}, dispatchEvent() {}, activeElement: null,
  body: { dataset: { vista: 'cerca' }, classList: { toggle() {} } } };
globalThis.window = { innerWidth: ANCHO, addEventListener() {} };
globalThis.ponerHoja = (pos) => { e['#hoja-buses'].dataset.pos = pos; };

const m = await import(dir + '/seguir.js');
const mapa = { getContainer: () => ({ getBoundingClientRect: () => caja(0, 0, ANCHO, ALTO) }), invalidateSize() {}, getCenter: () => ({ lat: 43.31, lng: -1.98 }),
  getZoom: () => 15, latLngToContainerPoint: () => ({ x: 180, y: 300 }), setView() { return this; }, fitBounds() { return this; }, removeLayer() {}, closePopup() {}, on() {} };
const estado = { todas: [], yo: null, datos: { modo: 'simulacion', vehiculos: [] }, trenes: [], seguido: null, tramos: {} };
const s = m.crearSeguir({ estado, mapa, capas: [{ addTo() {} }], fuera: { alternarHoja() {}, repintar() {}, abrirVista() {}, abrirParadaDe() {}, abrirLinea() {} } });
s.iniciar();
const seg = { viaje: 'v1', parada: 'euskotren:1', grupo: 'euskotren', linea: 'E1', operador: 'euskotren', destino: 'Hendaia', color: '#1747a6', hora: '10:13',
  minutos: 9, pasando: false, posicion: true, origen: 'cerca' };
const out = {};
s.empezar(seg);
out.abierta = { foco: document.activeElement?.id, scroll: cuerpo.scrollTop };
s.cerrar();
out.cerrada = { foco: document.activeElement?.id, scroll: cuerpo.scrollTop, hoja: e['#hoja-buses'].dataset.pos };
// La fila ya no está (la lista se refrescó sin ella): el foco, al asa de la hoja
cuerpo.scrollTop = 30;
s.empezar(seg);
filas = [];
s.cerrar();
out.sinFila = { foco: document.activeElement?.id, scroll: cuerpo.scrollTop };
console.log(JSON.stringify(out));
process.exit(0);
"""


def _ejecutar(harnes):
    node = shutil.which('node')
    assert node, 'hace falta Node (la CI de GitHub lo trae)'
    with tempfile.TemporaryDirectory() as d:
        guion = Path(d) / 'vuelta.mjs'
        guion.write_text(harnes, encoding='utf-8')
        r = subprocess.run([node, str(guion), str(FRONTAL)], capture_output=True, text=True, timeout=60, check=False)
    if r.returncode != 0:
        raise AssertionError(r.stderr[-2000:])
    return json.loads(r.stdout.strip().splitlines()[-1])


class TestVueltaDeSeguir458(unittest.TestCase):
    _salida = None

    @property
    def s(self):
        if TestVueltaDeSeguir458._salida is None:
            TestVueltaDeSeguir458._salida = _ejecutar(HARNES)
        return TestVueltaDeSeguir458._salida

    def test_al_cerrar_la_lista_vuelve_a_su_scroll_con_la_fila_cortada(self):
        a, c = self.s['abierta'], self.s['cerrada']
        self.assertEqual(a['foco'], 'pb-cerrar', a)
        self.assertEqual(c['foco'], 'fila-e1', f'el foco vuelve a la fila de la que venías: {c}')
        self.assertEqual(c['scroll'], 30, f'la lista queda como estaba, sin subir la fila cortada: {c}')
        self.assertEqual(c['hoja'], 'reposo', c)
        v = self.s['sinFila']        # si la fila ya no está, al asa de la hoja, también sin mover la lista
        self.assertEqual(v['foco'], 'hoja-asa', v)
        self.assertEqual(v['scroll'], 30, v)


if __name__ == '__main__':
    unittest.main()
