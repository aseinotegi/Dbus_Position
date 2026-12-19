/* El foco del teclado en las marcas del mapa (#306, punto 2; WCAG 2.4.11). Las paradas en pila, los vehículos y las bicis son
   marcas de Leaflet con `tabindex`: tabulando, el foco caía en las que estaban bajo la cabecera, la barra, la hoja o el panel, o
   fuera de la pantalla. Solo reciben el foco las que se ven enteras; las demás salen del orden del tabulador (`tabindex=-1`), como
   en Google Maps, y se alcanzan moviendo el mapa con las flechas (el mapa sí está en el orden). Si una marca enfocada se sale
   (un bus que avanza), el mapa la trae de vuelta. Las cuentas son puras para probarlas desde Node. */
import { margenesTapados, TAPAN_MAPA } from './centrar.js';

// La parte del mapa que se ve, en coordenadas de la ventana, a partir de la caja del mapa y lo que tapa cada lado (margenesTapados)
export const visibleEnVentana = (caja, m) => ({ left: caja.left + m.izq, top: caja.top + m.arriba, right: caja.right - m.der, bottom: caja.bottom - m.abajo });

// ¿`r` (una marca) cabe entera en `v`? Medio píxel de tolerancia por los redondeos de las transformaciones de Leaflet
export const enteraDentro = (r, v) => r.width > 0 && r.left >= v.left - 0.5 && r.right <= v.right + 0.5 && r.top >= v.top - 0.5 && r.bottom <= v.bottom + 0.5;

// Lo que hay que mover el mapa (px, para `panBy`) para que `r` quede dentro de `v` con `margen`; 0 si ya cabe
export function desplazamiento(r, v, margen = 8) {
  const eje = (a, b, lo, hi) => (a < lo + margen ? a - lo - margen : b > hi - margen ? Math.min(b - hi + margen, a - lo - margen) : 0);
  return { x: eje(r.left, r.right, v.left, v.right), y: eje(r.top, r.bottom, v.top, v.bottom) };
}

const MARCAS = '.leaflet-marker-icon[tabindex]';          // en el pane de marcas o en uno propio (vehículos, bicis)
// Las que pueden tapar a otra: además, las que reciben toques sin teclado (las estaciones sueltas de tren)
const TAPAN = `${MARCAS}, .leaflet-marker-icon.leaflet-interactive`;
const SEGUIDO = '.destino-bus, .parada-seguida, .tren-mapa, .bus-animado, .leaflet-marker-icon:has(.vehiculo)';    // lo que se sigue
const FLOTAN_DENTRO = '.leaflet-control, .leaflet-popup, .leaflet-tooltip';      // lo que Leaflet pone encima de las marcas

// Cajas que se cortan (con área)
const cortan = (a, b) => Math.min(a.right, b.right) > Math.max(a.left, b.left) && Math.min(a.bottom, b.bottom) > Math.max(a.top, b.top);
// ¿`a` va por encima de `b`? `nivel`: [z del panel, z de la marca, orden en el documento] (en Leaflet, a igual z gana la que va después)
const encima = (a, b) => a[0] - b[0] || a[1] - b[1] || a[2] - b[2];

// Qué marcas quedan tapadas, solo con cuentas (sin elementFromPoint: cada llamada costaba 0,1–1,5 ms en la Raspberry y se hacían cinco por
// marca, probador de #440). `marcas`: [{ caja, nivel }]; `flotan`: cajas de lo que no es marca y va encima del mapa (botones, píldoras,
// paneles, controles y ventanas de Leaflet). Tapada si lo que flota pisa su parte central (sin el 20 % de cada borde, que en los iconos
// redondos es transparente) o si otra marca más alta pisa su centro, ±2 px (una bici bajo un bus; que otra solape un borde no la esconde).
// Las cajas son rectángulos: ante la duda, tapada (sale del tabulador; nunca se enfoca algo que no se ve). Rejilla de 64 px: 600 marcas
// no se comparan todas con todas
export function marcasTapadas(marcas, flotan, celda = 64) {
  const rejilla = new Map(), clave = (cx, cy) => cx * 100003 + cy;
  marcas.forEach((m, j) => {
    const r = m.caja;
    if (!(r.width > 0)) return;
    for (let cx = Math.floor(r.left / celda); cx <= Math.floor(r.right / celda); cx++) {
      for (let cy = Math.floor(r.top / celda); cy <= Math.floor(r.bottom / celda); cy++) {
        const k = clave(cx, cy); (rejilla.get(k) || rejilla.set(k, []).get(k)).push(j);
      }
    }
  });
  return marcas.map((m, i) => {
    const r = m.caja;
    if (!(r.width > 0)) return true;
    const dentro = { left: r.left + r.width * 0.2, right: r.right - r.width * 0.2, top: r.top + r.height * 0.2, bottom: r.bottom - r.height * 0.2 };
    if (flotan.some((f) => cortan(dentro, f))) return true;
    // El centro con ±2 px: el navegador redondea las cajas y con el borde de la otra a 0,3 px del centro ya lo ve tapado (revisor 2 de #440)
    const x = r.left + r.width / 2, y = r.top + r.height / 2, centro = { left: x - 2, right: x + 2, top: y - 2, bottom: y + 2 };
    const cerca = new Set();
    for (const cx of [Math.floor(centro.left / celda), Math.floor(centro.right / celda)]) {
      for (const cy of [Math.floor(centro.top / celda), Math.floor(centro.bottom / celda)]) (rejilla.get(clave(cx, cy)) || []).forEach((j) => cerca.add(j));
    }
    return [...cerca].some((j) => j !== i && cortan(centro, marcas[j].caja) && encima(marcas[j].nivel, m.nivel) > 0);
  });
}

