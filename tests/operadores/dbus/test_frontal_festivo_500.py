"""#500: el horario de un festivo que el operador no marca (25/12, 1/1, 6/1 en Lurraldebus y los urbanos) es una estimación nuestra
(su horario de domingo, #494) y la pantalla lo dice. La API marca ese día con `servicio_estimado: "festivo"`.

- Horario de la ficha de línea: el aviso va en el mismo bloque del día («Sin servicio este día.», «Servicio reducido…») o solo si el
  día es normal; sin el campo, nada cambia.
- Ficha de línea (/linea, «de hoy»): el aviso arriba si hoy es festivo estimado; no si la ficha es de otro día (`servicio_hoy: false`).
- Ficha de parada (/parada) e «Ir» (/planificar): el código lee el campo si viene (arriba o en cada línea o tramo), para cuando el
  backend lo mande (#491).
Texto sin dos puntos, en castellano, euskera e inglés, como texto (no solo color): lo lee el lector de pantalla.
Se ejecutan horarios.js, lineas.js, paradas.js y viaje.js en Node con un DOM mínimo.
"""

import json
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

FRONTAL = Path(__file__).resolve().parents[3] / 'operadores' / 'dbus' / 'frontend'

AVISO = {
    'es': 'Festivo. Horario estimado con el de domingo; el operador puede cambiarlo.',
    'eu': 'Jaieguna. Igandeko ordutegiarekin estimatua; operadoreak alda dezake.',
    'en': 'Public holiday. Estimated from the Sunday timetable; the operator may change it.',
}
SIN_SERVICIO = {'es': 'Sin servicio este día.', 'eu': 'Egun honetan ez dago zerbitzurik.', 'en': 'No service on this day.'}

