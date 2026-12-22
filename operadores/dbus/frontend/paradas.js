/* Paradas y estaciones en el mapa (marcas, burbujas por operador y zoom, estaciones con varios andenes juntos) y la
   tarjeta con lo que falta para cada línea (hoja en el móvil, ventana en pantallas anchas). Recibe del resto de la app
   lo que toca (visibilidad, avisos) para no depender de app.js. */
import { esc, color, metros, distHaversine, sinTildes, varsPlaca } from './util.js';
import { pedirJson, esAprox, htmlAprox, oidoAprox } from './carga.js';
import { crearFichaViva } from './fichaviva.js';
// De lejos, burbujas con cuántas paradas (o buses) hay; al acercarse se abren y se ve el detalle. Una burbuja por
// operador, con su color, para que se distinga qué hay en cada zona. Solo los operadores elegidos.
// En este orden en todas partes (menú, bienvenida, Líneas): de Donostia hacia la provincia (decisión del 7/12/2026)
export const GRUPOS = {
  dbus: { nombre: 'Dbus', detalle: 'Autobús de Donostia', color: '#0a67b5' },
  bici: { nombre: 'Bici', detalle: 'dBizi y bidegorris', color: '#0e9f8e' },
  euskotren: { nombre: 'Euskotren', detalle: 'Topo y tren', color: '#1747a6' },
  lurraldebus: { nombre: 'Lurraldebus', detalle: 'Autobús por Gipuzkoa', color: '#3f8a2b' },
  renfe: { nombre: 'Renfe', detalle: 'Cercanías', color: '#d52b1e' },
  urbano: { nombre: 'Urbanos', detalle: 'Irun, Errenteria, Hernani…', color: '#e07b12' },
};
export const GLIFO = {
  bus: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M7 3h10a3 3 0 0 1 3 3v10a2 2 0 0 1-1 1.73V19.5a1.5 1.5 0 0 1-3 0V18H8v1.5a1.5 1.5 0 0 1-3 0v-1.77A2 2 0 0 1 4 16V6a3 3 0 0 1 3-3zm-.5 3.5v5h11v-5h-11zm1.25 7a1.25 1.25 0 1 0 0 2.5 1.25 1.25 0 0 0 0-2.5zm8.5 0a1.25 1.25 0 1 0 0 2.5 1.25 1.25 0 0 0 0-2.5z"/></svg>',
  bici: '<svg viewBox="0 0 24 24" aria-hidden="true" class="glifo-bici"><circle cx="5.5" cy="16" r="3.6"/><circle cx="18.5" cy="16" r="3.6"/><path d="M5.5 16 9.2 8.5h6.3L18.5 16M9.2 8.5 12.3 16l3.2-7.5M8 5.5h3"/></svg>',
  tren: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M8 2h8a4 4 0 0 1 4 4v9a3 3 0 0 1-2.2 2.9l1.7 2.6h-2.4L15.6 18H8.4l-1.5 2.5H4.5l1.7-2.6A3 3 0 0 1 4 15V6a4 4 0 0 1 4-4zm-1.5 4.5V11h11V6.5h-11zM8 13.5a1.3 1.3 0 1 0 0 2.6 1.3 1.3 0 0 0 0-2.6zm8 0a1.3 1.3 0 1 0 0 2.6 1.3 1.3 0 0 0 0-2.6z"/></svg>',
};
// #391 (C2): cada línea de la ficha de parada, una fila con «›» como en Cerca; al tocarla, seguir.js enseña su próximo bus en el mapa
export const ESTADO_FICHA = '<p class="ficha-estado" role="status"></p>';
export const htmlFilaFicha = (f) => `<li class="salida" data-ficha="1" data-origen="parada" data-parada="${esc(f.parada)}" data-grupo="${esc(f.grupo)}" data-linea="${esc(f.linea)}"
    data-operador="${esc(f.operador || '')}" data-destino="${esc(f.destino)}" data-viaje="${esc(f.viaje || '')}" data-hora="${esc(f.hora || '')}" data-en="${esc(f.en ?? '')}" data-dato="${esc(f.dato ?? '')}" data-minutos="${esc(f.minutos)}"
    data-pasando="${f.pasando ? 1 : 0}" data-posicion="${f.posicion ? 1 : 0}" data-directo="${f.prog ? 0 : 1}" data-color="${esc(f.color)}" style="${esc(varsPlaca(f.color))}">
    <button type="button" class="salida-fila" aria-pressed="false" aria-label="${esc(t('Ver en el mapa, {fila}', { fila: `${f.linea} → ${f.destino}, ${oidoAprox(f.falta, f.aprox)}` }))}"><span class="num">${esc(f.linea)}</span>
    <span class="dest">${esc(f.destino)}</span><span class="min${f.prog ? ' prog' : ''}">${f.falta}${f.aprox ? htmlAprox() : ''}${f.etiqueta || ''}</span><span class="chev" aria-hidden="true">›</span></button></li>`;
