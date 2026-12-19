"""#391 (C2): en la ficha de parada del mapa, cada línea es una fila que enseña su próximo bus y su recorrido hasta la parada.

La ficha sigue abierta, la fila queda pulsada y debajo de la lista hay una línea de estado. El bus y la parada quedan dentro de la
parte visible del mapa (bajo la cabecera y sobre la ficha). Otra fila sustituye a la anterior sin crecer el historial; la misma, la
suelta. Atrás: el primero suelta la fila y el segundo cierra la ficha y devuelve el mapa a donde estaba.
Se ejecuta seguir.js de verdad en Node, con un documento, un mapa de Mercator (360×640) y un historial como el de Chromium de mentira.
"""

import json
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

FRONTAL = Path(__file__).resolve().parents[3] / 'operadores' / 'dbus' / 'frontend'

# Catálogo de textos: el motor (i18n.js) y sus diccionarios por lengua, que index.html carga antes que él
CATALOGO_I18N = ('i18n-eu.js', 'i18n-en.js', 'i18n.js')


def texto_i18n():
    """Los tres ficheros del catálogo, juntos: las pruebas de claves y traducciones valen para todos."""
    return ''.join((FRONTAL / f).read_text(encoding='utf-8') for f in CATALOGO_I18N)

HARNES = r"""
const dir = process.argv[2];
globalThis.t = (k, p) => (p ? Object.entries(p).reduce((s, [a, b]) => s.replaceAll(`{${a}}`, b), k) : k);
// El historial como el de Chromium: pushState corta lo de delante; back() es asíncrono y avisa con popstate (captura primero)
const pops = [];
globalThis.addEventListener = (tipo, fn, cap) => { if (tipo === 'popstate') pops.push({ fn, cap: !!cap }); };
const hist = { entradas: [{ pagina: 'previa' }, {}], i: 1 };
let salio = 0;
function popstate() {
  const e = { parado: false, stopImmediatePropagation() { this.parado = true; }, stopPropagation() { this.parado = true; } };
  for (const l of [...pops.filter((x) => x.cap), ...pops.filter((x) => !x.cap)]) { if (e.parado) break; l.fn(e); }
}
globalThis.history = { get state() { return hist.entradas[hist.i]; }, get length() { return hist.entradas.length; },
  pushState(x) { hist.entradas.splice(hist.i + 1); hist.entradas.push(x); hist.i++; }, replaceState(x) { hist.entradas[hist.i] = x; },
  back() { setTimeout(() => { if (hist.i > 0) { hist.i--; if (hist.i === 0) salio++; else popstate(); } }, 0); } };
const espera = (ms) => new Promise((r) => setTimeout(r, ms));

// El móvil de 360×640: cabecera de 56 px y la ficha de parada abajo (con una fila elegida, el 45 %: desde 352)
const ANCHO = 360, ALTO = 640, TOPE_FICHA = 352;
globalThis.innerWidth = ANCHO; globalThis.innerHeight = ALTO;
const caja = (left, top, right, bottom) => ({ left, top, right, bottom, width: right - left, height: bottom - top });
const oyentes = {}, clases = new Set(), registro = [];
globalThis.CustomEvent = class { constructor(type, o = {}) { this.type = type; this.detail = o.detail; } };
const elem = (extra) => ({ hidden: false, dataset: {}, style: { setProperty() {} }, textContent: '', oyentes: {}, addEventListener(e, f) { this.oyentes[e] = f; },
  focus() {}, getBoundingClientRect: () => caja(0, 0, 0, 0), ...extra });
const e = {};
for (const id of ['#vista-favoritos', '#pildora-bus', '#pb-linea', '#pb-destino', '#pb-cuando', '#pb-etiqueta', '#pb-aviso', '#pb-siguiente', '#pb-abrir', '#pb-cerrar', '#panel-cerca']) e[id] = elem();
e['#hoja-buses'] = elem({ parentElement: { getBoundingClientRect: () => caja(0, 0, ANCHO, ALTO) } });
e['.cabecera'] = elem({ getBoundingClientRect: () => caja(0, 0, ANCHO, 56) });
// Con `crece`, la hoja sube 44 px cuando la línea de estado tiene texto (como en el navegador: la DOM falsa de antes no lo veía)
let crece = false;
e['#hoja-parada'] = elem({ getBoundingClientRect() { return this.hidden ? caja(0, 0, 0, 0) : caja(0, TOPE_FICHA - (crece && estadoEl.textContent ? 44 : 0), ANCHO, ALTO); } });
// La ✕ de la ficha: como paradas.js, la oculta y avisa de que ya no hay ficha abierta
e['#hoja-parada-cerrar'] = elem({ click() { registro.push('cerrar ficha'); e['#hoja-parada'].hidden = true; document.dispatchEvent(new CustomEvent('garaiz:ficha', { detail: null })); } });
const estadoEl = elem();
let filas = [];
globalThis.document = {
  querySelector: (s) => e[s] || null,
  querySelectorAll: (s) => (s.includes('li.salida[data-ficha]') ? filas : s === '.ficha-estado' ? [estadoEl] : []),
  addEventListener: (tipo, fn) => { (oyentes[tipo] ||= []).push(fn); }, dispatchEvent: (ev) => (oyentes[ev.type] || []).forEach((f) => f(ev)),
  activeElement: null, body: { dataset: { vista: 'mapa' }, classList: { toggle: (c, si) => (si ? clases.add(c) : clases.delete(c)) } },
};
globalThis.window = { innerWidth: ANCHO, addEventListener() {} };

const paradas = await import(dir + '/paradas.js');
const m = await import(dir + '/seguir.js');
const centrar = await import(dir + '/centrar.js');
// Las filas salen del HTML de verdad de la ficha: sus data-* son el contrato con seguir.js
function filaDe(html) {
  const dataset = {};
  for (const [, k, v] of html.matchAll(/data-([a-z]+)="([^"]*)"/g)) dataset[k] = v.replace(/&amp;/g, '&');
  const boton = { atributos: { 'aria-pressed': /aria-pressed="(\w+)"/.exec(html)?.[1] }, setAttribute(k, v) { this.atributos[k] = v; } };
  return { dataset, html, boton, querySelector: (s) => (s === '.salida-fila' ? boton : null) };
}
const PARADA = { id: 'dbus:135', nombre: 'Boulevard', lat: 43.3215, lon: -1.9848 };
const base = { parada: PARADA.id, grupo: 'dbus', destino: 'Amara', color: '#e2001a', minutos: 4, falta: '4 min', etiqueta: '' };
filas = [filaDe(paradas.htmlFilaFicha({ ...base, linea: '28', viaje: 'T1', hora: '14:30', posicion: true })),
  filaDe(paradas.htmlFilaFicha({ ...base, linea: '5', viaje: 'T2', hora: '14:32', posicion: false })),
  filaDe(paradas.htmlFilaFicha({ ...base, linea: '33', viaje: '', hora: '15:10', posicion: false }))];

// Un mapa de Mercator de 360×640 en (0, 0); fitBounds como Leaflet: el mayor zoom (≤ maxZoom) en que cabe en lo que dejan los márgenes
const proj = (lat, lon, z) => { const s = 256 * 2 ** z, r = lat * Math.PI / 180; return { x: (lon + 180) / 360 * s, y: (1 - Math.log(Math.tan(r) + 1 / Math.cos(r)) / Math.PI) / 2 * s }; };
const unproj = (x, y, z) => { const s = 256 * 2 ** z; return { lat: 180 / Math.PI * Math.atan(Math.sinh(Math.PI - 2 * Math.PI * y / s)), lng: x / s * 360 - 180 }; };
let centro = { lat: 43.3183, lng: -1.9812 }, zoom = 15;
const ajustes = [];
const ll = (q) => [q.lat ?? q[0], q.lng ?? q[1]];
const mapa = {
  getContainer: () => ({ getBoundingClientRect: () => caja(0, 0, ANCHO, ALTO) }), invalidateSize() {}, getCenter: () => ({ ...centro }), getZoom: () => zoom,
  latLngToContainerPoint(q) { const [a, b] = ll(q), c = proj(centro.lat, centro.lng, zoom), p = proj(a, b, zoom); return { x: p.x - c.x + ANCHO / 2, y: p.y - c.y + ALTO / 2 }; },
  setView(c, z) { centro = { lat: ll(c)[0], lng: ll(c)[1] }; zoom = z ?? zoom; registro.push('setView'); return this; },
  fitBounds(b, o) {
    ajustes.push(o);
    const [sw, ne] = b, tl = o.paddingTopLeft, br = o.paddingBottomRight, libre = { x: ANCHO - tl[0] - br[0], y: ALTO - tl[1] - br[1] };
    for (zoom = o.maxZoom; zoom > 3; zoom--) { const a = proj(ne[0], sw[1], zoom), c = proj(sw[0], ne[1], zoom); if (c.x - a.x <= libre.x && c.y - a.y <= libre.y) break; }
    const a = proj(ne[0], sw[1], zoom), c = proj(sw[0], ne[1], zoom);
    const medio = { x: (a.x + c.x) / 2 - (tl[0] + libre.x / 2 - ANCHO / 2), y: (a.y + c.y) / 2 - (tl[1] + libre.y / 2 - ALTO / 2) };
    centro = unproj(medio.x, medio.y, zoom);
    return this;
  },
  removeLayer: () => registro.push('-capa'), closePopup: () => registro.push('cerrar ventana'), on() {},
};
const estado = { todas: [PARADA], datos: { modo: 'directo', vehiculos: [] }, trenes: [], seguido: null, tramos: {} };
const s = m.crearSeguir({ estado, mapa, capas: [{ addTo: () => registro.push('+capa') }], fuera: { alternarHoja: (a) => registro.push('hoja ' + a), repintar: () => registro.push('repintar'),
  abrirVista() {}, abrirParadaDe() {}, abrirLinea() {} } });
s.iniciar();
const tocar = (k) => (oyentes.click || []).forEach((f) => f({ target: { closest: (q) => (q === 'li.salida[data-ficha]' ? filas[k] : q === '.salida-fila' ? filas[k].boton : null) } }));
// Lo que hace lineasmapa.js al dibujar el seguimiento: deja en `estado.seguido` lo que sabe del recorrido y llama a seguir.pintar()
const dibujar = (info) => { if (estado.seguido) estado.seguido.tramoInfo = info; s.pintar(); };
const pulsadas = () => filas.map((f) => f.boton.atributos['aria-pressed']);
const enPantalla = (q) => { const p = mapa.latLngToContainerPoint(q); return { x: Math.round(p.x), y: Math.round(p.y) }; };
const BUS = [43.3290, -1.9700], LEJOS = [43.3000, -1.9300];
const recorrido = (desde) => ({ puntos: [desde, [(desde[0] + PARADA.lat) / 2, (desde[1] + PARADA.lon) / 2], [PARADA.lat, PARADA.lon]], paradas: 3, metros: 1200 });
const out = {};

const h0 = history.length;
// 1. Tocar la 28: la ficha sigue, la fila pulsada, el mapa deja solo ese bus (repinta sin las otras capas), una entrada de historial
tocar(0);
out.elegir = { seguido: estado.seguido && { viaje: estado.seguido.viaje, parada: estado.seguido.parada, origen: estado.seguido.origen }, pulsadas: pulsadas(),
  tope: clases.has('ficha-con-bus'), historial: history.length - h0, pildora: e['#pildora-bus'].hidden, registro: registro.splice(0), ficha: !e['#hoja-parada'].hidden };
// 2. Llega el recorrido con el bus en directo: «A 3 paradas · en directo», y el bus y la parada dentro de lo visible
dibujar({ estado: 'ok', r: recorrido(BUS), pos: BUS, desde: null });
out.vivo = { estado: estadoEl.textContent, ajustes: ajustes.length, bus: enPantalla(BUS), parada: enPantalla([PARADA.lat, PARADA.lon]), zoom };
dibujar({ estado: 'ok', r: recorrido(BUS), pos: BUS, desde: null });
out.quieto = { ajustes: ajustes.length };
// El bus sale de lo visible con un dato nuevo y la persona no ha tocado el mapa: se vuelve a encuadrar
dibujar({ estado: 'ok', r: recorrido(LEJOS), pos: LEJOS, desde: null });
out.reencuadre = { ajustes: ajustes.length, bus: enPantalla(LEJOS), parada: enPantalla([PARADA.lat, PARADA.lon]) };
// …pero si la persona ha movido el mapa, ya no
estado.seguido.tocado = true;
dibujar({ estado: 'ok', r: recorrido(BUS), pos: [43.36, -1.90], desde: null });
out.tocado = { ajustes: ajustes.length };
// 3. Los textos de la línea de estado
const textos = {};
for (const [k, info, extra] of [['una', { estado: 'ok', r: { ...recorrido(BUS), paradas: 1 }, pos: BUS }], ['llegando', { estado: 'ok', r: recorrido(BUS), pos: BUS }, { pasando: true }],
  ['encadenado', { estado: 'ok', r: { ...recorrido(BUS), encadenado: true }, pos: BUS, desde: 'T0' }], ['horario', { estado: 'ok', r: { ...recorrido(BUS), aproximado: true, programado: true }, pos: null }],
  ['cargando', { estado: 'cargando', r: null, pos: BUS }]]) {
  Object.assign(estado.seguido, { pasando: false, ...extra });
  dibujar(info);
  textos[k] = estadoEl.textContent;
}
estado.seguido.pasando = false;
out.textos = textos;
// 4. El servidor dice que no hay recorrido (404): se dice en una línea y no se dibuja nada (ni el vehículo)
registro.splice(0);
dibujar({ estado: 'ninguno', r: null, pos: BUS });
out.ninguno = { estado: estadoEl.textContent, pasado: !!estado.seguido.pasado, posicion: estado.seguido.posicion, registro: registro.splice(0) };
// 5. Otra fila sustituye a la anterior sin crecer el historial
tocar(1);
out.otra = { viaje: estado.seguido?.viaje, pulsadas: pulsadas(), historial: history.length - h0, estado: estadoEl.textContent };
dibujar({ estado: 'ok', r: { ...recorrido(BUS), aproximado: true, programado: true }, pos: null });
out.otraHorario = estadoEl.textContent;
// 6. Tocar la elegida la suelta: vuelven las capas, nada pulsado, sin línea de estado ni tope
registro.splice(0);
tocar(1);
out.soltar = { seguido: estado.seguido, pulsadas: pulsadas(), estado: estadoEl.textContent, tope: clases.has('ficha-con-bus'), registro: registro.splice(0), historial: history.length - h0 };
// 7. Una línea sin viaje: se dice que no hay bus en camino y no se dibuja nada
ajustes.length = 0;
tocar(2);
out.sinViaje = { seguido: estado.seguido, pulsadas: pulsadas(), estado: estadoEl.textContent, ajustes: ajustes.length, registro: registro.splice(0), historial: history.length - h0 };
// 8. Veinte cambios de fila: el historial no crece
for (let k = 0; k < 20; k++) tocar(k % 2);
out.veinte = history.length - h0;
// 9. Atrás: el primero suelta la fila y deja la ficha; el segundo cierra la ficha y el mapa vuelve a donde estaba antes de elegir
await espera(5);
registro.splice(0);
history.back(); await espera(20);
out.atras1 = { seguido: estado.seguido, pulsadas: pulsadas(), ficha: !e['#hoja-parada'].hidden, historial: history.length - h0, salio, registro: registro.splice(0) };
centro = { lat: 43.0, lng: -2.2 };
history.back(); await espera(20);
out.atras2 = { ficha: !e['#hoja-parada'].hidden, salio, registro: registro.splice(0), centro };
// 10. Con una fila elegida, se abre otra parada (o la ficha se cierra con su ✕): la fila se suelta y su entrada queda libre
e['#hoja-parada'].hidden = false;
tocar(0);
document.dispatchEvent(new CustomEvent('garaiz:ficha', { detail: { ids: ['dbus:999'] } }));
out.otraParada = { seguido: estado.seguido, marca: history.state.ficha, pulsadas: pulsadas() };
// 11. En el ordenador la ficha es una ventana de Leaflet encima de la parada (280×330 px): con una fila elegida y el bus llegando desde
// arriba, la ventana se aparta al lado contrario al recorrido y no tapa ni el bus, ni la parada, ni el recorrido. Al soltar, vuelve encima
e['#hoja-parada'].hidden = true;
const ventana = { options: { className: 'popup-parada', offset: [0, 7], autoPan: true }, actualizada: 0, update() { this.actualizada++; },
  clases: new Set(), getElement() { const v = this; return { classList: { add: (c) => v.clases.add(c), remove: (c) => v.clases.delete(c) }, getBoundingClientRect: () => caja(0, 0, 280, 330) }; } };
mapa.eachLayer = (f) => f(ventana);
const ARRIBA = [PARADA.lat + 0.004, PARADA.lon + 0.0004];       // el bus, encima de la parada (un poco al este)
tocar(0);
dibujar({ estado: 'ok', r: recorrido(ARRIBA), pos: ARRIBA, desde: null });
const sp = enPantalla([PARADA.lat, PARADA.lon]), [ox, oy] = ventana.options.offset;
// Leaflet: la ventana, centrada en x + offset.x, con su borde de abajo en y + offset.y
const rectVentana = { left: sp.x + ox - 140, right: sp.x + ox + 140, top: sp.y + oy - 330, bottom: sp.y + oy };
const tapa = (q) => { const p = enPantalla(q); return p.x >= rectVentana.left && p.x <= rectVentana.right && p.y >= rectVentana.top && p.y <= rectVentana.bottom; };
out.ventana = { rect: rectVentana, ancho: ANCHO, alto: ALTO, sinPico: ventana.clases.has('al-lado'), autoPan: ventana.options.autoPan, actualizada: ventana.actualizada,
  tapados: [ARRIBA, ...recorrido(ARRIBA).puntos].filter(tapa).length, bus: enPantalla(ARRIBA), parada: sp, ajuste: ajustes.at(-1) };
tocar(0);
out.ventanaSuelta = { offset: ventana.options.offset, autoPan: ventana.options.autoPan, sinPico: ventana.clases.has('al-lado') };
delete mapa.eachLayer;
e["#hoja-parada"].hidden = false;
// 12. Sin ubicación, la píldora «Activar ubicación» (de 72 a 116 px) también tapa: el encuadre deja el bus y la parada por debajo
e['#btn-ubicacion.pildora'] = elem({ getBoundingClientRect: () => caja(180, 72, 350, 116) });
tocar(0);
dibujar({ estado: 'ok', r: recorrido(BUS), pos: BUS, desde: null });
out.pildora = { ajuste: ajustes.at(-1), bus: enPantalla(BUS), parada: enPantalla([PARADA.lat, PARADA.lon]) };
tocar(0);
delete e['#btn-ubicacion.pildora'];
// 13. La línea de estado hace crecer la ficha (revisor, #398 vuelta 2). En el móvil, el encuadre mide la hoja ya crecida: la parada,
// por encima de ella; en el ordenador, la ventana (anclada por abajo) se aparta con su altura final y no se mete bajo la cabecera
crece = true;
const NORTE = [PARADA.lat + 0.006, PARADA.lon + 0.0005];          // recto desde el norte: el alto es lo que manda en el encuadre
tocar(0);
dibujar({ estado: 'ok', r: recorrido(NORTE), pos: NORTE, desde: null });
out.creceMovil = { parada: enPantalla([PARADA.lat, PARADA.lon]), bus: enPantalla(NORTE), hoja: e['#hoja-parada'].getBoundingClientRect().top };
tocar(0);
crece = false;
e['#hoja-parada'].hidden = true;
const alta = { options: { className: 'popup-parada', offset: [0, 7], autoPan: true }, actualizada: 0, update() { this.actualizada++; }, clases: new Set(),
  getElement() { const v = this; return { classList: { add: (c) => v.clases.add(c), remove: (c) => v.clases.delete(c) },
    getBoundingClientRect: () => caja(0, 0, 160, 380 + (estadoEl.textContent ? 22 * Math.ceil(estadoEl.textContent.length / 30) : 0)) }; } };
mapa.eachLayer = (f) => f(alta);
const ABAJO = [PARADA.lat - 0.004, PARADA.lon - 0.0004];       // el bus llega desde abajo: la parada queda arriba, junto a la cabecera
// Como Leaflet con su CSS: el borde de abajo en la parada + offset.y − 20 px de margen (leaflet.css)
globalThis.getComputedStyle = () => ({ marginBottom: '20px' });
const topeVentana = () => { const sp = enPantalla([PARADA.lat, PARADA.lon]), h = alta.getElement().getBoundingClientRect().height; return Math.round(sp.y + alta.options.offset[1] - 20 - h); };
out.creceVentana = [];
for (const [k, info] of [[0, { estado: 'ok', r: recorrido(ABAJO), pos: ABAJO, desde: null }], [1, { estado: 'ok', r: { ...recorrido(ABAJO), programado: true, aproximado: true }, pos: null }],
  [0, { estado: 'ok', r: recorrido(ABAJO), pos: ABAJO, desde: null }]]) {
  tocar(k);
  dibujar(info);
  out.creceVentana.push({ fila: k, texto: estadoEl.textContent, arriba: topeVentana(), apartada: !!alta.__antes });
}
// Una fila sin bus en camino (el servidor no da recorrido): la ventana vuelve encima de la parada, con su autoPan
dibujar({ estado: 'ninguno', r: null, pos: null });
delete globalThis.getComputedStyle;
out.creceNinguno = { offset: alta.options.offset, autoPan: alta.options.autoPan, apartada: !!alta.__antes, texto: estadoEl.textContent };
tocar(0);
delete mapa.eachLayer;
e['#hoja-parada'].hidden = false;
// 14. Probador, #398. (a) En una estación de tren, «tren» y «estación», nunca «bus»; (b) minutos en directo sin posición ni recorrido:
// «Sin posición en directo», no «ninguno»
out.textosTren = { tren: m.estadoFicha({ viaje: 'e4', linea: 'E4' }, { estado: 'ninguno' }, 'tren'), sinViajeTren: m.estadoFicha({ viaje: '', linea: 'E4' }, null, 'tren'),
  bus: m.estadoFicha({ viaje: 'V40', linea: '40' }, { estado: 'ninguno' }, 'bus'),
  directo: m.estadoFicha({ viaje: 'e4', linea: 'E4', sinPosicion: true }, { estado: 'ninguno' }, 'tren'),
  dataDirecto: [paradas.htmlFilaFicha({ ...base, linea: '1', viaje: 'x', prog: false }).includes('data-directo="1"'), paradas.htmlFilaFicha({ ...base, linea: '1', viaje: 'x', prog: true }).includes('data-directo="0"')] };
// Y de punta a punta: una fila en directo sin posición cuyo recorrido no existe (404)
const vivaSin = filaDe(paradas.htmlFilaFicha({ ...base, linea: '9', viaje: 'V9', hora: '14:50', posicion: false, prog: false }));
filas.push(vivaSin);
tocar(3);
dibujar({ estado: 'ninguno', r: null, pos: null });
out.vivaSin = estadoEl.textContent;
tocar(3);
filas.pop();
// (c) En el móvil, zoom 15 como poco: con el bus a 3 km no cabe todo; mandan la parada y el final del recorrido
const LEJISIMOS = [PARADA.lat + 0.027, PARADA.lon + 0.002];
mapa.project = (q, z) => { const [a, b] = ll(q); return proj(a, b, z); };
tocar(0);
dibujar({ estado: 'ok', r: recorrido(LEJISIMOS), pos: LEJISIMOS, desde: null });
const cerca = (f) => { const q = recorrido(LEJISIMOS).puntos[1]; return [PARADA.lat + (q[0] - PARADA.lat) * f, PARADA.lon + (q[1] - PARADA.lon) * f]; };
out.zoomMin = { zoom, recortado: !!estado.seguido.recortado, parada: enPantalla([PARADA.lat, PARADA.lon]), tramo: enPantalla(cerca(0.1)), ajuste: ajustes.at(-1) };
const ajustesRecorte = ajustes.length;
dibujar({ estado: 'ok', r: recorrido(LEJISIMOS), pos: LEJISIMOS, desde: null });
out.zoomMinQuieto = ajustes.length - ajustesRecorte;
tocar(0);
const CERCA = [PARADA.lat + 0.003, PARADA.lon + 0.0005];         // a unos 340 m: cabe a zoom 15
tocar(0);
dibujar({ estado: 'ok', r: recorrido(CERCA), pos: CERCA, desde: null });
out.zoomCerca = { zoom, recortado: !!estado.seguido.recortado, bus: enPantalla(CERCA) };
tocar(0);
delete mapa.project;
// (d) La fila elegida, entera sobre la línea de estado fija: la lista se desplaza lo justo
const lista = { scrollTop: 0, getBoundingClientRect: () => caja(0, 352, ANCHO, ALTO), querySelector: (q) => (q === '.ficha-estado' ? estadoEl : null) };
estadoEl.getBoundingClientRect = () => (estadoEl.textContent ? caja(0, 590, ANCHO, ALTO) : caja(0, ALTO, ANCHO, ALTO));
filas.forEach((f, k) => { f.closest = (q) => (q.includes('#hoja-parada') ? lista : null); f.getBoundingClientRect = () => caja(0, 470 + 60 * k - lista.scrollTop, ANCHO, 470 + 60 * k + 56 - lista.scrollTop); });
tocar(2);                                           // la tercera (sin viaje): de 590 a 646, bajo la línea de estado
out.filaEntera = { scroll: lista.scrollTop, fila: filas[2].getBoundingClientRect(), pie: estadoEl.getBoundingClientRect().top, texto: estadoEl.textContent };
tocar(2);
// (e) Revisor, #398 vuelta 4: con una fila elegida, la persona baja por la lista y los datos nuevos no la devuelven a la fila
filas.forEach((f, k) => { f.getBoundingClientRect = () => caja(0, 560 + 60 * k - lista.scrollTop, ANCHO, 616 + 60 * k - lista.scrollTop); });
lista.scrollTop = 0;
tocar(0);                                           // la primera, de 560 a 616, bajo la línea de estado: se pone entera
dibujar({ estado: 'ok', r: recorrido(CERCA), pos: CERCA, desde: null });
const puesta = lista.scrollTop;
lista.scrollTop = 300;                              // la persona baja por la lista
dibujar({ estado: 'ok', r: recorrido(CERCA), pos: CERCA, desde: null });
const conDato = lista.scrollTop;
dibujar({ estado: 'ninguno', r: null, pos: null });       // y aunque cambie la línea de estado
out.listaQuieta = { puesta, conDato, conEstado: lista.scrollTop, texto: estadoEl.textContent };
tocar(0);
// (f) Revisor de #426: con la cabecera fija (nombre y ★, `sticky`) arriba de la lista, la fila elegida no se coloca debajo de ella
const cabeza = { getBoundingClientRect: () => caja(0, 352, ANCHO, 410) };
lista.querySelector = (q) => (q === '.ficha-estado' ? estadoEl : q === '.parada-card > h3' ? cabeza : null);
filas.forEach((f, k) => { f.getBoundingClientRect = () => caja(0, 470 + 60 * k - lista.scrollTop, ANCHO, 470 + 60 * k + 56 - lista.scrollTop); });
lista.scrollTop = 200;                              // la segunda fila, de 330 a 386: bajo la cabecera (352–410)
tocar(1);
dibujar({ estado: 'ok', r: recorrido(CERCA), pos: CERCA, desde: null });      // con su línea de estado: se coloca
out.bajoCabecera = { scroll: lista.scrollTop, fila: filas[1].getBoundingClientRect(), cabeza: 410, texto: estadoEl.textContent };
tocar(1);
filas.forEach((f) => { delete f.closest; delete f.getBoundingClientRect; });
delete estadoEl.getBoundingClientRect;
// Lo puro: lo visible, medido en un solo sitio
out.puro = { rect: centrar.rectVisible(mapa).m };
console.log(JSON.stringify(out));
process.exit(0);
"""


