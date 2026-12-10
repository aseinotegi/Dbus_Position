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
// Vehículos vistos desde arriba, con el frente hacia el norte (se rotan con el rumbo). Usuario (9/12/2026): imágenes
// propias de autobús de Dbus, Renfe y Euskotren en vez de recuadros; la línea va en una placa de su color encima.
const IMG_VEHICULO = { dbus: 'vehiculos/bus.webp', renfe: 'vehiculos/renfe.webp', euskotren: 'vehiculos/euskotren.webp' };
const imgVehiculo = (grupo) => `<img class="vehiculo" src="${IMG_VEHICULO[grupo]}" alt="" draggable="false">`;

const $ = (s) => document.querySelector(s);
const esc = (t) => String(t ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const color = (l) => HEX[l] || PALETA[[...String(l)].reduce((a, c) => a + c.charCodeAt(0), 0) % PALETA.length];

const params = new URLSearchParams(location.search);
// En Mapa no hay hoja con el recuento de vehículos (dato interno): solo con ?diag=1
document.body.dataset.vista = 'mapa';
document.body.classList.toggle('diag', params.has('diag'));
const estado = {
  rutas: [],
  seleccion: new Set((params.get('lineas') || '').split(',').filter(Boolean)), // vacía = todas con GPS
  favoritas: null,
  datos: null, recibido: 0, errorServidor: null,
  marcadores: new Map(), capasLinea: {}, paradasLinea: {},
  todas: [],                                   // paradas de todos los operadores (planificador)
  tab: 'buses',
  fantasmas: new Map(),                        // id -> {marker, linea}: posición estimada
  verEstimacion: localStorage.getItem('mapa-buses.estimacion') !== 'no',   // por defecto, estimada: el GPS llega con ~2 min
  yo: null, yoMarker: null, capaCerca: L.layerGroup(), cerca: null, cercaTimer: null,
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
    const re = await fetch(ESTILOS[fondo] || ESTILOS.color);
    if (!re.ok) throw new Error(`HTTP ${re.status}`);
    const estilo = await re.json();
    estilo.layers = estilo.layers.filter((c) => !String(c['source-layer'] || '').startsWith('poi'));
    await usarFondoPropio(estilo);
    L.maplibreGL({ style: estilo, attribution: CREDITO }).addTo(mapa);
  } catch (e) {
    console.warn('Fondo vectorial no disponible; se usa OpenStreetMap', e);
    fondoOsm();
  }
})();
mapa.attributionControl.addAttribution('Datos: operadores vía Moveuskadi y Open Data Euskadi');
mapa.attributionControl.addAttribution(`<a href="#" data-info>${t('Información')}</a>`);
// En el móvil, los créditos plegados en un botón «i» abajo a la derecha: el texto entero ocupaba una franja del mapa.
// Se despliegan al tocarlo (OpenStreetMap y los operadores siguen acreditados, a un toque)
if (matchMedia('(max-width: 899px)').matches) {
  mapa.attributionControl.setPosition('bottomright');
  const creditos = mapa.attributionControl.getContainer();
  creditos.classList.add('compacta');
  creditos.setAttribute('role', 'button');
  creditos.setAttribute('aria-label', 'Créditos del mapa');
  creditos.tabIndex = 0;
  L.DomEvent.on(creditos, 'click', (e) => {
    if (e.target.closest('[data-info]')) { L.DomEvent.stop(e); creditos.classList.remove('abierta'); abrirVista('info'); return; }
    if (e.target.closest('a') && creditos.classList.contains('abierta')) return;   // los enlaces, si está abierta
    L.DomEvent.stop(e);
    creditos.classList.toggle('abierta');
  });
}
mapa.createPane('paradas').style.zIndex = 450;   // encima de los recorridos, debajo de los buses
const capaBuses = L.layerGroup().addTo(mapa);
// Con el mapa alejado (toda la red), las etiquetas «hace X min» saturan: solo se muestran de cerca
// Durante el zoom no se animan los buses (si no, se deslizarían desde su posición anterior en pantalla)
mapa.on('zoomstart', () => document.getElementById('mapa').classList.add('zoom'));
mapa.on('zoomend', () => document.getElementById('mapa').classList.remove('zoom'));
const ajustarEtiquetas = () => document.getElementById('mapa').classList.toggle('lejos', mapa.getZoom() < 15);
mapa.on('zoomend', ajustarEtiquetas);
ajustarEtiquetas();
// Largo dibujado de los vehículos (px) según el zoom. A escala real un autobús de 12 m mide ~7 px a zoom 16 (1,7 m
// por píxel): se agranda lo justo para reconocerlo, sin que parezca tan largo como un tren. Usuario (9/12/2026): con
// 54 px fijos el autobús medía unos 94 m en el barrio.
const LARGO_VEHICULO = { bus: [[0, 18], [15, 22], [16, 26], [17, 32], [18, 40]], tren: [[0, 30], [15, 36], [16, 44], [17, 54], [18, 66]] };
const largoVehiculo = (tipo, z) => LARGO_VEHICULO[tipo].filter(([desde]) => z >= desde).pop()[1];
function ajustarVehiculos() {
  const z = mapa.getZoom(), caja = document.getElementById('mapa');
  caja.style.setProperty('--largo-bus', `${largoVehiculo('bus', z)}px`);
  caja.style.setProperty('--largo-tren', `${largoVehiculo('tren', z)}px`);
}
mapa.on('zoomend', ajustarVehiculos);
ajustarVehiculos();
// Los números de Cerca solo en la pestaña Cerca (al volver a Mapa se quedaban): ver abrirVista

