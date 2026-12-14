/* Pestaña Cerca: pide la ubicación, elige las paradas más cercanas de los operadores activos (siempre por distancia),
   las lista con lo que falta en cada una y pone sus marcas numeradas en el mapa (el mismo número en la lista y en el
   mapa). La selección y el reparto son funciones puras. Lista, marcas y salidas se pintan por separado para que la
   hoja pueda recogerse al tocar fuera (#119) sin tocar esta lógica. */
import { esc, color, metros, distHaversine, leerLS, varsPlaca } from './util.js';
import { GRUPOS, GLIFO, agruparEstaciones } from './paradas.js';
import { centrarEnVisible, pulsar } from './centrar.js';
import { htmlEsqueleto, resumirRonda, crearNotaFallo, falloDe, pasosVigentes } from './carga.js';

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

/* A9-1 (#176): Cerca desde un lugar elegido. El lugar NUNCA es la ubicación de la persona: va en `estado.puntoCerca`
   ({lat, lon, nombre, origen}) y no en `estado.yo`, para que ninguna pieza lo trate como «tú» (distancias, «a pie», ★…). */
export const GIPUZKOA_LIMITES = [[42.9, -2.65], [43.45, -1.7]];      // = FONDO_ZONA de fondo.sh: lo que cubre el fondo
export const CLAVE_PUNTO = 'plataforma.cerca.punto';
export const NOMBRE_MAX = 80, ORIGENES_LUGAR = ['centro', 'busqueda'];
export const enGipuzkoa = (lat, lon) => typeof lat === 'number' && typeof lon === 'number' && Number.isFinite(lat) && Number.isFinite(lon)
  && lat >= GIPUZKOA_LIMITES[0][0] && lat <= GIPUZKOA_LIMITES[1][0] && lon >= GIPUZKOA_LIMITES[0][1] && lon <= GIPUZKOA_LIMITES[1][1];
// Lo guardado en el móvil no se fía: solo vale con lat/lon finitos dentro de Gipuzkoa, nombre de 1 a 80 caracteres y un origen conocido
export function lugarValido(o) {
  if (!o || typeof o !== 'object' || !enGipuzkoa(o.lat, o.lon)) return null;
  if (typeof o.nombre !== 'string' || !o.nombre.trim() || o.nombre.length > NOMBRE_MAX || !ORIGENES_LUGAR.includes(o.origen)) return null;
  return { lat: o.lat, lon: o.lon, nombre: o.nombre, origen: o.origen };
}
// «Ubicación útil»: la real dentro de Gipuzkoa, o la de ?yo= (que hace de ubicación para enseñar la maqueta)
export const ubicacionUtil = (yo) => !!yo && (!!yo.simulada || enGipuzkoa(yo.lat, yo.lon));
// De dónde sale Cerca: el lugar elegido, si no una ubicación útil, si no el panel para elegir un lugar
export function origenCerca({ punto, yo }) {
  if (punto) return { tipo: 'lugar', lat: punto.lat, lon: punto.lon, nombre: punto.nombre, origen: punto.origen };
  if (ubicacionUtil(yo)) return { tipo: 'ubicacion', lat: yo.lat, lon: yo.lon, simulada: !!yo.simulada };
  return { tipo: 'panel' };
}
// Qué dice el panel según el estado de la ubicación (`pendiente | ok | denegada | fallo | no-disponible`); el reintento solo tras un error temporal
export function textoPanel({ ubicacion, yo }) {
  if (yo && !ubicacionUtil(yo)) return { clave: 'Estás fuera de Gipuzkoa: elige un lugar para ver sus paradas.', reintento: false };
  const textos = {
    denegada: 'No tenemos permiso para usar tu ubicación. Puedes darlo en los ajustes; mientras tanto, elige un lugar.',
    fallo: 'No hemos podido obtener tu ubicación. Vuelve a intentarlo o elige un lugar.',
    'no-disponible': 'Aquí no se puede obtener la ubicación: elige un lugar.',
  }[ubicacion];
  return { clave: textos || 'Buscando tu ubicación…', reintento: ubicacion === 'fallo' };
}
// La primera posición centra el mapa en ti, salvo que ya esté encuadrado un tramo o haya un lugar elegido: moverlo dejaría la marca del lugar bajo la hoja
export const centrarAlPrimerFix = ({ dentro, tramoEncuadrado, punto }) => !!dentro && !tramoEncuadrado && !punto;
// Título y subtítulo de la hoja: «n paradas cerca del lugar elegido» nunca dice «de ti»
// Con ubicación real fuera de Gipuzkoa sí hay ubicación: el título no dice «Sin tu ubicación»
export function tituloCerca(tipo, n, ubicacion, yo = null) {
  if (tipo === 'panel') {
    if (yo && !ubicacionUtil(yo)) return { resumen: t('Fuera de Gipuzkoa: elige un lugar'), sub: '' };
    return { resumen: t(ubicacion === 'pendiente' ? 'Paradas cerca de ti' : 'Sin tu ubicación: elige un lugar'), sub: '' };
  }
  const [uno, varios] = tipo === 'lugar' ? ['1 parada cerca del lugar elegido', '{n} paradas cerca del lugar elegido'] : ['1 parada cerca de ti', '{n} paradas cerca de ti'];
  return { resumen: t(n === 1 ? uno : varios, { n }), sub: t('Toca para ver lo que falta en cada una') };
}
// Lo que se enseña del lugar: el centro del mapa sale en el idioma de ahora, aunque se guardara en otro
export const nombreLugar = (l) => (l.origen === 'centro' ? t('Centro del mapa') : l.nombre);
// Desde un lugar no hay «min a pie» (no vas a salir de ahí) y a menos de 30 m solo se dice el operador
export const textoDistanciaCerca = (p, deLugar) => (deLugar
  ? (p.distancia_m < 30 ? '' : ` · ${metros(p.distancia_m)}`)
  : ` · ${metros(p.distancia_m)} · ${t('{n} min a pie', { n: minutosAPie(p.distancia_m) })}`);

