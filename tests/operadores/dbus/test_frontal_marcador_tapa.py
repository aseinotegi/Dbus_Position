"""#464: en la repetición, en el móvil, el marcador (#marcador, el 75 % del ancho a 360 px) tapaba a medias el bus que se sigue.

El encuadre de lo visible (centrar.js: rectVisible, que usan seguir un bus, la chincheta y el viaje) no contaba el marcador como algo que
tapa. Se ejecuta seguir.js de verdad en Node, con un móvil de 360×640 de mentira (como test_frontal_cerca_bus.py) y el marcador de
10 a 280 px de ancho y de 96 a 200 de alto. En directo el marcador está oculto (mide 0) y no cambia nada.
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
globalThis.t = (k, p) => (p ? Object.entries(p).reduce((s, [a, b]) => s.replaceAll(`{${a}}`, b), k) : k);
globalThis.addEventListener = () => {};
globalThis.history = { state: null, length: 2, pushState() {}, replaceState() {}, back() {} };
// El móvil de 360×640: cabecera de 56 px, la hoja recogida abajo (desde 560) y la píldora encima (de 480 a 548)
const ANCHO = 360, ALTO = 640, TOPE_PILDORA = 480;
globalThis.innerWidth = ANCHO; globalThis.innerHeight = ALTO;
const caja = (left, top, right, bottom) => ({ left, top, right, bottom, width: right - left, height: bottom - top });
const elem = (extra) => ({ hidden: false, dataset: {}, style: { setProperty() {} }, textContent: '', addEventListener() {}, focus() {}, querySelectorAll: () => [],
  getBoundingClientRect: () => caja(0, 0, 0, 0), ...extra });
const e = {};
for (const id of ['#vista-favoritos', '#pb-linea', '#pb-destino', '#pb-cuando', '#pb-etiqueta', '#pb-aviso', '#pb-siguiente', '#pb-abrir', '#pb-cerrar', '#panel-cerca']) e[id] = elem();
e['#pildora-bus'] = elem({ hidden: true, getBoundingClientRect() { return this.hidden ? caja(0, 0, 0, 0) : caja(16, TOPE_PILDORA, ANCHO - 16, 548); } });
e['#hoja-buses'] = elem({ parentElement: { getBoundingClientRect: () => caja(0, 0, ANCHO, ALTO) }, getBoundingClientRect: () => caja(0, 560, ANCHO, ALTO) });
e['.cabecera'] = elem({ getBoundingClientRect: () => caja(0, 0, ANCHO, 56) });
// El marcador de la repetición (#317): a 360 px, el 75 % del ancho, bajo la cabecera y la franja; oculto en directo (mide 0)
let conMarcador = true;
e['#marcador:not([open])'] = elem({ getBoundingClientRect: () => (conMarcador ? caja(10, 96, 280, 200) : caja(0, 0, 0, 0)) });   // plegado
globalThis.document = { querySelector: (s) => e[s] || null, querySelectorAll: () => [], addEventListener() {}, dispatchEvent() {}, activeElement: null,
  body: { dataset: { vista: 'cerca' }, classList: { toggle() {} } } };
globalThis.window = { innerWidth: ANCHO, addEventListener() {} };

const m = await import(dir + '/seguir.js');
// Un mapa de Mercator de 360×640 en (0, 0); fitBounds como Leaflet: el mayor zoom (≤ maxZoom) en que cabe en lo que dejan los márgenes
const proj = (lat, lon, z) => { const s = 256 * 2 ** z, r = lat * Math.PI / 180; return { x: (lon + 180) / 360 * s, y: (1 - Math.log(Math.tan(r) + 1 / Math.cos(r)) / Math.PI) / 2 * s }; };
const unproj = (x, y, z) => { const s = 256 * 2 ** z; return { lat: 180 / Math.PI * Math.atan(Math.sinh(Math.PI - 2 * Math.PI * y / s)), lng: x / s * 360 - 180 }; };
let centro = { lat: 43.3183, lng: -1.9812 }, zoom = 15;
const ajustes = [];
const ll = (q) => [q.lat ?? q[0], q.lng ?? q[1]];
const mapa = {
  getContainer: () => ({ getBoundingClientRect: () => caja(0, 0, ANCHO, ALTO) }), invalidateSize() {}, getCenter: () => ({ ...centro }), getZoom: () => zoom,
  latLngToContainerPoint(q) { const [a, b] = ll(q), c = proj(centro.lat, centro.lng, zoom), p = proj(a, b, zoom); return { x: p.x - c.x + ANCHO / 2, y: p.y - c.y + ALTO / 2 }; },
  setView(c, z) { centro = { lat: ll(c)[0], lng: ll(c)[1] }; zoom = z ?? zoom; return this; },
  fitBounds(b, o) {
    ajustes.push(o);
    const [sw, ne] = b, tl = o.paddingTopLeft, br = o.paddingBottomRight, libre = { x: ANCHO - tl[0] - br[0], y: ALTO - tl[1] - br[1] };
    for (zoom = o.maxZoom; zoom > 3; zoom--) { const a = proj(ne[0], sw[1], zoom), c = proj(sw[0], ne[1], zoom); if (c.x - a.x <= libre.x && c.y - a.y <= libre.y) break; }
    const a = proj(ne[0], sw[1], zoom), c = proj(sw[0], ne[1], zoom);
    centro = unproj((a.x + c.x) / 2 - (tl[0] + libre.x / 2 - ANCHO / 2), (a.y + c.y) / 2 - (tl[1] + libre.y / 2 - ALTO / 2), zoom);
    return this;
  },
  removeLayer() {}, closePopup() {}, on() {},
};
const PARADA = { id: 'dbus:135', nombre: 'Boulevard', lat: 43.3215, lon: -1.9848 };
const YO = { lat: 43.3205, lon: -1.9860 };
const estado = { todas: [PARADA], yo: YO, datos: { modo: 'directo', vehiculos: [] }, trenes: [], seguido: null, tramos: {} };
const s = m.crearSeguir({ estado, mapa, capas: [{ addTo() {} }], fuera: { alternarHoja() {}, repintar() {}, abrirVista() {}, abrirParadaDe() {}, abrirLinea() {} } });
s.iniciar();
// Lo que hace lineasmapa.js al dibujar el seguimiento: deja en `estado.seguido` lo que sabe del recorrido y llama a seguir.pintar()
const dibujar = (info) => { estado.seguido.tramoInfo = info; s.pintar(); };
const enPantalla = (q) => { const p = mapa.latLngToContainerPoint(q); return { x: Math.round(p.x), y: Math.round(p.y) }; };
const BUS = [43.3290, -1.9700], LEJOS = [43.3000, -1.9300];
const recorrido = (desde, k = 3) => ({ puntos: [desde, [(desde[0] + PARADA.lat) / 2, (desde[1] + PARADA.lon) / 2], [PARADA.lat, PARADA.lon]], paradas: k, metros: 1200 });
const pildora = () => ({ cuando: e['#pb-cuando'].textContent, aviso: e['#pb-aviso'].hidden ? null : e['#pb-aviso'].textContent, etiqueta: e['#pb-etiqueta'].textContent });
const out = {};
s.empezar({ viaje: 'T1', parada: PARADA.id, grupo: 'dbus', linea: '28', operador: 'dbus', destino: 'Amara', color: '#e2001a', hora: '14:30', minutos: 4,
  pasando: false, posicion: true, origen: 'cerca' });
dibujar({ estado: 'ok', r: recorrido(BUS), pos: BUS, desde: null });
out.repeticion = { bus: enPantalla(BUS), parada: enPantalla([PARADA.lat, PARADA.lon]), margenes: ajustes.at(-1) };
s.cerrar();
// En directo: el marcador oculto no cuenta
conMarcador = false;
s.empezar({ viaje: 'T2', parada: PARADA.id, grupo: 'dbus', linea: '28', operador: 'dbus', destino: 'Amara', color: '#e2001a', hora: '14:30', minutos: 4,
  pasando: false, posicion: true, origen: 'cerca' });
dibujar({ estado: 'ok', r: recorrido(BUS), pos: BUS, desde: null });
out.directo = { margenes: ajustes.at(-1) };
const c = await import(dir + '/centrar.js');
conMarcador = true;
out.rect = c.rectVisible(mapa).m;
conMarcador = false;
out.rectDirecto = c.rectVisible(mapa).m;
console.log(JSON.stringify(out));
process.exit(0);
"""


