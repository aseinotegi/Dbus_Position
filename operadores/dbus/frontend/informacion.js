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
  const boton = $('#btn-idioma'), menu = $('#menu-idioma');
  // El idioma vigente: al arrancar y al cambiarlo, que ya no recarga (#400)
  const marcarIdioma = () => {
    $('#idioma-codigo').textContent = idioma.toUpperCase();
    boton.setAttribute('aria-label', `Hizkuntza / Idioma / Language: ${IDIOMAS[idioma]}`);
    document.querySelectorAll('button[data-idioma]').forEach((b) => (b.dataset.idioma === idioma ? b.setAttribute('aria-current', 'true') : b.removeAttribute?.('aria-current')));
  };
  marcarIdioma();
  document.querySelectorAll('button[data-idioma]').forEach((b) => b.addEventListener('click', () => { cambiarIdioma(b.dataset.idioma); if (!menu.hidden) cerrar(true); }));
  globalThis.addEventListener?.('garaiz:idioma', () => { marcarIdioma(); aplicarMarca(document, t); });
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

/* #316: «Cómo de bien acertamos». La cifra vigente del evaluador (docs/modelos/experimentos/precision-publica.json, copiado aquí byte a
   byte: docs/ no se sirve), con su definición, el método, el contexto, la tabla por antelación, el periodo, la fecha, los recuentos
   y el documento que la respalda. Los valores vienen en bruto: el formato es de aquí. Sin datos válidos la sección se queda oculta:
   nunca se enseña una cifra que no esté medida. ?info=precision abre Información en ella (enlace propio, para compartir). */
export const PRECISION_URL = 'precision-publica.json';
const LENGUAS = ['es', 'eu', 'en'];
const PRINCIPALES = ['dentro_1min_pc', 'dentro_2min_pc', 'error_mediano_s', 'error_p90_s'];
const COLUMNAS = ['dentro_1min_pc', 'dentro_2min_pc', 'error_mediano_s'];          // la tabla por antelación, limpia a 360 px
const FUENTE_OK = /^https:\/\/github\.com\/aseinotegi\/Dbus_Position\/blob\/main\/[\w./-]+$/;
const textoValido = (v) => LENGUAS.every((l) => typeof v?.[l] === 'string' && v[l].trim());
const positivo = (n) => Number.isInteger(n) && n > 0;

// Lo que se puede enseñar, o null si falta algo (versión 1). La tabla por antelación es opcional: rota, no se enseña
export function validarPrecision(d) {
  if (!d || typeof d !== 'object' || d.version !== 1 || !Array.isArray(d.cifras)) return null;
  const cifras = d.cifras.every((c) => c && typeof c.id === 'string' && Number.isFinite(c.valor) && ['s', '%'].includes(c.unidad)
    && textoValido(c.etiqueta) && textoValido(c.definicion));
  const porId = new Map(d.cifras.map((c) => [c.id, c]));
  const fecha = typeof d.fecha_medicion === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(d.fecha_medicion) && !Number.isNaN(Date.parse(d.fecha_medicion));
  if (!cifras || !PRINCIPALES.every((k) => porId.has(k)) || !fecha || !textoValido(d.periodo) || !positivo(d.previsiones_aprox)
    || !positivo(d.llegadas_aprox) || !['definicion', 'metodo', 'contexto'].every((k) => textoValido(d.textos?.[k]))
    || typeof d.fuente?.url !== 'string' || !FUENTE_OK.test(d.fuente.url) || d.fuente.url.includes('..')) return null;
  const tabla = Array.isArray(d.por_antelacion) && d.por_antelacion.length && d.por_antelacion.every((f) => f
    && Number.isFinite(f.desde_min) && Number.isFinite(f.hasta_min) && f.hasta_min > f.desde_min && COLUMNAS.every((k) => Number.isFinite(f[k])));
  return { ...d, por_antelacion: tabla ? d.por_antelacion : [] };
}

// Euskera a mano: Chromium no trae los datos de Intl para «eu» (daba «2026 M12 18» y «12,345»). Mismo formato que CLDR; sus
// separadores son los del castellano, y el % va delante («% 57,3», como en los textos del evaluador)
const HILABETEAK = ['urtarrilaren', 'otsailaren', 'martxoaren', 'apirilaren', 'maiatzaren', 'ekainaren', 'uztailaren', 'abuztuaren',
  'irailaren', 'urriaren', 'azaroaren', 'abenduaren'];
