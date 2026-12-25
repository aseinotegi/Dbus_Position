/* «¿A dónde vas?» (#203): lo puro de programar una salida. El momento que se pide (Ahora, +30 min, +1 h o un día y una
   hora), las horas de madrugada (el planificador da 24:21, 25:03… del día de servicio), la fila y el detalle de cada
   opción y la nota honesta, calculada con las opciones que se enseñan. Sin DOM ni Leaflet: se prueba en Node. */
import { esc, color, metros, oido, fondoLegible, svgExtremo } from './util.js';
import { estiloPlaca, esFestivoEstimado, textoFestivoEstimado, etiquetaSalida } from './salidas.js';
import { textoDia, relojMadrid, ZONA } from './horarios.js';
import { esAprox, htmlAprox } from './carga.js';

export { ZONA };
export const DIAS_ELEGIBLES = 7, MAX_REINTENTOS = 8;
const dos = (n) => String(n).padStart(2, '0');
const aMin = (h) => { const [a, b] = String(h).split(':').map(Number); return a * 60 + b; };

// La fecha y la hora de Gipuzkoa en un instante (el móvil puede estar en otra zona horaria): la misma regla que Horarios (#480)
export const ahoraEn = relojMadrid;
export function sumarDias(fecha, n) {
  const d = new Date(`${fecha}T12:00:00Z`);
  d.setUTCDate(d.getUTCDate() + n);
  return d.toISOString().slice(0, 10);
}
// Minutos sobre una fecha y hora de reloj: a las 23:45, «+30 min» es mañana a las 00:15
export function sumarMin({ fecha, hora }, n) {
  const total = aMin(hora) + n, m = ((total % 1440) + 1440) % 1440;
  return { fecha: sumarDias(fecha, Math.floor(total / 1440)), hora: `${dos(Math.floor(m / 60))}:${dos(m % 60)}` };
}
// Hoy y los seis días siguientes (como las fichas de horarios); el planificador no admite más
export const diasElegibles = (hoy) => Array.from({ length: DIAS_ELEGIBLES }, (_, i) => sumarDias(hoy, i));
export const MINUTOS_CUANDO = { ahora: 0, 30: 30, 60: 60 };

// Lo que se pide al planificador. Con «Salir a las…», una hora que ya ha pasado hoy salta a mañana (`salto`, para decirlo)
// y un día que ya pasó (la app abierta desde ayer) cuenta como hoy
// #503: «Llegar a las…» (`llegada`) es lo mismo con la hora de llegada: el momento lleva `llegada: true` y se pide `llegada` en vez de `hora`
export const conHora = (cuando) => cuando === 'elegir' || cuando === 'llegada';
// #511: «Llegar a las…» propone dentro de una hora, redondeada hacia arriba al cuarto (09:28 → 10:30): la hora de ahora no da viajes
export const llegadaPorDefecto = (ahora, min = 60, paso = 15) => { const m = aMin(ahora.hora) + min, r = Math.ceil(m / paso) * paso;
  return sumarMin({ fecha: ahora.fecha, hora: '00:00' }, r); };
export function momentoPedido(cuando, ahora, eleccion) {
  if (!conHora(cuando) || !eleccion) return { ...sumarMin(ahora, MINUTOS_CUANDO[cuando] ?? 0), salto: false };
  const fecha = eleccion.fecha < ahora.fecha ? ahora.fecha : eleccion.fecha, llegada = cuando === 'llegada' ? { llegada: true } : {};
  if (fecha === ahora.fecha && aMin(eleccion.hora) < aMin(ahora.hora)) return { fecha: sumarDias(fecha, 1), hora: eleccion.hora, salto: true, ...llegada };
  return { fecha, hora: eleccion.hora, salto: false, ...llegada };
}
// «Ver el primero del día siguiente»: el día después del pedido desde las 00:00 (los búhos de esa madrugada cuentan); null si se sale de los 7 días
export function primeroDelDiaSiguiente(momento, hoy) {
  const fecha = sumarDias(momento.fecha, 1);
  return diasElegibles(hoy).includes(fecha) ? { fecha, hora: '00:00' } : null;
}
// «Hoy · 18:30», «Mañana · 08:00», «lun 14 · 08:00»: el subtítulo de la hoja recogida
export function textoMomento(momento, hoy) {
  const i = diasElegibles(hoy).indexOf(momento.fecha);
  return `${i < 0 ? momento.fecha : textoDia(momento.fecha, hoy)} · ${momento.hora}`;
}
// Lo que sale hacia el planificador: un «lat,lon» (tu posición, una parada guardada o un punto) va a 4 decimales (~11 m), como Cerca: es lo
// que dice Privacidad («redondeada a unos 10 m», Q17). Un id (parada, lugar) va tal cual
const COORDS = /^(-?\d+(?:\.\d+)?),(-?\d+(?:\.\d+)?)$/;
export const redondearValor = (x) => { const c = COORDS.exec(String(x ?? '')); return c ? `${+(+c[1]).toFixed(4)},${+(+c[2]).toFixed(4)}` : x; };
// #503: con «Llegar a las…», `llegada` en lugar de `hora` (nunca las dos: la API da 422); `criterio`, solo si no es el de siempre («mejor»)
export const consultaPlan = (desde, hasta, m, criterio = 'mejor') => new URLSearchParams({ desde: redondearValor(desde), hasta: redondearValor(hasta), fecha: m.fecha,
  ...(m.llegada ? { llegada: m.hora } : { hora: m.hora }), ...(criterio && criterio !== 'mejor' ? { criterio } : {}) }).toString();
