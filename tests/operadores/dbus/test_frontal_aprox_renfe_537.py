"""#537 (decisión del director, 22/12): la hora en directo de Renfe a 10 min o más de la llegada lleva «aprox.»; a partir de 10-15 min
el error pasa de 2 min en 1 de cada 5 trenes (B, PR #540). Por debajo de 10 min, como siempre; solo horario, sin cambio; ni Dbus ni
Euskotren. En la ficha de la estación, en Cerca y Tus paradas y en «Ir» (la hora del tramo de Renfe y la llegada que depende de él).
El lector de pantalla dice «aproximadamente», entero. Umbral y operadores, en una sola constante (carga.js, APROX).
"""

import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from tests.operadores.dbus.test_frontal_ficha_viva_535 import HARNES as HARNES_535

FRONTAL = Path(__file__).resolve().parents[3] / 'operadores' / 'dbus' / 'frontend'

# Cerca (y Tus paradas, que pinta con lo mismo) e «Ir», con un reloj fijo a las 10:00 de Madrid
PURAS = r"""
const FIJO = Date.parse('2026-12-22T09:00:00Z');
const D = Date;
globalThis.Date = class extends D { constructor(...a) { super(...(a.length ? a : [FIJO])); } static now() { return FIJO; } };
globalThis.t = (s, o) => (o ? s.replace(/\{(\w+)\}/g, (_, k) => o[k]) : s);
globalThis.window = { t: globalThis.t, matchMedia: () => ({ matches: false }) };
const dir = process.argv[2];
const { APROX } = await import(dir + '/carga.js');
const { htmlSalidasCerca } = await import(dir + '/cerca.js');
const v = await import(dir + '/viaje.js');
const { etiquetaSalida } = await import(dir + '/salidas.js');
const paso = (m, rt, viaje) => ({ minutos: m, hora: `10:${String(m).padStart(2, '0')}`, tiempo_real: rt, retraso_s: 0, viaje, edad_s: rt ? 10 : null });
const linea = (l, grupo, p) => ({ linea: l, destino: `${l}-${p.viaje}`, grupo, pasos: [p] });
const datos = { lineas: [linea('C1', 'renfe', paso(14, true, 'lejos')), linea('C1', 'renfe', paso(6, true, 'cerca')), linea('C1', 'renfe', paso(10, true, 'justo')),
  linea('C1', 'renfe', paso(25, false, 'horario')), linea('E1', 'euskotren', paso(15, true, 'euskotren')), linea('28', 'dbus', paso(20, true, 'dbus'))] };
const filas = htmlSalidasCerca(datos, etiquetaSalida, 'x', 9).split('</li>').filter((s) => s.includes('data-viaje'));
const cerca = Object.fromEntries(filas.map((s) => [/data-viaje="(\w+)"/.exec(s)[1], {
  visible: /<span class="min[^"]*">(.*?)<span class="chev"/s.exec(s)[1].replace(/<small.*?<\/small>/g, '').replace(/<span class="sr">.*?<\/span>/g, '').replace(/<[^>]+>/g, '').replace(/ /g, ' '),
  oido: /aria-label="([^"]+)"/.exec(s)[1] }]));
const tren = (salida, llegada, rt = true, id = 'renfe-cercanias:11511') => ({ tipo: 'tren', salida, llegada, linea: 'C1', operador: 'Renfe', tiempo_real: rt,
  destino_linea: 'Irun', paradas: 5, desde: { id, nombre: 'Gros' }, hasta: { id: 'renfe-cercanias:11600', nombre: 'Irun' } });
const pie = (salida, llegada) => ({ tipo: 'pie', salida, llegada, minutos: 5, metros: 300, desde: { nombre: 'A' }, hasta: { nombre: 'B' } });
const viaje = (x) => ({ salida: '10:01', llegada: '10:40', duracion_min: 39, tramos: [pie('10:01', '10:12'), x, pie(x.llegada, '10:40')] });
const momento = { fecha: '2026-12-22', hora: '10:00' };
const marcas = (h) => (h.match(/class="aprox"/g) || []).length;
const sinSr = (h) => h.replace(/<span class="sr">.*?<\/span>/g, '').replace(/<[^>]+>/g, ' ').replace(/ /g, ' ').replace(/\s+/g, ' ').trim();
const lector = (h) => h.replace(/<span aria-hidden="true">.*?<\/span>/g, '').replace(/<[^>]+>/g, ' ').replace(/\s+/g, ' ').trim();
const renfe = viaje(tren('10:14', '10:35')), dbus = viaje({ ...tren('10:14', '10:35'), tipo: 'bus', desde: { id: 'dbus:1', nombre: 'Gros' } });
const sinRt = viaje(tren('10:14', '10:35', false)), cercano = viaje(tren('10:05', '10:08'));
const ir = (it) => ({ fila: v.htmlFila(it, 0, [it], false, momento), detalle: v.htmlDetalle(it, 'Fin', false, momento) });
console.log(JSON.stringify({
  APROX, cerca,
  ir: { renfe: ir(renfe), dbus: ir(dbus), sinRt: ir(sinRt), cercano: ir(cercano) },
  marcas: Object.fromEntries(Object.entries({ renfe, dbus, sinRt, cercano }).map(([k, it]) => [k, { fila: marcas(ir(it).fila), detalle: marcas(ir(it).detalle) }])),
  filaVista: sinSr(ir(renfe).fila), filaOida: lector(ir(renfe).fila), detalleVisto: sinSr(ir(renfe).detalle),
}));
"""

