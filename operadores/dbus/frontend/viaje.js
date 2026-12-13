/* «¿A dónde vas?» (#203): lo puro de programar una salida. El momento que se pide (Ahora, +30 min, +1 h o un día y una
   hora), las horas de madrugada (el planificador da 24:21, 25:03… del día de servicio), la fila y el detalle de cada
   opción y la nota honesta, calculada con las opciones que se enseñan. Sin DOM ni Leaflet: se prueba en Node. */
import { esc, color, metros } from './util.js';
import { tintaSobre } from './salidas.js';
import { textoDia } from './horarios.js';

export const ZONA = 'Europe/Madrid', DIAS_ELEGIBLES = 7, MAX_REINTENTOS = 8;
const dos = (n) => String(n).padStart(2, '0');
const aMin = (h) => { const [a, b] = String(h).split(':').map(Number); return a * 60 + b; };

// La fecha y la hora de Gipuzkoa en un instante: el móvil puede estar en otra zona horaria
export function ahoraEn(instante = new Date()) {
  const p = Object.fromEntries(new Intl.DateTimeFormat('en-GB', { timeZone: ZONA, year: 'numeric', month: '2-digit', day: '2-digit',
    hour: '2-digit', minute: '2-digit', hourCycle: 'h23' }).formatToParts(instante).map((x) => [x.type, x.value]));
  return { fecha: `${p.year}-${p.month}-${p.day}`, hora: `${p.hour}:${p.minute}` };
}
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
export function momentoPedido(cuando, ahora, eleccion) {
  if (cuando !== 'elegir' || !eleccion) return { ...sumarMin(ahora, MINUTOS_CUANDO[cuando] ?? 0), salto: false };
  const fecha = eleccion.fecha < ahora.fecha ? ahora.fecha : eleccion.fecha;
  if (fecha === ahora.fecha && aMin(eleccion.hora) < aMin(ahora.hora)) return { fecha: sumarDias(fecha, 1), hora: eleccion.hora, salto: true };
  return { fecha, hora: eleccion.hora, salto: false };
}
// «Ver el primero del día siguiente»: el día después del pedido desde las 00:00 (los búhos de esa madrugada cuentan); null si se sale de los 7 días
export function primeroDelDiaSiguiente(momento, hoy) {
  const fecha = sumarDias(momento.fecha, 1);
  return diasElegibles(hoy).includes(fecha) ? { fecha, hora: '00:00' } : null;
}
// «Hoy · 18:30», «Mañana · 08:00», «lun 14 · 08:00»: el subtítulo de la hoja recogida
export function textoMomento(momento, hoy) {
  const i = diasElegibles(hoy).indexOf(momento.fecha);
  return `${i < 0 ? momento.fecha : textoDia(momento.fecha, i)} · ${momento.hora}`;
}
export const consultaPlan = (desde, hasta, m) => new URLSearchParams({ desde, hasta, fecha: m.fecha, hora: m.hora }).toString();
// Cuánto esperar antes de volver a pedir un día que se está preparando (Retry-After, entre 3 y 30 s; sin cabecera, 10)
export const esperaReintento = (cabecera) => { const s = Number(cabecera); return Number.isFinite(s) && s > 0 ? Math.min(30, Math.max(3, s)) : 10; };