// Cuánto esperar antes de volver a pedir un día que se está preparando (Retry-After, entre 3 y 30 s; sin cabecera, 10)
export const esperaReintento = (cabecera) => { const s = Number(cabecera); return Number.isFinite(s) && s > 0 ? Math.min(30, Math.max(3, s)) : 10; };

// El planificador da la madrugada del día de servicio como 24:21: se enseña la hora de reloj (00:21) y cuántos días después es
export function horaReal(h) {
  const m = aMin(h);
  return { hora: `${dos(Math.floor(m / 60) % 24)}:${dos(m % 60)}`, dias: Math.floor(m / 1440) };
}
// «(+1 día)» (#480): solo si el viaje es de verdad de otro día, no para dentro de unos minutos. La hora cruza la medianoche del
// momento pedido Y cae más de HORAS_SIN_MARCA después de él. Con 6 h, toda la noche (búhos, trenes de madrugada, hasta el primer
// servicio de la mañana) se lee sin marca: a las 23:55, «00:01» es «dentro de 6 min»; a las 20:00, «06:30» lleva «(+1 día)».
// Sin el momento pedido, la referencia es la salida de la propia opción. Va en la primera hora que lo cumple, no en todas
export const HORAS_SIN_MARCA = 6;
export const marcaOtroDia = (h, ref) => horaReal(h).dias > 0 && aMin(h) - aMin(ref) > HORAS_SIN_MARCA * 60;
function horas(ref) {
  let marcada = false;
  return (h) => {
    const r = horaReal(h), marca = !marcada && marcaOtroDia(h, ref);
    if (marca) marcada = true;
    return `<time>${r.hora}</time>${marca ? ` <small class="adv-dia">${t('(+1 día)')}</small>` : ''}`;
  };
}
// #486: entrar o salir de una estación de Euskotren (`modo: "acceso"`, `accion` «entrar»/«salir», `duracion_s`) es un tramo propio, corto:
// no es un vehículo, se pinta aparte en el detalle y en la fila va aparte («+6 min estación»), nunca dentro de «min a pie»: esos minutos
// tienen que cuadrar con los metros (revisor de #487). Un planificador anterior no lo manda
export const esAcceso = (x) => x?.tipo === 'acceso' || x?.modo === 'acceso';
export const minutosAcceso = (x) => Math.round((Number.isFinite(x.duracion_s) && x.duracion_s > 0 ? x.duracion_s : Math.max(0, aMin(x.llegada) - aMin(x.salida)) * 60) / 60);
export const tramosVehiculo = (it) => (it.tramos || []).filter((x) => x.tipo !== 'pie' && !esAcceso(x));
// «en directo» solo si cada vehículo de la opción lleva tiempo real; si no, «horario» (nunca más de lo que se sabe)
export const enDirecto = (lista) => lista.length > 0 && lista.every((x) => x.tiempo_real);
const etiqueta = (directo) => (directo ? `<small class="etq etq-directo">${t('en directo')}</small>` : `<small class="etq etq-horario">${t('horario')}</small>`);
export const colorTramo = (x) => x.color || color(x.linea);
// #537 (director): la hora en directo de un tramo de Renfe a 10 min o más de ahora lleva «aprox.» (regla y umbral en carga.js, APROX). El
// operador del tramo, por el id de su parada («renfe-cercanias:11511»). `ya`: ahora ({fecha, hora}); las horas, del día de `momento`
const grupoTramo = (x) => (/^renfe/.test(x?.desde?.id || '') ? 'renfe' : '');
const faltaHasta = (h, momento, ya) => aMin(h) - ((momento?.fecha ? Math.round((Date.parse(`${ya.fecha}T12:00:00Z`) - Date.parse(`${momento.fecha}T12:00:00Z`)) / 86_400_000) : 0) * 1440 + aMin(ya.hora));
export const horaAprox = (x, h, momento = null, ya = relojMadrid()) => !!x && !!h && esAprox(grupoTramo(x), x.tiempo_real, faltaHasta(h, momento, ya));
// La llegada de la opción depende de un tren así si alguno de sus tramos de Renfe llega lejos (después de él, todo se retrasa con él)
export const llegadaAprox = (it, momento = null, ya = relojMadrid()) => tramosVehiculo(it).some((x) => horaAprox(x, x.llegada, momento, ya));
const marcaAprox = (si, antes) => (si ? htmlAprox(antes) : '');      // en la columna de horas del detalle, debajo y sin espacio
const placa = (x) => `<span class="placa-linea" style="${esc(estiloPlaca(colorTramo(x)))}">${esc(x.linea)}</span>`;

