/* Horarios de la ficha de una línea (C5): hoy y los seis días siguientes, desde cualquier parada del sentido elegido,
   con el servicio reducido o sin servicio de cada día. El día, la parada y los textos son funciones puras; la carga
   (/api/plan/horario) se pide al abrir el desplegable, no antes, y se guarda por línea y fecha. */
import { esc } from './util.js';
import { esFestivoEstimado, textoFestivoEstimado } from './salidas.js';

export const DIAS_SEMANA = { es: ['dom', 'lun', 'mar', 'mié', 'jue', 'vie', 'sáb'], eu: ['ig.', 'al.', 'ar.', 'az.', 'og.', 'or.', 'lr.'],
  en: ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'] };
export const claveHorario = (d, fecha) => `${d.operador}:${d.linea}:${fecha || ''}`;
// La regla de los días (#480), la misma en toda la app: «hoy» es la fecha de reloj de Europe/Madrid (no la del móvil ni el día de
// servicio, que a las 00:30 aún es ayer); «Mañana», la siguiente; el resto, «lun 21». Se decide por la fecha, nunca por el puesto
// en una lista (el servidor puede empezarla por ayer: a las 00:03 salía «Hoy · Mañana · lun 21» siendo ya domingo 20)
export const ZONA = 'Europe/Madrid';
export function relojMadrid(instante = new Date()) {
  const p = Object.fromEntries(new Intl.DateTimeFormat('en-GB', { timeZone: ZONA, year: 'numeric', month: '2-digit', day: '2-digit',
    hour: '2-digit', minute: '2-digit', hourCycle: 'h23' }).formatToParts(instante).map((x) => [x.type, x.value]));
  return { fecha: `${p.year}-${p.month}-${p.day}`, hora: `${p.hour}:${p.minute}` };
}
export const diasEntre = (desde, hasta) => Math.round((Date.parse(`${hasta}T12:00:00Z`) - Date.parse(`${desde}T12:00:00Z`)) / 86_400_000);
export const nombreDia = (fecha) => { const f = new Date(`${fecha}T12:00:00Z`); return `${(DIAS_SEMANA[idioma] || DIAS_SEMANA.es)[f.getUTCDay()]} ${f.getUTCDate()}`; };
export function textoDia(fecha, hoy = relojMadrid().fecha) {
  const n = diasEntre(hoy, fecha);
  return n === 0 ? t('Hoy') : n === 1 ? t('Mañana') : nombreDia(fecha);
}
// La hora de reloj de Gipuzkoa («07:05»), aunque el móvil esté en otra zona
export const hhmm = (f = new Date()) => relojMadrid(f).hora;
// La parada de la que se enseñan las horas: la elegida, si no la más cercana a ti, si no la primera con horas
export const paradaElegida = (conHoras, elegidaId, cercaId) => conHoras.find((p) => p.id === elegidaId) || conHoras.find((p) => p.id === cercaId) || conHoras[0];
// Índice de la próxima salida de hoy (-1 si el día no es hoy o ya no quedan). Las horas van en el orden del servidor y una que
// baja («23:34» → «00:04») es de pasada la medianoche: se cuentan seguidas, para que a las 23:50 la próxima sea la de las 00:04
const minutosSeguidos = (horas) => { let dia = 0, antes = -1; return horas.map((x) => { const [a, b] = String(x).split(':').map(Number), m = a * 60 + b;
  if (m < antes) dia += 1440; antes = m; return dia + m; }); };
export function indiceProxima(horas, ahora, esHoy) {
  if (!esHoy) return -1;
  const [a, b] = String(ahora).split(':').map(Number);
  return minutosSeguidos(horas).findIndex((m) => m >= a * 60 + b);
}
// El día que se enseña: el elegido si sigue en el futuro; si no (ninguno, o la app abierta desde ayer), hoy
export const diaVigente = (elegido, hoy) => (elegido && elegido > hoy ? elegido : hoy);

export function crearHorarios({ vl }) {
  const $ = (s) => document.querySelector(s);

  async function cargarHorario(d, fecha) {
    const clave = claveHorario(d, fecha);
    if (vl.horarios[clave]) return;
    vl.horarios[clave] = { cargando: true };
    const q = new URLSearchParams({ operador: d.operador, linea: d.linea, fecha });
    try {
      let r = await fetch(`/api/plan/horario?${q}`);
      if (r.status === 422 && fecha === relojMadrid().fecha) r = await fetch(`/api/plan/horario?${new URLSearchParams({ operador: d.operador, linea: d.linea })}`);   // reloj del móvil desfasado
      vl.horarios[clave] = r.ok ? await r.json() : { error: r.status === 503 ? t('Preparando el horario de ese día…') : t('No se pudo cargar el horario.') };
      if (r.status === 503) setTimeout(() => { delete vl.horarios[clave]; }, 30000);
    } catch { vl.horarios[clave] = { error: t('No se pudo cargar el horario.') }; }
    if (vl.detalle === d) pintarHorario();
  }
  function pintarHorario() {
    const caja = $('#vl-horario-cuerpo'), d = vl.detalle;
    if (!caja || !d) return;
    caja.innerHTML = htmlHorario(d, d.sentidos[vl.sentido], hhmm());
    activarHorario();
    const elegido = caja.querySelector('.vl-dia[aria-selected="true"]');   // el día elegido, siempre a la vista en la fila
    if (elegido) elegido.parentElement.scrollLeft = elegido.offsetLeft - (elegido.parentElement.clientWidth - elegido.offsetWidth) / 2;
  }
  function htmlHorario(d, s, hhmmAhora, hoy = relojMadrid().fecha) {
    const dia = diaVigente(vl.dia, hoy), h = vl.horarios[claveHorario(d, dia)];
    if (!h || h.cargando) {
      if (vl.abierto === 'horarios') cargarHorario(d, dia);
      return `<p class="vl-nota">${t('Cargando…')}</p>`;
    }
    const dias = (h.dias || vl.dias || []).filter((x) => x.fecha >= hoy);     // un día ya pasado no se ofrece
    if (h.dias) vl.dias = h.dias;
    const chips = dias.length ? `<div class="vl-dias" role="tablist" aria-label="${t('Día')}">${dias.map((x) =>
      `<button role="tab" class="vl-dia ${x.estado}" data-fecha="${x.fecha}" aria-selected="${x.fecha === dia}">${textoDia(x.fecha, hoy)}${
        x.estado === 'normal' ? '' : `<small>${x.estado === 'reducido' ? t('reducido') : t('sin servicio')}</small>`}</button>`).join('')}</div>` : '';
    if (h.error) return `${chips}<p class="vl-nota">${esc(h.error)}</p>`;
    // #500: el festivo estimado va en el mismo aviso del día (sin servicio, reducido) o solo, si el día es normal. Hoy, si la ficha
    // ya lo dice arriba (`d` de /linea, de hoy), no se repite
    const festivo = esFestivoEstimado(h) && !(dia === hoy && d.servicio_hoy !== false && esFestivoEstimado(d));
    const avisoDia = (texto) => { const x = [texto, festivo && textoFestivoEstimado()].filter(Boolean);
      return x.length ? `<p class="vl-aviso-dia">${x.join('<br>')}</p>` : ''; };
    if (h.estado === 'sin_servicio' || !h.sentidos.length) return `${chips}${avisoDia(t('Sin servicio este día.'))}`;
    const sh = h.sentidos.find((x) => x.destino === s.destino) || h.sentidos[0];
    const conHoras = sh.paradas.filter((p) => p.horas.length);
    const cerca = vl.cerca?.sentidos?.find((x) => x.destino === s.destino)?.parada?.id;
    const elegida = paradaElegida(conHoras, vl.paradaHorario, cerca);
    if (!elegida) return `${chips}${avisoDia(t('Sin servicio este día.'))}`;
    const normal = Math.max(...dias.map((x) => x.salidas));
    const aviso = avisoDia(h.estado === 'reducido' ? t('Servicio reducido. {n} salidas (un día normal, {m}).', { n: h.salidas ?? dias.find((x) => x.fecha === h.fecha)?.salidas, m: normal }) : '');
    const esHoy = dia === hoy;
    const proxima = indiceProxima(elegida.horas, hhmmAhora, esHoy);
    return `${chips}${aviso}
      <label class="vl-desde">${t('Desde')} <select id="vl-hor-parada">${conHoras.map((p) =>
        `<option value="${esc(p.id)}"${p === elegida ? ' selected' : ''}>${esc(p.nombre)}</option>`).join('')}</select></label>
      <div class="vl-horas">${elegida.horas.map((x, i) => `<span class="${esHoy && proxima >= 0 && i < proxima ? 'pasada' : i === proxima ? 'siguiente' : ''}">${x}</span>`).join('')}</div>`;
  }
  function activarHorario() {
    document.querySelectorAll('.vl-dia').forEach((b) => b.addEventListener('click', () => {
      vl.dia = b.dataset.fecha === relojMadrid().fecha ? null : b.dataset.fecha;
      pintarHorario();
    }));
    $('#vl-hor-parada')?.addEventListener('change', (e) => { vl.paradaHorario = e.target.value; pintarHorario(); });
  }

  return { pintarHorario, htmlHorario, activarHorario };
}