// A zoom 13 había medio centenar de burbujas con número (paradas de cinco operadores, autobuses y trenes) y no se
// sabía qué contaba cada una. Ahora las paradas de autobús solo aparecen de cerca (zoom 15), una a una y sin burbujas;
// las estaciones de tren, pocas y útiles para orientarse, siempre. Las únicas burbujas con número son de vehículos.
const ZOOM_PARADAS_BUS = 15, ZOOM_ESTACIONES = 11;
// Al abrir una parada el mapa se recentra sin animar: la parada salta y un segundo toque (el de quien repite) cae en el
// mapa. Ese click no debe cerrar la ficha recién abierta; pasado este plazo, tocar el mapa la cierra como siempre.
export const ESPERA_TRAS_ABRIR_MS = 600;
// Cada marca tiene una caja tocable de 44×44 px (el disco visible es de 28 o 22): las cajas vecinas se solapan, y el
// navegador daría el toque a la que esté encima aunque el dedo caiga más cerca de otra. Gana la marca cuyo centro esté
// más cerca del dedo y a 22 px o menos; más lejos, el toque es del mapa. Empate: el id menor (en orden numérico: dbus:9 antes que dbus:10), y luego el orden recibido.
export const RADIO_TOQUE_PX = 22;
export function paradaDelToque(punto, candidatos, radio = RADIO_TOQUE_PX) {
  let mejor = null, dMejor = Infinity;
  for (const c of candidatos) {
    const d = Math.hypot(c.x - punto.x, c.y - punto.y);
    if (d > radio) continue;
    if (d < dMejor || (d === dMejor && String(c.id ?? '').localeCompare(String(mejor.id ?? ''), 'en', { numeric: true }) < 0)) { mejor = c; dMejor = d; }
  }
  return mejor;
}
export const tocarMapaCierra = (ahora, abiertaEn) => abiertaEn == null || ahora - abiertaEn >= ESPERA_TRAS_ABRIR_MS;
export const crearCluster = (L, grupo, zoomDetalle, buses) => L.markerClusterGroup({
  chunkedLoading: true, showCoverageOnHover: false, spiderfyOnMaxZoom: false, maxClusterRadius: 60,
  disableClusteringAtZoom: zoomDetalle, clusterPane: 'paradas',
  iconCreateFunction: (c) => L.divIcon({ className: `cluster g-${grupo}${buses ? ' buses' : ''}`, iconSize: [44, 44],
    html: `<span><b>${c.getChildCount()}</b>${buses ? `<small>${t('buses')}</small>` : ''}</span>` }),
});

