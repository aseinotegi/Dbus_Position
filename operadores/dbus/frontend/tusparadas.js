/* «Tus paradas»: las paradas que guardas con la estrella (en este dispositivo, sin cuentas) y, en la pestaña Favoritos, lo que
   falta en cada una, en el orden en que las guardaste; sirve también sin ubicación. Lo que se guarda y lo que se lee son
   funciones puras. Las filas de salida son las mismas que las de Cerca (cerca.js, con los datos del viaje en la fila) para
   que «seguir este bus» (#150) sea uno solo en Cerca, la ficha de parada y aquí. Las salidas solo se piden con Favoritos
   abierto (o mientras sigues un viaje que saliste de aquí). */
import { esc, metros, distHaversine } from './util.js';
import { GRUPOS, GLIFO } from './paradas.js';
import { htmlSalidasCerca, minutosAPie, ponerSalidas } from './cerca.js';
import { quitarElemento, restaurarElemento } from './favoritas.js';
import { htmlNotaVacia, enfocarTrasQuitar } from './favoritos.js';
import { avisosDeParada, lineasDeParada, htmlVigenciaTus } from './salidas.js';

export const MAX_PARADAS = 8;
export const CLAVE_PARADAS = 'plataforma.paradas';

export const paradaGuardada = (p) => ({ id: p.id, nombre: p.nombre, grupo: p.grupo, tipo: p.tipo || 'bus', lat: p.lat, lon: p.lon,
  ...(Array.isArray(p.ids) && p.ids.length > 1 ? { ids: p.ids.filter((x) => typeof x === 'string') } : {}) });
// Lo que hay en el móvil puede venir de otra versión o estar roto: solo se aceptan paradas completas, sin repetir.
// Sin tope al leer (el de 8 se aplica al añadir): lo guardado nunca se recorta
export function paradasValidas(crudo) {
  if (!Array.isArray(crudo)) return [];
  const vistas = new Set();
  return crudo.filter((p) => p && typeof p.id === 'string' && typeof p.nombre === 'string' && typeof p.grupo === 'string'
    && Number.isFinite(p.lat) && Number.isFinite(p.lon) && !vistas.has(p.id) && vistas.add(p.id)).map(paradaGuardada);
}
export const estaGuardada = (lista, p) => lista.some((x) => x.id === p.id);
// Guarda o quita; con el tope lleno no guarda (la lista vuelve igual)
export function alternarParada(lista, p, max = MAX_PARADAS) {
  if (estaGuardada(lista, p)) return lista.filter((x) => x.id !== p.id);
  return lista.length >= max ? lista : [...lista, paradaGuardada(p)];
}

export const etiquetaEstrella = (guardada) => (guardada ? t('Quitar de tus paradas') : t('Añadir a tus paradas'));
export const htmlEstrella = (p, guardada) => `<button class="estrella-parada" aria-pressed="${guardada}" data-id="${esc(p.id)}" aria-label="${esc(etiquetaEstrella(guardada))}">${guardada ? '★' : '☆'}</button>`;

