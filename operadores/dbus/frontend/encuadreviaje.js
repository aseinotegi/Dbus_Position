/* El viaje en el mapa (#203, #387; fuera de planifica.js en #413): encuadrar la salida, el destino y el trazado en la parte que se ve,
   y deshacer al cerrarlo lo que el viaje cambia del mapa. Usa `mapa`, `L` y `estado` de la app (planifica.js se los da). */
import { margenesTapados, TAPAN_MAPA } from './centrar.js';

// Los márgenes del encuadre (px desde cada borde de `caja`) con los botones flotantes `botones` (rectángulos) fuera. Cada uno se salva por
// el lado que cuesta menos: de lado (su centro dice cuál) o, si está arriba o abajo, por encima o por debajo. La píldora «Aktibatu
// kokapena» (178 px a 360) empezaba en la mitad izquierda: contaba como botón de la izquierda y el margen pasaba del ancho (PR4 de #391)
export function apartarBotones(caja, margenes, botones) {
  let { arriba, abajo, izq, der } = margenes;
  for (const r of botones) {
    if (!r.width || r.bottom < caja.top + arriba || r.top > caja.bottom - abajo) continue;    // oculto, o fuera de la franja del viaje
    const aLaDer = (r.left + r.right) / 2 > caja.left + caja.width / 2;
    const deLado = aLaDer ? caja.right - r.left + 12 : r.right - caja.left + 12;
    const deArriba = r.top + r.bottom < caja.top * 2 + caja.height;
    const salto = deArriba ? r.bottom - caja.top + 12 - arriba : caja.bottom - r.top + 12 - abajo;
    const alto = Math.max(1, caja.height - arriba - abajo), ancho = Math.max(1, caja.width - izq - der);
    if (salto / alto < (deLado - (aLaDer ? der : izq)) / ancho && alto - salto >= 160) {
      if (deArriba) arriba += salto; else abajo += salto;
    } else if (aLaDer) der = Math.max(der, deLado);
    else izq = Math.max(izq, deLado);
  }
  return { arriba, abajo, izq, der };
}

// Los márgenes de arriba y abajo (px) para un mapa de `alto` px con `tapado` (lo que tapan la cabecera y la hoja, de margenesTapados).
// Holgura de 30 px; si no quedan `minimo` px para el viaje, la holgura encoge hasta 8, pero el encuadre nunca se mete bajo la hoja ni
// la cabecera. Antes, con la hoja crecida (una opción abierta a 360×640), el margen de abajo se recortaba a 160 px y el destino quedaba
// debajo de la hoja (#431). `apretado`: ni así quedan 100 px; en el móvil, la hoja baja más (encuadrarYa).
export function margenesVerticales(alto, tapado, minimo = 160) {
  const libre = alto - tapado.arriba - tapado.abajo;
  const holgura = Math.max(8, Math.min(30, Math.floor((libre - minimo) / 2)));
  const arriba = tapado.arriba + holgura, abajo = tapado.abajo + holgura;
  return { arriba, abajo, apretado: alto - arriba - abajo < 100 };
}

