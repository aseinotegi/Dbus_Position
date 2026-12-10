/* Maqueta del mapa de buses. Solo consulta el servidor local (/api/*), nunca Moveuskadi.
   - Filtro: una fila de chips («Todas», favoritas ★, «+ Líneas») + selector completo con buscador.
   - Cada bus es un pequeño autobús orientado según su sentido de marcha, con el número dentro.
   - «Paradas cerca de ti»: ubicación del móvil → paradas cercanas, próximos pasos y dónde va el bus. */
import { esc, color, metros, leerLS } from './util.js';
import { REFRESCO_MS, REFRESCO_CERCA_MS, crearEstado } from './estado.js';
import { crearMapa } from './mapa.js';
import { iniciarInformacion } from './informacion.js';
import { crearDatos } from './datos.js';
import { crearMovimiento } from './movimiento.js';
import { crearBuses } from './buses.js';
import { GRUPOS, GLIFO, crearParadas } from './paradas.js';
import { crearTrenes, REFRESCO_TRENES_MS } from './trenes.js';
import { crearCerca } from './cerca.js';
import { etiquetaSalida, textoDistancia, colorLinea, htmlAvisosTarjeta, avisosDeParada } from './salidas.js';
import { crearLineasMapa } from './lineasmapa.js';
import { crearFavoritas, REFRESCO_FAV_MS } from './favoritas.js';
import { crearHorarios } from './horarios.js';
import { crearLineas, REFRESCO_AVISOS_MS } from './lineas.js';

const CLAVE_FAV = 'mapa-buses.favoritas';
const ESTRELLA = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 2.8l2.8 5.9 6.4.8-4.7 4.4 1.2 6.4L12 17.2l-5.7 3.1 1.2-6.4-4.7-4.4 6.4-.8z"/></svg>';

const $ = (s) => document.querySelector(s);

const params = new URLSearchParams(location.search);
// En Mapa no hay hoja con el recuento de vehículos (dato interno): solo con ?diag=1
document.body.dataset.vista = 'mapa';
document.body.classList.toggle('diag', params.has('diag'));
const estado = crearEstado(params, L, localStorage);

/* ------------------------------------------------------------------ mapa */
const mapa = crearMapa(L, params, { abrirVista });
const capaBuses = L.layerGroup().addTo(mapa);
const ZOOM_DETALLE_PARADAS = 16, ZOOM_DETALLE_BUSES = 15;

// Tus líneas en el mapa (lineasmapa.js) se crea la primera: lo que se ve depende de ella. Pide al resto con funciones
// porque todos se crean después. `vl` es el estado de la pestaña Líneas (y tus favoritas), que comparten tres piezas.
const vl = {
  listas: {}, detalle: null, sentido: 0, filtro: '',           // listas: {grupo: [líneas]}, de los transportes activos
  horarios: {}, dia: null, dias: null, paradaHorario: null,   // horarios de otro día: caché por línea y fecha (null = hoy)
  favoritas: leerLS('plataforma.favoritas', [], localStorage) || [],
};
const lm = crearLineasMapa({ estado, L, mapa, vl, zoomDetalleParadas: ZOOM_DETALLE_PARADAS, fuera: {
  actualizarParadasPorZoom: () => actualizarParadasPorZoom(), pintarBici: () => pintarBici(), pintar: () => pintar(), pintarTrenes: () => pintarTrenes(),
  cargarFavoritas: () => cargarFavoritas(), abrirParadaDe: (p) => abrirParadaDe(p), abrirVista } });
const { lineaFoco, lineasMostradas, vehiculoVisible, vehiculoEnMapa, pintarTramos } = lm;
// Los números de Cerca solo en la pestaña Cerca (al volver a Mapa se quedaban): ver abrirVista

$('#btn-mas').onclick = () => mapa.zoomIn();
$('#btn-menos').onclick = () => mapa.zoomOut();
// ⌖ solo te centra en el mapa (la ubicación se pide al empezar; si no la hay, se vuelve a pedir una vez)
$('#btn-ubicacion').onclick = () => {
  if (estado.yo) mapa.setView([estado.yo.lat, estado.yo.lon], Math.max(mapa.getZoom(), 16));
  else if (estado.ubicacionDenegada) avisoBreve(t('Ubicación desactivada: actívala en el navegador para centrar el mapa en ti.'));
  else { avisoBreve(t('Buscando tu ubicación…')); pedirUbicacion(true); }
};
// Aviso que desaparece solo (sin botones: no tapa el mapa)
function avisoBreve(t) {
  const el = $('#aviso-breve');
  el.textContent = t;
  el.hidden = false;
  clearTimeout(avisoBreve.t);
  avisoBreve.t = setTimeout(() => { el.hidden = true; }, 4000);
}

/* ------------------------------------------------------------------ tiempo */
const datos = crearDatos({ estado, alRefrescar: () => { buses.pintar(); pintarChips(); pintarTramos(); } });   // pintarTramos: el bus que viene a tu parada se ha movido (su recorrido se acorta)
const { hace } = datos;

