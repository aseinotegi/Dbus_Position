/* Maqueta del mapa de buses. Solo consulta el servidor local (/api/*), nunca Moveuskadi.
   - Filtro: una fila de chips («Todas», favoritas ★, «+ Líneas») + selector completo con buscador.
   - Cada bus es un pequeño autobús orientado según su sentido de marcha, con el número dentro.
   - «Paradas cerca de ti»: ubicación del móvil → paradas cercanas, próximos pasos y dónde va el bus. */
import { leerLS } from './util.js';
import { REFRESCO_MS, REFRESCO_CERCA_MS, crearEstado } from './estado.js';
import { crearMapa, crearRejillas, ZOOM_MIN_VIAJE } from './mapa.js';
import { avisarListo } from './arranque.js';
import { crearFocoMapa } from './focomapa.js';
import { iniciarInformacion } from './informacion.js';
import { crearDatos } from './datos.js';
import { crearMovimiento } from './movimiento.js';
import { crearBuses } from './buses.js';
import { GRUPOS, crearParadas } from './paradas.js';
import { crearTrenes, REFRESCO_TRENES_MS } from './trenes.js';
import { crearCerca } from './cerca.js';
import { etiquetaSalida, colorLinea, htmlAvisosTarjeta, avisosDeParada, lineasDeParada, apodoLinea, htmlFestivoEstimado } from './salidas.js';
import { crearLineasMapa } from './lineasmapa.js';
import { crearFavoritas, lineasValidas, REFRESCO_FAV_MS } from './favoritas.js';
import { crearHorarios } from './horarios.js';
import { crearLineas, REFRESCO_AVISOS_MS } from './lineas.js';
import { crearBici } from './bici.js';
import { crearOperadores } from './operadores.js';
import { crearBienvenida } from './bienvenida.js';
import { crearHoja } from './hoja.js';
import { crearTusParadas, htmlSalidasTus } from './tusparadas.js';
import { crearPilas } from './pilas.js';
import { crearFavoritos } from './favoritos.js';
import { crearSeguir } from './seguir.js';
import { crearTrazados } from './trazados.js';
import { iniciarBarra } from './barra.js';
import { centrarEnVisible, crearBotonUbicacion } from './centrar.js';
import { vigilarPermiso } from './origen.js';
import { Chincheta } from './chincheta.js';
import { crearParadasPlan } from './carga.js';


const $ = (s) => document.querySelector(s);

const params = new URLSearchParams(location.search);
// En Mapa no hay hoja con el recuento de vehículos (dato interno): solo con ?diag=1
document.body.dataset.vista = 'mapa';
document.body.classList.toggle('diag', params.has('diag'));
const estado = crearEstado(params, L, localStorage);

/* ------------------------------------------------------------------ mapa */
const abrirVista = (v, o) => hoja.abrirVista(v, o), alternarHoja = (a) => hoja.alternarHoja(a), cambiarTab = (t) => hoja.cambiarTab(t);   // la hoja se crea más abajo
const mapa = crearMapa(L, params, { abrirVista });
crearFocoMapa({ mapa });                       // con el teclado, solo las marcas que se ven (#306)
const rehacerRejillas = crearRejillas(L);      // antes de crear ningún grupo de markercluster
const capaBuses = L.layerGroup().addTo(mapa);
const ZOOM_DETALLE_PARADAS = 16, ZOOM_DETALLE_BUSES = 15;

// Tus líneas en el mapa (lineasmapa.js) se crea la primera: lo que se ve depende de ella. Pide al resto con funciones
// porque todos se crean después. `vl` es el estado de la pestaña Líneas (y tus favoritas), que comparten tres piezas.
const vl = {
  listas: {}, detalle: null, sentido: 0, filtro: '',           // listas: {grupo: [líneas]}, de los transportes activos
  horarios: {}, dia: null, dias: null, paradaHorario: null,   // horarios de otro día: caché por línea y fecha (null = hoy)
  favoritas: lineasValidas(leerLS('plataforma.favoritas', [], localStorage)),
};
const lm = crearLineasMapa({ estado, L, mapa, vl, zoomDetalleParadas: ZOOM_DETALLE_PARADAS, fuera: {
  actualizarParadasPorZoom: () => actualizarParadasPorZoom(), pintarBici: () => bici.pintarBici(), pintar: () => pintar(), pintarTrenes: () => pintarTrenes(),
  cargarFavoritas: () => cargarFavoritas(), abrirParadaDe: (p) => abrirParadaDe(p), abrirVista, alPintarSeguido: () => seguir.pintar() } });
