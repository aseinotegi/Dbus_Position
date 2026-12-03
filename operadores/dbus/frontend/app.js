/* Maqueta del mapa de buses. Solo consulta el servidor local (/api/*), nunca Moveuskadi.
   - Filtro: una fila de chips («Todas», favoritas ★, «+ Líneas») + selector completo con buscador.
   - Cada bus es un pequeño autobús orientado según su sentido de marcha, con el número dentro.
   - «Paradas cerca de ti»: ubicación del móvil → paradas cercanas, próximos pasos y dónde va el bus. */
'use strict';

const HEX = { '8': '#d9480f', '9': '#1864ab', '29': '#2b8a3e' };
const PALETA = ['#c2185b', '#6a1b9a', '#00838f', '#ef6c00', '#5d4037', '#283593', '#558b2f', '#ad1457'];
const REFRESCO_MS = 15000;   // el GPS de Dbus llega cada ~2 min: no hace falta preguntar más a menudo
const REFRESCO_CERCA_MS = 20000;
const CLAVE_FAV = 'mapa-buses.favoritas';
const ESTRELLA = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 2.8l2.8 5.9 6.4.8-4.7 4.4 1.2 6.4L12 17.2l-5.7 3.1 1.2-6.4-4.7-4.4 6.4-.8z"/></svg>';
// Autobús visto desde arriba, apuntando al norte (se rota con el rumbo). Caja 46×46, centro (23,23).
const SVG_BUS = `<svg viewBox="0 0 46 46" aria-hidden="true">
  <path class="flecha" d="M23 1 L29 8 L17 8 Z"/>
  <rect class="carroceria" x="13" y="8" width="20" height="34" rx="5"/>
  <rect class="parabrisas" x="15.5" y="10" width="15" height="5" rx="2"/>
</svg>`;