// El dibujo de un tramo a pie (#255): por la calle si el planificador manda `trazado` ([lat, lon] de origen a destino del tramo);
// si no lo manda o viene mal (no es una lista, menos de 2 puntos, uno no numérico o fuera de rango, más de MAX_TRAZADO_PIE, o
// sus extremos a más de EXTREMO_PIE_M de los del tramo, como con [lon, lat]), la recta de siempre (`trazo`). Nunca un trozo: o el
// trazado entero o la recta. Con más de PUNTOS_PIE se aclara (sin perder el primero ni el último) para no cargar el móvil
export const MAX_TRAZADO_PIE = 5000, PUNTOS_PIE = 400, EXTREMO_PIE_M = 300;
const coordenada = (p) => Array.isArray(p) && p.length >= 2 && typeof p[0] === 'number' && typeof p[1] === 'number'
  && Number.isFinite(p[0]) && Number.isFinite(p[1]) && Math.abs(p[0]) <= 90 && Math.abs(p[1]) <= 180;
// Metros entre dos [lat, lon] (equirrectangular: de sobra para unos cientos de metros)
const distM = (a, b) => 6371000 * Math.PI / 180 * Math.hypot(a[0] - b[0], (a[1] - b[1]) * Math.cos((a[0] + b[0]) * Math.PI / 360));
// Los extremos del tramo: los de la recta y, si no hay, los de desde y hasta
const extremosTramo = (x) => (x.trazo?.length >= 2 && x.trazo.every(coordenada) ? [x.trazo[0], x.trazo[x.trazo.length - 1]]
  : [x.desde, x.hasta].every((l) => l && coordenada([l.lat, l.lon])) ? [[x.desde.lat, x.desde.lon], [x.hasta.lat, x.hasta.lon]] : null);
export function trazoPie(x) {
  const t = x?.trazado, e = x && extremosTramo(x);
  if (!Array.isArray(t) || t.length < 2 || t.length > MAX_TRAZADO_PIE || !t.every(coordenada) || !e
    || distM(t[0], e[0]) > EXTREMO_PIE_M || distM(t[t.length - 1], e[1]) > EXTREMO_PIE_M) return x?.trazo;
  const n = t.length, k = Math.min(n, PUNTOS_PIE);
  return Array.from({ length: k }, (_, i) => { const p = t[Math.round((i * (n - 1)) / (k - 1))]; return [p[0], p[1]]; });
}
// #368: desde la zona aproximada (±5 km) el primer tramo a pie no tiene minutos ni metros fiables: no se cuentan ni se enseñan
export const pieIncierto = (x, k, aprox) => !!aprox && k === 0 && x?.tipo === 'pie';
// Minutos andando por la calle en total (la suma de los tramos a pie que se saben; el acceso a las estaciones, no) y si la opción es solo andar
export const minutosAPie = (it, aprox = false) => (it.tramos || []).filter((x, k) => x.tipo === 'pie' && !esAcceso(x) && !pieIncierto(x, k, aprox))
  .reduce((s, x) => s + (Number(x.minutos) || 0), 0);
