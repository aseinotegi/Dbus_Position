"""#391 E (orden de la dirección, punto 3): en la ficha de una línea, cada parada de «Todas las paradas» es un botón que lleva al
mapa con el recorrido de la línea, la parada en el centro de lo que se ve a zoom 17 y su ficha abierta. Atrás (capa 'parada-linea'
de capa.js, nunca history.back()) vuelve a la ficha como estaba; cambiar de pestaña a mano descarta esa vuelta. «Cerca de ti» va
debajo de los botones: si llega tarde, no los mueve. Se ejecutan lineas.js y lineasmapa.js en Node con un DOM mínimo."""

import json
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

FRONTAL = Path(__file__).resolve().parents[3] / 'operadores' / 'dbus' / 'frontend'

COMUN = r"""
const dir = process.argv[2];
globalThis.t = (k, p) => (p ? Object.entries(p).reduce((s, [a, b]) => s.replaceAll(`{${a}}`, b), k) : k);
globalThis.tn = (n, a, b, p = {}) => t(n === 1 ? a : b, { n, ...p });
globalThis.localStorage = { getItem: () => null, setItem() {} };
const oyentes = [];
globalThis.addEventListener = (tipo, fn) => { if (tipo === 'popstate') oyentes.push(fn); };
const historia = { pilas: 0, entradas: [{}], state: {},
  pushState(s) { this.entradas.push(s); this.state = s; this.pilas++; },
  replaceState(s) { this.entradas[this.entradas.length - 1] = s; this.state = s; } };
globalThis.history = historia;
const atras = () => { historia.entradas.pop(); historia.state = historia.entradas.at(-1) || {};
  oyentes.forEach((fn) => fn({ stopImmediatePropagation() {} })); };
const paradas = (n) => Array.from({ length: n }, (_, i) => ({ id: `dbus:${100 + i}`, nombre: `Parada ${i}`, lat: 43.3 + i / 1000, lon: -1.98, proximas: [] }));
const ficha = { operador: 'dbus', linea: 'E5', nombre: 'Amara ↔ Boulevard', grupo: 'dbus', operador_nombre: 'Dbus', modo: 'bus', color: null,
  sentidos: [{ destino: 'Amara', trazado: [[43.3, -1.98], [43.31, -1.98]], paradas: paradas(5) },
             { destino: 'Boulevard', trazado: [[43.31, -1.98], [43.3, -1.98]], paradas: paradas(4) }] };
"""

ARNES_LINEAS = COMUN + r"""
const enfocado = [];
const botones = new Map();
const cuerpo = { scrollTop: 0, ariaBusy: 'false', _html: '',
  get innerHTML() { return this._html; },
  set innerHTML(v) { this._html = v; botones.clear();
    for (const m of v.matchAll(/<button class="vl-parada-ir" data-i="(\d+)" aria-label="([^"]*)"/g))
      botones.set(m[1], { dataset: { i: m[1] }, label: m[2], clic: null, addEventListener(tipo, fn) { if (tipo === 'click') this.clic = fn; },
        focus() { enfocado.push(m[1]); } }); },
  querySelectorAll: (s) => (s === '.vl-parada-ir' ? [...botones.values()] : []),
  querySelector: (s) => { const m = s.match(/^\.vl-parada-ir\[data-i="(\d+)"\]$/); return m ? botones.get(m[1]) || null : null; } };
const generico = () => ({ innerHTML: '', onclick: null, hidden: false, dataset: {}, addEventListener() {}, querySelectorAll: () => [],
  querySelector: () => null, focus() {}, set outerHTML(v) {} });
const nodos = { '#vl-cuerpo': cuerpo };
const pestana = { oyentes: [], addEventListener(tipo, fn) { if (tipo === 'click') this.oyentes.push(fn); } };
globalThis.document = { querySelector: (q) => (nodos[q] ||= generico()), hidden: false,
  querySelectorAll: (q) => (q === '.pestana-app' ? [pestana] : q === '.vl-parada-ir' ? [...botones.values()] : []), body: { classList: { toggle() {} }, dataset: { vista: 'lineas' } } };
globalThis.fetch = async (u) => (String(u).includes('/api/plan/linea')
  ? { ok: true, status: 200, json: async () => ficha } : { ok: true, status: 200, json: async () => ({ favoritas: [] }) });
const vistas = [], alMapa = [];
const estado = { avisos: [], fav: [], yo: null };
const vl = { listas: {}, favoritas: [], filtro: '', horarios: {} };
const l = await import(dir + '/lineas.js');
const lin = l.crearLineas({ estado, L: {}, vl,
  lm: { esFavorita: () => false, verLineaEnMapa: (d, modo, extra) => { alMapa.push({ linea: d.linea, modo, parada: extra?.parada?.id ?? null }); vistas.push('mapa'); document.body.dataset.vista = 'mapa'; } },
  favoritas: { alternarFavoritaLinea() {}, pintarViendo() {} },
  horarios: { htmlHorario: () => '', pintarHorario() {}, activarHorario() {} }, verGrupo: () => true,
  fuera: { abrirVista: (v) => { vistas.push(v); document.body.dataset.vista = v; }, htmlEstacionesBici: () => '', hayEstacionesBici: () => false, cargarEstacionesBici() {} } });
const r = {};
await lin.abrirLinea('dbus', 'E5');
r.html = cuerpo.innerHTML;
r.etiquetas = [...botones.values()].map((b) => b.label);
vl.abierto = 'paradas';
cuerpo.scrollTop = 137;
botones.get('2')?.clic();
r.alMapa = [...alMapa];
r.pilas = historia.pilas;
r.marca = historia.state['parada-linea'] || null;
cuerpo.scrollTop = 0;                          // la vista oculta pierde el scroll
atras();
r.vuelta = { vistas: [...vistas], scroll: cuerpo.scrollTop, foco: [...enfocado], abierto: vl.abierto, sentido: vl.sentido,
  detalle: vl.detalle?.linea };
// Cambiar de pestaña a mano: el Atrás siguiente ya no vuelve a Líneas
vistas.length = 0; enfocado.length = 0;
botones.get('1')?.clic();
pestana.oyentes.forEach((fn) => fn());
document.body.dataset.vista = 'cerca';
const marca = historia.state['parada-linea'] ?? null;
atras();
r.trasPestana = { vistas: [...vistas], foco: [...enfocado], marca };
console.log(JSON.stringify(r));
process.exit(0);
"""

