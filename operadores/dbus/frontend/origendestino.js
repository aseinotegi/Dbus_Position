/* «De dónde a dónde» en Cerca (#349 C). En reposo, Cerca enseña un campo («¿A dónde vas?»); al tocarlo se abren Origen y Destino, y la lista
   y las marcas de Cerca se apartan (ocultas e `inert`). Origen dice de dónde sale todo (Cerca y el viaje): «Ubicación actual», «Zona
   aproximada (±5 km)», el sitio escrito o, vacío, «¿Desde dónde? Escribe o toca el mapa». Lo escrito en Origen es el lugar de Cerca
   (origen.js), así que se queda al recargar. Bajo Destino, los 5 últimos destinos distintos, guardados solo en el móvil
   (`plataforma.destinos`) y nunca enviados; los orígenes no se guardan. «Toca el mapa» usa la chincheta de frontend-mapa
   (`Chincheta.elegir`, en `window.Chincheta` o con `ponerChincheta`), que solo da un punto si lo pone la persona. Lo puro va arriba. */
import { esc, leerLS } from './util.js';
import { EVENTO_DONDE, origenDe, claveOrigen, textoPrecision, enGipuzkoa, NOMBRE_MAX } from './origen.js';
import { crearBuscaLugar } from './buscalugar.js';

export const CLAVE_DESTINOS = 'plataforma.destinos', MAX_DESTINOS = 5;
export const EVENTO_ORIGEN = 'garaiz:origen';          // cerca.js avisa cuando el origen puede haber cambiado
const okDestino = (d) => d && typeof d === 'object' && typeof d.nombre === 'string' && d.nombre.trim() && d.nombre.length <= 120
  && typeof d.valor === 'string' && d.valor.length <= 120 && Number.isFinite(d.lat) && Number.isFinite(d.lon);
// Lo guardado no se fía: solo destinos completos, sin repetir (por valor o por nombre) y como mucho MAX_DESTINOS
export function destinosValidos(crudo) {
  if (!Array.isArray(crudo)) return [];
  const vistos = new Set();
  return crudo.filter((d) => okDestino(d) && !vistos.has(d.valor) && !vistos.has(d.nombre) && vistos.add(d.valor) && vistos.add(d.nombre))
    .slice(0, MAX_DESTINOS).map(({ valor, nombre, lat, lon }) => ({ valor, nombre, lat, lon }));
}
// El último, el primero; uno repetido sube arriba en vez de duplicarse
export const anadirDestino = (lista, d) => (okDestino(d)
  ? destinosValidos([{ valor: d.valor, nombre: d.nombre, lat: d.lat, lon: d.lon }, ...lista.filter((x) => x.valor !== d.valor && x.nombre !== d.nombre)])
  : destinosValidos(lista));
export const leerDestinos = (almacen = globalThis.localStorage) => destinosValidos(leerLS(CLAVE_DESTINOS, [], almacen));
export function recordarDestino(d, almacen = globalThis.localStorage) {
  try { almacen.setItem(CLAVE_DESTINOS, JSON.stringify(anadirDestino(leerDestinos(almacen), d))); } catch { /* sin almacén: no se recuerda */ }
}
// Lo que dice el campo Origen. `nombreLugar` viene de cerca.js (traduce los nombres que pone la app)
export function textoOrigen(o, nombreLugar) {
  if (o.tipo === 'gps') return t('Ubicación actual');
  if (o.aproximada) return t('Zona aproximada (±{d})', { d: textoPrecision(o.precision) });
  if (o.tipo === 'lugar') return nombreLugar(o);
  return '';
}
// Adónde va el foco al abrir: a Destino si ya hay origen; si falta, a Origen (y siempre a Origen si se pidió «¿Dónde estás?»)
export const focoAlAbrir = (o, motivo = '') => (motivo || o.tipo === 'ninguno' ? 'adv-desde' : 'adv-hasta');
// Sin conexión no se puede buscar: Origen ofrece los destinos recientes y las paradas guardadas que estén en Gipuzkoa, sin repetir
export function sitiosSinConexion(destinos, paradas) {
  const vistos = new Set();
  return [...destinos.map((d) => ({ nombre: d.nombre, lat: d.lat, lon: d.lon, tipo: 'reciente' })), ...paradas.map((p) => ({ nombre: p.nombre, lat: p.lat, lon: p.lon, tipo: 'parada' }))]
    .filter((s) => enGipuzkoa(s.lat, s.lon) && !vistos.has(s.nombre) && vistos.add(s.nombre)).slice(0, 8);
}
const htmlReciente = (d, i) => `<li><button type="button" class="adv-reciente" data-i="${i}">${esc(d.nombre)}</button></li>`;