const $ = (s) => document.querySelector(s);
const esc = (t) => String(t ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const color = (l) => HEX[l] || PALETA[[...String(l)].reduce((a, c) => a + c.charCodeAt(0), 0) % PALETA.length];

const params = new URLSearchParams(location.search);
const estado = {
  rutas: [],
  seleccion: new Set((params.get('lineas') || '').split(',').filter(Boolean)), // vacía = todas con GPS
  favoritas: null,
  datos: null, recibido: 0, errorServidor: null,
  marcadores: new Map(), capasLinea: {}, paradasLinea: {},
  todas: [],                                   // paradas de todos los operadores (planificador)
  tab: 'buses',
  fantasmas: new Map(),                        // id -> {marker, linea}: posición estimada
  verEstimacion: localStorage.getItem('mapa-buses.estimacion') === 'si',   // por defecto, la posición GPS real
  yo: null, yoMarker: null, capaCerca: L.layerGroup(), eligiendo: false, cerca: null, cercaTimer: null,
};

/* ------------------------------------------------------------------ mapa */
const mapa = L.map('mapa', { zoomControl: false, maxZoom: 19 }).setView([43.3155, -1.975], 14);   // maxZoom: lo necesita el clustering
// Fondo vectorial de OpenFreeMap (OpenStreetMap actualizado, sin clave) sin la capa de comercios y locales: en
// OpenStreetMap se quedan viejos y despistan. ?fondo=claro|color|osm para comparar. Si no carga, OpenStreetMap.
const ESTILOS = { claro: 'https://tiles.openfreemap.org/styles/positron', color: 'https://tiles.openfreemap.org/styles/liberty' };
const CREDITO = '<a href="https://openfreemap.org" target="_blank" rel="noopener">OpenFreeMap</a> © OpenMapTiles · © OpenStreetMap';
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
const fondoOsm = () => L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', { maxZoom: 19, attribution: '© OpenStreetMap' }).addTo(mapa);
(async () => {
  const fondo = params.get('fondo') || 'color';   // elegido el 2/12/2026
  if (fondo === 'osm' || !L.maplibreGL) return fondoOsm();
  try {
    const estilo = await (await fetch(ESTILOS[fondo] || ESTILOS.color)).json();
    estilo.layers = estilo.layers.filter((c) => !String(c['source-layer'] || '').startsWith('poi'));
    await usarFondoPropio(estilo);
    L.maplibreGL({ style: estilo, attribution: CREDITO }).addTo(mapa);
  } catch (e) {
    console.warn('Fondo vectorial no disponible; se usa OpenStreetMap', e);
    fondoOsm();
  }
})();
mapa.attributionControl.addAttribution('Datos: operadores vía Moveuskadi y Open Data Euskadi');
mapa.createPane('paradas').style.zIndex = 450;   // encima de los recorridos, debajo de los buses
const capaBuses = L.layerGroup().addTo(mapa);
// Con el mapa alejado (toda la red), las etiquetas «hace X min» saturan: solo se muestran de cerca
// Durante el zoom no se animan los buses (si no, se deslizarían desde su posición anterior en pantalla)
mapa.on('zoomstart', () => document.getElementById('mapa').classList.add('zoom'));
mapa.on('zoomend', () => document.getElementById('mapa').classList.remove('zoom'));
const ajustarEtiquetas = () => document.getElementById('mapa').classList.toggle('lejos', mapa.getZoom() < 15);
mapa.on('zoomend', ajustarEtiquetas);
ajustarEtiquetas();
estado.capaCerca.addTo(mapa);

$('#btn-mas').onclick = () => mapa.zoomIn();
$('#btn-menos').onclick = () => mapa.zoomOut();
$('#btn-norte').onclick = () => ajustarVista();
$('#btn-ubicacion').onclick = () => { cambiarTab('cerca'); alternarHoja(true); pedirUbicacion(); };

/* ------------------------------------------------------------------ tiempo */
function relojAhora() {
  const d = estado.datos;
  return d ? Date.parse(d.reloj_utc) + (performance.now() - estado.recibido) * (d.ritmo || 1) : Date.now();
}
const edadS = (gps) => Math.max(0, (relojAhora() - Date.parse(gps)) / 1000);
const esAntiguo = (s) => s > (estado.datos?.umbral_antiguo_s ?? 300);
const hace = (s) => (s < 60 ? 'hace <1 min' : s < 3600 ? `hace ${Math.floor(s / 60)} min` : `hace ${Math.floor(s / 3600)} h`);
const horaLocal = (utc) => new Date(utc).toLocaleTimeString('es-ES', { hour: '2-digit', minute: '2-digit' });
const metros = (m) => (m == null ? '' : m < 1000 ? `${Math.round(m / 10) * 10} m` : `${(m / 1000).toFixed(1).replace('.', ',')} km`);

/* ------------------------------------------------------------------ selección de líneas */
const lineasGps = () => estado.datos?.lineas || estado.rutas.filter((r) => r.gps).map((r) => r.linea);
const visible = (l) => verGrupo('dbus') && (estado.seleccion.size ? estado.seleccion.has(l) : lineasGps().includes(l));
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
function cargarFavoritas() {
  try { estado.favoritas = JSON.parse(localStorage.getItem(CLAVE_FAV)); } catch { estado.favoritas = null; }
  if (!Array.isArray(estado.favoritas)) estado.favoritas = lineasGps().slice(0, 4);
}
function alternarFavorita(l) {
  const i = estado.favoritas.indexOf(l);
  i >= 0 ? estado.favoritas.splice(i, 1) : estado.favoritas.push(l);
  localStorage.setItem(CLAVE_FAV, JSON.stringify(estado.favoritas));
  pintarChips();
  pintarRejilla();
}

// La fila de arriba cambia de operador con un toque; con Dbus activo, «Líneas» abre su selector
function pintarChips() {
  const cont = $('#chips');
  const sel = estado.seleccion.size;
  cont.innerHTML = Object.entries(GRUPOS).map(([g, info]) => `<button class="chip operador" data-grupo="${g}"
      aria-pressed="${verGrupo(g)}" style="--c:${info.color}"><span class="muestra icono-parada g-${g}"><span class="ip"></span></span>${esc(info.nombre)}</button>`).join('')
    + (verGrupo('dbus') ? `<button class="chip mas" data-accion="mas">${sel ? `Dbus: ${sel} línea${sel > 1 ? 's' : ''}` : 'Líneas Dbus'}</button>` : '');
  cont.querySelectorAll('.chip').forEach((b) => b.addEventListener('click', () => {
    if (b.dataset.accion === 'mas') return abrirSelector();
    const actuales = new Set(estado.visibles || Object.keys(GRUPOS));
    actuales.has(b.dataset.grupo) ? actuales.delete(b.dataset.grupo) : actuales.add(b.dataset.grupo);
    cambiarOperadores(actuales);
  }));
}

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
document.addEventListener('keydown', (e) => { if (e.key === 'Escape') { cerrarSelector(); dejarDeElegir(); } });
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

async function cargarTrazados() {
  try {
    const gj = await (await fetch('/api/lineas')).json();
    const porLinea = {};
    for (const f of gj.features) (porLinea[f.properties.linea] ||= []).push(f);
    for (const [linea, feats] of Object.entries(porLinea)) {
      const c = color(linea);
      estado.paradasLinea[linea] = feats.filter((f) => f.properties.tipo === 'parada').map((f) => ({
        id: f.properties.stop_id, nombre: f.properties.nombre,
        lat: f.geometry.coordinates[1], lon: f.geometry.coordinates[0] }));
      estado.capasLinea[linea] = L.geoJSON({ type: 'FeatureCollection', features: feats }, {
        filter: (f) => f.properties.tipo !== 'parada',
        style: (f) => ({ color: c, weight: f.properties.principal ? 5 : 2, opacity: f.properties.principal ? 0.45 : 0.3,
          dashArray: f.properties.principal ? null : '4 6' }),
        onEachFeature: (f, layer) => {
          const p = f.properties;
          layer.bindTooltip(`L${esc(p.linea)} → ${esc(p.destino)}${p.principal ? '' : ' (variante)'}`, { sticky: true });
        },
      });
      if (rutaVisible(linea)) estado.capasLinea[linea].addTo(mapa);
    }
    pintarParadas();
    // Con ubicación o con un enlace a una parada (?parada=), se respeta ese encuadre
    if (!estado.yo && !params.get('parada')) ajustarVista();
    await cargarTodasLasParadas();
  } catch (e) { console.warn('Sin recorridos', e); }
}

/* ------------------------------------------------------------------ operadores, paradas y clustering */
// De lejos, burbujas con cuántas paradas (o buses) hay; al acercarse se abren y se ve el detalle. Una burbuja por
// operador, con su color, para que se distinga qué hay en cada zona. Solo los operadores elegidos.
const GRUPOS = {
  dbus: { nombre: 'Dbus', detalle: 'Autobús de Donostia', color: '#0a67b5' },
  lurraldebus: { nombre: 'Lurraldebus', detalle: 'Autobús por Gipuzkoa', color: '#3f8a2b' },
  euskotren: { nombre: 'Euskotren', detalle: 'Topo y tren', color: '#1747a6' },
  renfe: { nombre: 'Renfe', detalle: 'Cercanías', color: '#d52b1e' },
  urbano: { nombre: 'Urbanos', detalle: 'Irun, Errenteria, Hernani…', color: '#e07b12' },
};
const GLIFO = {
  bus: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M7 3h10a3 3 0 0 1 3 3v10a2 2 0 0 1-1 1.73V19.5a1.5 1.5 0 0 1-3 0V18H8v1.5a1.5 1.5 0 0 1-3 0v-1.77A2 2 0 0 1 4 16V6a3 3 0 0 1 3-3zm-.5 3.5v5h11v-5h-11zm1.25 7a1.25 1.25 0 1 0 0 2.5 1.25 1.25 0 0 0 0-2.5zm8.5 0a1.25 1.25 0 1 0 0 2.5 1.25 1.25 0 0 0 0-2.5z"/></svg>',
  tren: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M8 2h8a4 4 0 0 1 4 4v9a3 3 0 0 1-2.2 2.9l1.7 2.6h-2.4L15.6 18H8.4l-1.5 2.5H4.5l1.7-2.6A3 3 0 0 1 4 15V6a4 4 0 0 1 4-4zm-1.5 4.5V11h11V6.5h-11zM8 13.5a1.3 1.3 0 1 0 0 2.6 1.3 1.3 0 0 0 0-2.6zm8 0a1.3 1.3 0 1 0 0 2.6 1.3 1.3 0 0 0 0-2.6z"/></svg>',
};
const iconos = {};
const iconoParada = (grupo, tipo) => (iconos[grupo + tipo] ||= L.divIcon({
  className: `icono-parada g-${grupo} t-${tipo}`, iconSize: [28, 28], iconAnchor: [14, 14],
  html: `<div class="ip">${GLIFO[tipo] || GLIFO.bus}</div>`,
}));
const ZOOM_DETALLE_PARADAS = 16, ZOOM_DETALLE_BUSES = 16, ZOOM_DETALLE_TRENES = 14;
const nuevoCluster = (grupo, zoomDetalle, buses) => L.markerClusterGroup({
  chunkedLoading: true, showCoverageOnHover: false, spiderfyOnMaxZoom: false, maxClusterRadius: 60,
  disableClusteringAtZoom: zoomDetalle, clusterPane: 'paradas',
  iconCreateFunction: (c) => L.divIcon({ className: `cluster g-${grupo}${buses ? ' buses' : ''}`, iconSize: [44, 44],
    html: `<span><b>${c.getChildCount()}</b>${buses ? '<small>buses</small>' : ''}</span>` }),
});
estado.clusters = Object.fromEntries(Object.keys(GRUPOS).map((g) => [g, nuevoCluster(g, ZOOM_DETALLE_PARADAS)]));
const clusterBuses = nuevoCluster('dbus', ZOOM_DETALLE_BUSES, true).addTo(mapa);

// Qué operadores se ven: lo que eligió al entrar (localStorage); null = aún no ha elegido
estado.visibles = (() => {
  try { const v = JSON.parse(localStorage.getItem('mapa.operadores')); return Array.isArray(v) ? new Set(v) : null; }
  catch { return null; }
})();
const verGrupo = (g) => !estado.visibles || estado.visibles.has(g);

function cambiarOperadores(nuevos) {
  estado.visibles = new Set(nuevos);
  localStorage.setItem('mapa.operadores', JSON.stringify([...estado.visibles]));
  for (const [g, c] of Object.entries(estado.clusters)) (verGrupo(g) ? c.addTo(mapa) : c.remove());
  for (const [l, capa] of Object.entries(estado.capasLinea)) (rutaVisible(l) ? capa.addTo(mapa) : capa.remove());
  pintarChips();
  pintar();
  pintarTrenes();
}

/* ------------------------------------------------------------------ trenes (planificador) */
// Renfe con su GPS; Euskotren con su posición estimada (horario + retraso real), cada 30 s
const clustersTrenes = {};          // de lejos, también agrupados por operador
const clusterTrenes = (g) => (clustersTrenes[g] ||= nuevoCluster(g, ZOOM_DETALLE_TRENES).addTo(mapa));
const REFRESCO_TRENES_MS = 30000;
async function cargarTrenes() {
  try {
    const r = await fetch('/api/plan/vehiculos');
    if (!r.ok) return;
    estado.trenes = (await r.json()).vehiculos || [];
    pintarTrenes();
  } catch { /* sin planificador: no hay trenes */ }
}
function pintarTrenes() {
  Object.values(clustersTrenes).forEach((c) => c.clearLayers());
  for (const t of estado.trenes || []) {
    if (!verGrupo(t.grupo)) continue;
    const icono = L.divIcon({ className: `tren-mapa g-${t.grupo}`, iconSize: [44, 24], iconAnchor: [22, 12],
      html: `<span>${esc(t.linea || 'Tren')}</span>` });
    L.marker([t.lat, t.lon], { icon: icono, zIndexOffset: 400, keyboard: false,
      title: `${t.linea || 'Tren'} → ${t.destino || ''}` })
      .on('click', () => abrirTarjeta(L.latLng(t.lat, t.lon), async () => htmlTren(t)))
      .addTo(clusterTrenes(t.grupo));
  }
}
function htmlTren(t) {
  const r = t.retraso_s;
  const puntualidad = r == null || !t.tiempo_real ? 'Sin dato de puntualidad'
    : Math.abs(r) < 60 ? 'En hora' : r > 0 ? `${Math.round(r / 60)} min de retraso` : `${Math.round(-r / 60)} min adelantado`;
  const fuente = t.fuente === 'gps' ? `Posición GPS de hace ${Math.max(1, Math.round((t.edad_s || 0) / 60))} min`
    : 'Posición estimada con su horario y su retraso real';
  return `<div class="parada-card"><h3><span>${esc(t.linea || 'Tren')} → ${esc(t.destino || '')}<small class="nombre">${esc(t.operador)}</small></span></h3>
    <ul class="llegadas tren-datos"><li><span class="dest">${esc(puntualidad)}</span></li>
    ${t.proxima ? `<li><span class="dest">Próxima estación: <b>${esc(t.proxima)}</b></span></li>` : ''}</ul>
    <p class="sin-pasos">${esc(fuente)}</p></div>`;
}

async function cargarTodasLasParadas() {
  try {
    const d = await (await fetch('/api/plan/paradas')).json();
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

// Dbus filtrado por líneas: sus paradas solo si son de alguna línea elegida
function paradasDbusElegidas() {
  if (!estado.seleccion.size) return null;
  const s = new Set();
  for (const l of estado.seleccion) (estado.paradasLinea[l] || []).forEach((p) => s.add('dbus:' + p.id));
  return s;
}

// Cada parada en el clúster de su operador (se rehace solo al cambiar las líneas de Dbus elegidas)
function pintarParadas() {
  if (!estado.todas.length) return;
  const dbus = paradasDbusElegidas();
  const porGrupo = {};
  for (const p of estado.todas) {
    if (p.grupo === 'dbus' && dbus && !dbus.has(p.id)) continue;
    const m = L.marker([p.lat, p.lon], { icon: iconoParada(p.grupo, p.tipo), keyboard: false, title: p.nombre });
    m.on('click', () => abrirParadaDe(p));
    (porGrupo[p.grupo] ||= []).push(m);
  }
  for (const [g, c] of Object.entries(estado.clusters)) {
    c.clearLayers();
    c.addLayers(porGrupo[g] || []);
    verGrupo(g) ? c.addTo(mapa) : c.remove();
  }
}

/* ------------------------------------------------------------------ bienvenida: una pregunta */
function abrirBienvenida() {
  const elegidos = new Set();
  const caja = $('#bienvenida-opciones');
  caja.innerHTML = Object.entries(GRUPOS).map(([g, info]) => `<button class="opcion" data-grupo="${g}" aria-pressed="false">
      <span class="muestra icono-parada g-${g} t-${g === 'renfe' || g === 'euskotren' ? 'tren' : 'bus'}"><span class="ip">${g === 'renfe' || g === 'euskotren' ? GLIFO.tren : GLIFO.bus}</span></span>
      <span class="texto"><b>${esc(info.nombre)}</b><small>${esc(info.detalle)}</small></span></button>`).join('');
  caja.querySelectorAll('.opcion').forEach((b) => b.addEventListener('click', () => {
    const g = b.dataset.grupo;
    elegidos.has(g) ? elegidos.delete(g) : elegidos.add(g);
    b.setAttribute('aria-pressed', String(elegidos.has(g)));
    $('#bienvenida-ver').disabled = !elegidos.size;
  }));
  const terminar = (lista) => {
    $('#bienvenida').hidden = true;
    cambiarOperadores(lista);
    encuadrarElegidos();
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

function abrirParadaDe(p) {
  const latlng = L.latLng(p.lat, p.lon);
  if (p.grupo === 'dbus') return abrirParada(p.id.slice(5), latlng);   // Dbus: su tarjeta, con la distancia del bus
  return abrirParadaPlataforma(p, latlng);
}

function abrirParadaPlataforma(p, latlng) {
  return abrirTarjeta(latlng, async () => {
    const r = await fetch(`/api/plan/parada?id=${encodeURIComponent(p.id)}`);
    if (!r.ok) throw new Error(r.status);
    return htmlParadaPlataforma(await r.json(), p);
  });
}

// Misma tarjeta sencilla que Dbus, para cualquier operador: línea, destino y lo que falta
function htmlParadaPlataforma(d, p) {
  const titulo = p.tipo === 'tren' ? `Estación ${d.nombre}` : d.nombre;
  const sub = [d.municipio, d.operador].filter(Boolean).map(esc).join(' · ');
  const cab = `<h3><span>${esc(titulo)}<small class="nombre">${sub}</small></span></h3>`;
  if (!d.lineas.length) return `<div class="parada-card">${cab}<div class="sin-pasos">No hay salidas en las próximas 2 horas.</div></div>`;
  const filas = d.lineas.map((l) => {
    const x = l.pasos[0];
    const falta = x.minutos < 1 ? 'ahora' : `${x.minutos} min`;
    return `<li style="--c:${l.color || GRUPOS[l.grupo]?.color || '#555'}"><span class="num">${esc(l.linea)}</span>
      <span class="dest">${esc(l.destino)}</span>
      <span class="min${x.tiempo_real ? '' : ' prog'}">${falta}</span></li>`;
  }).join('');
  return `<div class="parada-card">${cab}<ul class="llegadas">${filas}</ul></div>`;
}

/* ------------------------------------------------------------------ llegadas (parada) */
// Lo único que interesa en la parada: cuánto falta para cada línea. Sin número de bus, ritmo ni horario.
function htmlParada(p, conDistancia) {
  const cab = `<h3 data-parada="${esc(p.id)}"><span>Parada ${esc(p.id)}<small class="nombre">${esc(p.nombre)}</small></span>${conDistancia
    ? `<small>${metros(p.distancia_m)} · ${p.a_pie_min} min a pie</small>` : ''}</h3>`;
  if (!p.grupos.length) return `<div class="parada-card">${cab}<div class="sin-pasos">No hay buses de estas líneas en las próximas 2 horas.</div></div>`;
  const filas = p.grupos.filter((g) => g.pasos.length).map((g) => {
    const x = g.pasos[0];
    const falta = x.minutos < 1 ? 'ahora' : `${Math.round(x.minutos)} min`;
    // Sin previsión (solo horario): mismo dato, en gris y sin explicaciones
    return `<li style="--c:${color(g.linea)}"><span class="num">${esc(g.linea)}</span>
      <span class="dest">${esc(g.destino)}</span>
      <span class="min${x.origen === 'horario' ? ' prog' : ''}">${falta}</span></li>`;
  }).join('');
  return `<div class="parada-card">${cab}<ul class="llegadas">${filas}</ul></div>`;
}

// ?parada=135 abre el mapa en esa parada con lo que falta para cada línea (enlace o QR en la marquesina)
function abrirParadaDelEnlace() {
  const id = params.get('parada');                 // «135» (Dbus) o «renfe-cercanias:11511» (cualquier operador)
  if (!id || estado.enlaceAbierto) return;
  const p = estado.todas.find((x) => x.id === id || x.id === 'dbus:' + id);
  if (!p) return;
  estado.enlaceAbierto = true;
  mapa.setView([p.lat, p.lon], 17);
  abrirParadaDe(p);
}

function activarEnlacesBus(raiz) {
  raiz.querySelectorAll('[data-bus]').forEach((a) => a.addEventListener('click', (e) => { e.preventDefault(); enfocarBus(a.dataset.bus); }));
  raiz.querySelectorAll('[data-parada]').forEach((h) => h.addEventListener('click', () => {
    const p = estado.cerca?.paradas.find((x) => x.id === h.dataset.parada);
    if (p) mapa.setView([p.lat, p.lon], Math.max(mapa.getZoom(), 17));
  }));
}

// Tarjeta de una parada: en el móvil, hoja desde abajo (no tapa los controles); en pantallas anchas, ventana
const esMovil = () => window.matchMedia('(max-width: 899px)').matches;
async function abrirTarjeta(latlng, cargar) {
  if (!esMovil()) {
    const pop = L.popup({ className: 'popup-parada', maxWidth: 320 }).setLatLng(latlng).setContent('Cargando…').openOn(mapa);
    try {
      pop.setContent(`<div class="popup-parada">${await cargar()}</div>`);
      activarEnlacesBus(pop.getElement());
    } catch { pop.setContent('No se pudo cargar la parada.'); }
    return;
  }
  const hoja = $('#hoja-parada'), cuerpo = $('#hoja-parada-cuerpo');
  cuerpo.innerHTML = '<p class="sin-pasos">Cargando…</p>';
  hoja.hidden = false;
  // La parada queda visible por encima de la hoja
  mapa.setView(latlng, Math.max(mapa.getZoom(), 16), { animate: false });
  mapa.panBy([0, Math.round(hoja.offsetHeight / 2)], { animate: false });
  try {
    cuerpo.innerHTML = await cargar();
    activarEnlacesBus(cuerpo);
  } catch { cuerpo.innerHTML = '<p class="sin-pasos">No se pudo cargar la parada.</p>'; }
}
function cerrarTarjeta() { $('#hoja-parada').hidden = true; }
$('#hoja-parada-cerrar').onclick = cerrarTarjeta;
mapa.on('click', cerrarTarjeta);
document.addEventListener('keydown', (e) => { if (e.key === 'Escape') cerrarTarjeta(); });

function abrirParada(stopId, latlng) {
  return abrirTarjeta(latlng, async () => {
    const p = await (await fetch(`/api/parada?id=${encodeURIComponent(stopId)}&lineas=${lineasActivas().join(',')}`)).json();
    return htmlParada(p, false);
  });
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

/* ------------------------------------------------------------------ ubicación y paradas cercanas */
function pedirUbicacion() {
  if (!navigator.geolocation) return avisoCerca('Este navegador no permite obtener la ubicación. Usa «Elegir en el mapa».');
  if (!window.isSecureContext) return avisoCerca('El navegador solo da la ubicación en páginas seguras (HTTPS o localhost). Arranca el servidor con --https o usa «Elegir en el mapa».');
  avisoCerca('Buscando tu ubicación…');
  navigator.geolocation.getCurrentPosition(
    (pos) => fijarUbicacion(pos.coords.latitude, pos.coords.longitude, false),
    (err) => avisoCerca(err.code === 1 ? 'Permiso de ubicación denegado. Puedes elegir un punto en el mapa.'
      : 'No se pudo obtener la ubicación. Puedes elegir un punto en el mapa.'),
    { enableHighAccuracy: true, timeout: 10000, maximumAge: 30000 });
}
function avisoCerca(t) { $('#cerca-nota').textContent = t; }

function fijarUbicacion(lat, lon, simulada) {
  estado.yo = { lat, lon, simulada };
  dejarDeElegir();
  if (!estado.yoMarker) {
    estado.yoMarker = L.marker([lat, lon], { zIndexOffset: 1000, icon: L.divIcon({ className: '', html: '<div class="yo"></div>', iconSize: [18, 18] }) }).addTo(mapa);
  }
  estado.yoMarker.setLatLng([lat, lon]).bindTooltip(simulada ? 'Ubicación elegida' : 'Estás aquí');
  cargarCercanas(true);
  clearInterval(estado.cercaTimer);
  estado.cercaTimer = setInterval(() => cargarCercanas(false), REFRESCO_CERCA_MS);
}

async function cargarCercanas(encuadrar) {
  if (!estado.yo) return;
  if (encuadrar !== false) cargarFavoritas();
  try {
    const c = await (await fetch(`/api/cercanas?lat=${estado.yo.lat}&lon=${estado.yo.lon}&lineas=${lineasActivas().join(',')}`)).json();
    estado.cerca = c;
    if (c.lejos) {
      avisoCerca('Estás lejos de las líneas del piloto. Toca «Elegir en el mapa» y marca un punto de Donostia para probar.');
    } else {
      avisoCerca(`${estado.yo.simulada ? 'Punto elegido en el mapa' : 'Tu ubicación'} · paradas de ${lineasActivas().map((l) => 'L' + l).join(', ')} a menos de ${c.radio_m} m (o las más próximas).`);
    }
    $('#cerca-lista').innerHTML = c.paradas.map((p) => htmlParada(p, true)).join('') || '<p class="nota">No hay paradas de estas líneas cerca.</p>';
    activarEnlacesBus($('#cerca-lista'));
    estado.capaCerca.clearLayers();
    L.circle([c.lat, c.lon], { radius: c.radio_m, className: 'yo-radio', color: '#1e88e5', weight: 1, fillOpacity: 0.05 }).addTo(estado.capaCerca);
    const lim = L.latLngBounds([[c.lat, c.lon]]);
    c.paradas.forEach((p) => {
      L.circleMarker([p.lat, p.lon], { pane: 'paradas', radius: 9, color: '#1e88e5', weight: 3, fill: false, className: 'parada-cerca' })
        .on('click', () => abrirParada(p.id, [p.lat, p.lon])).addTo(estado.capaCerca);
      lim.extend([p.lat, p.lon]);
    });
    if (encuadrar && !c.lejos) mapa.fitBounds(lim.pad(0.4), { paddingBottomRight: [70, 120], maxZoom: 17 });
  } catch (e) {
    avisoCerca('No se pudieron cargar las paradas cercanas.');
  }
}

function empezarAElegir() {
  estado.eligiendo = true;
  $('#elegir-mapa').setAttribute('aria-pressed', 'true');
  mapa.getContainer().classList.add('eligiendo');
  avisoCerca('Toca el mapa en el punto donde estarías.');
  if (window.innerWidth < 900) alternarHoja(false);
}
function dejarDeElegir() {
  estado.eligiendo = false;
  $('#elegir-mapa')?.setAttribute('aria-pressed', 'false');
  mapa.getContainer().classList.remove('eligiendo');
}
mapa.on('click', (e) => {
  if (!estado.eligiendo) return;
  fijarUbicacion(e.latlng.lat, e.latlng.lng, true);
  cambiarTab('cerca');
  alternarHoja(true);
});
$('#usar-ubicacion').onclick = pedirUbicacion;
$('#elegir-mapa').onclick = () => (estado.eligiendo ? dejarDeElegir() : empezarAElegir());

/* ------------------------------------------------------------------ datos y autobuses */
async function refrescar() {
  try {
    const r = await fetch('/api/datos', { cache: 'no-store' });
    if (!r.ok) throw new Error(`HTTP ${r.status}`);
    estado.datos = await r.json();
    estado.recibido = performance.now();
    estado.errorServidor = null;
  } catch (e) {
    estado.errorServidor = 'Sin conexión con el servidor local';
  }
  pintar();
  pintarChips();
}

function htmlBus(v, ant) {
  if (v.rumbo == null) {
    return `<div class="bus2 sin-rumbo${ant ? ' antiguo' : ''}" style="--c:${color(v.linea)}"><div class="cuerpo"><div class="cuadro"></div></div><div class="num">${esc(v.linea)}</div></div>`;
  }
  return `<div class="bus2${ant ? ' antiguo' : ''}" style="--c:${color(v.linea)}">
    <div class="cuerpo" style="transform:rotate(${v.rumbo}deg)">${SVG_BUS}</div><div class="num">${esc(v.linea)}</div></div>`;
}
const icono = (v, ant) => L.divIcon({ className: 'bus-animado', iconSize: [46, 46], iconAnchor: [23, 23], popupAnchor: [0, -20], tooltipAnchor: [0, 16], html: htmlBus(v, ant) });

function popupHtml(v) {
  const s = edadS(v.gps_utc);
  const ant = esAntiguo(s);
  const filas = [];
  if (v.parada?.nombre) filas.push(['Cerca de', esc(v.parada.nombre)]);
  if (v.retraso_gps_s != null) filas.push(['Va', Math.abs(v.retraso_gps_s) < 60 ? 'a su hora'
    : v.retraso_gps_s > 0 ? `${mmss(v.retraso_gps_s)} tarde` : `${mmss(-v.retraso_gps_s)} adelantado`]);
  if (v.retraso_s != null) filas.push(['Según Dbus', v.retraso_s > 0 ? `+${Math.round(v.retraso_s / 60)} min de retraso` : 'a su hora']);
  filas.push(['Posición', `<span class="${ant ? 'antiguo-txt' : ''}">${hace(s)}${ant ? ' (antigua)' : ''}</span> · GPS ${horaLocal(v.gps_utc)}`]);
  filas.push(['Autobús', esc(v.id)]);
  return `<div class="popup"><b>Línea ${esc(v.linea)}</b>${v.destino ? ` → ${esc(v.destino)}` : ''}
    <dl>${filas.map(([a, b]) => `<dt>${a}</dt><dd>${b}</dd>`).join('')}</dl></div>`;
}

function pintar() {
  const d = estado.datos;
  const modo = $('#modo');
  const avisos = [];
  let grave = false;
  if (estado.errorServidor) { avisos.push(estado.errorServidor); grave = true; }
  if (d) {
    if (d.modo === 'muestra') avisos.push('MUESTRA DE PRUEBA · datos inventados');
    else if (d.modo === 'simulacion') avisos.push(`SIMULACIÓN · ${d.etiqueta.replace('Simulación con ', '')} · ×${d.ritmo} · ahora ${horaLocal(new Date(relojAhora()).toISOString())}`);
    else if (d.modo === 'reproduccion') avisos.push(`Reproducción de captura · ${new Date(d.reloj_utc).toLocaleString('es-ES', { hour: '2-digit', minute: '2-digit', day: '2-digit', month: '2-digit' })}`);
    const fs = Object.entries(d.fuentes).filter(([n]) => n !== 'Previsiones').map(([, f]) => f);
    if (fs.length && fs.every((f) => f.estado === 'error')) { avisos.push('Sin datos nuevos: el servicio de posiciones no responde'); grave = true; }
    if (!d.gtfs.disponible) avisos.push('Sin recorridos: solo posiciones');
  }
  modo.hidden = !avisos.length;
  modo.className = 'estado-modo' + (grave ? ' error' : d?.modo === 'simulacion' ? ' simulacion' : '');
  pintarMarcador(d);
  modo.textContent = avisos.join(' · ');
  if (!d) return;

  const visibles = d.vehiculos.filter((v) => visible(v.linea));
  const ids = new Set(visibles.map((v) => v.id));
  for (const [id, m] of estado.marcadores) {
    if (!ids.has(id)) { clusterBuses.removeLayer(m.marker); capaBuses.removeLayer(m.rastro); estado.marcadores.delete(id); }
  }
  for (const v of visibles) {
    const ant = esAntiguo(edadS(v.gps_utc));
    // El bus se mueve a lo largo de su recorrido: hacia la posición estimada (o el último GPS si se desactiva)
    const r = v.via ? recorridoDe(v.via.shape) : null;
    const objetivo = v.via ? (estado.verEstimacion ? v.via.m : v.via.m_gps) : null;
    let m = estado.marcadores.get(v.id);
    if (!m) {
      const marker = L.marker([v.lat, v.lon], { icon: icono(v, ant), title: `Línea ${v.linea}${v.destino ? ' hacia ' + v.destino : ''}` });
      marker.bindTooltip('', { permanent: true, direction: 'bottom', className: 'hace' });
      marker.bindPopup('');
      const rastro = L.polyline([], { color: color(v.linea), weight: 2, opacity: 0.7, dashArray: '2 6' });
      m = { marker, rastro, gps: v.gps_utc, ant, rumbo: v.rumbo, anim: null };
      clusterBuses.addLayer(marker);      // sin estela punteada: con la posición GPS real solo añade ruido
      estado.marcadores.set(v.id, m);
    }
    m.gps = v.gps_utc;
    if (m.ant !== ant) { m.marker.setIcon(icono(v, ant)); m.ant = ant; m.rumbo = v.rumbo; if (m.anim) colocar(m); }
    if (r && objetivo != null) {
      const a = m.anim;
      if (!a || a.shape !== v.via.shape || objetivo < a.m - 150 || objetivo - a.m > 3000) {
        m.anim = { shape: v.via.shape, r, m: objetivo, t: objetivo, rot: a ? a.rot : null };   // otro viaje: sin animar
        colocar(m);
      } else {
        a.t = Math.max(a.m, objetivo);      // nunca hacia atrás: si el objetivo queda detrás, el bus espera
      }
    } else {
      m.anim = null;                        // sin recorrido (aún cargando o fuera de él): último GPS tal cual
      m.marker.setLatLng([v.lat, v.lon]);
      if (m.rumbo !== v.rumbo) {
        const cuerpo = m.marker.getElement()?.querySelector('.cuerpo');
        if (cuerpo && v.rumbo != null && m.rumbo != null) cuerpo.style.transform = `rotate(${v.rumbo}deg)`;
        else m.marker.setIcon(icono(v, ant));
        m.rumbo = v.rumbo;
      }
    }
    m.rastro.setLatLngs(v.rastro);
    m.v = v;
    m.marker.getPopup().setContent(popupHtml(v));
  }
  pintarFantasmas(visibles);
  pintarLista(visibles);
  pintarFuentes(d);
  pintarDiagnostico(d);
  actualizarEdades();
}

/* ------------------------------------------------------------------ movimiento a lo largo del recorrido */
// El navegador conoce el trazado de cada viaje (puntos y metros acumulados) y desplaza el bus por él: en las curvas
// sigue la calle y gira con ella. No salta al objetivo: lo persigue (se acerca un 30 % por segundo, mínimo 3 m/s),
// así que una corrección grande se reparte en varios segundos y el movimiento parece continuo.
const PERSECUCION_S = 3;
const VEL_MIN_MS = 3;
const recorridos = new Map();          // shape -> {puntos, acum} | 'cargando'
function recorridoDe(shape) {
  const r = recorridos.get(shape);
  if (r && r !== 'cargando') return r;
  if (!r) {
    recorridos.set(shape, 'cargando');
    fetch(`/api/recorrido?shape=${encodeURIComponent(shape)}`).then((x) => (x.ok ? x.json() : null)).then((j) => {
      if (j && j.puntos?.length === j.acum?.length) { recorridos.set(shape, j); if (estado.datos) pintar(); } else recorridos.delete(shape);
    }).catch(() => recorridos.delete(shape));
  }
  return null;
}
function puntoEn(r, metros) {
  const a = r.acum;
  const m = Math.max(0, Math.min(a[a.length - 1], metros));
  let lo = 0, hi = a.length - 1;
  while (hi - lo > 1) { const mid = (lo + hi) >> 1; if (a[mid] <= m) lo = mid; else hi = mid; }
  const f = a[hi] > a[lo] ? (m - a[lo]) / (a[hi] - a[lo]) : 0;
  const [la1, lo1] = r.puntos[lo], [la2, lo2] = r.puntos[hi];
  return [la1 + (la2 - la1) * f, lo1 + (lo2 - lo1) * f];
}
function rumboEn(r, metros) {         // dirección de la calle (±15 m): suaviza los giros en trazados con muchos vértices
  const [a1, b1] = puntoEn(r, metros - 15), [a2, b2] = puntoEn(r, metros + 15);
  return (Math.atan2((b2 - b1) * Math.cos(a1 * Math.PI / 180), a2 - a1) * 180 / Math.PI + 360) % 360;
}
function tramoEntre(r, desde, hasta) {
  const pts = [puntoEn(r, desde)];
  for (let i = 0; i < r.acum.length; i++) if (r.acum[i] > desde && r.acum[i] < hasta) pts.push(r.puntos[i]);
  pts.push(puntoEn(r, hasta));
  return pts;
}
function colocar(m) {
  const a = m.anim;
  m.marker.setLatLng(puntoEn(a.r, a.m));
  const rumbo = rumboEn(a.r, a.m);
  a.rot = a.rot == null ? rumbo : a.rot + ((((rumbo - a.rot) % 360) + 540) % 360 - 180);   // sin vueltas de 360°
  const cuerpo = m.marker.getElement()?.querySelector('.cuerpo');
  if (cuerpo) cuerpo.style.transform = `rotate(${a.rot.toFixed(1)}deg)`;
}
let ultimoFotograma = performance.now();
function animar(ahora) {
  const dt = Math.min(0.5, (ahora - ultimoFotograma) / 1000);
  ultimoFotograma = ahora;
  const k = 1 - Math.exp(-dt / PERSECUCION_S);
  for (const m of estado.marcadores.values()) {
    const a = m.anim;
    if (!a) continue;
    const falta = a.t - a.m;
    if (falta < 0.3) continue;
    a.m += Math.min(falta, Math.max(falta * k, VEL_MIN_MS * dt));
    colocar(m);
  }
  requestAnimationFrame(animar);
}
requestAnimationFrame(animar);

/* Último GPS recibido: punto pequeño unido al icono (que está en la posición estimada) por el tramo recorrido. */
function pintarFantasmas(visibles) {
  const quedan = new Set();
  if (estado.verEstimacion) {
    for (const v of visibles) {
      const e = v.estimado;
      if (!e) continue;
      quedan.add(v.id);
      let f = estado.fantasmas.get(v.id);
      if (!f) {
        const marker = L.circleMarker([v.lat, v.lon], { radius: 4, color: color(v.linea), weight: 2, fillColor: '#fff', fillOpacity: 1, opacity: 0.9 });
        const linea = L.polyline(e.tramo, { color: color(v.linea), weight: 3, opacity: 0.5, dashArray: '1 7', lineCap: 'round', interactive: false });
        f = { marker, linea };
        capaBuses.addLayer(linea);
        capaBuses.addLayer(marker);
        estado.fantasmas.set(v.id, f);
      }
      const r = v.via ? recorridoDe(v.via.shape) : null;
      f.marker.setLatLng(r ? puntoEn(r, v.via.m_gps) : [v.lat, v.lon]);
      const notas = [
        e.espera_cabecera ? 'ha esperado en cabecera hasta su hora de salida' : '',
        e.factor > 1.15 ? `va un ${Math.round((e.factor - 1) * 100)} % más lento de lo normal` : e.factor < 0.87 ? 'va más rápido de lo normal' : '',
        e.esperando ? 'el GPS nuevo iba algo por detrás: el bus espera aquí en vez de retroceder' : '',
        e.retenida ? 'detenida: esperando una posición GPS nueva' : e.tope_paradas ? 'no se adelanta más de 2 paradas' : '',
      ].filter(Boolean);
      f.marker.bindTooltip(`Último GPS (${horaLocal(v.gps_utc)}). El bus se dibuja ${metros(e.avance_m)} más adelante: lo que habrá avanzado desde entonces según ${esc(e.fuente || 'el modelo')}${notas.length ? ' · ' + notas.join(' · ') : ''}.`);
      f.linea.setLatLngs(r ? tramoEntre(r, v.via.m_gps, v.via.m) : e.tramo);
    }
  }
  for (const [id, f] of estado.fantasmas) {
    if (!quedan.has(id)) { capaBuses.removeLayer(f.marker); capaBuses.removeLayer(f.linea); estado.fantasmas.delete(id); }
  }
}
$('#ver-estimacion').checked = estado.verEstimacion;
$('#ver-estimacion').addEventListener('change', (e) => {
  estado.verEstimacion = e.target.checked;
  localStorage.setItem('mapa-buses.estimacion', e.target.checked ? 'si' : 'no');
  pintar();
});

function actualizarEdades() {
  for (const m of estado.marcadores.values()) {
    if (!m.v) continue;
    const s = edadS(m.v.gps_utc);
    const ant = esAntiguo(s);
    const tt = m.marker.getTooltip();
    tt.setContent(hace(s));
    tt.getElement()?.classList.toggle('antiguo', ant);
    if (m.ant !== ant) { m.marker.setIcon(icono(m.v, ant)); m.ant = ant; }
  }
  document.querySelectorAll('[data-gps]').forEach((el) => {
    const s = edadS(el.dataset.gps);
    el.textContent = hace(s);
    el.closest('li')?.classList.toggle('antiguo', esAntiguo(s));
  });
}

function flechaMini(rumbo, c) {
  if (rumbo == null) return '';
  return `<svg class="rumbo-mini" viewBox="0 0 12 12" style="transform:rotate(${rumbo}deg)"><path d="M6 0 L11 11 L6 8 L1 11 Z" fill="${c}"/></svg>`;
}

function pintarLista(visibles) {
  const n = visibles.length;
  const nAnt = visibles.filter((v) => esAntiguo(edadS(v.gps_utc))).length;
  const sel = estado.seleccion.size ? [...estado.seleccion].map((l) => 'L' + l).join(', ') : 'todas las líneas';
  if (estado.tab === 'cerca') {
    $('#resumen').textContent = estado.cerca ? `${estado.cerca.paradas.length} paradas cerca · ${sel}` : 'Paradas cerca de ti';
    $('#subresumen').textContent = estado.yo ? 'Toca para ver los próximos buses' : 'Usa tu ubicación o elige un punto';
  } else {
    $('#resumen').textContent = n ? `${n} autobús${n === 1 ? '' : 'es'} · ${sel}` : `Sin autobuses · ${sel}`;
    $('#subresumen').textContent = n ? (nAnt ? `${nAnt} con posición antigua · ` : '') + 'Toca para ver la lista' : '';
  }
  const ul = $('#lista');
  if (!n) {
    ul.innerHTML = `<li class="vacio">${estado.datos.ronda === 0 ? 'Consultando…'
      : 'No hay autobuses publicados ahora para esta selección (fuera de horario o fallo de la fuente).'}</li>`;
    return;
  }
  ul.innerHTML = visibles.map((v) => `
    <li data-id="${esc(v.id)}" style="--c:${color(v.linea)}">
      <span class="num">${esc(v.linea)}</span>
      <span class="info"><b>${flechaMini(v.rumbo, color(v.linea))}${v.destino ? esc(v.destino) : 'Línea ' + esc(v.linea)}</b>
        <span>${v.parada?.nombre ? 'Cerca de ' + esc(v.parada.nombre) : 'Bus ' + esc(v.id)}</span></span>
      <span class="edad" data-gps="${esc(v.gps_utc)}"></span>
    </li>`).join('');
  ul.querySelectorAll('li[data-id]').forEach((li) => li.addEventListener('click', () => enfocarBus(li.dataset.id)));
}

function pintarFuentes(d) {
  $('#fuentes').innerHTML = Object.entries(d.fuentes).map(([nombre, f]) => {
    const clase = f.estado === 'ok' ? 'ok' : f.estado === 'error' ? 'error' : '';
    const det = f.estado === 'error' ? `error ×${f.errores_consecutivos}` : f.ultima_ok_utc ? `leída ${new Date(f.ultima_ok_utc).toLocaleTimeString('es-ES')}` : 'sin datos';
    return `<span class="${clase}" title="${esc(f.ultimo_error || '')}">${esc(nombre)} · ${det}</span>`;
  }).join('') + `<span>${d.gtfs.disponible ? 'GTFS ' + esc(d.gtfs.version || '') : 'sin GTFS'}</span>`;
}

function pintarDiagnostico(d) {
  const nombres = {
    nuevo_vehiculo: 'Vehículos nuevos', posicion_nueva: 'Posiciones nuevas', cambio_viaje: 'Cambios de viaje',
    repetida: 'Lecturas repetidas', coincide_otra_fuente: 'Coincidencias entre fuentes',
    discrepancia: 'Discrepancias (misma hora, otro punto)', antigua_ignorada: 'Lecturas antiguas ignoradas',
    sin_hora_gps: 'Sin hora GPS', coordenada_invalida: 'Coordenada inválida', sin_vehiculo: 'Sin id de vehículo',
  };
  const filas = Object.entries(d.fusion).map(([k, n]) => `<tr><td>${esc(nombres[k] || k)}</td><td>${n}</td></tr>`).join('');
  const rumbos = d.vehiculos.reduce((a, v) => { a[v.rumbo_origen || 'sin rumbo'] = (a[v.rumbo_origen || 'sin rumbo'] || 0) + 1; return a; }, {});
  const disc = d.discrepancias.map((x) => `<li>Bus ${esc(x.vehiculo_id)} ${horaLocal(x.gps)}: ${x.distancia_m} m</li>`).join('');
  $('#diag').innerHTML = `<p>${esc(d.etiqueta)} · ronda ${d.ronda}${d.rondas_total ? '/' + d.rondas_total : ''}</p>`
    + `<p>Sentido de los iconos: ${Object.entries(rumbos).map(([k, n]) => `${esc(k)} ${n}`).join(', ')} (no se publica rumbo; se calcula sobre el recorrido)</p>`
    + `<table>${filas || '<tr><td>Sin lecturas aún</td></tr>'}</table>` + (disc ? `<ul>${disc}</ul>` : '')
    + (d.prediccion ? `<p>Predicción: ${esc(d.prediccion.modelo.estado)} · madurez del modelo ${d.prediccion.modelo.madurez_pct ?? 0} %${d.prediccion.evaluadas
      ? ` · ${d.prediccion.evaluadas} posiciones evaluadas: error mediano ${d.prediccion.error_mediano_estimacion_m} m con estimación frente a ${d.prediccion.error_mediano_sin_estimar_m} m dejando el bus quieto`
      : ' · evaluando con cada GPS nuevo…'}</p>` : '');
}

/* ------------------------------------------------------------------ simulación: marcador */
const mmss = (s) => { s = Math.round(Math.abs(s)); return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`; };
const METODOS = [
  { id: 'gps', nombre: 'Nuestra previsión', c: '#3f8a17', ayuda: 'horario + retraso medido con el GPS del bus' },
  { id: 'dbus', nombre: 'Dbus hoy', c: '#7a8591', ayuda: 'horario + el retraso que publica Dbus' },
  { id: 'horario', nombre: 'Solo horario', c: '#c4cad1', ayuda: 'la hora programada' },
];
function pintarMarcador(d) {
  const caja = $('#marcador');
  const m = d?.simulacion?.marcador;
  caja.hidden = !m;
  if (!m) return;
  if (!caja.dataset.iniciado) { caja.open = matchMedia('(min-width: 900px)').matches; caja.dataset.iniciado = '1'; }
  const n = m.total.gps.n;
  if (!n) {
    $('#marcador-cuerpo').innerHTML = `<p class="nota">Cada vez que llega un GPS se prevé la llegada a las paradas siguientes. Cuando el bus pasa de verdad, se puntúa. ${m.pendientes} previsiones esperando…</p>`;
    return;
  }
  const filas = METODOS.map((x) => {
    const t = m.total[x.id];
    const pct = Math.round(100 * (t.dentro_2min || 0));
    return `<tr title="${esc(x.ayuda)}"><td><span class="met" style="--c:${x.c}"></span>${x.nombre}</td>
      <td class="num">${t.error_medio_s != null ? mmss(t.error_medio_s) : '—'}</td>
      <td><div class="barra"><i style="--c:${x.c};width:${pct}%"></i></div></td><td class="num">${pct} %</td></tr>`;
  }).join('');
  const ante = Object.entries(m.antelacion).filter(([, t]) => t.gps.n).map(([e, t]) =>
    `${e}: <b>${mmss(t.gps.error_medio_s)}</b> frente a ${mmss(t.dbus.error_medio_s)}`).join(' · ');
  const ult = m.ultimos.slice(0, 4).map((u) => {
    const e = (k) => { const v = u.errores[k]; const cls = Math.abs(v) <= 60 ? 'bien' : Math.abs(v) > 180 ? 'mal' : '';
      return `<b class="${cls}">${v === 0 ? '0:00' : (v > 0 ? '+' : '−') + mmss(v)}</b>`; };
    return `<li>L${esc(u.linea)} · ${esc(u.parada)} · pasó ${horaLocal(u.real)} (previsto ${u.antelacion_min} min antes)<br>
      nosotros ${e('gps')} · Dbus ${e('dbus')} · horario ${e('horario')}</li>`;
  }).join('');
  $('#marcador-cuerpo').innerHTML = `<table><tr><th>Método</th><th>Error medio</th><th colspan="2">Acierta a ≤ 2 min</th></tr>${filas}</table>
    <p class="nota">${n.toLocaleString('es-ES')} llegadas comparadas con el paso real${d.simulacion.vuelta > 1 ? ` · vuelta ${d.simulacion.vuelta}` : ''}.</p>
    ${ante ? `<p class="nota">Por antelación (nosotros frente a Dbus): ${ante}</p>` : ''}
    ${ult ? `<p class="nota">Últimas llegadas (error: + llegó antes, − llegó más tarde):</p><ul>${ult}</ul>` : ''}`;
}

/* ------------------------------------------------------------------ hoja y pestañas */
function alternarHoja(abrir) {
  const h = $('#hoja-buses');
  const nueva = abrir ?? h.dataset.abierta !== 'true';
  h.dataset.abierta = String(nueva);
  $('#hoja-asa').setAttribute('aria-expanded', String(nueva));
}
$('#hoja-asa').onclick = () => alternarHoja();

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
const ESTRELLA_LLENA = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 2.8l2.8 5.9 6.4.8-4.7 4.4 1.2 6.4L12 17.2l-5.7 3.1 1.2-6.4-4.7-4.4 6.4-.8z"/></svg>';
const vl = {
  grupo: null, lista: [], detalle: null, sentido: 0, filtro: '',
  favoritas: (() => { try { return JSON.parse(localStorage.getItem('plataforma.favoritas')) || []; } catch { return []; } })(),
};
// El recorrido elegido va por encima de los marcadores: si no, los grupos del resto de operadores lo tapan
mapa.createPane('lineaSel').style.zIndex = 640;
const capaLineaSel = L.layerGroup().addTo(mapa);
let seleccionPrevia = null;      // selección de líneas Dbus antes de «Ver en el mapa», para devolverla al quitar

function abrirVista(v) {
  document.body.dataset.vista = v;
  document.querySelectorAll('.pestana-app').forEach((b) => (b.dataset.vista === v ? b.setAttribute('aria-current', 'page') : b.removeAttribute('aria-current')));
  $('#vista-lineas').hidden = v !== 'lineas';
  cerrarTarjeta();
  if (v === 'cerca') { cambiarTab('cerca'); alternarHoja(true); }
  else if (v === 'mapa') { cambiarTab('buses'); alternarHoja(false); }
  else if (v === 'lineas') {
    alternarHoja(false);
    if (!vl.grupo) cargarLineas([...(estado.visibles || ['dbus'])].find((g) => GRUPOS[g]) || 'dbus');
  }
}
document.querySelectorAll('.pestana-app').forEach((b) => b.addEventListener('click', () => abrirVista(b.dataset.vista)));

const colorLinea = (l) => l.color || (l.grupo === 'dbus' ? color(l.linea) : GRUPOS[l.grupo]?.color) || '#555';
const claveFav = (l) => `${l.operador}|${l.linea}`;
const esFavorita = (l) => vl.favoritas.some((f) => f.clave === claveFav(l));
function alternarFavoritaLinea(l) {
  vl.favoritas = esFavorita(l) ? vl.favoritas.filter((f) => f.clave !== claveFav(l))
    : [...vl.favoritas, { clave: claveFav(l), operador: l.operador, linea: l.linea, grupo: l.grupo, color: l.color,
      destinos: l.destinos || l.sentidos?.map((s) => s.destino) || [] }];
  localStorage.setItem('plataforma.favoritas', JSON.stringify(vl.favoritas));
  cargarFavoritas();
}

/* ------------------------------------------------------------------ favoritas en el mapa y en Cerca */
const REFRESCO_FAV_MS = 30000;
estado.fav = [];

async function cargarFavoritas() {
  if (!vl.favoritas.length) { estado.fav = []; pintarFavoritas(); return; }
  const q = new URLSearchParams(vl.favoritas.slice(0, 12).map((f) => ['l', `${f.operador}:${f.linea}`]));
  if (estado.yo) { q.set('lat', estado.yo.lat.toFixed(5)); q.set('lon', estado.yo.lon.toFixed(5)); }
  try {
    const r = await fetch(`/api/plan/favoritas?${q}`);
    if (!r.ok) throw new Error(r.status);
    estado.fav = (await r.json()).favoritas;
  } catch { /* se queda lo último que llegó */ }
  pintarFavoritas();
}

const textoMinutos = (x) => (x.minutos < 1 ? 'ahora' : x.minutos < 60 ? `${x.minutos} min` : x.hora);
// El sentido que antes sale desde tu parada (con ubicación) o desde la cabecera
const sentidoProximo = (f) => [...(f.sentidos || [])].filter((s) => s.proximas.length)
  .sort((a, b) => a.proximas[0].minutos - b.proximas[0].minutos)[0];

const textoDistancia = (m) => (m == null ? '' : m < 1000 ? `${m} m` : `${(m / 1000).toFixed(1)} km`);
// De dónde sale el número: «en Madrid 5 · 285 m» (tu parada más cercana) o «sale de Boulevard 9» (cabecera)
const textoDesde = (s) => (s.parada.distancia_m != null
  ? `en ${s.parada.nombre} · ${textoDistancia(s.parada.distancia_m)}` : `sale de ${s.parada.nombre}`);

function pintarFavoritas() {
  const fila = $('#favoritas-mapa');
  fila.innerHTML = estado.fav.map((f, i) => {
    const s = sentidoProximo(f);
    const x = s?.proximas[0];
    const frase = f.sin_servicio ? `Línea ${f.linea}: hoy no tiene servicio`
      : s ? `Línea ${f.linea} hacia ${s.destino}: ${x.minutos < 1 ? 'ahora' : `en ${textoMinutos(x)}`} ${textoDesde(s)}${x.tiempo_real ? ' (tiempo real)' : ' (horario)'}`
        : `Línea ${f.linea}: no hay más salidas hoy`;
    return `<button class="fav-chip${f.sin_servicio ? ' apagada' : ''}" data-i="${i}" aria-label="${esc(frase)}" title="${esc(frase)}">
      <span class="placa-linea" style="--c:${colorLinea(f)}">${esc(f.linea)}</span>
      <span class="fav-texto">${f.sin_servicio ? '<b>Hoy no</b><small>sin servicio</small>' : s
        ? `<b class="${x.tiempo_real ? 'real' : 'prog'}">${textoMinutos(x)} <span class="fav-hacia">→ ${esc(s.destino)}</span></b><small>${esc(textoDesde(s))}</small>`
        : '<b>—</b><small>no hay más hoy</small>'}</span></button>`;
  }).join('') + (estado.fav.length && !estado.yo
    ? '<button class="fav-chip fav-ubicacion" id="fav-ubicacion"><span class="fav-texto"><b>📍 Tu parada</b><small>contar desde aquí</small></span></button>' : '');
  fila.hidden = !estado.fav.length;
  requestAnimationFrame(() => fila.classList.toggle('desborda', fila.scrollWidth > fila.clientWidth + 2));
  fila.querySelectorAll('.fav-chip[data-i]').forEach((b) => b.addEventListener('click', () => {
    const f = estado.fav[b.dataset.i];
    if (!f.sin_servicio) verFavoritaEnMapa(f, sentidoProximo(f)?.destino);
  }));
  $('#fav-ubicacion')?.addEventListener('click', () => { abrirVista('cerca'); pedirUbicacion(); });

  const caja = $('#cerca-favoritas');
  caja.hidden = !estado.fav.length;
  caja.innerHTML = `<h3 class="cf-titulo">Tus líneas ${estado.yo ? '<small>desde tu parada más cercana</small>' : '<small>desde la cabecera · usa tu ubicación para ver tu parada</small>'}</h3>`
    + estado.fav.map((f) => `<div class="cf-linea">
      <span class="placa-linea" style="--c:${colorLinea(f)}">${esc(f.linea)}</span>
      <div class="cf-sentidos">${f.sin_servicio ? '<p class="cf-nota">Sin servicio hoy</p>' : f.sentidos.map((s) => {
        const conAviso = avisoDe(s.parada.id, f.linea, s.destino);
        return `<div class="cf-fila">
        <button class="cf-sentido" data-id="${esc(s.parada.id)}" data-lat="${s.parada.lat}" data-lon="${s.parada.lon}" data-grupo="${esc(f.grupo)}" data-modo="${esc(f.modo || 'bus')}">
          <span class="cf-texto"><b>Hacia ${esc(s.destino)}</b><small>${esc(textoDesde(s))}</small></span>
          <span class="vl-proximas">${s.proximas.length ? s.proximas.map((x, k) => `<span class="${x.tiempo_real ? 'real' : 'prog'}${k ? ' segunda' : ''}">${textoMinutos(x)}</span>`).join('') : '<small>sin más hoy</small>'}</span>
        </button>
        <button class="cf-aviso" aria-pressed="${!!conAviso}" data-parada="${esc(s.parada.id)}" data-nombre="${esc(s.parada.nombre)}" data-linea="${esc(f.linea)}" data-destino="${esc(s.destino)}"
          aria-label="${conAviso ? 'Quitar el aviso' : `Avísame ${AVISO_MIN} min antes`} del ${esc(f.linea)} hacia ${esc(s.destino)} en ${esc(s.parada.nombre)}"
          ${s.proximas.length ? '' : 'disabled'}>${CAMPANA}</button></div>`;
      }).join('')}</div></div>`).join('')
    + (estado.avisos.length ? `<p class="cf-nota">🔔 Te avisamos ${AVISO_MIN} min antes mientras la app esté abierta.</p>` : '');
  caja.querySelectorAll('.cf-sentido').forEach((b) => b.addEventListener('click', () => abrirParadaDe({
    id: b.dataset.id, lat: Number(b.dataset.lat), lon: Number(b.dataset.lon), grupo: b.dataset.grupo,
    tipo: b.dataset.modo === 'bus' ? 'bus' : 'tren' })));
  caja.querySelectorAll('.cf-aviso').forEach((b) => b.addEventListener('click', () => alternarAviso(b.dataset)));
}

/* ------------------------------------------------------------------ avisos «tu bus pasa en 5 min» (con la app abierta) */
const AVISO_MIN = 5;
const AVISO_CADUCA_MS = 3 * 3600 * 1000;    // un aviso olvidado no salta horas después
const MAX_AVISOS = 5;
const CAMPANA = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 22a2.5 2.5 0 0 0 2.4-2h-4.8a2.5 2.5 0 0 0 2.4 2zm7-6V11a7 7 0 0 0-5.5-6.8V3.5a1.5 1.5 0 0 0-3 0v.7A7 7 0 0 0 5 11v5l-2 2v1h18v-1z"/></svg>';
estado.avisos = (() => { try { return JSON.parse(localStorage.getItem('plataforma.avisos')) || []; } catch { return []; } })()
  .filter((a) => Date.now() - a.creado < AVISO_CADUCA_MS);
const guardarAvisos = () => localStorage.setItem('plataforma.avisos', JSON.stringify(estado.avisos));
const avisoDe = (parada, linea, destino) => estado.avisos.find((a) => a.parada === parada && a.linea === linea && a.destino === destino);

function mostrarToast(texto) {
  const t = $('#toast');
  t.textContent = texto;
  t.hidden = false;
  clearTimeout(estado.toastTimer);
  estado.toastTimer = setTimeout(() => { t.hidden = true; }, 6000);
}

function alternarAviso({ parada, nombre, linea, destino }) {
  const ya = avisoDe(parada, linea, destino);
  if (ya) {
    estado.avisos = estado.avisos.filter((a) => a !== ya);
    mostrarToast('Aviso quitado.');
  } else {
    estado.avisos = [...estado.avisos, { parada, nombre, linea, destino, creado: Date.now() }].slice(-MAX_AVISOS);
    // Notificación del sistema solo si el navegador la permite (https o localhost); si no, aviso dentro de la app.
    // Sin esperar la respuesta: el aviso queda guardado aunque el permiso tarde o no llegue.
    if ('Notification' in window && window.isSecureContext && Notification.permission === 'default') {
      Notification.requestPermission().catch(() => { /* sin permiso: aviso dentro de la app */ });
    }
    mostrarToast(`Te avisaremos ${AVISO_MIN} min antes de que el ${linea} hacia ${destino} pase por ${nombre}. Deja la app abierta.`);
  }
  guardarAvisos();
  pintarFavoritas();
  comprobarAvisos();
}

// Una comprobación cada vez: dos a la vez podrían notificar dos veces el mismo aviso
async function comprobarAvisos() {
  if (estado.comprobandoAvisos) { estado.repetirAvisos = true; return; }
  estado.comprobandoAvisos = true;
  try { await comprobarAvisosUnaVez(); } finally { estado.comprobandoAvisos = false; }
  if (estado.repetirAvisos) { estado.repetirAvisos = false; comprobarAvisos(); }
}

async function comprobarAvisosUnaVez() {
  const antes = estado.avisos.length;
  estado.avisos = estado.avisos.filter((a) => Date.now() - a.creado < AVISO_CADUCA_MS);
  for (const a of [...estado.avisos]) {
    let d;
    try { const r = await fetch(`/api/plan/parada?id=${encodeURIComponent(a.parada)}`); if (!r.ok) continue; d = await r.json(); } catch { continue; }
    const x = d.lineas.find((l) => l.linea === a.linea && l.destino === a.destino)?.pasos[0];
    if (!x || x.minutos > AVISO_MIN) continue;
    const texto = `${a.linea} hacia ${a.destino}: ${x.minutos < 1 ? 'llega ahora' : `llega en ${x.minutos} min`} a ${a.nombre}`;
    if ('Notification' in window && Notification.permission === 'granted') {
      try { new Notification('Tu bus está cerca', { body: texto, tag: `${a.parada}|${a.linea}|${a.destino}` }); } catch { /* algunos móviles solo desde service worker */ }
    }
    mostrarToast(`🔔 ${texto}`);
    navigator.vibrate?.([200, 100, 200]);
    estado.avisos = estado.avisos.filter((b) => b !== a);       // de un solo uso
  }
  guardarAvisos();
  if (estado.avisos.length !== antes) pintarFavoritas();        // la campana vuelve a gris
}
setInterval(comprobarAvisos, REFRESCO_FAV_MS);

/* ------------------------------------------------------------------ compartir favoritas con un enlace (sin cuentas) */
const PATRON_FAV = /^[\w.\-]+:[\w.\- ]+$/;

async function compartirFavoritas() {
  const url = new URL(location.origin + location.pathname);
  url.searchParams.set('favoritas', vl.favoritas.map((f) => `${f.operador}:${f.linea}`).join(','));
  const texto = `Mis líneas: ${vl.favoritas.map((f) => f.linea).join(', ')}`;
  try {
    if (navigator.share) await navigator.share({ title: 'Gipuzkoa en tiempo real', text: texto, url: url.href });
    else { await navigator.clipboard.writeText(url.href); mostrarToast('Enlace copiado: ábrelo en el otro móvil para añadir tus favoritas.'); }
  } catch { prompt('Copia este enlace y ábrelo en el otro móvil:', url.href); }
}

async function importarFavoritas() {
  const url = new URL(location);
  const valor = url.searchParams.get('favoritas');
  if (!valor) return;
  url.searchParams.delete('favoritas');
  history.replaceState(null, '', url);
  const pedidas = [...new Set(valor.split(','))].filter((x) => x.length <= 100 && PATRON_FAV.test(x)).slice(0, 12)
    .filter((x) => !vl.favoritas.some((f) => f.clave === x.replace(':', '|')));
  if (!pedidas.length) { mostrarToast('Esas favoritas ya las tenías.'); return; }
  let datos = [];
  try {
    const r = await fetch(`/api/plan/favoritas?${new URLSearchParams(pedidas.map((x) => ['l', x]))}`);
    if (r.ok) datos = (await r.json()).favoritas;
  } catch { /* se añaden sin destinos */ }
  pedidas.forEach((x, i) => {
    const [operador, linea] = x.split(':');
    const d = datos[i] || {};
    vl.favoritas.push({ clave: `${operador}|${linea}`, operador, linea, grupo: d.grupo, color: d.color,
      destinos: (d.sentidos || []).map((s) => s.destino) });
  });
  vl.favoritas = vl.favoritas.slice(0, 12);
  localStorage.setItem('plataforma.favoritas', JSON.stringify(vl.favoritas));
  mostrarToast(`Añadidas ${pedidas.length} favoritas.`);
  cargarFavoritas();
}

async function verFavoritaEnMapa(f, destino) {
  try {
    const r = await fetch(`/api/plan/linea?operador=${encodeURIComponent(f.operador)}&linea=${encodeURIComponent(f.linea)}`);
    if (!r.ok) throw new Error(r.status);
    const d = await r.json();
    verLineaEnMapa(d, d.sentidos.find((s) => s.destino === destino) || d.sentidos[0]);
  } catch { /* sin conexión: no se dibuja */ }
}

async function cargarLineas(grupo) {
  vl.grupo = grupo; vl.detalle = null; vl.filtro = '';
  pintarCabezaLineas();
  $('#vl-cuerpo').innerHTML = '<p class="vl-nota">Cargando líneas…</p>';
  try {
    const r = await fetch(`/api/plan/lineas?grupo=${encodeURIComponent(grupo)}`);
    if (!r.ok) throw new Error(r.status);
    vl.lista = (await r.json()).lineas;
  } catch { vl.lista = []; $('#vl-cuerpo').innerHTML = '<p class="vl-nota">No se pudieron cargar las líneas.</p>'; return; }
  pintarListaLineas();
}

function pintarCabezaLineas() {
  $('#vl-cabeza').innerHTML = `<div class="vl-operadores" role="tablist" aria-label="Operador">${Object.entries(GRUPOS).map(([g, info]) =>
    `<button role="tab" class="vl-op" data-grupo="${g}" aria-selected="${g === vl.grupo}">
       <span class="muestra icono-parada g-${g}"><span class="ip"></span></span>${esc(info.nombre)}</button>`).join('')}</div>
    <label class="vl-buscar"><span class="sr">Buscar línea</span>
      <input id="vl-buscador" type="search" placeholder="Busca una línea o un destino" autocomplete="off" value="${esc(vl.filtro)}"></label>`;
  $('#vl-cabeza').querySelectorAll('.vl-op').forEach((b) => b.addEventListener('click', () => cargarLineas(b.dataset.grupo)));
  $('#vl-buscador').addEventListener('input', (e) => { vl.filtro = e.target.value; vl.detalle ? null : pintarListaLineas(); });
}

function filaLinea(l) {
  const destinos = (l.destinos || []).slice(0, 2).join(' ↔ ');
  const plano = (t) => (t || '').toLowerCase().replace(/[^a-z0-9ñ]/g, '');
  const nombre = l.nombre && !plano(destinos).includes(plano(l.nombre)) ? l.nombre : '';
  return `<li><button class="vl-linea" data-operador="${esc(l.operador)}" data-linea="${esc(l.linea)}">
      <span class="placa-linea" style="--c:${colorLinea(l)}">${esc(l.linea)}</span>
      <span class="vl-texto"><b>${esc(destinos || l.nombre || 'Línea ' + l.linea)}</b>${nombre && destinos ? `<small>${esc(nombre)}</small>` : ''}</span>
      <span class="vl-flecha" aria-hidden="true">›</span></button></li>`;
}

function pintarListaLineas() {
  const q = vl.filtro.trim().toLowerCase();
  const coincide = (l) => !q || l.linea.toLowerCase().startsWith(q) || (l.nombre || '').toLowerCase().includes(q)
    || (l.destinos || []).some((d) => d.toLowerCase().includes(q));
  const favs = vl.favoritas.filter(coincide);
  const lista = vl.lista.filter(coincide);
  $('#vl-cuerpo').innerHTML = (favs.length ? `<div class="vl-titulo-fila"><h2 class="vl-titulo">Tus favoritas</h2><button class="boton-texto vl-compartir" id="vl-compartir">Compartir</button></div><ul class="vl-lista">${favs.map(filaLinea).join('')}</ul>` : '')
    + `<h2 class="vl-titulo">${esc(GRUPOS[vl.grupo]?.nombre || '')} · ${lista.length} líneas</h2>`
    + (lista.length ? `<ul class="vl-lista">${lista.map(filaLinea).join('')}</ul>` : '<p class="vl-nota">Ninguna línea coincide.</p>');
  $('#vl-cuerpo').querySelectorAll('.vl-linea').forEach((b) => b.addEventListener('click', () => abrirLinea(b.dataset.operador, b.dataset.linea)));
  $('#vl-compartir')?.addEventListener('click', compartirFavoritas);
}

async function abrirLinea(operador, linea) {
  $('#vl-cuerpo').innerHTML = '<p class="vl-nota">Cargando la línea…</p>';
  try {
    const r = await fetch(`/api/plan/linea?operador=${encodeURIComponent(operador)}&linea=${encodeURIComponent(linea)}`);
    if (!r.ok) throw new Error(r.status);
    vl.detalle = await r.json();
    vl.sentido = 0;
  } catch { $('#vl-cuerpo').innerHTML = '<p class="vl-nota">No se pudo cargar la línea.</p>'; return; }
  pintarDetalle();
  $('#vl-cuerpo').scrollTop = 0;
}

function pintarDetalle() {
  const d = vl.detalle, s = d.sentidos[vl.sentido];
  const fav = esFavorita(d);
  const ahora = new Date();
  const hhmmAhora = `${String(ahora.getHours()).padStart(2, '0')}:${String(ahora.getMinutes()).padStart(2, '0')}`;
  const proxima = s.horario.findIndex((h) => h >= hhmmAhora);
  $('#vl-cuerpo').innerHTML = `
    <button class="vl-volver" id="vl-volver">‹ Todas las líneas</button>
    <div class="vl-ficha">
      <span class="placa-linea grande" style="--c:${colorLinea(d)}">${esc(d.linea)}</span>
      <div class="vl-texto"><b>${esc(d.nombre || s.destino)}</b><small>${esc(d.operador_nombre)}</small></div>
      <button class="vl-estrella" id="vl-fav" aria-pressed="${fav}" aria-label="${fav ? 'Quitar de' : 'Añadir a'} favoritas">${ESTRELLA_LLENA}</button>
    </div>
    ${d.sentidos.length > 1 ? `<div class="vl-sentidos${d.sentidos.length > 2 ? ' muchos' : ''}" role="tablist" aria-label="Sentido">${d.sentidos.map((x, i) =>
      `<button role="tab" class="vl-sentido" data-i="${i}" aria-selected="${i === vl.sentido}">Hacia ${esc(x.destino)}</button>`).join('')}</div>` : ''}
    <button class="boton-principal vl-mapa" id="vl-ver-mapa">Ver el recorrido en el mapa</button>
    <h2 class="vl-titulo">Paradas</h2>
    <ol class="vl-paradas" style="--c:${colorLinea(d)}">${s.paradas.map((p, i) => `<li>
      <span class="vl-punto" aria-hidden="true"></span>
      <span class="vl-parada">${esc(p.nombre)}</span>
      <span class="vl-proximas">${i === s.paradas.length - 1 ? '<small>Final</small>' : p.proximas.length ? p.proximas.map((x, k) =>
        `<span class="${x.tiempo_real ? 'real' : 'prog'}${k ? ' segunda' : ''}">${x.minutos < 1 ? 'ahora' : x.minutos < 60 ? `${x.minutos} min` : x.hora}</span>`).join('') : '<small>—</small>'}</span>
    </li>`).join('')}</ol>
    <details class="vl-horario"${s.horario.length <= 40 ? ' open' : ''}><summary>Horario de hoy desde ${esc(s.paradas[0]?.nombre || '')} · ${s.horario.length} salidas</summary>
      <div class="vl-horas">${s.horario.map((h, i) => `<span class="${i < proxima ? 'pasada' : i === proxima ? 'siguiente' : ''}">${h}</span>`).join('')}</div></details>
    <p class="vl-nota">En negrita, la hora prevista con tiempo real; en gris, el horario.</p>`;
  $('#vl-volver').onclick = () => { vl.detalle = null; pintarListaLineas(); };
  $('#vl-fav').onclick = () => { alternarFavoritaLinea(d); pintarDetalle(); };
  $('#vl-ver-mapa').onclick = () => verLineaEnMapa(d, s);
  document.querySelectorAll('.vl-sentido').forEach((b) => b.addEventListener('click', () => { vl.sentido = Number(b.dataset.i); pintarDetalle(); }));
}

function verLineaEnMapa(d, s) {
  capaLineaSel.clearLayers();
  const c = colorLinea(d);
  const pane = 'lineaSel';
  const traza = L.polyline(s.trazado, { pane, color: '#fff', weight: 9, opacity: 0.9, interactive: false }).addTo(capaLineaSel);
  L.polyline(s.trazado, { pane, color: c, weight: 5, opacity: 1, interactive: false }).addTo(capaLineaSel);
  s.paradas.forEach((p) => L.circleMarker([p.lat, p.lon], { pane, radius: 6, color: c, weight: 3, fillColor: '#fff', fillOpacity: 1 })
    .bindTooltip(esc(p.nombre)).on('click', () => abrirParadaDe({ ...p, grupo: d.grupo, tipo: d.modo === 'bus' ? 'bus' : 'tren' })).addTo(capaLineaSel));
  // En Dbus, además, solo los autobuses de esa línea; el resto del mapa se atenúa
  if (d.grupo === 'dbus') { if (seleccionPrevia === null) seleccionPrevia = [...estado.seleccion]; cambiarSeleccion([d.linea]); }
  document.body.classList.add('linea-enfocada');
  document.body.classList.toggle('otros-vehiculos', d.grupo !== 'dbus');   // sin filtro propio: se atenúan
  abrirVista('mapa');
  mapa.fitBounds(traza.getBounds(), { paddingTopLeft: [30, 70], paddingBottomRight: [70, 150] });   // libre de la tarjeta y los controles
  const aviso = $('#linea-en-mapa');
  aviso.innerHTML = `<span class="placa-linea" style="--c:${c}">${esc(d.linea)}</span><span>Hacia ${esc(s.destino)}</span>
    <button id="quitar-linea" aria-label="Quitar el recorrido">×</button>`;
  aviso.hidden = false;
  $('#quitar-linea').onclick = () => {
    capaLineaSel.clearLayers(); aviso.hidden = true; document.body.classList.remove('linea-enfocada', 'otros-vehiculos');
    if (seleccionPrevia !== null) { cambiarSeleccion(seleccionPrevia); seleccionPrevia = null; }
  };
}

/* ------------------------------------------------------------------ arranque */
importarFavoritas();
cargarFavoritas();
setInterval(cargarFavoritas, REFRESCO_FAV_MS);
(async function iniciar() {
  try { estado.rutas = await (await fetch('/api/rutas')).json(); } catch { estado.rutas = []; }
  await refrescar();
  cargarFavoritas();
  pintarChips();
  cargarTrazados();
  setInterval(refrescar, REFRESCO_MS);
  setInterval(actualizarEdades, 1000);
  if (params.get('tab') === 'cerca') { cambiarTab('cerca'); alternarHoja(true); }
  const demo = params.get('yo');                 // ?yo=lat,lon para enseñar la maqueta con un punto fijo
  if (demo) {
    const [la, lo] = demo.split(',').map(Number);
    if (Number.isFinite(la) && Number.isFinite(lo)) { cambiarTab('cerca'); alternarHoja(true); fijarUbicacion(la, lo, true); }
  }
})();