ARNES_MAPA = COMUN + r"""
const capa = () => ({ addTo() { return this; }, clearLayers() {}, addLayer() {} });
const ll = (a, b) => (Array.isArray(a) ? { lat: a[0], lng: a[1] } : { lat: a, lng: b });
const L = { layerGroup: capa, latLng: ll, latLngBounds: () => ({ extend() { return this; }, isValid: () => true }),
  polyline: () => ({ addTo() { return this; } }),
  circleMarker: () => { const m = { bindTooltip: () => m, on: () => m, addTo: () => m }; return m; } };
const llamadas = [];
const mapa = { on() {}, getZoom: () => 13, invalidateSize() {},
  getContainer: () => ({ getBoundingClientRect: () => ({ top: 0, left: 0, right: 360, bottom: 640, width: 360, height: 640 }) }),
  project: (p, z) => ({ x: p.lng * 1000, y: -p.lat * 1000 }), unproject: (q, z) => ({ lat: -q.y / 1000, lng: q.x / 1000 }),
  setView: (c, z) => llamadas.push(['setView', z]), fitBounds: () => llamadas.push(['fitBounds']) };
globalThis.document = { querySelector: () => null, querySelectorAll: () => [], body: { classList: { toggle() {} }, dataset: { vista: 'lineas' } } };
const abiertas = [], vistas = [];
let soltar;
const m = await import(dir + '/lineasmapa.js');
const estado = { yo: null, todas: [] };
const lm = m.crearLineasMapa({ estado, L, mapa, vl: { favoritas: [] }, zoomDetalleParadas: 15, fuera: {
  actualizarParadasPorZoom() {}, pintarBici() {}, pintar() {}, pintarTrenes() {}, cargarFavoritas() {},
  abrirParadaDe: (p) => { abiertas.push(p); estado.paradaAbierta = { ids: [p.id] }; return new Promise((ok) => { soltar = ok; }); },
  abrirVista: (v) => { vistas.push(v); document.body.dataset.vista = v; } } });
const r = {};
const p = ficha.sentidos[0].paradas[2];
const fin = lm.verLineaEnMapa(ficha, 'completo', { parada: p });
r.antesDeCargar = [...llamadas];
soltar?.();
await fin;
r.llamadas = [...llamadas];
r.abiertas = abiertas.map((x) => ({ id: x.id, grupo: x.grupo, tipo: x.tipo }));
r.vistas = [...vistas];
r.modo = lm.modoDe(ficha);
r.foco = lm.lineaFoco()?.linea ?? null;
llamadas.length = 0;
lm.verLineaEnMapa(ficha, 'completo');          // sin parada: como siempre, la línea entera
r.sinParada = [...llamadas];
console.log(JSON.stringify(r));
process.exit(0);
"""