// `cerca`: elegirLugar, usarGps/tocarUbicacion y nombreLugar; `irADestino(d)` abre el viaje (planifica.js); `replanificar()` lo repite
// con el origen nuevo; `chincheta`: el módulo de frontend-mapa (o null si no está: entonces no se ofrece «Toca el mapa»)
export function crearOrigenDestino({ estado, mapa, cerca, nombreLugar, irADestino, replanificar, hayViaje, cerrarViaje, ponerHoja, chincheta = null, paradasGuardadas = () => [],
  cerrarSugDestino = () => {} }) {
  const $ = (s) => document.querySelector(s);
  const APARTADOS = ['#cerca-nota', '#cerca-fallo', '#cerca-panel', '#cerca-donde', '#cerca-dinos', '#cerca-lista', '#cerca-acciones'];
  const panel = $('#panel-cerca'), hasta = $('#adv-hasta'), desde = $('#adv-desde');
  // `escrito`: lo tecleado en Origen sin elegir aún una sugerencia; se queda en el campo hasta que cambie el origen (probador de #361).
  // Mientras está, el origen anterior NO vale (decisión del equipo, vuelta 4 de #361): ningún viaje sale en silencio de un sitio que el campo
  // ya no dice, ni aunque se borre lo escrito. Vuelve a valer al elegir una sugerencia, la chincheta, «Usar mi ubicación» o ⌖
  let abierto = false, callar = false, antes = null, eligiendo = null, escrito = null;
  const pin = () => chincheta || globalThis.Chincheta || null;
  const abiertoAhora = () => abierto;

  const busca = crearBuscaLugar({ input: desde, lista: $('#adv-sug-desde'), recuento: $('#adv-n-desde'),
    sinConexion: () => sitiosSinConexion(leerDestinos(), paradasGuardadas()),
    alElegir: (l) => elegirOrigen({ lat: l.lat, lon: l.lon, nombre: String(l.nombre).slice(0, NOMBRE_MAX), origen: 'busqueda' }) });

  // El origen elegido es el lugar de Cerca (se guarda en el móvil); la lista se rehace detrás, sin mover el foco. Si hay viaje, se repite
  // con el origen nuevo; si no, el siguiente paso es Destino
  function elegirOrigen(l) {
    escrito = null;
    cerca.elegirLugar(l, { foco: false });
    pintarOrigen();
    if (hayViaje()) replanificar(); else enfocar(hasta);
  }
  function pintarOrigen() {
    const o = origenDe(estado);
    if (escrito && escrito.clave === claveOrigen(o)) desde.value = escrito.texto;      // lo escrito no se borra sin avisar
    else { escrito = null; busca.poner(textoOrigen(o, nombreLugar)); }
    $('#adv-usar-yo').hidden = o.tipo === 'gps';
    $('#adv-mapa').hidden = !pin();
  }
  function pintarRecientes() {
    const lista = leerDestinos(), ver = abierto && !hayViaje() && !hasta.value.trim() && lista.length > 0;
    const ul = $('#adv-recientes');
    ul.hidden = !ver;
    $('#adv-borrar-recientes').hidden = !ver;
    ul.innerHTML = ver ? lista.map(htmlReciente).join('') : '';
    ul.querySelectorAll('.adv-reciente').forEach((b) => b.addEventListener('click', () => {
      const d = lista[Number(b.dataset.i)];
      busca.cerrar();
      hasta.value = d.nombre;
      pintarRecientes();
      irADestino(d);
    }));
  }
  // Mover el foco a un campo sin que eso vuelva a abrir el panel (el campo de destino lo abre al recibir el foco)
  function enfocar(el) { callar = true; el?.focus?.(); callar = false; }

  function abrir({ motivo = '' } = {}) {
    const o = origenDe(estado);
    if (!abierto) {
      abierto = true;
      antes = { clave: claveOrigen(o), scroll: $('#hoja-cuerpo').scrollTop };
      panel.classList.add('od-abierto');
      APARTADOS.forEach((s) => { const el = $(s); if (el) el.inert = true; });
      estado.capaCerca?.remove();                  // las marcas numeradas son de la lista, que no se ve
      $('#adv-desde-caja').hidden = false;
      $('#adv-cerrar').hidden = false;
      ponerHoja?.('entera');                     // sitio para las sugerencias, también con el teclado abierto
    }
    pintarOrigen();
    pintarRecientes();
    enfocar($(`#${focoAlAbrir(o, motivo)}`));
  }
  // Al cerrar vuelve la lista: la misma y en el mismo sitio si el origen no cambió; si cambió, ya está rehecha (y arriba). El foco, al campo
  function cerrar() {
    if (!abierto) return;
    if (eligiendo) eligiendo.cancelar?.();
    if (hayViaje()) cerrarViaje();
    abierto = false;
    panel.classList.remove('od-abierto');
    APARTADOS.forEach((s) => { const el = $(s); if (el) el.inert = false; });
    $('#adv-desde-caja').hidden = true;
    $('#adv-cerrar').hidden = true;
    busca.cerrar();
    pintarRecientes();
    if (document.body.dataset.vista === 'cerca') estado.capaCerca?.addTo(mapa);
    ponerHoja?.('reposo');
    const mismo = antes && antes.clave === claveOrigen(origenDe(estado));
    $('#hoja-cuerpo').scrollTop = mismo ? antes.scroll : 0;
    antes = null;
    enfocar(hasta);
  }
  // Una sola lista de sugerencias, la del campo activo (probador de #361). Al volver a un Destino vacío (también tras ✕), los recientes
  hasta.addEventListener('focus', () => { busca.cerrar(); if (!callar && !abierto) abrir(); else pintarRecientes(); });
  desde.addEventListener('focus', () => cerrarSugDestino());
  desde.addEventListener('input', () => {
    const o = origenDe(estado), antes = !!escrito;
    escrito = o.tipo !== 'ninguno' && desde.value === textoOrigen(o, nombreLugar) ? null : { texto: desde.value, clave: claveOrigen(o) };
    if (escrito && !antes && hayViaje()) replanificar();          // el viaje de antes ya no vale: «Elige desde dónde sales.»
  });
  const soltarEscrito = () => { escrito = null; };
  // LA GUARDA (vuelta 5 de #361, decisión del equipo): la única que protege el viaje. Se llama justo antes de pedirlo y solo deja pasar el
  // origen cuyo nombre es el texto de Origen; si no, lo anula (como lo escrito sin elegir) y devuelve null. Vale para todos los caminos
  // (⌖ sin permiso, `garaiz:origen`, blur, Enter, recarga…): lo que se hace por camino ayuda a pintar, pero no es lo que protege
  function origenParaPedir() {
    if (!abierto) pintarOrigen();                    // con el panel cerrado el campo no se ve: se pinta (y lo escrito se queda)
    const o = origenDe(estado);
    if (o.tipo !== 'ninguno' && desde.value === textoOrigen(o, nombreLugar)) return o;
    escrito = { texto: desde.value, clave: claveOrigen(o) };
    return null;
  }
  hasta.addEventListener('click', () => { if (!abierto) abrir(); });
  hasta.addEventListener('input', pintarRecientes);
  $('#adv-cerrar').addEventListener('click', cerrar);
  // Escape cierra el panel; con sugerencias abiertas, primero las sugerencias (las cierra buscalugar.js)
  $('#adv').addEventListener('keydown', (e) => {
    if (e.key !== 'Escape' || !abierto) return;
    if ([...document.querySelectorAll('#adv .lugar-lista')].some((l) => !l.hidden)) return;
    e.preventDefault();
    cerrar();
  });
  // Sin conexión, al entrar en Origen ya se ofrecen los sitios que hay en el móvil
  // Con algo escrito sin elegir, vuelven sus sugerencias
  desde.addEventListener('focus', () => {
    if (globalThis.navigator?.onLine === false) busca.sinRed();
    else if (escrito && typeof globalThis.Event === 'function') desde.dispatchEvent?.(new globalThis.Event('input'));
    else desde.select?.();
  });
  $('#adv-borrar-recientes').addEventListener('click', () => {
    try { globalThis.localStorage.removeItem(CLAVE_DESTINOS); } catch { /* sin almacén */ }
    pintarRecientes();
    enfocar(hasta);
  });
  // «Usar mi ubicación» pide como ⌖ (app.js publica `pedirUbicacion`): con el permiso denegado, la misma nota con los pasos (#368, 2)
  $('#adv-usar-yo').addEventListener('click', (e) => {
    soltarEscrito();
    if (globalThis.pedirUbicacion) globalThis.pedirUbicacion(e?.currentTarget || $('#adv-usar-yo')); else cerca.tocarUbicacion();
    pintarOrigen();
  });
  // «Toca el mapa»: la chincheta de frontend-mapa (#355) oculta la hoja mientras se elige y devuelve el foco a quien la abrió. Trae el nombre:
  // la parada a menos de 300 m (origen 'parada') o «Punto del mapa» ('mapa'); fuera de Gipuzkoa no deja confirmar, pero se comprueba igual
  // Sin `inicial` (probador de #361): hasta el primer gesto la barra dice «Toca el mapa donde estás» y no hay chincheta que parezca valer
  // sin poder confirmarse. Con el teclado, el camino es escribir el sitio en Origen
  $('#adv-mapa').addEventListener('click', () => {
    eligiendo = pin()?.elegir({ inicial: null,
      alConfirmar: ({ lat, lon, parada, origen }) => {
        eligiendo = null;
        if (!enGipuzkoa(lat, lon)) { $('#adv-n-desde').textContent = t('Garaiz solo cubre Gipuzkoa. Elige un punto dentro.'); enfocar($('#adv-mapa')); return; }
        const nombre = origen === 'parada' && parada ? String(parada).slice(0, NOMBRE_MAX) : 'Punto del mapa';
        elegirOrigen({ lat, lon, nombre, origen: origen === 'parada' && parada ? 'parada' : 'mapa' });
      },
      alCancelar: () => { eligiendo = null; enfocar($('#adv-mapa')); },
      alUsarUbicacion: () => { eligiendo = null; pintarOrigen(); enfocar(hasta); } }) || null;
  });
  // Las sugerencias, enteras a la vista: si la lista pasa del fondo de la hoja (detrás está la barra de pestañas), la hoja sube lo que falte,
  // sin que el campo salga por arriba (probador de #361: a 390 px solo asomaba una)
  const aLaVista = (lista, campo) => {
    const cuerpo = $('#hoja-cuerpo');
    if (!abierto || lista.hidden || !lista.children?.length || !cuerpo?.getBoundingClientRect) return;
    const c = cuerpo.getBoundingClientRect(), falta = lista.getBoundingClientRect().bottom - c.bottom;
    if (falta > 0) cuerpo.scrollTop += Math.max(0, Math.min(falta, campo.getBoundingClientRect().top - c.top - 8));
  };
  if (typeof globalThis.MutationObserver === 'function') {
    [['#adv-sug-desde', desde], ['#adv-sug-hasta', hasta]].forEach(([sel, campo]) => {
      const lista = $(sel);
      if (lista) new globalThis.MutationObserver(() => aLaVista(lista, campo)).observe(lista, { childList: true, attributes: true, attributeFilter: ['hidden'] });
    });
  }
  // «¿Dónde estás?» (Afinar, «Cerca de…», «Dinos dónde estás», las fichas): el panel abierto en Origen
  globalThis.addEventListener?.(EVENTO_DONDE, (e) => {
    if (document.body.dataset.vista !== 'cerca') return;      // solo se pide desde Cerca; fuera, quien pide da otra salida
    if (e.detail) e.detail.atendido = true;
    abrir({ motivo: e.detail?.motivo || 'donde' });
  });
  // Llega otro origen (una ubicación nueva tras ⌖, por ejemplo): Origen dice su nombre; lo escrito solo se pierde si el origen cambió de verdad
  globalThis.addEventListener?.(EVENTO_ORIGEN, () => { if (abierto) pintarOrigen(); });
  return { abrir, cerrar, abierto: abiertoAhora, origenAnulado: () => !!escrito, origenParaPedir, ponerChincheta: (c) => { chincheta = c; if (abierto) pintarOrigen(); } };
}
