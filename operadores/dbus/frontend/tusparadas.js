/* «Tus paradas»: las paradas que guardas con la estrella (en este móvil, sin cuentas) y, arriba en Cerca, lo que falta en
   cada una; sirve también sin ubicación. Lo que se guarda y lo que se lee son funciones puras. Las filas de salida son
   las mismas que las de Cerca (cerca.js, con los datos del viaje en la fila) para que «seguir este bus» (#150) sea
   uno solo en Cerca, la ficha de parada y aquí. */
import { esc } from './util.js';
import { GRUPOS, GLIFO } from './paradas.js';
import { htmlSalidasCerca } from './cerca.js';

export const MAX_PARADAS = 8;
export const CLAVE_PARADAS = 'plataforma.paradas';

export const paradaGuardada = (p) => ({ id: p.id, nombre: p.nombre, grupo: p.grupo, tipo: p.tipo || 'bus', lat: p.lat, lon: p.lon,
  ...(Array.isArray(p.ids) && p.ids.length > 1 ? { ids: p.ids.filter((x) => typeof x === 'string') } : {}) });
// Lo que hay en el móvil puede venir de otra versión o estar roto: solo se aceptan paradas completas, sin repetir
export function paradasValidas(crudo) {
  if (!Array.isArray(crudo)) return [];
  const vistas = new Set();
  return crudo.filter((p) => p && typeof p.id === 'string' && typeof p.nombre === 'string' && typeof p.grupo === 'string'
    && Number.isFinite(p.lat) && Number.isFinite(p.lon) && !vistas.has(p.id) && vistas.add(p.id)).slice(0, MAX_PARADAS).map(paradaGuardada);
}
export const estaGuardada = (lista, p) => lista.some((x) => x.id === p.id);
// Guarda o quita; con el tope lleno no guarda (la lista vuelve igual)
export function alternarParada(lista, p, max = MAX_PARADAS) {
  if (estaGuardada(lista, p)) return lista.filter((x) => x.id !== p.id);
  return lista.length >= max ? lista : [...lista, paradaGuardada(p)];
}

export const etiquetaEstrella = (nombre, guardada) => (guardada ? t('Quitar de tus paradas: {n}', { n: nombre }) : t('Guardar en tus paradas: {n}', { n: nombre }));
export const htmlEstrella = (p, guardada) => `<button class="estrella-parada" aria-pressed="${guardada}" data-id="${esc(p.id)}" data-nombre="${esc(p.nombre)}" aria-label="${esc(etiquetaEstrella(p.nombre, guardada))}">${guardada ? '★' : '☆'}</button>`;

export const htmlTusParadas = (lista, salidas = {}) => (!lista.length ? '' : `<h2 class="vl-titulo">${t('Tus paradas')}</h2>`
  + lista.map((p, i) => `<div class="parada-card cerca-tarjeta tus-parada" data-id="${esc(p.id)}">
      <h3><button class="cerca-cab tus-cab" data-i="${i}"><span class="muestra icono-parada g-${esc(p.grupo)} t-${esc(p.tipo)}"><span class="ip">${GLIFO[p.tipo] || GLIFO.bus}</span></span>
        <span>${esc(p.tipo === 'tren' ? t('Estación {n}', { n: p.nombre }) : p.nombre)}<small class="nombre">${esc(t(GRUPOS[p.grupo]?.nombre || ''))}</small></span></button>
        ${htmlEstrella(p, true)}</h3>
      <ul class="llegadas" id="tus-salidas-${i}">${salidas[p.id] || `<li class="sin-pasos">${t('Cargando…')}</li>`}</ul></div>`).join(''));

export function crearTusParadas({ estado, paradas, avisoBreve, etiquetaSalida, refrescoMs, almacen = localStorage }) {
  const $ = (s) => document.querySelector(s);
  let guardadas = [];
  try { guardadas = paradasValidas(JSON.parse(almacen.getItem(CLAVE_PARADAS))); } catch { /* sin guardadas */ }
  const html = {};            // lo último que llegó de cada parada: al repintar no vuelve a «Cargando…»
  let ronda = 0;

  const esGuardada = (p) => estaGuardada(guardadas, p);
  function alternar(p) {
    const nuevas = alternarParada(guardadas, p);
    if (nuevas === guardadas) { avisoBreve(t('Máximo {n} paradas guardadas', { n: MAX_PARADAS })); return false; }
    guardadas = nuevas;
    almacen.setItem(CLAVE_PARADAS, JSON.stringify(guardadas));
    pintar();
    sincronizar();
    return true;
  }

  async function cargarSalidas() {
    const mia = ++ronda;
    guardadas.forEach(async (p, i) => {
      try {
        const d = await paradas.salidasDe(p);
        html[p.id] = htmlSalidasCerca(d, etiquetaSalida, p.id);
      } catch { html[p.id] ||= `<li class="sin-pasos">${t('Sin datos ahora')}</li>`; }
      const ul = $(`#tus-salidas-${i}`);
      if (mia === ronda && ul && ul.closest('.tus-parada')?.dataset.id === p.id) ul.innerHTML = html[p.id];
    });
  }

  function pintar() {
    const caja = $('#cerca-tus');
    if (!caja) return;
    caja.hidden = !guardadas.length;
    caja.innerHTML = htmlTusParadas(guardadas, html);
    caja.querySelectorAll('.tus-cab').forEach((b) => b.addEventListener('click', () => paradas.abrirParadaDe(guardadas[b.dataset.i])));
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
      b.setAttribute('aria-label', etiquetaEstrella(b.dataset.nombre, g));
      b.textContent = g ? '★' : '☆';
    });
  }
  // La estrella de la cabecera de una tarjeta de parada (hoja, ventana o Cerca); no abre ni mueve nada más
  function ponerEstrella(raiz, p) {
    const h3 = raiz?.querySelector('.parada-card h3') || raiz?.querySelector('h3');
    if (!h3 || !p || h3.querySelector('.estrella-parada')) return;
    h3.insertAdjacentHTML('beforeend', htmlEstrella(p, esGuardada(p)));
    h3.querySelector('.estrella-parada').addEventListener('click', (e) => { e.stopPropagation(); alternar(p); });
  }
  return { pintar, alternar, esGuardada, ponerEstrella, lista: () => guardadas };
}
