"""#535 (dirección): con la ficha de una parada abierta, los minutos se quedaban como al abrirla. paradas.js pedía /api/parada (Dbus) o
/api/plan/parada (los demás) una vez al abrir y nunca más, y nada recalculaba la cuenta atrás. Ahora, mientras la ficha está abierta y la
pestaña a la vista, se vuelve a pedir sola y los minutos de lo que va en directo bajan con el reloj; lo que es solo horario no se mueve solo;
al volver a la pestaña se pide al momento y, mientras, lo viejo se ve viejo (hora de reloj y de cuándo es); oculta o cerrada, no pide.

Se ejecuta paradas.js de verdad en Node, en el móvil (la hoja), con un DOM pequeño que analiza el HTML de la ficha, un reloj falso
(Date.now y setInterval) y un fetch falso que cuenta las peticiones.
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
// ---- reloj falso: Date.now y setInterval van con `ahora`; `avanzar` dispara lo que toque segundo a segundo
let ahora = Date.parse('2026-12-22T09:00:00Z');
const T0 = ahora;
Date.now = () => ahora;
const intervalos = new Map();
let nid = 1;
globalThis.setInterval = (f, ms) => { intervalos.set(nid, { f, ms, prox: ahora + ms }); return nid++; };
globalThis.clearInterval = (id) => { intervalos.delete(id); };
const respirar = () => new Promise((r) => setImmediate(r));
async function avanzar(ms) {
  const fin = ahora + ms;
  while (ahora < fin) {
    ahora = Math.min(fin, ahora + 1000);
    for (const iv of [...intervalos.values()]) while (iv.prox <= ahora && [...intervalos.values()].includes(iv)) { iv.prox += iv.ms; iv.f(); }
    for (let i = 0; i < 5; i++) await respirar();
  }
}
// ---- un DOM pequeño, de verdad: analiza el HTML (bien formado) y entiende selectores de etiqueta, clase y atributo, con descendiente
const decod = (s) => s.replace(/&(amp|lt|gt|quot|#39);/g, (m, k) => ({ amp: '&', lt: '<', gt: '>', quot: '"', '#39': "'" }[k]));
const escA = (s) => String(s).replace(/&/g, '&amp;').replace(/"/g, '&quot;').replace(/</g, '&lt;');
const escT = (s) => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
const kebab = (k) => k.replace(/[A-Z]/g, (c) => '-' + c.toLowerCase()), camel = (a) => a.slice(5).replace(/-([a-z])/g, (_, c) => c.toUpperCase());
class Texto { constructor(d) { this.nodeType = 3; this.data = d; this.parentNode = null; } get textContent() { return this.data; } get outerHTML() { return escT(this.data); } }
function casa(e, s) {
  const m = /^([a-z0-9]*)((?:\.[\w-]+)*)((?:\[[^\]]+\])*)$/i.exec(s.trim());
  if (!m) throw new Error('selector sin soporte en el DOM de prueba: ' + s);
  if (m[1] && e.tagName !== m[1].toUpperCase()) return false;
  for (const c of m[2].split('.').filter(Boolean)) if (!e.clases().includes(c)) return false;
  for (const a of m[3].match(/\[[^\]]+\]/g) || []) {
    const [k, v] = a.slice(1, -1).split('=');
    if (!e.attrs.has(k) || (v != null && e.attrs.get(k) !== v.replace(/^"|"$/g, ''))) return false;
  }
  return true;
}
const casaCadena = (e, sel) => sel.split(',').some((s) => {
  const partes = s.trim().split(/\s+/);
  if (!casa(e, partes.at(-1))) return false;
  let x = e.parentNode;
  for (let i = partes.length - 2; i >= 0; i--) {
    while (x && !(x.nodeType === 1 && casa(x, partes[i]))) x = x.parentNode;
    if (!x) return false;
    x = x.parentNode;
  }
  return true;
});
class Elemento {
  constructor(tag) {
    Object.assign(this, { nodeType: 1, tagName: tag.toUpperCase(), attrs: new Map(), childNodes: [], parentNode: null, hidden: false, scrollTop: 0, offsetHeight: 300, onclick: null });
    const yo = this;
    this.style = { setProperty() {} };
    this.dataset = new Proxy({}, {
      get: (_, k) => (typeof k === 'string' ? yo.attrs.get('data-' + kebab(k)) : undefined),
      set: (_, k, v) => { yo.attrs.set('data-' + kebab(k), String(v)); return true; },
      ownKeys: () => [...yo.attrs.keys()].filter((a) => a.startsWith('data-')).map(camel),
      getOwnPropertyDescriptor: (_, k) => ({ enumerable: true, configurable: true, value: yo.attrs.get('data-' + kebab(k)) }),
    });
    this.classList = {
      contains: (c) => yo.clases().includes(c),
      toggle: (c, si) => { const cs = yo.clases().filter((x) => x !== c); if (si ?? !yo.clases().includes(c)) cs.push(c); yo.className = cs.join(' '); },
      add: (c) => yo.classList.toggle(c, true), remove: (c) => yo.classList.toggle(c, false),
    };
  }
  clases() { return (this.attrs.get('class') || '').split(/\s+/).filter(Boolean); }
  get className() { return this.attrs.get('class') || ''; }
  set className(v) { this.attrs.set('class', v); }
  getAttribute(n) { return this.attrs.has(n) ? this.attrs.get(n) : null; }
  setAttribute(n, v) { this.attrs.set(n, String(v)); }
  get children() { return this.childNodes.filter((n) => n.nodeType === 1); }
  get firstChild() { return this.childNodes[0] || null; }
  get textContent() { return this.childNodes.map((n) => n.textContent).join(''); }
  set textContent(v) { this.vaciar(); this.append(new Texto(String(v))); }
  get innerHTML() { return this.childNodes.map((n) => n.outerHTML).join(''); }
  set innerHTML(h) { this.vaciar(); analizar(h).forEach((n) => this.append(n)); }
  get outerHTML() { const t = this.tagName.toLowerCase(); return `<${t}${[...this.attrs].map(([k, v]) => ` ${k}="${escA(v)}"`).join('')}>${this.innerHTML}</${t}>`; }
  vaciar() { this.childNodes.forEach((n) => { n.parentNode = null; }); this.childNodes = []; }
  append(n) { if (n.parentNode) n.parentNode.quitar(n); n.parentNode = this; this.childNodes.push(n); }
  quitar(n) { this.childNodes = this.childNodes.filter((x) => x !== n); n.parentNode = null; }
  remove() { this.parentNode?.quitar(this); }
  insertBefore(n, ref) { if (!ref) return this.append(n); if (n.parentNode) n.parentNode.quitar(n); n.parentNode = this; this.childNodes.splice(this.childNodes.indexOf(ref), 0, n); }
  contains(n) { for (let x = n; x; x = x.parentNode) if (x === this) return true; return false; }
  closest(sel) { for (let x = this; x && x.nodeType === 1; x = x.parentNode) if (casaCadena(x, sel)) return x; return null; }
  todos() { return this.children.flatMap((c) => [c, ...c.todos()]); }
  querySelectorAll(sel) { return this.todos().filter((e) => casaCadena(e, sel)); }
  querySelector(sel) { return this.querySelectorAll(sel)[0] || null; }
  focus() { document.activeElement = this; }
  addEventListener() {}
  getBoundingClientRect() { return { top: 500, bottom: 800 }; }
}
function analizar(h) {
  const raiz = new Elemento('raiz');
  let cur = raiz;
  for (const m of h.matchAll(/<\/([a-z0-9]+)\s*>|<([a-z0-9]+)((?:\s+[\w-]+(?:="[^"]*")?)*)\s*\/?>|([^<]+)/gi)) {
    if (m[1]) cur = cur.parentNode || raiz;
    else if (m[2]) {
      const el = new Elemento(m[2]);
      for (const a of m[3].matchAll(/([\w-]+)(?:="([^"]*)")?/g)) el.attrs.set(a[1], decod(a[2] ?? ''));
      cur.append(el);
      if (!/^(br|img|input|hr)$/i.test(m[2])) cur = el;
    } else if (m[4]) cur.append(new Texto(decod(m[4])));
  }
  const nodos = [...raiz.childNodes];
  raiz.vaciar();
  return nodos;
}
// ---- la página: la hoja de la ficha (móvil) y lo que paradas.js mira de document y window
globalThis.t = (s, o) => (o ? s.replace(/\{(\w+)\}/g, (_, k) => o[k]) : s);
globalThis.window = { matchMedia: () => ({ matches: true }) };
globalThis.CustomEvent = class { constructor(type, o = {}) { this.type = type; this.detail = o.detail; } };
const oyentes = {}, oyentesG = {};
globalThis.addEventListener = (tipo, f) => { (oyentesG[tipo] ||= []).push(f); };
const ids = {};
for (const id of ['hoja-parada', 'hoja-parada-cuerpo', 'hoja-parada-cerrar']) ids['#' + id] = new Elemento('div');
ids['#hoja-parada'].hidden = true;
ids['#hoja-parada'].append(ids['#hoja-parada-cuerpo']);
globalThis.document = { querySelector: (s) => ids[s] || null, querySelectorAll: () => [], createElement: (t) => new Elemento(t), activeElement: null,
  visibilityState: 'visible', hidden: false, body: { dataset: { vista: 'mapa' }, classList: { toggle() {} } },
  addEventListener: (tipo, f) => { (oyentes[tipo] ||= []).push(f); }, dispatchEvent: (ev) => (oyentes[ev.type] || []).forEach((f) => f(ev)) };
const verPestana = (si) => { Object.assign(document, { visibilityState: si ? 'visible' : 'hidden', hidden: !si }); (oyentes.visibilitychange || []).forEach((f) => f({})); };
// ---- la API: lo que falta se calcula contra el reloj como el servidor; el 5 es solo horario y el servidor lo da igual (no se mueve solo)
const pedidas = [];
let red = true;
const llega28 = T0 + 10 * 60000;
const dbus = () => ({ id: '135', nombre: 'Boulevard', grupos: [
  { linea: '28', destino: 'Amara', pasos: [{ viaje_id: 'v28', minutos: (llega28 - ahora) / 60000, origen: 'gps', prevista: '10:10', programada: '10:08' }] },
  { linea: '5', destino: 'Benta Berri', pasos: [{ viaje_id: 'v5', minutos: 20, origen: 'horario', programada: '10:20' }] }] });
let t1 = 0;
const anden = (n) => ({ nombre: 'Amara', municipio: 'Donostia', operador: 'Euskotren', lineas: [
  { linea: 'E1', destino: n === 1 ? 'Hendaia' : 'Lasarte', grupo: 'euskotren', operador_id: 'euskotren', pasos: [{ minutos: Math.round((t1 + (n === 1 ? 6 : 9) * 60000 - ahora) / 60000), hora: n === 1 ? '10:06' : '10:09', tiempo_real: true, viaje: 'e' + n }] }] });
globalThis.fetch = async (url) => {
  pedidas.push(url);
  if (!red) throw new TypeError('Failed to fetch');
  const datos = url.startsWith('/api/parada?') ? dbus() : anden(url.includes('Q1') ? 1 : 2);
  return { ok: true, status: 200, headers: { get: () => null }, json: async () => datos };
};
const capa = () => ({ addTo() { return this; }, remove() {}, clearLayers() {}, addLayers() {}, addLayer() {}, removeLayer() {}, removeLayers() {}, on() { return this; }, hasLayer: () => false });
const L = { markerClusterGroup: capa, layerGroup: capa, divIcon: (o) => o, latLng: (a, b) => [a, b], marker: () => ({ on() { return this; } }) };
const mapa = { on() {}, getZoom: () => 17, setView() {}, hasLayer: () => false, getSize: () => ({ y: 800 }), getContainer: () => ({ getBoundingClientRect: () => ({ top: 0 }) }),
  panBy() {}, latLngToContainerPoint: () => ({ x: 0, y: 100 }), closePopup() {} };
const { crearParadas } = await import(dir + '/paradas.js');
const etiquetaSalida = (x) => (x.origen === 'horario' ? '<small class="etq etq-horario">horario</small>' : '');
const par = crearParadas({ estado: { seleccion: new Set(), todas: [] }, L, mapa, params: new URLSearchParams(), verGrupo: () => true, lineaFoco: () => null,
  lineasActivas: () => ['28', '5'], avisosParada: () => [], htmlAvisosTarjeta: () => '', etiquetaSalida, apodoLinea: () => '', htmlFestivoEstimado: () => '',
  enfocarBus: () => {}, tus: { ponerEstrella() {} }, alAbrir() {} });
const cuerpo = ids['#hoja-parada-cuerpo'];
const fila = (l) => cuerpo.querySelectorAll('li.salida').find((li) => li.dataset.linea === l);
const min = (l) => fila(l)?.querySelector('.min')?.firstChild?.textContent?.trim() ?? null;
const n = (prefijo) => pedidas.filter((u) => u.startsWith(prefijo)).length;
const out = {};

// Dbus: abrir y dejarla dos minutos sin tocar
red = true;
await par.abrirParadaDe({ id: 'dbus:135', nombre: 'Boulevard', grupo: 'dbus', lat: 43.3, lon: -1.98 });
out.alAbrir = { pedidas: n('/api/parada?'), m28: min('28'), m5: min('5') };
const boton = fila('28').querySelector('.salida-fila');
boton.focus();
red = false;                                  // 40 s sin que el servidor conteste: lo del directo baja igual, con el reloj
await avanzar(40000);
out.entre = { m28: min('28'), m5: min('5') };
red = true;
await avanzar(80000);
out.dosMin = { pedidas: n('/api/parada?'), m28: min('28'), m5: min('5'), mismoBoton: fila('28')?.querySelector('.salida-fila') === boton,
  foco: document.activeElement === boton && cuerpo.contains(boton), etiqueta: boton.getAttribute('aria-label'), minutosFila: fila('28').dataset.minutos };
// Pestaña oculta 1 min: nada pide; al volver, primero se ve viejo y se pide al momento; después, al día
let antes = n('/api/parada?');
verPestana(false);
await avanzar(60000);
out.oculta = { pedidas: n('/api/parada?') - antes, intervalos: intervalos.size };
antes = n('/api/parada?');
verPestana(true);
out.alVolver = { pedidas: n('/api/parada?') - antes, viejo: cuerpo.querySelector('.parada-card').classList.contains('viejo'), m28: fila('28').querySelector('.min').textContent.trim() };
for (let i = 0; i < 5; i++) await respirar();
out.trasVolver = { viejo: cuerpo.querySelector('.parada-card').classList.contains('viejo'), m28: min('28'), nota: !!cuerpo.querySelector('.ficha-viejo') };
// Sin red un minuto: hora de reloj, sin minutos que finjan ser de ahora, y una línea que dice de cuándo es
red = false;
await avanzar(60000);
out.sinRed = { viejo: cuerpo.querySelector('.parada-card').classList.contains('viejo'), m28: fila('28').querySelector('.min').textContent.trim(),
  nota: cuerpo.querySelector('.ficha-viejo')?.textContent ?? null };
red = true;
await avanzar(30000);
out.vuelveRed = { viejo: cuerpo.querySelector('.parada-card').classList.contains('viejo'), m28: min('28'), nota: !!cuerpo.querySelector('.ficha-viejo') };
// Cerrada: no pide nada más ni deja temporizadores
par.cerrarTarjeta();
antes = n('/api/parada?');
await avanzar(90000);
out.cerrada = { pedidas: n('/api/parada?') - antes, intervalos: intervalos.size };

// Euskotren: una estación con dos andenes; los dos se vuelven a pedir y sus minutos bajan
t1 = ahora;
await par.abrirParadaDe({ id: 'euskotren:Q1', ids: ['euskotren:Q1', 'euskotren:Q2'], nombre: 'Amara', grupo: 'euskotren', tipo: 'tren', lat: 43.31, lon: -1.98 });
out.estacion = { alAbrir: n('/api/plan/parada?'), mE1: min('E1') };
await avanzar(125000);
out.estacion.dosMin = n('/api/plan/parada?');
out.estacion.mE1 = [out.estacion.mE1, cuerpo.querySelectorAll('li.salida').map((li) => li.querySelector('.min').firstChild.textContent.trim())];
out.minutosPasados = (ahora - t1) / 60000;
console.log(JSON.stringify(out));
"""