def _ejecutar(harnes):
    node = shutil.which('node')
    assert node, 'hace falta Node (la CI de GitHub lo trae)'
    with tempfile.TemporaryDirectory() as d:
        guion = Path(d) / 'marcador.mjs'
        guion.write_text(harnes, encoding='utf-8')
        r = subprocess.run([node, str(guion), str(FRONTAL)], capture_output=True, text=True, timeout=60, check=False)
    if r.returncode != 0:
        raise AssertionError(r.stderr[-2000:])
    return json.loads(r.stdout.strip().splitlines()[-1])


class TestMarcadorTapa464(unittest.TestCase):
    def test_en_la_repeticion_el_bus_seguido_queda_bajo_el_marcador_y_en_directo_nada_cambia(self):
        s = _ejecutar(HARNES)
        self.assertGreaterEqual(s['rect']['arriba'], 200, f'lo visible empieza bajo el marcador: {s["rect"]}')
        for k in ('bus', 'parada'):
            self.assertGreaterEqual(s['repeticion'][k]['y'], 200 + 8, f'{k} bajo el marcador (acaba en y 200): {s["repeticion"]}')
        self.assertEqual(s['rectDirecto']['arriba'], 56, f'en directo, solo la cabecera: {s["rectDirecto"]}')
        self.assertEqual(s['directo']['margenes']['paddingTopLeft'][1] < s['repeticion']['margenes']['paddingTopLeft'][1], True, s)


if __name__ == '__main__':
    unittest.main()
