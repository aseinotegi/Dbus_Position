/* Pestaña Cerca: pide la ubicación, elige las paradas más cercanas de los operadores activos (siempre por distancia),
   las lista con lo que falta en cada una y pone sus marcas numeradas en el mapa (el mismo número en la lista y en el
   mapa). La selección y el reparto son funciones puras. Lista, marcas y salidas se pintan por separado para que la
   hoja pueda recogerse al tocar fuera (#119) sin tocar esta lógica. */
import { esc, color, metros, distHaversine } from './util.js';
import { GRUPOS, GLIFO, agruparEstaciones } from './paradas.js';

// Paradas cercanas de TODOS los operadores que tienes activos (antes solo Dbus: en Irun proponía paradas a 9,8 km)
export const CERCA_RADIO_M = 1000, CERCA_MAX = 8, CERCA_MIN = 3;
// Selección pura: `todas` ya va por distancia (distancia_m). Siempre sale en orden de distancia; la más cercana de cada
// operador dentro del radio entra aunque haya más de `max` paradas más cerca (la estación a 340 m no queda fuera).
export function seleccionarCercanas(todas, radio, max, min) {
  const enRadio = todas.filter((p) => p.distancia_m <= radio);
  const primeras = Object.values(enRadio.reduce((a, p) => { a[p.grupo] ||= p; return a; }, {})).slice(0, max);
  const resto = enRadio.filter((p) => !primeras.includes(p)).slice(0, max - primeras.length);
  const elegidas = new Set([...primeras, ...resto]);
  const dentro = enRadio.filter((p) => elegidas.has(p));   // ya por distancia; en empate, el orden de entrada
  return dentro.length >= min ? { lista: dentro, dentro: true } : { lista: todas.slice(0, min), dentro: false };
}
// Las paradas de los operadores activos con su distancia a `yo` ({lat, lon}), de la más cercana a la más lejana
export function conDistancia(paradas, yo, activo, distancia = distHaversine) {
  return paradas.filter((p) => activo(p.grupo))
    .map((p) => ({ ...p, distancia_m: Math.round(distancia([yo.lat, yo.lon], [p.lat, p.lon])) }))
    .sort((x, y) => x.distancia_m - y.distancia_m);
}
export const minutosAPie = (m) => Math.max(1, Math.round(m / 80));

export const htmlTarjetaCerca = (p, i) => `<div class="parada-card cerca-tarjeta" data-i="${i}" data-id="${esc(p.id)}">
      <h3><button class="cerca-cab" data-i="${i}"><span class="cerca-num" aria-hidden="true">${i + 1}</span><span class="muestra icono-parada g-${esc(p.grupo)} t-${esc(p.tipo || 'bus')}"><span class="ip">${GLIFO[p.tipo] || GLIFO.bus}</span></span>
        <span>${esc(p.tipo === 'tren' ? t('Estación {n}', { n: p.nombre }) : p.nombre)}<small class="nombre">${esc(t(GRUPOS[p.grupo]?.nombre || ''))} · ${metros(p.distancia_m)} · ${t('{n} min a pie', { n: minutosAPie(p.distancia_m) })}</small></span></button></h3>
      <ul class="llegadas" id="cerca-salidas-${i}"><li class="sin-pasos">${t('Cargando…')}</li></ul></div>`;