class TestFichaViva535(unittest.TestCase):
    _salida = None

    @property
    def s(self):
        if TestFichaViva535._salida is None:
            node = shutil.which('node')
            self.assertIsNotNone(node, 'hace falta Node (la CI de GitHub lo trae)')
            with tempfile.TemporaryDirectory() as d:
                guion = Path(d) / 'viva.mjs'
                guion.write_text(HARNES, encoding='utf-8')
                r = subprocess.run([node, str(guion), str(FRONTAL)], capture_output=True, text=True, timeout=60, check=False)
            self.assertEqual(r.returncode, 0, r.stderr[-3000:])
            TestFichaViva535._salida = json.loads(r.stdout.strip().splitlines()[-1])
        return TestFichaViva535._salida

    def test_abierta_dos_minutos_vuelve_a_pedir_sola_sin_rehacer_las_filas(self):
        self.assertEqual(self.s['alAbrir'], {'pedidas': 1, 'm28': '10 min', 'm5': '20 min'})
        d = self.s['dosMin']
        self.assertGreaterEqual(d['pedidas'], 4, 'cada 30 s mientras está abierta: en 2 min, la de abrir y cuatro más')
        self.assertLessEqual(d['pedidas'], 6, 'sin pedir de más')
        self.assertEqual(d['m28'], '8 min', 'el 28 llega a las 10:10: a las 10:02 faltan 8 min, como al cerrar y volver a abrir')
        self.assertEqual(d['minutosFila'], '8', 'la fila lleva lo que falta ahora (seguir este bus parte de ahí)')
        self.assertIn('8 min', d['etiqueta'], 'el lector oye lo mismo que se ve')
        self.assertEqual(d['m5'], '20 min', 'el horario no se mueve solo con el reloj: solo cambia lo que diga el servidor')
        self.assertTrue(d['mismoBoton'], 'la fila es la misma: sin parpadeo ni salto de desplazamiento')
        self.assertTrue(d['foco'], 'el foco sigue en la fila que lo tenía')

    def test_entre_dos_peticiones_la_cuenta_atras_baja_con_el_reloj_y_el_horario_no(self):
        self.assertEqual(self.s['entre'], {'m28': '9 min', 'm5': '20 min'}, 'a los 40 s, sin respuesta nueva: el 28 de 10 a 9; el horario, quieto')

    def test_oculta_o_cerrada_no_pide_y_al_volver_se_pone_al_dia(self):
        self.assertEqual(self.s['oculta'], {'pedidas': 0, 'intervalos': 0})
        v = self.s['alVolver']
        self.assertEqual(v['pedidas'], 1, 'al volver se pide al momento')
        self.assertTrue(v['viejo'], 'mientras llega, lo de hace más de un minuto se ve viejo')
        self.assertRegex(v['m28'], r'^\d\d:\d\d$', 'y en hora de reloj, no «8 min» de hace un minuto')
        self.assertEqual(self.s['trasVolver'], {'viejo': False, 'm28': '7 min', 'nota': False})
        self.assertEqual(self.s['cerrada'], {'pedidas': 0, 'intervalos': 0}, 'cerrada, ni pide ni deja temporizadores')

    def test_sin_red_lo_viejo_se_ve_viejo_y_dice_de_cuando_es(self):
        d = self.s['sinRed']
        self.assertTrue(d['viejo'])
        self.assertEqual(d['m28'], '10:10', 'la hora prevista, que sigue siendo cierta')
        self.assertEqual(d['nota'], 'Sin conexión. Datos de hace 1\u00a0min.')
        self.assertEqual(self.s['vuelveRed'], {'viejo': False, 'm28': '6 min', 'nota': False})

    def test_una_estacion_de_euskotren_se_vuelve_a_pedir_entera_y_sus_minutos_bajan(self):
        e = self.s['estacion']
        self.assertEqual(e['alAbrir'], 2, 'un andén, una petición')
        self.assertGreaterEqual(e['dosMin'], 2 + 2 * 4, 'los dos andenes, cada 30 s')
        self.assertLessEqual(e['dosMin'], 2 + 2 * 5)
        self.assertEqual(e['mE1'], ['6 min', ['4 min', '7 min']], '2 min después, 6 → 4 y 9 → 7')


if __name__ == '__main__':
    unittest.main()
