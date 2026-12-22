"""#537 D (dirección): en lo que es directo de Renfe y Euskotren, cuánto hace que llegó el dato, como en Dbus, y dejar de llamarlo
«directo» si es viejo. La API da `edad_s` en cada paso con tiempo real de /api/plan/parada y `edad_prevision_s` en cada tren de
/api/plan/vehiculos (#542). Tres estados: con menos de 60 s, «en directo»; con 60 s o más, «hace N min» en gris (nunca «en directo»
ni «con retraso»); sin tiempo real, «horario». Renfe pasa a horario en el servidor a los 2 min (#538); Euskotren no caduca en el
servidor, y en la app sigue «hace N min» con su edad creciendo. La edad cuenta también con el reloj entre una lectura y la siguiente.
"""

import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from tests.operadores.dbus.test_frontal_ficha_viva_535 import HARNES as HARNES_535

FRONTAL = Path(__file__).resolve().parents[3] / 'operadores' / 'dbus' / 'frontend'

PURAS = r"""
globalThis.t = (s, o) => (o ? s.replace(/\{(\w+)\}/g, (_, k) => o[k]) : s);
globalThis.window = { t: globalThis.t, matchMedia: () => ({ matches: false }) };
const { etiquetaSalida } = await import(process.argv[2] + '/salidas.js');
const { htmlTren } = await import(process.argv[2] + '/trenes.js');
const tren = { linea: 'C1', destino: 'Irun', operador: 'Renfe Cercanías', grupo: 'renfe', fuente: 'gps', tiempo_real: true, retraso_s: 360, proxima: 'Loiola' };
const sinEtiquetas = (h) => h.replace(/<[^>]+>/g, ' ').replace(/\s+/g, ' ').trim();
console.log(JSON.stringify({
  fresco: etiquetaSalida({ tiempo_real: true, retraso_s: 0, edad_s: 20 }),
  justo: etiquetaSalida({ tiempo_real: true, retraso_s: 0, edad_s: 60 }),
  viejo: etiquetaSalida({ tiempo_real: true, retraso_s: 0, edad_s: 75 }),
  viejoConRetraso: etiquetaSalida({ tiempo_real: true, retraso_s: 600, edad_s: 90 }),
  euskotren3min: etiquetaSalida({ tiempo_real: true, retraso_s: 0, edad_s: 200 }),
  sinEdad: etiquetaSalida({ tiempo_real: true, retraso_s: 0 }),
  horario: etiquetaSalida({ tiempo_real: false, retraso_s: 0, edad_s: null }),
  trenFresco: sinEtiquetas(htmlTren({ ...tren, edad_s: 20, edad_prevision_s: 15 })),
  trenViejo: sinEtiquetas(htmlTren({ ...tren, edad_s: 20, edad_prevision_s: 70 })),
  trenEntreLecturas: sinEtiquetas(htmlTren({ ...tren, edad_s: 100, edad_prevision_s: 40 }, 30)),
  estimado: sinEtiquetas(htmlTren({ ...tren, grupo: 'euskotren', operador: 'Euskotren', fuente: 'estimada', edad_s: undefined, edad_prevision_s: 190 })),
}));
"""

