/* Buscador de lugares (/api/plan/lugares): el campo, las sugerencias debajo (en la página, no flotantes, botones de 48 px)
   y el recuento para el lector de pantalla. Lo usan «¿A dónde vas?» y «Desde» (#203); es el mismo campo que pide
   «Buscar un lugar» en Cerca (A9-2, #177). Paradas y estaciones llevan su glifo en neutro; el resto, ningún icono. */
import { esc } from './util.js';
import { GLIFO } from './paradas.js';
import { ubicacionUtil } from './cerca.js';

export const ESPERA_BUSQUEDA_MS = 250, MIN_LETRAS = 2, MAX_LUGARES = 6;
const TIPOS = { parada: 'parada', 'estación': 'estación', calle: 'calle', barrio: 'barrio', municipio: 'municipio', lugar: 'lugar' };
// El tipo solo se dice si está en la tabla (una «biblioteca» no lleva tipo)
export const tipoLugar = (l) => (TIPOS[l.tipo] ? t(TIPOS[l.tipo]) : '');
// «{nombre} · {municipio}»; un municipio, un lugar sin municipio o que se llama como él (la estación de Tolosa), solo con su nombre
const mismo = (a, b) => String(a).trim().toLowerCase() === String(b).trim().toLowerCase();
export const nombreDeLugar = (l) => (l.tipo === 'municipio' || !l.municipio || mismo(l.nombre, l.municipio) ? l.nombre : `${l.nombre} · ${l.municipio}`);
// #446 (repaso del probador, punto 4): con la caja plegada en una línea, el destino se cortaba antes de lo que lo distingue («Donosti…»).
// El municipio solo se quita cuando va repetido al principio («Donostia-San Sebastián Amara Geltokia / Estación de Amara · Donostia» →
// «Amara Geltokia / Estación de Amara»). Si no va al principio, el «· municipio» se queda: es lo que separa la estación Anoeta de Donostia
// del pueblo de Anoeta. Y si tras quitarlo solo queda algo genérico («Tolosa Geltokia» → «Geltokia»), el nombre entero (#453, revisor)
const sinTildes = (s) => String(s).normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
const GENERICAS = new Set(['geltokia', 'geltoki', 'geltokian', 'estacion', 'estazioa', 'station', 'tren', 'trena', 'trenbide', 'autobus',
  'autobusa', 'autobusen', 'bus', 'terminal', 'terminala', 'parada', 'geralekua', 'renfe', 'euskotren', 'adif', 'de', 'del', 'la', 'el', 'eta', 'y']);
const palabras = (s) => sinTildes(s).split(/[\s/,.·()-]+/).filter(Boolean);
const generico = (s, m) => palabras(s).every((w) => GENERICAS.has(w) || palabras(m).includes(w) || /^\d+[a-z]?$/.test(w));   // «Estación de Irun»
export function nombreCorto(l) {
  let nombre = String(l?.nombre || '').trim(), m = String(l?.municipio || '').trim();
  const cola = nombre.lastIndexOf(' · ');                 // el elegido ya trae «· municipio» (nombreDeLugar)
  if (cola > 0 && (!m || mismo(nombre.slice(cola + 3), m))) { m ||= nombre.slice(cola + 3).trim(); nombre = nombre.slice(0, cola).trim(); }
  if (!m || l.tipo === 'municipio' || mismo(nombre, m)) return nombre;
  const formas = [`${m}-San Sebastián`, `${m} / San Sebastián`, `${m}/San Sebastián`, m];   // Donostia aparece con su nombre doble
  const forma = formas.find((f) => sinTildes(nombre).startsWith(sinTildes(f)) && /[\s,·-]/.test(nombre[f.length] || ''));
  if (!forma) return `${nombre} · ${m}`;
  const resto = nombre.slice(forma.length).replace(/^[\s,·-]+/, '');
  return resto.length >= 3 && !generico(resto, m) ? resto : nombre;
}
export const valorDeLugar = (l) => l.valor || l.id || `${l.lat},${l.lon}`;
// Un destino reciente (sin conexión, #349 C): un reloj en el hueco del icono
const RELOJ = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 2a10 10 0 1 1 0 20 10 10 0 0 1 0-20zm0 2a8 8 0 1 0 0 16 8 8 0 0 0 0-16zm1 3v4.6l3.2 1.9-1 1.7L11 12.7V7z"/></svg>';
export function htmlSugerencia(l, i) {
  const glifo = l.tipo === 'parada' ? GLIFO.bus : l.tipo === 'estación' ? GLIFO.tren : l.tipo === 'reciente' ? RELOJ : '';
  const pie = [tipoLugar(l), l.tipo === 'municipio' ? '' : l.municipio].filter(Boolean).join(' · ');
  return `<li><button type="button" class="lugar-sug" data-i="${i}" aria-label="${esc(nombreDeLugar(l))}${pie ? `, ${esc(pie)}` : ''}">
    <span class="lugar-glifo" aria-hidden="true">${glifo}</span><span class="lugar-texto"><b>${esc(l.nombre)}</b>${pie ? `<small>${esc(pie)}</small>` : ''}</span></button></li>`;
}
// Cerca de dónde se busca (#250): los nombres repetidos («Anoeta») salen primero los del municipio más cercano. El origen,
// cerca de tu ubicación; el destino, cerca de donde sales: tu ubicación útil (entonces no hay «Desde»), si no lo elegido en «Desde»,
// si no el lugar elegido en Cerca (planifica.js lo pone de salida). Sin ninguno, no se manda
export const CAMPO_ORIGEN = 'adv-desde';
export function puntoCerca(esOrigen, { yo, desde, punto }) {
  if (ubicacionUtil(yo)) return yo;
  return esOrigen ? null : desde || punto || null;
}
// `q` y `n`, y `cerca` con 3 decimales (~100 m): basta para ordenar, no manda más precisión de la necesaria y la caché la aprovecha
export function consultaLugares(q, cerca) {
  const p = { q, n: MAX_LUGARES };
  if (Number.isFinite(cerca?.lat) && Number.isFinite(cerca?.lon)) p.cerca = `${cerca.lat.toFixed(3)},${cerca.lon.toFixed(3)}`;
  return new URLSearchParams(p).toString();
}
const elegidos = new Map();                            // lo elegido en cada campo, por id; se olvida al escribir
// Sin resultados, «No lo encontramos»: debajo va siempre «Elegir en el mapa» (#410), nunca una lista vacía
export const textoRecuento = (n) => (n ? (n === 1 ? t('1 resultado') : t('{n} resultados', { n })) : t('No lo encontramos'));