// Euskera (pendiente de revisión humana, B6): «2026ko», pero «-eko» tras bat, bost y hamar (2021eko, 2025eko, 2030eko); vale
// para 2001–2099, los años en que se publica la medición
const urteKo = (a) => { const n = a % 100; return (n % 10 === 1 && n !== 11) || n % 10 === 5 || [10, 30, 50, 70, 90].includes(n) ? 'eko' : 'ko'; };
export function formatoPrecision(lengua) {
  const nf = (n, dec) => new Intl.NumberFormat(lengua === 'eu' ? 'es' : lengua, { maximumFractionDigits: dec, useGrouping: true }).format(n);
  const pc = (v) => (lengua === 'eu' ? `% ${nf(v, 1)}` : lengua === 'en' ? `${nf(v, 1)}%` : `${nf(v, 1)} %`);
  // Segundos: 49,5 → «50 s»; 165 → «2 min 45 s»; 180 → «3 min» (igual en las tres lenguas)
  const seg = (v) => { const t = Math.round(v), m = Math.floor(t / 60), r = t % 60;
    return m ? `${m} min${r ? ` ${r} s` : ''}` : `${t} s`; };
  return {
    valor: (c) => (c.unidad === '%' ? pc(c.valor) : seg(c.valor)),
    num: (n) => nf(n, 0), pc, seg,
    fecha: (iso) => { const [a, m, dia] = iso.split('-').map(Number);
      return lengua === 'eu' ? `${a}${urteKo(a)} ${HILABETEAK[m - 1]} ${dia}${dia === 11 ? '' : 'a'}`
        : new Intl.DateTimeFormat(lengua, { day: 'numeric', month: 'long', year: 'numeric', timeZone: 'UTC' }).format(Date.UTC(a, m - 1, dia)); },
  };
}

// Los textos ya formateados en `lengua`
export function textosPrecision(d, lengua) {
  const f = formatoPrecision(lengua), porId = new Map(d.cifras.map((c) => [c.id, c]));
  const cifra = (c) => ({ id: c.id, valor: f.valor(c), etiqueta: c.etiqueta[lengua], definicion: c.definicion[lengua] });
  return {
    principales: PRINCIPALES.map((k) => cifra(porId.get(k))),
    todas: d.cifras.map(cifra),
    columnas: COLUMNAS.map((k) => porId.get(k)?.etiqueta[lengua] || k),
    filas: d.por_antelacion.map((x) => [`${f.num(x.desde_min)}–${f.num(x.hasta_min)} min`,
      ...COLUMNAS.map((k) => (k.endsWith('_pc') ? f.pc(x[k]) : f.seg(x[k])))]),
    definicion: d.textos.definicion[lengua], metodo: d.textos.metodo[lengua], contexto: d.textos.contexto[lengua],
    periodo: d.periodo[lengua], fecha: f.fecha(d.fecha_medicion), previsiones: f.num(d.previsiones_aprox), llegadas: f.num(d.llegadas_aprox),
    fuente: d.fuente.url, euPendiente: lengua === 'eu' && d.eu_revision_humana_pendiente === true,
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
  return pintarPrecision(d);
}

// Al cambiar de idioma sin recargar (#400), la sección se vuelve a pintar con la cifra ya cargada
let precisionVigente = null;
globalThis.addEventListener?.('garaiz:idioma', () => { if (precisionVigente) pintarPrecision(precisionVigente); });
function pintarPrecision(d) {
  const seccion = document.querySelector('#info-precision');
  if (d && seccion) {
    precisionVigente = d;
    const x = textosPrecision(d, idioma);
    const el = (tag, texto, clase) => { const e = document.createElement(tag); if (texto != null) e.textContent = texto; if (clase) e.className = clase; return e; };
    document.querySelector('#precision-cifras').replaceChildren(...x.principales.map((c) => { const li = el('li'); li.append(el('b', c.valor), el('span', c.etiqueta)); return li; }));
    document.querySelector('#precision-significado').replaceChildren(...x.todas.map((c) => { const li = el('li'); li.append(el('b', `${c.etiqueta}: ${c.valor}.`), ` ${c.definicion}`); return li; }));
    const tabla = document.querySelector('#precision-tabla');
    if (x.filas.length) {
      const cab = tabla.querySelector('thead tr');
      cab.replaceChildren(cab.firstElementChild, ...x.columnas.map((t) => { const th = el('th', t); th.setAttribute('scope', 'col'); return th; }));
      const filas = x.filas.map((f) => { const tr = el('tr'), th = el('th', f[0]); th.setAttribute('scope', 'row'); tr.append(th, ...f.slice(1).map((v) => el('td', v))); return tr; });
      tabla.querySelector('tbody').replaceChildren(...filas);
    }
    tabla.hidden = !x.filas.length;
    for (const k of ['definicion', 'metodo', 'contexto', 'periodo', 'fecha', 'previsiones', 'llegadas']) seccion.querySelectorAll(`[data-precision="${k}"]`).forEach((e) => { e.textContent = x[k]; });
    document.querySelector('#precision-fuente').href = x.fuente;
    document.querySelector('#precision-eu').hidden = !x.euPendiente;
    seccion.hidden = false;
  }
  return !!(d && seccion);
}