const { lineaFoco, lineasMostradas, vehiculoVisible, vehiculoEnMapa, pintarTramos } = lm;
// Los números de Cerca solo en la pestaña Cerca (al volver a Mapa se quedaban): ver abrirVista

$('#btn-mas').onclick = () => mapa.zoomIn();
$('#btn-menos').onclick = () => mapa.zoomOut();
// ⌖ vuelve al GPS y te centra; sin posición precisa la pide siempre (origen.js). Sin ubicación es «Activar ubicación» (centrar.js, #349)
// Tras pedir la ubicación se avisa (#386): «Desde dónde» suelta lo escrito si ya manda tu posición (origendestino.js)
const botonUbicacion = crearBotonUbicacion({ estado, permiso: vigilarPermiso(() => {}),
  tocar: () => { cerca.tocarUbicacion(); globalThis.dispatchEvent?.(new Event('garaiz:pide-ubicacion')); } });
// Aviso que desaparece solo (sin botones: no tapa el mapa)
function avisoBreve(t) {
  const el = $('#aviso-breve');
  el.textContent = t;
  el.hidden = false;
  clearTimeout(avisoBreve.t);
  avisoBreve.t = setTimeout(() => { el.hidden = true; }, 4000);
}

/* ------------------------------------------------------------------ tiempo */
const datos = crearDatos({ estado, alRefrescar: () => { buses.pintar(); operadores.pintarChips(); pintarTramos(); } });   // pintarTramos: el bus que viene a tu parada se ha movido (su recorrido se acorta)
const { hace } = datos;

/* ------------------------------------------------------------------ selección de líneas */
const lineasGps = () => estado.datos?.lineas || estado.rutas.filter((r) => r.gps).map((r) => r.linea);
// Con líneas propias (favoritas o abiertas desde Líneas) solo se ven sus autobuses: lo que hace la 5 no interesa
const visible = (l) => verGrupo('dbus') && (estado.seguido ? vehiculoVisible('dbus', l) : estado.seleccion.size ? estado.seleccion.has(l)
  : lineasMostradas().length ? vehiculoVisible('dbus', l) : lineasGps().includes(l));
// El recorrido se dibuja solo de las líneas elegidas: con todas a la vez el mapa se satura
const rutaVisible = (l) => estado.seleccion.size > 0 && visible(l);
const lineasActivas = () => (estado.seleccion.size ? [...estado.seleccion] : lineasGps());

function cambiarSeleccion(nueva) {
  estado.seleccion = new Set(nueva);
  const url = new URL(location);
  if (estado.seleccion.size) url.searchParams.set('lineas', [...estado.seleccion].join(','));
  else url.searchParams.delete('lineas');
  history.replaceState(history.state, '', url);     // sin borrar el estado de «seguir este bus»
  for (const [l, capa] of Object.entries(estado.capasLinea)) (rutaVisible(l) ? capa.addTo(mapa) : capa.remove());
  pintarParadas();
  operadores.pintarChips();
  pintar();
  trazados.ajustarVista();
  if (estado.yo || estado.puntoCerca || estado.aprox) cargarCercanas();
}