ARNES = r"""
const vm = await import('node:vm'), fs = await import('node:fs');
const dir = process.argv[2];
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
// Reloj fijo: viernes 25/12/2026 a las 10:00 de Gipuzkoa
const RealDate = Date, FIJO = RealDate.parse('2026-12-25T09:00:00Z');
globalThis.Date = class extends RealDate { constructor(...a) { super(...(a.length ? a : [FIJO])); } static now() { return FIJO; } };
const avisos = (html) => [...html.matchAll(/<p class="vl-aviso-dia[^"]*">([\s\S]*?)<\/p>/g)].map((m) => m[1].replace(/<br\s*\/?>/g, ' | ').replace(/<[^>]+>/g, '').trim());

// DOM mínimo: lo que se pinta en #vl-cuerpo y en las ventanas de parada se guarda; el resto no hace nada
const generico = () => ({ innerHTML: '', onclick: null, hidden: false, dataset: {}, scrollTop: 0, offsetHeight: 0, className: '',
  addEventListener() {}, querySelectorAll: () => [], querySelector: () => null, focus() {}, set outerHTML(v) {} });
const nodos = {};
globalThis.document = { querySelector: (q) => (nodos[q] ||= generico()), querySelectorAll: () => [], createElement: () => generico(),
  addEventListener() {}, hidden: false, body: { classList: { toggle() {} }, dataset: { vista: 'lineas' } } };
let respuesta = null;
globalThis.fetch = async (u) => ({ ok: true, status: 200, headers: { get: () => null },
  json: async () => (String(u).includes('/api/plan/favoritas') ? { favoritas: [] } : respuesta) });

const h = await import(dir + '/horarios.js');
const s = await import(dir + '/salidas.js');
const v = await import(dir + '/viaje.js');
const l = await import(dir + '/lineas.js');
const { crearParadas } = await import(dir + '/paradas.js');
const salida = {};

// 1. Horario de la ficha de línea, el 25/12, con y sin el campo y en los tres estados del día
const linea = { operador: 'lurraldebus', linea: 'BU08', sentidos: [{ destino: 'Tolosa' }] };
const dias = [{ fecha: '2026-12-25', salidas: 28, estado: 'reducido' }, { fecha: '2026-12-26', salidas: 61, estado: 'normal' }];
const conHoras = [{ destino: 'Tolosa', paradas: [{ id: 'a', nombre: 'Askatasunaren Hiribidea', horas: ['08:10', '10:00', '11:00'] }] }];
function horario(estado, campo) {
  const r = { estado, fecha: '2026-12-25', salidas: estado === 'sin_servicio' ? 0 : 28, dias,
    sentidos: estado === 'sin_servicio' ? [] : conHoras };
  if (campo) r.servicio_estimado = 'festivo';
  const vl = { horarios: { [h.claveHorario(linea, '2026-12-25')]: r }, dia: null, dias: null, abierto: null, sentido: 0 };
  return avisos(h.crearHorarios({ vl }).htmlHorario(linea, linea.sentidos[0], '10:00'));
}
salida.horario = {};
for (const id of ['es', 'eu', 'en']) {
  idioma = id;
  salida.horario[id] = {};
  for (const estado of ['normal', 'reducido', 'sin_servicio'])
    salida.horario[id][estado] = { con: horario(estado, true), sin: horario(estado, false) };
}
idioma = 'es';
// Hoy festivo y la ficha (/linea) ya lo dice arriba: el horario de hoy no lo repite; el de otro día festivo, sí
{
  const hoyFestivo = { ...linea, servicio_hoy: true, servicio_estimado: 'festivo' };
  const r = { estado: 'normal', fecha: '2026-12-25', salidas: 28, dias, sentidos: conHoras, servicio_estimado: 'festivo' };
  const vl = { horarios: { [h.claveHorario(hoyFestivo, '2026-12-25')]: r, [h.claveHorario(hoyFestivo, '2026-12-26')]: { ...r, fecha: '2026-12-26' } },
    dia: null, dias: null, abierto: null, sentido: 0 };
  const hor = h.crearHorarios({ vl });
  salida.horarioConFicha = { hoy: avisos(hor.htmlHorario(hoyFestivo, linea.sentidos[0], '10:00')) };
  vl.dia = '2026-12-26';
  salida.horarioConFicha.otroDia = avisos(hor.htmlHorario(hoyFestivo, linea.sentidos[0], '10:00'));
}

// 2. Ficha de línea (/linea): hoy festivo estimado, sin el campo, y ficha de otro día
const ficha = (extra) => ({ operador: 'lurraldebus', linea: 'BU08', nombre: 'Donostia - Tolosa', grupo: 'lurraldebus', operador_nombre: 'Lurraldebus',
  modo: 'bus', color: '#e30613', fecha: '2026-12-25', servicio_hoy: true,
  sentidos: [{ destino: 'Tolosa', trazado: [], paradas: [{ id: 'a', nombre: 'Askatasunaren Hiribidea', lat: 43.3, lon: -1.98, proximas: [] },
    { id: 'b', nombre: 'Tolosa', lat: 43.13, lon: -2.07, proximas: [] }] }], ...extra });
const vl = { listas: {}, favoritas: [], filtro: '', horarios: {} };
const lin = l.crearLineas({ estado: { avisos: [], fav: [], yo: null }, L: {}, vl,
  lm: { esFavorita: () => false, verLineaEnMapa() {} }, favoritas: { alternarFavoritaLinea() {}, pintarViendo() {} },
  horarios: { htmlHorario: () => '', pintarHorario() {}, activarHorario() {} }, verGrupo: () => true,
  fuera: { abrirVista() {}, htmlEstacionesBici: () => '', hayEstacionesBici: () => false, cargarEstacionesBici() {} } });
salida.ficha = {};
for (const [k, extra] of Object.entries({ festivo: { servicio_estimado: 'festivo' }, normal: {}, otroDia: { servicio_estimado: 'festivo', servicio_hoy: false, fecha: '2026-12-26' } })) {
  salida.ficha[k] = {};
  for (const id of ['es', 'eu', 'en']) {
    idioma = id;
    respuesta = ficha(extra);
    await lin.abrirLinea('lurraldebus', 'BU08');
    salida.ficha[k][id] = avisos(nodos['#vl-cuerpo'].innerHTML);
  }
}
idioma = 'es';

// 3. Ficha de parada de otro operador (/parada): el campo arriba, en una línea, o ninguno
const capa = () => ({ addTo() { return this; }, remove() {}, clearLayers() {}, addLayers() {}, addLayer() {}, removeLayer() {}, removeLayers() {}, on() { return this; }, hasLayer: () => false });
let contenido = '';
const L = { markerClusterGroup: capa, layerGroup: capa, divIcon: (o) => o, latLng: (a, b) => [a, b], marker: () => ({ on() { return this; } }),
  popup: (o) => ({ options: o, setLatLng() { return this; }, setContent(x) { contenido = typeof x === 'string' ? x : x.innerHTML; return this; },
    openOn() { return this; }, getElement: () => generico(), update() {} }) };
const mapa = { on() {}, getZoom: () => 17, setView() {}, getSize: () => ({ x: 1280, y: 800 }), hasLayer: () => false,
  getContainer: () => ({ getBoundingClientRect: () => ({ top: 0 }) }), panBy() {}, closePopup() {} };
const par = crearParadas({ estado: { seleccion: new Set(), todas: [] }, L, mapa, params: new URLSearchParams(), verGrupo: () => true, lineaFoco: () => null,
  lineasActivas: () => [], avisosParada: () => [], htmlAvisosTarjeta: () => '', etiquetaSalida: () => '', htmlFestivoEstimado: s.htmlFestivoEstimado,
  enfocarBus: () => {}, tus: { ponerEstrella() {} }, alAbrir() {} });
const lineaParada = (extra) => ({ grupo: 'lurraldebus', linea: 'BU08', operador_id: 'lurraldebus', destino: 'Tolosa', color: '#e30613',
  pasos: [{ minutos: 12, hora: '10:00', tiempo_real: false }], ...extra });
const parada = { id: 'lurraldebus:a', nombre: 'Askatasunaren Hiribidea', lat: 43.3, lon: -1.98, grupo: 'lurraldebus', tipo: 'bus' };
salida.parada = {};
for (const [k, r] of Object.entries({
  arriba: { nombre: 'Askatasunaren Hiribidea', servicio_estimado: 'festivo', lineas: [lineaParada({})] },
  enLinea: { nombre: 'Askatasunaren Hiribidea', lineas: [lineaParada({ servicio_estimado: 'festivo' }), lineaParada({ linea: 'E1', grupo: 'euskotren' })] },
  sin: { nombre: 'Askatasunaren Hiribidea', lineas: [lineaParada({})] } })) {
  respuesta = r;
  await par.abrirParadaDe(parada);
  salida.parada[k] = avisos(contenido);
}

// 4. «Ir» (/planificar): la nota de bajo las opciones, con el campo arriba, en un tramo o sin él
const bus = (extra) => ({ tipo: 'viaje', salida: '10:00', llegada: '10:41', linea: 'BU08', operador: 'Lurraldebus', tiempo_real: false,
  desde: { nombre: 'Askatasunaren Hiribidea' }, hasta: { nombre: 'Tolosa' }, paradas: 9, trazo: [], ...extra });
const it = (tramo) => ({ salida: '10:00', llegada: '10:41', duracion_min: 41, tramos: [tramo] });
salida.ir = {};
for (const id of ['es', 'eu', 'en']) {
  idioma = id;
  salida.ir[id] = { arriba: v.notaHonesta([it(bus({}))], { servicio_estimado: 'festivo' }), enTramo: v.notaHonesta([it(bus({ servicio_estimado: 'festivo' }))]),
    sin: v.notaHonesta([it(bus({}))], {}), sinNada: v.notaHonesta([it(bus({ tiempo_real: true }))], {}) };
}
console.log(JSON.stringify(salida));
process.exit(0);
"""


