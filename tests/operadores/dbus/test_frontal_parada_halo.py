"""Propuesta del probador de #399: en el mapa, la parada de la ficha abierta (tocada en el mapa o elegida desde Líneas) se distingue de las
demás del recorrido con un halo discreto, como la parada seguida en Cerca. Se ejecuta seguir.js de verdad en Node: paradas.js avisa con
el evento `garaiz:ficha` ({ids} o null) y seguir.js pone, mueve o quita el halo, debajo de las marcas y sin recibir toques.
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
globalThis.CustomEvent = class { constructor(type, o = {}) { this.type = type; this.detail = o.detail; } };
const elem = () => ({ hidden: true, dataset: {}, style: { setProperty() {} }, textContent: '', addEventListener() {}, focus() {}, getBoundingClientRect: () => ({}) });
const e = {}, oyentes = {};
globalThis.document = { querySelector: (s) => (e[s] ||= elem()), querySelectorAll: () => [], addEventListener: (tipo, fn) => { (oyentes[tipo] ||= []).push(fn); },
  dispatchEvent: (ev) => (oyentes[ev.type] || []).forEach((f) => f(ev)), body: { dataset: { vista: 'mapa' }, classList: { toggle() {} } } };
globalThis.window = { innerWidth: 360, addEventListener() {} };
const enMapa = new Set();
globalThis.L = { divIcon: (o) => o, marker: (ll, o) => { const m = { ll, o, addTo() { enMapa.add(m); return m; }, remove() { enMapa.delete(m); } }; return m; } };
const m = await import(dir + '/seguir.js');
const estado = { todas: [{ id: 'dbus:135', lat: 43.3163, lon: -1.9812 }, { id: 'euskotren:1', lat: 43.3193, lon: -1.97 }], datos: { vehiculos: [] }, trenes: [], seguido: null, tramos: {} };
const s = m.crearSeguir({ estado, mapa: { on() {}, removeLayer() {} }, capas: [], fuera: { repintar() {}, alternarHoja() {}, abrirVista() {}, abrirParadaDe() {}, abrirLinea() {} } });
s.iniciar();
const ficha = (detail) => document.dispatchEvent(new CustomEvent('garaiz:ficha', { detail }));
const ver = () => [...enMapa].map((x) => ({ ll: x.ll, pane: x.o.pane, interactive: x.o.interactive, keyboard: x.o.keyboard, clase: x.o.icon.className }));
const out = {};
ficha({ ids: ['dbus:135'] }); out.abierta = ver();
ficha({ ids: ['euskotren:9', 'euskotren:1'] }); out.otra = ver();          // una estación con varios andenes: el de la lista
ficha(null); out.cerrada = ver();
ficha({ ids: ['renfe:404'] }); out.desconocida = ver();
console.log(JSON.stringify(out));
"""

# En el móvil la ficha crece al llegar las salidas (de «Cargando…» a cuatro filas): la parada (y su halo) quedaba debajo de la ficha
HARNES_MOVIL = r"""
globalThis.t = (s, o) => (o ? s.replace(/\{(\w+)\}/g, (_, k) => o[k]) : s);
globalThis.window = { matchMedia: () => ({ matches: true }) };
const el = () => ({ hidden: true, innerHTML: '', offsetHeight: 60, onclick: null, dataset: {}, querySelectorAll: () => [], querySelector: () => null,
  getBoundingClientRect: () => ({ top: 800 - 60 }) });
const els = {};
globalThis.document = { querySelector: (s) => (els[s] ||= el()), createElement: () => ({ className: '', innerHTML: '' }), addEventListener() {}, dispatchEvent() {}, body: { dataset: {} } };
globalThis.CustomEvent = class { constructor(type, o = {}) { this.type = type; this.detail = o.detail; } };
const capa = () => ({ addTo() { return this; }, remove() {}, clearLayers() {}, addLayers() {}, addLayer() {}, removeLayer() {}, removeLayers() {}, on() { return this; }, hasLayer: () => false });
const L = { markerClusterGroup: capa, layerGroup: capa, divIcon: (o) => o, latLng: (a, b) => [a, b], marker: () => ({ on() { return this; } }) };
let desplazado = 0;
const mapa = { on() {}, getZoom: () => 17, setView() {}, hasLayer: () => false, getSize: () => ({ y: 800 }), getContainer: () => ({ getBoundingClientRect: () => ({ top: 0 }) }),
  panBy: (d) => { desplazado -= d[1]; }, latLngToContainerPoint: ([lat]) => ({ x: 0, y: lat + desplazado }), closePopup() {} };
const { crearParadas } = await import(process.argv[2] + '/paradas.js');
const par = crearParadas({ estado: { seleccion: new Set(), todas: [] }, L, mapa, params: new URLSearchParams(), verGrupo: () => true, lineaFoco: () => null,
  lineasActivas: () => [], avisosParada: () => [], htmlAvisosTarjeta: () => '', etiquetaSalida: () => '', enfocarBus: () => {}, tus: { ponerEstrella() {} }, alAbrir() {} });
const hoja = document.querySelector('#hoja-parada');
await par.abrirTarjeta([400, 0], async () => { hoja.getBoundingClientRect = () => ({ top: 800 - 460 }); return '<div class="parada-card"></div>'; },
  { id: 'dbus:135', nombre: 'Boulevard', grupo: 'dbus' });
console.log(JSON.stringify({ yParada: mapa.latLngToContainerPoint([400]).y, bordeFicha: hoja.getBoundingClientRect().top }));
"""

