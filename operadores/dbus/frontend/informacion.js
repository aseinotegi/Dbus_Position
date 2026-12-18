/* Información e idioma: cuarta pestaña de la barra (también desde los créditos); «ES ▾» en la cabecera, y la fila de idiomas
   en la bienvenida e Información, cambian el idioma. `traducirPagina`, `cambiarIdioma` e `idioma` los publica i18n.js (script clásico, cargado antes). */
import { aplicarMarca } from './marca.js';

export function iniciarInformacion({ abrirVista }) {
  const $ = (s) => document.querySelector(s);
  traducirPagina();
  aplicarMarca(document, t);
  $('#info-volver').onclick = () => abrirVista('mapa');
  iniciarPrecision(abrirVista);
  // Texto grande: se guarda en el móvil y se aplica antes de pintar (la clase va en <html> y la pone i18n.js al cargar)
  $('#texto-grande').setAttribute('aria-pressed', String(document.documentElement.classList.contains('grande')));
  $('#texto-grande').addEventListener('click', () => {
    const grande = document.documentElement.classList.toggle('grande');
    localStorage.setItem('plataforma.textoGrande', grande ? 'si' : 'no');
    $('#texto-grande').setAttribute('aria-pressed', String(grande));
  });
  // Idioma: «ES ▾» en la cabecera (menú) y una fila visible en la bienvenida e Información. Elegir guarda y recarga.
  $('#idioma-codigo').textContent = idioma.toUpperCase();
  const boton = $('#btn-idioma'), menu = $('#menu-idioma');
  boton.setAttribute('aria-label', `Hizkuntza / Idioma / Language: ${IDIOMAS[idioma]}`);
  document.querySelectorAll('button[data-idioma]').forEach((b) => {
    if (b.dataset.idioma === idioma) b.setAttribute('aria-current', 'true');
    b.addEventListener('click', () => cambiarIdioma(b.dataset.idioma));
  });
  const cerrar = (devolverFoco) => {
    const dentro = menu.contains(document.activeElement);
    menu.hidden = true; boton.setAttribute('aria-expanded', 'false');
    if (devolverFoco || dentro) boton.focus();
  };
  boton.addEventListener('click', (e) => {
    e.stopPropagation();
    if (!menu.hidden) return cerrar(true);
    menu.hidden = false; boton.setAttribute('aria-expanded', 'true');
    menu.querySelector('[aria-current="true"]')?.focus();
  });
  document.addEventListener('keydown', (e) => { if (e.key === 'Escape' && !menu.hidden) cerrar(true); });
  // Tocar fuera solo cierra (como el menú de transportes): no abre lo que haya debajo, y así nunca hay dos menús abiertos
  document.addEventListener('click', (e) => {
    if (menu.hidden || e.target.closest('#menu-idioma, #btn-idioma')) return;
    cerrar(false); e.preventDefault(); e.stopPropagation();
  }, true);
}

/* #316: «Cómo de bien acertamos». La cifra vigente del evaluador, su definición, el método, la fecha y cuántas llegadas se midieron,
   con el documento que la respalda. Sin datos válidos la sección se queda oculta: nunca se enseña una cifra que no esté medida.
   ?info=precision abre Información en ella (enlace propio, para compartir). */
export const PRECISION_URL = 'precision.json';
const REPOSITORIO = 'https://github.com/aseinotegi/Dbus_Position/blob/main/';
const LENGUAS = ['es', 'eu', 'en'];
const enLengua = (v, lengua) => (typeof v === 'string' ? v : v && typeof v === 'object' ? v[lengua] || v.es || '' : '');
const textoValido = (v) => LENGUAS.every((l) => typeof v?.[l] === 'string' && v[l].trim());