// Dónde poner la ayuda del teclado (#mapa-ayuda, `ancho`×`alto`): centrada en lo visible `v` y, de arriba abajo, en el primer sitio que no
// pisa nada de lo que ya flota (`ocupado`: la píldora de Seguir, el marcador, la «i», los controles, la etiqueta del bus seguido). Si no
// cabe en ningún sitio libre, arriba. Coordenadas de la ventana (revisor de #466: en `bottom: 24px` tapaba la píldora, y centrada en toda
// la zona del mapa caía sobre el panel de Cerca a 900 px)
// #471: cuánto dura la ayuda del teclado y qué teclas la quitan (las que mueven o acercan el mapa)
export const SEGUNDOS_AYUDA = 5;
export const teclaDeMapa = (k) => ['ArrowUp', 'ArrowDown', 'ArrowLeft', 'ArrowRight', '+', '-', '=', '_', '−'].includes(k);
// Puntos de un trazo SVG en la ventana, cada `paso` px (para no poner la ayuda encima del recorrido seguido)
function puntosDe(trazo, paso = 24) {
  const largo = trazo.getTotalLength?.() || 0, ctm = trazo.getScreenCTM?.();
  if (!largo || !ctm) return [];
  const out = [];
  for (let l = 0; l <= largo; l += paso) {
    const p = trazo.getPointAtLength(l), x = ctm.a * p.x + ctm.c * p.y + ctm.e, y = ctm.b * p.x + ctm.d * p.y + ctm.f;
    out.push({ left: x, right: x, top: y, bottom: y });
  }
  return out;
}
export function sitioDeAyuda(v, ancho, alto, ocupado, margen = 8) {
  const x = Math.max(v.left + margen, (v.left + v.right - ancho) / 2);
  for (let y = v.top + margen; y + alto <= v.bottom - margen; y += margen) {
    const r = { left: x, right: x + ancho, top: y, bottom: y + alto };
    if (!ocupado.some((o) => cortan(r, o))) return { x, y };
  }
  return { x, y: v.top + margen };
}