// `limites()`: los del viaje; `apartado()`: el viaje está fuera de Cerca (no mueve el mapa de otra pestaña); `alAcomodar()`: tras la hoja
export function crearEncuadreViaje({ mapa, L, estado, contenedor, limites, apartado = () => false, alAcomodar = () => {} }) {
  const $ = (s) => document.querySelector(s);
  // Lo que el viaje cambia del mapa (más alejamiento y margen fuera de Gipuzkoa) se deshace al cerrarlo
  let limitesFondo = null;
  // En este orden: el zoom mínimo de siempre (rejillas de markercluster rehechas), la vista de antes y los límites (antes, se cruzarían)
  function soltarMapa(vista) {
    estado.viajeEnMapa = false;
    if (estado.minZoomViaje != null) {
      estado.minZoomViaje = null;
      // Por debajo del mínimo de siempre, setMinZoom acercaría con animación y, al acabar, desharía la vista que se ponga después
      if (estado.minZoomFondo != null && mapa.getZoom() < estado.minZoomFondo) mapa.setZoom(estado.minZoomFondo, { animate: false });
      window.limitarAlFondo?.();
    }
    if (vista) mapa.setView(vista.centro, vista.zoom, { animate: false });
    if (limitesFondo) { mapa.setMaxBounds(limitesFondo); limitesFondo = null; }
  }
  // El viaje se encuadra en la parte del mapa que se ve: sin la cabecera, la barra ni la hoja (lo mismo que ⌖, centrar.js)
  // El zoom con el que `limites` cabe en el mapa menos `margen` (getBoundsZoom de Leaflet no baja del zoom mínimo, que es justo lo que se quiere saber)
  const BOTONES_SOBRE_MAPA = '.controles .control, .leaflet-control-attribution';
  function zoomQueCabe(limites, margen) {
    const z = mapa.getZoom(), a = mapa.project(limites.getNorthWest(), z), b = mapa.project(limites.getSouthEast(), z);
    const libre = mapa.getSize().subtract(margen);
    const escala = Math.min(libre.x / Math.max(1, b.x - a.x), libre.y / Math.max(1, b.y - a.y));
    return escala > 0 ? Math.min(17, Math.floor(mapa.getScaleZoom(escala, z))) : 8;
  }
  // Lo que mueve `encuadrar` no cuenta como gesto (abajo: cualquier otro movimiento del mapa cancela los reencuadres pendientes)
  let encuadrando = false;
  function encuadrar() {
    encuadrando = true;
    try { encuadrarYa(); } finally { encuadrando = false; }
  }
  function encuadrarYa() {
    if (!limites() || apartado()) return;          // una respuesta que llega con el viaje apartado no mueve el mapa de otra pestaña
    estado.viajeEnMapa = true;                     // desde aquí, limitarAlFondo (app.js) nunca anima el zoom
    mapa.invalidateSize({ pan: false });
    const caja = contenedor.getBoundingClientRect();
    const m = margenesTapados(caja, TAPAN_MAPA.map((s) => $(s)?.getBoundingClientRect()).filter(Boolean),
      { top: 0, left: 0, right: innerWidth, bottom: innerHeight });
    const hoja = $('#hoja-buses');
    hojaEncuadrada = hoja.getBoundingClientRect().top;
    let { arriba, abajo, apretado } = margenesVerticales(caja.height, m);
    // Los botones que flotan sobre el mapa (⌖, la «i» de los créditos, + y −) también tapan: la salida no puede quedar debajo
    let izq = m.izq + 30, der = m.der + 30;
    ({ arriba, abajo, izq, der } = apartarBotones(caja, { arriba, abajo, izq, der },
      [...document.querySelectorAll(BOTONES_SOBRE_MAPA)].map((b) => b.getBoundingClientRect())));
    // La salida y el destino, siempre a la vista: si no caben, un zoom menos; si tampoco, en el móvil la hoja baja más; si no, hasta 8
    const necesita = zoomQueCabe(limites(), L.point(izq + der, arriba + abajo));
    const fondo = estado.minZoomFondo ?? mapa.getMinZoom();
    if ((necesita < fondo - 1 || apretado) && innerWidth < 900 && hoja.classList.contains('mitad') && !hoja.classList.contains('baja')) {
      hoja.classList.add('baja');
      reencuadrarHasta = performance.now() + 2000;
    }
    estado.minZoomViaje = necesita < fondo ? (hoja.classList.contains('baja') || innerWidth >= 900 ? necesita : Math.max(necesita, fondo - 1)) : null;
    window.limitarAlFondo?.();
    // Gipuzkoa limita el mapa: con la hoja encima, un viaje junto al borde no se vería. Mientras dure el viaje no hay límite (soltarMapa)
    if (!limitesFondo && mapa.options.maxBounds) { limitesFondo = mapa.options.maxBounds; mapa.setMaxBounds(null); }
    mapa.fitBounds(limites(), { paddingTopLeft: [izq, arriba], paddingBottomRight: [der, abajo], maxZoom: 17, animate: false });
  }
  // La transición de la hoja (0,2 s) puede empezar tarde: se encuadra ya y, durante 2 s, otra vez cuando la hoja cambia de altura y se
  // queda quieta (120 ms con el borde en el mismo sitio; con el móvil cargado, dos fotogramas iguales no bastan). Uno por cambio, no uno
  // por fotograma: a mitad de transición los márgenes y el lado de la píldora saltaban y el mapa daba tirones (#431). Pasado el plazo,
  // si mueves la hoja o el mapa a mano, se respeta lo que estás mirando.
  let reencuadrarHasta = 0, fotograma = 0, hojaEncuadrada = null, hojaVista = null, quietaDesde = 0;
  function siQuieta() {
    const borde = $('#hoja-buses').getBoundingClientRect().top, ahora = performance.now();
    if (borde !== hojaVista) { hojaVista = borde; quietaDesde = ahora; }
    if (ahora - quietaDesde < 120) { fotograma = requestAnimationFrame(siQuieta); return; }
    fotograma = 0;
    if (borde !== hojaEncuadrada) { encuadrar(); alAcomodar(); }
  }
  new ResizeObserver(() => {
    if (performance.now() > reencuadrarHasta || fotograma) return;
    hojaVista = null; fotograma = requestAnimationFrame(siQuieta);
  }).observe($('#hoja-buses'));
  // Y otra al terminar la transición (con el móvil cargado, pasado el plazo), si la hoja no quedó donde se encuadró; ninguno si antes
  // mueves el mapa o tocas la hoja
  let alAcabarHoja = 0;
  $('#hoja-buses').addEventListener('transitionend', (e) => {
    if (e.target !== e.currentTarget || e.propertyName !== 'max-height' || performance.now() > alAcabarHoja) return;
    alAcabarHoja = 0;
    if (fotograma || e.currentTarget.getBoundingClientRect().top === hojaEncuadrada) return;
    encuadrar(); alAcomodar();
  });
  const soltarHoja = () => { alAcabarHoja = 0; reencuadrarHasta = 0; cancelAnimationFrame(fotograma); fotograma = 0; };
  mapa.on('movestart zoomstart', () => { if (!encuadrando) soltarHoja(); });
  $('#hoja-buses').addEventListener('pointerdown', soltarHoja);
  function encuadrarTrasHoja() { encuadrar(); reencuadrarHasta = performance.now() + 2000; alAcabarHoja = performance.now() + 10000; }
  return { soltarMapa, encuadrar, encuadrarTrasHoja };
}