/* ------------------------------------------------------------------ selección de líneas */
const lineasGps = () => estado.datos?.lineas || estado.rutas.filter((r) => r.gps).map((r) => r.linea);
// Con líneas propias (favoritas o abiertas desde Líneas) solo se ven sus autobuses: lo que hace la 5 no interesa
const visible = (l) => verGrupo('dbus') && (estado.seleccion.size ? estado.seleccion.has(l)
  : lineasMostradas().length ? vehiculoVisible('dbus', l) : lineasGps().includes(l));
// El recorrido se dibuja solo de las líneas elegidas: con todas a la vez el mapa se satura
const rutaVisible = (l) => estado.seleccion.size > 0 && visible(l);
const lineasActivas = () => (estado.seleccion.size ? [...estado.seleccion] : lineasGps());

function cambiarSeleccion(nueva) {
  estado.seleccion = new Set(nueva);
  const url = new URL(location);
  if (estado.seleccion.size) url.searchParams.set('lineas', [...estado.seleccion].join(','));
  else url.searchParams.delete('lineas');
  history.replaceState(null, '', url);
  for (const [l, capa] of Object.entries(estado.capasLinea)) (rutaVisible(l) ? capa.addTo(mapa) : capa.remove());
  pintarParadas();
  pintarChips();
  pintar();
  ajustarVista();
  if (estado.yo) cargarCercanas();
}
function alternarLinea(l) {
  const s = new Set(estado.seleccion);
  s.has(l) ? s.delete(l) : s.add(l);
  cambiarSeleccion(s);
}
function alternarFavorita(l) {
  const i = estado.favoritas.indexOf(l);
  i >= 0 ? estado.favoritas.splice(i, 1) : estado.favoritas.push(l);
  localStorage.setItem(CLAVE_FAV, JSON.stringify(estado.favoritas));
  pintarChips();
  pintarRejilla();
}

// La fila de arriba cambia de operador con un toque; con Dbus activo, «Líneas» abre su selector
// Operadores: ya no en una fila arriba (se cortaba y quitaba mapa), sino en un menú que abre el botón de capas
function pintarChips() {
  const cont = $('#chips');
  cont.innerHTML = Object.entries(GRUPOS).map(([g, info]) => `<button class="chip operador" data-grupo="${g}"
      aria-pressed="${verGrupo(g)}" style="--c:${info.color}"><span class="muestra icono-parada g-${g}"><span class="ip"></span></span>
      <span class="op-texto"><b>${esc(t(info.nombre))}</b><small>${esc(t(info.detalle))}</small></span><span class="op-marca" aria-hidden="true">${verGrupo(g) ? '✓' : ''}</span></button>`).join('');
  // En la cabecera: un punto de color por transporte activo y qué se ve («Todos», «Dbus», «3 de 5»)
  const activos = Object.keys(GRUPOS).filter(verGrupo), total = Object.keys(GRUPOS).length;
  $('#operadores-puntos').innerHTML = activos.map((g) => `<i style="background:${GRUPOS[g].color}"></i>`).join('');
  $('#operadores-texto').textContent = activos.length === total ? t('Todos') : activos.length === 1 ? t(GRUPOS[activos[0]].nombre)
    : activos.length ? `${activos.length}/${total}` : t('Ninguno');
  $('#btn-operadores').setAttribute('aria-label', t('Transportes en el mapa: {lista}', { lista: activos.map((g) => t(GRUPOS[g].nombre)).join(', ') || t('ninguno') }));
  cont.querySelectorAll('.chip').forEach((b) => b.addEventListener('click', () => {
    if (b.dataset.accion === 'mas') return abrirSelector();
    const actuales = new Set(estado.visibles || Object.keys(GRUPOS));
    if (actuales.has(b.dataset.grupo) && actuales.size === 1) return avisoBreve(t('Deja al menos un transporte en el mapa.'));
    actuales.has(b.dataset.grupo) ? actuales.delete(b.dataset.grupo) : actuales.add(b.dataset.grupo);
    cambiarOperadores(actuales);
  }));
}

$('#btn-operadores').addEventListener('click', (e) => {
  e.stopPropagation();
  const m = $('#menu-operadores'), abrir = m.hidden;
  m.hidden = !abrir;
  $('#btn-operadores').setAttribute('aria-expanded', String(abrir));
});
const cerrarMenuOperadores = () => { $('#menu-operadores').hidden = true; $('#btn-operadores').setAttribute('aria-expanded', 'false'); };
document.addEventListener('keydown', (e) => { if (e.key === 'Escape') cerrarMenuOperadores(); });
// Tocar fuera del recuadro lo cierra (en el móvil no hay que volver a pulsar el selector). Ese toque solo cierra: no
// abre por accidente la parada o la línea que hubiera debajo. Arrastrar el mapa sigue funcionando.
document.addEventListener('click', (e) => {
  if ($('#menu-operadores').hidden || e.target.closest('#menu-operadores, #btn-operadores')) return;
  cerrarMenuOperadores();
  e.preventDefault();
  e.stopPropagation();
}, true);