const soloAndando = (it) => tramosVehiculo(it).length === 0;
// «19 min», «1 h», «1 h 5 min» (como Google Maps)
export const textoDuracion = (n) => (n < 60 ? t('{n} min', { n }) : n % 60 ? t('{h} h {m} min', { h: Math.floor(n / 60), m: n % 60 }) : t('{h} h', { h: n / 60 }));
// #486: el planificador dice por qué está cada opción (`rol`): como mucho tres, para personas distintas, en su orden (la de menos a
// pie primera, salvo ir andando si son 10 min o menos). Sin `rol` (un planificador anterior), la etiqueta y el orden de siempre. Un rol que no conocemos no se pinta
// «a_pie» (ir andando todo el camino): su fila ya dice «A pie»; la etiqueta dice por qué está, como las demás
// «cercana»: la mejor que empieza cerca cuando la primera empieza lejos. «sale_ya» es «sale antes que las demás», no «sale ahora»:
// «Sale ya» solo con «Salir ahora» y la salida a SALE_YA_MIN o menos; si no, «Sale antes» (decisión del equipo, revisor de #487; la
// valida el director)
export const ROLES = { menos_a_pie: 'Menos a pie', cercana: 'Desde cerca', mas_rapida: 'Más rápida', sale_ya: 'Sale antes', intermedia: 'Equilibrada', a_pie: 'Sin esperas' };
export const SALE_YA_MIN = 2;
// `ya`: el reloj ({ fecha, hora }) si se buscó con «Salir ahora»; null en otro caso
export function saleYa(it, ya, momento = null) {
  if (!ya || !/^\d{1,2}:\d{2}$/.test(it?.salida ?? '')) return false;
  const dias = momento?.fecha ? Math.round((Date.parse(`${ya.fecha}T12:00:00Z`) - Date.parse(`${momento.fecha}T12:00:00Z`)) / 86_400_000) : 0;
  const falta = aMin(it.salida) - (dias * 1440 + aMin(ya.hora));
  return falta >= 0 && falta <= SALE_YA_MIN;
}
export const tieneRol = (it) => typeof it?.rol === 'string';
// Lo que se anda por la calle (principio, transbordos y final), en minutos y metros que cuadran entre sí, y aparte los minutos de entrar y
// salir de las estaciones (`estacion`). Con `a_pie_total_m` y `a_pie_total_s` del planificador (sus segundos traen el acceso: se resta) o,
// si no vienen, la suma de los tramos. Desde la zona aproximada no cuenta el primer tramo (`a_pie_inicio_*`, que también trae el acceso
// de entrada: ese sí se sabe y sigue en `estacion`)
const entero = (x) => (Number.isFinite(x) && x >= 0 ? x : null);
const segAcceso = (x) => minutosAcceso(x) * 60;
export function andado(it, aprox = false) {
  const tramos = it.tramos || [], primero = tramos.findIndex((x) => x.tipo !== 'pie' && !esAcceso(x));
  const acc = tramos.filter(esAcceso).reduce((s, x) => s + segAcceso(x), 0);
  const accIni = tramos.filter((x, k) => esAcceso(x) && (primero < 0 || k < primero)).reduce((s, x) => s + segAcceso(x), 0);
  const [tm, ts] = [entero(it.a_pie_total_m), entero(it.a_pie_total_s)];
  if (tm != null && ts != null) {
    const [im, is] = aprox ? [entero(it.a_pie_inicio_m) ?? 0, Math.max(0, (entero(it.a_pie_inicio_s) ?? 0) - accIni)] : [0, 0];
    return { min: Math.round(Math.max(0, ts - acc - is) / 60), m: Math.max(0, tm - im), estacion: Math.round(acc / 60) };
  }
  return { min: minutosAPie(it, aprox), m: tramos.filter((x, k) => x.tipo === 'pie' && !esAcceso(x) && !pieIncierto(x, k, aprox))
    .reduce((s, x) => s + (Number(x.metros) || 0), 0), estacion: Math.round(acc / 60) };
}
// Con `alcance`, el bus ya ha pasado por la parada cercana cuando llegas y se le alcanza andando hasta otra: una línea lo explica
export function textoAlcance(it) {
  const a = it?.alcance, p = a?.parada_cercana, q = a?.parada_alcance;
  if (typeof p !== 'string' || typeof q !== 'string' || !p || !q) return '';
  return /^\d{1,2}:\d{2}$/.test(a.paso_cercana ?? '') ? t('En {p} pasa a las {h}, antes de que llegues; lo alcanzas en {q}', { p, q, h: horaReal(a.paso_cercana).hora })
    : t('En {p} pasa antes de que llegues; lo alcanzas en {q}', { p, q });
}
// «menos_a_pie» es la primera, pero no siempre la que menos anda: si la cercana tarda mucho, la primera es la alternativa (#488). Una
// etiqueta comparativa se compara con TODA la lista, con los minutos que se ven (calle + estación) (revisor de #487, vueltas 3 y 4):
//   ninguna otra anda menos → «Menos a pie»; alguna anda menos y todas llegan después → «Llega antes»; alguna anda menos y otra llega
//   antes → «Equilibrada»
const minutosAndados = (it) => { const a = andado(it); return a.min + a.estacion; };
function etiquetaMenosAPie(it, todas, criterio) {
  const otras = todas.filter((x) => x !== it), anda = minutosAndados(it);
  if (!otras.some((x) => minutosAndados(x) < anda)) return t(ROLES.menos_a_pie);
  if (!otras.some((x) => aMin(x.llegada) <= aMin(it.llegada))) return t('Llega antes');      // «Llega antes», estrictamente
  return equilibrada(it, todas, criterio) ? t(ROLES.intermedia) : '';
}
// #503: «Equilibrada» solo si lo es frente a TODA la lista: otra llega antes, otra anda menos y ninguna es mejor o igual en las dos cosas.
// Con un filtro puesto (otro criterio que «mejor»), nunca: la lista va por ese criterio y «equilibrada» lo contradice
export function equilibrada(it, todas, criterio = 'mejor') {
  if (criterio && criterio !== 'mejor') return false;
  const otras = todas.filter((x) => x !== it), anda = minutosAndados(it), llega = aMin(it.llegada);
  return otras.some((x) => aMin(x.llegada) < llega) && otras.some((x) => minutosAndados(x) < anda)
    && !otras.some((x) => aMin(x.llegada) <= llega && minutosAndados(x) <= anda);
}
// La etiqueta de la API, en palabras de quien viaja; un valor que no conocemos no se pinta (nunca afirmar lo que no se sabe).
// «Llega antes» no se pinta si otra de las opciones que se enseñan (`todas`) llega en el mismo minuto: no sería verdad
export function etiquetaOpcion(it, todas = [it], ya = null, momento = null, criterio = 'mejor') {
  if (tieneRol(it) && it.rol === 'menos_a_pie') return etiquetaMenosAPie(it, todas, criterio);
  if (it.rol === 'intermedia') return equilibrada(it, todas, criterio) ? t(ROLES.intermedia) : '';
  // «Más rápida» solo si llega antes que todas las demás de la lista; «Sale ya»/«Sale antes» solo si sale antes que todas (probador de
  // #488: Antiguo → Ondarreta, un bus «Más rápida» que llegaba después de ir andando). Si no, sin etiqueta
  const otras = todas.filter((x) => x !== it);
  if (it.rol === 'mas_rapida' && otras.some((x) => aMin(x.llegada) <= aMin(it.llegada))) return '';
  if (it.rol === 'sale_ya' && otras.some((x) => aMin(x.salida) <= aMin(it.salida))) return '';
  if (tieneRol(it)) return it.rol === 'sale_ya' && saleYa(it, ya, momento) ? t('Sale ya') : ROLES[it.rol] ? t(ROLES[it.rol]) : '';
  if (soloAndando(it)) return '';
  if (it.etiqueta === 'la más rápida') return todas.some((x) => x !== it && aMin(x.llegada) === aMin(it.llegada)) ? '' : t('Llega antes');
  if (it.etiqueta !== 'la más directa') return '';
  return transbordos(it) === 0 ? t('Sin transbordo') : t('Menos transbordos');
}
const transbordos = (it) => it.transbordos ?? Math.max(0, tramosVehiculo(it).length - 1);
// La lista se lee por la hora de llegada: antes la que llega antes; si empatan, la de menos transbordos (como Google Maps y
// Citymapper; #236), andando primero, luego la que deja salir más tarde, luego la que menos se anda y, al final, el orden
// de la API. Las horas crudas (24:05 va después de 23:50). Con `rol` (#486), el orden del planificador, tal cual
export function ordenarOpciones(its) {
  if ((its || []).some(tieneRol)) return [...its];       // el planificador ya las da en su orden («a_pie» puede ir primera)
  return (its || []).map((it, i) => ({ it, i })).sort((a, b) => aMin(a.it.llegada) - aMin(b.it.llegada)
    || transbordos(a.it) - transbordos(b.it)
    || Number(soloAndando(b.it)) - Number(soloAndando(a.it))
    || aMin(b.it.salida) - aMin(a.it.salida)
    || minutosAPie(a.it) - minutosAPie(b.it)
    || a.i - b.i).map((x) => x.it);
}
const punto = '<span class="adv-sep" aria-hidden="true">·</span>';

