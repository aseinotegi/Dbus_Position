"""#331 (pieza 6 del plan de los premios): en el mapa, el tren con posición GPS se distingue del de posición estimada sin depender solo del
color («≈» y borde discontinuo), y lo dicen su `title` y su ficha al tocarlo. Orden de la dirección #444 (punto 2): sin la leyenda
flotante «Posición estimada» sobre el mapa, que el director leyó como un aviso sobre su ubicación. Se ejecuta trenes.js de verdad en Node.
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
// Cualquier elemento que trenes.js pida al documento apunta lo que se le escribe: nada fuera de las marcas puede decir «Posición …»
const escrito = [];
const elemento = () => ({ set innerHTML(v) { escrito.push(String(v)); }, get innerHTML() { return ''; }, set textContent(v) { escrito.push(String(v)); },
  set hidden(v) {}, get hidden() { return true; }, classList: { add() {}, remove() {}, toggle() {} }, setAttribute() {}, addEventListener() {} });
globalThis.document = { querySelector: () => elemento(), getElementById: () => elemento(), querySelectorAll: () => [], addEventListener() {}, body: { dataset: {} } };
const marcas = [];
const capa = () => ({ addTo() { return this; }, clearLayers() {}, addLayer() {}, on() { return this; } });
const L = { layerGroup: capa, canvas: () => ({}), divIcon: (o) => o, latLng: (a, b) => [a, b], polyline: () => capa(),
  marker: (p, o) => { const m = { p, o, on() { return m; }, addTo() { marcas.push(m); return m; } }; return m; } };
let zoom = 15, caja = { s: 43.2, n: 43.4, o: -2.1, e: -1.8 };
const oyentes = {};
const mapa = { on: (ev, f) => { (oyentes[ev] ||= []).push(f); }, getZoom: () => zoom, addLayer() {},
  getBounds: () => ({ contains: ([a, b]) => a >= caja.s && a <= caja.n && b >= caja.o && b <= caja.e }) };
const { crearTrenes, htmlTren } = await import(process.argv[2] + '/trenes.js');
const GPS = { grupo: 'renfe', linea: 'C1', destino: 'Irun', operador: 'Renfe', lat: 43.32, lon: -1.98, viaje: 'r1', fuente: 'gps', tiempo_real: true };
const EST = { grupo: 'euskotren', linea: 'E1', destino: 'Hendaia', operador: 'Euskotren', lat: 43.31, lon: -1.97, viaje: 'e1', fuente: 'estimada', tiempo_real: true };
const estado = { trenes: [GPS, EST], vias: false };
const tr = crearTrenes({ estado, L, mapa, GRUPOS: { renfe: { color: '#d52b1e' }, euskotren: { color: '#1747a6' } }, nuevoCluster: () => capa(),
  verGrupo: () => true, lineaFoco: () => null, vehiculoVisible: () => true, vehiculoEnMapa: () => true, colorLinea: () => '#555', abrirTarjeta() {}, alCargar() {} });
const out = {};
const marca = (l) => { const m = marcas.filter((x) => x.o.title.startsWith(l)).at(-1); return { clase: m.o.icon.className, html: m.o.icon.html, titulo: m.o.title }; };
tr.pintarTrenes();
out.gps = marca('C1'); out.estimada = marca('E1');
estado.trenes = [EST]; tr.pintarTrenes();
caja = { s: 0, n: 1, o: 0, e: 1 }; (oyentes.moveend || []).forEach((f) => f());
zoom = 12; (oyentes.moveend || []).forEach((f) => f());
out.escrito = escrito;
out.fichaEstimada = htmlTren(EST); out.fichaGps = htmlTren(GPS);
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

    def test_no_hay_leyenda_flotante_sobre_el_mapa(self):
        # #444: la pastilla «Posición estimada» abajo a la izquierda se leía como un aviso de tu ubicación. Ni con trenes a la vista
        # ni sin ellos se escribe en el documento nada que diga «Posición …»
        fuera = [x for x in self.s['escrito'] if 'Posición' in x]
        self.assertEqual(fuera, [], f'nada flotante sobre el mapa dice «Posición GPS» o «Posición estimada»: {fuera}')
        self.assertNotIn('leyenda-trenes', (FRONTAL / 'index.html').read_text(encoding='utf-8'), 'sin el hueco de la leyenda')
        self.assertNotIn('.leyenda-trenes', (FRONTAL / 'estilo.css').read_text(encoding='utf-8'))

    def test_al_tocar_el_tren_su_ficha_dice_de_donde_sale_la_posicion(self):
        self.assertIn('Posición estimada con su horario y su retraso real', self.s['fichaEstimada'], 'al tocar el tren estimado, lo explica')
        self.assertIn('Posición GPS de hace', self.s['fichaGps'])

    def test_textos_en_euskera_e_ingles(self):
        i18n = ''.join((FRONTAL / f).read_text(encoding='utf-8') for f in ('i18n.js', 'i18n-eu.js', 'i18n-en.js'))   # el catálogo partido (#424)
        for clave in ('Posición GPS', 'Posición estimada'):
            self.assertEqual(i18n.count(f"'{clave}':"), 2, f'«{clave}» en euskera y en inglés (los usa el `title` del tren)')


if __name__ == '__main__':
    unittest.main()
