/* Idiomas: castellano, euskera (7/12/2026) e inglés (8/12/2026, para quien visita Gipuzkoa). La clave es el texto en castellano: lo que
   no tenga traducción sale en castellano (nunca un hueco); euskera e inglés tienen las mismas claves (test_frontal.py). El idioma: el
   elegido arriba (se guarda en el móvil); si no, el del móvil (euskera → euskera; castellano, catalán o gallego → castellano; otro →
   inglés). Los nombres de paradas, líneas y estaciones van como los publica cada operador. Traducción nuestra: la revisa una persona
   euskaldun antes del lanzamiento. #400: cambiar de idioma no recarga la página (perdía la ubicación en uso y lo abierto).
   Los diccionarios `EU` y `EN` están en i18n-eu.js e i18n-en.js, que index.html carga antes que este fichero. */
'use strict';

const IDIOMAS = { eu: 'Euskara', es: 'Castellano', en: 'English' };
function idiomaDelMovil(lista) {
  for (const l of lista) { if (/^eu\b/i.test(l)) return 'eu'; if (/^(es|ca|gl)\b/i.test(l)) return 'es'; }
  return lista.length ? 'en' : 'es';
}
const idiomaGuardado = localStorage.getItem('plataforma.idioma');
let idioma = IDIOMAS[idiomaGuardado] ? idiomaGuardado : idiomaDelMovil(navigator.languages?.length ? navigator.languages : [navigator.language || '']);
document.documentElement.lang = document.documentElement.dataset.idioma = idioma;
if (localStorage.getItem('plataforma.textoGrande') === 'si') document.documentElement.classList.add('grande');

const DICCIONARIOS = { eu: EU, en: EN };
let DICCIONARIO = DICCIONARIOS[idioma] || {};

/* Texto en el idioma elegido; {clave} se sustituye por datos[clave] */
function t(texto, datos) {
  let s = DICCIONARIO[texto] || texto;
  if (datos) s = s.replace(/\{(\w+)\}/g, (_, k) => (datos[k] ?? ''));
  return s;
}
// Número + palabra: «1 línea» / «3 líneas» (en euskera, sin plural tras el número; en inglés, como en castellano)
const tn = (n, uno, varios, datos = {}) => t(n === 1 ? uno : varios, { n, ...datos });

/* Textos fijos de la página (texto, placeholder, aria-label y title): se traducen al cargar y se recuerda su clave (`fijos`), también
   la de los que algún módulo ya puso traducidos una sola vez, para volver a traducirlos al cambiar de idioma sin recargar (#400) */
const fijos = [];
function traducirPagina(raiz = document.body) {
  const claveDe = Object.fromEntries(Object.entries(DICCIONARIO).map(([k, v]) => [v, k]));
  const clave = (v) => (DICCIONARIOS.eu[v] ? v : claveDe[v]);
  const recorrer = document.createTreeWalker(raiz, NodeFilter.SHOW_TEXT, {
    acceptNode: (n) => (n.parentElement.closest('script, style, [data-sin-traducir]') ? NodeFilter.FILTER_REJECT : NodeFilter.FILTER_ACCEPT) });
  const nodos = [];
  while (recorrer.nextNode()) nodos.push(recorrer.currentNode);
  for (const n of nodos) { const k = clave(n.nodeValue.trim()); if (k) { fijos.push({ n, k, v: n.nodeValue.trim() }); ponerFijo(fijos.at(-1)); } }
  for (const attr of ['placeholder', 'aria-label', 'title']) {
    raiz.querySelectorAll(`[${attr}]`).forEach((el) => { const k = clave(el.getAttribute(attr)); if (k) { fijos.push({ el, attr, k }); ponerFijo(fijos.at(-1)); } });
  }
}
function ponerFijo(f) {
  if (f.attr) return f.el.setAttribute(f.attr, t(f.k));
  const nuevo = t(f.k);
  f.n.nodeValue = f.n.nodeValue.replace(f.v, nuevo); f.v = nuevo;
}

// En caliente: diccionario, <html lang>, lo fijo de la página y el aviso `garaiz:idioma` para que cada pieza vuelva a pintar lo suyo
function cambiarIdioma(nuevo) {
  if (!IDIOMAS[nuevo] || nuevo === idioma) return;
  try { localStorage.setItem('plataforma.idioma', nuevo); } catch { /* sin almacén: vale hasta cerrar */ }
  idioma = nuevo; DICCIONARIO = DICCIONARIOS[idioma] || {};
  document.documentElement.lang = document.documentElement.dataset.idioma = idioma;
  fijos.forEach(ponerFijo);
  globalThis.dispatchEvent?.(new CustomEvent('garaiz:idioma', { detail: idioma }));
}
