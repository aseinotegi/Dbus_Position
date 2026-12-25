"""#520: el aviso nuestro de horarios sin publicar (fuente garaiz, «Aún no hay horarios publicados a partir del 1 de enero…»)
tiene que verse en la ficha de una parada **sin salidas próximas**: desde el 1/1, las paradas de los urbanos sin horario estarán así
justo cuando más falta hace. La tarjeta lo busca entre todas las líneas que pasan por la parada (`lineas_parada` de /api/plan/parada,
forma prevista `[{operador_id, grupo, linea}]`) y no solo entre las que salen.

- El aviso de vigencia va abierto, en una línea, como el festivo estimado; los del operador siguen plegados («⚠ 1 aviso»).
- Por operador y línea, no por grupo: «urbano» es de varios operadores y la L1 de Eibar no es la de Zarautz.
- Tus paradas (Favoritos) enseña el de vigencia encima de sus salidas, también sin ninguna.
- En Tus líneas, la «!» dice «Hay avisos» (el de vigencia no es del operador).
Se ejecutan salidas.js, paradas.js y tusparadas.js en Node con un DOM mínimo.
"""

import json
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

FRONTAL = Path(__file__).resolve().parents[3] / 'operadores' / 'dbus' / 'frontend'

TEXTO = {
    'es': 'Aún no hay horarios publicados a partir del 1 de enero. Puede que la línea circule igualmente',
    'eu': 'Urtarrilaren 1etik aurrerako ordutegiak ez dira oraindik argitaratu. Baliteke linea hala ere ibiltzea',
    'en': 'No timetables published yet from 1 January. The line may still run',
}

