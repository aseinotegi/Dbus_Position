/* El mapa de Leaflet: creación, fondo (vectorial de OpenFreeMap o propio; OpenStreetMap si falla), créditos, panes
   y los ajustes que dependen del zoom. Recibe Leaflet y lo que toca de la página para poder probarse desde Node. */
import { avisarListo } from './arranque.js';
import { largoVehiculo } from './util.js';

const ESTILOS = { claro: 'https://tiles.openfreemap.org/styles/positron', color: 'https://tiles.openfreemap.org/styles/liberty' };
const CREDITO = '<a href="https://openfreemap.org" target="_blank" rel="noopener">OpenFreeMap</a> © OpenMapTiles · © OpenStreetMap';

// ?fondo=claro|color|osm: «color» (elegido el 2/12/2026) si falta o no se conoce
export const urlEstilo = (fondo) => ESTILOS[fondo] || ESTILOS.color;
// Sin la capa de comercios y locales: en OpenStreetMap se quedan viejos y despistan
export const sinComercios = (estilo) => ({ ...estilo, layers: estilo.layers.filter((c) => !String(c['source-layer'] || '').startsWith('poi')) });
// Panes: z-index de cada capa propia (recorridos < bidegorris < paradas < tramos < vehículos < línea elegida)
// Lo más que se aleja el mapa: con un viaje largo abierto (planifica.js); sin viaje, el zoom con el que se ve Gipuzkoa entera
export const ZOOM_MIN_VIAJE = 8;
// markercluster crea la rejilla de cada grupo para los zooms desde el mínimo del mapa al añadirlo, y la usa con el mínimo
// de cada momento. Si el mínimo cambia (un viaje largo deja alejar hasta ZOOM_MIN_VIAJE), una alta o una baja de una marca
// fallaba (TypeError) o las marcas no se pintaban. Al cambiar el mínimo se rehace la rejilla de todos los grupos, con su API
// pública: clearLayers (que, fuera del mapa, también la olvida) y addLayers. Solo pasa al abrir y cerrar un viaje largo.
export function crearRejillas(L) {
  const grupos = new Set();
  L.MarkerClusterGroup?.addInitHook(function () {
    grupos.add(this);
    // `pendientes`: addLayers con mapa que siguen a medias (por trozos). Sacar el grupo del mapa antes de que acaben lanza un
    // TypeError (getMinZoom de null) y pierde las marcas que faltaban. markercluster avisa del final con chunkProgress(n, n),
    // pero justo antes de su último paso: quien quiera sacar el grupo al acabar, que lo haga después (setTimeout)
    this.pendientes = 0;
    const avisar = this.options.chunkProgress, meter = this.addLayers;
    this.options.chunkProgress = (hechas, total, ms) => { if (hechas >= total) this.pendientes = Math.max(0, this.pendientes - 1); avisar?.(hechas, total, ms); };
    this.addLayers = function (capas, ...resto) { if (this._map && L.Util.isArray(capas)) this.pendientes++; return meter.call(this, capas, ...resto); };
  });
  return function rehacerRejillas() {
    for (const g of grupos) {
      // Fuera del mapa rehacer cuesta milisegundos; dentro, segundos con el móvil cargado (y el encuadre de después lo sacaba
      // igual). Con una carga a medias no se puede sacar: se rehace dentro y la carga sigue (sus marcas aún no están)
      const mapa = g._map, fuera = mapa && !g.pendientes;
      if (fuera) mapa.removeLayer(g);
      // Sin repetidas: fuera del mapa, getLayers() da dos veces las que quedaron de antes (clearLayers sin mapa no las borra)
      // De una vez (sin chunkedLoading): por trozos, el siguiente encuadre sacaba el grupo del mapa a mitad y las marcas que
      // faltaban se perdían hasta recargar
      const capas = [...new Set(g.getLayers())], troceado = g.options.chunkedLoading;
      g.options.chunkedLoading = false;
      try { g.clearLayers(); if (capas.length) g.addLayers(capas); } finally { g.options.chunkedLoading = troceado; }
      // El dueño del grupo puede preferir devolverlo él (`volverSolo`), según el zoom que quede tras el encuadre
      if (fuera && !g.options.volverSolo) g.addTo(mapa);
      if (fuera) g.fire('rehecho');
    }
  };
}
export const PANES = { bidegorris: 420, paradas: 450, tramos: 590, lineaSel: 640 };

