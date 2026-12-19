/* Chincheta (#349; como en Uber desde #386): elegir un punto moviendo el mapa por debajo de una chincheta fija en el centro de la parte
   visible (`centroVisible`, sin la cabecera, la hoja ni la barra). Aparece al instante y vale desde el principio, pero nada se elige sin
   pulsar el botón de confirmar, que enseña antes el nombre del sitio. Mientras dura, la app no mueve el mapa por su cuenta (ni el GPS ni los
   encuadres): solo la persona (dedo, rueda, teclas) y ⌖. Un toque en el mapa o en una parada lleva ese punto a la chincheta.
   `Chincheta.elegir({ inicial, para, alConfirmar({ lat, lon, nombre, parada, origen }), alCancelar, alUsarUbicacion })` abre el modo y devuelve
   `{ cancelar() }`, que lo cierra desde fuera sin avisar (igual que `Chincheta.cerrar()`). Con `inicial` ({lat, lon}) se centra ahí.
   «Cancelar», Escape, Atrás y cambiar de pestaña llaman a `alCancelar`. Lo puro va arriba. */
import { enGipuzkoa, ubicacionUtil, NOMBRE_MAX } from './origen.js';
import { paradaDelToque } from './paradas.js';
import { distHaversine, EXTREMO } from './util.js';
import { crearCapaAtras } from './capa.js';
import { TAPAN_MAPA, margenesTapados, centroVisible, centrarEnVisible, menosMovimiento } from './centrar.js';

export const JUNTO_A_M = 300;           // un punto se llama como la parada más cercana si está a menos de esto
export const ZOOM_MIN = 15, ZOOM_ABRIR = 16;    // por debajo de ZOOM_MIN se abre a ZOOM_ABRIR (de calle), sin animar
export const ESPERA_PRECISA_MS = 30000; // tras ⌖, plazo para que llegue una posición precisa y cierre el modo (y en el que ⌖ puede mover el mapa)
export const GESTO_MS = 1000;           // tras soltar el dedo, la rueda o una tecla, lo que mueve el mapa aún es de la persona (inercia, rueda)
export const MOVIDO_TOQUE_PX = 8;       // entre apoyar y levantar: más que esto es un arrastre (con ratón también llega un click)
// Lo que mueve el mapa por código. Leaflet los encadena (fitBounds → setView): basta con que el de fuera pase el filtro
const MUEVEN = ['setView', 'panBy', 'panTo', 'flyTo', 'fitBounds', 'flyToBounds', 'setZoom'];
// Los que siempre pasan: el límite de Gipuzkoa (`maxBounds`, al acabar un arrastre) y el ajuste de tamaño
const SIEMPRE = ['panInsideBounds', 'invalidateSize'];

// Cinco decimales (~1 m): lo que se nombra es exactamente lo que se entrega
export const aCincoDecimales = (lat, lon) => ({ lat: +lat.toFixed(5), lon: +lon.toFixed(5) });
// El punto con su nombre: la parada tocada si la hay; si no, la más cercana; ninguna ('mapa') si está a JUNTO_A_M o más. Fuera de Gipuzkoa
// no vale. Se calcula en cada fotograma: las paradas a más de ~330 m en latitud (0,003°) o ~400 m en longitud (0,005°) ni se miden
export function puntoDelMapa(lat, lon, paradas = [], tocada = null, distancia = distHaversine) {
  const p = { ...aCincoDecimales(lat, lon), dentro: enGipuzkoa(lat, lon) };
  let mejor = tocada, dm = tocada ? distancia([lat, lon], [tocada.lat, tocada.lon]) : Infinity;
  if (!(dm < JUNTO_A_M)) {
    for (const x of paradas) {
      if (Math.abs(x.lat - lat) > 0.003 || Math.abs(x.lon - lon) > 0.005) continue;
      const d = distancia([lat, lon], [x.lat, x.lon]);
      if (d < dm) { dm = d; mejor = x; }
    }
  }
  const nombre = mejor && dm < JUNTO_A_M && typeof mejor.nombre === 'string' && mejor.nombre.trim() ? mejor.nombre.slice(0, NOMBRE_MAX) : null;
  return { ...p, parada: nombre, origen: nombre ? 'parada' : 'mapa' };
}
// Lo que dice la barra (y oye el lector)
export const textoChincheta = (p) => (!p ? '' : !p.dentro ? t('Fuera de Gipuzkoa')
  : p.parada ? t('Junto a {parada}', { parada: p.parada }) : t('Punto del mapa'));