/* ------------------------------------------------------------------ operadores, paradas y clustering */
const paradas = crearParadas({ estado, L, mapa, params, verGrupo: (g) => operadores.verGrupo(g), lineaFoco: () => lineaFoco(), lineasActivas: () => lineasActivas(),
  avisosParada: (ids, lineas) => avisosDeParada(estado.avisos, ids, lineas), htmlAvisosTarjeta, lineasDeParada, etiquetaSalida, apodoLinea, htmlFestivoEstimado, enfocarBus: (id) => enfocarBus(id),
  tus: { ponerEstrella: (raiz, p) => tus.ponerEstrella(raiz, p) },
  abrirPila: (lista, latlng) => pilas.abrir(lista, latlng),
  alAbrir: () => seguir.cerrar({ hoja: false, vista: false }),   // «Tus paradas» se crea justo debajo, ya con las paradas
  // #199: al abrir o cerrar la ficha de una parada, tus líneas se repintan con lo que ya hay (sin pedir nada al servidor)
  alCambiarAbierta: () => { favoritas.recalcularCerca(); lm.pintarMias(); } });
const tus = crearTusParadas({ estado, paradas, avisoBreve, etiquetaSalida, refrescoMs: REFRESCO_CERCA_MS, alSalidas: (id, d) => seguir.alSalidas(id, d),
  abrirVista, avisar: (...a) => favoritas.mostrarToast(...a), alCambiar: () => favoritos.pintar(), hayLineas: () => vl.favoritas.length > 0 });
const pilas = crearPilas({ paradas, tus, etiquetaSalida, htmlSalidas: htmlSalidasTus });
const { nuevoCluster, actualizarParadasPorZoom, pintarParadas, abrirParadaDe, abrirTarjeta, cerrarTarjeta, salidasDe, abrirParadaDelEnlace, abrirParada } = paradas;
Chincheta.iniciar({ estado, L, mapa, candidatos: paradas.candidatosToque });     // elegir un punto tocando el mapa (#349): las paradas compiten por el toque
const clusterBuses = nuevoCluster('dbus', ZOOM_DETALLE_BUSES, true).addTo(mapa);
// De cerca (zoom ≥ 15) los buses nunca se agrupan: van en una capa normal y se mueven fotograma a fotograma sin que la
// burbuja los quite y los vuelva a poner (renacían con el rumbo viejo y giraban sin control). De lejos, en la burbuja,
// se recolocan una vez por refresco (sin animar: cada movimiento los recrearía).
const capaBusesSueltos = L.layerGroup().addTo(mapa);
const busesSueltos = () => mapa.getZoom() >= ZOOM_DETALLE_BUSES;
const grupoBuses = () => (busesSueltos() ? capaBusesSueltos : clusterBuses);
mapa.on('zoomend', () => {
  const sueltos = busesSueltos();
  if (sueltos === estado.busesSueltos) return;
  estado.busesSueltos = sueltos;
  const marcadores = [...estado.marcadores.values()].map((m) => m.marker);
  if (sueltos) { clusterBuses.removeLayers(marcadores); marcadores.forEach((mk) => capaBusesSueltos.addLayer(mk)); }
  else { capaBusesSueltos.clearLayers(); clusterBuses.addLayers(marcadores); }
});
estado.busesSueltos = busesSueltos();

// Qué transportes se ven (lo que eligió al entrar), selector de líneas y bici; el dibujo vive en operadores.js y bici.js
const operadores = crearOperadores({ estado, mapa, vl, avisoBreve, fuera: { cambiarSeleccion, rutaVisible, actualizarParadasPorZoom, pintar: () => pintar(),
  pintarTrenes: () => pintarTrenes(), pintarBici: () => bici.pintarBici(), cargarLineas: () => cargarLineas(), cargarCercanas: (o) => cargarCercanas(o) } });
const { verGrupo, cambiarOperadores, pintarChips, cerrarMenuOperadores } = operadores;
const bici = crearBici({ estado, L, mapa, verGrupo, lineaFoco, abrirTarjeta });

/* ------------------------------------------------------------------ trenes (planificador) */
// Renfe con su GPS; Euskotren con su posición estimada (horario + retraso real), cada 30 s; el dibujo vive en trenes.js
const trenes = crearTrenes({ estado, L, mapa, GRUPOS, nuevoCluster, verGrupo, lineaFoco: () => lineaFoco(),
  vehiculoVisible, vehiculoEnMapa, colorLinea, abrirTarjeta,
  alCargar: () => {
    if (estado.datos) pintarLista(estado.datos.vehiculos.filter((v) => visible(v.linea) && vehiculoEnMapa('dbus', v.linea, v.viaje_id)));
    pintarTramos();
  } });