// Fondo propio: OpenStreetMap de Gipuzkoa generado cada semana en la Raspberry (mismo esquema que OpenFreeMap).
// Si aún no existe o no se puede leer, el estilo sigue con los datos de OpenFreeMap.
async function usarFondoPropio(estilo) {
  const url = `${location.origin}/fondo/gipuzkoa.pmtiles`;
  if (!window.pmtiles || !window.maplibregl || !estilo.sources?.openmaptiles) return;
  try {
    const r = await fetch(url, { method: 'HEAD' });
    if (!r.ok) return;
    maplibregl.addProtocol('pmtiles', new pmtiles.Protocol().tile);
    estilo.sources.openmaptiles = { type: 'vector', url: `pmtiles://${url}`,
      attribution: '© OpenMapTiles · © OpenStreetMap (actualizado cada semana)' };
  } catch { /* sin fondo propio: el de OpenFreeMap */ }
}

async function ponerFondo(L, mapa, params) {
  // #545: el fondo cuenta como listo con su primera pintada completa (o sus teselas con error: la entrada no espera a lo que no llega)
  const fondoOsm = () => L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', { maxZoom: 19, attribution: '© OpenStreetMap' })
    .once('load', () => avisarListo('fondo')).addTo(mapa);
  const fondo = params.get('fondo') || 'color';
  if (fondo === 'osm' || !L.maplibreGL) return fondoOsm();
  try {
    const re = await fetch(urlEstilo(fondo));
    if (!re.ok) throw new Error(`HTTP ${re.status}`);
    const estilo = sinComercios(await re.json());
    await usarFondoPropio(estilo);
    const capa = L.maplibreGL({ style: estilo, attribution: CREDITO }).addTo(mapa), gl = capa.getMaplibreMap?.();
    if (gl) gl.once('load', () => avisarListo('fondo')); else avisarListo('fondo');      // si no llega, el máximo de arranque.js
  } catch (e) {
    console.warn('Fondo vectorial no disponible; se usa OpenStreetMap', e);
    fondoOsm();
  }
}

// En el móvil, los créditos plegados en un botón «i» arriba a la derecha, bajo el de ubicación: el texto entero ocupaba una franja del mapa.
// Se despliegan al tocarlo (OpenStreetMap y los operadores siguen acreditados, a un toque)
// #312: el pie «Datos de Open Data Euskadi · Moveuskadi» lleva a «Datos y fuentes» de Información (cada fuente, su licencia y su enlace)
function irAFuentes(abrirVista) {
  abrirVista('info');
  const h = document.getElementById('info-datos');
  h?.scrollIntoView({ block: 'start' });
  h?.focus({ preventScroll: true });
}