// Las 4 primeras salidas de una parada (lo que falta para cada línea, como en su tarjeta). Cada fila es un botón (mínimo
// 48 px, con «›»): al tocarla, seguir.js enseña ese viaje en el mapa. Lleva los datos del viaje (`data-*`), igual en Cerca y en Tus paradas.
export const textoFila = (l, x) => `${l.linea} → ${l.destino}, ${x.pasando ? t('Pasando') : x.minutos < 1 ? t('ahora') : t('{n} min', { n: x.minutos })}`;
// `origen`: la vista a la que vuelve «seguir este bus» al cerrarse (vacío en Cerca, que ya vuelve con su hoja)
export const htmlSalidasCerca = (d, etiquetaSalida, parada = '', max = 4, vacio = t('Nada en las próximas 2 horas'), origen = '') => d.lineas.slice(0, max).map((l) => {
  const x = l.pasos[0];
  const c = l.color || (l.grupo === 'dbus' ? color(l.linea) : GRUPOS[l.grupo]?.color) || '#555';
  const etiqueta = t(x.viaje ? 'Ver en el mapa: {fila}' : 'Abrir la parada: {fila}', { fila: textoFila(l, x) });
  return `<li class="salida" data-parada="${esc(l.parada || parada)}" data-grupo="${esc(l.grupo)}" data-linea="${esc(l.linea)}" data-operador="${esc(l.operador_id || '')}" data-destino="${esc(l.destino)}" data-viaje="${esc(x.viaje || '')}" data-origen="${esc(origen)}"
          data-hora="${esc(x.hora || '')}" data-minutos="${esc(x.minutos)}" data-pasando="${x.pasando ? 1 : 0}" data-posicion="${x.posicion ? 1 : 0}" data-color="${esc(c)}" style="--c:${esc(c)}">
          <button type="button" class="salida-fila" aria-label="${esc(etiqueta)}"><span class="num">${esc(l.linea)}</span>
          <span class="dest">${esc(l.destino)}</span><span class="min${x.tiempo_real ? '' : ' prog'}">${x.pasando ? t('Pasando') : x.minutos < 1 ? t('ahora') : t('{n} min', { n: x.minutos })}${etiquetaSalida(x)}</span><span class="chev" aria-hidden="true">›</span></button></li>`;
}).join('') || `<li class="sin-pasos">${vacio}</li>`;

// Cambia las filas de una parada por las nuevas sin dejar al teclado sin foco: vuelve a la misma fila (refrescar cada 20 s, o volver
// de seguir un bus, no debe mandar el foco al principio de la página)
export function ponerSalidas(ul, nuevo) {
  const a = document.activeElement, li = a && ul.contains?.(a) ? a.closest?.('li.salida') : null;
  const d = li?.dataset;
  ul.innerHTML = nuevo;
  if (d) [...ul.querySelectorAll('li.salida')].find((x) => x.dataset.parada === d.parada && x.dataset.linea === d.linea && x.dataset.destino === d.destino)?.querySelector('.salida-fila')?.focus?.();
}