/* ------------------------------------------------------------------ selector completo */
function abrirSelector() {
  $('#velo').hidden = false;
  $('#selector').hidden = false;
  $('#buscador').value = '';
  pintarRejilla();
  setTimeout(() => $('#buscador').focus(), 50);
}
function cerrarSelector() { $('#velo').hidden = true; $('#selector').hidden = true; }
$('#abrir-favoritas').onclick = abrirSelector;
$('#cerrar-selector').onclick = cerrarSelector;
$('#velo').onclick = cerrarSelector;
document.addEventListener('keydown', (e) => { if (e.key === 'Escape') cerrarSelector(); });
$('#buscador').addEventListener('input', pintarRejilla);
$('#ver-todas').onclick = () => { cambiarSeleccion([]); cerrarSelector(); };

function pintarRejilla() {
  const q = $('#buscador').value.trim().toLowerCase();
  const filas = estado.rutas.filter((r) => !q || r.linea.toLowerCase().startsWith(q) || r.nombre.toLowerCase().includes(q));
  filas.sort((a, b) => (b.gps - a.gps) || (estado.favoritas.includes(b.linea) - estado.favoritas.includes(a.linea)));
  $('#rejilla').innerHTML = filas.map((r) => {
    const fav = estado.favoritas.includes(r.linea);
    return `<li class="${r.gps ? '' : 'sin-gps'}" aria-selected="${estado.seleccion.has(r.linea)}" data-linea="${esc(r.linea)}">
      <button class="num" style="--c:${color(r.linea)}" ${r.gps ? '' : 'disabled'} aria-label="Ver línea ${esc(r.linea)}">${esc(r.linea)}</button>
      <span class="nombre">${esc(r.nombre || 'Línea ' + r.linea)}<small>${r.gps ? 'Posición GPS disponible' : 'Sin GPS en este piloto'}</small></span>
      <button class="estrella" aria-pressed="${fav}" aria-label="${fav ? 'Quitar de' : 'Añadir a'} mis líneas" ${r.gps ? '' : 'disabled'}>${ESTRELLA}</button>
    </li>`;
  }).join('') || '<li>No hay líneas que coincidan.</li>';
  $('#rejilla').querySelectorAll('li[data-linea]').forEach((li) => {
    if (li.classList.contains('sin-gps')) return;
    const l = li.dataset.linea;
    const ver = () => { cambiarSeleccion([l]); cerrarSelector(); };
    li.querySelector('.num').onclick = ver;
    li.querySelector('.nombre').onclick = ver;
    li.querySelector('.estrella').onclick = () => alternarFavorita(l);
  });
}

/* ------------------------------------------------------------------ recorridos y paradas */
function ajustarVista() {
  if (window.vistaPlan && window.vistaPlan()) return;     // hay un viaje dibujado: se queda centrado en él
  const limites = L.latLngBounds([]);
  Object.entries(estado.capasLinea).filter(([l]) => visible(l))
    .forEach(([, c]) => c.eachLayer((x) => (x.getBounds ? limites.extend(x.getBounds()) : null)));
  if (!limites.isValid()) estado.marcadores.forEach((m) => visible(m.v?.linea) && limites.extend(m.marker.getLatLng()));
  mapa.invalidateSize();
  if (limites.isValid()) mapa.fitBounds(limites, { paddingTopLeft: [10, 60], paddingBottomRight: [70, 90] });
}

// Los recorridos de Dbus son una parte de la carga, no la puerta de las demás: si /api/lineas falla (red, 429, 503) se
// avisa, se reintenta con espera creciente y el resto (paradas de otros operadores, trenes, enlace ?parada=,
// bienvenida) sigue su curso.
mapa.on('dragstart', () => { estado.mapaTocado = true; });
for (const ev of ['wheel', 'touchstart', 'dblclick']) mapa.getContainer().addEventListener(ev, () => { estado.mapaTocado = true; }, { passive: true });
const ESPERA_TRAZADOS_MS = [5000, 15000, 45000, 120000];
async function cargarTrazados(intento = 0) {
  const ok = await pintarTrazados(intento === 0);
  if (!ok) {
    avisoBreve(t('No se pudieron cargar los recorridos. Reintentando…'));
    setTimeout(() => cargarTrazados(intento + 1), ESPERA_TRAZADOS_MS[Math.min(intento, ESPERA_TRAZADOS_MS.length - 1)]);
  }
  if (intento === 0) await cargarTodasLasParadas();
}