# La ficha abierta de una estación de Renfe (paradas.js de verdad, con el DOM y el reloj falsos de #535): a 14 min «aprox.»; 5 min
# después, a 9, ya no
FICHA = HARNES_535.split('// ---- la API')[0] + r"""
let t0 = null;
globalThis.fetch = async () => {
  t0 ??= Date.now();
  const p = (m0, rt, viaje) => { const m = Math.round(m0 - (Date.now() - t0) / 60000); return { minutos: m, hora: `10:${String(m).padStart(2, '0')}`, tiempo_real: rt, retraso_s: 0, viaje, edad_s: rt ? 10 : null }; };
  const datos = { nombre: 'Gros', municipio: 'Donostia', operador: 'Renfe', lineas: [
    { linea: 'C1', destino: 'Irun', grupo: 'renfe', operador_id: 'renfe', pasos: [p(6, true, 'cerca')] },
    { linea: 'C1', destino: 'Brinkola', grupo: 'renfe', operador_id: 'renfe', pasos: [p(14, true, 'lejos')] },
    { linea: 'C1', destino: 'Lezo', grupo: 'renfe', operador_id: 'renfe', pasos: [p(30, false, 'horario')] },
    { linea: 'E1', destino: 'Hendaia', grupo: 'euskotren', operador_id: 'euskotren', pasos: [p(15, true, 'eusko')] }] };
  return { ok: true, status: 200, headers: { get: () => null }, json: async () => datos };
};
const capa = () => ({ addTo() { return this; }, remove() {}, clearLayers() {}, addLayers() {}, addLayer() {}, removeLayer() {}, removeLayers() {}, on() { return this; }, hasLayer: () => false });
const L = { markerClusterGroup: capa, layerGroup: capa, divIcon: (o) => o, latLng: (a, b) => [a, b], marker: () => ({ on() { return this; } }) };
const mapa = { on() {}, getZoom: () => 17, setView() {}, hasLayer: () => false, getSize: () => ({ y: 800 }), getContainer: () => ({ getBoundingClientRect: () => ({ top: 0 }) }),
  panBy() {}, latLngToContainerPoint: () => ({ x: 0, y: 100 }), closePopup() {} };
const { crearParadas } = await import(dir + '/paradas.js');
const { etiquetaSalida } = await import(dir + '/salidas.js');
const par = crearParadas({ estado: { seleccion: new Set(), todas: [] }, L, mapa, params: new URLSearchParams(), verGrupo: () => true, lineaFoco: () => null,
  lineasActivas: () => [], avisosParada: () => [], htmlAvisosTarjeta: () => '', etiquetaSalida, apodoLinea: () => '', htmlFestivoEstimado: () => '',
  enfocarBus: () => {}, tus: { ponerEstrella() {} }, alAbrir() {} });
const cuerpo = ids['#hoja-parada-cuerpo'];
const ver = () => Object.fromEntries(cuerpo.querySelectorAll('li.salida').map((li) => {
  const a = li.querySelector('.aprox');
  return [li.dataset.viaje, { aprox: !!a && !a.hidden, oido: li.querySelector('.salida-fila').getAttribute('aria-label') }];
}));
await par.abrirParadaDe({ id: 'renfe:11511', ids: ['renfe:11511'], nombre: 'Gros', grupo: 'renfe', tipo: 'tren', lat: 43.32, lon: -1.97 });
const out = { alAbrir: ver() };
await avanzar(300000);
out.cincoMin = ver();
console.log(JSON.stringify(out));
"""