export const MAX_SALIDAS_TUS = 2;
// `origen`: la vista a la que vuelve «seguir este bus» al cerrarse (Favoritos)
export const htmlSalidasTus = (d, etiquetaSalida, id, origen = '') => htmlSalidasCerca(d, etiquetaSalida, id, MAX_SALIDAS_TUS, t('Sin salidas próximas'), origen);
// Con tu ubicación (`yo`), cada una dice a cuánto está; sin ella, solo de qué transporte es. Siempre en el orden en que las guardaste
export const htmlTusParadas = (lista, salidas = {}, yo = null) => (!lista.length ? '' : `<h2 class="vl-titulo">${t('Tus paradas')}</h2>`
  + lista.map((p, i) => {
    const m = yo ? Math.round(distHaversine([yo.lat, yo.lon], [p.lat, p.lon])) : null;
    const sub = [t(GRUPOS[p.grupo]?.nombre || ''), ...(m != null ? [metros(m), ...(m <= 1500 ? [t('{n} min a pie', { n: minutosAPie(m) })] : [])] : [])].map(esc).join(' · ');
    return `<div class="parada-card cerca-tarjeta tus-parada" data-id="${esc(p.id)}">
      <h3><button class="cerca-cab tus-cab" data-i="${i}"><span class="muestra icono-parada g-${esc(p.grupo)} t-${esc(p.tipo)}"><span class="ip">${GLIFO[p.tipo] || GLIFO.bus}</span></span>
        <span>${esc(p.tipo === 'tren' ? t('Estación {n}', { n: p.nombre }) : p.nombre)}<small class="nombre">${sub}</small></span></button>
        ${htmlEstrella(p, true)}</h3>
      <ul class="llegadas" id="tus-salidas-${i}">${salidas[p.id] || `<li class="sin-pasos">${t('Cargando…')}</li>`}</ul></div>`;
  }).join(''));