const { cargarTrenes, pintarTrenes } = trenes;

// Las paradas de todos los operadores (carga.js, #140: si fallan, reintento con espera creciente y tope); al llegar se repinta lo que depende de ellas
const paradasPlan = crearParadasPlan({ estado, alFallar: () => cerca.alCambiarParadas(),
  alCargar: () => { pintarParadas(); pintarChips(); abrirParadaDelEnlace(); cerca.alCambiarParadas(); bienvenida.alCargarParadas(); } });
async function cargarTodasLasParadas() {
  await paradasPlan.cargar();
  cargarTrenes();
  setInterval(cargarTrenes, REFRESCO_TRENES_MS);
}


function enfocarBus(id) {
  const m = estado.marcadores.get(id);
  if (!m) return;
  if (window.innerWidth < 900) alternarHoja(false);
  mapa.setView(m.marker.getLatLng(), Math.max(mapa.getZoom(), 16));
  const el = m.marker.getElement()?.querySelector('.bus2');
  el?.classList.add('resaltado');
  setTimeout(() => el?.classList.remove('resaltado'), 2500);
  m.marker.openPopup();
}

/* ------------------------------------------------------------------ datos y autobuses */
// El pintado vive en buses.js, el movimiento por el recorrido en movimiento.js y la carga de /api/datos en datos.js;
// se enlazan con funciones (no importándose entre sí) porque cada uno necesita algo de los otros
const movimiento = crearMovimiento({ estado, alCargarRecorrido: () => buses.pintar(), alVolver: () => datos.refrescar() });
const buses = crearBuses({ estado, L, datos, movimiento, capas: { capaBuses, clusterBuses, capaBusesSueltos, grupoBuses },
  visible, vehiculoEnMapa, verGrupo, lineasMostradas: () => lineasMostradas(), GRUPOS, enfocarBus });   // lineasMostradas se declara más abajo
const { pintar, pintarLista, actualizarEdades } = buses;

/* ------------------------------------------------------------------ ubicación y paradas cercanas */
// La pestaña Cerca vive en cerca.js (Cerca: lista, marcas numeradas y salidas por parada)
const cerca = crearCerca({ estado, tus, L, mapa, paradas, verGrupo, avisoBreve, cargarFavoritas: () => cargarFavoritas(), pintarLista, visible,
  etiquetaSalida, refrescoMs: REFRESCO_CERCA_MS, alSalidas: (id, d) => seguir.alSalidas(id, d), abrirVista, hayFavoritos: () => tus.lista().length + vl.favoritas.length > 0,
  recargarParadas: () => paradasPlan.cargar() });
const { marcarYo, cargarCercanas } = cerca;


// Favoritas y Tus líneas (favoritas.js), la pestaña Líneas con su ficha (lineas.js) y los horarios (horarios.js)
const horarios = crearHorarios({ vl });
const favoritas = crearFavoritas({ estado, L, mapa, vl, lm, fuera: { pintar, pintarTrenes, abrirVista, abrirParadaDe,
  abrirLinea: (o, l) => lineas.abrirLinea(o, l), repintarFavoritos: (o) => favoritos.pintar(o), hayParadas: () => tus.lista().length > 0, alCargar: () => lineas.refrescarCerca() } });
const { cargarFavoritas, importarFavoritas } = favoritas;
const favoritos = crearFavoritos({ vl, tus, favoritas, abrirVista });      // la pestaña Favoritos: paradas y líneas guardadas
const lineas = crearLineas({ estado, L, vl, lm, favoritas, horarios, verGrupo, fuera: { abrirVista, abrirEstacionBici: bici.abrirEstacionBici,
  htmlEstacionesBici: bici.htmlEstacionesBici, hayEstacionesBici: bici.hayEstaciones, cargarEstacionesBici: bici.cargarEstacionesBici } });
const { cargarLineas, cargarAvisos } = lineas;