def ejecutar(guion):
    node = shutil.which('node')
    if node is None:
        raise AssertionError('hace falta Node (la CI de GitHub lo trae)')
    with tempfile.TemporaryDirectory() as d:
        f = Path(d) / 'guion.mjs'
        f.write_text(guion, encoding='utf-8')
        r = subprocess.run([node, str(f), str(FRONTAL)], capture_output=True, text=True, timeout=60, check=False)
    if r.returncode:
        raise AssertionError(r.stderr[-3000:])
    return json.loads(r.stdout.strip().splitlines()[-1])


class TestAproxRenfe537(unittest.TestCase):
    _puras = _ficha = None

    @property
    def p(self):
        if TestAproxRenfe537._puras is None:
            TestAproxRenfe537._puras = ejecutar(PURAS)
        return TestAproxRenfe537._puras

    @property
    def f(self):
        if TestAproxRenfe537._ficha is None:
            TestAproxRenfe537._ficha = ejecutar(FICHA)
        return TestAproxRenfe537._ficha

    def test_cerca_marca_solo_renfe_en_directo_a_diez_min_o_mas(self):
        self.assertEqual(self.p.get('APROX'), {'grupos': ['renfe'], 'desdeMin': 10}, 'umbral y operadores, en una sola constante')
        c = self.p['cerca']
        self.assertEqual(c['lejos']['visible'], '14 min aprox.')
        self.assertEqual(c['justo']['visible'], '10 min aprox.', 'a 10 min justos, ya lleva la marca')
        self.assertTrue(c['lejos']['oido'].endswith('14 min aproximadamente'), 'el lector dice la palabra entera')
        for k in ('cerca', 'horario', 'euskotren', 'dbus'):
            self.assertNotIn('aprox', c[k]['visible'] + c[k]['oido'], k)

    def test_la_ficha_de_la_estacion_quita_la_marca_al_bajar_de_diez_min(self):
        a = self.f['alAbrir']
        self.assertTrue(a['lejos']['aprox'])
        self.assertIn('aproximadamente', a['lejos']['oido'])
        for k in ('cerca', 'horario', 'eusko'):
            self.assertFalse(a[k]['aprox'], k)
            self.assertNotIn('aproximadamente', a[k]['oido'], k)
        c = self.f['cincoMin']['lejos']
        self.assertEqual(c, {'aprox': False, 'oido': c['oido'].replace(' aproximadamente', '')}, 'a 9 min, el minuto ya es exacto')
        self.assertIn('9 min', c['oido'])

    def test_ir_marca_la_hora_del_tren_y_la_llegada_que_depende_de_el(self):
        m = self.p['marcas']
        self.assertEqual(m['renfe'], {'fila': 2, 'detalle': 4}, 'fila: subir y llegas; detalle: la llegada de la cabecera (#553), sale, baja y llega')
        for k in ('dbus', 'sinRt', 'cercano'):
            self.assertEqual(m[k], {'fila': 0, 'detalle': 0}, k)
        self.assertIn('10:14 aprox.', self.p['filaVista'])
        self.assertIn('10:40 aprox.', self.p['filaVista'])
        self.assertNotIn('10:01 aprox.', self.p['filaVista'], '«Sal a las» es andar: no depende del tren')
        self.assertIn('llegas 10:40 aproximadamente', self.p['filaOida'])
        self.assertIn('10:35 aprox.', self.p['detalleVisto'], 'la hora de bajar del tren')


if __name__ == '__main__':
    unittest.main()