// Plegados solo en el móvil, y si la ventana cruza los 900 px (girar la tableta, ensanchar la ventana) cambian de forma y de sitio. Antes
// se decidía al cargar y, ensanchada, la «i» seguía siendo un botón plegado con sus enlaces a la vista y en el orden del tabulador (#306).
// setPosition rehace la caja de Leaflet: cada vez se le ponen sus atributos y oyentes
function creditosDelMapa(L, mapa, abrirVista) {
  const movil = matchMedia('(max-width: 899px)');
  const caja = () => mapa.attributionControl.getContainer();
  // #139: plegados son un botón; abiertos, un grupo con sus enlaces (un botón con enlaces dentro no se lee bien). Plegados, los
  // enlaces no reciben el foco (CSS: `visibility: hidden`)
  const poner = (c, abierta) => {
    c.classList.toggle('abierta', abierta);
    c.setAttribute('role', abierta ? 'group' : 'button');
    c.setAttribute('aria-expanded', String(abierta));
  };
  let plegables = false;
  function montar(cambia) {
    const compacta = plegables = movil.matches;
    if (cambia || compacta) mapa.attributionControl.setPosition(compacta ? 'topright' : 'bottomright');
    const creditos = caja();
    L.DomEvent.on(creditos, 'click', (e) => {
      if (e.target.closest('[data-info]')) { L.DomEvent.stop(e); if (compacta) poner(creditos, false); irAFuentes(abrirVista); return; }
      if (!compacta || (e.target.closest('a') && creditos.classList.contains('abierta'))) return;   // los enlaces, si está abierta
      L.DomEvent.stop(e);
      poner(creditos, !creditos.classList.contains('abierta'));
    });
    if (!compacta) return;
    creditos.classList.add('compacta');
    creditos.setAttribute('aria-label', t('Créditos del mapa'));
    creditos.tabIndex = 0;
    poner(creditos, false);
    L.DomEvent.on(creditos, 'keydown', (e) => {
      const abierta = creditos.classList.contains('abierta');
      if (e.target === creditos && (e.key === 'Enter' || e.key === ' ')) { L.DomEvent.stop(e); poner(creditos, !abierta); }
      else if (e.key === 'Escape' && abierta) { L.DomEvent.stop(e); poner(creditos, false); creditos.focus(); }
    });
  }
  montar(false);
  movil.addEventListener?.('change', () => montar(true));
  globalThis.addEventListener?.('garaiz:idioma', () => { if (plegables) caja().setAttribute('aria-label', t('Créditos del mapa')); });
}

export function crearMapa(L, params, { abrirVista }) {
  const mapa = L.map('mapa', { zoomControl: false, maxZoom: 19 }).setView([43.3155, -1.975], 14);   // maxZoom: lo necesita el clustering
  ponerFondo(L, mapa, params);
  // Leaflet rehace el pie con el texto que se le dio: al cambiar de idioma sin recargar (#400) se quita y se pone el de la lengua nueva
  const pie = () => `<a href="#" data-info>${t('Datos de Open Data Euskadi · Moveuskadi')}</a>`;
  let credito = pie();
  mapa.attributionControl.addAttribution(credito);
  globalThis.addEventListener?.('garaiz:idioma', () => mapa.attributionControl.removeAttribution(credito).addAttribution(credito = pie()));
  creditosDelMapa(L, mapa, abrirVista);
  // La «i» de la fila «Acerca de los datos» (Cerca): lleva a Información, donde están los créditos completos
  document.getElementById('acerca-i')?.addEventListener('click', (e) => { e.preventDefault(); e.stopPropagation(); abrirVista('info'); });
  for (const [nombre, z] of Object.entries(PANES)) mapa.createPane(nombre).style.zIndex = z;
  // Durante el zoom no se animan los buses (si no, se deslizarían desde su posición anterior en pantalla)
  const caja = document.getElementById('mapa');
  mapa.on('zoomstart', () => caja.classList.add('zoom'));
  mapa.on('zoomend', () => caja.classList.remove('zoom'));
  // Con el mapa alejado (toda la red), las etiquetas «hace X min» saturan: solo se muestran de cerca
  const ajustar = () => {
    const z = mapa.getZoom();
    caja.classList.toggle('lejos', z < 15);
    caja.style.setProperty('--largo-bus', `${largoVehiculo('bus', z)}px`);
    caja.style.setProperty('--largo-tren', `${largoVehiculo('tren', z)}px`);
  };
  mapa.on('zoomend', ajustar);
  ajustar();
  return mapa;
}