// `abrirVista`: para ir al mapa al tocar una parada guardada; `avisar`: el aviso con «Deshacer»; `alCambiar`: repinta Favoritos entera;
// `hayLineas`: si tienes líneas guardadas (sin paradas, la lista dice qué tocar para tenerlas)
export function crearTusParadas({ estado, paradas, avisoBreve, etiquetaSalida, refrescoMs, almacen = localStorage, alSalidas, abrirVista, avisar, alCambiar, hayLineas }) {
  const $ = (s) => document.querySelector(s);
  let guardadas = [];
  try { guardadas = paradasValidas(JSON.parse(almacen.getItem(CLAVE_PARADAS))); } catch { /* sin guardadas */ }
  const html = {};            // lo último que llegó de cada parada: al repintar no vuelve a «Cargando…»
  let ronda = 0;
  let orden = [];             // las guardadas como están pintadas: el índice es el de sus ids en pantalla

  const esGuardada = (p) => estaGuardada(guardadas, p);
  const repintar = (opciones) => (alCambiar ? alCambiar(opciones) : pintar(opciones?.pedir));
  // Escribe la lista; si el móvil no deja (Safari privado, sin espacio), no cambia nada y las estrellas dicen lo que hay de verdad
  function guardar(nuevas) {
    try { almacen.setItem(CLAVE_PARADAS, JSON.stringify(nuevas)); } catch {
      sincronizar();
      avisoBreve(t('No se pudo guardar la parada en este dispositivo'));
      return false;
    }
    guardadas = nuevas;
    return true;
  }
  function alternar(p) {
    const nuevas = alternarParada(guardadas, p);
    if (nuevas === guardadas) { avisoBreve(t('Máximo {n} paradas guardadas', { n: MAX_PARADAS })); return false; }
    if (!guardar(nuevas)) return false;
    repintar();
    sincronizar();
    return true;
  }
  // La ★ de Favoritos quita la parada y deja deshacer (solo la última): vuelve a su posición. El foco pasa a la fila que ocupa su lugar
  function quitarConDeshacer(p) {
    const { lista, quitado } = quitarElemento(guardadas, guardadas.findIndex((x) => x.id === p.id));
    if (!quitado || !guardar(lista)) return false;
    repintar({ solo: 'paradas', pedir: false });
    sincronizar();
    enfocarTrasQuitar([...document.querySelectorAll('#fav-paradas .estrella-parada')], quitado.indice, 'fav-paradas');
    avisar?.(t('Parada quitada'), { texto: t('Deshacer'), alPulsar: () => {
      const nueva = restaurarElemento(guardadas, quitado, (a, b) => a.id === b.id);
      if (nueva !== guardadas && guardar(nueva)) { repintar({ solo: 'paradas', pedir: false }); sincronizar(); }
    } });
    return true;
  }

  async function pedirSalidas(p, i, mia) {
    try {
      const d = await paradas.salidasDe(p);
      // #520: el aviso de horarios sin publicar, encima de las salidas (también sin ninguna)
      html[p.id] = htmlVigenciaTus(avisosDeParada(estado.avisos || [], p.ids || [p.id], lineasDeParada(d))) + htmlSalidasTus(d, etiquetaSalida, p.id, 'favoritos');
      alSalidas?.(p.id, d);
    } catch { html[p.id] ||= `<li class="sin-pasos">${t('Sin datos ahora')}</li>`; }
    const ul = $(`#tus-salidas-${i}`);
    if (mia === ronda && ul && ul.closest('.tus-parada')?.dataset.id === p.id) ponerSalidas(ul, html[p.id]);
  }

  function cargarSalidas() {
    const mia = ++ronda;
    orden.forEach((p, i) => pedirSalidas(p, i, mia));
  }

  // Salidas de las paradas que aún no tienen ninguna (la que vuelve con «Deshacer» conserva las suyas)
  function cargarFaltan() { orden.forEach((p, i) => { if (!html[p.id]) pedirSalidas(p, i, ronda); }); }

  // `pedir: false`: solo dibuja lo que hay (quitar y deshacer no vuelven a pedir lo de las demás paradas)
  function pintar(pedir = true) {
    const caja = $('#fav-paradas');
    if (!caja || document.body.dataset.vista !== 'favoritos') return;
    orden = [...guardadas];
    caja.innerHTML = orden.length ? htmlTusParadas(orden, html, estado.yo)
      : hayLineas?.() ? htmlNotaVacia(t('Tus paradas'), t('Pulsa la ★ en una parada para tenerla aquí.')) : '';
    // Tocar el nombre: al mapa, con su ficha (Favoritos cubre el mapa)
    caja.querySelectorAll('.tus-cab').forEach((b) => b.addEventListener('click', () => { abrirVista?.('mapa'); paradas.abrirParadaDe(orden[b.dataset.i]); }));
    caja.querySelectorAll('.estrella-parada').forEach((b) => b.addEventListener('click', () => quitarConDeshacer(guardadas.find((p) => p.id === b.dataset.id))));
    if (guardadas.length) (pedir ? cargarSalidas() : cargarFaltan());
  }

  // Solo con Favoritos abierto se refrescan solas; mientras sigues un viaje que empezaste ahí, solo la parada que sigues (la píldora y «ya ha pasado» lo necesitan)
  setInterval(() => {
    if (document.body.dataset.vista === 'favoritos') { if (guardadas.length) cargarSalidas(); return; }
    const sg = estado.seguido;
    const p = sg?.origen === 'favoritos' && guardadas.find((x) => x.id === sg.parada || x.ids?.includes(sg.parada));
    if (p) pedirSalidas(p, -1, ronda);
  }, refrescoMs);

  // Todas las estrellas de esa parada que haya en pantalla (tarjeta, Cerca, Favoritos) dicen lo mismo
  function sincronizar() {
    document.querySelectorAll('.estrella-parada').forEach((b) => {
      const g = guardadas.some((x) => x.id === b.dataset.id);
      b.setAttribute('aria-pressed', g);
      b.setAttribute('aria-label', etiquetaEstrella(g));
      b.textContent = g ? '★' : '☆';
    });
  }
  // La estrella de la cabecera de una tarjeta de parada (hoja, ventana o Cerca); no abre ni mueve nada más
  function ponerEstrella(raiz, p) {
    const h3 = raiz?.querySelector('.parada-card h3') || raiz?.querySelector('h3');
    if (!h3 || !p?.nombre || h3.querySelector('.estrella-parada')) return;     // sin nombre no se podría volver a leer
    h3.insertAdjacentHTML('beforeend', htmlEstrella(p, esGuardada(p)));
    h3.querySelector('.estrella-parada').addEventListener('click', (e) => { e.stopPropagation(); alternar(p); });
  }
  return { pintar, alternar, quitarConDeshacer, esGuardada, ponerEstrella, lista: () => guardadas };
}
