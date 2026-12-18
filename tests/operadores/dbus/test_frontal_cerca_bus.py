"""#391 (C1): en Cerca, al tocar una fila de salida, la píldora dice cuántas paradas le faltan al bus y el mapa lo enseña entero.

`#pb-cuando` dice «4 min · a 3 paradas», con el K del recorrido de /api/plan/tramo, solo cuando se sabe de verdad (en directo, no
encadenado, sin estar ya pasando). El bus y la parada quedan dentro de la parte visible (rectVisible: bajo la cabecera y sobre la
píldora y la hoja recogida); si se salen con un dato nuevo y la persona no ha tocado el mapa, se reencuadra. Sin recorrido (404),
`#pb-aviso` dice lo mismo que la ficha de parada. Se ejecuta seguir.js de verdad en Node, con un móvil de 360×640 de mentira.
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
globalThis.t = (k, p) => (p ? Object.entries(p).reduce((s, [a, b]) => s.replaceAll(`{${a}}`, b), k) : k);
globalThis.addEventListener = () => {};
globalThis.history = { state: null, length: 2, pushState() {}, replaceState() {}, back() {} };
// El móvil de 360×640: cabecera de 56 px, la hoja recogida abajo (desde 560) y la píldora encima (de 480 a 548)
const ANCHO = 360, ALTO = 640, TOPE_PILDORA = 480;
globalThis.innerWidth = ANCHO; globalThis.innerHeight = ALTO;
const caja = (left, top, right, bottom) => ({ left, top, right, bottom, width: right - left, height: bottom - top });
const elem = (extra) => ({ hidden: false, dataset: {}, style: { setProperty() {} }, textContent: '', addEventListener() {}, focus() {},
  getBoundingClientRect: () => caja(0, 0, 0, 0), ...extra });
const e = {};
for (const id of ['#vista-favoritos', '#pb-linea', '#pb-destino', '#pb-cuando', '#pb-etiqueta', '#pb-aviso', '#pb-siguiente', '#pb-abrir', '#pb-cerrar', '#panel-cerca']) e[id] = elem();
e['#pildora-bus'] = elem({ hidden: true, getBoundingClientRect() { return this.hidden ? caja(0, 0, 0, 0) : caja(16, TOPE_PILDORA, ANCHO - 16, 548); } });
e['#hoja-buses'] = elem({ parentElement: { getBoundingClientRect: () => caja(0, 0, ANCHO, ALTO) }, getBoundingClientRect: () => caja(0, 560, ANCHO, ALTO) });
e['.cabecera'] = elem({ getBoundingClientRect: () => caja(0, 0, ANCHO, 56) });
globalThis.document = { querySelector: (s) => e[s] || null, querySelectorAll: () => [], addEventListener() {}, dispatchEvent() {}, activeElement: null,
  body: { dataset: { vista: 'cerca' }, classList: { toggle() {} } } };
globalThis.window = { innerWidth: ANCHO, addEventListener() {} };

const m = await import(dir + '/seguir.js');
// Un mapa de Mercator de 360×640 en (0, 0); fitBounds como Leaflet: el mayor zoom (≤ maxZoom) en que cabe en lo que dejan los márgenes
const proj = (lat, lon, z) => { const s = 256 * 2 ** z, r = lat * Math.PI / 180; return { x: (lon + 180) / 360 * s, y: (1 - Math.log(Math.tan(r) + 1 / Math.cos(r)) / Math.PI) / 2 * s }; };
const unproj = (x, y, z) => { const s = 256 * 2 ** z; return { lat: 180 / Math.PI * Math.atan(Math.sinh(Math.PI - 2 * Math.PI * y / s)), lng: x / s * 360 - 180 }; };
let centro = { lat: 43.3183, lng: -1.9812 }, zoom = 15;
const ajustes = [];
const ll = (q) => [q.lat ?? q[0], q.lng ?? q[1]];
const mapa = {
  getContainer: () => ({ getBoundingClientRect: () => caja(0, 0, ANCHO, ALTO) }), invalidateSize() {}, getCenter: () => ({ ...centro }), getZoom: () => zoom,
  latLngToContainerPoint(q) { const [a, b] = ll(q), c = proj(centro.lat, centro.lng, zoom), p = proj(a, b, zoom); return { x: p.x - c.x + ANCHO / 2, y: p.y - c.y + ALTO / 2 }; },
  setView(c, z) { centro = { lat: ll(c)[0], lng: ll(c)[1] }; zoom = z ?? zoom; return this; },
  fitBounds(b, o) {
    ajustes.push(o);
    const [sw, ne] = b, tl = o.paddingTopLeft, br = o.paddingBottomRight, libre = { x: ANCHO - tl[0] - br[0], y: ALTO - tl[1] - br[1] };
    for (zoom = o.maxZoom; zoom > 3; zoom--) { const a = proj(ne[0], sw[1], zoom), c = proj(sw[0], ne[1], zoom); if (c.x - a.x <= libre.x && c.y - a.y <= libre.y) break; }
    const a = proj(ne[0], sw[1], zoom), c = proj(sw[0], ne[1], zoom);
    centro = unproj((a.x + c.x) / 2 - (tl[0] + libre.x / 2 - ANCHO / 2), (a.y + c.y) / 2 - (tl[1] + libre.y / 2 - ALTO / 2), zoom);
    return this;
  },
  removeLayer() {}, closePopup() {}, on() {},
};
const PARADA = { id: 'dbus:135', nombre: 'Boulevard', lat: 43.3215, lon: -1.9848 };
const YO = { lat: 43.3205, lon: -1.9860 };
const estado = { todas: [PARADA], yo: YO, datos: { modo: 'directo', vehiculos: [] }, trenes: [], seguido: null, tramos: {} };
const s = m.crearSeguir({ estado, mapa, capas: [{ addTo() {} }], fuera: { alternarHoja() {}, repintar() {}, abrirVista() {}, abrirParadaDe() {}, abrirLinea() {} } });
s.iniciar();
// Lo que hace lineasmapa.js al dibujar el seguimiento: deja en `estado.seguido` lo que sabe del recorrido y llama a seguir.pintar()
const dibujar = (info) => { estado.seguido.tramoInfo = info; s.pintar(); };
const enPantalla = (q) => { const p = mapa.latLngToContainerPoint(q); return { x: Math.round(p.x), y: Math.round(p.y) }; };
const BUS = [43.3290, -1.9700], LEJOS = [43.3000, -1.9300];
const recorrido = (desde, k = 3) => ({ puntos: [desde, [(desde[0] + PARADA.lat) / 2, (desde[1] + PARADA.lon) / 2], [PARADA.lat, PARADA.lon]], paradas: k, metros: 1200 });
const pildora = () => ({ cuando: e['#pb-cuando'].textContent, aviso: e['#pb-aviso'].hidden ? null : e['#pb-aviso'].textContent, etiqueta: e['#pb-etiqueta'].textContent });
const out = {};

// Tocar la 28 en Cerca (la fila de cerca.js): mientras llega el recorrido, la parada, tu punto y el bus a la vista
s.empezar({ viaje: 'T1', parada: PARADA.id, grupo: 'dbus', linea: '28', operador: 'dbus', destino: 'Amara', color: '#e2001a', hora: '14:30', minutos: 4,
  pasando: false, posicion: true, origen: 'cerca' });
dibujar({ estado: 'cargando', r: null, pos: BUS, desde: null });
out.cargando = { ...pildora(), ajustes: ajustes.length, bus: enPantalla(BUS), parada: enPantalla([PARADA.lat, PARADA.lon]), yo: enPantalla([YO.lat, YO.lon]) };
dibujar({ estado: 'cargando', r: null, pos: BUS, desde: null });
out.cargando2 = { ajustes: ajustes.length };
// Llega el recorrido en directo: «4 min · a 3 paradas», y se encuadra con el recorrido
dibujar({ estado: 'ok', r: recorrido(BUS), pos: BUS, desde: null });
out.vivo = { ...pildora(), ajustes: ajustes.length, bus: enPantalla(BUS), parada: enPantalla([PARADA.lat, PARADA.lon]), margenes: ajustes.at(-1) };
dibujar({ estado: 'ok', r: recorrido(BUS), pos: BUS, desde: null });
out.quieto = { ajustes: ajustes.length };
// Dato nuevo con el bus fuera de lo visible: se reencuadra
dibujar({ estado: 'ok', r: recorrido(LEJOS), pos: LEJOS, desde: null });
out.reencuadre = { ajustes: ajustes.length, bus: enPantalla(LEJOS), parada: enPantalla([PARADA.lat, PARADA.lon]) };
// K solo cuando se sabe: 1 parada, pero no pasando, ni según horario, ni antes de su viaje anterior
const cuando = {};
for (const [k, info, extra] of [['una', { estado: 'ok', r: recorrido(BUS, 1), pos: BUS }], ['pasando', { estado: 'ok', r: recorrido(BUS, 1), pos: BUS }, { pasando: true }],
  ['horario', { estado: 'ok', r: { ...recorrido(BUS), programado: true }, pos: null }], ['encadenado', { estado: 'ok', r: { ...recorrido(BUS), encadenado: true }, pos: BUS, desde: 'T0' }],
  ['cargando', { estado: 'cargando', r: null, pos: BUS }]]) {
  Object.assign(estado.seguido, { pasando: false, ...extra });
  dibujar(info);
  cuando[k] = e['#pb-cuando'].textContent;
}
estado.seguido.pasando = false;
out.cuando = cuando;
// La persona mueve el mapa: ya no se reencuadra
const antes = ajustes.length;
estado.seguido.tocado = true;
dibujar({ estado: 'ok', r: recorrido([43.36, -1.90]), pos: [43.36, -1.90], desde: null });
out.tocado = { nuevos: ajustes.length - antes };
// Sin recorrido del servidor (404): lo mismo que la ficha, en #pb-aviso
estado.seguido.tocado = false;
dibujar({ estado: 'ninguno', r: null, pos: null, desde: null });
out.ninguno = pildora();
// En una estación de tren, «tren» y «estación», nunca «bus» (probador, #398; se repetía en Cerca)
PARADA.tipo = 'tren';
dibujar({ estado: 'ninguno', r: null, pos: null, desde: null });
out.ningunoTren = pildora();
delete PARADA.tipo;
// Revisor de #407: una fila de Cerca con minutos en directo y sin posición (E4: tiempo_real sí, posicion no) y el recorrido en 404. La fila
// de cerca.js no lleva `data-directo`: en directo es la que no tiene `.min.prog`
const filaCerca = (prog) => ({ dataset: { viaje: 'e4', parada: PARADA.id, grupo: 'euskotren', linea: 'E4', operador: 'euskotren', destino: 'Zumaia', color: '#1747a6',
  hora: '14:44', minutos: '18', pasando: '0', posicion: '0', origen: '' }, querySelector: (q) => (q === '.min' ? {} : q === '.min.prog' ? (prog ? {} : null) : null) });
const deLi = m.seguimientoDeLi || ((li) => m.seguimientoDeFila(li.dataset));      // antes, Cerca seguía solo con los data-*
PARADA.tipo = 'tren';
s.empezar(deLi(filaCerca(false)));
dibujar({ estado: 'ninguno', r: null, pos: null, desde: null });
out.directoSinPosicion = pildora();
s.empezar(deLi(filaCerca(true)));
dibujar({ estado: 'ninguno', r: null, pos: null, desde: null });
out.programadaSinRecorrido = pildora();
delete PARADA.tipo;
console.log(JSON.stringify(out));
process.exit(0);
"""