# Probador de #409: con el enlace ?parada=135 (QR de la marquesina) la parada quedaba bajo su ficha a 360×640. abrirParadaDelEnlace iba a la
# parada con un zoom animado que acababa después de cargar la ficha y recentraba la parada en el mapa, deshaciendo dejarVisible. El mapa
# falso hace lo mismo que Leaflet: una vista animada vuelve a centrar la parada al acabar su animación
HARNES_ENLACE = HARNES_MOVIL.split("const { crearParadas }")[0].replace("setView() {},", "setView: (c, z, o) => { if (!o || o.animate !== false) animada = true; else desplazado = 0; },") + r"""
let animada = false;
globalThis.fetch = async () => ({ ok: true, status: 200, json: async () => ({ id: '135', nombre: 'Boulevard', grupos: [{ linea: '28', destino: 'Amara', pasos: [{ minutos: 4, origen: 'gps' }] }] }) });
const { crearParadas } = await import(process.argv[2] + '/paradas.js');
const hoja = document.querySelector('#hoja-parada');
const cuerpo = document.querySelector('#hoja-parada-cuerpo');
let html = '';
Object.defineProperty(cuerpo, 'innerHTML', { get: () => html, set: (v) => { html = v; if (v.includes('parada-card')) hoja.getBoundingClientRect = () => ({ top: 800 - 460 }); } });
const par = crearParadas({ estado: { seleccion: new Set(), todas: [{ id: 'dbus:135', nombre: 'Boulevard', lat: 400, lon: 0, grupo: 'dbus', tipo: 'bus' }] }, L, mapa,
  params: new URLSearchParams('parada=135'), verGrupo: () => true, lineaFoco: () => null, lineasActivas: () => [], avisosParada: () => [], htmlAvisosTarjeta: () => '',
  etiquetaSalida: () => '', enfocarBus: () => {}, tus: { ponerEstrella() {} }, alAbrir() {} });
par.abrirParadaDelEnlace();
await new Promise((r) => setTimeout(r, 50));
if (animada) desplazado = 0;                         // acaba la animación del zoom: la parada, otra vez en el centro
console.log(JSON.stringify({ yParada: mapa.latLngToContainerPoint([400]).y, bordeFicha: hoja.getBoundingClientRect().top, cargada: html.includes('parada-card') }));
"""


class TestHaloParadaElegida(unittest.TestCase):
    _salida = None

    @property
    def s(self):
        if TestHaloParadaElegida._salida is None:
            node = shutil.which('node')
            self.assertIsNotNone(node, 'hace falta Node (la CI de GitHub lo trae)')
            with tempfile.TemporaryDirectory() as d:
                guion = Path(d) / 'halo.mjs'
                guion.write_text(HARNES, encoding='utf-8')
                r = subprocess.run([node, str(guion), str(FRONTAL)], capture_output=True, text=True, timeout=60, check=False)
            self.assertEqual(r.returncode, 0, r.stderr[-2000:])
            TestHaloParadaElegida._salida = json.loads(r.stdout.strip().splitlines()[-1])
        return TestHaloParadaElegida._salida

    def test_la_parada_de_la_ficha_abierta_lleva_un_halo_que_no_se_toca(self):
        self.assertEqual(self.s['abierta'], [{'ll': [43.3163, -1.9812], 'pane': 'tramos', 'interactive': False, 'keyboard': False, 'clase': 'parada-elegida'}])

    def test_otra_ficha_mueve_el_halo_y_cerrarla_lo_quita(self):
        self.assertEqual([x['ll'] for x in self.s['otra']], [[43.3193, -1.97]], 'un solo halo, en la parada nueva')
        self.assertEqual(self.s['cerrada'], [], 'sin ficha, sin halo')
        self.assertEqual(self.s['desconocida'], [], 'una parada que no está en el mapa: sin halo')

    def test_el_halo_es_discreto_y_no_recibe_toques(self):
        css = (FRONTAL / 'estilo.css').read_text(encoding='utf-8')
        self.assertIn('.parada-elegida {', css)
        regla = css[css.index('.parada-elegida {'):].split('}', 1)[0]
        self.assertIn('pointer-events: none', regla)
        self.assertIn('border-radius: 50%', regla)


class TestParadaSobreSuFicha(unittest.TestCase):
    def test_en_el_movil_la_parada_queda_por_encima_de_su_ficha_ya_cargada(self):
        node = shutil.which('node')
        self.assertIsNotNone(node, 'hace falta Node (la CI de GitHub lo trae)')
        with tempfile.TemporaryDirectory() as d:
            guion = Path(d) / 'movil.mjs'
            guion.write_text(HARNES_MOVIL, encoding='utf-8')
            r = subprocess.run([node, str(guion), str(FRONTAL)], capture_output=True, text=True, timeout=60, check=False)
        self.assertEqual(r.returncode, 0, r.stderr[-2000:])
        v = json.loads(r.stdout.strip().splitlines()[-1])
        self.assertLessEqual(v['yParada'], v['bordeFicha'] - 40, f'la parada (y su halo), a la vista sobre la ficha: {v}')


    def test_con_el_enlace_de_la_parada_tambien_queda_por_encima_de_su_ficha(self):
        node = shutil.which('node')
        self.assertIsNotNone(node, 'hace falta Node (la CI de GitHub lo trae)')
        with tempfile.TemporaryDirectory() as d:
            guion = Path(d) / 'enlace.mjs'
            guion.write_text(HARNES_ENLACE, encoding='utf-8')
            r = subprocess.run([node, str(guion), str(FRONTAL)], capture_output=True, text=True, timeout=60, check=False)
        self.assertEqual(r.returncode, 0, r.stderr[-2000:])
        v = json.loads(r.stdout.strip().splitlines()[-1])
        self.assertTrue(v['cargada'], v)
        self.assertLessEqual(v['yParada'], v['bordeFicha'] - 40, f'con ?parada=, la parada (y su halo) sobre la ficha: {v}')


if __name__ == '__main__':
    unittest.main()
