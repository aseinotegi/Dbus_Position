"""#405: en el ordenador, la ventana de una parada suelta con muchas líneas medía más que la pantalla (Boulevard, 12 líneas: 665 px, con
el nombre fuera por arriba a 1280×720). Solo la lista de una pila tenía el tope del 60 % del alto del mapa con desplazamiento dentro; ahora
también la parada suelta, y el tope se rehace si el mapa cambia de alto. Se ejecuta paradas.js de verdad en Node.
"""

import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

FRONTAL = Path(__file__).resolve().parents[3] / 'operadores' / 'dbus' / 'frontend'

HARNES = r"""
globalThis.t = (s, o) => (o ? s.replace(/\{(\w+)\}/g, (_, k) => o[k]) : s);
globalThis.window = { matchMedia: () => ({ matches: false }) };        // pantalla ancha: la ficha es una ventana de Leaflet
const el = () => ({ hidden: true, innerHTML: '', offsetHeight: 0, onclick: null, dataset: {}, querySelectorAll: () => [], querySelector: () => null });
const els = {};
globalThis.document = { querySelector: (s) => (els[s] ||= el()), createElement: () => ({ className: '', innerHTML: '' }), addEventListener() {}, body: { dataset: {} } };
const capa = () => ({ addTo() { return this; }, remove() {}, clearLayers() {}, addLayers() {}, addLayer() {}, removeLayer() {}, removeLayers() {}, on() { return this; }, hasLayer: () => false });
const oyentes = {}, abiertas = new Set();
let encajes = 0;
const L = { markerClusterGroup: capa, layerGroup: capa, divIcon: (o) => o, latLng: (a, b) => [a, b], marker: () => ({ on() { return this; } }),
  popup: (o) => ({ o, options: o, setLatLng() { return this; }, setContent() { return this; }, openOn() { abiertas.add(this); return this; }, getElement: () => el(), update() { encajes++; } }) };
const mapa = { on: (ev, f) => { (oyentes[ev] ||= []).push(f); }, getZoom: () => 17, setView() {}, getSize: () => ({ x: 520, y: 800 }), hasLayer: (x) => abiertas.has(x),
  getContainer: () => ({ getBoundingClientRect: () => ({ top: 0 }) }), panBy() {}, closePopup() {} };
const emitir = (ev, e = {}) => (oyentes[ev] || []).forEach((f) => f(e));
const { crearParadas } = await import(process.argv[2] + '/paradas.js');
const par = crearParadas({ estado: { seleccion: new Set(), todas: [] }, L, mapa, params: new URLSearchParams(), verGrupo: () => true, lineaFoco: () => null,
  lineasActivas: () => [], avisosParada: () => [], htmlAvisosTarjeta: () => '', etiquetaSalida: () => '', enfocarBus: () => {}, tus: { ponerEstrella() {} }, alAbrir() {} });
const out = {};
let alto = 720;
mapa.getSize = () => ({ x: 1280, y: alto });
const ultima = () => [...abiertas].at(-1);
await par.abrirTarjeta([43.31, -1.98], async () => '<div class="parada-card"></div>', { id: 'dbus:135', nombre: 'Boulevard', grupo: 'dbus' });
out.suelta = ultima().o.maxHeight ?? null;
alto = 700;                                                                        // la ventana del navegador, más baja
emitir('resize', { oldSize: { x: 1280, y: 720 }, newSize: { x: 1280, y: 700 } });
out.trasResize = ultima().o.maxHeight ?? null;
abiertas.clear();
alto = 800;
await par.abrirTarjeta([43.31, -1.98], async () => '<ul class="pila-lista"></ul>', null, { alMostrar() {} });
out.pila = ultima().o.maxHeight ?? null;
// El enlace ?parada=135 (QR de la marquesina): el mapa va a la parada sin animar; con el zoom animado, el autoPan de la ventana se perdía
process.on('unhandledRejection', () => {});
const vistas = [];
mapa.setView = (...a) => { vistas.push(a); };
const enlace = crearParadas({ estado: { seleccion: new Set(), todas: [{ id: 'dbus:135', nombre: 'Boulevard', lat: 43.31, lon: -1.98, grupo: 'dbus', tipo: 'bus' }] }, L, mapa,
  params: new URLSearchParams('parada=135'), verGrupo: () => true, lineaFoco: () => null, lineasActivas: () => [], avisosParada: () => [], htmlAvisosTarjeta: () => '',
  etiquetaSalida: () => '', enfocarBus: () => {}, tus: { ponerEstrella() {} }, alAbrir() {} });
try { enlace.abrirParadaDelEnlace(); } catch { /* lo que viene después (cargar las salidas) no se mira aquí */ }
out.enlace = vistas[0] || null;
console.log(JSON.stringify(out));
"""


class TestFichaSuelta405(unittest.TestCase):
    _salida = None

    @property
    def s(self):
        if TestFichaSuelta405._salida is None:
            node = shutil.which('node')
            self.assertIsNotNone(node, 'hace falta Node (la CI de GitHub lo trae)')
            with tempfile.TemporaryDirectory() as d:
                guion = Path(d) / 'suelta.mjs'
                guion.write_text(HARNES, encoding='utf-8')
                r = subprocess.run([node, str(guion), str(FRONTAL)], capture_output=True, text=True, timeout=60, check=False)
            self.assertEqual(r.returncode, 0, r.stderr[-2000:])
            TestFichaSuelta405._salida = json.loads(r.stdout.strip().splitlines()[-1])
        return TestFichaSuelta405._salida

    def test_la_ventana_de_una_parada_suelta_no_pasa_del_60_por_ciento_del_mapa(self):
        self.assertEqual(self.s['suelta'], 432, 'a 720 px de alto, como mucho 432 y lo demás se desplaza dentro')

    def test_el_tope_se_rehace_si_el_mapa_cambia_de_alto_y_la_pila_lo_conserva(self):
        self.assertEqual(self.s['trasResize'], 420, 'el mapa, de 720 a 700 px de alto')
        self.assertEqual(self.s['pila'], 480, 'la lista de una pila, con su tope de siempre')

    def test_el_enlace_de_una_parada_va_sin_animar_para_que_la_ventana_encaje(self):
        v = self.s['enlace']
        self.assertIsNotNone(v, 'el enlace lleva el mapa a la parada')
        self.assertEqual(v[1], 17)
        self.assertEqual((v[2] or {}).get('animate') if len(v) > 2 else None, False, f'sin animar: {v}')


if __name__ == '__main__':
    unittest.main()
