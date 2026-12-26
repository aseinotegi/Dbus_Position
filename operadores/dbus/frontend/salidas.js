/* Textos y colores de las salidas, las líneas y los avisos: funciones puras (sin DOM ni Leaflet), usadas por Tus líneas,
   la ficha de línea, las tarjetas de parada y Cerca. Los textos salen por t()/idioma de i18n.js (globales). */
import { esc, color, sinTildes, tintaSobre, fondoLegible, estiloPlaca, horaReloj } from './util.js';
import { GRUPOS } from './paradas.js';
import { EDAD_VIEJA_S, htmlEdad } from './carga.js';

export const claveFav = (l) => `${l.operador}|${l.linea}`;
export const colorLinea = (l) => l.color || (l.grupo === 'dbus' ? color(l.linea) : GRUPOS[l.grupo]?.color) || '#555';

// «Pasando»: su hora pasó y ningún GPS lo ha dejado atrás todavía (nunca «ha pasado» sin confirmar; 7/12/2026)
export const textoMinutos = (x) => (x.pasando ? t('Pasando') : x.minutos < 1 ? t('ahora') : x.minutos < 60 ? t('{n} min', { n: x.minutos }) : horaReloj(x.hora));
// De dónde sale cada hora (8/12/2026, competencia C1): «en directo», «con retraso» / «adelantado» según el dato en
// directo, u «horario» si no hay dato en directo. Nunca un horario que parezca tiempo real. Sin cifras (9/12/2026):
// «3 min» con «+3 min» debajo se leía como «¿6 o 3?»; el número grande es siempre lo que falta (ya con el retraso) y
// los minutos de retraso van solo en la ayuda y para el lector de pantalla.
export const RETRASO_ETIQUETA_S = 120;
export const enDirecto = (x) => (x.tiempo_real != null ? !!x.tiempo_real : !!x.origen && x.origen !== 'horario');
// #317: en la repetición, los buses del mapa son una grabación, pero las horas del planificador (/api/plan/*: Cerca, fichas, Tus
// líneas, viajes) son de ahora y siguen diciendo «en directo». Solo la salida que viene de la grabación (`x.grabada`, de /api/parada) dice «grabación»
export const enRepeticion = (d = globalThis.estado?.datos) => d?.modo === 'simulacion' || d?.modo === 'reproduccion';
export function etiquetaSalida(x) {
  if (!x || x.pasando) return '';
  if (!enDirecto(x)) return `<small class="etq etq-horario" title="${t('Hora del horario, sin datos en directo')}">${t('horario')}</small>`;
  if (x.edad_s >= EDAD_VIEJA_S) return htmlEdad(x.edad_s);          // #537 D: dato viejo del operador, ni «en directo» ni «con retraso»
  const r = x.retraso_s;
  const n = r == null ? 0 : Math.round(Math.abs(r) / 60);
  if (r != null && r >= RETRASO_ETIQUETA_S) {
    const ayuda = t('Va {n} min tarde respecto a su horario; el tiempo que falta ya lo tiene en cuenta', { n });
    return `<small class="etq etq-retraso" title="${ayuda}" aria-label="${ayuda}">${t('con retraso')}</small>`;
  }
  if (r != null && r <= -RETRASO_ETIQUETA_S) {
    const ayuda = t('Va {n} min adelantado respecto a su horario; el tiempo que falta ya lo tiene en cuenta', { n });
    return `<small class="etq etq-adelanto" title="${ayuda}" aria-label="${ayuda}">${t('adelantado')}</small>`;
  }
  if (x.grabada && enRepeticion()) return `<small class="etq etq-grabado" title="${t('Hora calculada sobre una grabación, no en directo')}">${t('grabación')}</small>`;
  return `<small class="etq etq-directo" title="${t('Hora prevista con datos en directo')}">${t('en directo')}</small>`;
}

// Espacio duro entre número y unidad: «153 m» no se parte en dos líneas
export const textoDistancia = (m) => (m == null ? '' : m < 1000 ? `${m}\u00a0m` : `${(m / 1000).toFixed(1).replace('.', ',')}\u00a0km`);
// Respuesta calculada con tu ubicación (trae distancias); sin ella, las paradas serían las de cabecera
export const conUbicacion = (f, yo) => !!yo && !f.sin_servicio && (f.sentidos || []).some((z) => z.parada.distancia_m != null);
export const paradaDe = (f, s) => ({ id: s.parada.id, nombre: s.parada.nombre, lat: s.parada.lat, lon: s.parada.lon, grupo: f.grupo, tipo: f.modo === 'bus' ? 'bus' : 'tren' });