# La ficha abierta de una estación (paradas.js de verdad, con el DOM y el reloj falsos de #535): el dato llega con 40 s; sin respuesta
# nueva, a los 25 s ya tiene 65 s y deja de decir «en directo», sin esperar a la siguiente lectura
FICHA = HARNES_535.split('// ---- la API')[0] + r"""
let red = true;
const pedidas = [];
globalThis.fetch = async (url) => {
  pedidas.push(url);
  if (!red) throw new TypeError('Failed to fetch');
  const datos = { nombre: 'Amara', municipio: 'Donostia', operador: 'Euskotren', lineas: [
    { linea: 'E1', destino: 'Hendaia', grupo: 'euskotren', operador_id: 'euskotren', pasos: [{ minutos: 6, hora: '10:06', tiempo_real: true, retraso_s: 0, viaje: 'e1', edad_s: 40 }] },
    { linea: 'T1', destino: 'Lasarte', grupo: 'euskotren', operador_id: 'euskotren', pasos: [{ minutos: 9, hora: '10:09', tiempo_real: false, retraso_s: 0, viaje: 'e2', edad_s: null }] }] };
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
const etq = (l) => { const s = cuerpo.querySelectorAll('li.salida').find((li) => li.dataset.linea === l)?.querySelector('small.etq'); return s ? { clase: s.className, texto: s.textContent } : null; };
await par.abrirParadaDe({ id: 'euskotren:Q1', ids: ['euskotren:Q1'], nombre: 'Amara', grupo: 'euskotren', tipo: 'tren', lat: 43.31, lon: -1.98 });
const out = { alAbrir: { e1: etq('E1'), t1: etq('T1') } };
red = false;
await avanzar(25000);
out.a25s = { e1: etq('E1'), t1: etq('T1'), viejo: cuerpo.querySelector('.parada-card').classList.contains('viejo') };
red = true;
await avanzar(10000);                        // a los 30 s, otra lectura: el servidor vuelve a decir 40 s
out.trasLeer = { e1: etq('E1') };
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


class TestEdadTrenes537(unittest.TestCase):
    _puras = _ficha = None

    @property
    def p(self):
        if TestEdadTrenes537._puras is None:
            TestEdadTrenes537._puras = ejecutar(PURAS)
        return TestEdadTrenes537._puras

    @property
    def f(self):
        if TestEdadTrenes537._ficha is None:
            TestEdadTrenes537._ficha = ejecutar(FICHA)
        return TestEdadTrenes537._ficha

    def test_con_un_minuto_o_mas_deja_de_decir_en_directo_y_dice_de_cuando_es(self):
        self.assertIn('etq-directo', self.p['fresco'], 'con 20 s, en directo')
        self.assertIn('etq-directo', self.p['sinEdad'], 'sin edad (Dbus, Lurraldebus), como siempre')
        self.assertIn('etq-horario', self.p['horario'])
        for k in ('justo', 'viejo', 'viejoConRetraso', 'euskotren3min'):
            self.assertNotIn('etq-directo', self.p[k], k)
            self.assertNotIn('etq-retraso', self.p[k], f'{k}: «con retraso» también suena a directo')
            self.assertIn('etq-edad', self.p[k], k)
        self.assertIn('>hace 1 min<', self.p['viejo'])
        self.assertIn('>hace 1 min<', self.p['viejoConRetraso'])
        self.assertIn('>hace 3 min<', self.p['euskotren3min'], 'Euskotren no caduca en el servidor: la edad sigue creciendo, a la vista')

    def test_el_panel_del_tren_dice_la_edad_de_su_puntualidad_y_cuenta_entre_lecturas(self):
        self.assertNotIn('hace 1 min', self.p['trenFresco'].replace('Posición GPS de hace 1 min', ''), 'fresco: solo la puntualidad')
        self.assertIn('6 min de retraso hace 1 min', self.p['trenViejo'])
        self.assertIn('Posición GPS de hace 2 min', self.p['trenEntreLecturas'], '100 s del GPS + 30 s desde que llegó: 2 min, no 2 min para siempre')
        self.assertIn('de retraso hace 1 min', self.p['trenEntreLecturas'], '40 s de la previsión + 30 s: ya no es directo')
        self.assertIn('hace 3 min', self.p['estimado'], 'Euskotren estimado: la edad de su previsión')

    def test_en_la_ficha_abierta_la_edad_cuenta_con_el_reloj_y_vuelve_con_la_lectura(self):
        self.assertEqual(self.f['alAbrir']['e1']['clase'], 'etq etq-directo')
        self.assertIn('etq-horario', self.f['alAbrir']['t1']['clase'])
        a = self.f['a25s']
        self.assertEqual(a['e1'], {'clase': 'etq etq-edad', 'texto': 'hace 1 min'}, '40 s + 25 s sin respuesta: 65 s')
        self.assertIn('etq-horario', a['t1']['clase'], 'el horario sigue siendo horario')
        self.assertFalse(a['viejo'], 'a los 25 s la lista aún no es vieja (#535, 45 s): solo el dato del operador')
        self.assertEqual(self.f['trasLeer']['e1']['clase'], 'etq etq-directo', 'llega una lectura con 40 s: otra vez en directo')


if __name__ == '__main__':
    unittest.main()