// Una fila por opción, como Maps o Citymapper:
//   11:03 – 11:22          19 min ›     salida de casa – llegada · duración
//   [T1] 11:18 · Kontxa-Zentroa          placas en orden · hora y parada del primer vehículo
//   (Llega antes) 15 min a pie · horario  etiqueta · total a pie · en directo u horario
export function htmlFila(it, i, todas = [it], aprox = false, momento = null, ya = null, criterio = 'mejor') {
  const v = tramosVehiculo(it), hora = horas(momento?.hora ?? it.salida);
  const abre = `<button type="button" class="adv-fila" id="adv-fila-${i}" data-i="${i}" aria-expanded="false" aria-controls="adv-det-${i}">`;
  const cierra = `<span class="chev" aria-hidden="true">›</span></button>
    <div class="adv-det" id="adv-det-${i}" role="region" aria-labelledby="adv-fila-${i}" hidden></div>`;
  const dura = `<span class="adv-dura">${textoDuracion(it.duracion_min)}</span>`;
  if (!v.length) {
    // Con `aprox`, solo «A pie»: ni duración, ni metros, ni «llegas» (la hora menos ahora daría la duración que no se sabe; revisor de #434)
    const m = it.caminando_m ?? (it.tramos || []).reduce((s, x) => s + (Number(x.metros) || 0), 0);
    const etq = etiquetaOpcion(it, todas, ya, momento, criterio);      // #486: con `rol`, también la de solo andar dice por qué está
    return `${abre}<span class="adv-hora"><span class="adv-rango">${t('A pie')}</span>${aprox ? '' : dura}</span>
      <span class="adv-que">${aprox ? '' : `${metros(m) ? `<span class="adv-pieza">${metros(m)}</span>${punto}` : ''}<span class="adv-pieza">${t('llegas {h}', { h: hora(it.llegada) })}</span>`}</span>${
      etq ? `<span class="adv-llega"><span class="adv-etiqueta">${esc(etq)}</span></span>` : ''}${cierra}`;
  }
  const salida = hora(it.salida), llegada = hora(it.llegada) + marcaAprox(llegadaAprox(it, momento));
  // Q43 (#446, el director): desde la zona aproximada no hay «Sal a las» ni duración (salen del paseo inventado): «bus 11:18 → llegas 11:40»
  const rango = aprox ? `<span class="adv-rango">${t('llegas {h}', { h: llegada })}</span>`     // «llegas», visible: sola, la hora no se entiende
    : `<span class="adv-rango"><span class="adv-sal">${oido('Sal a las {h}', salida)}</span><span aria-hidden="true"> – </span>${oido('llegas {h}', llegada)}</span>`;
  // La hora de subir y la parada van en el mismo texto: si el nombre es largo, parte el nombre y no deja un «·» suelto
  const primero = v[0], subir = aprox || primero.salida !== it.salida ? `<span class="adv-pieza">${hora(primero.salida)}${marcaAprox(horaAprox(primero, primero.salida, momento))}</span> ${punto} ` : '';
  const placas = v.map(placa).join('<span class="adv-tras" aria-hidden="true">›</span>');
  const que = `<span class="adv-placas">${placas}</span><span class="adv-desde">${subir}${oido('desde {p}', esc(primero.desde.nombre), 'p')}</span>`;
  // Con `aprox`, tampoco el total a pie: solo quedaría el último tramo y se leía como el total (probador, #446)
  // #486: con `rol`, lo andado en minutos y metros («Más rápida · 18 min a pie · 1,3 km») y, si se alcanza el bus más adelante, por qué
  // El acceso a las estaciones, aparte («+6 min estación»): así los minutos a pie cuadran con los metros (revisor de #487)
  const etq = etiquetaOpcion(it, todas, aprox ? null : ya, momento, criterio), a = andado(it);
  const pie = aprox ? 0 : a.min, m = tieneRol(it) && a.m && pie > 0 ? metros(a.m) : '';
  const pies = [etq && `<span class="adv-etiqueta">${esc(etq)}</span>`, pie > 0 && `<span class="adv-pieza">${esc(t('{n} min a pie', { n: pie }))}</span>`,
    m && `<span class="adv-pieza">${esc(m)}</span>`, a.estacion > 0 && `<span class="adv-pieza">${esc(t('+{n} min estación', { n: a.estacion }))}</span>`,
    etiqueta(enDirecto(v))].filter(Boolean);
  const alcance = textoAlcance(it);
  return `${alcance ? abre.replace('class="adv-fila"', 'class="adv-fila adv-con-alcance"') : abre}<span class="adv-hora">${rango}${aprox ? '' : dura}</span><span class="adv-que">${que}</span>
    <span class="adv-llega">${pies.join('')}</span>${alcance ? `<span class="adv-alcance">${esc(alcance)}</span>` : ''}${cierra}`;
}
// La lista envejece (#236): cada REVISION_MS, mientras se ve, se marca la opción cuya hora de salir de casa ya pasó (con la
// fecha pedida: a las 00:10, la salida 24:05 del día de servicio anterior ya pasó). Andando no caduca: se sale cuando se quiere.
// La lista no se vuelve a pedir sola: lo hace «Actualizar»
export const REVISION_MS = 30_000;
// Desde la zona aproximada (`aprox`), la salida de casa sale del paseo inventado: cuenta la del primer vehículo (revisor de #447)
export function salidaPasada(it, momento, ahora, aprox = false) {
  if (!it || !momento || !ahora || soloAndando(it)) return false;
  const dias = Math.round((Date.parse(`${ahora.fecha}T12:00:00Z`) - Date.parse(`${momento.fecha}T12:00:00Z`)) / 86_400_000);
  const salida = aprox ? tramosVehiculo(it)[0]?.salida ?? it.salida : it.salida;
  return aMin(salida) < dias * 1440 + aMin(ahora.hora);
}
// Se revisa un viaje de hoy, de antes (la app abierta desde anoche) o de mañana: a las 23:50, «+30 min» ya es de mañana y
// caduca a las 00:20. Uno de pasado mañana o más tarde no puede caducar mientras se mira
export const hayQueRevisar = (momento, ahora) => !!momento && !!ahora && momento.fecha <= sumarDias(ahora.fecha, 1);
// «Actualizar» con «Salir a las…» cuyo momento (día y hora) ya pasó, pide desde ahora. Pedirlo igual saltaría a mañana (hoy) o
// pediría esta noche lo de anoche (elegido ayer a las 23:30 y actualizado a las 00:05: momentoPedido lleva un día pasado a hoy)
export const cuandoAlActualizar = (cuando, ahora, eleccion) => (conHora(cuando) && eleccion
  && `${eleccion.fecha} ${eleccion.hora}` < `${ahora.fecha} ${ahora.hora}` ? 'ahora' : cuando);