// `medir`: la caja del mapa y lo que tapa cada lado. Como rectVisible (centrar.js) pero sin invalidateSize: aquí solo se mira, y con
// `pan: false` cambiar el tamaño en mitad de una transición movía el centro del mapa (la chincheta lo notaba)
// `reloj`: ms (performance.now en la app; se inyecta en las pruebas)
export function crearFocoMapa({ mapa, doc = globalThis.document, medir, reloj = () => performance.now(), estilo = (e) => getComputedStyle(e) }) {
  const contenedor = mapa.getContainer();
  medir ??= () => { const caja = contenedor.getBoundingClientRect();
    return { caja, m: margenesTapados(caja, TAPAN_MAPA.map((s) => doc.querySelector(s)?.getBoundingClientRect()).filter(Boolean),
      { top: 0, left: 0, right: globalThis.innerWidth, bottom: globalThis.innerHeight }) }; };
  // Lo que flota sobre el mapa: sus hermanos visibles que lo pisan (botones, píldoras, la hoja, paneles); en uno que deja pasar los toques
  // (`pointer-events: none`, como la fila de filtros), lo que lleva dentro. Y los controles, ventanas y etiquetas de Leaflet
  const ayuda = doc.querySelector?.('#mapa-ayuda');
  function flotan(caja, sinAyuda = false) {
    const cajas = [];
    const mirar = (padre, hondo) => {
      for (const h of padre?.children || []) {
        if (h === contenedor || (sinAyuda && h === ayuda) || !h.checkVisibility?.({ opacityProperty: true, visibilityProperty: true })) continue;
        const r = h.getBoundingClientRect();
        if (r.width * r.height <= 1 || !cortan(r, caja)) continue;       // los textos solo para lectores (.sr) miden 1 px
        if (hondo < 3 && estilo(h).pointerEvents === 'none') mirar(h, hondo + 1); else cajas.push(r);
      }
    };
    mirar(contenedor.parentElement, 0);
    for (const e of contenedor.querySelectorAll(FLOTAN_DENTRO)) { const r = e.getBoundingClientRect(); if (r.width > 0) cajas.push(r); }
    return cajas;
  }
  // La ayuda del teclado, con el foco en el mapa: en lo que se ve del mapa (sin los paneles laterales, que margenesTapados cuenta entre lo
  // que flota) y sin pisar nada. Lee todo y escribe al final (su sitio y su ancho máximo)
  function colocarAyuda() {
    if (!ayuda || doc.activeElement !== contenedor || !ayuda.checkVisibility?.()) return;
    ayuda.style.maxWidth = '';                       // su ancho natural, no el de la vez anterior
    const { caja, m } = medir(), ocupado = flotan(caja, true), ventana = { top: 0, left: 0, right: globalThis.innerWidth, bottom: globalThis.innerHeight };
    const lados = margenesTapados(caja, ocupado, ventana), v = visibleEnVentana(caja, {
      arriba: Math.max(m.arriba, lados.arriba), abajo: Math.max(m.abajo, lados.abajo), izq: Math.max(m.izq, lados.izq), der: Math.max(m.der, lados.der) });
    // Siguiendo un viaje (solo queda ese en el mapa): el vehículo, su destino y la parada, con 8 px de margen (revisor de #466: a 900 px la
    // ayuda caía entre las dos etiquetas, encima del propio vehículo)
    const apartar = (o, m = 8) => { if (o.width > 0) ocupado.push({ left: o.left - m, right: o.right + m, top: o.top - m, bottom: o.bottom + m }); };
    if (contenedor.querySelector('.destino-bus, .parada-seguida')) {
      for (const e of contenedor.querySelectorAll(SEGUIDO)) apartar(e.getBoundingClientRect());
      // #471: y su recorrido (las líneas del panel de tramos), muestreado cada 24 px
      for (const t of mapa.getPane?.('tramos')?.querySelectorAll?.('path') || []) puntosDe(t).forEach((q) => apartar({ ...q, width: 1 }, 6));
    }
    for (const e of contenedor.querySelectorAll('.yo-marca')) apartar(e.getBoundingClientRect());     // #471: ni tu posición
    const padre = ayuda.offsetParent?.getBoundingClientRect() || { left: 0, top: 0 }, r = ayuda.getBoundingClientRect();
    const ancho = Math.min(r.width, v.right - v.left - 16), { x, y } = sitioDeAyuda(v, ancho, r.height, ocupado);
    Object.assign(ayuda.style, { left: `${x - padre.left}px`, top: `${y - padre.top}px`, maxWidth: `${ancho}px`, transform: 'none' });
  }
  let ultimo = -Infinity, sucio = true, vigia = null;
  // Primero se lee todo (cajas y niveles) y después se escriben los `tabindex` que cambian: escribir entre medida y medida obliga a
  // recalcular la página cada vez. Leer no cambia nada: una sola maquetación por repaso
  function repasar() {
    colocarAyuda();                    // antes de medir: lo que tape la ayuda sale del orden
    const { caja, m } = medir(), v = visibleEnVentana(caja, m), activa = doc.activeElement, zPanel = new Map();
    const todas = [...contenedor.querySelectorAll(TAPAN)];
    const marcas = todas.map((e, i) => {
      const panel = e.parentElement;
      if (!zPanel.has(panel)) zPanel.set(panel, panel ? parseInt(estilo(panel).zIndex, 10) || 0 : 0);
      return { caja: e.getBoundingClientRect(), nivel: [zPanel.get(panel), parseInt(e.style?.zIndex, 10) || 0, i] };
    });
    // Solo puede taparla una que pise lo visible, y solo importa si está tapada la que cabe entera: las demás, fuera sin más cuentas
    const cerca = marcas.filter((x) => x.caja.width > 0 && cortan(x.caja, v)), tapadas = new Map();
    marcasTapadas(cerca, flotan(caja)).forEach((t, k) => tapadas.set(cerca[k], t));
    const quiere = marcas.map((x) => (enteraDentro(x.caja, v) && !tapadas.get(x) ? '0' : '-1'));
    todas.forEach((e, i) => {                       // la enfocada no sale del orden mientras la tienes (si se va, se trae de vuelta)
      const ahora = e.getAttribute('tabindex');
      if (ahora !== null && e !== activa && ahora !== quiere[i]) e.setAttribute('tabindex', quiere[i]);
    });
    vigia?.takeRecords?.();           // los cambios de tabindex que acabamos de hacer no piden otro repaso
    ultimo = reloj(); sucio = false;
  }
  let pendiente = 0;
  const luego = () => { sucio = true; if (!pendiente) pendiente = requestAnimationFrame(() => { pendiente = 0; repasar(); }); };
  mapa.on('moveend zoomend resize layeradd', luego);
  // Leaflet pone `tabindex=0` cada vez que rehace un icono (los buses en cada dato): se vuelve a repasar
  const esMarca = (n) => n.classList?.contains('leaflet-marker-icon');
  vigia = new MutationObserver((cambios) => { if (cambios.some((c) => esMarca(c.target) || [...c.addedNodes].some(esMarca))) luego(); });
  vigia.observe(mapa.getPane('mapPane'), { childList: true, subtree: true, attributes: true, attributeFilter: ['tabindex'] });
  // La hoja, la cabecera o un panel que cambian de tamaño cambian lo que se ve
  const ro = new ResizeObserver(luego);
  for (const s of TAPAN_MAPA) { const e = doc.querySelector(s); if (e) ro.observe(e); }
  // Y justo antes de un Tab que puede caer en una marca (se mira antes de que el navegador elija el siguiente): un bus que se ha puesto
  // encima de una bici, o la píldora «Activar ubicación» que acaba de salir, no avisan a nadie. Solo con el foco en el mapa (hacia delante,
  // a las marcas se llega siempre desde la caja del mapa) o, con Mayús+Tab, en lo que va detrás de él; y no otra vez antes de 250 ms si
  // nada ha cambiado (revisor de #440). El repaso no prueba toques (marcasTapadas): con 600 marcas, unos pocos ms en la Raspberry
  doc.addEventListener('keydown', (ev) => {
    if (ev.key !== 'Tab') return;
    const a = doc.activeElement, enMapa = !!a && contenedor.contains(a);
    const detras = ev.shiftKey && !!a && !enMapa && !!(contenedor.compareDocumentPosition?.(a) & 4);   // 4: DOCUMENT_POSITION_FOLLOWING
    if ((enMapa || detras) && (sucio || reloj() - ultimo >= 250)) repasar();
  }, true);
  // Con el teclado, una marca enfocada que no se ve entera trae el mapa (Leaflet solo la mete en la caja del mapa, que va bajo la cabecera)
  contenedor.addEventListener('focusin', (ev) => {
    const e = ev.target;
    if (!e.matches?.('.leaflet-marker-icon') || !e.matches(':focus-visible')) return;
    requestAnimationFrame(() => {
      const { caja, m } = medir(), d = desplazamiento(e.getBoundingClientRect(), visibleEnVentana(caja, m));
      if (d.x || d.y) mapa.panBy([d.x, d.y], { animate: false });
    });
  });
  // Con el foco en el mapa sale la ayuda del teclado (#mapa-ayuda), que puede tapar alguna marca. Si el mapa se toca con el dedo o el ratón,
  // no: Chrome deja el foco «visible» cuando venías del teclado y Leaflet enfoca el mapa al tocarlo. Vuelve con la siguiente tecla
  // #471: la ayuda se va con la primera flecha, + o −, o a los SEGUNDOS_AYUDA; vuelve la próxima vez que el foco llegue al mapa. Al irse,
  // lo que tapaba vuelve al orden del Tab (luego)
  let plazoAyuda = 0;
  const quitarAyuda = () => { clearTimeout(plazoAyuda); if (!contenedor.hasAttribute?.('data-sin-ayuda')) { contenedor.setAttribute?.('data-sin-ayuda', ''); luego(); } };
  contenedor.addEventListener('focus', () => {
    contenedor.removeAttribute?.('data-sin-ayuda');
    clearTimeout(plazoAyuda); plazoAyuda = setTimeout(quitarAyuda, SEGUNDOS_AYUDA * 1000);
    colocarAyuda(); luego();
  });
  contenedor.addEventListener('blur', () => clearTimeout(plazoAyuda));
  contenedor.addEventListener('keydown', (ev) => { if (ev.target === contenedor && teclaDeMapa(ev.key)) quitarAyuda(); });
  contenedor.addEventListener('pointerdown', () => contenedor.setAttribute?.('data-puntero', ''));
  doc.addEventListener('keydown', () => contenedor.removeAttribute?.('data-puntero'), true);
  luego();
  return { repasar };
}