/* --- los dos sentidos se distinguen: dos tonos de la misma línea, flechas y destino bajo el autobús --- */
// Sentido 1 con el color de la línea; sentido 2, el mismo aclarado. Se sigue reconociendo la línea por su color.
export function tonoSentido(c, k) {
  const m = /^#?([0-9a-f]{6})$/i.exec(c || '');
  if (!k || !m) return c;
  const n = parseInt(m[1], 16);
  return '#' + [n >> 16, (n >> 8) & 255, n & 255].map((v) => Math.round(v + (255 - v) * 0.45).toString(16).padStart(2, '0')).join('');
}
export { tintaSobre, fondoLegible, estiloPlaca };   // #139: viven en util.js (sin dependencias); se siguen ofreciendo desde aquí
// #199: el nombre con que la gente conoce una línea, aparte de su código (la placa sigue diciendo «T1»). Solo las que
// lo tienen claro: la T0 (Añorga–Pasaia) no va entre Lasarte y Hendaia, así que no es «el Topo»
// (las salidas de una parada traen en `operador` el nombre, «Euskotren», y el código en `operador_id`)
const APODOS = { 'euskotren|T1': 'Topo' };
const apodoBase = (l) => (l ? APODOS[`${l.operador_id || l.operador || l.grupo}|${l.linea}`] || '' : '');
export const apodoLinea = (l) => { const a = apodoBase(l); return a ? t(a) : ''; };
// ¿Busca «q» esa línea por su apodo? Sin mayúsculas ni tildes y en los tres idiomas: «topo», «el topo» y «topoa» dan la T1
export function buscaApodo(l, q) {
  const b = sinTildes(q), base = apodoBase(l);
  if (!b || !base) return false;
  return [base, apodoLinea(l)].map(sinTildes).some((a) => a.includes(b) || b.includes(a));
}
export const destinoCorto = (d) => (d || '').split(/\s*-\s*/)[0];
// #199: el destino que acompaña a unos minutos es el del viaje que llega (la T1 en Lasarte: «7 min → Irun», no «→ Hendaia»,
// que es el destino principal del sentido y sale a los 22 min). Sin próxima salida, el del sentido. Lo usan el mapa
// (burbuja y halo), Favoritos y «Cerca de ti» en Líneas: las tres pantallas dicen lo mismo del mismo tren
export const destinoDelSentido = (s) => s?.proximas?.[0]?.destino || s?.destino || '';
export const placaTono = (f, k) => `<span class="placa-linea" style="${estiloPlaca(tonoSentido(colorLinea(f), k))}">${esc(f.linea)}</span>`;

// Dbus codifica el coche en el trip_id (SSSS RRRR CCCC HHMM SS VV: servicio, ruta, coche, hora…). ¿Es «actual» un
// viaje anterior del mismo coche que «siguiente»? Entonces ese autobús es el que, tras la vuelta, hará «siguiente».
export const anteriorDelCoche = (actual, siguiente) => /^\d{20}$/.test(actual || '') && /^\d{20}$/.test(siguiente || '')
  && actual !== siguiente && actual.slice(0, 12) === siguiente.slice(0, 12) && actual.slice(12, 16) <= siguiente.slice(12, 16);