const GIPUZKOA = L.latLngBounds([42.9, -2.65], [43.45, -1.7]);   // = FONDO_ZONA de fondo.sh: lo que cubre el fondo
// Fuera de este recuadro el fondo está en blanco y parecía que el mapa no cargaba: no se puede salir arrastrando ni
// alejarse tanto que se vea el borde (el zoom mínimo es el que deja la pantalla entera dentro del recuadro)
// Con un viaje en el mapa (planifica.js, `estado.viajeEnMapa`), `estado.minZoomViaje` deja alejar más para que quepan la salida y el destino
function limitarAlFondo() {
  const antes = mapa.options.minZoom;
  estado.minZoomFondo = Math.max(ZOOM_MIN_VIAJE, mapa.getBoundsZoom(GIPUZKOA, true));
  if (!estado.viajeEnMapa) mapa.setMinZoom(estado.minZoomFondo);
  else {
    // Con un viaje, solo el límite (también si cabe sin alejar más): setMinZoom acercaría con animación si el zoom actual queda
    // por debajo, y al acabar Leaflet desharía el encuadre del viaje (que planifica.js hace justo después, sin animar)
    mapa.options.minZoom = Math.max(ZOOM_MIN_VIAJE, Math.min(estado.minZoomFondo, estado.minZoomViaje ?? estado.minZoomFondo));
    mapa.fire('zoomlevelschange');
  }
  if (antes != null && mapa.options.minZoom !== antes) rehacerRejillas();
}
mapa.options.maxBoundsViscosity = 1;
mapa.setMaxBounds(GIPUZKOA);
limitarAlFondo();
mapa.on('resize', limitarAlFondo);
// Tocar el mapa pliega la lista de tus líneas (desplegada tapa media pantalla)
mapa.on('click', () => cerrarMenuOperadores());
const trazados = crearTrazados({ estado, L, mapa, params, visible, rutaVisible, avisoBreve, fuera: { pintarParadas, cargarTodasLasParadas } });
const bienvenida = crearBienvenida({ estado, L, mapa, zona: GIPUZKOA, verGrupo, ajustarVista: trazados.ajustarVista, cambiarOperadores });
if (!estado.visibles && !params.get('parada') && !params.get('info')) bienvenida.abrirBienvenida();     // #282: en cuanto hay página; #316: no tapa ?info=
const hoja = crearHoja({ estado, mapa, vl, visible, pintarLista, cerrarTarjeta, fuera: { cargarCercanas, cargarLineas, refrescarCerca: () => lineas.refrescarCerca(), alAbrirFavoritos: () => favoritos.alAbrir(), cerrarSeguir: () => seguir.cerrar({ hoja: false, vista: false }), alSubirHoja: () => seguir.cerrar({ hoja: false }) } });
// «Seguir este bus» desde una fila de salida (seguir.js): usa la hoja, el mapa y la ficha de la línea, que se crean antes
const seguir = crearSeguir({ estado, mapa, capas: [estado.capaCerca, lm.capaMias], fuera: {
  alternarHoja, abrirVista, abrirParadaDe, abrirLinea: (o, l) => lineas.abrirLinea(o, l),
  repintar: () => { pintar(); pintarTrenes(); pintarTramos(); }, reloj: () => datos.relojAhora() } });
seguir.iniciar();


