/* «Tus paradas»: las paradas que guardas con la estrella (en este móvil, sin cuentas) y, arriba en Cerca, lo que falta en
   cada una; sirve también sin ubicación. Lo que se guarda y lo que se lee son funciones puras. Las filas de salida son
   las mismas que las de Cerca (cerca.js, con los datos del viaje en la fila) para que «seguir este bus» (#150) sea
   uno solo en Cerca, la ficha de parada y aquí. */
import { esc, metros, distHaversine } from './util.js';
import { GRUPOS, GLIFO } from './paradas.js';
import { htmlSalidasCerca, minutosAPie } from './cerca.js';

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
// Con tu ubicación, las más cercanas primero (sin ella, en el orden en que las guardaste); estable en empates
export const ordenarPorDistancia = (lista, yo) => (yo ? lista.map((p, i) => [p, i, distHaversine([yo.lat, yo.lon], [p.lat, p.lon])])
  .sort((a, b) => a[2] - b[2] || a[1] - b[1]).map((x) => x[0]) : lista);
export const estaGuardada = (lista, p) => lista.some((x) => x.id === p.id);
// Guarda o quita; con el tope lleno no guarda (la lista vuelve igual)
export function alternarParada(lista, p, max = MAX_PARADAS) {
  if (estaGuardada(lista, p)) return lista.filter((x) => x.id !== p.id);
  return lista.length >= max ? lista : [...lista, paradaGuardada(p)];
}

export const etiquetaEstrella = (guardada) => (guardada ? t('Quitar de tus paradas') : t('Añadir a tus paradas'));
export const htmlEstrella = (p, guardada) => `<button class="estrella-parada" aria-pressed="${guardada}" data-id="${esc(p.id)}" aria-label="${esc(etiquetaEstrella(guardada))}">${guardada ? '★' : '☆'}</button>`;

export const MAX_SALIDAS_TUS = 2;
export const htmlSalidasTus = (d, etiquetaSalida, id) => htmlSalidasCerca(d, etiquetaSalida, id, MAX_SALIDAS_TUS, t('Sin salidas próximas'));
// `cercanas`: la lista de Cerca (con su número y distancia): si la parada está ahí, se pinta aquí con ellos y Cerca la omite
export const htmlTusParadas = (lista, salidas = {}, cercanas = []) => (!lista.length ? '' : `<h2 class="vl-titulo">${t('Tus paradas')}</h2>`
  + lista.map((p, i) => {
    const k = cercanas.findIndex((x) => x.id === p.id), c = cercanas[k];
    const numero = c ? `<span class="cerca-num" aria-hidden="true">${k + 1}</span>` : '';
    const sub = [t(GRUPOS[p.grupo]?.nombre || ''), ...(c?.distancia_m != null ? [metros(c.distancia_m), t('{n} min a pie', { n: minutosAPie(c.distancia_m) })] : [])].map(esc).join(' · ');
    return `<div class="parada-card cerca-tarjeta tus-parada" data-id="${esc(p.id)}">
      <h3><button class="cerca-cab tus-cab" data-i="${i}">${numero}<span class="muestra icono-parada g-${esc(p.grupo)} t-${esc(p.tipo)}"><span class="ip">${GLIFO[p.tipo] || GLIFO.bus}</span></span>
        <span>${esc(p.tipo === 'tren' ? t('Estación {n}', { n: p.nombre }) : p.nombre)}<small class="nombre">${sub}</small></span></button>
        ${htmlEstrella(p, true)}</h3>
      <ul class="llegadas" id="tus-salidas-${i}">${salidas[p.id] || `<li class="sin-pasos">${t('Cargando…')}</li>`}</ul></div>`;
  }).join(''));