ARNES = r"""
const vm = await import('node:vm'), fs = await import('node:fs');
const dir = process.argv[2], TEXTO = JSON.parse(process.argv[3]);
const ctx = {}; vm.createContext(ctx);
vm.runInContext(['i18n-eu.js', 'i18n-en.js'].map((f) => fs.readFileSync(dir + '/' + f, 'utf8')).join('\n') + '\nglobalThis.__d = { eu: EU, en: EN };', ctx);
const DIC = ctx.__d;
globalThis.idioma = 'es';
globalThis.t = (k, p) => { const s = (idioma === 'es' ? k : DIC[idioma][k] ?? k); return p ? Object.entries(p).reduce((a, [x, y]) => a.replaceAll(`{${x}}`, y), s) : s; };
globalThis.tn = (n, a, b, p = {}) => t(n === 1 ? a : b, { n, ...p });
globalThis.localStorage = { getItem: () => null, setItem() {} };
globalThis.addEventListener = () => {};
globalThis.history = { state: {}, pushState() {}, replaceState() {} };
globalThis.window = { matchMedia: () => ({ matches: false }) };
globalThis.setInterval = () => 0;
const abiertos = (html) => [...html.matchAll(/<p class="vl-aviso-dia[^"]*">([\s\S]*?)<\/p>/g)].map((m) => m[1].replace(/<[^>]+>/g, '').trim());
const plegados = (html) => [...html.matchAll(/<summary>([\s\S]*?)<\/summary>/g)].map((m) => m[1].trim());

const generico = () => ({ innerHTML: '', onclick: null, hidden: false, dataset: {}, scrollTop: 0, offsetHeight: 0, className: '',
  addEventListener() {}, querySelectorAll: () => [], querySelector: () => null, focus() {}, closest: () => null, set outerHTML(v) {} });
const nodos = {};
globalThis.document = { querySelector: (q) => (nodos[q] ||= generico()), querySelectorAll: () => [], createElement: () => generico(),
  addEventListener() {}, hidden: false, activeElement: null, body: { classList: { toggle() {} }, dataset: { vista: 'favoritos' } } };
let respuestas = {};
globalThis.fetch = async (u) => ({ ok: true, status: 200, headers: { get: () => null },
  json: async () => respuestas[new URL(String(u), 'https://x.eus').searchParams.get('id')] });

const s = await import(dir + '/salidas.js');
const { crearParadas } = await import(dir + '/paradas.js');
const { crearTusParadas } = await import(dir + '/tusparadas.js');

// Los avisos como los da /api/plan/avisos el 25/12/2026
const vigencia = (operador, lineas) => ({ id: `vigencia-${operador}-todo-20270101`, operador, grupo: 'urbano', lineas, paradas: [],
  titulo: TEXTO, url: {}, fecha_utc: null, fuente: 'garaiz', sin_horario_desde: '2027-01-01' });
const avisos = [vigencia('zarauzko-hiribusa', ['L1', 'L2', 'L23', 'L3', 'L5']), vigencia('eibar', ['59-BARRIOS', '60-ARRATE']),
  { id: 'dbus-1', operador: 'dbus', grupo: 'dbus', lineas: ['5'], paradas: [], titulo: { es: 'Obras en Amara' }, url: {}, fecha_utc: '2026-12-20T10:00:00Z', fuente: 'Dbus', operador_nombre: 'Dbus' }];
const estado = { seleccion: new Set(), todas: [], avisos, yo: null };

const zarautz = { id: 'zarauzko-hiribusa:414', nombre: 'Nafarroa Kalea- Udaltzaingoa', lat: 43.28, lon: -2.17, grupo: 'urbano', tipo: 'bus' };
const base = { nombre: 'Nafarroa Kalea- Udaltzaingoa', municipio: 'Zarautz', operador: 'Zarautz', hora_local: '10:30' };
const lineaZ = (linea, extra) => ({ operador_id: 'zarauzko-hiribusa', grupo: 'urbano', linea, ...extra });
const salidaL1 = lineaZ('L1', { destino: 'Santa Barbara', color: '#0a5', pasos: [{ minutos: 6, hora: '10:36', tiempo_real: false }] });

const capa = () => ({ addTo() { return this; }, remove() {}, clearLayers() {}, addLayers() {}, addLayer() {}, removeLayer() {}, removeLayers() {}, on() { return this; }, hasLayer: () => false });
let contenido = '';
const L = { markerClusterGroup: capa, layerGroup: capa, divIcon: (o) => o, latLng: (a, b) => [a, b], marker: () => ({ on() { return this; } }),
  popup: (o) => ({ options: o, setLatLng() { return this; }, setContent(x) { contenido = typeof x === 'string' ? x : x.innerHTML; return this; },
    openOn() { return this; }, getElement: () => generico(), update() {} }) };
const mapa = { on() {}, getZoom: () => 17, setView() {}, getSize: () => ({ x: 1280, y: 800 }), hasLayer: () => false,
  getContainer: () => ({ getBoundingClientRect: () => ({ top: 0 }) }), panBy() {}, closePopup() {} };
const par = crearParadas({ estado, L, mapa, params: new URLSearchParams(), verGrupo: () => true, lineaFoco: () => null, lineasActivas: () => [],
  avisosParada: (ids, lineas) => s.avisosDeParada(estado.avisos, ids, lineas), htmlAvisosTarjeta: s.htmlAvisosTarjeta, lineasDeParada: s.lineasDeParada,
  etiquetaSalida: () => '', htmlFestivoEstimado: s.htmlFestivoEstimado, enfocarBus: () => {}, tus: { ponerEstrella() {} }, alAbrir() {} });
async function tarjeta(r) {
  respuestas = { [zarautz.id]: r };
  contenido = '';
  await par.abrirParadaDe(zarautz);
  return { abiertos: abiertos(contenido), plegados: plegados(contenido), sinPasos: contenido.includes('sin-pasos') };
}

const salida = { parada: {}, tus: {} };
for (const id of ['es', 'eu', 'en']) {
  idioma = id;
  // Hoy (25/12, festivo) en Zarautz: ninguna salida; la API da las líneas de la parada aparte
  salida.parada[id] = await tarjeta({ ...base, lineas: [], lineas_parada: [lineaZ('L1'), lineaZ('L5')] });
}
idioma = 'es';
salida.parada.sinCampo = await tarjeta({ ...base, lineas: [] });
salida.parada.conSalidas = await tarjeta({ ...base, lineas: [salidaL1] });
salida.parada.conSalidasYCampo = await tarjeta({ ...base, lineas: [salidaL1], lineas_parada: [lineaZ('L1'), lineaZ('L5')] });
// Otro urbano con una «L1» (mismo grupo, otro operador): el aviso de Zarautz no es suyo
salida.parada.otroUrbano = await tarjeta({ ...base, lineas: [], lineas_parada: [{ operador_id: 'otro-urbano', grupo: 'urbano', linea: 'L1' }] });

// Emparejamiento puro
salida.deParada = {
  mismoOperador: s.avisosDeParada(avisos, [], [['urbano', 'L1', 'zarauzko-hiribusa']]).map((a) => a.id),
  otroOperador: s.avisosDeParada(avisos, [], [['urbano', 'L1', 'eibar']]).map((a) => a.id),
  sinOperador: s.avisosDeParada(avisos, [], [['urbano', 'L1']]).map((a) => a.id),
  dbus: s.avisosDeParada(avisos, [], [['dbus', '5', 'dbus']]).map((a) => a.id),
  renfeFuera: s.lineasDeParada({ lineas: [], lineas_parada: [{ grupo: 'renfe', linea: 'C1', operador_id: 'renfe-cercanias' }, lineaZ('L1')] }),
  mezcla: s.htmlAvisosTarjeta([avisos[0], avisos[0], avisos[2]]),
};

// Tus paradas (Favoritos): la guardada de Zarautz, sin salidas
const almacen = { getItem: () => JSON.stringify([zarautz]), setItem() {} };
const tus = crearTusParadas({ estado, paradas: par, avisoBreve() {}, etiquetaSalida: () => '', refrescoMs: 1e9, almacen });
for (const id of ['es', 'eu', 'en']) {
  idioma = id;
  respuestas = { [zarautz.id]: { ...base, lineas: [], lineas_parada: [lineaZ('L1')] } };
  nodos['#tus-salidas-0'] = { ...generico(), contains: () => false, closest: () => ({ dataset: { id: zarautz.id } }) };
  tus.pintar();
  await new Promise((r) => setTimeout(r, 20));
  salida.tus[id] = abiertos(nodos['#tus-salidas-0'].innerHTML);
}
console.log(JSON.stringify(salida));
process.exit(0);
"""