// Las capas se construyen aparte y solo pasan al mapa y a `estado` cuando todo ha ido bien: un fallo a mitad (datos
// raros) no deja líneas a medias, y el reintento no las duplica.
async function pintarTrazados(primera) {
  try {
    const r = await fetch('/api/lineas');
    if (!r.ok) throw new Error(`HTTP ${r.status}`);
    const gj = await r.json();
    const porLinea = {}, capas = {}, paradas = {};
    for (const f of gj.features) (porLinea[f.properties.linea] ||= []).push(f);
    for (const [linea, feats] of Object.entries(porLinea)) {
      const c = color(linea);
      paradas[linea] = feats.filter((f) => f.properties.tipo === 'parada').map((f) => ({
        id: f.properties.stop_id, nombre: f.properties.nombre,
        lat: f.geometry.coordinates[1], lon: f.geometry.coordinates[0] }));
      capas[linea] = L.geoJSON({ type: 'FeatureCollection', features: feats }, {
        filter: (f) => f.properties.tipo !== 'parada',
        style: (f) => ({ color: c, weight: f.properties.principal ? 5 : 2, opacity: f.properties.principal ? 0.45 : 0.3,
          dashArray: f.properties.principal ? null : '4 6' }),
        onEachFeature: (f, layer) => {
          const p = f.properties;
          layer.bindTooltip(`L${esc(p.linea)} → ${esc(p.destino)}${p.principal ? '' : ' (variante)'}`, { sticky: true });
        },
      });
    }
    Object.values(estado.capasLinea).forEach((c) => c.remove());
    Object.assign(estado.paradasLinea, paradas);
    for (const [linea, c] of Object.entries(capas)) {
      estado.capasLinea[linea] = c;
      if (rutaVisible(linea)) c.addTo(mapa);
    }
    pintarParadas();
    // Con ubicación o con un enlace a una parada (?parada=), se respeta ese encuadre; un reintento tardío tampoco
    // mueve un mapa que la persona ya ha movido
    if (!estado.yo && !params.get('parada') && !estado.vistaRestaurada && (primera || !estado.mapaTocado)) ajustarVista();
    return true;
  } catch (e) { console.warn('Sin recorridos', e); return false; }
}

/* ------------------------------------------------------------------ operadores, paradas y clustering */
const paradas = crearParadas({ estado, L, mapa, params, verGrupo: (g) => verGrupo(g), lineaFoco: () => lineaFoco(), lineasActivas: () => lineasActivas(),
  avisosParada: (ids, lineas) => avisosDeParada(estado.avisos, ids, lineas), htmlAvisosTarjeta, etiquetaSalida, enfocarBus: (id) => enfocarBus(id) });
const { nuevoCluster, actualizarParadasPorZoom, pintarParadas, abrirParadaDe, abrirTarjeta, cerrarTarjeta, salidasDe, abrirParadaDelEnlace, abrirParada } = paradas;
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

// Qué operadores se ven: lo que eligió al entrar (localStorage); null = aún no ha elegido
estado.visibles = (() => {
  try {
    const v = JSON.parse(localStorage.getItem('mapa.operadores'));
    if (!Array.isArray(v) || !v.length) return null;                 // vacío (de antes): todos
    const antes = ['dbus', 'lurraldebus', 'euskotren', 'renfe', 'urbano'];
    if (!v.includes('bici') && antes.every((g) => v.includes(g))) v.push('bici');   // lo veía todo: también la bici
    return new Set(v);
  }
  catch { return null; }
})();
const verGrupo = (g) => !estado.visibles || estado.visibles.has(g);

function cambiarOperadores(nuevos) {
  estado.visibles = new Set(nuevos);
  localStorage.setItem('mapa.operadores', JSON.stringify([...estado.visibles]));
  actualizarParadasPorZoom();
  for (const [l, capa] of Object.entries(estado.capasLinea)) (rutaVisible(l) ? capa.addTo(mapa) : capa.remove());
  pintarChips();
  pintar();
  pintarTrenes();
  pintarBici();
  if (document.body.dataset.vista === 'lineas' && !vl.detalle) cargarLineas();      // Líneas obedece al selector
  if (document.body.dataset.vista === 'cerca' && estado.yo) cargarCercanas(false);   // la lista respeta los operadores
}

/* ------------------------------------------------------------------ trenes (planificador) */
// Renfe con su GPS; Euskotren con su posición estimada (horario + retraso real), cada 30 s; el dibujo vive en trenes.js
const trenes = crearTrenes({ estado, L, mapa, GRUPOS, nuevoCluster, verGrupo, lineaFoco: () => lineaFoco(),
  vehiculoVisible, vehiculoEnMapa, colorLinea, abrirTarjeta,
  alCargar: () => {
    if (estado.datos) pintarLista(estado.datos.vehiculos.filter((v) => visible(v.linea) && vehiculoEnMapa('dbus', v.linea, v.viaje_id)));
    pintarTramos();
  } });
const { cargarTrenes, pintarTrenes } = trenes;

async function cargarTodasLasParadas() {
  try {
    const r = await fetch('/api/plan/paradas');
    if (!r.ok) throw new Error(`HTTP ${r.status}`);
    const d = await r.json();
    estado.todas = d.paradas.map(([id, nombre, municipio, lat, lon, grupo, tipo]) => ({ id, nombre, municipio, lat, lon, grupo, tipo }));
  } catch (e) {
    console.warn('Sin las paradas de los demás operadores', e);
  }
  pintarParadas();
  pintarChips();
  abrirParadaDelEnlace();
  cargarTrenes();
  setInterval(cargarTrenes, REFRESCO_TRENES_MS);
  if (!estado.visibles && !params.get('parada')) abrirBienvenida();
}