// La revisión periódica: como mucho un intervalo vivo; `arrancar(false)` y `parar()` no dejan ninguno
export function crearRevision(revisar, cada = REVISION_MS, reloj = globalThis) {
  let id = 0;
  const parar = () => { if (id) reloj.clearInterval(id); id = 0; };
  return { parar, arrancar(si) { parar(); if (si) id = reloj.setInterval(revisar, cada); }, get activa() { return id !== 0; } };
}

// Cuánto desplazar la hoja (en px de la hoja; con «Texto grande» hay zoom) para ver la primera opción sin un trozo suelto
// de la nota encima («3 opciones», a veces con un aviso de varias líneas). Entradas: bordes en px de pantalla.
//  - Si con la nota entera a la vista la primera fila sigue a FILA_CERCA px del borde o menos, se alinea con la nota.
//  - Si no (nota larga o letra grande), manda la fila: la nota sale entera por arriba (su borde de abajo en el borde).
//  - Sin nota, la primera fila con 8 px de aire.
export const FILA_CERCA = 28;
export function desplazarALista({ cuerpo, nota = null, notaFin = null, fila, zoom = 1 }) {
  const z = zoom || 1;
  if (fila == null) return 0;
  if (nota == null) return (fila - cuerpo) / z - 8;
  if (fila - nota + 4 * z <= FILA_CERCA) return (nota - cuerpo) / z - 4;
  return ((notaFin ?? fila) - cuerpo) / z;
}
// #553 (dirección): el detalle de una opción es una cronología limpia, como Google Maps con lo de Garaiz. Arriba, la duración, la
// llegada y las fichas del recorrido (andar 19 › [13] › andar 5); debajo, una cosa por fila con la hora a la derecha: la salida, cada
// paseo («Camina 19 min (1,3 km)»), cada vehículo con una barra de su color de la parada de subida a la de bajada (dentro, línea y
// sentido, si es en directo, con retraso o según horario y «en N min»; las paradas que se pasan, plegadas) y la llegada. El raíl
// repite el dibujo del mapa: punteado gris a pie, color de la línea en el vehículo, ● salida y ■ destino. Sin operador (lo dicen la
// placa y el color), sin «otras salidas». Desde la zona aproximada, sin lo que sale del paseo inventado (Q43). Nada se repite (probador):
// la fila de la opción, abierta, se queda en su ⌄ (CSS) y la cabecera da duración y llegada; un paseo de RELLENO_M o menos y 1 min
// o menos (cruzar a la parada de al lado) no lleva fila ni ficha. El acceso a las estaciones, siempre
export const EN_MIN_MAX = 60, RELLENO_M = 50;
export const relleno = (x) => x?.tipo === 'pie' && !esAcceso(x) && Number(x.metros) < RELLENO_M && (Number(x.minutos) || 0) <= 1;
// «en 23 min» o «ahora», solo si sale dentro de EN_MIN_MAX; pasado o lejos, nada. Caduca: planifica.js lo repinta con la revisión
export const textoFalta = (h, momento = null, ya = relojMadrid()) => { const f = faltaHasta(h, momento, ya);
  return f < 0 || f > EN_MIN_MAX ? '' : f === 0 ? t('ahora') : t('en {n} min', { n: f }); };