// Origen y destino se distinguen por forma, no solo por color (#410): salida verde con un círculo, como el ● de «Desde dónde» y la marca
// de salida del viaje; destino rojo con un cuadrado, como el ■ de «A dónde». La barra dice qué se elige y el botón, «Salgo de aquí» o «Voy aquí»
export const PARA = {
  origen: { campo: 'Desde dónde', boton: 'Salgo de aquí', color: EXTREMO.origen.color, marca: '<circle cx="16" cy="16" r="5.5" style="fill:#fff;stroke:none"/>' },
  destino: { campo: 'A dónde', boton: 'Voy aquí', color: EXTREMO.destino.color, marca: '<rect x="10.5" y="10.5" width="11" height="11" style="fill:#fff;stroke:none"/>' },
};
const paraDe = (para) => PARA[para] || PARA.origen;
// La chincheta: un elemento de la página encima del mapa (no un marcador: no se mueve con él). La punta marca el punto; la sombra se queda
// en el suelo y la cabeza se levanta un poco mientras el mapa se mueve
const svgCabeza = ({ color, marca }) => '<svg viewBox="0 0 32 44" width="32" height="44" aria-hidden="true" focusable="false" style="display:block;overflow:visible;'
  + `fill:${color};stroke:#fff;stroke-width:2;filter:drop-shadow(0 2px 2px rgba(0,0,0,.35))">`
  + `<path d="M16 43C16 43 3 26 3 16a13 13 0 0 1 26 0c0 10-13 27-13 27z"/>${marca}</svg>`;
function crearPin(doc, para) {
  const pin = doc.createElement('div');
  pin.className = `chincheta-centro chincheta-${PARA[para] ? para : 'origen'}`;
  pin.setAttribute('aria-hidden', 'true');
  Object.assign(pin.style, { position: 'absolute', left: '0px', top: '0px', width: '0px', height: '0px', zIndex: '650', pointerEvents: 'none' });
  const sombra = doc.createElement('div');
  Object.assign(sombra.style, { position: 'absolute', left: '-5px', top: '-2px', width: '10px', height: '4px', borderRadius: '50%', background: 'rgba(0,0,0,.35)' });
  const cabeza = doc.createElement('div');
  cabeza.className = 'chincheta-cabeza';
  Object.assign(cabeza.style, { position: 'absolute', left: '-16px', top: '-43px', width: '32px', height: '44px' });
  cabeza.innerHTML = svgCabeza(paraDe(para));
  pin.append(sombra, cabeza);
  return pin;
}

