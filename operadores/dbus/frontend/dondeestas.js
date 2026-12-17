/* «¿Dónde estás?» (#296): el selector de lugar en la hoja de Cerca y la píldora del mapa. Cuatro vías: usar mi ubicación, buscar
   calle/barrio/parada, elegir en el mapa (cruz fija y «Estoy aquí») y el último lugar. Es el contenido de Cerca sin origen y se abre con
   EVENTO_DONDE («Afinar», «Cambiar de lugar», la píldora, ⌖ sin permiso, las fichas) y una sola vez al cerrar la bienvenida.
   Un lugar nunca es «tú» (A9-1, #176). Lo puro va arriba. */
import { EVENTO_DONDE, enGipuzkoa, origenDe, pedirDonde, NOMBRE_MAX, crearMarcaAMano } from './origen.js';
import { crearBuscaLugar } from './buscalugar.js';
import { distHaversine, esc } from './util.js';
import { margenesTapados, centroVisible, TAPAN_MAPA } from './centrar.js';

export const CLAVE_DONDE_VISTO = 'plataforma.donde.visto';
export const JUNTO_A_M = 300;              // un punto del mapa se llama como la parada más cercana si está a menos de esto
// Un punto del mapa: «Junto a {parada}» (origen 'parada') con una parada a < JUNTO_A_M, si no «Punto del mapa» (origen 'mapa'). Fuera de
// Gipuzkoa no vale (`dentro: false`): «Estoy aquí» se desactiva
export function puntoDelMapa(lat, lon, paradas = [], distancia = distHaversine) {
  const p = { lat: +lat.toFixed(5), lon: +lon.toFixed(5), dentro: enGipuzkoa(lat, lon) };
  let mejor = null, dm = Infinity;
  for (const x of paradas) {
    const d = distancia([lat, lon], [x.lat, x.lon]);
    if (d < dm) { dm = d; mejor = x; }
  }
  const nombre = mejor && dm < JUNTO_A_M && typeof mejor.nombre === 'string' && mejor.nombre.trim() ? mejor.nombre.slice(0, NOMBRE_MAX) : null;
  return nombre ? { ...p, nombre, origen: 'parada' } : { ...p, nombre: 'Punto del mapa', origen: 'mapa' };
}
// Se abre solo al cerrar la bienvenida si nunca se vio, sin origen, sin permiso concedido y sin un enlace que ya diga dónde mirar
export const abrirAlEmpezar = ({ visto, origen, permiso, enlace }) => !visto && !enlace && origen === 'ninguno' && permiso !== 'granted';
// La píldora: con GPS preciso no hay; sin origen «¿Dónde estás?»; con un lugar (o la zona aproximada) «Gros · Cambiar»
export function textoPildora(o, nombre) {
  if (o.tipo === 'gps') return null;
  if (o.tipo === 'ninguno') return { visible: t('¿Dónde estás?'), etiqueta: t('¿Dónde estás?') };
  // Un punto junto a una parada se lee «Estás junto a Boulevard», no «Estás en Junto a Boulevard» (decisión del equipo)
  const etiqueta = o.origen === 'parada' ? t('Estás junto a {parada}. Cambiar', { parada: o.nombre }) : t('Estás en {lugar}. Cambiar', { lugar: nombre });
  // El nombre se recorta (elipsis) y la acción va siempre entera: «Gutxi gorabeherako ere… · Aldatu», nunca «… · Al…» (revisor de #329)
  const [antes, despues = ''] = t('{lugar} · Cambiar', { lugar: '\u0000' }).split('\u0000');
  return { visible: t('{lugar} · Cambiar', { lugar: nombre }), etiqueta, antes, nombre, despues };
}
const htmlPildora = (x) => (x.nombre === undefined ? `<span class="pildora-nombre">${esc(x.visible)}</span>`
  : `${x.antes ? `<span class="pildora-accion">${esc(x.antes)}</span>` : ''}<span class="pildora-nombre">${esc(x.nombre)}</span>`
    + `<span class="pildora-accion">${esc(x.despues)}</span>`);