/* ------------------------------------------------------------------ bienvenida: una pregunta */
function abrirBienvenida() {
  const elegidos = new Set();
  const caja = $('#bienvenida-opciones');
  caja.innerHTML = Object.entries(GRUPOS).map(([g, info]) => `<button class="opcion" data-grupo="${g}" aria-pressed="false">
      <span class="muestra icono-parada g-${g} t-${g === 'renfe' || g === 'euskotren' ? 'tren' : 'bus'}"><span class="ip">${g === 'bici' ? GLIFO.bici : g === 'renfe' || g === 'euskotren' ? GLIFO.tren : GLIFO.bus}</span></span>
      <span class="texto"><b>${esc(t(info.nombre))}</b><small>${esc(t(info.detalle))}</small></span></button>`).join('');
  caja.querySelectorAll('.opcion').forEach((b) => b.addEventListener('click', () => {
    const g = b.dataset.grupo;
    elegidos.has(g) ? elegidos.delete(g) : elegidos.add(g);
    b.setAttribute('aria-pressed', String(elegidos.has(g)));
    $('#bienvenida-ver').disabled = !elegidos.size;
  }));
  const terminar = (lista) => {
    $('#bienvenida').hidden = true;
    cambiarOperadores(lista);
    if (estado.yo && GIPUZKOA.contains([estado.yo.lat, estado.yo.lon])) mapa.setView([estado.yo.lat, estado.yo.lon], 15);
    else encuadrarElegidos();
  };
  $('#bienvenida-ver').onclick = () => terminar([...elegidos]);
  $('#bienvenida-todo').onclick = () => terminar(Object.keys(GRUPOS));
  $('#bienvenida').hidden = false;
  caja.querySelector('.opcion')?.focus();
}