/* ------------------------------------------------------------------ arranque */
// La última vista del mapa se recuerda (al volver, el mapa está donde lo dejaste)
(() => {
  const v = leerLS('plataforma.mapa.vista', null, localStorage);
  if (v && Number.isFinite(v.lat) && Number.isFinite(v.lon) && !params.get('parada') && !params.get('yo')) {
    mapa.setView([v.lat, v.lon], v.z); estado.vistaRestaurada = true;
  }
  let t;
  mapa.on('moveend', () => { clearTimeout(t); t = setTimeout(() => { const c = mapa.getCenter();
    localStorage.setItem('plataforma.mapa.vista', JSON.stringify({ lat: +c.lat.toFixed(5), lon: +c.lng.toFixed(5), z: mapa.getZoom() })); }, 800); });
})();
iniciarBarra();               // Q30: la barra de pestañas de escritorio reparte el sitio con la marca y los controles
const importando = new URLSearchParams(location.search).has('favoritas');      // el aviso de importar no pisa el aviso único: este espera al próximo arranque
importarFavoritas();
favoritos.avisoUnico(importando);             // quien ya tenía guardados: «ahora están en Favoritos», una sola vez
cargarFavoritas();
lm.pintarCompletas();               // líneas que dejaste en «recorrido completo»
setInterval(cargarFavoritas, REFRESCO_FAV_MS);
cargarAvisos();
setInterval(cargarAvisos, REFRESCO_AVISOS_MS);
cerca.arrancar();                   // origen.js: escucha el GPS solo si el permiso ya está concedido (#349)
lm.ajustarParadasVisibles();
(async function iniciar() {
  try {
    const r = await fetch('/api/rutas');
    if (!r.ok) throw new Error(`HTTP ${r.status}`);
    estado.rutas = await r.json();
  } catch { estado.rutas = []; }
  await datos.refrescar().finally(() => avisarListo('datos'));     // #545: la G se va con el fondo y la primera lectura
  cargarFavoritas();
  pintarChips();
  trazados.cargarTrazados();
  setInterval(datos.refrescar, REFRESCO_MS);
  setInterval(actualizarEdades, 1000);
  if (params.get('tab') === 'cerca') { cambiarTab('cerca'); alternarHoja(true); }
  const demo = params.get('yo');                 // ?yo=lat,lon para enseñar la maqueta con un punto fijo
  if (demo) {
    const [la, lo] = demo.split(',').map(Number);
    // Hace de ubicación (para probar sin https, donde el navegador no la da)
    if (Number.isFinite(la) && Number.isFinite(lo)) { marcarYo(la, lo, true); if (!estado.tramoEncuadrado) centrarEnVisible(mapa, [la, lo], { zoom: 15, animar: false }); cargarFavoritas(); }
  }
})();

/* ------------------------------------------------------------------ información e idioma */
// #400: cambiar de idioma ya no recarga (i18n.js): cada vista vuelve a pintar lo suyo con lo que ya tiene. La ubicación, la pestaña,
// lo abierto y el encuadre siguen como estaban; la ficha de parada se vuelve a abrir sin mover el mapa
globalThis.addEventListener('garaiz:idioma', () => {
  pintarChips(); pintar(); pintarTrenes(); lm.pintarMias(); seguir.pintar(); botonUbicacion.repintar(); lineas.repintar(); favoritos.pintar({ pedir: false });
  if (estado.datos) pintarLista(estado.datos.vehiculos.filter((v) => visible(v.linea)));
  if (document.body.dataset.vista === 'cerca') cargarCercanas(false);
  const ids = estado.paradaAbierta?.ids.join(), c = mapa.getCenter(), z = mapa.getZoom();       // una estación son varios andenes
  const p = ids && ((estado.estaciones || []).find((x) => (x.ids || [x.id]).join() === ids) || estado.todas.find((x) => x.id === ids));
  if (p) { abrirParadaDe(p); mapa.setView(c, z, { animate: false }); }
});
// Información: cuarta pestaña de la barra (también desde los créditos); «ES ▾» en la cabecera y la fila de idiomas cambian el idioma
iniciarInformacion({ abrirVista });
bici.iniciar();
// #546: pantalla propia si el servidor no responde (sw.js); no en localhost (humo, desarrollo y Capacitor, que lleva la app dentro)
if (globalThis.isSecureContext && !/^(localhost|127\.0\.0\.1|\[::1\])$/.test(location.hostname)) globalThis.navigator?.serviceWorker?.register('sw.js').catch(() => {});

// app.js es un módulo: lo que usa planifica.js (otro módulo, sin importar este) se publica aquí
Object.assign(window, { mapa, estado, cambiarTab, alternarHoja, limitarAlFondo, Chincheta, cerca, ponerHoja: (pos) => hoja.ponerPos(pos),
  pedirUbicacion: (quien) => botonUbicacion.pedir(quien) });