// PA2 (#166): un único grupo para todas las paradas visibles (de cualquier operador). Dos marcas a 24 px o menos del
// centro se juntan en una «pila»: el icono de la parada de delante con un segundo disco detrás, sin número. Sin zoom
// al tocarla (se abre su lista) y sin abanico; a zoom 19 las que sigan juntas se quedan en pila.
export const RADIO_PILA_PX = 24, DESPLAZA_PILA_PX = 10, MARGEN_MARCA_PX = 40;   // MARGEN: hueco entre la marca y el borde de la hoja
// Delante, el tren; después, el orden de GRUPOS (de Donostia hacia la provincia), el nombre y el id (numérico: dbus:9 antes que dbus:10)
export function ordenarPila(lista) {
  const grupos = Object.keys(GRUPOS), rango = (p) => (grupos.includes(p.grupo) ? grupos.indexOf(p.grupo) : grupos.length);
  const nombre = (p) => sinTildes(String(p.nombre ?? '')).toLowerCase();
  return [...lista].sort((a, b) => (b.tipo === 'tren') - (a.tipo === 'tren') || rango(a) - rango(b)
    || (nombre(a) < nombre(b) ? -1 : nombre(a) > nombre(b) ? 1 : 0)
    || String(a.id ?? '').localeCompare(String(b.id ?? ''), 'en', { numeric: true }));
}
export const etiquetaPila = (lista) => t('{n} paradas aquí, {lista}', { n: lista.length, lista: lista.map((p) => p.nombre).join(', ') });
// Cada cara es la parada suelta de su operador (mismo círculo o cuadrado, mismo glifo), a 24 px: nada de color propio de la pila (#195)
const caraPila = (p, n) => `<span class="cara c${n} g-${esc(p.grupo)} t-${esc(p.tipo || 'bus')}"><span class="ip">${GLIFO[p.tipo] || GLIFO.bus}</span></span>`;
// `lista` ya va ordenada. Hasta tres caras: primero una por operador, en ese orden, y luego el resto (#198: dos de Dbus escondían la
// de Lurraldebus). Dos, en horizontal (±DESPLAZA_PILA_PX); tres o más, en triángulo, sin contador. En el DOM, de atrás adelante
export const carasPila = (lista, n = 3) => { const una = lista.filter((p, i) => lista.findIndex((q) => q.grupo === p.grupo) === i); return [...una, ...lista.filter((p) => !una.includes(p))].slice(0, n); };
export const htmlIconoPila = (lista) => {
  const caras = carasPila(lista).map((p, i) => caraPila(p, i + 1)).reverse().join('');
  return `<span class="pila-caja de${Math.min(lista.length, 3)}" role="img" aria-label="${esc(etiquetaPila(lista))}">${caras}</span>`;
};
// `alCargar(hechas, total)`: markercluster mete las marcas por trozos (chunkedLoading) y avisa al acabar cada uno
// Sin animar (#215): animado, acercar saltando a otra zona no metía las paradas que ya iban sueltas fuera del encuadre de antes
export const crearGrupoParadas = (L, paradaDe, alCargar = null) => L.markerClusterGroup({
  animate: false, chunkedLoading: true, chunkProgress: alCargar, volverSolo: true, showCoverageOnHover: false, zoomToBoundsOnClick: false, spiderfyOnMaxZoom: false,
  maxClusterRadius: RADIO_PILA_PX, clusterPane: 'markerPane',   // como las paradas sueltas: por encima de las vías (tramos, 590); los buses (+5000) siguen encima
  iconCreateFunction: (c) => L.divIcon({ className: 'icono-parada pila', iconSize: [44, 44], iconAnchor: [22, 22],
    html: htmlIconoPila(ordenarPila(c.getAllChildMarkers().map(paradaDe).filter(Boolean))) }),
});