class TestAvisoVigenciaParada520(unittest.TestCase):
    _salida = None

    @property
    def s(self):
        if TestAvisoVigenciaParada520._salida is None:
            node = shutil.which('node')
            self.assertIsNotNone(node, 'hace falta Node para ejecutar el frontal (la CI de GitHub lo trae)')
            with tempfile.TemporaryDirectory() as d:
                guion = Path(d) / 'vigencia520.mjs'
                guion.write_text(ARNES, encoding='utf-8')
                r = subprocess.run([node, str(guion), str(FRONTAL), json.dumps(TEXTO)], capture_output=True, text=True, timeout=60,
                                   check=False, env={'TZ': 'Europe/Madrid', 'PATH': '/usr/bin:/bin:/usr/local/bin'})
            self.assertEqual(r.returncode, 0, r.stderr[-2000:])
            TestAvisoVigenciaParada520._salida = json.loads(r.stdout.strip().splitlines()[-1])
        return TestAvisoVigenciaParada520._salida

    def test_parada_sin_salidas_ensena_el_aviso_abierto_en_las_tres_lenguas(self):
        for idioma, texto in TEXTO.items():
            p = self.s['parada'][idioma]
            with self.subTest(idioma=idioma):
                self.assertTrue(p['sinPasos'], 'sigue diciendo que no hay salidas')
                self.assertEqual(p['abiertos'], [texto], 'una vez aunque pasen dos líneas con el aviso, y a la vista')
                self.assertEqual(p['plegados'], [], 'el de vigencia no va plegado')

    def test_sin_el_campo_nuevo_la_parada_sin_salidas_no_inventa_lineas(self):
        self.assertEqual(self.s['parada']['sinCampo']['abiertos'], [])

    def test_con_salidas_sigue_saliendo_y_una_sola_vez(self):
        self.assertEqual(self.s['parada']['conSalidas']['abiertos'], [TEXTO['es']])
        self.assertEqual(self.s['parada']['conSalidasYCampo']['abiertos'], [TEXTO['es']])

    def test_el_aviso_de_un_urbano_no_sale_en_otro_con_la_misma_linea(self):
        self.assertEqual(self.s['parada']['otroUrbano']['abiertos'], [])
        d = self.s['deParada']
        self.assertEqual(d['mismoOperador'], ['vigencia-zarauzko-hiribusa-todo-20270101'])
        self.assertEqual(d['otroOperador'], [], 'por operador, no por grupo')
        self.assertEqual(d['dbus'], ['dbus-1'], 'los de Dbus siguen saliendo')
        self.assertEqual(d['sinOperador'], ['vigencia-zarauzko-hiribusa-todo-20270101'], 'sin operador, por grupo como antes')

    def test_renfe_se_busca_solo_por_estacion(self):
        self.assertEqual(self.s['deParada']['renfeFuera'], [['urbano', 'L1', 'zarauzko-hiribusa']])

    def test_los_avisos_del_operador_siguen_plegados(self):
        html = self.s['deParada']['mezcla']
        self.assertEqual(html.count('class="vl-aviso-dia"'), 1, 'el de vigencia, una vez y abierto')
        self.assertIn('<summary>⚠ 1 aviso</summary>', html, 'el de Dbus, plegado y contado aparte')

    def test_tus_paradas_ensena_el_aviso_sin_salidas(self):
        for idioma, texto in TEXTO.items():
            with self.subTest(idioma=idioma):
                self.assertEqual(self.s['tus'][idioma], [texto])

    def test_la_exclamacion_de_tus_lineas_no_dice_que_es_del_operador(self):
        js = (FRONTAL / 'favoritas.js').read_text(encoding='utf-8')
        self.assertIn('title="${t(\'Hay avisos\')}"', js)
        self.assertNotIn('Hay avisos del operador', js)
        for f in ('i18n-eu.js', 'i18n-en.js'):
            cat = (FRONTAL / f).read_text(encoding='utf-8')
            self.assertRegex(cat, r"'Hay avisos': '[^':]+'", f)

    def test_sin_dos_puntos(self):
        for idioma, texto in TEXTO.items():
            self.assertIsNone(re.search(r':', texto), idioma)


if __name__ == '__main__':
    unittest.main()