/* --- avisos de los operadores: obras, desvíos, paradas trasladadas, ascensores (Dbus y Renfe) --- */
// Fecha corta propia (no todos los móviles traen el euskera en Intl): «1 dic» / «abe. 1»
const MESES = { es: ['ene', 'feb', 'mar', 'abr', 'may', 'jun', 'jul', 'ago', 'sept', 'oct', 'nov', 'dic'],
  eu: ['urt', 'ots', 'mar', 'api', 'mai', 'eka', 'uzt', 'abu', 'ira', 'urr', 'aza', 'abe'],
  en: ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'] };
export const textoAviso = (a) => a.titulo[idioma] || a.titulo.es || a.titulo.eu || '';
export function fechaAviso(a) {
  const f = a.fecha_utc && new Date(a.fecha_utc);
  if (!f || Number.isNaN(f.getTime())) return '';
  const [, mes, dia] = new Intl.DateTimeFormat('en-CA', { timeZone: 'Europe/Madrid' }).format(f).split('-').map(Number);   // el día en Gipuzkoa
  if (idioma === 'eu') return `${MESES.eu[mes - 1]}. ${dia}`;
  return idioma === 'en' ? `${MESES.en[mes - 1]} ${dia}` : `${dia} ${MESES.es[mes - 1]}`;
}
export function htmlListaAvisos(lista) {
  return `<ul class="avisos-lista">${lista.map((a) => {
    const url = a.url[idioma] || a.url.es || a.url.eu;
    return `<li><p>${esc(textoAviso(a))}</p><small>${esc(a.operador_nombre || a.fuente)}${a.fecha_utc ? ` · ${esc(fechaAviso(a))}` : ''}${url && /^https:\/\//.test(url)
      ? ` · <a href="${esc(url)}" target="_blank" rel="noopener">${t('Más información')}</a>` : ''}</small></li>`;
  }).join('')}</ul>`;
}
// En la ficha de la línea, a la vista; en la tarjeta de parada, plegados (que no tapen lo que falta), salvo el nuestro de horarios sin
// publicar (#520), que es corto y va abierto en una línea, como el festivo estimado (una vez aunque lo den varias líneas)
export const esAvisoVigencia = (a) => a.fuente === 'garaiz';
const textosVigencia = (lista) => [...new Set(lista.filter(esAvisoVigencia).map(textoAviso))];
export const htmlAvisosFicha = (lista) => (lista.length ? `<section class="avisos" aria-label="${t('Avisos')}"><h2 class="vl-titulo">⚠ ${t('Avisos')}</h2>${htmlListaAvisos(lista)}</section>` : '');
export function htmlAvisosTarjeta(lista) {
  const resto = lista.filter((a) => !esAvisoVigencia(a));
  return textosVigencia(lista).map((x) => `<p class="vl-aviso-dia">${esc(x)}</p>`).join('')
    + (resto.length ? `<details class="avisos-tarjeta"><summary>⚠ ${resto.length === 1 ? t('1 aviso') : t('{n} avisos', { n: resto.length })}</summary>${htmlListaAvisos(resto)}</details>` : '');
}
// En Tus paradas (dentro de su lista de salidas), solo el de horarios sin publicar
export const htmlVigenciaTus = (lista) => textosVigencia(lista).map((x) => `<li class="aviso-vigencia"><p class="vl-aviso-dia">${esc(x)}</p></li>`).join('');
// Avisos de una línea (por operador o por grupo: las tarjetas de parada traen el grupo) y de una parada
export const avisosDeLinea = (avisos, op, linea) => avisos.filter((a) => (a.operador === op || a.grupo === op) && a.lineas.includes(linea));
// `lineas`: [grupo, línea, operador]. Con el operador, por operador: el grupo «urbano» es de varios y la L1 de Eibar no es la de Zarautz
export const avisosDeParada = (avisos, ids, lineas) => avisos.filter((a) => a.paradas.some((p) => ids.includes(p))
  || lineas.some(([g, l, op]) => a.lineas.includes(l) && (op && a.operador ? a.operador === op : a.grupo === g)));
// Las líneas de una parada para buscar sus avisos (#520): todas las que pasan por ella (`lineas_parada`), aunque no tengan salidas
// próximas, que es cuando más falta hace el aviso; sin el campo, las que salen. Renfe da sus avisos de línea con la estación solo en
// el texto («LOIOLA. Ascensores…»): en cada estación, solo los suyos (por parada)
export const lineasDeParada = (d) => (d.lineas_parada || d.lineas || []).filter((l) => l.grupo !== 'renfe').map((l) => [l.grupo, l.linea, l.operador_id]);
// #500: un festivo que el operador no marca en su GTFS se lee con su horario de domingo (`servicio_estimado: 'festivo'` en /horario,
// /linea y, cuando llegue, /parada y /planificar, arriba o en cada línea o tramo). Es una estimación nuestra y se dice siempre
export const esFestivoEstimado = (...xs) => xs.flat().some((x) => x?.servicio_estimado === 'festivo');
export const textoFestivoEstimado = () => t('Festivo. Horario estimado con el de domingo; el operador puede cambiarlo.');
export const htmlFestivoEstimado = (...xs) => (esFestivoEstimado(...xs) ? `<p class="vl-aviso-dia">${textoFestivoEstimado()}</p>` : '');
