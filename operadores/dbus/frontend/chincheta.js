/* Chincheta (#349): elegir un punto del mapa tocándolo. El centro del mapa no se usa NUNCA (lo mueven la persona, la app, ⌖ y los encuadres:
   un dato que escriben a la vez la app y la persona no sirve como elección). Solo cuenta un toque de la persona en el mapa, el arrastre de la
   propia chincheta o las flechas con ella enfocada. Arrastrar, acercar, la rueda o la inercia no eligen nada.
   `Chincheta.elegir({ inicial, alConfirmar({ lat, lon, nombre, parada, origen }), alCancelar, alUsarUbicacion })` abre el modo y devuelve
   `{ cancelar() }`, que lo cierra desde fuera sin avisar (igual que `Chincheta.cerrar()`). `inicial` ({lat, lon}) enseña la chincheta, pero
   «Estoy aquí» no vale hasta que la persona la ponga o la mueva. «Cancelar», Escape, Atrás y cambiar de pestaña llaman a `alCancelar`.
   Mientras dura, los marcadores no abren fichas: tocar una parada pone la chincheta allí y lleva su nombre. Lo puro va arriba. */
import { enGipuzkoa, ubicacionUtil, NOMBRE_MAX } from './origen.js';
import { paradaDelToque } from './paradas.js';
import { distHaversine } from './util.js';

export const JUNTO_A_M = 300;           // un punto se llama como la parada más cercana si está a menos de esto
export const MOVIDO_PX = 8;             // entre apoyar y levantar el dedo: más que esto es un arrastre, no un toque
export const PASO_TECLA_PX = 10, PASO_TECLA_LARGO_PX = 50;      // flechas (con Mayúsculas, el largo)
export const ESPERA_PRECISA_MS = 30000; // tras ⌖, plazo para que llegue una posición precisa y cierre el modo
const FLECHAS = { ArrowUp: [0, -1], ArrowDown: [0, 1], ArrowLeft: [-1, 0], ArrowRight: [1, 0] };

// Cinco decimales (~1 m): lo que se dibuja es exactamente lo que se entrega
export const aCincoDecimales = (lat, lon) => ({ lat: +lat.toFixed(5), lon: +lon.toFixed(5) });
// El punto con su nombre: la parada tocada si la hay; si no, la más cercana; ninguna ('mapa') si está a JUNTO_A_M o más (una pila de lejos
// se toca a 22 px de su centro: a zoom 12 son casi 1 km). Fuera de Gipuzkoa no vale
export function puntoDelMapa(lat, lon, paradas = [], tocada = null, distancia = distHaversine) {
  const p = { ...aCincoDecimales(lat, lon), dentro: enGipuzkoa(lat, lon) };
  let mejor = tocada, dm = tocada ? distancia([lat, lon], [tocada.lat, tocada.lon]) : Infinity;
  if (!(dm < JUNTO_A_M)) for (const x of paradas) { const d = distancia([lat, lon], [x.lat, x.lon]); if (d < dm) { dm = d; mejor = x; } }
  const nombre = mejor && dm < JUNTO_A_M && typeof mejor.nombre === 'string' && mejor.nombre.trim() ? mejor.nombre.slice(0, NOMBRE_MAX) : null;
  return { ...p, parada: nombre, origen: nombre ? 'parada' : 'mapa' };
}
// Lo que dice la barra (y oye el lector)
export const textoChincheta = (p) => (!p ? t('Toca el mapa donde estás') : !p.dentro ? t('Fuera de Gipuzkoa')
  : p.parada ? t('Junto a {parada}', { parada: p.parada }) : t('Punto del mapa'));
// ¿Es un toque? Sin arrastre del mapa en curso al apoyar (inercia), sin moverse más de MOVIDO_PX y sin que Leaflet lo dé por arrastre
export const esToque = (abajo, arriba, mapaMovido) => !!abajo && !abajo.enMovimiento && !abajo.sobrePin && !mapaMovido
  && Math.hypot(arriba.x - abajo.x, arriba.y - abajo.y) <= MOVIDO_PX;

