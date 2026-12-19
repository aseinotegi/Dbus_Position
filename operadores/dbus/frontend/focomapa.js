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

// Lo que flota encima también cuenta (el chip de operadores, ⌖, la píldora, una ventana): en el centro, cualquier cosa, también otra
// marca (una bici bajo un bus); en las esquinas, solo lo que no es del mapa o es un control o una ventana (otra marca que solapa un poco
// no esconde la tuya, y las esquinas transparentes del icono dejan ver el fondo). Con elementFromPoint, que respeta el apilado.
// `medir`: la caja del mapa y lo que tapa cada lado. Como rectVisible (centrar.js) pero sin invalidateSize: aquí solo se mira, y con
// `pan: false` cambiar el tamaño en mitad de una transición movía el centro del mapa (la chincheta lo notaba)
// `reloj`: ms (performance.now en la app; se inyecta en las pruebas)
export function crearFocoMapa({ mapa, doc = globalThis.document, medir, reloj = () => performance.now() }) {
  const contenedor = mapa.getContainer();
  medir ??= () => { const caja = contenedor.getBoundingClientRect();
    return { caja, m: margenesTapados(caja, TAPAN_MAPA.map((s) => doc.querySelector(s)?.getBoundingClientRect()).filter(Boolean),
      { top: 0, left: 0, right: globalThis.innerWidth, bottom: globalThis.innerHeight }) }; };
  const tapa = (e, x, y, centro) => {
    const a = doc.elementFromPoint?.(x, y);
    if (!a || e.contains(a)) return false;
    return centro || !contenedor.contains(a) || !!a.closest?.('.leaflet-control, .leaflet-popup');
  };
  const tapada = (e, r) => tapa(e, r.left + r.width / 2, r.top + r.height / 2, true)
    || [[.2, .2], [.8, .2], [.2, .8], [.8, .8]].some(([fx, fy]) => tapa(e, r.left + r.width * fx, r.top + r.height * fy, false));
  let ultimo = -Infinity, sucio = true, vigia = null;
  function repasar() {
    const { caja, m } = medir(), v = visibleEnVentana(caja, m);
    for (const e of contenedor.querySelectorAll(MARCAS)) {
      if (e === doc.activeElement) continue;          // la enfocada no sale del orden mientras la tienes (si se va, se trae de vuelta)
      const r = e.getBoundingClientRect(), si = enteraDentro(r, v) && !tapada(e, r);
      const quiere = si ? '0' : '-1';
      if (e.getAttribute('tabindex') !== quiere) e.setAttribute('tabindex', quiere);
    }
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
  // nada ha cambiado: con 603 marcas, cada repaso costaba 140–300 ms en la Raspberry y corría en cualquier Tab de la app (revisor de #440)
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
  luego();
  return { repasar };
}