export function crearCerca({ estado, tus, L, mapa, paradas, verGrupo, avisoBreve, cargarFavoritas, pintarLista, visible, etiquetaSalida, refrescoMs, alSalidas, abrirVista, hayFavoritos }) {
  const $ = (s) => document.querySelector(s);
  const avisoCerca = (texto) => { $('#cerca-nota').textContent = texto; };
  // Sin ubicación, Cerca no tiene lista: si hay favoritos (se ven sin ubicación), un botón lleva a ellos
  function pintarVerFavoritos() { $('#cerca-ver-fav').hidden = !!estado.yo || !hayFavoritos(); }
  $('#cerca-ver-fav').addEventListener('click', () => abrirVista('favoritos'));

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

  function marcarYo(lat, lon, simulada) {
    estado.yo = { lat, lon, simulada };
    pintarVerFavoritos();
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
    estado.cercaTimer = setInterval(() => cargarCercanas(false), refrescoMs);
  }

  // Con paradas dentro del radio, la cabecera es una etiqueta («Cerca de ti · a menos de 1 km»); si no, la frase de siempre
  const textoRadio = (m) => (m < 1000 ? `${m} m` : `${+(m / 1000).toFixed(1)} km`.replace('.', ','));
  function notaCerca(lista, dentro) {
    const nota = $('#cerca-nota');
    nota.classList.toggle('etiqueta', !!lista.length && dentro);
    avisoCerca(!lista.length ? t('No hay paradas de los operadores activos.')
      : dentro ? `${t(estado.yo.simulada ? 'Desde el punto elegido' : 'Cerca de ti')} · ${t('a menos de {r}', { r: textoRadio(CERCA_RADIO_M) })}`
        : t('No hay muchas paradas a menos de 1 km: estas son las más cercanas.'));
  }

  function pintarListaCerca(lista) {
    $('#cerca-lista').innerHTML = lista.map(htmlTarjetaCerca).join('');
    $('#cerca-lista').querySelectorAll('.cerca-cab').forEach((bt) => bt.addEventListener('click', () => paradas.abrirParadaDe(lista[bt.dataset.i])));
    $('#cerca-lista').querySelectorAll('.cerca-tarjeta').forEach((el) => tus.ponerEstrella(el, lista[el.dataset.i]));      // una guardada sale en su sitio, con la ★ llena
  }
  // Numeradas como en la lista, para saber cuál es cuál en el mapa
  function pintarMarcasCerca(lista, yo) {
    estado.capaCerca.clearLayers();
    const lim = L.latLngBounds([[yo.lat, yo.lng]]);
    lista.forEach((p, i) => {
      L.marker([p.lat, p.lon], { pane: 'lineaSel', zIndexOffset: 1500, keyboard: false, title: `${i + 1}. ${p.nombre}`,
        icon: L.divIcon({ className: 'cerca-marca', iconSize: [24, 24], iconAnchor: [12, 12], html: `<span>${i + 1}</span>` }) })
        .on('click', () => paradas.abrirParadaDe(p)).addTo(estado.capaCerca);
      lim.extend([p.lat, p.lon]);
    });
    return lim;
  }
  // Las salidas de cada una, en paralelo
  function pintarSalidasCerca(lista) {
    lista.forEach(async (p, i) => {
      const ul = $(`#cerca-salidas-${i}`);
      try {
        const d = await paradas.salidasDe(p);
        if (estado.cerca?.paradas !== lista || !ul) return;
        ponerSalidas(ul, htmlSalidasCerca(d, etiquetaSalida, p.id));
        alSalidas?.(p.id, d);
        // Sin servicio: se queda en su sitio (el orden es siempre por distancia y el número coincide con el del mapa), atenuada
        if (!d.lineas.length) ul.closest('.cerca-tarjeta').classList.add('sin-servicio');
      } catch { if (ul) ul.innerHTML = `<li class="sin-pasos">${t('Sin datos ahora')}</li>`; }
    });
  }

  // Con Cerca abierta, lo que falta en cada parada se refresca solo (antes lo hacía «Tus paradas», que ya no está aquí): también
  // lo que sigues desde una fila. Si la ubicación se fijó con el botón ⌖, ya hay otro temporizador que repinta todo
  setInterval(() => { if (document.body.dataset.vista === 'cerca' && estado.cerca?.paradas && !estado.cercaTimer) pintarSalidasCerca(estado.cerca.paradas); }, refrescoMs);

  async function cargarCercanas(encuadrar) {
    if (!estado.yo) return;
    if (encuadrar !== false) cargarFavoritas();
    if (!estado.todas.length) { avisoCerca(t('Cargando las paradas…')); return; }
    estado.estaciones ||= agruparEstaciones(estado.todas);
    const yo = L.latLng(estado.yo.lat, estado.yo.lon);
    const todas = conDistancia(estado.estaciones, estado.yo, verGrupo);
    const { lista, dentro } = seleccionarCercanas(todas, CERCA_RADIO_M, CERCA_MAX, CERCA_MIN);
    estado.cerca = { paradas: lista };
    notaCerca(lista, dentro);
    pintarListaCerca(lista);
    const lim = pintarMarcasCerca(lista, yo);
    if (encuadrar && lista.length) mapa.fitBounds(lim.pad(0.3), { paddingBottomRight: [70, 120], maxZoom: 17 });
    pintarLista(estado.datos ? estado.datos.vehiculos.filter((v) => visible(v.linea)) : []);
    pintarSalidasCerca(lista);
  }

  return { pedirUbicacion, avisoCerca, marcarYo, fijarUbicacion, cargarCercanas, pintarVerFavoritos };
}
