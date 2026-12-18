"""Q42: en el ordenador, la ficha de una parada (una ventana de Leaflet) se salía por el borde derecho al volver a un panel.

A 900 px, con la ficha abierta en el Mapa, la pestaña Líneas abre un panel de 380 px a la izquierda: el mapa estrecha (Leaflet lo sabe
por invalidateSize, que avisa con «resize») y la ventana se quedaba donde estaba, cortada (la estrella y «zuzenean»). Ahora, con cada
cambio de tamaño del mapa, la ventana abierta se vuelve a encajar (update → autoPan). Se ejecuta paradas.js de verdad en Node.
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
await par.abrirTarjeta([43.31, -1.98], async () => '<div class="parada-card"></div>', { id: 'dbus:135', nombre: 'Boulevard', grupo: 'dbus' });
const antes = encajes;
emitir('resize', { oldSize: { x: 900, y: 800 }, newSize: { x: 520, y: 800 } });      // Mapa → Líneas: el panel estrecha el mapa
out.abierta = encajes - antes;
abiertas.clear();                                                                  // la persona la cierra
const cerrada = encajes;
emitir('resize', { oldSize: { x: 520, y: 800 }, newSize: { x: 900, y: 800 } });
out.cerrada = encajes - cerrada;
console.log(JSON.stringify(out));
"""


class TestFichaA900Q42(unittest.TestCase):
    _salida = None

    @property
    def s(self):
        if TestFichaA900Q42._salida is None:
            node = shutil.which('node')
            self.assertIsNotNone(node, 'hace falta Node (la CI de GitHub lo trae)')
            with tempfile.TemporaryDirectory() as d:
                guion = Path(d) / 'q42.mjs'
                guion.write_text(HARNES, encoding='utf-8')
                r = subprocess.run([node, str(guion), str(FRONTAL)], capture_output=True, text=True, timeout=60, check=False)
            self.assertEqual(r.returncode, 0, r.stderr[-2000:])
            TestFichaA900Q42._salida = json.loads(r.stdout.strip().splitlines()[-1])
        return TestFichaA900Q42._salida

    def test_al_estrechar_el_mapa_la_ficha_abierta_se_vuelve_a_encajar(self):
        self.assertEqual(self.s['abierta'], 1, 'con la ventana abierta, un cambio de tamaño del mapa la vuelve a encajar (autoPan)')
        self.assertEqual(self.s['cerrada'], 0, 'sin ventana abierta, nada')


if __name__ == '__main__':
    unittest.main()