// Con Dbus, Donostia; sin Dbus, la zona de las paradas de lo elegido
function encuadrarElegidos() {
  if (verGrupo('dbus')) return ajustarVista();
  const lim = L.latLngBounds(estado.todas.filter((p) => verGrupo(p.grupo)).map((p) => [p.lat, p.lon]));
  if (lim.isValid()) mapa.fitBounds(lim, { padding: [20, 20] });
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
const cerca = crearCerca({ estado, L, mapa, paradas, verGrupo, avisoBreve, cargarFavoritas: () => cargarFavoritas(), pintarLista, visible,
  etiquetaSalida, refrescoMs: REFRESCO_CERCA_MS });
const { pedirUbicacion, avisoCerca, marcarYo, cargarCercanas } = cerca;

/* ------------------------------------------------------------------ hoja y pestañas */
function alternarHoja(abrir) {
  const h = $('#hoja-buses');
  const nueva = abrir ?? h.dataset.abierta !== 'true';
  h.dataset.abierta = String(nueva);
  $('#hoja-asa').setAttribute('aria-expanded', String(nueva));
  $('#hoja-boton').textContent = t(nueva ? 'Ver mapa ▾' : 'Ver lista ▴');
}
// Tocar la cabecera abre o cierra; arrastrarla hacia abajo o hacia arriba, también. El arrastre no llega al navegador
// (con «touch-action: none»), que antes lo tomaba por «tirar para recargar» y recargaba la página.
(() => {
  const asa = $('#hoja-asa');
  let y0 = null, arrastrado = false;
  asa.addEventListener('pointerdown', (e) => { y0 = e.clientY; arrastrado = false; });
  asa.addEventListener('pointermove', (e) => { if (y0 != null && Math.abs(e.clientY - y0) > 12) arrastrado = true; });
  asa.addEventListener('pointerup', (e) => {
    if (y0 == null) return;
    const dy = e.clientY - y0;
    y0 = null;
    if (arrastrado && Math.abs(dy) > 30) alternarHoja(dy < 0);
  });
  asa.addEventListener('click', () => { if (!arrastrado) alternarHoja(); arrastrado = false; });
})();

function cambiarTab(tab) {
  estado.tab = tab;
  document.querySelectorAll('.pestanas-hoja button').forEach((b) => b.setAttribute('aria-selected', String(b.dataset.tab === tab)));
  $('#panel-cerca').hidden = tab !== 'cerca';
  $('#panel-planifica').hidden = tab !== 'planifica';
  $('#hoja-buses').classList.toggle('planificando', tab === 'planifica');
  $('#lista').hidden = tab !== 'buses';
  if (tab !== 'planifica' && window.limpiarPlan) window.limpiarPlan();
  if (estado.datos) pintarLista(estado.datos.vehiculos.filter((v) => visible(v.linea)));
}
document.querySelectorAll('.pestanas-hoja button').forEach((b) => b.addEventListener('click', () => cambiarTab(b.dataset.tab)));

/* ------------------------------------------------------------------ pestañas: Mapa · Líneas · Cerca */
function abrirVista(v) {
  document.body.dataset.vista = v;
  $('#vista-info').hidden = v !== 'info';
  if (v === 'cerca') estado.capaCerca.addTo(mapa); else estado.capaCerca.remove();
  document.querySelectorAll('.pestana-app').forEach((b) => (b.dataset.vista === v ? b.setAttribute('aria-current', 'page') : b.removeAttribute('aria-current')));
  $('#vista-lineas').hidden = v !== 'lineas';
  cerrarTarjeta();
  if (v === 'cerca') {
    cambiarTab('cerca'); alternarHoja(true);
    // Sin botón «Usar mi ubicación»: se pidió al empezar; si se denegó, solo una nota
    if (estado.yo) cargarCercanas(true);
    else avisoCerca(t('Activa la ubicación en el navegador para ver las paradas cercanas.'));
  }   // abierta y con la lista, sin pulsar nada
  else if (v === 'mapa') { cambiarTab('buses'); alternarHoja(false); }
  else if (v === 'lineas') {
    alternarHoja(false);
    if (!vl.detalle) cargarLineas();
  }
}
document.querySelectorAll('.pestana-app').forEach((b) => b.addEventListener('click', () => abrirVista(b.dataset.vista)));

// Favoritas y Tus líneas (favoritas.js), la pestaña Líneas con su ficha (lineas.js) y los horarios (horarios.js)
const horarios = crearHorarios({ vl });
const favoritas = crearFavoritas({ estado, L, mapa, vl, lm, fuera: { pintar, pintarTrenes, abrirVista, abrirParadaDe,
  abrirLinea: (o, l) => lineas.abrirLinea(o, l), pintarListaLineas: () => lineas.pintarListaLineas() } });
const { cargarFavoritas, importarFavoritas } = favoritas;
const lineas = crearLineas({ estado, L, vl, lm, favoritas, horarios, verGrupo, fuera: { abrirVista, abrirEstacionBici: (id) => abrirEstacionBici(id),
  htmlEstacionesBici: (q) => htmlEstacionesBici(q), hayEstacionesBici: () => bici.estaciones.length, cargarEstacionesBici: () => cargarEstacionesBici() } });
const { cargarLineas, cargarAvisos } = lineas;


const GIPUZKOA = L.latLngBounds([42.9, -2.65], [43.45, -1.7]);   // = FONDO_ZONA de fondo.sh: lo que cubre el fondo
// Fuera de este recuadro el fondo está en blanco y parecía que el mapa no cargaba: no se puede salir arrastrando ni
// alejarse tanto que se vea el borde (el zoom mínimo es el que deja la pantalla entera dentro del recuadro)
function limitarAlFondo() {
  mapa.setMinZoom(Math.max(8, mapa.getBoundsZoom(GIPUZKOA, true)));
}
mapa.options.maxBoundsViscosity = 1;
mapa.setMaxBounds(GIPUZKOA);
limitarAlFondo();
mapa.on('resize', limitarAlFondo);
mapa.on('dragstart', () => { estado.mapaTocado = true; });
// Tocar el mapa pliega la lista de tus líneas (desplegada tapa media pantalla)
mapa.on('click', () => cerrarMenuOperadores());

// Ubicación desde el arranque (se da por concedida); el navegador solo la da en https o localhost
function seguirUbicacion() {
  if (!navigator.geolocation || !window.isSecureContext) return;
  navigator.geolocation.watchPosition((pos) => {
    if (estado.yo?.simulada) return;                       // un punto elegido a mano manda
    const antes = estado.yo;
    marcarYo(pos.coords.latitude, pos.coords.longitude, false);
    const aqui = L.latLng(estado.yo.lat, estado.yo.lon);
    if (!antes) { if (GIPUZKOA.contains(aqui) && !estado.tramoEncuadrado) mapa.setView(aqui, 15); cargarFavoritas(); }
    else if (aqui.distanceTo([antes.lat, antes.lon]) > 50) cargarFavoritas();
  }, () => { /* sin permiso: las píldoras piden la ubicación */ }, { enableHighAccuracy: true, maximumAge: 30000, timeout: 20000 });
}


// Bici en Líneas: sus estaciones con lo básico (eléctricas, mecánicas y anclajes libres), las más cercanas primero
function htmlEstacionesBici(q) {
  const yo = estado.yo ? L.latLng(estado.yo.lat, estado.yo.lon) : null;
  const lista = bici.estaciones.filter((s) => !q || s.nombre.toLowerCase().includes(q) || (s.direccion || '').toLowerCase().includes(q))
    .map((s) => ({ s, d: yo ? yo.distanceTo([s.lat, s.lon]) : null }))
    .sort((a, b) => (a.d ?? 0) - (b.d ?? 0) || a.s.nombre.localeCompare(b.s.nombre));
  if (!lista.length) return '';
  return `<h2 class="vl-titulo">${tn(lista.length, 'dBizi · 1 estación', 'dBizi · {n} estaciones')}</h2><ul class="vl-lista">${lista.map(({ s, d }) => `<li>
      <button class="vl-linea vl-bici" data-bici="${esc(s.id)}">
        <span class="bici-mini"><span class="seg e">${RAYO}<b>${s.electricas ?? 0}</b></span><span class="seg m">${GLIFO.bici}<b>${s.mecanicas ?? s.bicis}</b></span><span class="seg h"><i>P</i><b>${s.huecos}</b></span></span>
        <span class="vl-texto"><b>${esc(s.nombre)}</b>${d != null ? `<small>${textoDistancia(Math.round(d))}</small>` : ''}</span>
        <span class="vl-flecha" aria-hidden="true">›</span></button></li>`).join('')}</ul>`;
}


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
importarFavoritas();
cargarFavoritas();
lm.pintarCompletas();               // líneas que dejaste en «recorrido completo»
setInterval(cargarFavoritas, REFRESCO_FAV_MS);
cargarAvisos();
setInterval(cargarAvisos, REFRESCO_AVISOS_MS);
seguirUbicacion();
lm.ajustarParadasVisibles();
(async function iniciar() {
  try {
    const r = await fetch('/api/rutas');
    if (!r.ok) throw new Error(`HTTP ${r.status}`);
    estado.rutas = await r.json();
  } catch { estado.rutas = []; }
  await datos.refrescar();
  cargarFavoritas();
  pintarChips();
  cargarTrazados();
  setInterval(datos.refrescar, REFRESCO_MS);
  setInterval(actualizarEdades, 1000);
  if (params.get('tab') === 'cerca') { cambiarTab('cerca'); alternarHoja(true); }
  const demo = params.get('yo');                 // ?yo=lat,lon para enseñar la maqueta con un punto fijo
  if (demo) {
    const [la, lo] = demo.split(',').map(Number);
    // Hace de ubicación (para probar sin https, donde el navegador no la da)
    if (Number.isFinite(la) && Number.isFinite(lo)) { marcarYo(la, lo, true); if (!estado.tramoEncuadrado) mapa.setView([la, lo], 15); cargarFavoritas(); }
  }
})();

/* ------------------------------------------------------------------ bici: dBizi y bidegorris */
// Un transporte más. Al elegir «Bici»: los bidegorris de toda Gipuzkoa (OpenStreetMap, a cualquier zoom: el fondo
// solo los trae desde el 13) y, de cerca, las estaciones de dBizi con sus bicis y anclajes libres (GBFS, cada 30 s).
// Alquilar no se puede desde aquí: la tarjeta lleva a la app de dBizi (PBSC), la de las tiendas que enlaza dbizi.eus.
const ZOOM_BICI = 14, ZOOM_BICI_DETALLE = 16, REFRESCO_BICI_MS = 30000;   // de 14 a 15, compactas (no tapan las paradas)
const bici = { vias: null, cargandoVias: false, capaEstaciones: L.layerGroup(), estaciones: [], timer: null };
// La app es la de PBSC (la que enlaza dbizi.eus). En el móvil, su tienda; en el ordenador había un enlace a dbizi.eus y
// no se llegaba a PBSC: ahora se ofrecen las dos tiendas. El iPad se presenta como Mac: se reconoce por la pantalla táctil.
const TIENDAS_DBIZI = { ios: 'https://apps.apple.com/es/app/pbsc/id557237724',
  android: 'https://play.google.com/store/apps/details?id=pbsc.bikes' };
const SISTEMA = /iPhone|iPad|iPod/i.test(navigator.userAgent) || (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1) ? 'ios'
  : /Android/i.test(navigator.userAgent) ? 'android' : null;

async function cargarBidegorris() {
  if (bici.vias || bici.cargandoVias) return;
  bici.cargandoVias = true;
  try {
    const r = await fetch('/api/plan/bidegorris');
    if (!r.ok) throw new Error(String(r.status));
    const capa = await r.json();
    bici.vias = L.geoJSON(capa, { pane: 'bidegorris', interactive: false, renderer: L.canvas({ pane: 'bidegorris' }),
      style: (f) => ({ color: GRUPOS.bici.color, weight: 3, opacity: f.properties.segregado ? 0.9 : 0.65,
        dashArray: f.properties.segregado ? null : '4 6', lineCap: 'round', lineJoin: 'round' }) });
    bici.cargandoVias = false;
    pintarBici();
  } catch {                                  // aún generándose (503) o sin red: se reintenta en un minuto
    setTimeout(() => { bici.cargandoVias = false; if (verGrupo('bici')) cargarBidegorris(); }, 60000);
  }
}

// De un vistazo, lo que importa para coger y para dejar: eléctricas (verde, rayo), mecánicas (azul, bici) y anclajes
// libres (P). Debajo, la estación entera en proporción: verde, azul y gris para los huecos.
const RAYO = '<svg viewBox="0 0 24 24" aria-hidden="true" class="rayo"><path d="M13 2 4 14h6l-1 8 9-12h-6z"/></svg>';
function iconoBici(s, compacto) {
  const elec = s.electricas ?? 0, mec = s.mecanicas ?? Math.max(0, s.bicis - elec), huecos = s.huecos;
  const total = Math.max(1, elec + mec + huecos);
  const pe = Math.round(100 * elec / total), pm = Math.round(100 * (elec + mec) / total);
  if (compacto) {
    return L.divIcon({ className: `bici-estacion compacta${s.alquila ? '' : ' cerrada'}`, iconSize: [26, 26], iconAnchor: [13, 13],
      html: `<span class="bici-punto">${GLIFO.bici}<span class="barra" style="--pe:${pe}%;--pm:${pm}%"></span></span>` });
  }
  const html = `<span class="bici-chip">
      <span class="seg e${elec ? '' : ' cero'}">${RAYO}<b>${elec}</b></span><span class="seg m${mec ? '' : ' cero'}">${GLIFO.bici}<b>${mec}</b></span><span class="seg h${huecos ? '' : ' cero'}"><i>P</i><b>${huecos}</b></span>
      <span class="barra" style="--pe:${pe}%;--pm:${pm}%"></span></span>`;
  return L.divIcon({ className: `bici-estacion${s.alquila ? '' : ' cerrada'}${s.devuelve ? '' : ' sin-devolver'}`,
    iconSize: [104, 30], iconAnchor: [52, 15], html });
}

async function cargarEstacionesBici() {
  try {
    const r = await fetch('/api/plan/bici');
    if (!r.ok) return;
    bici.estaciones = (await r.json()).estaciones || [];
  } catch { return; }
  pintarEstacionesBici();
}
function pintarEstacionesBici() {
  bici.compacto = mapa.getZoom() < ZOOM_BICI_DETALLE;
  bici.capaEstaciones.clearLayers();
  for (const s of bici.estaciones) {
    L.marker([s.lat, s.lon], { icon: iconoBici(s, bici.compacto), pane: 'paradas',
      title: t('{nombre}: {b} bicis, {h} anclajes libres', { nombre: s.nombre, b: s.bicis, h: s.huecos }) })
      .on('click', (e) => { L.DomEvent.stop(e); abrirEstacionBici(s.id); }).addTo(bici.capaEstaciones);
  }
}

function htmlEstacionBici(s) {
  const plural = (n, uno, varios) => `<b>${n}</b> ${t(n === 1 ? uno : varios)}`;
  const tipos = s.electricas != null && s.bicis ? `<small><i class="punto-elec"></i>${t('{n} eléctricas', { n: s.electricas })} · <i class="punto-mec"></i>${t('{n} mecánicas', { n: s.mecanicas })}</small>` : '';
  return `<div class="parada-card bici-card"><h3><span>${esc(s.nombre)}<small class="nombre">dBizi${s.direccion ? ' · ' + esc(s.direccion) : ''}</small></span></h3>
    <ul class="bici-datos"><li>${plural(s.bicis, 'bici', 'bicis')}${tipos}</li><li>${plural(s.huecos, 'anclaje libre', 'anclajes libres')}${s.huecos ? '' : `<small>${t('Llena: no se puede dejar')}</small>`}</li></ul>
    ${s.devuelve ? '' : `<p class="sin-pasos">${t('Ahora no se pueden dejar bicis en esta estación.')}</p>`}
    ${s.alquila ? '' : `<p class="sin-pasos">${t('Ahora no se puede alquilar en esta estación.')}</p>`}
    ${SISTEMA ? `<a class="bici-app" href="${TIENDAS_DBIZI[SISTEMA]}" target="_blank" rel="noopener">${t('Alquilar en la app de dBizi ›')}</a>`
    : `<div class="bici-botones">
        <a class="bici-app" href="${TIENDAS_DBIZI.ios}" target="_blank" rel="noopener">${t('Alquilar · App Store')}</a>
        <a class="bici-app" href="${TIENDAS_DBIZI.android}" target="_blank" rel="noopener">${t('Alquilar · Google Play')}</a></div>`}
</div>`;
}
function abrirEstacionBici(id) {
  const s = bici.estaciones.find((x) => x.id === id);
  if (s) abrirTarjeta(L.latLng(s.lat, s.lon), async () => htmlEstacionBici(bici.estaciones.find((x) => x.id === id) || s));
}

function pintarBici() {
  const ver = verGrupo('bici') && !lineaFoco();             // con una línea elegida, sin bici
  if (ver) cargarBidegorris();
  if (bici.vias) (ver ? bici.vias.addTo(mapa) : bici.vias.remove());
  (ver && mapa.getZoom() >= ZOOM_BICI) ? bici.capaEstaciones.addTo(mapa) : bici.capaEstaciones.remove();
  if (bici.estaciones.length && bici.compacto !== (mapa.getZoom() < ZOOM_BICI_DETALLE)) pintarEstacionesBici();
  if (ver && !bici.timer) {
    cargarEstacionesBici();
    bici.timer = setInterval(() => { if (!document.hidden) cargarEstacionesBici(); }, REFRESCO_BICI_MS);
  } else if (!ver && bici.timer) { clearInterval(bici.timer); bici.timer = null; }
}
mapa.on('zoomend', pintarBici);
mapa.attributionControl.addAttribution(t('Bici: dBizi'));   // los bidegorris son de OpenStreetMap, ya acreditado
pintarBici();

/* ------------------------------------------------------------------ información e idioma */
// Información: cuarta pestaña de la barra (también desde los créditos); EU | ES | EN, arriba a la derecha, cambia el idioma
iniciarInformacion({ abrirVista });

// app.js es un módulo: lo que usa planifica.js (otro módulo, sin importar este) se publica aquí
Object.assign(window, { mapa, estado, cambiarTab, alternarHoja });