$('#btn-mas').onclick = () => mapa.zoomIn();
$('#btn-menos').onclick = () => mapa.zoomOut();
// ⌖ solo te centra en el mapa (la ubicación se pide al empezar; si no la hay, se vuelve a pedir una vez)
$('#btn-ubicacion').onclick = () => {
  if (estado.yo) mapa.setView([estado.yo.lat, estado.yo.lon], Math.max(mapa.getZoom(), 16));
  else if (estado.ubicacionDenegada) avisoBreve('Ubicación desactivada: actívala en el navegador para centrar el mapa en ti.');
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
function relojAhora() {
  const d = estado.datos;
  return d ? Date.parse(d.reloj_utc) + (performance.now() - estado.recibido) * (d.ritmo || 1) : Date.now();
}
const edadS = (gps) => Math.max(0, (relojAhora() - Date.parse(gps)) / 1000);
const esAntiguo = (s) => s > (estado.datos?.umbral_antiguo_s ?? 300);
const hace = (s) => (s < 60 ? t('hace <1 min') : s < 3600 ? t('hace {n} min', { n: Math.floor(s / 60) }) : t('hace {n} h', { n: Math.floor(s / 3600) }));
const horaLocal = (utc) => new Date(utc).toLocaleTimeString('es-ES', { hour: '2-digit', minute: '2-digit' });
const metros = (m) => (m == null ? '' : m < 1000 ? `${Math.round(m / 10) * 10} m` : `${(m / 1000).toFixed(1).replace('.', ',')} km`);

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
// De lejos, burbujas con cuántas paradas (o buses) hay; al acercarse se abren y se ve el detalle. Una burbuja por
// operador, con su color, para que se distinga qué hay en cada zona. Solo los operadores elegidos.
// En este orden en todas partes (menú, bienvenida, Líneas): de Donostia hacia la provincia (decisión del 7/12/2026)
const GRUPOS = {
  dbus: { nombre: 'Dbus', detalle: 'Autobús de Donostia', color: '#0a67b5' },
  bici: { nombre: 'Bici', detalle: 'dBizi y bidegorris', color: '#0e9f8e' },
  euskotren: { nombre: 'Euskotren', detalle: 'Topo y tren', color: '#1747a6' },
  lurraldebus: { nombre: 'Lurraldebus', detalle: 'Autobús por Gipuzkoa', color: '#3f8a2b' },
  renfe: { nombre: 'Renfe', detalle: 'Cercanías', color: '#d52b1e' },
  urbano: { nombre: 'Urbanos', detalle: 'Irun, Errenteria, Hernani…', color: '#e07b12' },
};
// Los que tienen líneas (pestaña Líneas, «¿De dónde a dónde?»): la bici no
const GRUPOS_LINEAS = Object.keys(GRUPOS).filter((g) => g !== 'bici');
const GLIFO = {
  bus: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M7 3h10a3 3 0 0 1 3 3v10a2 2 0 0 1-1 1.73V19.5a1.5 1.5 0 0 1-3 0V18H8v1.5a1.5 1.5 0 0 1-3 0v-1.77A2 2 0 0 1 4 16V6a3 3 0 0 1 3-3zm-.5 3.5v5h11v-5h-11zm1.25 7a1.25 1.25 0 1 0 0 2.5 1.25 1.25 0 0 0 0-2.5zm8.5 0a1.25 1.25 0 1 0 0 2.5 1.25 1.25 0 0 0 0-2.5z"/></svg>',
  bici: '<svg viewBox="0 0 24 24" aria-hidden="true" class="glifo-bici"><circle cx="5.5" cy="16" r="3.6"/><circle cx="18.5" cy="16" r="3.6"/><path d="M5.5 16 9.2 8.5h6.3L18.5 16M9.2 8.5 12.3 16l3.2-7.5M8 5.5h3"/></svg>',
  tren: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M8 2h8a4 4 0 0 1 4 4v9a3 3 0 0 1-2.2 2.9l1.7 2.6h-2.4L15.6 18H8.4l-1.5 2.5H4.5l1.7-2.6A3 3 0 0 1 4 15V6a4 4 0 0 1 4-4zm-1.5 4.5V11h11V6.5h-11zM8 13.5a1.3 1.3 0 1 0 0 2.6 1.3 1.3 0 0 0 0-2.6zm8 0a1.3 1.3 0 1 0 0 2.6 1.3 1.3 0 0 0 0-2.6z"/></svg>',
};
const iconos = {};
const iconoParada = (grupo, tipo) => (iconos[grupo + tipo] ||= L.divIcon({
  className: `icono-parada g-${grupo} t-${tipo}`, iconSize: [28, 28], iconAnchor: [14, 14],
  html: `<div class="ip">${GLIFO[tipo] || GLIFO.bus}</div>`,
}));
const ZOOM_DETALLE_PARADAS = 16, ZOOM_DETALLE_BUSES = 15, ZOOM_DETALLE_TRENES = 14;
// A zoom 13 había medio centenar de burbujas con número (paradas de cinco operadores, autobuses y trenes) y no se
// sabía qué contaba cada una. Ahora las paradas de autobús solo aparecen de cerca (zoom 15), una a una y sin burbujas;
// las estaciones de tren, pocas y útiles para orientarse, siempre. Las únicas burbujas con número son de vehículos.
const ZOOM_PARADAS_BUS = 15, ZOOM_ESTACIONES = 11;
const nuevoCluster = (grupo, zoomDetalle, buses) => L.markerClusterGroup({
  chunkedLoading: true, showCoverageOnHover: false, spiderfyOnMaxZoom: false, maxClusterRadius: 60,
  disableClusteringAtZoom: zoomDetalle, clusterPane: 'paradas',
  iconCreateFunction: (c) => L.divIcon({ className: `cluster g-${grupo}${buses ? ' buses' : ''}`, iconSize: [44, 44],
    html: `<span><b>${c.getChildCount()}</b>${buses ? `<small>${t('buses')}</small>` : ''}</span>` }),
});
estado.clusters = Object.fromEntries(Object.keys(GRUPOS).map((g) => [g, nuevoCluster(g, ZOOM_PARADAS_BUS)]));
estado.capasEstacion = Object.fromEntries(Object.keys(GRUPOS).map((g) => [g, L.layerGroup()]));

// Qué capas de paradas se ven: por operador activo y por zoom
function actualizarParadasPorZoom() {
  const z = mapa.getZoom(), foco = !!lineaFoco();             // con una línea elegida, sin paradas generales
  for (const g of Object.keys(GRUPOS)) {
    (!foco && verGrupo(g) && z >= ZOOM_PARADAS_BUS) ? estado.clusters[g].addTo(mapa) : estado.clusters[g].remove();
    (!foco && verGrupo(g) && z >= ZOOM_ESTACIONES) ? estado.capasEstacion[g].addTo(mapa) : estado.capasEstacion[g].remove();
  }
  const hayBus = ['dbus', 'lurraldebus', 'urbano'].some(verGrupo);
  $('#aviso-zoom').hidden = !(!foco && hayBus && z < ZOOM_PARADAS_BUS && document.body.dataset.vista !== 'lineas');
}
mapa.on('zoomend', actualizarParadasPorZoom);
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
// Renfe con su GPS; Euskotren con su posición estimada (horario + retraso real), cada 30 s
const clustersTrenes = {};          // de lejos, también agrupados por operador
const clusterTrenes = (g) => (clustersTrenes[g] ||= nuevoCluster(g, ZOOM_DETALLE_TRENES).addTo(mapa));
const REFRESCO_TRENES_MS = 30000;
async function cargarTrenes() {
  try {
    const r = await fetch('/api/plan/vehiculos');
    if (!r.ok) return;
    estado.trenes = (await r.json()).vehiculos || [];
    if (!estado.vias && !estado.viasCargando) cargarVias();
    if (estado.vias === false && (!estado.lineasTren || Date.now() - (estado.lineasTrenT || 0) > 3600 * 1000)) { estado.lineasTrenT = Date.now(); cargarLineasTren(); }
    pintarTrenes();
    if (estado.datos) pintarLista(estado.datos.vehiculos.filter((v) => visible(v.linea) && vehiculoEnMapa('dbus', v.linea, v.viaje_id)));
    pintarTramos?.();
  } catch { /* sin planificador: no hay trenes */ }
}
// En los trenes sí se pinta el recorrido (en los autobuses sería un caos): la línea entera, sutil, y de cada tren a su
// próxima estación, claro. El tramo lo calcula el planificador por el trazado del viaje.
const GRUPOS_TREN = ['euskotren', 'renfe'];
const capaSiguiente = L.layerGroup().addTo(mapa);
const capaLineasTren = L.layerGroup().addTo(mapa);
estado.lineasTren = null;                       // [{grupo, linea, color, trazados}] (una vez por hora)

async function cargarLineasTren() {
  const salida = [];
  for (const g of GRUPOS_TREN) {
    try {
      const rl = await fetch(`/api/plan/lineas?grupo=${g}`);
      if (!rl.ok) throw new Error(`HTTP ${rl.status}`);
      const lineas = (await rl.json()).lineas;
      for (const l of lineas) {
        const rd = await fetch(`/api/plan/linea?operador=${encodeURIComponent(l.operador)}&linea=${encodeURIComponent(l.linea)}`);
        if (!rd.ok) continue;                 // una línea que falla no quita las demás
        const d = await rd.json();
        const vistos = new Set();
        // Sin trazado en los datos, el planificador une las estaciones en línea recta: eso no es la vía y no se pinta
        const esDeParadas = (s) => s.trazado.length === s.paradas.length
          && s.trazado.every((q, i) => Math.abs(q[0] - s.paradas[i].lat) < 1e-5 && Math.abs(q[1] - s.paradas[i].lon) < 1e-5);
        const trazados = d.sentidos.filter((s) => !esDeParadas(s)).map((s) => s.trazado).filter((t) => {
          const firma = `${t.length}|${t[0]}|${t[t.length - 1]}`, inversa = `${t.length}|${t[t.length - 1]}|${t[0]}`;
          if (vistos.has(firma) || vistos.has(inversa)) return false;     // ida y vuelta por la misma vía: una vez
          vistos.add(firma);
          return true;
        });
        salida.push({ grupo: g, linea: l.linea, color: colorLinea({ ...l, grupo: g }), trazados });
      }
    } catch { /* sin planificador: sin recorridos de tren */ }
  }
  estado.lineasTren = salida;
  estado.redVias = {};
  pintarLineasTren();
}

// Cada línea y cada destino traen su trazado (la E1 tiene 8) y varias líneas comparten vía: pintados todos parecían
// muchas vías paralelas. Se unen en UNA red de vías por operador: se recorre cada trazado cada 25 m (el más largo
// primero) y solo se añade lo que no esté ya pintado a menos de ~60 m; los ramales se enganchan a la red sin huecos.
const VIA_PASO_M = 25, VIA_CELDA = 0.00025;          // ~28 m de latitud por celda; se miran también las vecinas
function remuestrear(t, paso) {
  const salida = [t[0]];
  let resto = 0;
  for (let i = 1; i < t.length; i++) {
    const a = L.latLng(t[i - 1]), b = L.latLng(t[i]), d = a.distanceTo(b);
    let s = paso - resto;
    while (s <= d) { const f = s / d; salida.push([a.lat + (b.lat - a.lat) * f, a.lng + (b.lng - a.lng) * f]); s += paso; }
    resto = d - (s - paso);
  }
  salida.push(t[t.length - 1]);
  return salida;
}
function redDeVias(trazados) {
  const ocupadas = new Set();
  const celda = (p) => [Math.floor(p[0] / VIA_CELDA), Math.floor(p[1] / VIA_CELDA)];
  const ocupada = (p) => { const [i, j] = celda(p); for (let a = -1; a <= 1; a++) for (let b = -1; b <= 1; b++) if (ocupadas.has(`${i + a},${j + b}`)) return true; return false; };
  const largo = (t) => t.reduce((s, p, i) => (i ? s + L.latLng(t[i - 1]).distanceTo(p) : 0), 0);
  const lineas = [];
  for (const t of [...trazados].filter((x) => x?.length > 1).sort((x, y) => largo(y) - largo(x))) {
    const pts = remuestrear(t, VIA_PASO_M);
    let tramo = [], anterior = null;
    for (const p of pts) {
      if (ocupada(p)) {
        if (tramo.length) { tramo.push(p); if (tramo.length > 1) lineas.push(tramo); tramo = []; }   // hasta la red
      } else {
        if (!tramo.length && anterior) tramo.push(anterior);                                         // desde la red
        tramo.push(p);
      }
      anterior = p;
    }
    if (tramo.length > 1) lineas.push(tramo);
    pts.forEach((p) => { const [i, j] = celda(p); ocupadas.add(`${i},${j}`); });
  }
  return lineas;
}

// Vías reales de OpenStreetMap (v0.51.0): una línea por vía física y operador. Los trazados GTFS (uno por línea y
// destino, algo desplazados entre sí) daban vías paralelas que se cortaban y rectas donde solo hay estaciones.
const rendererVias = L.canvas({ padding: 0.3 });
async function cargarVias() {
  estado.viasCargando = true;
  try {
    const r = await fetch('/api/plan/vias');
    if (!r.ok) throw new Error(String(r.status));
    estado.vias = fundirVias(await r.json());
    estado.grafosVias = Object.fromEntries(GRUPOS_TREN.map((g) => [g, grafoVias([...estado.vias[g].superficie, ...estado.vias[g].tuneles])]));
  } catch {
    estado.vias = false;                                   // sin capa: los trazados de cada línea, como antes
    setTimeout(() => { if (estado.vias === false) estado.vias = null; }, 10 * 60 * 1000);   // se reintenta
  }
  estado.viasCargando = false;
  pintarTrenes();
}
// OpenStreetMap dibuja cada vía física: la doble vía salía como dos líneas. Por operador se funden las que van a
// pocos metros (como los trazados antes, con redDeVias) y queda una sola línea; aparte, las de túnel (discontinuas).
// {grupo: {superficie: [[lat, lon]…]…, tuneles: …}}
function fundirVias(capa) {
  const vias = {};
  for (const g of GRUPOS_TREN) {
    const de = (tunel) => capa.features.filter((f) => f.properties.grupo === g && f.properties.tunel === tunel)
      .map((f) => f.geometry.coordinates.map(([lon, lat]) => [lat, lon]));
    vias[g] = { superficie: redDeVias(de(false)), tuneles: redDeVias(de(true)) };
  }
  return vias;
}
// La vía fundida de cada operador como grafo (nodos cada ~25 m; los extremos de cada línea se enganchan a la más
// cercana a menos de ENGANCHE_M: así los ramales y los túneles se unen a la red) para recorrerla de un punto a otro.
const VIAS_CELDA = 0.0005, ENGANCHE_M = 120, CERCA_VIA_M = 150;   // 120 m: con 45 quedaban cortes en estaciones (16 de 23 trenes con camino; con 120, 23)
const distM = (p, q) => Math.hypot((p[1] - q[1]) * Math.cos(p[0] * Math.PI / 180), p[0] - q[0]) * 111320;
const celdaVia = (p) => `${Math.floor(p[0] / VIAS_CELDA)},${Math.floor(p[1] / VIAS_CELDA)}`;
function grafoVias(lineas, enganche = ENGANCHE_M) {
  const nodos = [], linea = [], ady = [], celdas = new Map();
  const cercanos = (p, radio, fuera) => {
    const [ci, cj] = celdaVia(p).split(',').map(Number), salida = [];
    const r = Math.ceil(radio / 55);
    for (let a = -r; a <= r; a++) for (let b = -r; b <= r; b++) for (const i of celdas.get(`${ci + a},${cj + b}`) || []) {
      if (linea[i] === fuera) continue;
      const d = distM(p, nodos[i]);
      if (d <= radio) salida.push([d, i]);
    }
    return salida.sort((x, y) => x[0] - y[0]);
  };
  const unir = (a, b) => { const d = distM(nodos[a], nodos[b]); ady[a].push([b, d]); ady[b].push([a, d]); };
  const extremos = [];
  lineas.forEach((l, n) => {
    let previo = -1;
    l.forEach((p, k) => {
      const i = nodos.length;
      nodos.push(p); linea.push(n); ady.push([]);
      const c = celdaVia(p);
      (celdas.get(c) || celdas.set(c, []).get(c)).push(i);
      if (previo >= 0) unir(previo, i);
      if (k === 0 || k === l.length - 1) extremos.push(i);
      previo = i;
    });
  });
  for (const i of extremos) { const [m] = cercanos(nodos[i], enganche, linea[i]); if (m) unir(i, m[1]); }
  return { nodos, ady, cercano: (p) => cercanos(p, CERCA_VIA_M, -1)[0]?.[1] };
}
// Camino más corto por la vía (Dijkstra con montículo), o null si no hay o se aleja demasiado
function caminoPorVia(grafo, desde, hasta) {
  const a = grafo.cercano(desde), b = grafo.cercano(hasta);
  if (a == null || b == null) return null;
  const tope = 3 * distM(grafo.nodos[a], grafo.nodos[b]) + 2000;
  const dist = new Map([[a, 0]]), previo = new Map(), monton = [[0, a]];
  const sacar = () => {
    const raiz = monton[0], ultimo = monton.pop();
    if (monton.length) { monton[0] = ultimo; let i = 0; for (;;) { const l = 2 * i + 1, r = l + 1; let m = i;
      if (l < monton.length && monton[l][0] < monton[m][0]) m = l; if (r < monton.length && monton[r][0] < monton[m][0]) m = r;
      if (m === i) break; [monton[i], monton[m]] = [monton[m], monton[i]]; i = m; } }
    return raiz;
  };
  const meter = (x) => { monton.push(x); let i = monton.length - 1;
    while (i) { const p = (i - 1) >> 1; if (monton[p][0] <= monton[i][0]) break; [monton[p], monton[i]] = [monton[i], monton[p]]; i = p; } };
  while (monton.length) {
    const [d, u] = sacar();
    if (u === b) break;
    if (d > (dist.get(u) ?? Infinity) || d > tope) continue;
    for (const [v, w] of grafo.ady[u]) {
      const nd = d + w;
      if (nd < (dist.get(v) ?? Infinity)) { dist.set(v, nd); previo.set(v, u); meter([nd, v]); }
    }
  }
  if (!dist.has(b)) return null;
  const camino = [];
  for (let u = b; u !== undefined; u = previo.get(u)) camino.push(grafo.nodos[u]);
  return camino.reverse();
}
// El tramo de un tren hasta su próxima estación, por la vía real. Si no se encuentra camino, no se dibuja: los
// trazados de Renfe son tan toscos que pintarlos daba rectas por el campo
function tramoPorVia(g, tramo) {
  const grafo = estado.grafosVias?.[g];
  if (!grafo) return null;
  const c = caminoPorVia(grafo, tramo[0], tramo[tramo.length - 1]);
  return c && c.length > 1 ? c : null;
}

function pintarLineasTren() {
  capaLineasTren.clearLayers();
  if (lineaFoco()) return;                                // con una línea elegida, sin la red de vías
  if (estado.vias) {
    for (const g of GRUPOS_TREN) {
      if (!verGrupo(g) || !estado.vias[g]) continue;
      L.polyline(estado.vias[g].superficie, { color: GRUPOS[g].color, weight: 3, opacity: 0.45, interactive: false,
        renderer: rendererVias, lineCap: 'round', lineJoin: 'round' }).addTo(capaLineasTren);
      L.polyline(estado.vias[g].tuneles, { color: GRUPOS[g].color, weight: 2.5, opacity: 0.3, dashArray: '5 6',
        interactive: false, renderer: rendererVias, lineCap: 'butt' }).addTo(capaLineasTren);
    }
    return;
  }
  for (const g of GRUPOS_TREN) {
    if (!verGrupo(g)) continue;
    const lineas = (estado.lineasTren || []).filter((l) => l.grupo === g && vehiculoVisible(g, l.linea));
    if (!lineas.length) continue;
    const clave = `${g}|${lineas.map((l) => l.linea).join(',')}`;
    estado.redVias ||= {};
    estado.redVias[clave] ||= redDeVias(lineas.flatMap((l) => l.trazados));
    L.polyline(estado.redVias[clave], { color: GRUPOS[g].color, weight: 3, opacity: 0.38, interactive: false, lineCap: 'round', lineJoin: 'round' })
      .addTo(capaLineasTren);
  }
}

function pintarTrenes() {
  Object.values(clustersTrenes).forEach((c) => c.clearLayers());
  capaSiguiente.clearLayers();
  pintarLineasTren();
  const siguientes = {};
  for (const t of estado.trenes || []) {
    if (!verGrupo(t.grupo) || !vehiculoEnMapa(t.grupo, t.linea, t.viaje)) continue;
    if (estado.grafosVias && t.hacia_siguiente?.length > 1) {          // por la vía real (si no hay camino, nada)
      const c = tramoPorVia(t.grupo, t.hacia_siguiente);
      if (c) (siguientes[t.grupo] ||= []).push(c);
    } else if (!estado.vias && t.hacia_siguiente?.length > 2) (siguientes[t.grupo] ||= []).push(t.hacia_siguiente);   // 2 puntos = recta: no
    const rumbo = IMG_VEHICULO[t.grupo] ? rumboTren(t) : null;
    const icono = rumbo == null
      ? L.divIcon({ className: `tren-mapa g-${t.grupo}`, iconSize: [44, 24], iconAnchor: [22, 12],
        html: `<span>${esc(t.linea || 'Tren')}</span>` })
      : L.divIcon({ className: `tren-mapa con-imagen g-${t.grupo}`, iconSize: [60, 60], iconAnchor: [30, 30],
        html: `<div class="cuerpo" style="transform:rotate(${rumbo.toFixed(1)}deg)">${imgVehiculo(t.grupo)}</div><span>${esc(t.linea || 'Tren')}</span>` });
    L.marker([t.lat, t.lon], { icon: icono, zIndexOffset: 400, keyboard: false,
      title: `${t.linea || 'Tren'} → ${t.destino || ''}` })
      .on('click', () => abrirTarjeta(L.latLng(t.lat, t.lon), async () => htmlTren(t)))
      .addTo(clusterTrenes(t.grupo));
  }
  // Varios trenes por la misma vía (en sentidos contrarios, con trazados a pocos metros) daban líneas paralelas:
  // sus tramos hasta la siguiente estación se unen igual que las vías, uno por operador
  for (const [g, tramos] of Object.entries(siguientes)) {
    L.polyline(redDeVias(tramos), { pane: 'tramos', color: GRUPOS[g].color, weight: 3.5, opacity: 0.95, interactive: false, lineCap: 'round', lineJoin: 'round' })
      .addTo(capaSiguiente);
  }
}
// Hacia dónde va el tren: del primer al último punto de su camino hasta la siguiente estación (sin él, la placa de
// siempre, sin imagen: no se sabe hacia dónde mirar)
function rumboTren(t) {
  const c = t.hacia_siguiente;
  if (!c || c.length < 2) return null;
  const [a1, b1] = c[0];
  // el primer punto a más de ~20 m: la dirección de la vía junto al tren, sin el ruido de puntos casi iguales
  const sig = c.find(([la, lo]) => Math.hypot(la - a1, (lo - b1) * Math.cos(a1 * Math.PI / 180)) > 0.00018);
  if (!sig) return null;
  const [a2, b2] = sig;
  return (Math.atan2((b2 - b1) * Math.cos(a1 * Math.PI / 180), a2 - a1) * 180 / Math.PI + 360) % 360;
}
function htmlTren(t) {
  const tr = (texto, datos) => window.t(texto, datos);
  const r = t.retraso_s;
  const puntualidad = r == null || !t.tiempo_real ? tr('Sin dato de puntualidad')
    : Math.abs(r) < 60 ? tr('En hora') : r > 0 ? tr('{n} min de retraso', { n: Math.round(r / 60) }) : tr('{n} min adelantado', { n: Math.round(-r / 60) });
  const fuente = t.fuente === 'gps' ? tr('Posición GPS de hace {n} min', { n: Math.max(1, Math.round((t.edad_s || 0) / 60)) })
    : tr('Posición estimada con su horario y su retraso real');
  return `<div class="parada-card"><h3><span>${esc(t.linea || 'Tren')} → ${esc(t.destino || '')}<small class="nombre">${esc(t.operador)}</small></span></h3>
    <ul class="llegadas tren-datos"><li><span class="dest">${esc(puntualidad)}</span></li>
    ${t.proxima ? `<li><span class="dest">${tr('Próxima estación:')} <b>${esc(t.proxima)}</b></span></li>` : ''}</ul>
    <p class="sin-pasos">${esc(fuente)}</p></div>`;
}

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

// Dbus filtrado por líneas: sus paradas solo si son de alguna línea elegida
function paradasDbusElegidas() {
  if (!estado.seleccion.size) return null;
  const s = new Set();
  for (const l of estado.seleccion) (estado.paradasLinea[l] || []).forEach((p) => s.add('dbus:' + p.id));
  return s;
}

// Euskotren y Renfe publican un andén por sentido (y Lurraldebus, a veces, una parada por acera) con el mismo nombre:
// se juntan en una sola marca, y su tarjeta da los dos sentidos. Antes la marca de encima escondía el otro sentido.
const JUNTAR_ESTACION_M = 120;
const sinTildes = (t) => (t || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').trim().toLowerCase();
function agruparEstaciones(paradas) {
  const salida = [], porClave = new Map();
  for (const p of paradas) {
    if (p.grupo === 'dbus') { salida.push(p); continue; }        // Dbus tiene su propia tarjeta por parada
    const clave = `${p.grupo}|${sinTildes(p.nombre)}`;
    const cerca = (porClave.get(clave) || []).find((e) => L.latLng(e.lat, e.lon).distanceTo([p.lat, p.lon]) < JUNTAR_ESTACION_M);
    if (cerca) {
      cerca.ids.push(p.id);
      cerca.lat = (cerca.lat * (cerca.ids.length - 1) + p.lat) / cerca.ids.length;
      cerca.lon = (cerca.lon * (cerca.ids.length - 1) + p.lon) / cerca.ids.length;
    } else {
      const e = { ...p, ids: [p.id] };
      porClave.set(clave, [...(porClave.get(clave) || []), e]);
      salida.push(e);
    }
  }
  return salida;
}

// Cada parada en el clúster de su operador (se rehace solo al cambiar las líneas de Dbus elegidas)
function pintarParadas() {
  if (!estado.todas.length) return;
  const dbus = paradasDbusElegidas();
  const porGrupo = {};
  estado.estaciones ||= agruparEstaciones(estado.todas);
  Object.values(estado.capasEstacion).forEach((c) => c.clearLayers());
  for (const p of estado.estaciones) {
    if (p.grupo === 'dbus' && dbus && !dbus.has(p.id)) continue;
    const m = L.marker([p.lat, p.lon], { icon: iconoParada(p.grupo, p.tipo), keyboard: false, title: p.nombre,
      zIndexOffset: p.tipo === 'tren' ? 600 : 0 });
    m.on('click', () => abrirParadaDe(p));
    if (p.tipo === 'tren') estado.capasEstacion[p.grupo]?.addLayer(m);   // estaciones: siempre, sin agrupar
    else (porGrupo[p.grupo] ||= []).push(m);
  }
  for (const [g, c] of Object.entries(estado.clusters)) {
    c.clearLayers();
    c.addLayers(porGrupo[g] || []);
  }
  actualizarParadasPorZoom();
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

function abrirParadaDe(p) {
  const latlng = L.latLng(p.lat, p.lon);
  if (p.grupo === 'dbus') return abrirParada(p.id.slice(5), latlng);   // Dbus: su tarjeta, con la distancia del bus
  return abrirParadaPlataforma(p, latlng);
}

// Una estación puede ser varios andenes: se piden todos y sus salidas se juntan (los dos sentidos en una tarjeta)
async function salidasDe(p) {
  const res = await Promise.all((p.ids || [p.id]).map((id) => fetch(`/api/plan/parada?id=${encodeURIComponent(id)}`)
    .then((r) => (r.ok ? r.json() : null)).catch(() => null)));
  const ok = res.filter(Boolean);
  if (!ok.length) throw new Error('sin datos');
  return { ...ok[0], lineas: ok.flatMap((d) => d.lineas).sort((a, b) => (a.pasos[0]?.minutos ?? 999) - (b.pasos[0]?.minutos ?? 999)) };
}

function abrirParadaPlataforma(p, latlng) {
  return abrirTarjeta(latlng, async () => htmlParadaPlataforma(await salidasDe(p), p));
}

// Misma tarjeta sencilla que Dbus, para cualquier operador: línea, destino y lo que falta
function htmlParadaPlataforma(d, p) {
  const titulo = p.tipo === 'tren' ? t('Estación {n}', { n: d.nombre }) : d.nombre;
  const sub = [d.municipio, d.operador].filter(Boolean).map(esc).join(' · ');
  const cab = `<h3><span>${esc(titulo)}<small class="nombre">${sub}</small></span></h3>`
    // Renfe da sus avisos de línea con la estación solo en el texto («LOIOLA. Ascensores…»): en cada estación, solo los suyos
    + htmlAvisosTarjeta(avisosParada(p.ids || [p.id], d.lineas.filter((l) => l.grupo !== 'renfe').map((l) => [l.grupo, l.linea])));
  if (!d.lineas.length) return `<div class="parada-card">${cab}<div class="sin-pasos">${t('No hay salidas en las próximas 2 horas.')}</div></div>`;
  const filas = d.lineas.map((l) => {
    const x = l.pasos[0];
    const falta = x.pasando ? t('Pasando') : x.minutos < 1 ? t('ahora') : t('{n} min', { n: x.minutos });
    return `<li style="--c:${l.color || GRUPOS[l.grupo]?.color || '#555'}"><span class="num">${esc(l.linea)}</span>
      <span class="dest">${esc(l.destino)}</span>
      <span class="min${x.tiempo_real ? '' : ' prog'}">${falta}${etiquetaSalida(x)}</span></li>`;
  }).join('');
  return `<div class="parada-card">${cab}<ul class="llegadas">${filas}</ul></div>`;
}

/* ------------------------------------------------------------------ llegadas (parada) */
// Lo único que interesa en la parada: cuánto falta para cada línea. Sin número de bus, ritmo ni horario.
function htmlParada(p, conDistancia) {
  const cab = `<h3 data-parada="${esc(p.id)}"><span>${t('Parada')} ${esc(p.id)}<small class="nombre">${esc(p.nombre)}</small></span>${conDistancia
    ? `<small>${metros(p.distancia_m)} · ${t('{n} min a pie', { n: p.a_pie_min })}</small>` : ''}</h3>`
    + htmlAvisosTarjeta(avisosParada([], p.grupos.map((g) => ['dbus', g.linea])));
  if (!p.grupos.length) return `<div class="parada-card">${cab}<div class="sin-pasos">${t('No hay buses de estas líneas en las próximas 2 horas.')}</div></div>`;
  const filas = p.grupos.filter((g) => g.pasos.length).map((g) => {
    const x = g.pasos[0];
    const falta = x.pasando ? t('Pasando') : x.minutos < 1 ? t('ahora') : t('{n} min', { n: Math.round(x.minutos) });
    // Sin previsión (solo horario): mismo dato, en gris y sin explicaciones
    return `<li style="--c:${color(g.linea)}"><span class="num">${esc(g.linea)}</span>
      <span class="dest">${esc(g.destino)}</span>
      <span class="min${x.origen === 'horario' ? ' prog' : ''}">${falta}${etiquetaSalida(x)}</span></li>`;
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
    // El mapa sigue bajo la cabecera translúcida (v0.42): la ventana se aparta de ella al abrirse
    const pop = L.popup({ className: 'popup-parada', maxWidth: 320, autoPanPaddingTopLeft: [20, 84], autoPanPaddingBottomRight: [20, 24] })
      .setLatLng(latlng).setContent(t('Cargando…')).openOn(mapa);
    try {
      pop.setContent(`<div class="popup-parada">${await cargar()}</div>`);
      activarEnlacesBus(pop.getElement());
    } catch { pop.setContent(t('No se pudo cargar la parada.')); }
    return;
  }
  const hoja = $('#hoja-parada'), cuerpo = $('#hoja-parada-cuerpo');
  cuerpo.innerHTML = `<p class="sin-pasos">${t('Cargando…')}</p>`;
  hoja.hidden = false;
  // La parada queda visible por encima de la hoja
  mapa.setView(latlng, Math.max(mapa.getZoom(), 16), { animate: false });
  mapa.panBy([0, Math.round(hoja.offsetHeight / 2)], { animate: false });
  try {
    cuerpo.innerHTML = await cargar();
    activarEnlacesBus(cuerpo);
  } catch { cuerpo.innerHTML = `<p class="sin-pasos">${t('No se pudo cargar la parada.')}</p>`; }
}
function cerrarTarjeta() { $('#hoja-parada').hidden = true; }
$('#hoja-parada-cerrar').onclick = cerrarTarjeta;
mapa.on('click', cerrarTarjeta);
document.addEventListener('keydown', (e) => { if (e.key === 'Escape') cerrarTarjeta(); });

function abrirParada(stopId, latlng) {
  return abrirTarjeta(latlng, async () => {
    const r = await fetch(`/api/parada?id=${encodeURIComponent(stopId)}&lineas=${lineasActivas().join(',')}`);
    if (!r.ok) throw new Error(`HTTP ${r.status}`);
    const p = await r.json();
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
function pedirUbicacion(centrar) {
  const sinUbicacion = (t) => { avisoCerca(t); if (centrar) avisoBreve(t); };
  if (!navigator.geolocation) return sinUbicacion(t('Este navegador no permite obtener la ubicación.'));
  if (!window.isSecureContext) return sinUbicacion(t('El navegador solo da la ubicación en páginas seguras (https).'));
  avisoCerca(t('Buscando tu ubicación…'));
  navigator.geolocation.getCurrentPosition(
    (pos) => {
      estado.ubicacionDenegada = false;
      if (centrar) $('#aviso-breve').hidden = true;
      fijarUbicacion(pos.coords.latitude, pos.coords.longitude, false);
      if (centrar) mapa.setView([pos.coords.latitude, pos.coords.longitude], Math.max(mapa.getZoom(), 16));
    },
    (err) => {
      if (err.code === 1) estado.ubicacionDenegada = true;      // el navegador no volverá a preguntar
      const texto = err.code === 1 ? t('Ubicación desactivada: actívala en el navegador para ver las paradas cercanas.')
        : t('No se pudo obtener la ubicación. Vuelve a intentarlo en unos segundos.');
      avisoCerca(texto);
      if (centrar) avisoBreve(err.code === 1 ? t('Ubicación desactivada: actívala en el navegador para centrar el mapa en ti.') : texto);
    },
    { enableHighAccuracy: true, timeout: 10000, maximumAge: 30000 });
}
function avisoCerca(t) { $('#cerca-nota').textContent = t; }

function marcarYo(lat, lon, simulada) {
  estado.yo = { lat, lon, simulada };
  if (!estado.yoMarker) {
    estado.yoMarker = L.marker([lat, lon], { zIndexOffset: 1000, icon: L.divIcon({ className: '', html: '<div class="yo"></div>', iconSize: [18, 18] }) }).addTo(mapa);
  }
  estado.yoMarker.setLatLng([lat, lon]).bindTooltip(simulada ? 'Ubicación elegida' : 'Estás aquí');
  if (!simulada && document.body.dataset.vista === 'cerca' && !estado.cerca) cargarCercanas(true);
}

function fijarUbicacion(lat, lon, simulada) {
  marcarYo(lat, lon, simulada);
  cargarCercanas(true);
  clearInterval(estado.cercaTimer);
  estado.cercaTimer = setInterval(() => cargarCercanas(false), REFRESCO_CERCA_MS);
}

// Paradas cercanas de TODOS los operadores que tienes activos (antes solo Dbus: en Irun proponía paradas a 9,8 km)
const CERCA_RADIO_M = 1000, CERCA_MAX = 8, CERCA_MIN = 3;
// Selección pura: `todas` ya va por distancia (distancia_m). Siempre sale en orden de distancia; la más cercana de cada
// operador dentro del radio entra aunque haya más de `max` paradas más cerca (la estación a 340 m no queda fuera).
function seleccionarCercanas(todas, radio, max, min) {
  const enRadio = todas.filter((p) => p.distancia_m <= radio);
  const primeras = Object.values(enRadio.reduce((a, p) => { a[p.grupo] ||= p; return a; }, {})).slice(0, max);
  const resto = enRadio.filter((p) => !primeras.includes(p)).slice(0, max - primeras.length);
  const elegidas = new Set([...primeras, ...resto]);
  const dentro = enRadio.filter((p) => elegidas.has(p));   // ya por distancia; en empate, el orden de entrada
  return dentro.length >= min ? { lista: dentro, dentro: true } : { lista: todas.slice(0, min), dentro: false };
}
async function cargarCercanas(encuadrar) {
  if (!estado.yo) return;
  if (encuadrar !== false) cargarFavoritas();
  if (!estado.todas.length) { avisoCerca(t('Cargando las paradas…')); return; }
  estado.estaciones ||= agruparEstaciones(estado.todas);
  const yo = L.latLng(estado.yo.lat, estado.yo.lon);
  const todas = estado.estaciones.filter((p) => verGrupo(p.grupo))
    .map((p) => ({ ...p, distancia_m: Math.round(yo.distanceTo([p.lat, p.lon])) }))
    .sort((x, y) => x.distancia_m - y.distancia_m);
  const { lista, dentro } = seleccionarCercanas(todas, CERCA_RADIO_M, CERCA_MAX, CERCA_MIN);
  estado.cerca = { paradas: lista };
  avisoCerca(!lista.length ? t('No hay paradas de los operadores activos.')
    : dentro ? t(estado.yo.simulada ? 'Desde el punto elegido: paradas a menos de 1 km de los operadores activos.' : 'Cerca de ti: paradas a menos de 1 km de los operadores activos.')
      : t('No hay muchas paradas a menos de 1 km: estas son las más cercanas.'));
  $('#cerca-lista').innerHTML = lista.map((p, i) => `<div class="parada-card cerca-tarjeta" data-i="${i}">
      <h3><button class="cerca-cab" data-i="${i}"><span class="cerca-num" aria-hidden="true">${i + 1}</span><span class="muestra icono-parada g-${esc(p.grupo)} t-${esc(p.tipo || 'bus')}"><span class="ip">${GLIFO[p.tipo] || GLIFO.bus}</span></span>
        <span>${esc(p.tipo === 'tren' ? t('Estación {n}', { n: p.nombre }) : p.nombre)}<small class="nombre">${esc(t(GRUPOS[p.grupo]?.nombre || ''))} · ${metros(p.distancia_m)} · ${t('{n} min a pie', { n: Math.max(1, Math.round(p.distancia_m / 80)) })}</small></span></button></h3>
      <ul class="llegadas" id="cerca-salidas-${i}"><li class="sin-pasos">${t('Cargando…')}</li></ul></div>`).join('');
  $('#cerca-lista').querySelectorAll('.cerca-cab').forEach((bt) => bt.addEventListener('click', () => abrirParadaDe(lista[bt.dataset.i])));
  estado.capaCerca.clearLayers();
  const lim = L.latLngBounds([[yo.lat, yo.lng]]);
  // Numeradas como en la lista, para saber cuál es cuál en el mapa
  lista.forEach((p, i) => {
    L.marker([p.lat, p.lon], { pane: 'lineaSel', zIndexOffset: 1500, keyboard: false, title: `${i + 1}. ${p.nombre}`,
      icon: L.divIcon({ className: 'cerca-marca', iconSize: [24, 24], iconAnchor: [12, 12], html: `<span>${i + 1}</span>` }) })
      .on('click', () => abrirParadaDe(p)).addTo(estado.capaCerca);
    lim.extend([p.lat, p.lon]);
  });
  if (encuadrar && lista.length) mapa.fitBounds(lim.pad(0.3), { paddingBottomRight: [70, 120], maxZoom: 17 });
  pintarLista(estado.datos ? estado.datos.vehiculos.filter((v) => visible(v.linea)) : []);
  // Las salidas de cada una, en paralelo: lo que falta para cada línea (como en su tarjeta)
  lista.forEach(async (p, i) => {
    const ul = $(`#cerca-salidas-${i}`);
    try {
      const d = await salidasDe(p);
      if (estado.cerca?.paradas !== lista || !ul) return;
      ul.innerHTML = d.lineas.slice(0, 4).map((l) => {
        const x = l.pasos[0];
        return `<li style="--c:${l.color || (l.grupo === 'dbus' ? color(l.linea) : GRUPOS[l.grupo]?.color) || '#555'}"><span class="num">${esc(l.linea)}</span>
          <span class="dest">${esc(l.destino)}</span><span class="min${x.tiempo_real ? '' : ' prog'}">${x.pasando ? t('Pasando') : x.minutos < 1 ? t('ahora') : t('{n} min', { n: x.minutos })}${etiquetaSalida(x)}</span></li>`;
      }).join('') || `<li class="sin-pasos">${t('Nada en las próximas 2 horas')}</li>`;
      // Sin servicio: se queda en su sitio (el orden es siempre por distancia y el número coincide con el del mapa), atenuada
      if (!d.lineas.length) ul.closest('.cerca-tarjeta').classList.add('sin-servicio');
    } catch { if (ul) ul.innerHTML = `<li class="sin-pasos">${t('Sin datos ahora')}</li>`; }
  });
}


/* ------------------------------------------------------------------ datos y autobuses */
async function refrescar() {
  try {
    const r = await fetch('/api/datos', { cache: 'no-store' });
    if (!r.ok) throw new Error(`HTTP ${r.status}`);
    estado.datos = await r.json();
    estado.recibido = performance.now();
    estado.errorServidor = null;
  } catch (e) {
    estado.errorServidor = t('Sin conexión con el servidor');
  }
  pintar();
  pintarChips();
  pintarTramos?.();                  // el bus que viene a tu parada se ha movido (su recorrido se acorta)
}

function htmlBus(v, ant, rumbo = v.rumbo) {
  if (rumbo == null) {
    return `<div class="bus2 sin-rumbo${ant ? ' antiguo' : ''}" style="--c:${color(v.linea)}"><div class="cuerpo"><div class="cuadro"></div></div><div class="num">${esc(v.linea)}</div></div>`;
  }
  return `<div class="bus2${ant ? ' antiguo' : ''}" style="--c:${color(v.linea)}">
    <div class="cuerpo" style="transform:rotate(${rumbo}deg)">${imgVehiculo('dbus')}</div><div class="num">${esc(v.linea)}</div></div>`;
}
const icono = (v, ant, rumbo) => L.divIcon({ className: 'bus-animado', iconSize: [46, 46], iconAnchor: [23, 23], popupAnchor: [0, -20], tooltipAnchor: [0, 16], html: htmlBus(v, ant, rumbo) });
// El bus se dibuja en su posición estimada (hasta 2 paradas por delante del GPS): su rumbo es el de la calle en ese
// punto (anim.rot), no el del GPS. Si no, tras una curva queda cruzado 90°.
const rumboDibujado = (m, v) => (m?.anim?.rot != null ? m.anim.rot : v.estimado?.rumbo ?? v.rumbo);
function aplicarRumbo(m) {
  const cuerpo = m.marker.getElement()?.querySelector('.cuerpo');
  const r = rumboDibujado(m, m.v || {});
  if (cuerpo && r != null) cuerpo.style.transform = `rotate(${Number(r).toFixed(1)}deg)`;
}

function popupHtml(v) {
  const s = edadS(v.gps_utc);
  const ant = esAntiguo(s);
  const filas = [];
  if (v.parada?.nombre) filas.push([t('Cerca de'), esc(v.parada.nombre)]);
  if (v.retraso_gps_s != null) filas.push([t('Va'), Math.abs(v.retraso_gps_s) < 60 ? t('a su hora')
    : v.retraso_gps_s > 0 ? t('{x} tarde', { x: mmss(v.retraso_gps_s) }) : t('{x} adelantado', { x: mmss(-v.retraso_gps_s) })]);
  if (v.retraso_s != null) filas.push([t('Según Dbus'), v.retraso_s > 0 ? t('+{n} min de retraso', { n: Math.round(v.retraso_s / 60) }) : t('a su hora')]);
  filas.push([t('Posición'), `<span class="${ant ? 'antiguo-txt' : ''}">${hace(s)}${ant ? t(' (antigua)') : ''}</span> · GPS ${horaLocal(v.gps_utc)}`]);
  filas.push([t('Autobús'), esc(v.id)]);
  return `<div class="popup"><b>${t('Línea {l}', { l: esc(v.linea) })}</b>${v.destino ? ` → ${esc(v.destino)}` : ''}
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
    if (fs.length && fs.every((f) => f.estado === 'error')) { avisos.push(t('Sin datos nuevos: el servicio de posiciones no responde')); grave = true; }
    if (!d.gtfs.disponible) avisos.push(t('Sin recorridos: solo posiciones'));
  }
  modo.hidden = !avisos.length;
  modo.className = 'estado-modo' + (grave ? ' error' : d?.modo === 'simulacion' ? ' simulacion' : '');
  pintarMarcador(d);
  modo.textContent = avisos.join(' · ');
  if (!d) return;

  const visibles = d.vehiculos.filter((v) => visible(v.linea) && vehiculoEnMapa('dbus', v.linea, v.viaje_id));
  const ids = new Set(visibles.map((v) => v.id));
  for (const [id, m] of estado.marcadores) {
    if (!ids.has(id)) { clusterBuses.removeLayer(m.marker); capaBusesSueltos.removeLayer(m.marker); capaBuses.removeLayer(m.rastro); estado.marcadores.delete(id); }
  }
  for (const v of visibles) {
    const ant = esAntiguo(edadS(v.gps_utc));
    // El bus se mueve a lo largo de su recorrido: hacia la posición estimada (o el último GPS si se desactiva)
    const r = v.via ? recorridoDe(v.via.shape) : null;
    const objetivo = v.via ? (estado.verEstimacion ? v.via.m : v.via.m_gps) : null;
    let m = estado.marcadores.get(v.id);
    if (!m) {
      const marker = L.marker([v.lat, v.lon], { icon: icono(v, ant, v.estimado?.rumbo ?? v.rumbo), title: v.destino ? t('Línea {l} hacia {d}', { l: v.linea, d: v.destino }) : t('Línea {l}', { l: v.linea }) });
      marker.bindTooltip('', { permanent: true, direction: 'bottom', className: 'hace' });
      marker.bindPopup('', { autoPanPaddingTopLeft: [20, 84], autoPanPaddingBottomRight: [20, 24] });   // libre de la cabecera
      const rastro = L.polyline([], { color: color(v.linea), weight: 2, opacity: 0.7, dashArray: '2 6' });
      m = { marker, rastro, gps: v.gps_utc, ant, rumbo: v.rumbo, anim: null, v };
      // Las burbujas rehacen el icono al agrupar/desagrupar: se le vuelve a poner el rumbo de la calle
      marker.on('add', () => aplicarRumbo(m));
      grupoBuses().addLayer(marker);      // sin estela punteada: con la posición GPS real solo añade ruido
      estado.marcadores.set(v.id, m);
    }
    m.gps = v.gps_utc;
    if (m.ant !== ant) { m.marker.setIcon(icono(v, ant, rumboDibujado(m, v))); m.ant = ant; m.rumbo = v.rumbo; if (m.anim) colocar(m); }
    if (r && objetivo != null) {
      const a = m.anim;
      if (!a || a.shape !== v.via.shape || objetivo < a.m - 150 || objetivo - a.m > 3000) {
        m.anim = { shape: v.via.shape, r, m: objetivo, t: objetivo, rot: a ? a.rot : null };   // otro viaje: sin animar
        colocar(m);
      } else {
        a.t = Math.max(a.m, objetivo);      // nunca hacia atrás: si el objetivo queda detrás, el bus espera
        if (estado.alVolver) { a.m = a.t; colocar(m); }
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
  if (estado.alVolver && estado.datos) estado.alVolver = false;
  pintarFantasmas(visibles);
  pintarLista(visibles);
  pintarFuentes(d);
  pintarDiagnostico(d);
  actualizarEdades();
}

/* ------------------------------------------------------------------ movimiento a lo largo del recorrido */
// El navegador conoce el trazado de cada viaje (puntos y metros acumulados) y desplaza el bus por él: en las curvas
// sigue la calle y gira con ella. No salta al objetivo: lo persigue (se acerca un 30 % por segundo, mínimo 3 m/s y
// como mucho VEL_MAX_MS), así que una corrección grande se reparte en varios segundos y el movimiento parece continuo.
// Usuario (9/12/2026): las correcciones de cientos de metros se veían como avances bruscos; con el tope de velocidad,
// 300 m se recorren en ~14 s en vez de ~3 s.
const PERSECUCION_S = 3;
const VEL_MIN_MS = 3;
const VEL_MAX_MS = 22;                 // ~80 km/h: más rápido que un autobús urbano no se dibuja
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
  estado.siguen?.get(m.v?.id)?.forEach((capa) => capa.setLatLng(m.marker.getLatLng()));
}
// Con la pestaña en segundo plano el navegador para la animación: al volver, cada bus arrastraba minutos de recorrido
// pendiente (corría por la calle y giraba durante segundos, con el rumbo de antes). Ahora, tras una pausa larga o al
// volver a la pestaña, los buses se colocan directamente en su sitio y con su rumbo, sin animar el atraso.
const PAUSA_LARGA_MS = 2000;
function colocarYa() {
  document.body.classList.add('sin-transicion');           // el giro tampoco se anima
  for (const m of estado.marcadores.values()) if (m.anim) { m.anim.m = m.anim.t; colocar(m); }
  requestAnimationFrame(() => requestAnimationFrame(() => document.body.classList.remove('sin-transicion')));
}
document.addEventListener('visibilitychange', () => {
  if (document.hidden) return;
  colocarYa();
  estado.alVolver = true;                                   // los datos nuevos también se colocan sin animar
  refrescar();
});
let ultimoFotograma = performance.now();
function animar(ahora) {
  if (ahora - ultimoFotograma > PAUSA_LARGA_MS) colocarYa();
  const dt = Math.min(0.5, (ahora - ultimoFotograma) / 1000);
  ultimoFotograma = ahora;
  const k = 1 - Math.exp(-dt / PERSECUCION_S);
  for (const m of estado.marcadores.values()) {
    const a = m.anim;
    if (!a) continue;
    const falta = a.t - a.m;
    if (falta < 0.3) continue;
    if (!estado.busesSueltos) { a.m = a.t; colocar(m); continue; }   // en la burbuja: de una vez, sin animar
    a.m += Math.min(falta, Math.max(falta * k, VEL_MIN_MS * dt), VEL_MAX_MS * dt);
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
        e.retenida ? 'detenida: esperando una posición GPS nueva' : e.tope_paradas ? 'no se adelanta más de 5 paradas' : '',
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
    if (m.ant !== ant) { m.marker.setIcon(icono(m.v, ant, rumboDibujado(m, m.v))); m.ant = ant; }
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
  const sel = estado.seleccion.size ? [...estado.seleccion].map((l) => 'L' + l).join(', ')
    : lineasMostradas().length ? 'tus líneas' : 'todas las líneas';
  if (estado.tab === 'cerca') {
    const nc = estado.cerca?.paradas.length || 0;
    $('#resumen').textContent = estado.cerca ? tn(nc, '1 parada cerca de ti', '{n} paradas cerca de ti') : t('Paradas cerca de ti');
    $('#subresumen').textContent = estado.yo ? t('Toca para ver lo que falta en cada una') : t('Activa la ubicación para verlas');
  } else {
    const trenes = (estado.trenes || []).filter((t) => verGrupo(t.grupo) && vehiculoEnMapa(t.grupo, t.linea, t.viaje)).length;
    const partes = [n && `${n} ${n === 1 ? 'autobús' : 'autobuses'}`, trenes && `${trenes} ${trenes === 1 ? 'tren' : 'trenes'}`].filter(Boolean);
    $('#resumen').textContent = partes.length ? `${partes.join(' y ')} · ${sel}` : `Ningún vehículo ahora · ${sel}`;
    const soloHorario = ['lurraldebus', 'urbano'].filter(verGrupo).map((g) => GRUPOS[g].nombre);
    $('#subresumen').textContent = (n ? (nAnt ? `${nAnt} con posición antigua · ` : '') + 'Toca para ver la lista' : '')
      + (soloHorario.length ? `${n ? ' · ' : ''}${soloHorario.join(' y ')}: solo horario, sin posición en vivo` : '');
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
  $('#hoja-boton').textContent = nueva ? 'Ver mapa ▾' : 'Ver lista ▴';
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
const ESTRELLA_LLENA = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 2.8l2.8 5.9 6.4.8-4.7 4.4 1.2 6.4L12 17.2l-5.7 3.1 1.2-6.4-4.7-4.4 6.4-.8z"/></svg>';
const vl = {
  listas: {}, detalle: null, sentido: 0, filtro: '',           // listas: {grupo: [líneas]}, de los transportes activos
  horarios: {}, dia: null, dias: null, paradaHorario: null,   // horarios de otro día: caché por línea y fecha (null = hoy)
  favoritas: (() => { try { return JSON.parse(localStorage.getItem('plataforma.favoritas')) || []; } catch { return []; } })(),
};
// El recorrido elegido va por encima de los marcadores: si no, los grupos del resto de operadores lo tapan
mapa.createPane('lineaSel').style.zIndex = 640;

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

const colorLinea = (l) => l.color || (l.grupo === 'dbus' ? color(l.linea) : GRUPOS[l.grupo]?.color) || '#555';
const claveFav = (l) => `${l.operador}|${l.linea}`;
const esFavorita = (l) => vl.favoritas.some((f) => f.clave === claveFav(l));
function alternarFavoritaLinea(l) {
  vl.favoritas = esFavorita(l) ? vl.favoritas.filter((f) => f.clave !== claveFav(l))
    : [...vl.favoritas, { clave: claveFav(l), operador: l.operador, linea: l.linea, grupo: l.grupo, color: l.color,
      destinos: l.destinos || l.sentidos?.map((s) => s.destino) || [] }];
  localStorage.setItem('plataforma.favoritas', JSON.stringify(vl.favoritas));
  estado.ocultas.delete(claveFav(l));
  cambiaronLineasMapa();
  if (document.body.dataset.vista === 'lineas' && $('#vl-tus')) pintarTusLineas();
}

/* ------------------------------------------------------------------ tus líneas en el mapa */
// Las favoritas y las que abres desde «Líneas». Cada una, en modo «cerca» (por defecto): tu parada más cercana en
// los dos sentidos, el vehículo que llega a cada una y su recorrido hasta ella; nada más de esa línea. En modo
// «completo» (⤢): todo su recorrido en los dos sentidos, todos sus vehículos y todas sus paradas.
const REFRESCO_FAV_MS = 30000;
const GRUPOS_CON_VEHICULOS = new Set(['dbus', 'euskotren', 'renfe']);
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
const TRAMO_MAX_MIN = 20;          // más lejos, basta con el tiempo: el recorrido cruzaría media ciudad
const OCULTAS_CADUCAN_MS = 12 * 3600 * 1000;
const leerLS = (k, def) => { try { return JSON.parse(localStorage.getItem(k)) ?? def; } catch { return def; } };
estado.fav = [];
estado.vistas = leerLS('plataforma.vistas', []).slice(-1);       // la línea abierta desde Líneas: una sola (se recuerda)
estado.modos = leerLS('plataforma.modos', {});                    // clave -> 'completo'
estado.ocultas = (() => { const o = leerLS('plataforma.ocultas', null); return new Set(o && Date.now() - o.t < OCULTAS_CADUCAN_MS ? o.claves : []); })();
estado.viajesCerca = new Set();
estado.verMis = true;                // cada línea se enseña u oculta en el mapa desde Líneas (no hay «Ver todo»)
estado.misAbierto = localStorage.getItem('plataforma.misAbierto') === 'si';
estado.tramos = {};                                               // viaje|parada -> {r, lat, lon, t, pidiendo}
estado.detallesFav = {};                                          // clave -> {d, cargado}
const DETALLE_VIGENCIA_MS = 3600 * 1000;
navigator.storage?.persist?.().catch(() => {});                   // que el navegador no borre tus preferencias

mapa.createPane('tramos').style.zIndex = 590;                     // bajo los vehículos, sobre las paradas
const capaMias = L.layerGroup().addTo(mapa);
const capaTramos = L.layerGroup().addTo(mapa);
const capaCompletas = L.layerGroup().addTo(mapa);

function guardarLineasMapa() {
  localStorage.setItem('plataforma.vistas', JSON.stringify(estado.vistas));
  localStorage.setItem('plataforma.modos', JSON.stringify(estado.modos));
  localStorage.setItem('plataforma.ocultas', JSON.stringify({ t: Date.now(), claves: [...estado.ocultas] }));
  localStorage.setItem('plataforma.verMis', estado.verMis ? 'si' : 'no');
  localStorage.setItem('plataforma.misAbierto', estado.misAbierto ? 'si' : 'no');
}

function lineasEnMapa() {                       // las tuyas (favoritas y abiertas desde Líneas), también las ocultas
  const m = new Map();
  [...vl.favoritas, ...estado.vistas].forEach((l) => { if (!m.has(claveFav(l))) m.set(claveFav(l), l); });
  return [...m.values()].slice(0, 12);
}
// Las que filtran el mapa. Sin ninguna a la vista (no tienes, las ocultaste o elegiste «Ver todo el mapa»), el mapa
// vuelve a enseñarlo todo: paradas de todos los operadores y todos los vehículos.
// Una línea elegida con «Ver en el mapa» manda: solo ella (sin paradas, estaciones, bici ni otros vehículos) hasta
// quitarla con ✕. Sin línea elegida, tus favoritas visibles; sin ninguna, todo lo elegido arriba (7/12/2026)
function lineaFoco() { return estado.vistas?.[0] || null; }   // función: se usa antes de esta línea al arrancar
const lineasMostradas = () => (lineaFoco() ? [lineaFoco()]
  : estado.verMis ? vl.favoritas.filter((l) => !estado.ocultas.has(claveFav(l))) : []);
const modoDe = (l) => estado.modos[claveFav(l)] || 'cerca';
const vehiculoVisible = (grupo, linea) => !lineasMostradas().length || lineasMostradas().some((l) => l.grupo === grupo && l.linea === linea);
const esVista = (l) => !esFavorita(l) && estado.vistas.some((v) => claveFav(v) === claveFav(l));

// En modo «cerca», de cada línea solo los vehículos que llegan a tus paradas (uno por sentido)
function vehiculoEnMapa(grupo, linea, viaje) {
  if (!lineasMostradas().length) return true;
  const l = lineasMostradas().find((x) => x.grupo === grupo && x.linea === linea);
  if (!l) return false;
  if (modoDe(l) === 'completo') return true;
  const f = estado.fav.find((x) => claveFav(x) === claveFav(l));
  if (!f) return !estado.yo;                                     // con ubicación, se espera a saber cuáles vienen a ti
  if (!conUbicacion(f)) return true;                             // sin tu ubicación no hay «tus paradas»
  return estado.viajesCerca.has(viaje) || (grupo === 'dbus' && [...estado.viajesCerca].some((t) => anteriorDelCoche(viaje, t)));
}

// Con tus líneas, las burbujas de paradas de todos los operadores estorban (parecen autobuses): solo de cerca
function ajustarParadasVisibles() {
  document.body.classList.toggle('paradas-ocultas', lineasMostradas().length > 0 && mapa.getZoom() < ZOOM_DETALLE_PARADAS);
}
mapa.on('zoomend', ajustarParadasVisibles);

function cambiaronLineasMapa() {
  guardarLineasMapa();
  ajustarParadasVisibles();
  actualizarParadasPorZoom();
  pintarBici();
  pintar();
  pintarTrenes();                    // también el recorrido sutil de las líneas de tren que se ven
  pintarCompletas();
  cargarFavoritas();
}

async function cargarFavoritas() {
  const ls = lineasEnMapa();           // todas: Líneas enseña los tiempos también de las que no están en el mapa
  if (!ls.length) { estado.fav = []; pintarFavoritas(); return; }
  const q = new URLSearchParams(ls.map((f) => ['l', `${f.operador}:${f.linea}`]));
  if (estado.yo) { q.set('lat', estado.yo.lat.toFixed(4)); q.set('lon', estado.yo.lon.toFixed(4)); }
  const yoPedido = estado.yo;
  try {
    const r = await fetch(`/api/plan/favoritas?${q}`);
    if (!r.ok) throw new Error(r.status);
    const fav = (await r.json()).favoritas;
    // Si mientras tanto llegó la ubicación o te moviste (>50 m), es de otro sitio: ya hay otra petición en camino.
    // Con el temblor normal del GPS (pocos metros) se acepta, o no se actualizaría nunca.
    const otroSitio = estado.yo && (!yoPedido || L.latLng(yoPedido.lat, yoPedido.lon).distanceTo([estado.yo.lat, estado.yo.lon]) > 50);
    if (otroSitio) return;
    estado.fav = fav;
  } catch { /* se queda lo último que llegó */ }
  pintarFavoritas();
}

// «Pasando»: su hora pasó y ningún GPS lo ha dejado atrás todavía (nunca «ha pasado» sin confirmar; 7/12/2026)
const textoMinutos = (x) => (x.pasando ? t('Pasando') : x.minutos < 1 ? t('ahora') : x.minutos < 60 ? t('{n} min', { n: x.minutos }) : x.hora);
// De dónde sale cada hora (8/12/2026, competencia C1): «en directo», «con retraso» / «adelantado» según el dato en
// directo, u «horario» si no hay dato en directo. Nunca un horario que parezca tiempo real. Sin cifras (9/12/2026):
// «3 min» con «+3 min» debajo se leía como «¿6 o 3?»; el número grande es siempre lo que falta (ya con el retraso) y
// los minutos de retraso van solo en la ayuda y para el lector de pantalla.
const RETRASO_ETIQUETA_S = 120;
const enDirecto = (x) => (x.tiempo_real != null ? !!x.tiempo_real : !!x.origen && x.origen !== 'horario');
function etiquetaSalida(x) {
  if (!x || x.pasando) return '';
  if (!enDirecto(x)) return `<small class="etq etq-horario" title="${t('Hora del horario, sin datos en directo')}">${t('horario')}</small>`;
  const r = x.retraso_s;
  const n = r == null ? 0 : Math.round(Math.abs(r) / 60);
  if (r != null && r >= RETRASO_ETIQUETA_S) {
    const ayuda = t('Va {n} min tarde respecto a su horario; el tiempo que falta ya lo tiene en cuenta', { n });
    return `<small class="etq etq-retraso" title="${ayuda}" aria-label="${ayuda}">${t('con retraso')}</small>`;
  }
  if (r != null && r <= -RETRASO_ETIQUETA_S) {
    const ayuda = t('Va {n} min adelantado respecto a su horario; el tiempo que falta ya lo tiene en cuenta', { n });
    return `<small class="etq etq-adelanto" title="${ayuda}" aria-label="${ayuda}">${t('adelantado')}</small>`;
  }
  return `<small class="etq etq-directo" title="${t('Hora prevista con datos en directo')}">${t('en directo')}</small>`;
}
/* ------------------------------------------------------------------ avisos de los operadores */
// Obras, desvíos, paradas trasladadas, ascensores: lo que publican Dbus (su web) y Renfe. Se piden cada 10 min.
const REFRESCO_AVISOS_MS = 600000;
estado.avisos = [];
async function cargarAvisos() {
  try {
    const r = await fetch('/api/plan/avisos');
    if (!r.ok) return;
    estado.avisos = (await r.json()).avisos || [];
  } catch { return; }
  if (document.body.dataset.vista === 'lineas') { if (vl.detalle) pintarDetalle(); else if ($('#vl-tus')) pintarTusLineas(); }
}
// Avisos de una línea (por operador o por grupo: las tarjetas de parada traen el grupo) y de una parada
const avisosLinea = (op, linea) => estado.avisos.filter((a) => (a.operador === op || a.grupo === op) && a.lineas.includes(linea));
function avisosParada(ids, lineas) {
  return estado.avisos.filter((a) => a.paradas.some((p) => ids.includes(p))
    || lineas.some(([g, l]) => a.grupo === g && a.lineas.includes(l)));
}
const textoAviso = (a) => a.titulo[idioma] || a.titulo.es || a.titulo.eu || '';
// Fecha corta propia (no todos los móviles traen el euskera en Intl): «1 dic» / «abe. 1»
const MESES = { es: ['ene', 'feb', 'mar', 'abr', 'may', 'jun', 'jul', 'ago', 'sept', 'oct', 'nov', 'dic'],
  eu: ['urt', 'ots', 'mar', 'api', 'mai', 'eka', 'uzt', 'abu', 'ira', 'urr', 'aza', 'abe'],
  en: ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'] };
function fechaAviso(a) {
  const f = a.fecha_utc && new Date(a.fecha_utc);
  if (!f || Number.isNaN(f.getTime())) return '';
  if (idioma === 'eu') return `${MESES.eu[f.getMonth()]}. ${f.getDate()}`;
  return idioma === 'en' ? `${MESES.en[f.getMonth()]} ${f.getDate()}` : `${f.getDate()} ${MESES.es[f.getMonth()]}`;
}
function htmlListaAvisos(lista) {
  return `<ul class="avisos-lista">${lista.map((a) => {
    const url = a.url[idioma] || a.url.es || a.url.eu;
    return `<li><p>${esc(textoAviso(a))}</p><small>${esc(a.operador_nombre || a.fuente)}${a.fecha_utc ? ` · ${esc(fechaAviso(a))}` : ''}${url && /^https:\/\//.test(url)
      ? ` · <a href="${esc(url)}" target="_blank" rel="noopener">${t('Más información')}</a>` : ''}</small></li>`;
  }).join('')}</ul>`;
}
// En la ficha de la línea, a la vista; en la tarjeta de parada, plegados (que no tapen lo que falta)
const htmlAvisosFicha = (lista) => (lista.length ? `<section class="avisos" aria-label="${t('Avisos')}"><h2 class="vl-titulo">⚠ ${t('Avisos')}</h2>${htmlListaAvisos(lista)}</section>` : '');
const htmlAvisosTarjeta = (lista) => (lista.length ? `<details class="avisos-tarjeta"><summary>⚠ ${lista.length === 1 ? t('1 aviso') : t('{n} avisos', { n: lista.length })}</summary>${htmlListaAvisos(lista)}</details>` : '');

const textoDistancia = (m) => (m == null ? '' : m < 1000 ? `${m} m` : `${(m / 1000).toFixed(1).replace('.', ',')} km`);
// Respuesta calculada con tu ubicación (trae distancias); sin ella, las paradas serían las de cabecera
const conUbicacion = (f) => !!estado.yo && !f.sin_servicio && (f.sentidos || []).some((z) => z.parada.distancia_m != null);
const paradaDe = (f, s) => ({ id: s.parada.id, lat: s.parada.lat, lon: s.parada.lon, grupo: f.grupo, tipo: f.modo === 'bus' ? 'bus' : 'tren' });

const favEnMapa = () => estado.fav.filter((f) => !estado.ocultas.has(claveFav(f)));

// En el mapa ya no hay panel (comía mucho mapa): solo un chip con las líneas que se ven, que lleva a Líneas. Los
// tiempos van en las marcas de tus paradas, y todo lo demás (sentidos, ver u ocultar, recorrido) en «Tus líneas».
function pintarFavoritas() {
  const antes = [...estado.viajesCerca].join();
  estado.viajesCerca = new Set(favEnMapa().filter(conUbicacion).flatMap((f) => f.sentidos.map((s) => s.proximas[0]?.viaje).filter(Boolean)));
  if ([...estado.viajesCerca].join() !== antes) { pintar(); pintarTrenes(); }
  const vistas = lineasMostradas();
  const chip = $('#chip-lineas');
  chip.hidden = !vistas.length;
  const foco = lineaFoco();
  const placas = vistas.slice(0, 4).map((l) => `<span class="placa-linea" style="--c:${colorLinea(l)}">${esc(l.linea)}</span>`).join('')
    + (vistas.length > 4 ? `<span class="chip-mas">+${vistas.length - 4}</span>` : '');
  // Con una línea elegida: su placa (abre la ficha) y ✕ para quitarla y volver a ver todo lo elegido arriba
  chip.innerHTML = foco
    ? `<button class="chip-cuerpo" aria-label="${t('Ficha de la línea {l}', { l: esc(foco.linea) })}">${placas}</button>
       <button class="chip-quitar" aria-label="${t('Quitar la {l}', { l: esc(foco.linea) })}">✕</button>`
    : `<button class="chip-cuerpo" aria-label="${t('Viendo en el mapa {lista}. Abrir tus líneas', { lista: vistas.map((l) => esc(l.linea)).join(', ') })}">${placas}<span class="chip-ir">${t('Tus líneas ›')}</span></button>`;
  if (vistas.length) {
    chip.querySelector('.chip-cuerpo').onclick = () => { abrirVista('lineas'); if (foco) abrirLinea(foco.operador, foco.linea); };
    chip.querySelector('.chip-quitar')?.addEventListener('click', () => quitarVista(foco));
  }
  $('#favoritas-mapa').hidden = true;
  if (document.body.dataset.vista === 'lineas' && $('#vl-tus')) pintarTusLineas();
  pintarMias();
}

// «Tus líneas» (pestaña Líneas): cada una con sus dos sentidos, lo que falta y si se ve en el mapa
const textoSinMas = t('sin más hoy');
function htmlTusLineas() {
  const todas = lineasEnMapa();
  if (!todas.length) return '';
  return `<div class="vl-titulo-fila"><h2 class="vl-titulo">${t('Tus líneas')}</h2><button class="boton-texto vl-compartir" id="vl-compartir">${t('Compartir')}</button></div>
    <div class="tus-lineas">${todas.map((l) => {
      const f = estado.fav.find((x) => claveFav(x) === claveFav(l));
      const enMapa = !estado.ocultas.has(claveFav(l));
      const completo = modoDe(l) === 'completo';
      const filas = !f ? `<p class="tl-nota">${t('Cargando…')}</p>` : f.sin_servicio ? `<p class="tl-nota">${t('Hoy sin servicio')}</p>`
        : f.sentidos.map((s, k) => {
          const x = s.proximas[0];
          return `<button class="tl-sentido" data-clave="${esc(claveFav(l))}" data-k="${k}">
            <span class="tl-hacia"><i class="fav-tono" style="--t:${tonoSentido(colorLinea(l), k)}"></i>→ ${esc(s.destino)}</span>
            <b class="${x?.tiempo_real ? 'real' : 'prog'}">${x ? textoMinutos(x) : textoSinMas}${etiquetaSalida(x)}</b>
            <small>${esc(s.parada.nombre)}${s.parada.distancia_m != null ? ` · ${textoDistancia(s.parada.distancia_m)}` : ''}</small></button>`;
        }).join('');
      return `<article class="tl${enMapa ? '' : ' fuera'}">
        <div class="tl-cab"><button class="tl-ficha" data-operador="${esc(l.operador)}" data-linea="${esc(l.linea)}" aria-label="${t('Ficha de la línea {l}', { l: esc(l.linea) })}${avisosLinea(l.operador, l.linea).length ? `, ${t('con avisos')}` : ''}">
            <span class="placa-linea" style="--c:${colorLinea(l)}">${esc(l.linea)}</span>${avisosLinea(l.operador, l.linea).length
              ? `<span class="tl-aviso" title="${t('Hay avisos del operador')}" aria-hidden="true">!</span>` : ''}</button>
          <button class="tl-mapa" data-clave="${esc(claveFav(l))}" aria-pressed="${enMapa}">${enMapa ? t('En el mapa') : t('Oculta')}</button>
          <button class="tl-completo" data-clave="${esc(claveFav(l))}" aria-pressed="${completo}" title="${t('Recorrido completo, todas las paradas y autobuses')}">⤢</button>
          <button class="tl-quitar" data-clave="${esc(claveFav(l))}" aria-label="${t(esVista(l) ? 'Quitar la {l}' : 'Quitar de favoritas la {l}', { l: esc(l.linea) })}">${esVista(l) ? '×' : '★'}</button></div>
        <div class="tl-sentidos">${filas}</div></article>`;
    }).join('')}</div>`;
}

function pintarTusLineas() {
  const caja = $('#vl-tus');
  if (!caja) return;
  caja.innerHTML = htmlTusLineas();
  const linea = (clave) => lineasEnMapa().find((l) => claveFav(l) === clave);
  caja.querySelectorAll('.tl-ficha').forEach((b) => b.addEventListener('click', () => abrirLinea(b.dataset.operador, b.dataset.linea)));
  caja.querySelectorAll('.tl-mapa').forEach((b) => b.addEventListener('click', () => {
    estado.ocultas.has(b.dataset.clave) ? estado.ocultas.delete(b.dataset.clave) : estado.ocultas.add(b.dataset.clave);
    cambiaronLineasMapa();
  }));
  caja.querySelectorAll('.tl-completo').forEach((b) => b.addEventListener('click', () => {
    const c = b.dataset.clave;
    if (estado.modos[c] === 'completo') delete estado.modos[c]; else { estado.modos[c] = 'completo'; estado.ocultas.delete(c); }
    cambiaronLineasMapa();
  }));
  caja.querySelectorAll('.tl-quitar').forEach((b) => b.addEventListener('click', () => {
    const l = linea(b.dataset.clave);
    if (!l) return;
    if (esVista(l)) quitarVista(l); else alternarFavoritaLinea(l);
    if (!vl.detalle) pintarListaLineas();
  }));
  // Tocar un sentido: al mapa, en tu parada, con la línea a la vista
  caja.querySelectorAll('.tl-sentido').forEach((b) => b.addEventListener('click', () => {
    const f = estado.fav.find((x) => claveFav(x) === b.dataset.clave), s = f?.sentidos[b.dataset.k];
    if (!s) return;
    if (estado.ocultas.delete(b.dataset.clave)) cambiaronLineasMapa();
    abrirVista('mapa');
    mapa.flyTo([s.parada.lat, s.parada.lon], Math.max(mapa.getZoom(), 16), { duration: 0.6 });
    abrirParadaDe(paradaDe(f, s));
  }));
  $('#vl-compartir')?.addEventListener('click', compartirFavoritas);
}

/* --- los dos sentidos se distinguen: dos tonos de la misma línea, flechas y destino bajo el autobús --- */
// Sentido 1 con el color de la línea; sentido 2, el mismo aclarado. Se sigue reconociendo la línea por su color.
function tonoSentido(c, k) {
  const m = /^#?([0-9a-f]{6})$/i.exec(c || '');
  if (!k || !m) return c;
  const n = parseInt(m[1], 16);
  return '#' + [n >> 16, (n >> 8) & 255, n & 255].map((v) => Math.round(v + (255 - v) * 0.45).toString(16).padStart(2, '0')).join('');
}
// Texto legible sobre ese fondo (los tonos claros llevan texto oscuro)
function tintaSobre(c) {
  const m = /^#?([0-9a-f]{6})$/i.exec(c || '');
  if (!m) return '#fff';
  const n = parseInt(m[1], 16);
  return 0.299 * (n >> 16) + 0.587 * ((n >> 8) & 255) + 0.114 * (n & 255) > 165 ? '#111418' : '#fff';
}
const destinoCorto = (d) => (d || '').split(/\s*-\s*/)[0];
const placaTono = (f, k) => { const t = tonoSentido(colorLinea(f), k); return `<span class="placa-linea" style="--c:${t};color:${tintaSobre(t)}">${esc(f.linea)}</span>`; };
const JUNTAS_M = 80;                // tus dos paradas a menos de esto: una sola marca con las dos filas

// Tus paradas (una por sentido), por encima del resto con lo que falta
function pintarMias() {
  capaMias.clearLayers();
  for (const f of favEnMapa()) {
    if (!conUbicacion(f)) continue;
    const fila = (s, k) => { const x = s.proximas[0];
      return `<span class="pm-fila" data-k="${k}">${placaTono(f, k)}<b class="${x?.tiempo_real ? 'real' : 'prog'}">${x ? textoMinutos(x) : 'sin más hoy'}</b><small>→ ${esc(destinoCorto(s.destino))}</small></span>`; };
    const [s0, s1] = f.sentidos;
    const juntas = s1 && L.latLng(s0.parada.lat, s0.parada.lon).distanceTo([s1.parada.lat, s1.parada.lon]) < JUNTAS_M;
    // Paradas casi juntas (las dos aceras): una marca con las dos filas, que si no una tapa a la otra
    const grupos = juntas ? [[[s0, 0], [s1, 1]]] : f.sentidos.map((s, k) => [[s, k]]);
    for (const g of grupos) {
      const lat = g.reduce((a, [s]) => a + s.parada.lat, 0) / g.length, lon = g.reduce((a, [s]) => a + s.parada.lon, 0) / g.length;
      L.marker([lat, lon], { pane: 'lineaSel', zIndexOffset: 2000, keyboard: false,
        title: g.map(([s]) => `${f.linea} → ${s.destino}${s.proximas[0] ? `: ${textoMinutos(s.proximas[0])}` : ''} en ${s.parada.nombre}`).join(' · '),
        icon: L.divIcon({ className: 'parada-mia-icono', iconSize: null, iconAnchor: [14, 34 + (g.length - 1) * 30],
          html: `<span class="parada-mia${g.length > 1 ? ' doble' : ''}">${g.map(([s, k]) => fila(s, k)).join('')}</span>` }) })
        .on('click', (e) => {
          const k = Number(e.originalEvent?.target?.closest?.('[data-k]')?.dataset.k ?? g[0][1]);
          const s = f.sentidos[k] || g[0][0];
          abrirParadaDe(paradaDe(f, s));
        }).addTo(capaMias);
    }
  }
  pintarTramos();
}

/* --- al estilo Uber: del vehículo que llega a tu parada hasta ella, por el trazado de su viaje (lo calcula el servidor) --- */
// El vehículo de ese viaje: Dbus por su viaje_id; trenes por el viaje que da el planificador
function vehiculoDelViaje(grupo, viaje) {
  if (!viaje) return null;
  if (grupo === 'dbus') return estado.datos?.vehiculos.find((v) => v.viaje_id === viaje) || null;
  return (estado.trenes || []).find((t) => t.viaje === viaje) || null;
}
// Dbus codifica el coche en el trip_id (SSSS RRRR CCCC HHMM SS VV: servicio, ruta, coche, hora…). ¿Es «actual» un
// viaje anterior del mismo coche que «siguiente»? Entonces ese autobús es el que, tras la vuelta, hará «siguiente».
const anteriorDelCoche = (actual, siguiente) => /^\d{20}$/.test(actual || '') && /^\d{20}$/.test(siguiente || '')
  && actual !== siguiente && actual.slice(0, 12) === siguiente.slice(0, 12) && actual.slice(12, 16) <= siguiente.slice(12, 16);
// El vehículo que vendrá: el del propio viaje o, si aún no ha empezado, el coche que hace el anterior
function vehiculoQueViene(grupo, viaje) {
  const v = vehiculoDelViaje(grupo, viaje);
  if (v) return { veh: v, desde: null };
  if (grupo !== 'dbus') return null;
  const w = estado.datos?.vehiculos.find((x) => anteriorDelCoche(x.viaje_id, viaje));
  return w ? { veh: w, desde: w.viaje_id } : null;
}
// Donde se dibuja (el bus de Dbus va en su posición estimada, no en el GPS de hace ~2 min)
function posicionDibujada(grupo, veh) {
  const ll = grupo === 'dbus' ? estado.marcadores.get(veh.id)?.marker.getLatLng() : null;
  return ll ? [ll.lat, ll.lng] : [veh.lat, veh.lon];
}

function tramoDe(viaje, parada, pos, desde) {
  const clave = `${viaje}|${parada}|${desde || ''}`;
  const c = estado.tramos[clave];
  // Se vuelve a pedir si el vehículo se ha movido (>40 m) o cada 20 s; una petición en curso no se repite
  const movido = c?.lat == null || L.latLng(c.lat, c.lon).distanceTo(pos) > 40;
  const espera = c?.r === null ? 60000 : 20000;            // sin recorrido (ya pasó, no ha salido): no insistir
  if ((movido || !c.t || Date.now() - c.t > espera) && !c?.pidiendo) {
    estado.tramos[clave] = { ...c, pidiendo: true };
    const q = new URLSearchParams({ viaje, parada, lat: pos[0].toFixed(6), lon: pos[1].toFixed(6) });
    if (desde) q.set('desde', desde);
    fetch(`/api/plan/tramo?${q}`).then((r) => (r.ok ? r.json() : null)).then((r) => {
      estado.tramos[clave] = { r, lat: pos[0], lon: pos[1], t: Date.now() };
      pintarTramos();
    }).catch(() => { estado.tramos[clave] = { ...c, pidiendo: false, t: Date.now() }; });
  }
  return c?.r || null;
}

// Al abrir, una vez: tú, tus paradas y tus vehículos a la vista (salvo que ya hayas movido el mapa)
mapa.on('dragstart', () => { estado.mapaTocado = true; });
// Tocar el mapa pliega la lista de tus líneas (desplegada tapa media pantalla)
mapa.on('click', () => cerrarMenuOperadores());

// Flechas sobre el recorrido, apuntando hacia tu parada: dicen que el autobús viene y por dónde
function flechasEn(puntos, c, capa) {
  const lls = puntos.map((p) => L.latLng(p));
  let total = 0;
  for (let i = 1; i < lls.length; i++) total += lls[i - 1].distanceTo(lls[i]);
  const paso = Math.max(140, total / 12);
  let acum = 0, siguiente = paso / 2;
  for (let i = 1; i < lls.length; i++) {
    const a = lls[i - 1], b = lls[i], d = a.distanceTo(b);
    while (d > 0 && acum + d >= siguiente) {
      const f = (siguiente - acum) / d;
      const rumbo = (Math.atan2((b.lng - a.lng) * Math.cos(a.lat * Math.PI / 180), b.lat - a.lat) * 180 / Math.PI + 360) % 360;
      L.marker([a.lat + (b.lat - a.lat) * f, a.lng + (b.lng - a.lng) * f], { pane: 'tramos', interactive: false, keyboard: false,
        icon: L.divIcon({ className: 'flecha-tramo', iconSize: [16, 16], iconAnchor: [8, 8],
          html: `<svg viewBox="0 0 16 16" style="transform:rotate(${rumbo.toFixed(0)}deg)"><circle cx="8" cy="8" r="7.5" fill="${c}"/><path d="M4.5 10 L8 5.5 L11.5 10" fill="none" stroke="${tintaSobre(c)}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg>` }) }).addTo(capa);
      siguiente += paso;
    }
    acum += d;
  }
}
estado.siguen = new Map();          // vehículo -> capas que se mueven con él (halo y destino)

function pintarTramos() {
  capaTramos.clearLayers();
  estado.siguen = new Map();
  if (!estado.yo) return;
  const encuadre = L.latLngBounds([[estado.yo.lat, estado.yo.lon]]);
  let hay = false;
  for (const f of favEnMapa()) {
    if (!conUbicacion(f)) continue;
    f.sentidos.forEach((s, k) => {
      const c = tonoSentido(colorLinea(f), k);
      encuadre.extend([s.parada.lat, s.parada.lon]);
      const x = s.proximas[0];
      const viene = x && x.minutos <= TRAMO_MAX_MIN ? vehiculoQueViene(f.grupo, x.viaje) : null;
      if (!viene) return;                                 // aún no ha salido, no da posición o queda lejos
      const veh = viene.veh;
      const pos = posicionDibujada(f.grupo, veh);
      // Si aún hace su viaje anterior, el recorrido sigue hasta la cabecera y vuelve hasta tu parada
      const t = tramoDe(x.viaje, s.parada.id, pos, viene.desde);
      if (!t) return;                                     // sin recorrido fiable no se dibuja (nunca en línea recta)
      hay = true;
      t.puntos.forEach((q) => encuadre.extend(q));
      L.polyline(t.puntos, { pane: 'tramos', color: '#fff', weight: 9, opacity: 0.95, interactive: false }).addTo(capaTramos);
      L.polyline(t.puntos, { pane: 'tramos', color: c, weight: 5, opacity: 1, dashArray: t.aproximado ? '6 8' : null, interactive: false }).addTo(capaTramos);
      flechasEn(t.puntos, c, capaTramos);
      if (estado.siguen.has(veh.id)) return;              // el mismo autobús sirve los dos sentidos: un halo y un destino
      const halo = L.circleMarker(pos, { pane: 'tramos', radius: 22, color: c, weight: 3, fillColor: c, fillOpacity: 0.15, interactive: false }).addTo(capaTramos);
      const destino = L.marker(pos, { pane: 'lineaSel', interactive: false, keyboard: false,
        icon: L.divIcon({ className: 'destino-bus', iconSize: null, iconAnchor: [0, 0],
          html: `<span style="--c:${c};color:${tintaSobre(c)}">→ ${esc(destinoCorto(s.destino))}</span>` }) }).addTo(capaTramos);
      estado.siguen.set(veh.id, [halo, destino]);
    });
  }
  if (hay && !estado.tramoEncuadrado && !estado.mapaTocado && document.body.dataset.vista !== 'lineas') {
    estado.tramoEncuadrado = true;
    mapa.fitBounds(encuadre, { paddingTopLeft: [40, 130], paddingBottomRight: [80, 250], maxZoom: 16 });   // libre de píldoras y hoja
  }
}

/* --- modo «completo»: todo el recorrido en los dos sentidos y todas las paradas --- */
function detalleFav(f) {
  const c = estado.detallesFav[claveFav(f)];
  if (c && Date.now() - c.cargado < DETALLE_VIGENCIA_MS) return c.d;
  if (!c?.pidiendo) {
    estado.detallesFav[claveFav(f)] = { ...c, pidiendo: true };
    fetch(`/api/plan/linea?operador=${encodeURIComponent(f.operador)}&linea=${encodeURIComponent(f.linea)}`)
      .then((r) => (r.ok ? r.json() : null))
      .then((d) => { estado.detallesFav[claveFav(f)] = { d, cargado: Date.now() }; pintarCompletas(); })
      .catch(() => { estado.detallesFav[claveFav(f)] = { d: null, cargado: Date.now() }; });
  }
  return c?.d || null;
}

function pintarCompletas() {
  capaCompletas.clearLayers();
  for (const l of lineasMostradas().filter((x) => modoDe(x) === 'completo')) {
    const d = detalleFav(l);
    if (!d) continue;
    const c = colorLinea(d);
    const vistos = new Set();
    for (const s of d.sentidos) {
      const firma = `${s.trazado[0]}|${s.trazado[s.trazado.length - 1]}|${s.trazado.length}`;
      if (!vistos.has(firma)) {
        vistos.add(firma);
        L.polyline(s.trazado, { pane: 'tramos', color: '#fff', weight: 7, opacity: 0.8, interactive: false }).addTo(capaCompletas);
        L.polyline(s.trazado, { pane: 'tramos', color: c, weight: 4, opacity: 0.75, interactive: false }).addTo(capaCompletas);
      }
      s.paradas.forEach((p) => L.circleMarker([p.lat, p.lon], { pane: 'tramos', radius: 5, color: c, weight: 3, fillColor: '#fff', fillOpacity: 1 })
        .bindTooltip(`${esc(p.nombre)} → ${esc(s.destino)}`).on('click', () => abrirParadaDe({ ...p, grupo: d.grupo, tipo: d.modo === 'bus' ? 'bus' : 'tren' }))
        .addTo(capaCompletas));
    }
  }
}

// Desde Líneas: «Ver en el mapa» (modo cerca) o «Ver recorrido completo». La línea se suma a las tuyas.
function verLineaEnMapa(d, modo = 'cerca') {
  // Sustituye a la que hubiera: antes se iban sumando una encima de otra
  estado.vistas = [{ clave: claveFav(d), operador: d.operador, linea: d.linea, grupo: d.grupo, color: d.color }];
  estado.ocultas.delete(claveFav(d));
  if (modo === 'completo') estado.modos[claveFav(d)] = 'completo'; else delete estado.modos[claveFav(d)];
  estado.detallesFav[claveFav(d)] = { d, cargado: Date.now() };
  cambiaronLineasMapa();
  abrirVista('mapa');
  const lim = L.latLngBounds([]);
  if (modo === 'completo') d.sentidos.forEach((s) => s.trazado.forEach((q) => lim.extend(q)));
  else (vl.cerca?.sentidos || []).forEach((s) => lim.extend([s.parada.lat, s.parada.lon]));
  if (estado.yo) lim.extend([estado.yo.lat, estado.yo.lon]);
  if (lim.isValid()) mapa.fitBounds(lim, { paddingTopLeft: [30, 120], paddingBottomRight: [70, 250], maxZoom: 16 });
}

function quitarVista(l) {
  estado.vistas = estado.vistas.filter((v) => claveFav(v) !== claveFav(l));
  delete estado.modos[claveFav(l)];
  cambiaronLineasMapa();
}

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

/* ------------------------------------------------------------------ compartir favoritas con un enlace (sin cuentas) */
function mostrarToast(texto) {
  const t = $('#toast');
  t.textContent = texto;
  t.hidden = false;
  clearTimeout(estado.toastTimer);
  estado.toastTimer = setTimeout(() => { t.hidden = true; }, 6000);
}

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

// Un solo selector (el de arriba): Líneas enseña, por secciones, los transportes que tengas activos. Antes tenía sus
// propias pestañas de operador y no obedecía al de arriba (con solo Euskotren activo seguía en Dbus).
const gruposEnLineas = () => GRUPOS_LINEAS.filter(verGrupo);
async function cargarLineas() {
  vl.detalle = null;
  pintarCabezaLineas();
  const faltan = gruposEnLineas().filter((g) => !vl.listas[g]);
  if (faltan.length) $('#vl-cuerpo').innerHTML = `<p class="vl-nota">${t('Cargando líneas…')}</p>`;
  await Promise.all(faltan.map(async (g) => {
    try {
      const r = await fetch(`/api/plan/lineas?grupo=${encodeURIComponent(g)}`);
      if (r.ok) vl.listas[g] = (await r.json()).lineas;
    } catch { /* esa sección sale vacía */ }
  }));
  if (verGrupo('bici') && !bici.estaciones.length) await cargarEstacionesBici();
  if (document.body.dataset.vista === 'lineas' && !vl.detalle) pintarListaLineas();
}

function pintarCabezaLineas() {
  $('#vl-cabeza').innerHTML = `<label class="vl-buscar"><span class="sr">${t('Buscar línea')}</span>
      <input id="vl-buscador" type="search" placeholder="${t('Busca una línea o un destino')}" autocomplete="off" value="${esc(vl.filtro)}"></label>`;
  // Se puede buscar otra línea con una abierta: la búsqueda cierra la ficha
  $('#vl-buscador').addEventListener('input', (e) => { vl.filtro = e.target.value; vl.detalle = null; pintarListaLineas(); });
}

function filaLinea(l) {
  const destinos = (l.destinos || []).slice(0, 2).join(' ↔ ');
  const plano = (t) => (t || '').toLowerCase().replace(/[^a-z0-9ñ]/g, '');
  const nombre = l.nombre && !plano(destinos).includes(plano(l.nombre)) ? l.nombre : '';
  return `<li><button class="vl-linea" data-operador="${esc(l.operador)}" data-linea="${esc(l.linea)}">
      <span class="placa-linea" style="--c:${colorLinea(l)}">${esc(l.linea)}</span>
      <span class="vl-texto"><b>${esc(destinos || l.nombre || t('Línea {l}', { l: l.linea }))}</b>${vl.filtro.trim() && GRUPOS[l.grupo] ? `<small>${esc(t(GRUPOS[l.grupo].nombre))}</small>` : nombre && destinos ? `<small>${esc(nombre)}</small>` : ''}</span>
      <span class="vl-flecha" aria-hidden="true">›</span></button></li>`;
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

function pintarListaLineas() {
  const q = vl.filtro.trim().toLowerCase();
  const coincide = (l) => !q || l.linea.toLowerCase().startsWith(q) || (l.nombre || '').toLowerCase().includes(q)
    || (l.destinos || []).some((d) => d.toLowerCase().includes(q));
  const peso = (l) => (l.linea.toLowerCase() === q ? 0 : l.linea.toLowerCase().startsWith(q) ? 1 : 2);
  const grupos = gruposEnLineas();
  // Una sección por transporte activo, en el orden de GRUPOS (la bici, tras Dbus); al buscar, las líneas juntas
  const resultados = q ? grupos.flatMap((g) => vl.listas[g] || []).filter(coincide).sort((a, b) => peso(a) - peso(b)) : [];
  const secciones = q
    ? (resultados.length ? `<h2 class="vl-titulo">${t('Resultados · {n}', { n: resultados.length })}</h2><ul class="vl-lista">${resultados.map(filaLinea).join('')}</ul>` : '')
      + (verGrupo('bici') ? htmlEstacionesBici(q) : '')
    : Object.keys(GRUPOS).filter(verGrupo).map((g) => {
      if (g === 'bici') return htmlEstacionesBici('');
      const l = vl.listas[g] || [];
      return `<h2 class="vl-titulo">${esc(tn(l.length, '{g} · 1 línea', '{g} · {n} líneas', { g: t(GRUPOS[g].nombre) }))}</h2>`
        + (l.length ? `<ul class="vl-lista">${l.map(filaLinea).join('')}</ul>` : `<p class="vl-nota">${t('No se pudieron cargar.')}</p>`); }).join('');
  const favs = vl.favoritas.filter(coincide);
  // «¿De dónde a dónde?» retirado (7/12/2026): duplicaba «¿A dónde vas?» (Google Maps), que se queda
  $('#vl-cuerpo').innerHTML = (!q ? `<section id="vl-tus" aria-label="Tus líneas"></section>` : '') + (!q && MOSTRAR_ADONDE ? htmlADonde() : '')
    + (q && favs.length ? `<h2 class="vl-titulo">${t('Tus líneas')}</h2><ul class="vl-lista">${favs.map(filaLinea).join('')}</ul>` : '')
    + secciones
    + (q && !secciones ? `<p class="vl-nota">${t('Nada coincide.')}</p>` : '')
    + (!grupos.length && !verGrupo('bici') ? `<p class="vl-nota">${t('Elige arriba qué transportes ver.')}</p>` : '');
  $('#vl-cuerpo').querySelectorAll('.vl-linea[data-linea]').forEach((b) => b.addEventListener('click', () => abrirLinea(b.dataset.operador, b.dataset.linea)));
  $('#vl-cuerpo').querySelectorAll('.vl-bici').forEach((b) => b.addEventListener('click', () => { abrirVista('mapa'); abrirEstacionBici(b.dataset.bici); }));
  if (!q) pintarTusLineas();
  if (!q && MOSTRAR_ADONDE) iniciarADonde();
}

/* --- «¿A dónde vas?»: desde tu ubicación a cualquier calle o lugar, con el planificador de Google Maps --- */
// Oculto desde el 7/12/2026 (decisión del usuario): junto al buscador de líneas confundía, y para ir a una calle ya
// está Google Maps. El código se conserva: para volver a enseñarlo, true (ver docs/oportunidades.md, 1t)
const MOSTRAR_ADONDE = false;
// No competimos con Google en itinerarios puerta a puerta: se abre Google Maps (la app en el móvil) con el viaje en
// transporte público ya puesto. Sin clave ni coste; solo se envía lo que la persona escribe y su ubicación, al pulsar.
function htmlADonde() {
  return `<form class="adonde" id="adonde" role="search" aria-label="${t('A dónde vas')}">
      <label class="sr" for="adonde-destino">${t('¿A dónde vas?')}</label>
      <input id="adonde-destino" type="search" autocomplete="off" placeholder="${t('¿A dónde vas? Calle, lugar…')}" value="${esc(localStorage.getItem('plataforma.adonde') || '')}">
      <button type="submit" class="adonde-ir" aria-label="${t('Ver cómo llegar en Google Maps')}">${t('Cómo llegar ↗')}</button>
    </form>
`;
}

function iniciarADonde() {
  $('#adonde')?.addEventListener('submit', (e) => {
    e.preventDefault();
    const destino = $('#adonde-destino').value.trim();
    if (!destino) { $('#adonde-destino').focus(); return; }
    localStorage.setItem('plataforma.adonde', destino);
    // Sin ciudad, «calle Matía» podría ser de otro sitio: se añade Gipuzkoa si no se ha escrito
    const lugar = /gipuzkoa|guip[uú]zcoa|donostia|san sebasti/i.test(destino) ? destino : `${destino}, Gipuzkoa`;
    const q = new URLSearchParams({ api: '1', destination: lugar, travelmode: 'transit' });
    if (estado.yo) q.set('origin', `${estado.yo.lat.toFixed(4)},${estado.yo.lon.toFixed(4)}`);
    window.open(`https://www.google.com/maps/dir/?${q}`, '_blank', 'noopener');
  });
}

async function abrirLinea(operador, linea) {
  $('#vl-cuerpo').innerHTML = `<p class="vl-nota">${t('Cargando la línea…')}</p>`;
  try {
    const r = await fetch(`/api/plan/linea?operador=${encodeURIComponent(operador)}&linea=${encodeURIComponent(linea)}`);
    if (!r.ok) throw new Error(r.status);
    vl.detalle = await r.json();
    vl.sentido = 0;
    vl.dia = null; vl.dias = null; vl.paradaHorario = null;
    vl.cerca = null;
    vl.abierto = null;
  } catch { $('#vl-cuerpo').innerHTML = `<p class="vl-nota">${t('No se pudo cargar la línea.')}</p>`; return; }
  pintarDetalle();
  // Lo primero de la ficha: tu parada más cercana de esta línea y lo que falta
  const d = vl.detalle;
  const q = new URLSearchParams([['l', `${operador}:${linea}`]]);
  if (estado.yo) { q.set('lat', estado.yo.lat.toFixed(4)); q.set('lon', estado.yo.lon.toFixed(4)); }
  try {
    const r = await fetch(`/api/plan/favoritas?${q}`);
    if (r.ok && vl.detalle === d) { vl.cerca = (await r.json()).favoritas[0]; pintarDetalle(); }
  } catch { /* la ficha sigue sin el bloque */ }
  $('#vl-cuerpo').scrollTop = 0;
}

function htmlCercaDeTi(d) {
  const f = vl.cerca;
  if (!f) return `<div class="vl-cerca"><p class="vl-nota">${t('Buscando tus paradas…')}</p></div>`;
  if (f.sin_servicio) return `<div class="vl-cerca"><p class="vl-nota">${t('Hoy no tiene servicio.')}</p></div>`;
  if (!estado.yo) return `<div class="vl-cerca"><p class="vl-nota">${t('Activa la ubicación para ver tus paradas más cercanas y lo que falta.')}</p></div>`;
  return `<div class="vl-cerca"><h2 class="vl-titulo">${t('Cerca de ti')}</h2><ul>${f.sentidos.map((s) => `<li>
      <span class="vl-texto"><b>→ ${esc(s.destino)}</b><small>${esc(s.parada.nombre)} · ${textoDistancia(s.parada.distancia_m)}</small></span>
      <span class="vl-proximas">${s.proximas.length ? s.proximas.map((x, k) => `<span class="${x.tiempo_real ? 'real' : 'prog'}${k ? ' segunda' : ''}">${k ? '· ' : ''}${textoMinutos(x)}${k ? '' : etiquetaSalida(x)}</span>`).join('') : `<small>${t('sin más hoy')}</small>`}</span>
    </li>`).join('')}</ul></div>`;
}

// Horarios de otro día (C5): hoy y los seis siguientes, desde cualquier parada del sentido elegido
const DIAS_SEMANA = { es: ['dom', 'lun', 'mar', 'mié', 'jue', 'vie', 'sáb'], eu: ['ig.', 'al.', 'ar.', 'az.', 'og.', 'or.', 'lr.'],
  en: ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'] };
const claveHorario = (d, fecha) => `${d.operador}:${d.linea}:${fecha || ''}`;
function textoDia(fecha, i) {
  if (i === 0) return t('Hoy');
  if (i === 1) return t('Mañana');
  const f = new Date(`${fecha}T12:00:00`);
  return `${(DIAS_SEMANA[idioma] || DIAS_SEMANA.es)[f.getDay()]} ${f.getDate()}`;
}
async function cargarHorario(d, fecha) {
  const clave = claveHorario(d, fecha);
  if (vl.horarios[clave]) return;
  vl.horarios[clave] = { cargando: true };
  const q = new URLSearchParams({ operador: d.operador, linea: d.linea });
  if (fecha) q.set('fecha', fecha);
  try {
    const r = await fetch(`/api/plan/horario?${q}`);
    vl.horarios[clave] = r.ok ? await r.json() : { error: r.status === 503 ? t('Preparando el horario de ese día…') : t('No se pudo cargar el horario.') };
    if (r.status === 503) setTimeout(() => { delete vl.horarios[clave]; }, 30000);
  } catch { vl.horarios[clave] = { error: t('No se pudo cargar el horario.') }; }
  if (vl.detalle === d) pintarHorario();
}
function pintarHorario() {
  const caja = $('#vl-horario-cuerpo'), d = vl.detalle;
  if (!caja || !d) return;
  const ahora = new Date();
  caja.innerHTML = htmlHorario(d, d.sentidos[vl.sentido], `${String(ahora.getHours()).padStart(2, '0')}:${String(ahora.getMinutes()).padStart(2, '0')}`);
  activarHorario();
  const elegido = caja.querySelector('.vl-dia[aria-selected="true"]');   // el día elegido, siempre a la vista en la fila
  if (elegido) elegido.parentElement.scrollLeft = elegido.offsetLeft - (elegido.parentElement.clientWidth - elegido.offsetWidth) / 2;
}
function htmlHorario(d, s, hhmmAhora) {
  const h = vl.horarios[claveHorario(d, vl.dia)];
  if (!h || h.cargando) {
    if (vl.abierto === 'horarios') cargarHorario(d, vl.dia);
    return `<p class="vl-nota">${t('Cargando…')}</p>`;
  }
  const dias = h.dias || vl.dias || [];
  if (h.dias) vl.dias = h.dias;
  const chips = dias.length ? `<div class="vl-dias" role="tablist" aria-label="${t('Día')}">${dias.map((x, i) =>
    `<button role="tab" class="vl-dia ${x.estado}" data-fecha="${x.fecha}" aria-selected="${x.fecha === (vl.dia || dias[0].fecha)}">${textoDia(x.fecha, i)}${
      x.estado === 'normal' ? '' : `<small>${x.estado === 'reducido' ? t('reducido') : t('sin servicio')}</small>`}</button>`).join('')}</div>` : '';
  if (h.error) return `${chips}<p class="vl-nota">${esc(h.error)}</p>`;
  if (h.estado === 'sin_servicio' || !h.sentidos.length) return `${chips}<p class="vl-aviso-dia">${t('Sin servicio este día.')}</p>`;
  const sh = h.sentidos.find((x) => x.destino === s.destino) || h.sentidos[0];
  const conHoras = sh.paradas.filter((p) => p.horas.length);
  const cerca = vl.cerca?.sentidos?.find((x) => x.destino === s.destino)?.parada?.id;
  const elegida = conHoras.find((p) => p.id === vl.paradaHorario) || conHoras.find((p) => p.id === cerca) || conHoras[0];
  if (!elegida) return `${chips}<p class="vl-aviso-dia">${t('Sin servicio este día.')}</p>`;
  const normal = Math.max(...dias.map((x) => x.salidas));
  const aviso = h.estado === 'reducido' ? `<p class="vl-aviso-dia">${t('Servicio reducido: {n} salidas (un día normal, {m}).', { n: h.salidas ?? dias.find((x) => x.fecha === h.fecha)?.salidas, m: normal })}</p>` : '';
  const esHoy = !vl.dia || vl.dia === dias[0]?.fecha;
  const proxima = esHoy ? elegida.horas.findIndex((x) => x >= hhmmAhora) : -1;
  return `${chips}${aviso}
    <label class="vl-desde">${t('Desde')} <select id="vl-hor-parada">${conHoras.map((p) =>
      `<option value="${esc(p.id)}"${p === elegida ? ' selected' : ''}>${esc(p.nombre)}</option>`).join('')}</select></label>
    <div class="vl-horas">${elegida.horas.map((x, i) => `<span class="${esHoy && proxima >= 0 && i < proxima ? 'pasada' : i === proxima ? 'siguiente' : ''}">${x}</span>`).join('')}</div>`;
}
function activarHorario() {
  document.querySelectorAll('.vl-dia').forEach((b) => b.addEventListener('click', () => {
    vl.dia = b.dataset.fecha === vl.dias?.[0]?.fecha ? null : b.dataset.fecha;
    pintarHorario();
  }));
  $('#vl-hor-parada')?.addEventListener('change', (e) => { vl.paradaHorario = e.target.value; pintarHorario(); });
}

// Ficha de una línea: lo primero, tus paradas en los dos sentidos; paradas y horarios, plegados
function pintarDetalle() {
  const d = vl.detalle, s = d.sentidos[vl.sentido];
  const fav = esFavorita(d);
  const ahora = new Date();
  const hhmmAhora = `${String(ahora.getHours()).padStart(2, '0')}:${String(ahora.getMinutes()).padStart(2, '0')}`;
  const sentidos = d.sentidos.length > 1 ? `<div class="vl-sentidos${d.sentidos.length > 2 ? ' muchos' : ''}" role="tablist" aria-label="${t('Sentido')}">${d.sentidos.map((x, i) =>
    `<button role="tab" class="vl-sentido" data-i="${i}" aria-selected="${i === vl.sentido}">${t('Hacia {d}', { d: esc(x.destino) })}</button>`).join('')}</div>` : '';
  $('#vl-cuerpo').innerHTML = `
    <button class="vl-volver" id="vl-volver">${t('‹ Líneas')}</button>
    <div class="vl-ficha">
      <span class="placa-linea grande" style="--c:${colorLinea(d)}">${esc(d.linea)}</span>
      <div class="vl-texto"><b>${esc(d.nombre || s.destino)}</b><small>${esc(d.operador_nombre)}</small></div>
      <button class="vl-estrella" id="vl-fav" aria-pressed="${fav}" aria-label="${fav ? t('Quitar de favoritas') : t('Añadir a favoritas')}">${ESTRELLA_LLENA}</button>
    </div>
    ${htmlAvisosFicha(avisosLinea(d.operador, d.linea))}
    ${htmlCercaDeTi(d)}
    <button class="boton-principal vl-mapa" id="vl-ver-mapa">${t('Ver en el mapa')}</button>
    <details class="vl-plegable" id="vl-paradas"${vl.abierto === 'paradas' ? ' open' : ''}><summary>${t('Todas las paradas y recorrido')}</summary>
      <button class="boton-borde vl-completo" id="vl-ver-completo">${t('Ver recorrido completo en el mapa')}</button>
      ${sentidos}
      <ol class="vl-paradas" style="--c:${colorLinea(d)}">${s.paradas.map((p, i) => `<li>
        <span class="vl-punto" aria-hidden="true"></span>
        <span class="vl-parada">${esc(p.nombre)}</span>
        <span class="vl-proximas">${i === s.paradas.length - 1 ? `<small>${t('Final')}</small>` : p.proximas.length ? p.proximas.map((x, k) =>
          `<span class="${x.tiempo_real ? 'real' : 'prog'}${k ? ' segunda' : ''}">${k ? '· ' : ''}${textoMinutos(x)}</span>`).join('') : '<small>—</small>'}</span>
      </li>`).join('')}</ol>
    </details>
    <details class="vl-plegable" id="vl-horarios"${vl.abierto === 'horarios' ? ' open' : ''}><summary>${t('Horarios')}</summary>
      ${sentidos}
      <div id="vl-horario-cuerpo">${htmlHorario(d, s, hhmmAhora)}</div>
    </details>
`;
  $('#vl-volver').onclick = () => { vl.detalle = null; pintarListaLineas(); };
  $('#vl-fav').onclick = () => { alternarFavoritaLinea(d); pintarDetalle(); };
  $('#vl-ver-mapa').onclick = () => verLineaEnMapa(d, 'cerca');
  $('#vl-ver-completo').onclick = () => verLineaEnMapa(d, 'completo');
  ['paradas', 'horarios'].forEach((k) => $(`#vl-${k}`).addEventListener('toggle', (e) => {
    if (e.target.open) vl.abierto = k; else if (vl.abierto === k) vl.abierto = null;
    if (k === 'horarios' && e.target.open) pintarHorario();          // el horario se pide al abrirlo, no antes
  }));
  document.querySelectorAll('.vl-sentido').forEach((b) => b.addEventListener('click', () => { vl.sentido = Number(b.dataset.i); vl.paradaHorario = null; pintarDetalle(); }));
  activarHorario();
}

/* ------------------------------------------------------------------ arranque */
// La última vista del mapa se recuerda (al volver, el mapa está donde lo dejaste)
(() => {
  const v = leerLS('plataforma.mapa.vista', null);
  if (v && Number.isFinite(v.lat) && Number.isFinite(v.lon) && !params.get('parada') && !params.get('yo')) {
    mapa.setView([v.lat, v.lon], v.z); estado.vistaRestaurada = true;
  }
  let t;
  mapa.on('moveend', () => { clearTimeout(t); t = setTimeout(() => { const c = mapa.getCenter();
    localStorage.setItem('plataforma.mapa.vista', JSON.stringify({ lat: +c.lat.toFixed(5), lon: +c.lng.toFixed(5), z: mapa.getZoom() })); }, 800); });
})();
importarFavoritas();
cargarFavoritas();
pintarCompletas();                 // líneas que dejaste en «recorrido completo»
setInterval(cargarFavoritas, REFRESCO_FAV_MS);
cargarAvisos();
setInterval(cargarAvisos, REFRESCO_AVISOS_MS);
seguirUbicacion();
ajustarParadasVisibles();
(async function iniciar() {
  try {
    const r = await fetch('/api/rutas');
    if (!r.ok) throw new Error(`HTTP ${r.status}`);
    estado.rutas = await r.json();
  } catch { estado.rutas = []; }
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
    // Hace de ubicación (para probar sin https, donde el navegador no la da)
    if (Number.isFinite(la) && Number.isFinite(lo)) { marcarYo(la, lo, true); if (!estado.tramoEncuadrado) mapa.setView([la, lo], 15); cargarFavoritas(); }
  }
})();

/* ------------------------------------------------------------------ bici: dBizi y bidegorris */
// Un transporte más. Al elegir «Bici»: los bidegorris de toda Gipuzkoa (OpenStreetMap, a cualquier zoom: el fondo
// solo los trae desde el 13) y, de cerca, las estaciones de dBizi con sus bicis y anclajes libres (GBFS, cada 30 s).
// Alquilar no se puede desde aquí: la tarjeta lleva a la app de dBizi (PBSC), la de las tiendas que enlaza dbizi.eus.
const ZOOM_BICI = 14, ZOOM_BICI_DETALLE = 16, REFRESCO_BICI_MS = 30000;   // de 14 a 15, compactas (no tapan las paradas)
mapa.createPane('bidegorris').style.zIndex = 420;          // sobre el fondo, bajo paradas y vehículos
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
mapa.attributionControl.addAttribution('Bici: dBizi');   // los bidegorris son de OpenStreetMap, ya acreditado
pintarBici();

/* ------------------------------------------------------------------ información e idioma */
// Información: cuarta pestaña de la barra (también desde los créditos); EU | ES | EN, arriba a la derecha, cambia el idioma
traducirPagina();
$('#info-volver').onclick = () => abrirVista('mapa');
// Texto grande: se guarda en el móvil y se aplica antes de pintar (la clase va en <html> y la pone i18n.js al cargar)
$('#texto-grande').setAttribute('aria-pressed', String(document.documentElement.classList.contains('grande')));
$('#texto-grande').addEventListener('click', () => {
  const grande = document.documentElement.classList.toggle('grande');
  localStorage.setItem('plataforma.textoGrande', grande ? 'si' : 'no');
  $('#texto-grande').setAttribute('aria-pressed', String(grande));
});
document.querySelectorAll('.idioma-mini button').forEach((b) => {
  b.setAttribute('aria-pressed', String(b.dataset.idioma === idioma));
  b.addEventListener('click', () => cambiarIdioma(b.dataset.idioma));
});