const PIE = '<svg class="vj-pie" viewBox="0 0 24 24" aria-hidden="true"><circle cx="13.5" cy="4" r="2.2"/><path d="M12.5 8 10 15l3.5 3v4M10.5 15l-2.5 7M12.5 8l4 4M12.5 8 8.5 10.5V14"/></svg>';
const dist = (m) => metros(Math.round(m / 10) * 10).replace(' ', '\u00a0');     // 996 m es «1,0 km», no «1000 m»
const textoPie = (x, k, aprox) => { const n = Math.max(1, Number(x.minutos) || 0), m = Number(x.metros) > 0 ? dist(x.metros) : '';
  return pieIncierto(x, k, aprox) ? t('A pie') : m ? t('Camina {n} min ({m})', { n, m }) : t('Camina {n} min', { n }); };
function fichas(it, aprox, cola = '') {
  const f = (it.tramos || []).flatMap((x, k) => (esAcceso(x) ? [] : x.tipo !== 'pie' ? [placa(x)]
    : pieIncierto(x, k, aprox) ? [`<span class="vj-ficha">${PIE}<span class="sr">${esc(t('A pie'))}</span></span>`]
      : !relleno(x) || !tramosVehiculo(it).length ? [`<span class="vj-ficha">${PIE}<span aria-hidden="true">${Math.max(1, Number(x.minutos) || 0)}</span><span class="sr">${
        esc(t('{n} min a pie', { n: Math.max(1, Number(x.minutos) || 0) }))}</span></span>`] : []));
  return `<p class="vj-fichas">${f.join('<span class="vj-tras" aria-hidden="true">›</span>')}${cola}</p>`;
}
const fila = (clase, nombre, h, marca = '') => `<li class="vj-punto ${clase}">${marca}<span class="vj-nombre">${esc(nombre)}</span><span class="vj-h">${h}</span></li>`;
const minTramo = (x) => Math.max(0, aMin(x.llegada) - aMin(x.salida));
function paradasPlegadas(x) {
  const n = Number(x.paradas) || 0, m = minTramo(x), txt = esc(n === 1 ? t('1 parada ({m} min)', { m }) : t('{n} paradas ({m} min)', { n, m }));
  const lista = Array.isArray(x.intermedias) ? x.intermedias.filter((p) => typeof p?.nombre === 'string' && p.nombre) : [];
  if (!lista.length) return n > 0 ? `<p class="vj-paradas">${txt}</p>` : '';
  return `<details class="vj-paradas"><summary>${txt}</summary><ol>${lista.map((p) => `<li>${esc(p.nombre)}</li>`).join('')}</ol></details>`;
}
export function htmlDetalle(it, destino, aprox = false, momento = null, origen = '', ya = relojMadrid()) {
  const hora = horas(momento?.hora ?? it.salida), tramos = it.tramos || [], v = tramosVehiculo(it), andando = !v.length;
  // #553: «23 min · Llegada 11:27» en una línea y debajo las fichas; la fila abierta se queda en su ⌄ (CSS), sin repetir la salida.
  // «Hora de salir pasada» va a la derecha de las fichas, siempre en su sitio y oculta (`.vj-pasada`; planifica.js la enciende): aparece sin mover nada (#247)
  const llega = aprox && andando ? '' : hora(it.llegada) + marcaAprox(llegadaAprox(it, momento));     // andando desde ±5 km, la llegada tampoco se sabe
  const linea = [aprox ? '' : `<span class="vj-min">${textoDuracion(it.duracion_min)}</span>`, llega ? `<span class="vj-llega">${t('Llegada {h}', { h: llega })}</span>` : '']
    .filter(Boolean).join('<span class="vj-sep" aria-hidden="true"> · </span>');
  const cab = `<div class="vj-cab">${linea ? `<p class="vj-dura">${linea}</p>` : ''}${fichas(it, aprox, andando ? '' : `<span class="vj-pasada" aria-hidden="true">${esc(t('Hora de salir pasada'))}</span>`)}</div>${
    esFestivoEstimado(it, tramos) ? `<p class="vj-aviso">${esc(t('Festivo, horario estimado'))}</p>` : ''}`;
  const alcance = textoAlcance(it);
  const filas = tramos.map((x, k) => {
    if (esAcceso(x)) return `<li class="adv-pie adv-acceso">${esc(t(x.accion === 'salir' ? '{n} min · salir de la estación' : '{n} min · bajar al andén', { n: minutosAcceso(x) }))}</li>`;
    if (x.tipo === 'pie') {
      const sale = k === 0 ? fila('vj-origen', origen || t('Salida'), pieIncierto(x, k, aprox) ? '' : hora(x.salida), `<span class="vj-marca">${svgExtremo('origen')}</span>`) : '';
      return !relleno(x) || pieIncierto(x, k, aprox) || andando ? `${sale}<li class="adv-pie">${esc(textoPie(x, k, aprox))}</li>` : sale;
    }
    const en = textoFalta(x.salida, momento, ya);
    const estado = etiquetaSalida({ tiempo_real: x.tiempo_real, retraso_s: Number.isFinite(x.retraso_salida_min) ? x.retraso_salida_min * 60 : null });
    return `<li class="adv-bus" style="--c:${esc(fondoLegible(colorTramo(x)))}">
      <div class="vj-sube"><span class="vj-nombre">${esc(x.desde.nombre)}</span><span class="vj-h vj-h-grande">${hora(x.salida)}${marcaAprox(horaAprox(x, x.salida, momento))}</span></div>
      <div class="vj-dentro"><p class="vj-linea">${placa(x)} <span>${esc(t('hacia {d}', { d: x.destino_linea }))}</span></p>
        <p class="vj-estado">${estado}${en ? `<span class="vj-en" data-h="${esc(x.salida)}">${en}</span>` : ''}</p>${
        alcance && x === v[0] ? `<p class="vj-alcance">${esc(alcance)}</p>` : ''}</div>
      ${paradasPlegadas(x)}
      <div class="vj-baja"><span class="vj-nombre">${esc(x.hasta.nombre)}</span><span class="vj-h">${hora(x.llegada)}${marcaAprox(horaAprox(x, x.llegada, momento))}</span></div></li>`;
  }).join('');
  const fin = llega && hora(it.llegada) + marcaAprox(llegadaAprox(it, momento));     // «(+1 día)», si toca, ya lo lleva la cabecera
  return `${cab}<ol class="adv-pasos vj-crono">${filas}${fila('adv-fin', destino, fin, `<span class="vj-marca">${svgExtremo('destino')}</span>`)}</ol>
    <button type="button" class="boton-borde adv-ver">${t('Ver en el mapa')}</button>`;
}
// La nota honesta sale de las opciones que se enseñan: sin tiempo real en ninguna, lo dice; con parte, dice cuáles lo llevan.
// #500: si el plan, una opción o un tramo es de un festivo estimado (`servicio_estimado`), lo añade
export function notaHonesta(itinerarios, plan = null) {
  const v = itinerarios.flatMap(tramosVehiculo), con = v.filter((x) => x.tiempo_real).length;
  const festivo = esFestivoEstimado(plan, itinerarios, itinerarios.flatMap((it) => it.tramos || [])) ? textoFestivoEstimado() : '';
  const tr = !v.length || con === v.length ? '' : con ? t('Las horas «{x}» llevan tiempo real; el resto, según horario.', { x: t('en directo') })
    : t('Horas según horario. El tiempo real aparece cuando el bus está en marcha.');
  return [tr, festivo].filter(Boolean).join(' ');
}
