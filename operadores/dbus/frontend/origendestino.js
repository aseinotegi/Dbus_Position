/* «Desde dónde / A dónde» en Cerca (#349 C, #386). Una sola caja con dos líneas, la misma en reposo y escribiendo, sin nada entre los
   campos. En reposo, debajo, el historial (destinos recientes y paradas guardadas) y las paradas cercanas. Al tocar una línea se escribe:
   la hoja sube entera, la lista y las marcas de Cerca se apartan (ocultas e `inert`) y «‹» (o Atrás, capa `od`) vuelve. Origen dice de dónde
   sale todo (Cerca y el viaje): «Ubicación actual», «Ubicación aproximada», el sitio elegido o, vacío, «Desde dónde». Lo elegido en
   Origen es el lugar de Cerca (origen.js), así que se queda al recargar. Con el foco en Origen, dos filas fijas: «Ubicación actual» (con
   posición precisa) y «Elegir en el mapa»; sin ubicación precisa ni lugar, «Elegir en el mapa» también arriba, sobre el mapa.
   Los 5 últimos destinos se guardan solo en el móvil (`plataforma.destinos`) y nunca se envían. El mapa usa la chincheta de frontend-mapa
   (`Chincheta.elegir`, en `window.Chincheta` o con `ponerChincheta`), que solo da un punto al confirmarlo la persona. Lo puro va arriba. */
import { esc, leerLS } from './util.js';
import { EVENTO_DONDE, origenDe, claveOrigen, enGipuzkoa, ubicacionUtil, NOMBRE_MAX } from './origen.js';
import { crearCapaAtras } from './capa.js';
import { crearBuscaLugar } from './buscalugar.js';

export const CLAVE_DESTINOS = 'plataforma.destinos', MAX_DESTINOS = 5;
export const EVENTO_ORIGEN = 'garaiz:origen';          // cerca.js avisa cuando el origen puede haber cambiado
export const EVENTO_PIDE_UBICACION = 'garaiz:pide-ubicacion';   // app.js, cada vez que se pide la ubicación (el botón del mapa)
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
  if (o.aproximada) return t('Ubicación aproximada');                // #368 (plan del estratega); «Afinar» está en Cerca y en el viaje
  if (o.tipo === 'lugar') return nombreLugar(o);
  return '';
}
// Adónde va el foco al abrir sin tocar un campo: a Destino si ya hay origen; si falta, a Origen (y siempre a Origen si se pidió «¿Dónde estás?»).
// Al tocar una línea, el foco se queda en la tocada (#386)
export const focoAlAbrir = (o, motivo = '') => (motivo || o.tipo === 'ninguno' ? 'adv-desde' : 'adv-hasta');
// «Elegir en el mapa» sobre el mapa (#386): solo en Cerca, sin viaje, sin la chincheta abierta, sin escribir y sin ubicación precisa
// ni lugar elegido (sin origen o con la zona aproximada). Con uno de ellos, el camino discreto es la fila de Origen
export const pildoraMapa = ({ o, vista, viaje, chincheta, abierto }) => vista === 'cerca' && !viaje && !chincheta && !abierto && (o.tipo === 'ninguno' || !!o.aproximada);
// El historial bajo la caja (#386): los recientes y, si faltan, las paradas guardadas (★), sin repetir nombre. En reposo 3; escribiendo, más
export const MAX_HISTORIAL_REPOSO = 3, MAX_HISTORIAL = 8;
export function historial(destinos, paradas, max = MAX_HISTORIAL_REPOSO) {
  const vistos = new Set(destinos.map((d) => d.nombre));
  const fav = paradas.filter((p) => Number.isFinite(p.lat) && Number.isFinite(p.lon) && !vistos.has(p.nombre) && vistos.add(p.nombre))
    .map((p) => ({ valor: `${p.lat.toFixed(5)},${p.lon.toFixed(5)}`, nombre: p.nombre, lat: p.lat, lon: p.lon, fav: true }));
  return [...destinos, ...fav].slice(0, max);
}
// Sin conexión no se puede buscar: Origen ofrece los destinos recientes y las paradas guardadas que estén en Gipuzkoa, sin repetir
export function sitiosSinConexion(destinos, paradas) {
  const vistos = new Set();
  return [...destinos.map((d) => ({ nombre: d.nombre, lat: d.lat, lon: d.lon, tipo: 'reciente' })), ...paradas.map((p) => ({ nombre: p.nombre, lat: p.lat, lon: p.lon, tipo: 'parada' }))]
    .filter((s) => enGipuzkoa(s.lat, s.lon) && !vistos.has(s.nombre) && vistos.add(s.nombre)).slice(0, 8);
}
const htmlReciente = (d, i) => `<li><button type="button" class="adv-reciente${d.fav ? ' adv-fav' : ''}" data-i="${i}">${d.fav ? '<span class="adv-estrella" aria-hidden="true">★</span>' : ''}${esc(d.nombre)}</button></li>`;