// `alElegir(lugar)` con { valor, nombre, lat, lon }; `alEscribir()` cuando lo escrito ya no es el lugar elegido; `cerca()`, el punto
// de la búsqueda (por omisión, `puntoCerca` con lo que publica app.js en `window.estado`)
// `sinConexion()`: los sitios que hay en el móvil ({nombre, lat, lon}) para ofrecer cuando no se puede buscar (#349: Origen sin red)
export function crearBuscaLugar({ input, lista, recuento, alElegir, alEscribir, cerca, sinConexion }) {
  cerca ??= () => puntoCerca(input.id === CAMPO_ORIGEN, { yo: globalThis.estado?.yo, desde: elegidos.get(CAMPO_ORIGEN), punto: globalThis.estado?.puntoCerca });
  let temporizador = null, pedida = 0, lugares = [], enter = false;
  const cerrar = () => { lista.hidden = true; lista.innerHTML = ''; lugares = []; };
  function elegir(i) {
    const l = lugares[i];
    if (!l) return;
    input.value = nombreDeLugar(l);
    cerrar();
    recuento.textContent = '';
    elegidos.set(input.id, { lat: l.lat, lon: l.lon });
    alElegir({ valor: valorDeLugar(l), nombre: nombreDeLugar(l), lat: l.lat, lon: l.lon });
  }
  // Sin red: lo dice y, si hay, ofrece lo guardado en el móvil (que no necesita al servidor)
  function sinRed() {
    pedida++;
    lugares = (sinConexion?.() || []).map((x) => ({ ...x, valor: `${x.lat},${x.lon}` }));
    const aviso = t(lugares.length ? 'Sin conexión: no se puede buscar. Elige uno de estos.' : 'Sin conexión: no se puede buscar.');
    lista.innerHTML = `<li class="lugar-vacio">${aviso}</li>${lugares.map(htmlSugerencia).join('')}`;
    lista.hidden = false;
    recuento.textContent = aviso;
    lista.querySelectorAll('.lugar-sug').forEach((b) => b.addEventListener('click', () => elegir(Number(b.dataset.i))));
  }
  async function buscar(q) {
    if (sinConexion && globalThis.navigator?.onLine === false) { sinRed(); return; }
    const n = ++pedida;
    try {
      const r = await fetch(`/api/plan/lugares?${consultaLugares(q, cerca())}`);
      if (!r.ok) throw new Error(`HTTP ${r.status}`);
      const d = await r.json();
      if (n !== pedida) return;                       // una respuesta vieja no pisa la de lo último escrito
      lugares = (d.lugares || []).slice(0, MAX_LUGARES);
      lista.innerHTML = lugares.map(htmlSugerencia).join('') || `<li class="lugar-vacio">${t('No lo encontramos')}</li>`;
      lista.hidden = false;
      recuento.textContent = textoRecuento(lugares.length);
      lista.querySelectorAll('.lugar-sug').forEach((b) => b.addEventListener('click', () => elegir(Number(b.dataset.i))));
      if (enter) { enter = false; elegir(0); }
    } catch {
      if (n !== pedida) return;
      if (sinConexion && globalThis.navigator?.onLine === false) { sinRed(); return; }
      lugares = [];
      lista.innerHTML = `<li class="lugar-vacio">${t('No se pudo buscar. Inténtalo de nuevo.')}</li>`;
      lista.hidden = false;
      recuento.textContent = t('No se pudo buscar. Inténtalo de nuevo.');
    }
  }
  globalThis.addEventListener?.('garaiz:idioma', () => { if (!lista.hidden && input.value.trim()) buscar(input.value.trim()); });   // #400: avisos, en la lengua nueva
  input.addEventListener('input', () => {
    elegidos.delete(input.id);
    alEscribir?.();
    clearTimeout(temporizador);
    enter = false;
    const q = input.value.trim();
    if (q.length < MIN_LETRAS) { pedida++; cerrar(); recuento.textContent = ''; return; }
    temporizador = setTimeout(() => buscar(q), ESPERA_BUSQUEDA_MS);
  });
  // Intro elige la primera sugerencia (si aún no han llegado, la primera que llegue); Escape las cierra
  input.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') { cerrar(); return; }
    if (e.key !== 'Enter') return;
    e.preventDefault();
    if (lugares.length && !lista.hidden) return elegir(0);
    const q = input.value.trim();
    if (q.length < MIN_LETRAS) return;
    enter = true;
    clearTimeout(temporizador);
    buscar(q);
  });
  // Al salir del campo no se cierran: están en la página (no flotan) y en el móvil cerrar el teclado no debe borrarlas
  return { cerrar, sinRed, poner: (texto) => { elegidos.delete(input.id); input.value = texto || ''; cerrar(); recuento.textContent = ''; } };
}