// Euskotren y Renfe publican un andén por sentido (y Lurraldebus, a veces, una parada por acera) con el mismo nombre:
// se juntan en una sola marca, y su tarjeta da los dos sentidos. Antes la marca de encima escondía el otro sentido.
export const JUNTAR_ESTACION_M = 120;
export function agruparEstaciones(paradas, distancia = distHaversine) {
  const salida = [], porClave = new Map();
  for (const p of paradas) {
    if (p.grupo === 'dbus') { salida.push(p); continue; }        // Dbus tiene su propia tarjeta por parada
    const clave = `${p.grupo}|${sinTildes(p.nombre)}`;
    const cerca = (porClave.get(clave) || []).find((e) => distancia([e.lat, e.lon], [p.lat, p.lon]) < JUNTAR_ESTACION_M);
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

export function crearParadas({ estado, L, mapa, params, verGrupo, lineaFoco, lineasActivas, avisosParada, htmlAvisosTarjeta, etiquetaSalida, apodoLinea = () => '', htmlFestivoEstimado = () => '', enfocarBus, tus, alAbrir, abrirPila, alCambiarAbierta, reloj = Date.now }) {
  const $ = (s) => document.querySelector(s);
  const cluster = (grupo, zoomDetalle, buses) => crearCluster(L, grupo, zoomDetalle, buses);
  const iconos = {};
  const iconoParada = (grupo, tipo) => (iconos[grupo + tipo] ||= L.divIcon({
    className: `icono-parada g-${grupo} t-${tipo}`, iconSize: [44, 44], iconAnchor: [22, 22],
    html: `<div class="ip">${GLIFO[tipo] || GLIFO.bus}</div>`,
  }));
  const paradaDeMarca = new Map();                 // marca -> parada (lo que la pila necesita saber de cada una)
  const enGrupo = new Set();                       // marcas que están ahora en el grupo
  // Mientras el grupo mete marcas por trozos no se saca del mapa: markercluster seguiría con el trozo siguiente sin mapa, lanzaría
  // un TypeError y las marcas que faltaban se perderían hasta recargar. Se saca (si sigue tocando) cuando acaba, y después de
  // su último paso: el aviso de chunkProgress llega antes, y sacarlo ahí rompía ese paso (crearRejillas, mapa.js)
  const cargando = () => (estado.grupoParadas.pendientes ?? 0) > 0;
  estado.grupoParadas = crearGrupoParadas(L, (m) => paradaDeMarca.get(m), (hechas, total) => { if (hechas >= total) setTimeout(actualizarParadasPorZoom); });
  // Rehechas las rejillas fuera del mapa (cambio de zoom mínimo), vuelve si el zoom que quede tras el encuadre lo pide
  estado.grupoParadas.on('rehecho', () => setTimeout(actualizarParadasPorZoom));
  estado.capasEstacion = Object.fromEntries(Object.keys(GRUPOS).map((g) => [g, L.layerGroup()]));

  // Qué se ve: el grupo (autobuses y, desde el zoom 15, estaciones) solo de cerca y sin línea elegida; las estaciones, de
  // lejos (zoom 11 a 14), en sus capas. En el grupo entran solo las marcas de los operadores elegidos: un operador
  // oculto no cuenta en ninguna pila.
  function actualizarParadasPorZoom() {
    const z = mapa.getZoom(), foco = !!lineaFoco();             // con una línea elegida, sin paradas generales
    const deCerca = z >= ZOOM_PARADAS_BUS, sube = [], baja = [], g = estado.grupoParadas;
    // En el mapa, lo que el grupo tiene de verdad: a mitad de una carga, quitar una marca que aún no ha entrado no hacía nada (un tren a zoom 12, en el grupo y en su capa)
    const esta = g._map ? (m) => m.__parent?._group === g : (m) => enGrupo.has(m);
    for (const { m, p } of marcas) {
      const quiere = verGrupo(p.grupo) && (p.tipo !== 'tren' || deCerca);
      if (quiere !== esta(m)) (quiere ? sube : baja).push(m);
      quiere ? enGrupo.add(m) : enGrupo.delete(m);
    }
    // Una marca nunca está a la vez en el grupo y en la capa de estaciones: se saca de donde estaba antes de meterla en la otra.
    // Si no, la que ya está en el mapa no se «añade» y la otra capa, al quitarla, la borra: la estación desaparecía al cambiar de zoom.
    const deEstacion = (fn) => { for (const { m, p } of marcas) if (p.tipo === 'tren') fn(estado.capasEstacion[p.grupo], m); };
    if (baja.length) estado.grupoParadas.removeLayers(baja);
    if (deCerca) deEstacion((capa, m) => capa.removeLayer(m));
    if (sube.length) estado.grupoParadas.addLayers(sube);
    if (!deCerca) deEstacion((capa, m) => { if (!enGrupo.has(m)) capa.addLayer(m); });
    if (!foco && deCerca) estado.grupoParadas.addTo(mapa);
    else if (!cargando()) estado.grupoParadas.remove();
    for (const g of Object.keys(GRUPOS)) (!foco && verGrupo(g) && z >= ZOOM_ESTACIONES) ? estado.capasEstacion[g].addTo(mapa) : estado.capasEstacion[g].remove();
  }
  mapa.on('zoomend', actualizarParadasPorZoom);
  // Dbus filtrado por líneas: sus paradas solo si son de alguna línea elegida
  function paradasDbusElegidas() {
    if (!estado.seleccion.size) return null;
    const s = new Set();
    for (const l of estado.seleccion) (estado.paradasLinea[l] || []).forEach((p) => s.add('dbus:' + p.id));
    return s;
  }

  // Marcas pintadas ahora; lo que está a la vista (una marca suelta o una pila entera) compite por el toque
  const marcas = [];
  function candidatosToque() {
    const salida = [], pilas = new Set(), punto = (ll) => mapa.latLngToContainerPoint(ll);
    for (const { m, p } of marcas) {
      const capa = enGrupo.has(m) ? estado.grupoParadas : estado.capasEstacion[p.grupo];
      if (!mapa.hasLayer(capa) || !capa.hasLayer(m)) continue;
      const v = capa === estado.grupoParadas ? capa.getVisibleParent(m) : m;
      if (!v) continue;
      if (v === m) { const c = punto(m.getLatLng()); salida.push({ x: c.x, y: c.y, id: p.id, parada: p }); continue; }
      if (pilas.has(v)) continue;
      pilas.add(v);
      const lista = ordenarPila(v.getAllChildMarkers().map((x) => paradaDeMarca.get(x)).filter(Boolean)), c = punto(v.getLatLng());
      salida.push({ x: c.x, y: c.y, id: lista[0]?.id, parada: lista[0], pila: lista, latlng: v.getLatLng(), icono: v._icon });
    }
    return salida;
  }
  const abrirGanadora = (g) => (g.pila ? abrirPila(g.pila, g.latlng, g.icono) : abrirParadaDe(g.parada));
  function resolverToque(e, porDefecto) {
    const o = e.originalEvent, dedo = o && Number.isFinite(o.clientX) && mapa.mouseEventToContainerPoint(o);
    if (!dedo) return porDefecto();
    const gana = paradaDelToque(dedo, candidatosToque());
    if (gana) abrirGanadora(gana);
    else tocarMapaDeVerdad(o);       // la caja de 44 px es más grande que la marca: fuera de los 22 px, es el mapa
  }
  const tocarMarca = (e, p) => resolverToque(e, () => abrirParadaDe(p));
  estado.grupoParadas.on('clusterclick', (e) => resolverToque(e, () => abrirPila(ordenarPila(e.layer.getAllChildMarkers().map((m) => paradaDeMarca.get(m)).filter(Boolean)), e.layer.getLatLng(), e.layer._icon)));
  // Un toque lejano dentro de la caja llega a lo que haya debajo (clúster, estación de bici, mapa): se repite el click
  // sin las marcas de parada por encima. Si debajo está el mapa, sus manejadores cierran el menú, recogen la hoja y la ficha.
  function tocarMapaDeVerdad(o) {
    const iconos = [...document.querySelectorAll('.icono-parada.leaflet-marker-icon')];
    iconos.forEach((i) => { i.style.pointerEvents = 'none'; });
    const debajo = document.elementFromPoint(o.clientX, o.clientY);
    iconos.forEach((i) => { i.style.pointerEvents = ''; });
    debajo?.dispatchEvent(new MouseEvent('click', { bubbles: true, cancelable: true, view: window, clientX: o.clientX, clientY: o.clientY }));
  }

  // Cada parada, en el grupo único o (estaciones de lejos) en la capa de su operador; se rehace al cambiar las líneas de Dbus elegidas
  function pintarParadas() {
    if (!estado.todas.length) return;
    const dbus = paradasDbusElegidas();
    estado.estaciones ||= agruparEstaciones(estado.todas);
    marcas.length = 0;
    enGrupo.clear();
    paradaDeMarca.clear();
    Object.values(estado.capasEstacion).forEach((c) => c.clearLayers());
    estado.grupoParadas.clearLayers();
    for (const p of estado.estaciones) {
      if (p.grupo === 'dbus' && dbus && !dbus.has(p.id)) continue;
      const m = L.marker([p.lat, p.lon], { icon: iconoParada(p.grupo, p.tipo), keyboard: false, title: p.nombre,
        zIndexOffset: p.tipo === 'tren' ? 600 : 0 });
      m.on('click', (e) => tocarMarca(e, p));
      marcas.push({ m, p });
      paradaDeMarca.set(m, p);
    }
    actualizarParadasPorZoom();
  }

  function abrirParadaDe(p) {
    const latlng = L.latLng(p.lat, p.lon);
    if (p.grupo === 'dbus') return abrirParada(p.id.slice(5), latlng, p);   // Dbus: su tarjeta, con la distancia del bus
    return abrirParadaPlataforma(p, latlng);
  }

  // Una estación puede ser varios andenes: se piden todos y sus salidas se juntan (los dos sentidos en una tarjeta)
  async function salidasDe(p) {
    const ids = p.ids || [p.id];
    // #140: si fallan todos los andenes, el error dice de qué clase es (sin conexión, servidor o saturado) para la nota de Cerca
    const res = await Promise.all(ids.map((id) => pedirJson(`/api/plan/parada?id=${encodeURIComponent(id)}`).catch((e) => e)));
    const ok = res.map((d, i) => !(d instanceof Error) && d && { ...d, lineas: d.lineas.map((l) => ({ ...l, parada: ids[i] })) }).filter(Boolean);   // cada línea, con el andén del que sale (para seguir su viaje)
    if (!ok.length) throw res.find((e) => e instanceof Error) || new Error('sin datos');
    return { ...ok[0], lineas: ok.flatMap((d) => d.lineas).sort((a, b) => (a.pasos[0]?.minutos ?? 999) - (b.pasos[0]?.minutos ?? 999)) };
  }

  function abrirParadaPlataforma(p, latlng) {
    return abrirTarjeta(latlng, async () => htmlParadaPlataforma(await salidasDe(p), p), p);
  }

  // Misma tarjeta sencilla que Dbus, para cualquier operador: línea, destino y lo que falta
  function htmlParadaPlataforma(d, p) {
    const titulo = p.tipo === 'tren' ? t('Estación {n}', { n: d.nombre }) : d.nombre;
    // Con el nombre con que la gente conoce la línea: «Lasarte-Oria · Euskotren · Topo» (#199)
    const sub = [d.municipio, d.operador, ...new Set(d.lineas.map(apodoLinea).filter(Boolean))].filter(Boolean).map(esc).join(' · ');
    const cab = `<h3><span>${esc(titulo)}<small class="nombre">${sub}</small></span></h3>`
      // Renfe da sus avisos de línea con la estación solo en el texto («LOIOLA. Ascensores…»): en cada estación, solo los suyos
      + htmlAvisosTarjeta(avisosParada(p.ids || [p.id], d.lineas.filter((l) => l.grupo !== 'renfe').map((l) => [l.grupo, l.linea]))) + htmlFestivoEstimado(d, d.lineas);
    if (!d.lineas.length) return `<div class="parada-card">${cab}<div class="sin-pasos">${t('No hay salidas en las próximas 2 horas.')}</div></div>`;
    // #391: cada línea, una fila que enseña su próximo bus en el mapa (seguir.js)
    const filas = d.lineas.map((l) => { const x = l.pasos[0]; return htmlFilaFicha({ ...x, parada: l.parada || p.id, grupo: l.grupo, linea: l.linea, operador: l.operador_id,
      destino: l.destino, color: l.color || GRUPOS[l.grupo]?.color || '#555', hora: x.hora, en: Date.now() + x.minutos * 60000, dato: x.edad_s != null ? Date.now() - x.edad_s * 1000 : null, aprox: !x.pasando && esAprox(l.grupo, x.tiempo_real, x.minutos), falta: x.pasando ? t('Pasando') : x.minutos < 1 ? t('ahora') : t('{n} min', { n: x.minutos }), prog: !x.tiempo_real, etiqueta: etiquetaSalida(x) }); }).join('');
    return `<div class="parada-card">${cab}<ul class="llegadas">${filas}</ul>${ESTADO_FICHA}</div>`;
  }

  /* ------------------------------------------------------------------ llegadas (parada) */
  // Lo único que interesa en la parada: cuánto falta para cada línea. Sin número de bus, ritmo ni horario.
  function htmlParada(p, conDistancia) {
    const cab = `<h3 data-parada="${esc(p.id)}"><span>${t('Parada')} ${esc(p.id)}<small class="nombre">${esc(p.nombre)}</small></span>${conDistancia
      ? `<small>${metros(p.distancia_m)} · ${t('{n} min a pie', { n: p.a_pie_min })}</small>` : ''}</h3>`
      + htmlAvisosTarjeta(avisosParada([], p.grupos.map((g) => ['dbus', g.linea])));
    if (!p.grupos.length) return `<div class="parada-card">${cab}<div class="sin-pasos">${t('No hay buses de estas líneas en las próximas 2 horas.')}</div></div>`;
    // Sin previsión (solo horario): mismo dato, en gris. El recorrido del bus sale de /api/plan/tramo con su `viaje_id` (#391)
    const filas = p.grupos.filter((g) => g.pasos.length).map((g) => { const x = { ...g.pasos[0], grabada: true }, n = Math.round(x.minutos); return htmlFilaFicha({ parada: 'dbus:' + p.id,
      grupo: 'dbus', linea: g.linea, destino: g.destino, color: color(g.linea), viaje: x.viaje_id, hora: x.prevista || x.programada, en: Date.now() + x.minutos * 60000, minutos: n, pasando: x.pasando,
      posicion: !!(x.bus || x.viene_de), falta: x.pasando ? t('Pasando') : n < 1 ? t('ahora') : t('{n} min', { n }), prog: x.origen === 'horario', etiqueta: etiquetaSalida(x) }); }).join('');
    return `<div class="parada-card">${cab}<ul class="llegadas">${filas}</ul>${ESTADO_FICHA}</div>`;
  }

  // ?parada=135 abre el mapa en esa parada con lo que falta para cada línea (enlace o QR en la marquesina)
  function abrirParadaDelEnlace() {
    const id = params.get('parada');                 // «135» (Dbus) o «renfe-cercanias:11511» (cualquier operador)
    if (!id || estado.enlaceAbierto) return;
    const p = estado.todas.find((x) => x.id === id || x.id === 'dbus:' + id);
    if (!p) return;
    estado.enlaceAbierto = true;
    mapa.setView([p.lat, p.lon], 17, { animate: false });      // sin animar: al acabar, el zoom animado recentraba y deshacía dejarVisible y el autoPan
    abrirParadaDe(p);
  }

  function activarEnlacesBus(raiz) {
    raiz.querySelectorAll('[data-bus]').forEach((a) => a.addEventListener('click', (e) => { e.preventDefault(); enfocarBus(a.dataset.bus); }));
    raiz.querySelectorAll('h3[data-parada]').forEach((h) => h.addEventListener('click', () => {
      const p = estado.cerca?.paradas.find((x) => x.id === h.dataset.parada);
      if (p) mapa.setView([p.lat, p.lon], Math.max(mapa.getZoom(), 17));
    }));
  }

  // Tarjeta de una parada: en el móvil, hoja desde abajo (no tapa los controles); en pantallas anchas, ventana
  const esMovil = () => window.matchMedia('(max-width: 899px)').matches;
  let abiertaEn = null, focoAlCerrar = null, ventana = null;      // focoAlCerrar: la marca de pila a la que vuelve el foco con Escape
  // #199: la parada o estación cuya ficha está abierta y ha cargado bien (`estado.paradaAbierta = { ids }`). Mientras está, el mapa
  // no pinta las burbujas de tus paradas (la hoja da los minutos) y de tus líneas solo deja lo que llega a ella. La lista de una
  // pila, un tren o una estación de bici no cuentan. `turno` descarta la carga de una ficha que ya se cerró o se sustituyó;
  // `ventanaAbierta`: en pantallas anchas, la ventana de esa parada (al cerrarla, el mapa vuelve a como estaba)
  let turno = 0, ventanaAbierta = null;
  const viva = crearFichaViva();      // #535: la ficha abierta (y la de un tren, `vivo`) se pone al día sola (fichaviva.js)
  estado.paradaAbierta ??= null;
  function ponerAbierta(p) {
    const nueva = p ? { ids: [...(p.ids || [p.id])] } : null;
    if ((nueva?.ids.join() ?? null) === (estado.paradaAbierta?.ids.join() ?? null)) return;
    estado.paradaAbierta = nueva;
    alCambiarAbierta?.();
    document.dispatchEvent?.(new CustomEvent('garaiz:ficha', { detail: nueva }));      // seguir.js suelta la fila elegida (#391)
  }
  // `alMostrar(raiz)`: lo que hace falta una vez pintada la tarjeta (la lista de una pila); `zoomMin`: hasta dónde acerca el mapa en el móvil
  async function abrirTarjeta(latlng, cargar, parada, { alMostrar, zoomMin = 16, foco = null, vivo } = {}) {
    focoAlCerrar = foco;
    alAbrir?.();       // abrir una parada cierra «seguir este bus»: su píldora taparía la ficha entera (z-index igual, más abajo en el DOM)
    abiertaEn = reloj();
    const mio = ++turno;
    if (!parada) ponerAbierta(null);      // una pila, un tren o una bici: vuelve lo de tus líneas. Otra parada: lo decide al cargar
    if (!esMovil()) {
      // El mapa sigue bajo la cabecera translúcida (v0.42): la ventana se aparta de ella al abrirse
      // Una parada o una pila crecen al llegar las salidas: altura máxima del 60 % del mapa con desplazamiento dentro (#405: una parada
      // suelta de 12 líneas medía 665 px y su nombre quedaba fuera de la pantalla)
      const pop = L.popup({ className: 'popup-parada', maxWidth: 320, autoPanPaddingTopLeft: [20, 84], autoPanPaddingBottomRight: [20, 24],
        maxHeight: topeVentana() })
        .setLatLng(latlng).setContent(t('Cargando…'));
      ventana = pop;                    // antes de abrirla: al cerrarse la anterior, esta carga sigue siendo la vigente
      ventanaAbierta = null;            // la anterior se cierra sin devolver las burbujas: esta parada decide al cargar
      pop.openOn(mapa);
      try {
        // Un nodo, no un texto: ventana.update() (al crecer con las salidas) vuelve a poner el contenido y con un texto borraría lo cargado
        const nodo = document.createElement('div');
        nodo.className = 'popup-parada';
        nodo.innerHTML = await cargar();
        pop.setContent(nodo);
        if (parada && mio === turno) { ventanaAbierta = pop; ponerAbierta(parada); }
        if ((parada || vivo) && mio === turno) viva.abrir(nodo, cargar, () => mio === turno && mapa.hasLayer(pop), vivo);
        activarEnlacesBus(pop.getElement());
        tus.ponerEstrella(pop.getElement(), parada);
        alMostrar?.(pop.getElement());
      } catch {
        pop.setContent(t('No se pudo cargar la parada.'));
        if (mio === turno) ponerAbierta(null);
      }
      return;
    }
    const hoja = $('#hoja-parada'), cuerpo = $('#hoja-parada-cuerpo');
    cuerpo.innerHTML = `<p class="sin-pasos">${t('Cargando…')}</p>`;
    hoja.hidden = false;
    // La parada queda visible por encima de la hoja
    mapa.setView(latlng, Math.max(mapa.getZoom(), zoomMin), { animate: false });
    mapa.panBy([0, Math.round(hoja.offsetHeight / 2)], { animate: false });
    try {
      const html = await cargar();
      if (mio !== turno) return;           // se cerró o se abrió otra mientras cargaba
      cuerpo.innerHTML = html;
      if (parada) ponerAbierta(parada);
      if (parada || vivo) viva.abrir(cuerpo, cargar, () => mio === turno && !hoja.hidden, vivo);
      activarEnlacesBus(cuerpo);
      tus.ponerEstrella(cuerpo, parada);
      alMostrar?.(cuerpo);
      dejarVisible(latlng);                // la ficha crece al cargar: su parada (y su halo) por encima de ella
    } catch {
      if (mio !== turno) return;
      cuerpo.innerHTML = `<p class="sin-pasos">${t('No se pudo cargar la parada.')}</p>`;
      ponerAbierta(null);
    }
  }
  // Al llegar las salidas: en el móvil, el mapa deja la marca sobre la hoja; en pantallas anchas la ventana, que ha crecido, se reencaja
  function dejarVisible(latlng) {
    const hoja = $('#hoja-parada');
    if (!esMovil() || hoja.hidden) { if (ventana && mapa.hasLayer(ventana)) ventana.update(); return; }
    const limite = hoja.getBoundingClientRect().top - mapa.getContainer().getBoundingClientRect().top - MARGEN_MARCA_PX, y = mapa.latLngToContainerPoint(latlng).y;
    if (y > limite) mapa.panBy([0, Math.round(y - limite)], { animate: false });
  }
  // En el móvil, la hoja; en pantallas anchas, la ventana se cierra con su ✕ o tocando el mapa (popupclose, abajo)
  function cerrarTarjeta() {
    $('#hoja-parada').hidden = true;
    if (!esMovil()) return;
    turno++;
    ponerAbierta(null);
  }
  // Q42: el mapa cambia de ancho con un panel (Líneas, a 900 px) y la ventana abierta se salía por la derecha: se vuelve a encajar (autoPan)
  function topeVentana() { return Math.round(mapa.getSize().y * 0.6); }      // #405: el de la ventana, también al cambiar el mapa de alto
  mapa.on('resize', () => { if (ventana && mapa.hasLayer(ventana)) { ventana.options.maxHeight = topeVentana(); ventana.update(); } });
  mapa.on('popupclose', (e) => {
    if (e.popup === ventana) turno++;
    if (e.popup === ventanaAbierta) { ventanaAbierta = null; ponerAbierta(null); }
  });
  $('#hoja-parada-cerrar').onclick = cerrarTarjeta;
  mapa.on('click', () => { if (tocarMapaCierra(reloj(), abiertaEn)) cerrarTarjeta(); });
  // Escape cierra solo lo de más arriba: la hoja y, si no hay, la ventana (en pantallas anchas la ficha y la lista de una pila son una
  // ventana; Leaflet no la cierra con Escape en Chrome). Si era una pila, el foco vuelve a su marca.
  document.addEventListener('keydown', (e) => {
    if (e.key !== 'Escape') return;
    if (!$('#hoja-parada').hidden) cerrarTarjeta(); else mapa.closePopup?.();
    if (focoAlCerrar?.isConnected) focoAlCerrar.focus?.({ preventScroll: true });
    focoAlCerrar = null;
  });

  function abrirParada(stopId, latlng, parada) {
    return abrirTarjeta(latlng, async () => htmlParada(await pedirJson(`/api/parada?id=${encodeURIComponent(stopId)}&lineas=${lineasActivas().join(',')}`), false), parada);
  }

  return { nuevoCluster: cluster, dejarVisible, candidatosToque, actualizarParadasPorZoom, pintarParadas, abrirParadaDe, abrirTarjeta, cerrarTarjeta, salidasDe, abrirParadaDelEnlace, abrirParada };
}