export function crearTusParadas({ estado, paradas, avisoBreve, etiquetaSalida, refrescoMs, almacen = localStorage, alSalidas }) {
  const $ = (s) => document.querySelector(s);
  let guardadas = [];
  try { guardadas = paradasValidas(JSON.parse(almacen.getItem(CLAVE_PARADAS))); } catch { /* sin guardadas */ }
  const html = {};            // lo último que llegó de cada parada: al repintar no vuelve a «Cargando…»
  let ronda = 0;
  let orden = [];             // las guardadas como están pintadas (por distancia si hay ubicación): el índice es el de sus ids en pantalla

  const esGuardada = (p) => estaGuardada(guardadas, p);
  function alternar(p) {
    const nuevas = alternarParada(guardadas, p);
    if (nuevas === guardadas) { avisoBreve(t('Máximo {n} paradas guardadas', { n: MAX_PARADAS })); return false; }
    try { almacen.setItem(CLAVE_PARADAS, JSON.stringify(nuevas)); } catch {
      sincronizar();            // Safari privado o sin espacio: no se guarda y las estrellas dicen lo que hay de verdad
      avisoBreve(t('No se pudo guardar la parada en este móvil'));
      return false;
    }
    guardadas = nuevas;
    pintar();
    sincronizar();
    return true;
  }

  async function cargarSalidas() {
    const mia = ++ronda;
    orden.forEach(async (p, i) => {
      try {
        const d = await paradas.salidasDe(p);
        html[p.id] = htmlSalidasTus(d, etiquetaSalida, p.id);
        alSalidas?.(p.id, d);
      } catch { html[p.id] ||= `<li class="sin-pasos">${t('Sin datos ahora')}</li>`; }
      const ul = $(`#tus-salidas-${i}`);
      if (mia === ronda && ul && ul.closest('.tus-parada')?.dataset.id === p.id) ul.innerHTML = html[p.id];
    });
  }

  function pintar() {
    const caja = $('#cerca-tus');
    if (!caja) return;
    caja.hidden = !guardadas.length;
    orden = ordenarPorDistancia(guardadas, estado.yo);
    caja.innerHTML = htmlTusParadas(orden, html, estado.cerca?.paradas || []);
    caja.querySelectorAll('.tus-cab').forEach((b) => b.addEventListener('click', () => paradas.abrirParadaDe(orden[b.dataset.i])));
    caja.querySelectorAll('.estrella-parada').forEach((b) => b.addEventListener('click', () => alternar(guardadas.find((p) => p.id === b.dataset.id))));
    if (guardadas.length) cargarSalidas();
  }

  // Con la pestaña Cerca abierta se refrescan solas (con o sin ubicación)
  setInterval(() => { if (guardadas.length && document.body.dataset.vista === 'cerca') cargarSalidas(); }, refrescoMs);

  // Todas las estrellas de esa parada que haya en pantalla (tarjeta, Cerca, Tus paradas) dicen lo mismo
  function sincronizar() {
    document.querySelectorAll('.estrella-parada').forEach((b) => {
      const g = guardadas.some((x) => x.id === b.dataset.id);
      b.setAttribute('aria-pressed', g);
      b.setAttribute('aria-label', etiquetaEstrella(g));
      b.textContent = g ? '★' : '☆';
    });
    // Una guardada que también está cerca se pinta solo arriba (con su número); la lista de Cerca no se renumera
    document.querySelectorAll('#cerca-lista .cerca-tarjeta').forEach((el) => { el.hidden = guardadas.some((x) => x.id === el.dataset.id); });
  }
  // La estrella de la cabecera de una tarjeta de parada (hoja, ventana o Cerca); no abre ni mueve nada más
  function ponerEstrella(raiz, p) {
    const h3 = raiz?.querySelector('.parada-card h3') || raiz?.querySelector('h3');
    if (!h3 || !p?.nombre || h3.querySelector('.estrella-parada')) return;     // sin nombre no se podría volver a leer
    h3.insertAdjacentHTML('beforeend', htmlEstrella(p, esGuardada(p)));
    h3.querySelector('.estrella-parada').addEventListener('click', (e) => { e.stopPropagation(); alternar(p); });
  }
  return { pintar, alternar, esGuardada, ponerEstrella, lista: () => guardadas };
}