// `cerca`: elegirLugar, usarGps/tocarUbicacion y nombreLugar; `irADestino(d)` abre el viaje (planifica.js); `replanificar()` lo repite
// con el origen nuevo; `chincheta`: el módulo de frontend-mapa (o null si no está: entonces no se ofrece «Toca el mapa»)
export function crearOrigenDestino({ estado, mapa, cerca, nombreLugar, irADestino, replanificar, hayViaje, cerrarViaje, ponerHoja, chincheta = null, paradasGuardadas = () => [],
  cerrarSugDestino = () => {} }) {
  const $ = (s) => document.querySelector(s);
  const APARTADOS = ['#cerca-nota', '#cerca-fallo', '#cerca-panel', '#cerca-lista', '#cerca-acerca'];
  const panel = $('#panel-cerca'), hasta = $('#adv-hasta'), desde = $('#adv-desde');
  // `escrito`: lo tecleado en Origen sin elegir aún una sugerencia; se queda en el campo hasta que cambie el origen (probador de #361).
  // Mientras está, el origen anterior NO vale (decisión del equipo, vuelta 4 de #361): ningún viaje sale en silencio de un sitio que el campo
  // ya no dice, ni aunque se borre lo escrito. Vuelve a valer al elegir una sugerencia, la chincheta, «Ubicación actual» o el botón de
  // ubicación del mapa cuando ya hay posición precisa (#386; sin ella no, revisor de #361)
  // `campo`: la línea donde se escribe ('desde' o 'hasta'); decide qué lista se ve
  let abierto = false, callar = false, antes = null, eligiendo = null, escrito = null, campo = null;
  const pin = () => chincheta || globalThis.Chincheta || null;
  const abiertoAhora = () => abierto;
  const capa = crearCapaAtras('od', () => cerrar());          // Atrás hace lo mismo que «‹»
  // Con un viaje (#387) la caja va en una línea; tocar un campo la abre a dos para cambiarlo (`editando`, con su propia capa encima de la
  // del panel). Atrás y Escape vuelven a los resultados sin pedir nada; con lo escrito en Origen sin elegir, se repite y lo dice
  const capaEditar = crearCapaAtras('od-editar', () => dejarDeEditar({ cancelar: true }));
  let editando = false;
  function editar() {
    if (editando || !abierto || !hayViaje()) return;
    editando = true; panel.classList.add('editando'); capaEditar.abrir();
  }
  function dejarDeEditar({ cancelar = false, foco = true } = {}) {
    if (!editando) { pintarFijas(); return; }             // al abrir un viaje desde Destino, su fila del mapa se va con la caja plegada
    editando = false; panel.classList.remove('editando'); capaEditar.cerrar();
    busca.cerrar(); cerrarSugDestino(); campo = null; pintarFijas();
    if (cancelar && escrito && hayViaje()) replanificar();          // «Elige desde dónde sales.»: vuelve a Origen
    else if (foco) $('#adv-nota')?.focus?.({ preventScroll: true });
  }
  const pildora = $('#od-mapa');

  const busca = crearBuscaLugar({ input: desde, lista: $('#adv-sug-desde'), recuento: $('#adv-n-desde'),
    sinConexion: () => sitiosSinConexion(leerDestinos(), paradasGuardadas()),
    alElegir: (l) => elegirOrigen({ lat: l.lat, lon: l.lon, nombre: String(l.nombre).slice(0, NOMBRE_MAX), origen: 'busqueda' }) });

  // El origen elegido es el lugar de Cerca (se guarda en el móvil); la lista se rehace detrás, sin mover el foco. Si hay viaje, se repite
  // con el origen nuevo; si no, el siguiente paso es Destino
  function elegirOrigen(l) {
    escrito = null;
    cerca.elegirLugar(l, { foco: false });
    pintarOrigen();
    if (hayViaje()) { dejarDeEditar(); replanificar(); } else enfocar(hasta);
  }
  function pintarOrigen() {
    const o = origenDe(estado);
    if (escrito && escrito.clave === claveOrigen(o)) desde.value = escrito.texto;      // lo escrito no se borra sin avisar
    else { escrito = null; busca.poner(textoOrigen(o, nombreLugar)); }
    pintarFijas();
    pintarPildora();
  }
  // Las dos filas fijas de Origen, solo con su foco: «Ubicación actual» si hay posición precisa y el campo dice otra cosa
  function pintarFijas() {
    $('#adv-fijas').hidden = !abierto || campo !== 'desde';
    $('#adv-yo').hidden = !ubicacionUtil(estado.yo) || desde.value === t('Ubicación actual');
    $('#adv-mapa').hidden = !pin();
    $('#adv-fijas-hasta').hidden = !abierto || campo !== 'hasta' || !pin() || (hayViaje() && !editando);    // #410; con el viaje plegado, no
  }
  function pintarPildora() {
    if (!pildora) return;
    pildora.hidden = !pin() || !pildoraMapa({ o: origenDe(estado), vista: document.body.dataset.vista, viaje: hayViaje(),
      chincheta: !!document.body.classList?.contains('con-chincheta'), abierto });
  }
  // En reposo, el historial bajo la caja; escribiendo, solo con Destino vacío y su foco (una sola lista a la vista, probador de #361)
  function pintarRecientes() {
    const destinos = leerDestinos(), viaje = hayViaje();
    const ver = !viaje && (!abierto || (campo !== 'desde' && !hasta.value.trim()));
    const lista = ver ? historial(destinos, paradasGuardadas(), abierto ? MAX_HISTORIAL : MAX_HISTORIAL_REPOSO) : [];
    const ul = $('#adv-recientes');
    ul.hidden = !lista.length;
    $('#adv-borrar-recientes').hidden = !abierto || !lista.some((d) => !d.fav);
    ul.innerHTML = lista.map(htmlReciente).join('');
    ul.querySelectorAll('.adv-reciente').forEach((b) => b.addEventListener('click', () => {
      const d = lista[Number(b.dataset.i)];
      busca.cerrar();
      hasta.value = d.nombre;
      if (!abierto) abrir({ foco: false });
      pintarRecientes();
      irADestino(d);
    }));
  }
  // Mover el foco a un campo sin que eso vuelva a abrir el panel (el campo de destino lo abre al recibir el foco)
  function enfocar(el) { callar = true; el?.focus?.(); callar = false; }

  // `campo` ('desde' o 'hasta'): la línea tocada, que se queda con el foco; sin ella, focoAlAbrir. `foco: false`: sin mover el foco
  function abrir({ motivo = '', campo: tocado = null, foco = true } = {}) {
    const o = origenDe(estado);
    if (!abierto) {
      abierto = true;
      antes = { clave: claveOrigen(o), scroll: $('#hoja-cuerpo').scrollTop };
      panel.classList.add('od-abierto');
      APARTADOS.forEach((s) => { const el = $(s); if (el) el.inert = true; });
      estado.capaCerca?.remove();                  // las marcas numeradas son de la lista, que no se ve
      $('#adv-cerrar').hidden = false;
      capa.abrir();
      ponerHoja?.('entera');                     // sitio para las sugerencias, también con el teclado abierto
    }
    const id = tocado ? `adv-${tocado}` : focoAlAbrir(o, motivo);
    if (foco) { campo = id === 'adv-desde' ? 'desde' : 'hasta'; editar(); }
    pintarOrigen();
    pintarRecientes();
    if (foco) enfocar($(`#${id}`));
  }
  // Al cerrar vuelve la lista: la misma y en el mismo sitio si el origen no cambió; si cambió, ya está rehecha (y arriba). El foco, al campo
  function cerrar() {
    if (!abierto) return;
    dejarDeEditar({ foco: false });
    if (eligiendo) eligiendo.cancelar?.();
    if (hayViaje()) cerrarViaje();
    abierto = false;
    campo = null;
    capa.cerrar();
    panel.classList.remove('od-abierto');
    APARTADOS.forEach((s) => { const el = $(s); if (el) el.inert = false; });
    $('#adv-cerrar').hidden = true;
    busca.cerrar();
    cerrarSugDestino();
    if (escrito && !escrito.texto.trim()) escrito = null;    // Origen vaciado y panel cerrado: vuelve tu origen (probador de #393, como Google Maps)
    pintarOrigen();
    pintarRecientes();
    if (document.body.dataset.vista === 'cerca') estado.capaCerca?.addTo(mapa);
    ponerHoja?.('reposo');
    const mismo = antes && antes.clave === claveOrigen(origenDe(estado));
    $('#hoja-cuerpo').scrollTop = mismo ? antes.scroll : 0;
    antes = null;
    enfocar(hasta);
  }
  // Una sola lista de sugerencias, la del campo activo (probador de #361). Al volver a un Destino vacío (también tras ✕), los recientes
  hasta.addEventListener('focus', () => {
    busca.cerrar();
    if (!callar && !abierto) return abrir({ campo: 'hasta' });
    if (abierto) campo = 'hasta';
    if (!callar) editar();
    pintarFijas(); pintarRecientes();
  });
  desde.addEventListener('focus', () => {
    cerrarSugDestino();
    if (!callar && !abierto) return abrir({ campo: 'desde' });
    if (abierto) campo = 'desde';
    if (!callar) editar();
    pintarFijas(); pintarRecientes();
  });
  desde.addEventListener('input', () => {
    const o = origenDe(estado), antes = !!escrito;
    escrito = o.tipo !== 'ninguno' && desde.value === textoOrigen(o, nombreLugar) ? null : { texto: desde.value, clave: claveOrigen(o) };
    if (escrito && !antes && hayViaje()) replanificar();          // el viaje de antes ya no vale: «Elige desde dónde sales.»
    pintarFijas();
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
  hasta.addEventListener('click', () => { if (!abierto) abrir({ campo: 'hasta' }); });
  desde.addEventListener('click', () => { if (!abierto) abrir({ campo: 'desde' }); });
  // Escribir otro destino cierra el viaje (y su edición, que suelta el campo): Destino sigue siendo el campo activo, con su «Elegir en el mapa»
  hasta.addEventListener('input', () => { if (abierto) campo = 'hasta'; pintarFijas(); pintarRecientes(); });
  $('#adv-cerrar').addEventListener('click', () => (editando ? dejarDeEditar({ cancelar: true }) : cerrar()));     // «‹» es Atrás
  // Escape cierra el panel; con sugerencias abiertas, primero las sugerencias (las cierra buscalugar.js). Las filas fijas no son sugerencias
  $('#adv').addEventListener('keydown', (e) => {
    if (e.key !== 'Escape' || !abierto) return;
    if ([...document.querySelectorAll('#adv .lugar-lista:not(.adv-fijas)')].some((l) => !l.hidden)) return;
    e.preventDefault();
    if (editando) dejarDeEditar({ cancelar: true }); else cerrar();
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
  // «Ubicación actual» pide como el botón de ubicación del mapa (app.js publica `pedirUbicacion`; #368, un mismo gesto, un mismo camino)
  $('#adv-yo').addEventListener('click', (e) => {
    soltarEscrito();
    if (globalThis.pedirUbicacion) globalThis.pedirUbicacion(e?.currentTarget || $('#adv-yo')); else cerca.tocarUbicacion();
    pintarOrigen();
    if (!hayViaje()) enfocar(hasta);
  });
  // El botón de ubicación del mapa (#386): sin «Usar mi ubicación» entre los campos, es el camino de vuelta a tu posición. Suelta lo escrito
  // solo si ya manda una posición precisa; sin ella (sin permiso, por ejemplo), lo escrito sigue anulando el origen (revisor de #361)
  globalThis.addEventListener?.(EVENTO_PIDE_UBICACION, () => {
    if (origenDe(estado).tipo !== 'gps') return;
    soltarEscrito();
    pintarOrigen();
  });
  // «Elegir en el mapa» (#410; las filas de Origen y de Destino, o la píldora de arriba): la chincheta de frontend-mapa (#355) oculta la hoja
  // mientras se elige y devuelve el foco a quien la abrió. Trae el nombre: la parada a menos de 300 m (origen 'parada') o «Punto del mapa»
  // ('mapa'); fuera de Gipuzkoa no deja confirmar, pero se comprueba igual. Con el teclado, el camino es escribir el sitio. La chincheta sale ya
  // en el centro (#390): para el origen, desde el origen actual. Para el destino, ⌖ solo mueve el mapa (tu posición no es adonde vas)
  function elegirEnMapa(quien, para = 'origen') {
    const o = origenDe(estado), destino = para === 'destino';
    eligiendo = pin()?.elegir({ inicial: destino || o.tipo === 'ninguno' ? null : { lat: o.lat, lon: o.lon }, para,
      alConfirmar: ({ lat, lon, parada, origen, nombre: dice }) => {
        eligiendo = null;
        if (!enGipuzkoa(lat, lon)) { $(destino ? '#adv-n-hasta' : '#adv-n-desde').textContent = t('Garaiz solo cubre Gipuzkoa. Elige un punto dentro.'); pintarPildora(); enfocar(quien); return; }
        if (destino) {
          const d = { valor: `${lat},${lon}`, nombre: String(dice || t('Punto del mapa')).slice(0, NOMBRE_MAX), lat, lon };
          cerrarSugDestino(); hasta.value = d.nombre; pintarRecientes(); irADestino(d);
          return;
        }
        const nombre = origen === 'parada' && parada ? String(parada).slice(0, NOMBRE_MAX) : 'Punto del mapa';
        elegirOrigen({ lat, lon, nombre, origen: origen === 'parada' && parada ? 'parada' : 'mapa' });
      },
      alCancelar: () => { eligiendo = null; pintarPildora(); enfocar(quien); },     // la píldora vuelve antes de recibir el foco
      alUsarUbicacion: destino ? null : () => { eligiendo = null; pintarOrigen(); enfocar(hasta); } }) || null;
  }
  $('#adv-mapa').addEventListener('click', () => elegirEnMapa($('#adv-mapa')));
  $('#adv-mapa-hasta').addEventListener('click', () => elegirEnMapa($('#adv-mapa-hasta'), 'destino'));
  pildora?.addEventListener('click', () => elegirEnMapa(pildora));
  // Las sugerencias, enteras a la vista: si la lista pasa del fondo de la hoja (detrás está la barra de pestañas), la hoja sube lo que falte,
  // sin que el campo salga por arriba (probador de #361: a 390 px solo asomaba una)
  const aLaVista = (lista, campo) => {
    const cuerpo = $('#hoja-cuerpo');
    if (!abierto || lista.hidden || !lista.children?.length || !cuerpo?.getBoundingClientRect) return;
    const fila = campo === hasta && !$('#adv-fijas-hasta').hidden ? $('#adv-fijas-hasta') : lista;      // #410: con su «Elegir en el mapa»
    const c = cuerpo.getBoundingClientRect(), falta = fila.getBoundingClientRect().bottom - c.bottom;
    if (falta > 0) cuerpo.scrollTop += Math.max(0, Math.min(falta, campo.getBoundingClientRect().top - c.top - 8));
  };
  if (typeof globalThis.MutationObserver === 'function') {
    [['#adv-sug-desde', desde], ['#adv-sug-hasta', hasta], ['#adv-fijas-hasta', hasta]].forEach(([sel, campo]) => {
      const lista = $(sel);
      if (lista) new globalThis.MutationObserver(() => aLaVista(lista, campo)).observe(lista, { childList: true, attributes: true, attributeFilter: ['hidden'] });
    });
  }
  // «¿Dónde estás?» (Afinar, «Dinos dónde estás», las fichas): el panel abierto en Origen
  globalThis.addEventListener?.(EVENTO_DONDE, (e) => {
    if (document.body.dataset.vista !== 'cerca') return;      // solo se pide desde Cerca; fuera, quien pide da otra salida
    if (e.detail) e.detail.atendido = true;
    abrir({ motivo: e.detail?.motivo || 'donde' });
  });
  // Llega otro origen (una ubicación nueva tras ⌖, por ejemplo): Origen dice su nombre; lo escrito solo se pierde si el origen cambió de verdad
  // También en reposo: la línea «Desde dónde» siempre se ve (#386)
  globalThis.addEventListener?.(EVENTO_ORIGEN, () => pintarOrigen());
  // #400: otro idioma sin recargar. Origen dice su nombre en la lengua nueva («Ubicación actual» → «Uneko kokapena»; si no, la guarda de
  // #361 lo tomaría por algo escrito y anularía el origen); lo escrito se queda tal cual y el historial se rehace
  globalThis.addEventListener?.('garaiz:idioma', () => { pintarOrigen(); pintarRecientes(); });
  // La píldora sigue a la pestaña, a la chincheta y al viaje; al dejar Cerca escribiendo, Atrás ya no es de este panel (y vuelve al volver)
  if (typeof globalThis.MutationObserver === 'function') {
    new globalThis.MutationObserver(() => {
      if (abierto) (document.body.dataset.vista === 'cerca' ? capa.abrir() : capa.cerrar());
      pintarPildora();
    }).observe(document.body, { attributes: true, attributeFilter: ['data-vista', 'class'] });
    new globalThis.MutationObserver(pintarPildora).observe(panel, { attributes: true, attributeFilter: ['class'] });
  }
  pintarOrigen();
  pintarRecientes();
  return { abrir, cerrar, dejarDeEditar, editando: () => editando, abierto: abiertoAhora, origenAnulado: () => !!escrito, origenParaPedir, ponerChincheta: (c) => { chincheta = c; if (abierto) pintarOrigen(); } };
}