def ejecutar(test, arnes):
    node = shutil.which('node')
    test.assertIsNotNone(node, 'hace falta Node para ejecutar el frontal (la CI de GitHub lo trae)')
    with tempfile.TemporaryDirectory() as d:
        guion = Path(d) / 'arnes.mjs'
        guion.write_text(arnes, encoding='utf-8')
        r = subprocess.run([node, str(guion), str(FRONTAL)], capture_output=True, text=True, timeout=60, check=False)
    test.assertEqual(r.returncode, 0, r.stderr[-2000:])
    return json.loads(r.stdout.strip().splitlines()[-1])


class TestParadaDeLineaEnMapa391(unittest.TestCase):
    _lineas = None
    _mapa = None

    @property
    def lin(self):
        if TestParadaDeLineaEnMapa391._lineas is None:
            TestParadaDeLineaEnMapa391._lineas = ejecutar(self, ARNES_LINEAS)
        return TestParadaDeLineaEnMapa391._lineas

    @property
    def mapa(self):
        if TestParadaDeLineaEnMapa391._mapa is None:
            TestParadaDeLineaEnMapa391._mapa = ejecutar(self, ARNES_MAPA)
        return TestParadaDeLineaEnMapa391._mapa

    def test_cada_parada_es_un_boton_con_nombre_accesible(self):
        self.assertEqual(self.lin['etiquetas'], [f'Ver Parada {i} en el mapa' for i in range(5)])

    def test_cada_fila_dice_que_se_toca_con_un_signo_que_el_lector_no_lee(self):
        filas = re.findall(r'<li>\s*<button class="vl-parada-ir"[\s\S]*?</li>', self.lin['html'])
        self.assertEqual(len(filas), 5)
        for f in filas:
            self.assertRegex(f, r'<span class="vl-proximas">[\s\S]*</span>\s*<span class="vl-parada-flecha" aria-hidden="true">›</span>\s*</li>$',
                             'el «›», al final de la fila y fuera del lector (propuesta del probador de #399)')
        css = (FRONTAL / 'estilo.css').read_text(encoding='utf-8')
        self.assertRegex(css, r'\.vl-parada-ir::after \{ content: \'\'; position: absolute; inset: 0; \}', 'toda la fila es el botón')

    def test_tocar_una_parada_lleva_al_mapa_con_el_recorrido_y_esa_parada(self):
        self.assertEqual(self.lin['alMapa'][:1], [{'linea': 'E5', 'modo': 'completo', 'parada': 'dbus:102'}])
        self.assertEqual(self.lin['pilas'], 1, 'una entrada en el historial para que Atrás vuelva')
        self.assertTrue(str(self.lin['marca']).startswith('parada-linea-'))

    def test_atras_vuelve_a_la_ficha_como_estaba(self):
        v = self.lin['vuelta']
        self.assertEqual(v['vistas'], ['mapa', 'lineas'])
        self.assertEqual(v['scroll'], 137)
        self.assertEqual(v['foco'], ['2'], 'el foco vuelve al botón de la parada que se tocó')
        self.assertEqual((v['abierto'], v['sentido'], v['detalle']), ('paradas', 0, 'E5'))

    def test_cambiar_de_pestana_a_mano_descarta_la_vuelta(self):
        v = self.lin['trasPestana']
        self.assertEqual(v['vistas'], ['mapa'], 'el Atrás después de cambiar de pestaña no vuelve a Líneas')
        self.assertEqual(v['foco'], [])
        self.assertEqual(v['marca'], 'libre', 'la entrada queda libre (capa.js): ese Atrás no hace nada visible')

    def test_cerca_de_ti_va_debajo_de_los_botones(self):
        html = self.lin['html']
        cerca = html.index('class="vl-cerca"')
        for boton in ('id="vl-ver-mapa"', 'id="vl-paradas"', 'id="vl-horarios"'):
            self.assertLess(html.index(boton), cerca, f'si «Cerca de ti» llega tarde no debe mover {boton}')

    def test_en_el_mapa_la_parada_a_zoom_17_sin_encuadrar_la_linea(self):
        m = self.mapa
        self.assertEqual(m['abiertas'], [{'id': 'dbus:102', 'grupo': 'dbus', 'tipo': 'bus'}])
        self.assertEqual(m['vistas'], ['mapa'])
        self.assertNotIn(['fitBounds'], m['llamadas'])
        self.assertEqual(m['llamadas'], [['setView', 17], ['setView', 17]], 'centrada al abrir y otra vez cuando la ficha ha cargado')
        self.assertEqual(m['antesDeCargar'], [['setView', 17]])
        self.assertEqual((m['modo'], m['foco']), ('completo', 'E5'), 'con el recorrido completo de la línea')
        self.assertEqual(m['sinParada'], [['fitBounds']], 'sin parada, «Ver recorrido completo» sigue encuadrando la línea entera')


if __name__ == '__main__':
    unittest.main()