// Un solo modo a la vez: el estado vive aquí dentro (la app lo junta todo en un ámbito en las pruebas: nombres de arriba únicos)
export const Chincheta = (() => {
  let dep = null, s = null;
  // Atrás es «Cancelar» (capa.js, #366: nunca se vuelve atrás desde el código). Tras cerrar con un botón, el primer Atrás gasta la entrada
  // libre sin hacer nada visible (aceptado por el director en #355)
  const capa = crearCapaAtras('chincheta', () => cancelar());
  const $ = (id) => dep.doc.getElementById(id);
  const fotograma = (f) => (globalThis.requestAnimationFrame ? globalThis.requestAnimationFrame(f) : setTimeout(f, 16));
  const sinFotograma = (n) => (globalThis.cancelAnimationFrame ? globalThis.cancelAnimationFrame(n) : clearTimeout(n));

  // La app da el mapa, el estado (paradas en `estado.todas`) y las marcas que compiten por el toque (las de paradas.js)
  function iniciar({ estado, L, mapa, candidatos = () => [], doc = globalThis.document, reloj = () => Date.now() }) {
    dep = { estado, L, mapa, candidatos, doc, reloj };
    $('chincheta-cancelar').onclick = () => cancelar();
    $('chincheta-confirmar').onclick = () => confirmar();
    globalThis.addEventListener?.('garaiz:idioma', () => { if (s) { rotular(); s.texto = null; medir(); } });
  }
  // Qué se elige, en la barra y en el botón (en la lengua de ahora)
  function rotular() {
    const p = paraDe(s.para);
    $('chincheta-para').textContent = t(p.campo);
    $('chincheta-confirmar').textContent = t(p.boton);
  }

  // Dónde va la punta, relativo a la esquina del mapa: el centro de lo que se ve (la barra de la chincheta también tapa)
  function centroPin() {
    const { mapa, doc } = dep, caja = mapa.getContainer().getBoundingClientRect();
    const obstaculos = [...TAPAN_MAPA, '#chincheta-barra'].map((q) => doc.querySelector?.(q)?.getBoundingClientRect?.()).filter(Boolean);
    const vista = globalThis.innerWidth ? { top: 0, left: 0, right: globalThis.innerWidth, bottom: globalThis.innerHeight } : caja;
    return { c: centroVisible(caja, margenesTapados(caja, obstaculos, vista)), obstaculos, vista };
  }
  function colocarPin() {
    s.centro = centroPin().c;
    s.pin.style.left = `${s.centro.x}px`;
    s.pin.style.top = `${s.centro.y}px`;
  }

  // El punto bajo la punta, su nombre y el botón. La barra solo se toca si algo cambió (se llama en cada fotograma)
  function medir() {
    const ll = dep.mapa.containerPointToLatLng(s.centro);
    s.punto = puntoDelMapa(ll.lat, ll.lng, dep.estado.todas || []);
    const texto = textoChincheta(s.punto), vale = s.punto.dentro;
    if (texto !== s.texto) { $('chincheta-texto').textContent = texto; s.texto = texto; }
    if (vale !== s.vale) {
      const b = $('chincheta-confirmar');
      b.ariaDisabled = vale ? 'false' : 'true';
      b.classList.toggle('desactivado', !vale);
      s.vale = vale;
    }
  }
  function alMover() {
    if (!s || s.cuadro != null) return;
    s.cuadro = fotograma(() => { if (!s) return; s.cuadro = null; medir(); });
  }
  // La región viva habla al pararse el mapa, y solo si el nombre cambió (el de abrir lo lee el lector al enfocar la barra)
  function alParar() {
    if (!s) return;
    if (s.cuadro != null) { sinFotograma(s.cuadro); s.cuadro = null; }
    medir();
    s.cabeza.style.transform = '';
    if (s.texto !== s.anunciado) { s.anunciado = s.texto; const o = $('chincheta-oido'); if (o) o.textContent = s.texto; }
  }

  // ¿Puede moverse el mapa ahora? Lo que hace la propia chincheta, lo que pasa con la persona tocándolo (o justo después) y ⌖
  function puedeMover() {
    if (!s) return true;
    const ahora = dep.reloj();
    return s.propio > 0 || s.dedo || ahora < s.gestoHasta || ahora < s.ubicacionHasta;
  }
  // Mientras dura el modo, los métodos del mapa que lo mueven pasan por puedeMover (en la instancia; al cerrar vuelven los de siempre)
  function vigilarMapa() {
    const { mapa } = dep, antes = [];
    const envolver = (n, siempre) => {
      const orig = mapa[n];
      if (typeof orig !== 'function') return;
      antes.push([n, Object.getOwnPropertyDescriptor(mapa, n)]);
      mapa[n] = function (...a) {
        if (!siempre && !puedeMover()) return this;
        if (s) s.propio++;
        try { return orig.apply(this, a); } finally { if (s) s.propio--; }
      };
    };
    MUEVEN.forEach((n) => envolver(n, false));
    SIEMPRE.forEach((n) => envolver(n, true));
    return () => antes.forEach(([n, d]) => { if (d) Object.defineProperty(mapa, n, d); else delete mapa[n]; });
  }
  const propio = (f) => { s.propio++; try { f(); } finally { s.propio--; } };

  // Los gestos se leen en captura sobre el contenedor del mapa: antes que Leaflet y que las marcas
  function apoyar(e) {
    s.dedo = true;
    if (e.target?.closest?.('.leaflet-pane')) s.ubicacionHasta = 0;       // la persona coge el mapa: ⌖ deja de poder moverlo
    s.abajo = e.isPrimary === false ? null : { x: e.clientX, y: e.clientY, enMovimiento: s.moviendo };
  }
  function soltar() { if (s?.dedo) { s.dedo = false; s.gestoHasta = dep.reloj() + GESTO_MS; } }
  /* Un click dentro de los panes no llega a nadie más (ni fichas, ni pilas, ni buses, ni las marcas de Cerca): lleva ese punto (o la parada
     tocada) a la punta. Los controles y los créditos siguen como siempre. Un arrastre con ratón también acaba en click: ese no cuenta */
  function clic(e) {
    if (!e.target?.closest?.('.leaflet-pane')) return;
    e.stopPropagation(); e.preventDefault();
    const { mapa, candidatos } = dep, abajo = s.abajo;
    s.abajo = null;
    if (!abajo || abajo.enMovimiento || mapa.dragging?.moved?.() || Math.hypot(e.clientX - abajo.x, e.clientY - abajo.y) > MOVIDO_TOQUE_PX) return;
    const p = mapa.mouseEventToContainerPoint(e), parada = paradaDelToque(p, candidatos())?.parada;
    const destino = parada ? mapa.latLngToContainerPoint([parada.lat, parada.lon]) : p;
    propio(() => mapa.panBy([destino.x - s.centro.x, destino.y - s.centro.y], { animate: !menosMovimiento() }));
  }

  // ⌖ durante el modo: puede mover el mapa hasta que la persona lo coja. Con una posición precisa (ya o en ESPERA_PRECISA_MS) se cierra y se
  // usa la ubicación; con una aproximada, el modo sigue. Eligiendo el destino (#410), ⌖ solo lleva el mapa a ti: tu posición no es adonde
  // vas. Se lee en captura en el documento: antes del propio botón, que ya centra
  function alUbicacion(e) {
    if (!s || !e.target?.closest?.('#btn-ubicacion')) return;
    const { estado, reloj } = dep, hasta = reloj() + ESPERA_PRECISA_MS, sesion = s;
    s.ubicacionHasta = hasta;
    if (s.para === 'destino') return;
    clearInterval(s.espera);
    const mirar = () => {
      if (s !== sesion) return;
      if (ubicacionUtil(estado.yo)) { const f = s.alUsarUbicacion || s.alCancelar; cerrar(); f?.(); return; }   // en `estado.yo` solo entra una precisa
      if (reloj() > hasta) clearInterval(s.espera);
    };
    setTimeout(mirar, 0);                   // ⌖ con una precisa ya presente: tocarUbicacion la usa al momento
    s.espera = setInterval(mirar, 250);
  }

  function confirmar() {
    if (!s) return;
    alParar();                              // lo último que se ve bajo la punta, aunque el fotograma no haya llegado
    if (!s.punto?.dentro) return;
    const f = s.alConfirmar, p = { lat: s.punto.lat, lon: s.punto.lon, nombre: textoChincheta(s.punto), parada: s.punto.parada, origen: s.punto.origen };
    cerrar();
    f?.(p);
  }
  function cancelar() { if (!s) return; const f = s.alCancelar; cerrar(); f?.(); }

  function elegir({ inicial = null, para = 'origen', alConfirmar, alCancelar, alUsarUbicacion } = {}) {
    if (!dep) return null;
    cerrar();
    const { mapa, doc } = dep, cont = mapa.getContainer();
    s = { para, alConfirmar, alCancelar, alUsarUbicacion, punto: null, texto: null, vale: null, anunciado: null, cuadro: null, abajo: null,
      dedo: false, moviendo: false, gestoHasta: 0, ubicacionHasta: 0, propio: 0, abridor: doc.activeElement, quitar: [] };
    const sesion = s;
    const escuchar = (el, ev, fn, opc) => { if (!el?.addEventListener) return; el.addEventListener(ev, fn, opc); s.quitar.push(() => el.removeEventListener(ev, fn, opc)); };
    const gesto = () => { if (s) s.gestoHasta = dep.reloj() + GESTO_MS; };
    escuchar(cont, 'pointerdown', apoyar, true);
    escuchar(cont, 'click', clic, true);
    escuchar(cont, 'dblclick', (e) => { if (e.target?.closest?.('.leaflet-pane')) e.stopPropagation(); }, true);   // doble toque: dos toques, sin zoom
    escuchar(cont, 'wheel', gesto, true);
    escuchar(cont, 'keydown', gesto, true);                                // flechas y +/- de Leaflet con el mapa enfocado
    escuchar(doc, 'pointerup', soltar, true);
    escuchar(doc, 'pointercancel', soltar, true);
    escuchar(doc, 'click', alUbicacion, true);
    escuchar(doc, 'keydown', (e) => { if (e.key === 'Escape' && doc.activeElement?.closest?.('#chincheta-barra, .leaflet-container')) cancelar(); });
    escuchar(globalThis, 'resize', () => { if (s) { colocarPin(); alParar(); } });
    const empieza = () => { if (!s) return; s.moviendo = true; s.cabeza.style.transform = menosMovimiento() ? '' : 'translateY(-8px)'; };
    const acaba = () => { if (s) s.moviendo = false; alParar(); };
    mapa.on('movestart', empieza); mapa.on('move', alMover); mapa.on('moveend', acaba);
    s.quitar.push(() => { mapa.off('movestart', empieza); mapa.off('move', alMover); mapa.off('moveend', acaba); });
    // Cambiar de pestaña cierra el modo como «Cancelar»
    const vista = doc.body.dataset.vista;
    if (typeof globalThis.MutationObserver === 'function') {
      const mo = new globalThis.MutationObserver(() => { if (doc.body.dataset.vista !== vista) cancelar(); });
      mo.observe(doc.body, { attributes: true, attributeFilter: ['data-vista'] });
      s.quitar.push(() => mo.disconnect());
    }
    capa.abrir();
    // Primero la barra (aparta la hoja en el móvil); luego, con lo que se ve ya medido, la chincheta y el mapa
    doc.body.classList.add('con-chincheta');
    const barra = $('chincheta-barra');
    rotular();
    barra.hidden = false;
    s.pin = crearPin(doc, para);
    s.cabeza = s.pin.lastChild;
    cont.appendChild(s.pin);
    colocarPin();
    medir();                                     // con el nombre puesto, la barra ya tiene su alto: el centro de lo visible, otra vez
    colocarPin();
    const zoom = mapa.getZoom(), zoomNuevo = zoom < ZOOM_MIN ? ZOOM_ABRIR : zoom;
    const dondeIr = inicial && Number.isFinite(inicial.lat) && Number.isFinite(inicial.lon) ? [inicial.lat, inicial.lon]
      : zoomNuevo !== zoom ? (({ lat, lng }) => [lat, lng])(mapa.containerPointToLatLng(s.centro)) : null;
    if (dondeIr) { const { obstaculos, vista: v } = centroPin(); propio(() => centrarEnVisible(mapa, dondeIr, { zoom: zoomNuevo, obstaculos, vista: v, animar: false })); }
    s.quitar.push(vigilarMapa());
    medir();
    s.anunciado = s.texto;
    barra.focus?.();
    return { cancelar: () => { if (s === sesion) cerrar(); } };
  }

  function cerrar() {
    if (!s) return;
    const v = s;
    s = null;
    v.quitar.forEach((f) => f());
    clearInterval(v.espera);
    if (v.cuadro != null) sinFotograma(v.cuadro);
    v.pin?.remove();
    capa.cerrar();                               // sin Atrás: la entrada queda libre (con Atrás, capa.js ya la dio por cerrada)
    const { doc } = dep;
    doc.body.classList.remove('con-chincheta');
    $('chincheta-barra').hidden = true;
    const o = $('chincheta-oido'); if (o) o.textContent = '';
    const foco = doc.activeElement;
    if (!foco || foco === doc.body || foco.closest?.('#chincheta-barra, .leaflet-container')) v.abridor?.focus?.();
  }

  return { iniciar, elegir, cerrar, abierta: () => !!s, punto: () => (s?.punto ? { ...s.punto } : null) };
})();