export const htmlTarjetaCerca = (p, i, deLugar = false) => `<div class="parada-card cerca-tarjeta" data-i="${i}" data-id="${esc(p.id)}">
      <h3><button class="cerca-cab" data-i="${i}"><span class="cerca-num" aria-hidden="true">${i + 1}</span><span class="muestra icono-parada g-${esc(p.grupo)} t-${esc(p.tipo || 'bus')}"><span class="ip">${GLIFO[p.tipo] || GLIFO.bus}</span></span>
        <span>${esc(p.tipo === 'tren' ? t('Estación {n}', { n: p.nombre }) : p.nombre)}<small class="nombre">${esc(t(GRUPOS[p.grupo]?.nombre || ''))}${textoDistanciaCerca(p, deLugar)}</small></span></button></h3>
      <ul class="llegadas" id="cerca-salidas-${i}">${htmlEsqueleto(2)}</ul></div>`;

// Las 4 primeras salidas de una parada (lo que falta para cada línea, como en su tarjeta). Cada fila es un botón (mínimo
// 48 px, con «›»): al tocarla, seguir.js enseña ese viaje en el mapa. Lleva los datos del viaje (`data-*`), igual en Cerca y en Tus paradas.
// Cuándo pasa: los minutos que faltan o, en una fila vieja (`reloj`, de pasosVigentes), la hora de reloj
const cuandoFila = (x) => x.reloj || (x.pasando ? t('Pasando') : x.minutos < 1 ? t('ahora') : t('{n} min', { n: x.minutos }));
export const textoFila = (l, x) => `${l.linea} → ${l.destino}, ${cuandoFila(x)}`;
// `origen`: la vista a la que vuelve «seguir este bus» al cerrarse (vacío en Cerca, que ya vuelve con su hoja)
export const htmlSalidasCerca = (d, etiquetaSalida, parada = '', max = 4, vacio = t('Nada en las próximas 2 horas'), origen = '') => d.lineas.slice(0, max).map((l) => {
  const x = l.pasos[0];
  const c = l.color || (l.grupo === 'dbus' ? color(l.linea) : GRUPOS[l.grupo]?.color) || '#555';
  const etiqueta = t(x.viaje ? 'Ver en el mapa: {fila}' : 'Abrir la parada: {fila}', { fila: textoFila(l, x) });
  return `<li class="salida" data-parada="${esc(l.parada || parada)}" data-grupo="${esc(l.grupo)}" data-linea="${esc(l.linea)}" data-operador="${esc(l.operador_id || '')}" data-destino="${esc(l.destino)}" data-viaje="${esc(x.viaje || '')}" data-origen="${esc(origen)}"
          data-hora="${esc(x.hora || '')}" data-minutos="${esc(x.minutos)}" data-pasando="${x.pasando ? 1 : 0}" data-posicion="${x.posicion ? 1 : 0}" data-color="${esc(c)}" style="${esc(varsPlaca(c))}">
          <button type="button" class="salida-fila" aria-label="${esc(etiqueta)}"><span class="num">${esc(l.linea)}</span>
          <span class="dest">${esc(l.destino)}</span><span class="min${x.tiempo_real ? '' : ' prog'}">${cuandoFila(x)}${etiquetaSalida(x)}</span><span class="chev" aria-hidden="true">›</span></button></li>`;
}).join('') || `<li class="sin-pasos">${vacio}</li>`;