// Un solo modo a la vez: el estado vive aquí dentro (la app lo junta todo en un ámbito en las pruebas: nombres de arriba únicos)
export const Chincheta = (() => {
  let dep = null, s = null, sesiones = 0;
  const LIBRE = 'libre';
  const $ = (id) => dep.doc.getElementById(id);

  // La app da el mapa, el estado (paradas en `estado.todas`) y las marcas que compiten por el toque (las de paradas.js)
  function iniciar({ estado, L, mapa, candidatos = () => [], doc = globalThis.document, reloj = () => Date.now() }) {
    dep = { estado, L, mapa, candidatos, doc, reloj };
    /* Atrás (decisión del director tras #355). La chincheta nunca vuelve atrás en el historial: en Chromium un back() se aplica tarde, después
       de un pushState posterior, y sacaba de la app. Al abrir pone una entrada con su id (o reutiliza la que ya lleva la marca) y al cerrar
       por otra vía la deja «libre». Un popstate con la chincheta abierta y otra entrada debajo es «Cancelar»; un solo oyente, en captura,
       para que no siga hasta seguir.js. Sin chincheta abierta no hace nada. Precio aceptado: tras cerrar con un botón, el primer Atrás
       gasta la entrada libre sin hacer nada visible (una sola, no se acumulan) */
    globalThis.addEventListener?.('popstate', (e) => {
      if (!s?.historial || globalThis.history?.state?.chincheta === s.id) return;
      s.historial = false;
      e.stopImmediatePropagation?.();
      cancelar();
    }, true);
    $('chincheta-cancelar').onclick = () => cancelar();
    $('chincheta-confirmar').onclick = () => confirmar();
  }

  function pintarBarra() {
    const vale = !!s.punto?.dentro && s.puesta;
    $('chincheta-texto').textContent = textoChincheta(s.punto);
    const b = $('chincheta-confirmar');
    b.ariaDisabled = vale ? 'false' : 'true';
    b.classList.toggle('desactivado', !vale);
  }
  // La región viva siempre está en la página; el texto cambia después de abrir para que se anuncie
  function anunciar() { const o = $('chincheta-oido'); if (o) o.textContent = textoChincheta(s.punto); }

  function colocar(lat, lon, tocada = null, dePersona = true) {
    const { L, mapa, estado } = dep;
    if (dePersona) s.puesta = true;
    s.punto = puntoDelMapa(lat, lon, estado.todas || [], tocada);
    const ll = [s.punto.lat, s.punto.lon];
    if (s.pin) s.pin.setLatLng(ll);
    else {
      s.pin = L.marker(ll, { draggable: true, autoPan: false, keyboard: true, zIndexOffset: 8000, icon: L.divIcon({ className: 'chincheta-marca',
        html: '<svg viewBox="0 0 32 44" aria-hidden="true"><path d="M16 43C16 43 3 26 3 16a13 13 0 0 1 26 0c0 10-13 27-13 27z"/><circle cx="16" cy="16" r="5"/></svg>',
        iconSize: [44, 44], iconAnchor: [22, 43] }) }).addTo(mapa);
      s.pin.on('dragend', soltarPin);
      const el = s.pin.getElement?.();
      if (el) { el.setAttribute('aria-label', t('Chincheta: muévela con las flechas')); el.addEventListener('keydown', teclaPin); }
    }
    pintarBarra();
    anunciar();
  }

  // Se suelta donde está el dedo (más el desfase con el que se cogió), aunque la app haya movido el mapa a mitad del arrastre
  function soltarPin() {
    const { mapa } = dep, d = s.cogido, u = s.puntero;
    let ll = s.pin.getLatLng();
    if (d && u) {
      const p = mapa.mouseEventToContainerPoint({ clientX: u.x, clientY: u.y });
      ll = mapa.containerPointToLatLng({ x: p.x + d.dx, y: p.y + d.dy });
    }
    s.cogido = null;
    colocar(ll.lat, ll.lng);
  }
  function teclaPin(e) {
    if (!s?.pin) return;
    if (e.key === 'Escape') { e.preventDefault(); cancelar(); return; }
    const f = FLECHAS[e.key];
    if (!f) return;
    e.preventDefault(); e.stopPropagation();         // el mapa no se desplaza: se mueve la chincheta
    const { mapa } = dep, paso = e.shiftKey ? PASO_TECLA_LARGO_PX : PASO_TECLA_PX, c = mapa.latLngToContainerPoint(s.pin.getLatLng());
    const ll = mapa.containerPointToLatLng({ x: c.x + f[0] * paso, y: c.y + f[1] * paso });
    colocar(ll.lat, ll.lng);
  }

  /* Los gestos se leen en captura sobre el contenedor del mapa: antes que Leaflet y que las marcas. Un click dentro de los panes del mapa no
     llega a nadie más (ni fichas, ni pilas, ni buses, ni las marcas numeradas de Cerca); los controles y los créditos siguen como siempre */
  function apoyar(e) {
    if (e.isPrimary === false) { s.abajo = null; return; }           // dos dedos: pellizco, no es un toque
    const { mapa } = dep, sobrePin = !!e.target?.closest?.('.chincheta-marca');
    s.abajo = { x: e.clientX, y: e.clientY, enMovimiento: s.arrastrando, sobrePin };
    s.puntero = { x: e.clientX, y: e.clientY };
    if (sobrePin && s.pin) {
      const p = mapa.mouseEventToContainerPoint(e), c = mapa.latLngToContainerPoint(s.pin.getLatLng());
      s.cogido = { dx: c.x - p.x, dy: c.y - p.y };
    }
  }
  function moverPuntero(e) { if (s && e.isPrimary !== false) s.puntero = { x: e.clientX, y: e.clientY }; }
  function clic(e) {
    if (!e.target?.closest?.('.leaflet-pane')) return;
    e.stopPropagation(); e.preventDefault();
    const { mapa, candidatos } = dep, abajo = s.abajo;
    s.abajo = null;
    if (!esToque(abajo, { x: e.clientX, y: e.clientY }, !!mapa.dragging?.moved?.())) return;
    const p = mapa.mouseEventToContainerPoint(e), ll = mapa.containerPointToLatLng(p);
    colocar(ll.lat, ll.lng, paradaDelToque(p, candidatos())?.parada || null);
  }

  // ⌖ durante el modo: con una posición precisa (ya o en ESPERA_PRECISA_MS) se cierra y se usa la ubicación; con una aproximada, el modo sigue
  function alUbicacion() {
    if (!s) return;
    const { estado, reloj } = dep, hasta = reloj() + ESPERA_PRECISA_MS, sesion = s;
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
    if (!s?.punto?.dentro || !s.puesta) return;
    const f = s.alConfirmar, p = { lat: s.punto.lat, lon: s.punto.lon, nombre: textoChincheta(s.punto), parada: s.punto.parada, origen: s.punto.origen };
    cerrar();
    f?.(p);
  }
  function cancelar() { if (!s) return; const f = s.alCancelar; cerrar(); f?.(); }

  function elegir({ inicial = null, alConfirmar, alCancelar, alUsarUbicacion } = {}) {
    if (!dep) return null;
    cerrar();
    const { mapa, doc } = dep, cont = mapa.getContainer(), btn = doc.getElementById('btn-ubicacion'), h = globalThis.history;
    s = { alConfirmar, alCancelar, alUsarUbicacion, pin: null, punto: null, puesta: false, abajo: null, arrastrando: false, abridor: doc.activeElement, quitar: [] };
    const sesion = s;
    const escuchar = (el, ev, fn, opc) => { if (!el?.addEventListener) return; el.addEventListener(ev, fn, opc); s.quitar.push(() => el.removeEventListener(ev, fn, opc)); };
    escuchar(cont, 'pointerdown', apoyar, true);
    escuchar(cont, 'click', clic, true);
    escuchar(cont, 'dblclick', (e) => { if (e.target?.closest?.('.leaflet-pane')) e.stopPropagation(); }, true);   // doble toque: ni zoom ni chincheta extra
    escuchar(doc, 'pointermove', moverPuntero, true);
    escuchar(doc, 'keydown', (e) => { if (e.key === 'Escape' && doc.activeElement?.closest?.('#chincheta-barra, .chincheta-marca')) cancelar(); });
    escuchar(btn, 'click', alUbicacion);
    const empieza = () => { s.arrastrando = true; }, acaba = () => { s.arrastrando = false; };
    mapa.on('dragstart', empieza); mapa.on('moveend', acaba);
    s.quitar.push(() => { mapa.off('dragstart', empieza); mapa.off('moveend', acaba); });
    // Cambiar de pestaña cierra el modo como «Cancelar»
    const vista = doc.body.dataset.vista;
    if (typeof globalThis.MutationObserver === 'function') {
      const mo = new globalThis.MutationObserver(() => { if (doc.body.dataset.vista !== vista) cancelar(); });
      mo.observe(doc.body, { attributes: true, attributeFilter: ['data-vista'] });
      s.quitar.push(() => mo.disconnect());
    }
    // Atrás es «Cancelar»: una entrada con el id de la sesión; si la de ahora ya es de la chincheta (activa o libre), se reutiliza
    if (h?.pushState && h.replaceState) {
      sesion.id = `c${++sesiones}`;
      const marca = { ...(h.state || {}), chincheta: sesion.id };
      if (h.state?.chincheta) h.replaceState(marca, ''); else h.pushState(marca, '');
      sesion.historial = true;
    }
    if (inicial && Number.isFinite(inicial.lat) && Number.isFinite(inicial.lon)) colocar(inicial.lat, inicial.lon, null, false);
    doc.body.classList.add('con-chincheta');
    const barra = $('chincheta-barra');
    barra.hidden = false;
    pintarBarra();
    barra.focus?.();
    s.anuncio = setTimeout(() => s && anunciar(), 100);
    return { cancelar: () => { if (s === sesion) cerrar(); } };
  }

  function cerrar() {
    if (!s) return;
    const v = s;
    s = null;
    v.quitar.forEach((f) => f());
    clearInterval(v.espera); clearTimeout(v.anuncio);
    v.pin?.remove();
    const h = globalThis.history;                // cerrar sin Atrás: la entrada queda libre para la próxima, nunca back()
    if (v.historial && h?.state?.chincheta === v.id) h.replaceState({ ...h.state, chincheta: LIBRE }, '');
    const { doc } = dep;
    doc.body.classList.remove('con-chincheta');
    $('chincheta-barra').hidden = true;
    const o = $('chincheta-oido'); if (o) o.textContent = '';
    if (doc.activeElement === $('chincheta-barra') || doc.activeElement?.closest?.('#chincheta-barra, .chincheta-marca')) v.abridor?.focus?.();
  }

  return { iniciar, elegir, cerrar, abierta: () => !!s, punto: () => (s?.punto ? { ...s.punto } : null) };
})();