class TestFestivoEstimado500(unittest.TestCase):
    _salida = None

    @property
    def s(self):
        if TestFestivoEstimado500._salida is None:
            node = shutil.which('node')
            self.assertIsNotNone(node, 'hace falta Node para ejecutar el frontal (la CI de GitHub lo trae)')
            with tempfile.TemporaryDirectory() as d:
                guion = Path(d) / 'festivo500.mjs'
                guion.write_text(ARNES, encoding='utf-8')
                r = subprocess.run([node, str(guion), str(FRONTAL)], capture_output=True, text=True, timeout=60, check=False,
                                   env={'TZ': 'Europe/Madrid', 'PATH': '/usr/bin:/bin:/usr/local/bin'})
            self.assertEqual(r.returncode, 0, r.stderr[-2000:])
            TestFestivoEstimado500._salida = json.loads(r.stdout.strip().splitlines()[-1])
        return TestFestivoEstimado500._salida

    def test_el_horario_de_un_festivo_estimado_lo_dice_en_las_tres_lenguas(self):
        for idioma, aviso in AVISO.items():
            h = self.s['horario'][idioma]
            with self.subTest(idioma=idioma):
                self.assertEqual(h['normal']['con'], [aviso], 'día normal: el aviso solo')
                self.assertEqual(len(h['reducido']['con']), 1, 'reducido: un solo bloque de aviso')
                self.assertTrue(h['reducido']['con'][0].endswith(' | ' + aviso), h['reducido']['con'])
                self.assertEqual(h['sin_servicio']['con'], [f'{SIN_SERVICIO[idioma]} | {aviso}'],
                                 '«Sin servicio este día» y, en el mismo aviso, por qué puede no ser cierto')

    def test_sin_el_campo_el_horario_no_cambia(self):
        for idioma, aviso in AVISO.items():
            h = self.s['horario'][idioma]
            with self.subTest(idioma=idioma):
                self.assertEqual(h['normal']['sin'], [])
                self.assertEqual(len(h['reducido']['sin']), 1)
                self.assertNotIn(aviso, h['reducido']['sin'][0])
                self.assertNotIn(' | ', h['reducido']['sin'][0])
                self.assertEqual(h['sin_servicio']['sin'], [SIN_SERVICIO[idioma]])

    def test_el_horario_de_hoy_no_repite_el_aviso_de_la_ficha(self):
        self.assertEqual(self.s['horarioConFicha']['hoy'], [], 'la ficha ya lo dice arriba: una vez por pantalla')
        self.assertEqual(self.s['horarioConFicha']['otroDia'], [AVISO['es']], 'otro día festivo elegido en el horario, sí')

    def test_la_ficha_de_linea_avisa_si_hoy_es_festivo_estimado(self):
        for idioma, aviso in AVISO.items():
            with self.subTest(idioma=idioma):
                self.assertEqual(self.s['ficha']['festivo'][idioma], [aviso])

    def test_la_ficha_de_linea_sin_el_campo_o_de_otro_dia_no_avisa(self):
        for idioma in AVISO:
            with self.subTest(idioma=idioma):
                self.assertEqual(self.s['ficha']['normal'][idioma], [])
                self.assertEqual(self.s['ficha']['otroDia'][idioma], [], 'la ficha de otro día no dice «Festivo» de hoy')

    def test_la_ficha_de_parada_lee_el_campo_si_viene(self):
        self.assertEqual(self.s['parada']['arriba'], [AVISO['es']])
        self.assertEqual(self.s['parada']['enLinea'], [AVISO['es']], 'basta con una línea estimada, y un solo aviso')
        self.assertEqual(self.s['parada']['sin'], [])

    def test_ir_lee_el_campo_si_viene(self):
        for idioma, aviso in AVISO.items():
            r = self.s['ir'][idioma]
            with self.subTest(idioma=idioma):
                self.assertTrue(r['arriba'].endswith(aviso), r['arriba'])
                self.assertTrue(r['enTramo'].endswith(aviso), r['enTramo'])
                self.assertNotIn(aviso, r['sin'])
                self.assertEqual(r['sinNada'], '', 'todo en directo y sin festivo: sin nota, como antes')
                self.assertTrue(r['sin'], 'la nota de solo horario sigue')

    def test_el_aviso_no_lleva_dos_puntos(self):
        for idioma, aviso in AVISO.items():
            self.assertIsNone(re.search(r':', aviso), idioma)


if __name__ == '__main__':
    unittest.main()