// Lo que se puede enseñar, o null si falta algo: cada cifra con nombre, valor finito y unidad; definición y método en las tres
// lenguas; fecha de calendario; llegadas, un entero positivo; fuente, una ruta del repositorio (sin «..») o una dirección https
export function validarPrecision(d) {
  if (!d || typeof d !== 'object' || !Array.isArray(d.cifras) || !d.cifras.length) return null;
  const cifras = d.cifras.every((c) => c && (typeof c.nombre === 'string' || textoValido(c.nombre)) && Number.isFinite(c.valor) && typeof c.unidad === 'string');
  const fecha = typeof d.fecha === 'string' && /^\d{4}-\d{2}-\d{2}/.test(d.fecha) && !Number.isNaN(Date.parse(d.fecha.slice(0, 10)));
  const fuente = typeof d.fuente === 'string' && (/^https:\/\/\S+$/.test(d.fuente) || (/^[\w./-]+$/.test(d.fuente) && !d.fuente.includes('..') && !d.fuente.startsWith('/')));
  if (!cifras || !textoValido(d.definicion) || !textoValido(d.metodo) || !fecha || !Number.isInteger(d.llegadas) || d.llegadas <= 0 || !fuente) return null;
  return d;
}

// Euskera a mano: Chromium no trae los datos de Intl para «eu» (daba «2026 M12 18» y «12,345»). Mismo formato que CLDR
const HILABETEAK = ['urtarrilaren', 'otsailaren', 'martxoaren', 'apirilaren', 'maiatzaren', 'ekainaren', 'uztailaren', 'abuztuaren',
  'irailaren', 'urriaren', 'azaroaren', 'abenduaren'];
// Los textos ya formateados en `lengua` (números y fecha con Intl; el euskera, con los separadores del castellano, que son los suyos)
export function textosPrecision(d, lengua) {
  const num = (n) => new Intl.NumberFormat(lengua === 'eu' ? 'es' : lengua).format(n);
  const [a, m, dia] = d.fecha.slice(0, 10).split('-').map(Number);
  const fecha = lengua === 'eu' ? `${a}(e)ko ${HILABETEAK[m - 1]} ${dia}(a)`
    : new Intl.DateTimeFormat(lengua, { day: 'numeric', month: 'long', year: 'numeric', timeZone: 'UTC' }).format(Date.UTC(a, m - 1, dia));
  return {
    cifras: d.cifras.map((c) => ({ valor: `${num(c.valor)}${c.unidad ? `\u00a0${c.unidad}` : ''}`, nombre: enLengua(c.nombre, lengua) })),
    definicion: d.definicion[lengua], metodo: d.metodo[lengua], llegadas: num(d.llegadas),
    fecha,
    fuente: d.fuente.startsWith('https://') ? d.fuente : REPOSITORIO + d.fuente,
  };
}

function irAPrecision() {
  const h = document.querySelector('#info-precision-titulo');
  h?.scrollIntoView({ block: 'start' });
  h?.focus({ preventScroll: true });
}

// Se pide al abrir Información por primera vez (o al llegar con ?info=precision), no al arrancar la app
function iniciarPrecision(abrirVista) {
  const vista = document.querySelector('#vista-info');
  if (new URLSearchParams(globalThis.location?.search || '').get('info') === 'precision') {
    abrirVista('info');                                     // en el acto; la sección, en cuanto llegue la cifra
    return cargarPrecision().then((hay) => { if (hay && !vista?.hidden) irAPrecision(); });
  }
  if (!vista || !globalThis.MutationObserver) return cargarPrecision();
  const obs = new MutationObserver(() => { if (!vista.hidden) { obs.disconnect(); cargarPrecision(); } });
  obs.observe(vista, { attributes: true, attributeFilter: ['hidden'] });
}

// Devuelve si hay cifra que enseñar
async function cargarPrecision() {
  let d = null;
  try {
    const r = await fetch(PRECISION_URL, { cache: 'no-cache' });
    if (r.ok) d = validarPrecision(await r.json());
  } catch { d = null; }
  const seccion = document.querySelector('#info-precision');
  if (d && seccion) {
    const x = textosPrecision(d, idioma);
    const lista = document.querySelector('#precision-cifras');
    lista.replaceChildren(...x.cifras.map((c) => {
      const li = document.createElement('li'), b = document.createElement('b');
      b.textContent = c.valor;
      li.append(b, ` ${c.nombre}`);
      return li;
    }));
    for (const k of ['definicion', 'metodo', 'fecha', 'llegadas']) seccion.querySelectorAll(`[data-precision="${k}"]`).forEach((e) => { e.textContent = x[k]; });
    document.querySelector('#precision-fuente').href = x.fuente;
    seccion.hidden = false;
  }
  return !!(d && seccion);
}
