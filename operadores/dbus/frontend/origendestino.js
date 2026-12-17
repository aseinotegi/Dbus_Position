/* «De dónde a dónde» en Cerca (#349 C). En reposo, Cerca enseña un campo («¿A dónde vas?»); al tocarlo se abren Origen y Destino, y la lista
   y las marcas de Cerca se apartan (ocultas e `inert`). Origen dice de dónde sale todo (Cerca y el viaje): «Ubicación actual», «Zona
   aproximada (±5 km)», el sitio escrito o, vacío, «¿Desde dónde? Escribe o toca el mapa». Lo escrito en Origen es el lugar de Cerca
   (origen.js), así que se queda al recargar. Bajo Destino, los 5 últimos destinos distintos, guardados solo en el móvil
   (`plataforma.destinos`) y nunca enviados; los orígenes no se guardan. «Toca el mapa» usa la chincheta de frontend-mapa
   (`Chincheta.elegir`, en `window.Chincheta` o con `ponerChincheta`), que solo da un punto si lo pone la persona. Lo puro va arriba. */
import { esc, leerLS, distHaversine } from './util.js';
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
  return [...destinos.map((d) => ({ nombre: d.nombre, lat: d.lat, lon: d.lon })), ...paradas.map((p) => ({ nombre: p.nombre, lat: p.lat, lon: p.lon, tipo: 'parada' }))]
    .filter((s) => enGipuzkoa(s.lat, s.lon) && !vistos.has(s.nombre) && vistos.add(s.nombre)).slice(0, 8);
}
export const JUNTO_A_M = 300;              // un punto del mapa se llama como la parada más cercana si está a menos de esto
// Un punto del mapa: «Junto a {parada}» (origen 'parada') con una parada a < JUNTO_A_M; si no, «Punto del mapa» (origen 'mapa'). Fuera de
// Gipuzkoa no vale (`dentro: false`)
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
const htmlReciente = (d, i) => `<li><button type="button" class="adv-reciente" data-i="${i}">${esc(d.nombre)}</button></li>`;

// `cerca`: elegirLugar, usarGps/tocarUbicacion y nombreLugar; `irADestino(d)` abre el viaje (planifica.js); `replanificar()` lo repite
// con el origen nuevo; `chincheta`: el módulo de frontend-mapa (o null si no está: entonces no se ofrece «Toca el mapa»)
export function crearOrigenDestino({ estado, mapa, cerca, nombreLugar, irADestino, replanificar, hayViaje, cerrarViaje, alternarHoja, ponerHoja, chincheta = null, paradasGuardadas = () => [] }) {
  const $ = (s) => document.querySelector(s);
  const APARTADOS = ['#cerca-nota', '#cerca-fallo', '#cerca-panel', '#cerca-donde', '#cerca-dinos', '#cerca-lista', '#cerca-acciones'];
  const panel = $('#panel-cerca'), hasta = $('#adv-hasta'), desde = $('#adv-desde');
  let abierto = false, callar = false, antes = null, eligiendo = null;
  const pin = () => chincheta || globalThis.Chincheta || null;
  const abiertoAhora = () => abierto;

  const busca = crearBuscaLugar({ input: desde, lista: $('#adv-sug-desde'), recuento: $('#adv-n-desde'),
    sinConexion: () => sitiosSinConexion(leerDestinos(), paradasGuardadas()),
    alElegir: (l) => elegirOrigen({ lat: l.lat, lon: l.lon, nombre: String(l.nombre).slice(0, NOMBRE_MAX), origen: 'busqueda' }) });

  // El origen elegido es el lugar de Cerca (se guarda en el móvil); la lista se rehace detrás, sin mover el foco. Si hay viaje, se repite
  // con el origen nuevo; si no, el siguiente paso es Destino
  function elegirOrigen(l) {
    cerca.elegirLugar(l, { foco: false });
    pintarOrigen();
    if (hayViaje()) replanificar(); else enfocar(hasta);
  }
  function pintarOrigen() {
    const o = origenDe(estado);
    busca.poner(textoOrigen(o, nombreLugar));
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
  hasta.addEventListener('focus', () => { if (!callar && !abierto) abrir(); });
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
  desde.addEventListener('focus', () => { if (globalThis.navigator?.onLine === false) busca.sinRed(); else desde.select?.(); });
  $('#adv-borrar-recientes').addEventListener('click', () => {
    try { globalThis.localStorage.removeItem(CLAVE_DESTINOS); } catch { /* sin almacén */ }
    pintarRecientes();
    enfocar(hasta);
  });
  $('#adv-usar-yo').addEventListener('click', () => { cerca.tocarUbicacion(); pintarOrigen(); });
  $('#adv-mapa').addEventListener('click', () => {
    if (!pin()) return;
    alternarHoja?.(false);
    eligiendo = pin().elegir({ mapa, inicial: null,
      alConfirmar: ({ lat, lon }) => {
        eligiendo = null;
        alternarHoja?.(true);
        const p = puntoDelMapa(lat, lon, estado.todas || []);
        if (!p.dentro) { $('#adv-n-desde').textContent = t('Garaiz solo cubre Gipuzkoa. Elige un punto dentro.'); enfocar($('#adv-mapa')); return; }
        elegirOrigen({ lat: p.lat, lon: p.lon, nombre: p.nombre, origen: p.origen });
      },
      alCancelar: () => { eligiendo = null; alternarHoja?.(true); enfocar($('#adv-mapa')); } });
  });
  // «¿Dónde estás?» (Afinar, «Cerca de…», «Dinos dónde estás», las fichas): el panel abierto en Origen
  globalThis.addEventListener?.(EVENTO_DONDE, (e) => {
    if (document.body.dataset.vista !== 'cerca') return;      // solo se pide desde Cerca; fuera, quien pide da otra salida
    if (e.detail) e.detail.atendido = true;
    abrir({ motivo: e.detail?.motivo || 'donde' });
  });
  globalThis.addEventListener?.(EVENTO_ORIGEN, () => { if (abierto && globalThis.document?.activeElement !== desde) pintarOrigen(); });
  return { abrir, cerrar, abierto: abiertoAhora, ponerChincheta: (c) => { chincheta = c; if (abierto) pintarOrigen(); } };
}