export function crearDondeEstas({ estado, mapa, nombreLugar, elegirLugar, ubicacion, abrirVista, alternarHoja }) {
  const $ = (s) => document.querySelector(s);
  const enCerca = () => document.body.dataset.vista === 'cerca';
  const ls = () => globalThis.localStorage;
  let auto = false, opener = null, eligiendoMapa = false;
  // Con la zona aproximada, solo vale el centro que la persona desplaza DENTRO de «Elegir en el mapa» y que la app no ha movido después
  // (regla del cuaderno, crearMarcaAMano): la marca se pone a cero al abrirlo, con ⌖ y con cada movimiento del mapa que hace la app
  const marca = crearMarcaAMano(mapa);

  // El buscador es el de «¿A dónde vas?» (buscalugar.js): sugerencias en la página, botones de 48 px y recuento para el lector
  crearBuscaLugar({ input: $('#donde-buscar'), lista: $('#donde-sug'), recuento: $('#donde-n'),
    alElegir: (l) => elegir({ lat: l.lat, lon: l.lon, nombre: String(l.nombre).slice(0, NOMBRE_MAX), origen: 'busqueda' }) });

  function elegir(l) {
    cerrarMapa(false);
    estado.eligiendo = false;
    auto = false;
    elegirLugar(l);                         // pinta la lista del lugar y lleva el foco a la nota, que dice qué ha pasado
  }
  // Sin poder usar el GPS (denegado, no disponible, fallo, fuera o zona aproximada) la vía de elegir sale ya abierta: menos toques
  const sinGps = () => ['denegada', 'no-disponible', 'fallo'].includes(estado.ubicacion) || !!origenDe(estado).fuera || !!estado.aprox;
  function ponerElegir(abierto) {
    $('#donde-elegir').hidden = !abierto;
    $('#donde-sitio').ariaExpanded = String(abierto);
  }

  // Lo que se ve: el selector (sin origen es el contenido de Cerca; con origen, solo si se ha pedido), su «Ahora no», el último lugar y la píldora
  function pintar() {
    const o = origenDe(estado), abierto = o.tipo === 'ninguno' || !!estado.eligiendo;
    const caja = $('#donde');
    if (caja.hidden && abierto) ponerElegir(sinGps());
    caja.hidden = !abierto;
    $('#donde-no').hidden = !(auto || (estado.eligiendo && o.tipo !== 'ninguno'));
    const u = estado.puntoCerca, ultimo = $('#donde-ultimo');
    ultimo.hidden = !u || (o.tipo === 'lugar' && !o.aproximada && o.lat === u.lat && o.lon === u.lon);
    if (u) ultimo.textContent = t('Último lugar: {lugar}', { lugar: nombreLugar(u) });
    pintarPildora(o);
  }
  function pintarPildora(o = origenDe(estado)) {
    const b = $('#pildora-donde'), v = document.body.dataset.vista;
    const x = textoPildora(o, o.tipo === 'lugar' ? nombreLugar(o).split(' · ')[0] : '');     // «Gros», no «Gros · Donostia»: cabe y se lee
    b.hidden = !x || eligiendoMapa || !(v === 'mapa' || v === 'cerca');
    if (!x) return;
    b.innerHTML = htmlPildora(x);
    b.ariaLabel = x.etiqueta;
  }

  // Abrir: Cerca con el selector arriba y el foco en su título (las acciones de la persona llevan el foco a lo que cambia)
  function abrir({ motivo = '' } = {}) {
    if (eligiendoMapa) cerrarMapa(false);
    const a = document.activeElement;
    opener = a && a !== document.body ? a : null;
    auto = motivo === 'bienvenida';
    if (auto) { try { ls()?.setItem(CLAVE_DONDE_VISTO, 'si'); } catch { /* sin almacén */ } }
    estado.eligiendo = true;
    if (!enCerca()) abrirVista('cerca'); else alternarHoja?.(true);
    $('#donde').hidden = true;              // para que pintar() decida de nuevo si la vía de elegir sale abierta
    pintar();
    // Solo se desplaza la hoja: scrollIntoView movía también #app (overflow: hidden) y la cabecera salía de la pantalla (revisor de #329)
    const cuerpo = $('#hoja-cuerpo'), caja = $('#donde').getBoundingClientRect?.(), arriba = cuerpo?.getBoundingClientRect?.();
    if (cuerpo && caja && arriba) cuerpo.scrollTop += caja.top - arriba.top;
    $('#donde-titulo').focus?.();
  }
  globalThis.addEventListener?.(EVENTO_DONDE, (e) => abrir(e.detail || {}));

  // «Ahora no»: tras la bienvenida, de vuelta al mapa; sobre una lista, se cierra y el foco vuelve a quien lo abrió
  function cerrar() {
    const eraAuto = auto;
    auto = false;
    estado.eligiendo = false;
    pintar();
    if (eraAuto) { abrirVista('mapa'); return; }
    if (opener && !opener.closest?.('[hidden]') && document.contains?.(opener)) opener.focus?.();
    else $('#cerca-nota').focus?.();
  }
  $('#donde-no').addEventListener('click', cerrar);
  $('#donde').addEventListener('keydown', (e) => { if (e.key === 'Escape' && !$('#donde-no').hidden) cerrar(); });
  $('#donde-gps').addEventListener('click', () => { estado.eligiendo = false; auto = false; ubicacion.tocarUbicacion(); pintar(); });
  $('#donde-sitio').addEventListener('click', () => { ponerElegir(true); $('#donde-buscar').focus?.(); });
  $('#donde-ultimo').addEventListener('click', () => { if (estado.puntoCerca) elegir(estado.puntoCerca); });
  $('#pildora-donde').addEventListener('click', () => pedirDonde('pildora'));

  // Elegir en el mapa: la hoja baja, una cruz fija en el centro de lo que se ve y «Estoy aquí» debajo. El punto es el del centro visible
  // (el mismo cálculo que ⌖, centrar.js), así que lo que marca la cruz es lo que se elige
  const centroDeLoVisible = () => {
    const caja = mapa.getContainer().getBoundingClientRect();
    const obst = TAPAN_MAPA.map((s) => document.querySelector(s)?.getBoundingClientRect()).filter((r) => r && r.height);
    const vista = { top: 0, left: 0, right: globalThis.innerWidth, bottom: globalThis.innerHeight };
    const c = centroVisible(caja, margenesTapados(caja, obst, vista));
    return { x: caja.left + c.x, y: caja.top + c.y, ll: mapa.containerPointToLatLng([c.x, c.y]) };
  };
  let punto = null;
  function alMover() {
    const c = centroDeLoVisible(), zona = $('.zona-mapa').getBoundingClientRect();
    Object.assign($('#donde-cruz').style, { left: `${c.x - zona.left}px`, top: `${c.y - zona.top}px` });
    Object.assign($('#donde-barra').style, { left: `${c.x - zona.left}px`, top: `${c.y - zona.top + 34}px` });
    punto = puntoDelMapa(c.ll.lat, c.ll.lng, estado.todas);
    punto.sinMover = !!origenDe(estado).aproximada && !marca.movido();
    $('#donde-aqui').disabled = !punto.dentro || punto.sinMover;
    $('#donde-barra-texto').textContent = !punto.dentro ? t('Garaiz solo cubre Gipuzkoa. Elige un punto dentro.')
      : punto.sinMover ? t('Para afinar, mueve el mapa hasta tu sitio o activa la ubicación precisa del móvil.') : nombreLugar(punto);
  }
  function abrirMapa() {
    marca.aCero();
    eligiendoMapa = true;
    document.body.classList.add('eligiendo-mapa');
    alternarHoja?.(false);
    $('#donde-cruz').hidden = false;
    $('#donde-barra').hidden = false;
    pintarPildora();
    mapa.on('move', alMover);
    requestAnimationFrame(() => { alMover(); ($('#donde-aqui').disabled ? $('#donde-cancelar') : $('#donde-aqui')).focus(); });     // tras bajar la hoja: el centro visible ya es el nuevo
  }
  function cerrarMapa(volver = true) {
    if (!eligiendoMapa) return;
    eligiendoMapa = false;
    document.body.classList.remove('eligiendo-mapa');
    mapa.off('move', alMover);
    $('#donde-cruz').hidden = true;
    $('#donde-barra').hidden = true;
    alternarHoja?.(true);
    pintarPildora();
    if (volver) { pintar(); $('#donde-mapa-b').focus?.(); }
  }
  $('#donde-mapa-b').addEventListener('click', abrirMapa);
  $('#donde-cancelar').addEventListener('click', () => cerrarMapa(true));
  $('#donde-aqui').addEventListener('click', () => {
    alMover();
    if (!punto?.dentro || punto.sinMover) return;
    const { lat, lon, nombre, origen } = punto;
    elegir({ lat, lon, nombre, origen });
  });

  // Una sola vez, al cerrar la bienvenida (nunca encima de ella: no le roba el foco)
  const bienvenida = $('#bienvenida'), params = new URLSearchParams(globalThis.location?.search || '');
  if (globalThis.MutationObserver && bienvenida) {
    let abierta = !bienvenida.hidden;
    new MutationObserver(async () => {
      const antes = abierta;
      abierta = !bienvenida.hidden;
      if (!antes || abierta) return;
      let permiso = null, visto = null;
      try { permiso = (await navigator.permissions?.query?.({ name: 'geolocation' }))?.state; } catch { /* sin API de permisos: «preguntar» */ }
      try { visto = ls()?.getItem(CLAVE_DONDE_VISTO); } catch { /* sin almacén */ }
      if (abrirAlEmpezar({ visto, origen: origenDe(estado).tipo, permiso, enlace: params.has('parada') || params.has('yo') })) abrir({ motivo: 'bienvenida' });
    }).observe(bienvenida, { attributes: true, attributeFilter: ['hidden'] });
  }
  // La píldora sigue a la pestaña (solo en Mapa y Cerca)
  if (globalThis.MutationObserver) new MutationObserver(() => pintarPildora()).observe(document.body, { attributes: true, attributeFilter: ['data-vista'] });
  // ⌖: el mapa vuelve a donde lo pone la app, así que lo movido antes ya no cuenta
  const aCero = () => { marca.aCero(); if (eligiendoMapa) alMover(); };
  return { pintar, abrir, cerrar, aCero };
}