def _ejecutar(harnes):
    node = shutil.which('node')
    assert node, 'hace falta Node (la CI de GitHub lo trae)'
    with tempfile.TemporaryDirectory() as d:
        guion = Path(d) / 'cerca.mjs'
        guion.write_text(harnes, encoding='utf-8')
        r = subprocess.run([node, str(guion), str(FRONTAL)], capture_output=True, text=True, timeout=60, check=False)
    if r.returncode != 0:
        raise AssertionError(r.stderr[-2000:])
    return json.loads(r.stdout.strip().splitlines()[-1])


class TestCercaBus391(unittest.TestCase):
    _salida = None

    @property
    def s(self):
        if TestCercaBus391._salida is None:
            TestCercaBus391._salida = _ejecutar(HARNES)
        return TestCercaBus391._salida

    def visible(self, p, msg):
        # Dentro de lo que se ve, con 8 px de margen: bajo la cabecera (56) y sobre la píldora (480), que está sobre la hoja
        self.assertTrue(8 <= p['x'] <= 360 - 8 and 56 + 8 <= p['y'] <= 480 - 8, f'{msg}: {p}')

    def test_la_pildora_dice_a_cuantas_paradas_esta_el_bus(self):
        self.assertEqual(self.s['vivo']['cuando'], '4 min · a 3 paradas')
        self.assertEqual(self.s['cargando']['cuando'], '4 min · Boulevard', 'mientras no llega el recorrido, la parada y no una cifra inventada')

    def test_k_solo_cuando_se_sabe_de_verdad(self):
        c = self.s['cuando']
        self.assertEqual(c['una'], '4 min · a 1 parada')
        for caso in ('pasando', 'horario', 'encadenado', 'cargando'):
            self.assertNotIn('parada', c[caso].replace('Boulevard', ''), f'{caso}: sin K ({c[caso]})')

    def test_el_bus_y_la_parada_quedan_dentro_de_lo_visible(self):
        v = self.s['vivo']
        self.visible(v['bus'], 'el bus')
        self.visible(v['parada'], 'la parada')
        self.assertGreaterEqual(v['margenes']['paddingBottomRight'][1], 640 - 480, 'el margen de abajo cuenta la píldora y la hoja (rectVisible)')
        self.assertEqual(self.s['quieto']['ajustes'], v['ajustes'], 'con todo a la vista, no se vuelve a encuadrar')

    def test_mientras_llega_el_recorrido_se_ven_la_parada_tu_punto_y_el_bus(self):
        v = self.s['cargando']
        self.assertEqual(v['ajustes'], 1)
        for k in ('bus', 'parada', 'yo'):
            self.visible(v[k], k)
        self.assertEqual(self.s['cargando2']['ajustes'], 1, 'una sola vez')

    def test_si_el_bus_sale_de_la_vista_se_reencuadra_salvo_que_la_persona_toque_el_mapa(self):
        v = self.s['reencuadre']
        self.assertEqual(v['ajustes'], self.s['vivo']['ajustes'] + 1)
        self.visible(v['bus'], 'tras el dato nuevo, el bus otra vez a la vista')
        self.visible(v['parada'], 'y la parada')
        self.assertEqual(self.s['tocado']['nuevos'], 0, 'con el mapa movido por la persona, no se reencuadra')

    def test_sin_bus_en_camino_lo_dice_como_la_ficha(self):
        v = self.s['ninguno']
        self.assertEqual(v['aviso'], 'Ahora no hay ningún bus de la 28 en camino hacia esta parada.')
        self.assertEqual(v['etiqueta'], 'horario', 'ni «en directo»')
        self.assertNotIn('paradas', v['cuando'])

    def test_en_una_estacion_de_tren_dice_tren_y_no_bus(self):
        v = self.s['ningunoTren']
        self.assertEqual(v['aviso'], 'Ahora no hay ningún tren de la 28 en camino hacia esta estación.', v)

    def test_minutos_en_directo_sin_posicion_no_dicen_que_no_viene_ninguno(self):
        v = self.s['directoSinPosicion']
        self.assertEqual(v['aviso'], 'Sin posición en directo', v)
        self.assertEqual(v['etiqueta'], 'en directo', f'los minutos son en directo, como en la lista: {v}')
        p = self.s['programadaSinRecorrido']
        self.assertEqual(p['aviso'], 'Ahora no hay ningún tren de la E4 en camino hacia esta estación.', p)
        self.assertEqual(p['etiqueta'], 'horario', p)
        cerca = (FRONTAL / 'cerca.js').read_text(encoding='utf-8')
        self.assertIn("class=\"min${x.tiempo_real ? '' : ' prog'}\"", cerca, 'la fila de Cerca marca con .prog lo que no es en directo')


if __name__ == '__main__':
    unittest.main()