// Cambia las filas de una parada por las nuevas sin dejar al teclado sin foco: vuelve a la misma fila (refrescar cada 20 s, o volver
// de seguir un bus, no debe mandar el foco al principio de la página)
export function ponerSalidas(ul, nuevo) {
  const a = document.activeElement, li = a && ul.contains?.(a) ? a.closest?.('li.salida') : null;
  const d = li?.dataset;
  ul.innerHTML = nuevo;
  if (d) [...ul.querySelectorAll('li.salida')].find((x) => x.dataset.parada === d.parada && x.dataset.linea === d.linea && x.dataset.destino === d.destino)?.querySelector('.salida-fila')?.focus?.();
}

export function crearCerca({ estado, tus, L, mapa, paradas, verGrupo, avisoBreve, cargarFavoritas, pintarLista, visible, etiquetaSalida, refrescoMs, alSalidas, abrirVista, hayFavoritos, recargarParadas }) {
  const $ = (s) => document.querySelector(s);
  const avisoCerca = (texto) => { $('#cerca-nota').textContent = texto; };
  const enCerca = () => document.body.dataset.vista === 'cerca';
  const enfocarNota = () => $('#cerca-nota').focus?.();        // tras algo que hace la persona: el foco va a lo que cambia (nunca en un cambio automático)
  const origen = () => origenCerca({ punto: estado.puntoCerca, yo: estado.yo });
  const repintarHoja = () => pintarLista(estado.datos ? estado.datos.vehiculos.filter((v) => visible(v.linea)) : []);
  if (!navigator.geolocation || !window.isSecureContext) estado.ubicacion = 'no-disponible';
  estado.puntoCerca = lugarValido(leerLS(CLAVE_PUNTO, null, localStorage));      // el lugar elegido sigue ahí al volver
  // #140: lo último que se supo de cada parada (no se vacía al fallar; con más de VIEJO_MS se pinta como viejo) y hasta cuándo pidió esperar el servidor
  const ultimas = new Map(), VIEJO_MS = 45000;
  // C1 (salidas.js): un dato viejo no dice «en directo», «con retraso» ni «adelantado»; sin etiqueta (la nota dice de cuándo es)
  const sinEtiqueta = () => '';
  const htmlViejas = (u, p) => htmlSalidasCerca(pasosVigentes(u.d, u.recibido, Date.now()), sinEtiqueta, p.id, 4, t('Sin datos ahora'));
  let esperarHasta = 0;
  const notaFallo = crearNotaFallo('cerca-fallo', () => reintentar(), '#cerca-nota');
  const reintentar = () => (estado.falloParadas && !estado.todas.length ? recargarParadas?.() : estado.cerca?.paradas && pintarSalidasCerca(estado.cerca.paradas, true));
  globalThis.addEventListener?.('online', () => { if (notaFallo.visible()) reintentar(); });     // vuelve la conexión: una sola petición

  // Sin lugar ni ubicación útil, Cerca no tiene lista: un panel para elegir un lugar (y, si hay favoritos, «Ver tus favoritos»)
  function pintarVerFavoritos() {
    const panel = origen().tipo === 'panel';
    $('#cerca-panel').hidden = !panel;
    $('#cerca-ver-fav').hidden = !panel || !hayFavoritos();
  }
  $('#cerca-ver-fav').addEventListener('click', () => abrirVista('favoritos'));

  function descartarLugar() {
    estado.puntoCerca = null;
    borrarClave();
  }
  function guardarLugar(l) {
    estado.puntoCerca = l;
    try { localStorage.setItem(CLAVE_PUNTO, JSON.stringify(l)); } catch { /* sin almacén: vale mientras no se cierre la app */ }
  }
  // Lo que cuelga de la lista del lugar: «Cambiar de lugar» (sin ubicación real) o «Usar mi ubicación» (con ella)
  function pintarAcciones() {
    const lugar = origen().tipo === 'lugar', real = !!estado.yo && !estado.yo.simulada && ubicacionUtil(estado.yo);
    $('#cerca-acciones').hidden = !lugar;
    $('#cerca-cambiar').hidden = real;
    $('#cerca-usar-yo').hidden = !real;
  }

  function pintarPanel() {
    estado.cerca = null;
    notaFallo.ocultar();
    estado.capaCerca.clearLayers();
    $('#cerca-lista').innerHTML = '';
    $('#cerca-nota').classList.remove('etiqueta');
    const x = textoPanel({ ubicacion: estado.ubicacion, yo: estado.yo });
    avisoCerca(t(x.clave));
    pintarVerFavoritos();
    pintarAcciones();
    $('#cerca-reintentar').hidden = !x.reintento;
    estado.cercaTitulo = tituloCerca('panel', 0, estado.ubicacion, estado.yo);
    repintarHoja();
  }
  // Un cambio de la ubicación mientras se ve el panel (o Cerca sin lista): se repinta sin mover el foco
  const repintarPanel = () => { if (enCerca() && origen().tipo === 'panel') pintarPanel(); };

  // Lo que dice el navegador al fallar: 1 = sin permiso (se va la ubicación que hubiera); 2 y 3 = fallo temporal, solo si no hay posición
  function errorUbicacion(err) {
    const real = !!estado.yo && !estado.yo.simulada;
    if (err.code === 1) {
      estado.ubicacion = 'denegada';
      if (real) {
        estado.yo = null;
        estado.yoMarker?.remove(); estado.yoMarker = null;
        clearInterval(estado.cercaTimer); estado.cercaTimer = null;
        if (!estado.puntoCerca) { estado.cerca = null; estado.capaCerca.clearLayers(); }
        cargarFavoritas();
      }
    } else if (!estado.yo) estado.ubicacion = 'fallo';
    else return;
    conservarFoco(() => { if (enCerca()) { if (origen().tipo === 'lugar') pintarAcciones(); else cargarCercanas(false); } });
  }

  function pedirUbicacion(centrar) {
    const sinUbicacion = (texto) => { estado.ubicacion = 'no-disponible'; repintarPanel(); if (centrar) avisoBreve(texto); };
    if (!navigator.geolocation) return sinUbicacion(t('Este navegador no permite obtener la ubicación.'));
    if (!window.isSecureContext) return sinUbicacion(t('El navegador solo da la ubicación en páginas seguras (https).'));
    if (!estado.yo) { estado.ubicacion = 'pendiente'; repintarPanel(); }
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        if (centrar) $('#aviso-breve').hidden = true;
        fijarUbicacion(pos.coords.latitude, pos.coords.longitude, false);
        if (centrar) irAMi();
      },
      (err) => {
        errorUbicacion(err);
        if (centrar) avisoBreve(err.code === 1 ? t('Ubicación desactivada: actívala en el navegador para centrar el mapa en ti.') : t('No se pudo obtener la ubicación. Vuelve a intentarlo en unos segundos.'));
      },
      { enableHighAccuracy: true, timeout: 10000, maximumAge: 30000 });
  }

  // ⌖: tu punto en el centro de lo que se ve (sin la hoja ni la cabecera), a zoom de calle y con un pulso para encontrarlo
  function irAMi() {
    if (!estado.yo) return;
    centrarEnVisible(mapa, [estado.yo.lat, estado.yo.lon]);
    pulsar(estado.yoMarker?.getElement?.()?.querySelector('.yo'));
  }

  function marcarYo(lat, lon, simulada) {
    estado.yo = { lat, lon, simulada };
    if (!simulada) estado.ubicacion = 'ok';
    if (!estado.yoMarker) {
      // En el pane de las marcas con +1000: encima de las paradas sueltas y las pilas (0 y 600), debajo de los buses y trenes
      // (+5000), que se mueven y no deben quedar tapados
      // (#139: keyboard false, no es un botón que haga algo: sin nombre era un «botón» mudo para el lector)
      estado.yoMarker = L.marker([lat, lon], { zIndexOffset: 1000, keyboard: false,
        icon: L.divIcon({ className: 'yo-marca', html: '<div class="yo"></div>', iconSize: [22, 22] }) }).addTo(mapa);
    }
    estado.yoMarker.setLatLng([lat, lon]).bindTooltip(t(simulada ? 'Ubicación elegida' : 'Estás aquí'));
    // Llega una ubicación útil con un lugar elegido: fuera de Cerca el lugar se descarta; dentro, la lista no cambia y se ofrece «Usar mi ubicación»
    conservarFoco(() => {
      if (estado.puntoCerca && ubicacionUtil(estado.yo)) {
        if (!enCerca()) { descartarLugar(); estado.cerca = null; estado.capaCerca.clearLayers(); }
        else { borrarClave(); pintarAcciones(); }
      }
      if (enCerca() && !estado.cerca) cargarCercanas(true);
      else pintarVerFavoritos();
    });
  }
  // Un cambio automático puede ocultar el botón que tenía el foco (el panel, «Cambiar de lugar»): el foco no se pierde en el body, va a la nota
  function conservarFoco(cambio) {
    const a = document.activeElement, dentro = !!a && a !== document.body && !!$('#panel-cerca').contains?.(a);
    cambio();
    if (dentro && a.closest?.('[hidden]')) enfocarNota();
  }
  // La clave se borra al llegar la ubicación: el lugar queda solo en esta pantalla, hasta que se cambie
  function borrarClave() { try { localStorage.removeItem(CLAVE_PUNTO); } catch { /* ver guardarLugar */ } }

  function fijarUbicacion(lat, lon, simulada) {
    marcarYo(lat, lon, simulada);
    cargarCercanas(true);
    clearInterval(estado.cercaTimer);
    estado.cercaTimer = setInterval(() => cargarCercanas(false), refrescoMs);
  }

  // Con paradas dentro del radio, la cabecera es una etiqueta («Cerca de ti · a menos de 1 km»); si no, la frase de siempre
  const textoRadio = (m) => (m < 1000 ? `${m} m` : `${+(m / 1000).toFixed(1)} km`.replace('.', ','));
  function notaCerca(lista, dentro, o) {
    const nota = $('#cerca-nota');
    nota.classList.toggle('etiqueta', !!lista.length && dentro);
    const quien = o.tipo === 'lugar' ? nombreLugar(o) : t(o.simulada ? 'Desde el punto elegido' : 'Cerca de ti');
    avisoCerca(!lista.length ? t('No hay paradas de los operadores activos.')
      : dentro ? `${quien} · ${t('a menos de {r}', { r: textoRadio(CERCA_RADIO_M) })}`
        : t('No hay muchas paradas a menos de 1 km: estas son las más cercanas.'));
  }

  function pintarListaCerca(lista, deLugar) {
    $('#cerca-lista').innerHTML = lista.map((p, i) => htmlTarjetaCerca(p, i, deLugar)).join('');
    $('#cerca-lista').ariaBusy = String(lista.some((p) => !ultimas.has(p.id)));
    lista.forEach((p, i) => { const u = ultimas.get(p.id), ul = $(`#cerca-salidas-${i}`);      // lo que ya se sabía, en vez del esqueleto
      if (!u || !ul) return;
      const viejo = Date.now() - u.recibido > VIEJO_MS;
      ul.innerHTML = viejo ? htmlViejas(u, p) : htmlSalidasCerca(u.d, etiquetaSalida, p.id);
      ul.closest('.cerca-tarjeta')?.classList.toggle('viejo', viejo); });
    $('#cerca-lista').querySelectorAll('.cerca-cab').forEach((bt) => bt.addEventListener('click', () => paradas.abrirParadaDe(lista[bt.dataset.i])));
    $('#cerca-lista').querySelectorAll('.cerca-tarjeta').forEach((el) => tus.ponerEstrella(el, lista[el.dataset.i]));      // una guardada sale en su sitio, con la ★ llena
  }
  // Numeradas como en la lista, para saber cuál es cuál en el mapa
  function pintarMarcasCerca(lista, desde, deLugar) {
    estado.capaCerca.clearLayers();
    const lim = L.latLngBounds([[desde.lat, desde.lng]]);
    // El lugar elegido lleva su marca (un punto blanco con borde oscuro): nunca la de «tú» (.yo)
    if (deLugar) L.marker(desde, { pane: 'lineaSel', zIndexOffset: 2000, keyboard: false, icon: L.divIcon({ className: '', iconSize: [18, 18], html: `<div class="punto-elegido" title="${esc(t('Lugar elegido'))}"></div>` }) }).addTo(estado.capaCerca);
    lista.forEach((p, i) => {
      L.marker([p.lat, p.lon], { pane: 'lineaSel', zIndexOffset: 1500, keyboard: false, title: `${i + 1}. ${p.nombre}`,
        icon: L.divIcon({ className: 'cerca-marca', iconSize: [24, 24], iconAnchor: [12, 12], html: `<span>${i + 1}</span>` }) })
        .on('click', () => paradas.abrirParadaDe(p)).addTo(estado.capaCerca);
      lim.extend([p.lat, p.lon]);
    });
    return lim;
  }
  // Las salidas de cada una, en paralelo. Si una falla, se queda lo último que se supo (marcado como viejo) y la nota dice qué pasa y
  // de cuándo es; con un 429 o un 503 con Retry-After, el refresco solo espera lo pedido (`manual`: «Reintentar» no espera)
  async function pintarSalidasCerca(lista, manual = false) {
    const sinDatos = `<li class="sin-pasos">${t('Sin datos ahora')}</li>`;
    if (!manual && Date.now() < esperarHasta) {       // sin pedir: lo que no se sabía, «Sin datos ahora» (no un esqueleto que no acaba)
      lista.forEach((p, i) => { if (!ultimas.has(p.id) && $(`#cerca-salidas-${i}`)) $(`#cerca-salidas-${i}`).innerHTML = sinDatos; });
      $('#cerca-lista').ariaBusy = 'false';
      return;
    }
    const resultados = await Promise.all(lista.map(async (p, i) => {
      const ul = $(`#cerca-salidas-${i}`), antes = ultimas.get(p.id);
      let d;
      try { d = await paradas.salidasDe(p); } catch (e) {        // el try, solo en la petición: un fallo al pintar no es de red
        if (estado.cerca?.paradas !== lista || !ul) return {};
        if (!antes) ul.innerHTML = sinDatos;
        else { ponerSalidas(ul, htmlViejas(antes, p)); ul.closest('.cerca-tarjeta')?.classList.add('viejo'); }
        return { fallo: falloDe(e), recibido: antes?.recibido ?? null };
      }
      if (estado.cerca?.paradas !== lista || !ul) return {};
      ultimas.set(p.id, { d, recibido: Date.now() });
      ponerSalidas(ul, htmlSalidasCerca(d, etiquetaSalida, p.id));
      alSalidas?.(p.id, d);
      // Sin servicio: se queda en su sitio (el orden es siempre por distancia y el número coincide con el del mapa), atenuada
      const tarjeta = ul.closest('.cerca-tarjeta');
      tarjeta?.classList.remove('viejo');
      if (!d.lineas.length) tarjeta?.classList.add('sin-servicio');
      return {};
    }));
    if (estado.cerca?.paradas !== lista) return;
    $('#cerca-lista').ariaBusy = 'false';
    const r = resumirRonda(resultados, Date.now());
    esperarHasta = r?.fallo.espera ? Date.now() + r.fallo.espera * 1000 : 0;
    if (r) notaFallo.mostrar(r.fallo, r.haceS); else notaFallo.ocultar();
  }

  // Con Cerca abierta, lo que falta en cada parada se refresca solo (antes lo hacía «Tus paradas», que ya no está aquí): también
  // lo que sigues desde una fila. Si la ubicación se fijó con el botón ⌖, ya hay otro temporizador que repinta todo
  setInterval(() => { if (document.body.dataset.vista === 'cerca' && estado.cerca?.paradas && !estado.cercaTimer) pintarSalidasCerca(estado.cerca.paradas); }, refrescoMs);

  function cargarCercanas(encuadrar, opciones = {}) {
    const o = origen();
    if (o.tipo === 'panel') return pintarPanel();
    if (encuadrar !== false) cargarFavoritas();
    if (!estado.todas.length) {       // #140: esqueleto mientras llegan las paradas; si fallan, la nota con «Reintentar»
      avisoCerca(estado.falloParadas ? '' : t('Cargando las paradas…'));
      $('#cerca-lista').innerHTML = estado.falloParadas ? '' : htmlEsqueleto(3, 'div');
      $('#cerca-lista').ariaBusy = String(!estado.falloParadas);
      if (estado.falloParadas) notaFallo.mostrar(estado.falloParadas); else notaFallo.ocultar();
      return;
    }
    estado.estaciones ||= agruparEstaciones(estado.todas);
    const desde = L.latLng(o.lat, o.lon), deLugar = o.tipo === 'lugar';
    const todas = conDistancia(estado.estaciones, o, verGrupo);
    const { lista, dentro } = seleccionarCercanas(todas, CERCA_RADIO_M, CERCA_MAX, CERCA_MIN);
    estado.cerca = { paradas: lista, origen: o.tipo };
    estado.cercaTitulo = tituloCerca(o.tipo, lista.length, estado.ubicacion);
    $('#cerca-reintentar').hidden = true;
    pintarVerFavoritos();
    pintarAcciones();
    notaCerca(lista, dentro, o);
    pintarListaCerca(lista, deLugar);
    const lim = pintarMarcasCerca(lista, desde, deLugar);
    // Con un viaje abierto («¿A dónde vas?»), el mapa sigue encuadrando el viaje
    if (encuadrar && lista.length && !estado.viaje) mapa.fitBounds(lim.pad(0.3), { paddingBottomRight: [70, 120], maxZoom: 17, ...opciones });
    repintarHoja();
    pintarSalidasCerca(lista);
  }

  // Las acciones de la persona llevan el foco a la nota, que dice qué ha pasado (los cambios automáticos no lo mueven)
  function elegirLugar(l) {
    const v = lugarValido(l);
    if (!v) return;
    guardarLugar(v);
    cargarCercanas(true, { animate: false });
    subirSobreLaHoja(v);
    enfocarNota();
  }
  // En el móvil la hoja tapa la parte baja del mapa: el centro del mapa es el de la parte VISIBLE (entre la cabecera y la hoja), y tras pintar
  // la lista (que hace crecer la hoja) el mapa se desplaza, sin cambiar el zoom, hasta que la marca quede por encima de ella. Solo por acción de la persona.
  const MARGEN_MARCA = 40;
  const zonaVisible = () => {
    if (window.innerWidth >= 900 || !mapa.getContainer) return null;
    const m = mapa.getContainer().getBoundingClientRect(), cab = document.querySelector('.cabecera')?.getBoundingClientRect(), h = $('#hoja-buses').getBoundingClientRect();
    if (!h.height) return null;
    return { m, arriba: Math.max(0, (cab?.bottom ?? m.top) - m.top), abajo: h.top - m.top };
  };
  function subirSobreLaHoja(l) {
    const z = zonaVisible();
    if (!z) return;
    const p = mapa.latLngToContainerPoint([l.lat, l.lon]), alto = z.abajo - z.arriba;
    const objetivo = alto > 120 ? z.abajo - MARGEN_MARCA : z.arriba + alto / 2;
    if (p.y > objetivo) mapa.panBy([0, p.y - objetivo], { animate: false });
  }
  $('#cerca-centro').addEventListener('click', () => {
    const z = zonaVisible();
    const c = z ? mapa.containerPointToLatLng([z.m.width / 2, (z.arriba + z.abajo) / 2]) : mapa.getCenter();
    elegirLugar({ lat: +c.lat.toFixed(5), lon: +c.lng.toFixed(5), nombre: 'Centro del mapa', origen: 'centro' });
  });
  $('#cerca-reintentar').addEventListener('click', () => { pedirUbicacion(false); enfocarNota(); });
  const salirDelLugar = () => {
    descartarLugar();
    estado.cerca = null;
    estado.capaCerca.clearLayers();
    $('#cerca-lista').innerHTML = '';
    cargarCercanas(true);
    enfocarNota();
  };
  $('#cerca-cambiar').addEventListener('click', salirDelLugar);
  $('#cerca-usar-yo').addEventListener('click', salirDelLugar);

  // Llegan (o fallan) las paradas de todos los operadores: Cerca deja el esqueleto sin esperar a otro cambio (#140)
  const alCambiarParadas = () => { if (enCerca() && origen().tipo !== 'panel' && !estado.cerca) cargarCercanas(!estado.mapaTocado); };
  return { pedirUbicacion, irAMi, avisoCerca, marcarYo, fijarUbicacion, cargarCercanas, pintarVerFavoritos, errorUbicacion, elegirLugar, alCambiarParadas };
}
