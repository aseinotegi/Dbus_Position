"""#331 (pieza 6 del plan de los premios): en el mapa, el tren con posición GPS se distingue del de posición estimada sin depender solo del
color, y una leyenda dice qué es cada uno. La leyenda es verdad: solo dice «Posición GPS» si alguno de los trenes que se ven la trae
(`fuente: 'gps'` de /api/plan/vehiculos), y no sale sin trenes a la vista. Se ejecuta trenes.js de verdad en Node.
"""

import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

FRONTAL = Path(__file__).resolve().parents[3] / 'operadores' / 'dbus' / 'frontend'

HARNES = r"""
globalThis.window = { t: (s) => s, matchMedia: () => ({ matches: false }) };
globalThis.t = window.t;
const leyenda = { hidden: true, innerHTML: '' };
globalThis.document = { querySelector: (s) => (s === '#leyenda-trenes' ? leyenda : null), querySelectorAll: () => [], addEventListener() {}, body: { dataset: {} } };
const marcas = [];
const capa = () => ({ addTo() { return this; }, clearLayers() {}, addLayer() {}, on() { return this; } });
const L = { layerGroup: capa, canvas: () => ({}), divIcon: (o) => o, latLng: (a, b) => [a, b], polyline: () => capa(),
  marker: (p, o) => { const m = { p, o, on() { return m; }, addTo() { marcas.push(m); return m; } }; return m; } };
let zoom = 15, caja = { s: 43.2, n: 43.4, o: -2.1, e: -1.8 };
const oyentes = {};
const mapa = { on: (ev, f) => { (oyentes[ev] ||= []).push(f); }, getZoom: () => zoom, addLayer() {},
  getBounds: () => ({ contains: ([a, b]) => a >= caja.s && a <= caja.n && b >= caja.o && b <= caja.e }) };
const { crearTrenes, htmlLeyendaTrenes } = await import(process.argv[2] + '/trenes.js');
const GPS = { grupo: 'renfe', linea: 'C1', destino: 'Irun', operador: 'Renfe', lat: 43.32, lon: -1.98, viaje: 'r1', fuente: 'gps', tiempo_real: true };
const EST = { grupo: 'euskotren', linea: 'E1', destino: 'Hendaia', operador: 'Euskotren', lat: 43.31, lon: -1.97, viaje: 'e1', fuente: 'estimada', tiempo_real: true };
const estado = { trenes: [GPS, EST], vias: false };
const tr = crearTrenes({ estado, L, mapa, GRUPOS: { renfe: { color: '#d52b1e' }, euskotren: { color: '#1747a6' } }, nuevoCluster: () => capa(),
  verGrupo: () => true, lineaFoco: () => null, vehiculoVisible: () => true, vehiculoEnMapa: () => true, colorLinea: () => '#555', abrirTarjeta() {}, alCargar() {} });
const out = {};
const marca = (l) => { const m = marcas.filter((x) => x.o.title.startsWith(l)).at(-1); return { clase: m.o.icon.className, html: m.o.icon.html, titulo: m.o.title }; };
tr.pintarTrenes();
out.gps = marca('C1'); out.estimada = marca('E1');
out.ambas = { hidden: leyenda.hidden, html: leyenda.innerHTML };
estado.trenes = [EST]; tr.pintarTrenes();
out.soloEstimada = { hidden: leyenda.hidden, html: leyenda.innerHTML };
caja = { s: 0, n: 1, o: 0, e: 1 }; oyentes.moveend.forEach((f) => f());
out.fuera = { hidden: leyenda.hidden, html: leyenda.innerHTML };
caja = { s: 43.2, n: 43.4, o: -2.1, e: -1.8 }; zoom = 12; oyentes.moveend.forEach((f) => f());
out.deLejos = { hidden: leyenda.hidden };
out.pura = [htmlLeyendaTrenes(false, false), htmlLeyendaTrenes(true, false).includes('Posición GPS')];
console.log(JSON.stringify(out));
"""


class TestTrenRealOEstimado331(unittest.TestCase):
    _salida = None

    @property
    def s(self):
        if TestTrenRealOEstimado331._salida is None:
            node = shutil.which('node')
            self.assertIsNotNone(node, 'hace falta Node (la CI de GitHub lo trae)')
            with tempfile.TemporaryDirectory() as d:
                guion = Path(d) / 'trenes.mjs'
                guion.write_text(HARNES, encoding='utf-8')
                r = subprocess.run([node, str(guion), str(FRONTAL)], capture_output=True, text=True, timeout=60, check=False)
            self.assertEqual(r.returncode, 0, r.stderr[-2000:])
            TestTrenRealOEstimado331._salida = json.loads(r.stdout.strip().splitlines()[-1])
        return TestTrenRealOEstimado331._salida

    def test_el_tren_estimado_se_distingue_sin_depender_del_color(self):
        g, e = self.s['gps'], self.s['estimada']
        self.assertIn('estimada', e['clase'])
        self.assertNotIn('estimada', g['clase'])
        self.assertIn('≈', e['html'], 'el estimado lleva «≈» delante de la línea')
        self.assertNotIn('≈', g['html'])
        self.assertIn('Posición estimada', e['titulo'], 'y lo dice al pasar por encima')
        self.assertIn('Posición GPS', g['titulo'])
        css = (FRONTAL / 'estilo.css').read_text(encoding='utf-8')
        self.assertIn('.tren-mapa.estimada span { border-style: dashed;', css, 'su placa, con borde discontinuo')

    def test_la_leyenda_solo_dice_gps_si_algun_tren_a_la_vista_lo_trae(self):
        a = self.s['ambas']
        self.assertFalse(a['hidden'])
        self.assertIn('Posición GPS', a['html'])
        self.assertIn('Posición estimada', a['html'])
        e = self.s['soloEstimada']
        self.assertFalse(e['hidden'])
        self.assertNotIn('Posición GPS', e['html'], f'sin trenes con GPS, la leyenda no lo promete: {e}')
        self.assertIn('Posición estimada', e['html'])

    def test_sin_trenes_a_la_vista_no_hay_leyenda(self):
        self.assertTrue(self.s['fuera']['hidden'], 'los trenes, fuera del encuadre')
        self.assertEqual(self.s['fuera']['html'], '')
        self.assertTrue(self.s['deLejos']['hidden'], 'de lejos los trenes van en burbujas: sin leyenda')
        self.assertEqual(self.s['pura'], ['', True])

    def test_textos_en_euskera_e_ingles(self):
        i18n = ''.join((FRONTAL / f).read_text(encoding='utf-8') for f in ('i18n.js', 'i18n-eu.js', 'i18n-en.js'))   # el catálogo partido (#424)
        for clave in ('Posición GPS', 'Posición estimada'):
            self.assertEqual(i18n.count(f"'{clave}':"), 2, f'«{clave}» en euskera y en inglés')
        self.assertIn('id="leyenda-trenes"', (FRONTAL / 'index.html').read_text(encoding='utf-8'))


if __name__ == '__main__':
    unittest.main()