// El planificador da la madrugada del día de servicio como 24:21: se enseña la hora de reloj (00:21) y cuántos días después es
export function horaReal(h) {
  const m = aMin(h);
  return { hora: `${dos(Math.floor(m / 60) % 24)}:${dos(m % 60)}`, dias: Math.floor(m / 1440) };
}
// Las horas de una opción, en orden: «(+1 día)» va en la primera que cruza la medianoche, no en todas
function horas() {
  let marcada = false;
  return (h) => {
    const r = horaReal(h), marca = r.dias > 0 && !marcada;
    if (r.dias > 0) marcada = true;
    return `<time>${r.hora}</time>${marca ? ` <small class="adv-dia">${t('(+1 día)')}</small>` : ''}`;
  };
}
export const tramosVehiculo = (it) => (it.tramos || []).filter((x) => x.tipo !== 'pie');
// «en directo» solo si cada vehículo de la opción lleva tiempo real; si no, «horario» (nunca más de lo que se sabe)
export const enDirecto = (lista) => lista.length > 0 && lista.every((x) => x.tiempo_real);
const etiqueta = (directo) => (directo ? `<small class="etq etq-directo">${t('en directo')}</small>` : `<small class="etq etq-horario">${t('horario')}</small>`);
export const colorTramo = (x) => x.color || color(x.linea);
const placa = (x) => { const c = colorTramo(x); return `<span class="placa-linea" style="--c:${esc(c)};color:${tintaSobre(c)}">${esc(x.linea)}</span>`; };

// Una fila por opción: «18:34 · [29] desde Okendo · llegas 18:52 · horario» (la hora es la de subir al primer vehículo)
export function htmlFila(it, i) {
  const v = tramosVehiculo(it), hora = horas();
  const cuando = v.length ? hora(v[0].salida) : hora(it.salida);
  const que = v.length ? `<span class="adv-placas">${v.map(placa).join('')}</span> <span class="adv-desde">${esc(t('desde {p}', { p: v[0].desde.nombre }))}</span>`
    : `<span class="adv-desde">${esc(t('{n} min a pie', { n: it.duracion_min }))}</span>`;
  return `<button type="button" class="adv-fila" id="adv-fila-${i}" data-i="${i}" aria-expanded="false" aria-controls="adv-det-${i}">
    <span class="adv-hora">${cuando}</span><span class="adv-que">${que}</span>
    <span class="adv-llega">${t('llegas {h}', { h: hora(it.llegada) })}${v.length ? ` ${etiqueta(enDirecto(v))}` : ''}</span><span class="chev" aria-hidden="true">›</span></button>
    <div class="adv-det" id="adv-det-${i}" role="region" aria-labelledby="adv-fila-${i}" hidden></div>`;
}
// El itinerario de una opción, paso a paso, y «Ver en el mapa»
export function htmlDetalle(it, destino) {
  const hora = horas();
  const pasos = (it.tramos || []).map((x) => (x.tipo === 'pie'
    ? `<li class="adv-pie"><span class="adv-h">${hora(x.salida)}</span><span>${esc(t('{n} min a pie', { n: x.minutos }))} · ${metros(x.metros)} → ${esc(x.hasta.nombre)}</span></li>`
    : `<li class="adv-bus"><span class="adv-h">${hora(x.salida)}</span><span>${placa(x)} ${esc(t('hacia {d}', { d: x.destino_linea }))}
        <small>${esc(x.desde.nombre)} → ${esc(x.hasta.nombre)} · ${esc(x.paradas === 1 ? t('1 parada') : t('{n} paradas', { n: x.paradas }))} · ${esc(x.operador)}</small>${etiqueta(!!x.tiempo_real)}</span></li>`)).join('');
  return `<ol class="adv-pasos">${pasos}<li class="adv-fin"><span class="adv-h">${hora(it.llegada)}</span><span>${esc(destino)}</span></li></ol>
    <button type="button" class="boton-borde adv-ver">${t('Ver en el mapa')}</button>`;
}
// La nota honesta sale de las opciones que se enseñan: sin tiempo real en ninguna, lo dice; con parte, dice cuáles lo llevan
export function notaHonesta(itinerarios) {
  const v = itinerarios.flatMap(tramosVehiculo), con = v.filter((x) => x.tiempo_real).length;
  if (!v.length || con === v.length) return '';
  return con ? t('Las horas «{x}» llevan tiempo real; el resto, según horario.', { x: t('en directo') })
    : t('Horas según horario. El tiempo real aparece cuando el bus está en marcha.');
}