def _ejecutar(harnes):
    node = shutil.which('node')
    assert node, 'hace falta Node (la CI de GitHub lo trae)'
    with tempfile.TemporaryDirectory() as d:
        guion = Path(d) / 'ficha.mjs'
        guion.write_text(harnes, encoding='utf-8')
        r = subprocess.run([node, str(guion), str(FRONTAL)], capture_output=True, text=True, timeout=60, check=False)
    if r.returncode != 0:
        raise AssertionError(r.stderr[-2000:])
    return json.loads(r.stdout.strip().splitlines()[-1])


class TestFichaParadaBus391(unittest.TestCase):
    _salida = None

    @property
    def s(self):
        if TestFichaParadaBus391._salida is None:
            TestFichaParadaBus391._salida = _ejecutar(HARNES)
        return TestFichaParadaBus391._salida

    def visible(self, p, msg):
        # Dentro de lo que se ve, con 8 px de margen: bajo la cabecera (56) y sobre la ficha (352)
        self.assertTrue(8 <= p['x'] <= 360 - 8 and 56 + 8 <= p['y'] <= 352 - 8, f'{msg}: {p}')

    def test_tocar_una_linea_deja_la_ficha_abierta_y_la_fila_pulsada(self):
        v = self.s['elegir']
        self.assertEqual(v['seguido'], {'viaje': 'T1', 'parada': 'dbus:135', 'origen': 'parada'}, v)
        self.assertEqual(v['pulsadas'], ['true', 'false', 'false'])
        self.assertTrue(v['ficha'] and v['tope'], 'la ficha sigue abierta, con el tope del 45 %')
        self.assertTrue(v['pildora'], 'sin la píldora de Cerca')
        self.assertIn('-capa', v['registro'], 'el mapa aparta las otras capas')
        self.assertIn('repintar', v['registro'], 'y repinta: solo ese bus y su recorrido')
        self.assertNotIn('hoja false', v['registro'], 'no recoge ninguna hoja')

    def test_en_directo_a_3_paradas_con_el_bus_y_la_parada_a_la_vista(self):
        v = self.s['vivo']
        self.assertEqual(v['estado'], 'A 3 paradas · en directo')
        self.assertEqual(v['ajustes'], 1, 'se encuadra al llegar el recorrido')
        self.visible(v['bus'], 'el bus, dentro de lo visible')
        self.visible(v['parada'], 'la parada, dentro de lo visible')
        self.assertEqual(self.s['quieto']['ajustes'], 1, 'con todo a la vista, no se vuelve a encuadrar')

    def test_si_el_bus_sale_de_la_vista_se_reencuadra_salvo_que_la_persona_toque_el_mapa(self):
        v = self.s['reencuadre']
        self.assertEqual(v['ajustes'], 2)
        self.visible(v['bus'], 'tras el dato nuevo, el bus otra vez a la vista')
        self.visible(v['parada'], 'y la parada')
        self.assertEqual(self.s['tocado']['ajustes'], 2, 'con el mapa movido por la persona, no se reencuadra')

    def test_textos_de_la_linea_de_estado(self):
        x = self.s['textos']
        self.assertEqual(x['una'], 'A 1 parada · en directo')
        self.assertEqual(x['llegando'], 'Llegando')
        self.assertEqual(x['encadenado'], 'Antes termina su viaje anterior')
        self.assertEqual(x['horario'], 'Sin posición en directo · según horario 14:30')
        self.assertEqual(x['cargando'], '', 'mientras no hay respuesta, no se afirma nada')

    def test_sin_recorrido_del_servidor_se_dice_y_no_se_dibuja_nada(self):
        v = self.s['ninguno']
        self.assertEqual(v['estado'], 'Ahora no hay ningún bus de la 28 en camino hacia esta parada.')
        self.assertTrue(v['pasado'] and v['posicion'] is False, 'ni recorrido ni vehículo')
        self.assertIn('repintar', v['registro'])

    def test_otra_fila_sustituye_sin_crecer_el_historial(self):
        v = self.s['otra']
        self.assertEqual((v['viaje'], v['pulsadas'], v['historial']), ('T2', ['false', 'true', 'false'], 1), v)
        self.assertEqual(self.s['otraHorario'], 'Sin posición en directo · según horario 14:32', 'sin posición: según horario, sin bus')
        self.assertEqual(self.s['veinte'], 1, 'veinte cambios de fila: una sola entrada de historial')

    def test_tocar_la_elegida_la_suelta(self):
        v = self.s['soltar']
        self.assertIsNone(v['seguido'])
        self.assertEqual((v['pulsadas'], v['estado'], v['tope']), (['false', 'false', 'false'], '', False), v)
        self.assertIn('+capa', v['registro'], 'vuelven las capas')
        self.assertEqual(v['historial'], 1, 'soltar no añade historial')

    def test_una_linea_sin_viaje_dice_que_no_hay_bus_sin_dibujar(self):
        v = self.s['sinViaje']
        self.assertIsNone(v['seguido'])
        self.assertEqual(v['estado'], 'Ahora no hay ningún bus de la 33 en camino hacia esta parada.')
        self.assertEqual(v['pulsadas'], ['false', 'false', 'true'])
        self.assertEqual((v['ajustes'], v['registro'], v['historial']), (0, [], 1), 'ni encuadre ni repintado ni historial')

    def test_atras_primero_suelta_la_fila_y_despues_cierra_la_ficha_y_devuelve_el_mapa(self):
        a = self.s['atras1']
        self.assertEqual((a['seguido'], a['ficha'], a['salio']), (None, True, 0), a)
        self.assertEqual(a['pulsadas'], ['false', 'false', 'false'])
        self.assertEqual(a['historial'], 1, 'la capa vuelve para el segundo Atrás, sin crecer')
        self.assertNotIn('cerrar ficha', a['registro'])
        b = self.s['atras2']
        self.assertEqual((b['ficha'], b['salio']), (False, 0), b)
        self.assertIn('cerrar ficha', b['registro'])
        self.assertIn('setView', b['registro'], 'el mapa vuelve a donde estaba antes de elegir la primera fila')
        self.assertAlmostEqual(b['centro']['lat'], 43.3183, places=6)
        self.assertAlmostEqual(b['centro']['lng'], -1.9812, places=6)

    def test_cerrar_la_ficha_o_abrir_otra_suelta_la_fila(self):
        v = self.s['otraParada']
        self.assertIsNone(v['seguido'])
        self.assertEqual((v['marca'], v['pulsadas']), ('libre', ['false', 'false', 'false']), v)

    def test_rect_visible_unico_bajo_la_cabecera_y_sobre_la_ficha(self):
        m = self.s['puro']['rect']
        self.assertEqual((m['arriba'], m['abajo'], m['izq'], m['der']), (56, 640 - 352, 0, 0), m)
        js = (FRONTAL / 'centrar.js').read_text(encoding='utf-8')
        self.assertEqual(len(re.findall(r'(?<!function )margenesTapados\(caja', js)), 1, 'un solo sitio mide lo visible (rectVisible)')

    def test_en_el_ordenador_la_ventana_de_la_parada_no_tapa_el_bus_que_llega_desde_arriba(self):
        v = self.s['ventana']
        self.assertEqual(v['tapados'], 0, f'ni el bus ni el recorrido bajo la ventana: {v}')
        self.assertFalse(v['rect']['left'] <= v['parada']['x'] <= v['rect']['right'] and v['rect']['top'] <= v['parada']['y'] <= v['rect']['bottom'], 'ni la parada')
        self.assertTrue(v['rect']['top'] >= 56 and v['rect']['bottom'] <= v['alto'], f'la ventana, entera bajo la cabecera: {v["rect"]}')
        self.assertTrue(v['sinPico'] and v['autoPan'] is False and v['actualizada'] >= 1, v)
        self.assertGreaterEqual(v['ajuste']['paddingTopLeft'][0] + v['ajuste']['paddingBottomRight'][0], 280, 'el lado de la ventana cuenta como tapado')
        self.assertEqual(self.s['ventanaSuelta'], {'offset': [0, 7], 'autoPan': True, 'sinPico': False}, 'al soltar la fila, la ventana vuelve encima de la parada')

    def test_sin_ubicacion_la_pildora_tampoco_tapa_el_bus_ni_la_parada(self):
        v = self.s['pildora']
        self.assertGreaterEqual(v['ajuste']['paddingTopLeft'][1], 116, f'el margen de arriba llega bajo la píldora: {v["ajuste"]}')
        for k in ('bus', 'parada'):
            self.assertTrue(116 + 8 <= v[k]['y'] <= 352 - 8, f'{k}: {v[k]}')

    def test_en_el_movil_la_parada_queda_sobre_la_hoja_ya_crecida_con_la_linea_de_estado(self):
        v = self.s['creceMovil']
        self.assertEqual(v['hoja'], 352 - 44, 'la hoja crece con la línea de estado')
        # El encuadre deja 32 px de aire sobre lo que tapa; medido con la hoja de antes de crecer, quedaban 8 (y en el navegador, −2)
        self.assertLessEqual(v['parada']['y'], v['hoja'] - 24, f'la parada, con aire por encima de la hoja crecida: {v}')
        self.assertLessEqual(v['bus']['y'], v['hoja'] - 24, f'y el bus: {v}')

    def test_en_el_ordenador_otra_fila_no_mete_la_ventana_bajo_la_cabecera(self):
        filas = self.s['creceVentana']
        self.assertTrue(all(f['texto'] and f['apartada'] for f in filas), filas)
        for f in filas:
            self.assertGreaterEqual(f['arriba'], 56, f'el borde de arriba de la ventana (con su ✕), bajo la cabecera: {filas}')
        v = self.s['creceNinguno']
        self.assertEqual((v['offset'], v['autoPan'], v['apartada']), ([0, 7], True, False), f'sin bus en camino, la ventana vuelve a su sitio: {v}')
        self.assertIn('Ahora no hay ningún bus', v['texto'])

    def test_en_una_estacion_de_tren_dice_tren_y_nunca_bus(self):
        x = self.s['textosTren']
        self.assertEqual(x['tren'], {'clave': 'Ahora no hay ningún tren de la {l} en camino hacia esta estación.', 'l': 'E4'})
        self.assertEqual(x['sinViajeTren']['clave'], 'Ahora no hay ningún tren de la {l} en camino hacia esta estación.')
        self.assertEqual(x['bus']['clave'], 'Ahora no hay ningún bus de la {l} en camino hacia esta parada.')
        i18n = texto_i18n()
        for clave, eu, en in (('Ahora no hay ningún tren de la {l} en camino hacia esta estación.', 'trenik', 'train'), ('Sin posición en directo', 'kokapenik', 'position')):
            self.assertEqual(i18n.count(f"'{clave}':"), 2, f'«{clave}» en euskera y en inglés')
            self.assertIn(eu, i18n.split(f"'{clave}': '")[1].split("'")[0])
            self.assertIn(en, i18n.split(f"'{clave}': '")[2].split("'")[0])

    def test_minutos_en_directo_sin_posicion_no_dicen_que_no_viene_ninguno(self):
        x = self.s['textosTren']
        self.assertEqual(x['directo'], {'clave': 'Sin posición en directo'})
        self.assertEqual(x['dataDirecto'], [True, True], 'la fila lleva si sus minutos son en directo')
        self.assertEqual(self.s['vivaSin'], 'Sin posición en directo', 'de punta a punta, en la ficha')

    def test_en_el_movil_el_encuadre_no_baja_de_zoom_15_y_manda_la_parada(self):
        v = self.s['zoomMin']
        self.assertGreaterEqual(v['zoom'], 15, v)
        self.assertTrue(v['recortado'], v)
        self.visible(v['parada'], 'la parada, a la vista')
        self.visible(v['tramo'], 'y el tramo de recorrido más cercano a ella')
        self.assertEqual(self.s['zoomMinQuieto'], 0, 'con la parada a la vista, el bus lejano no obliga a reencuadrar en cada dato')
        c = self.s['zoomCerca']
        self.assertFalse(c['recortado'], c)
        self.visible(c['bus'], 'si cabe a zoom 15 o más, el bus también')

    def test_la_fila_elegida_queda_entera_sobre_la_linea_de_estado(self):
        v = self.s['filaEntera']
        self.assertTrue(v['texto'], v)
        self.assertGreater(v['scroll'], 0, v)
        self.assertLessEqual(v['fila']['bottom'], v['pie'], f'la fila elegida, entera encima de la línea de estado: {v}')
        self.assertGreaterEqual(v['fila']['top'], 352, 'y sin salirse por arriba')

    def test_la_fila_elegida_no_queda_bajo_la_cabecera_fija(self):
        # Revisor de #426: filaEntera la ponía contra el borde de arriba de la lista, debajo del nombre y la ★ fijos
        v = self.s['bajoCabecera']
        self.assertTrue(v['texto'], v)
        self.assertGreaterEqual(v['fila']['top'], v['cabeza'], f'la fila elegida, entera bajo la cabecera fija: {v}')

    def test_los_datos_nuevos_no_mueven_la_lista_que_la_persona_ha_desplazado(self):
        v = self.s['listaQuieta']
        self.assertGreater(v['puesta'], 0, f'al elegirla, la fila se pone entera: {v}')
        self.assertEqual(v['conDato'], 300, f'un dato nuevo no devuelve la lista a la fila elegida: {v}')
        self.assertEqual(v['conEstado'], 300, f'ni un cambio de la línea de estado, si la persona ha movido la lista: {v}')
        self.assertTrue(v['texto'], v)

    def test_no_sale_nunca_acerca_el_mapa_para_ver_las_paradas(self):
        # El director lo quitó del todo (#391); antes solo se escondía con una fila elegida (probador, #398). La página real, en el humo
        for nombre in ('index.html', 'paradas.js', 'estilo.css') + CATALOGO_I18N:
            texto = (FRONTAL / nombre).read_text(encoding='utf-8')
            self.assertNotIn('aviso-zoom', texto, nombre)
            self.assertNotIn('Acerca el mapa para ver las paradas', texto, nombre)

    def test_la_ficha_de_dbus_pide_el_recorrido_con_su_viaje_id(self):
        js = (FRONTAL / 'paradas.js').read_text(encoding='utf-8')
        self.assertIn('viaje: x.viaje_id', js, 'Dbus: viaje = pasos[0].viaje_id de /api/parada')
        self.assertIn("parada: 'dbus:' + p.id", js, "Dbus: parada = 'dbus:' + id")
        self.assertEqual(js.count('${ESTADO_FICHA}'), 2, 'la línea de estado, en la ficha de Dbus y en la de los demás operadores')

    def test_textos_nuevos_en_euskera_e_ingles(self):
        i18n = texto_i18n()
        for clave in ('A {n} paradas · en directo', 'A 1 parada · en directo', 'Llegando', 'Antes termina su viaje anterior',
                      'Ahora no hay ningún bus de la {l} en camino hacia esta parada.'):
            self.assertEqual(i18n.count(f"'{clave}':"), 2, f'«{clave}» en euskera y en inglés')


if __name__ == '__main__':
    unittest.main()
