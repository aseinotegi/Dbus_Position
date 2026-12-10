/* Horarios de la ficha de una línea (C5): hoy y los seis días siguientes, desde cualquier parada del sentido elegido,
   con el servicio reducido o sin servicio de cada día. El día, la parada y los textos son funciones puras; la carga
   (/api/plan/horario) se pide al abrir el desplegable, no antes, y se guarda por línea y fecha. */
import { esc } from './util.js';

export const DIAS_SEMANA = { es: ['dom', 'lun', 'mar', 'mié', 'jue', 'vie', 'sáb'], eu: ['ig.', 'al.', 'ar.', 'az.', 'og.', 'or.', 'lr.'],
  en: ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'] };
export const claveHorario = (d, fecha) => `${d.operador}:${d.linea}:${fecha || ''}`;
export function textoDia(fecha, i) {
  if (i === 0) return t('Hoy');
  if (i === 1) return t('Mañana');
  const f = new Date(`${fecha}T12:00:00`);
  return `${(DIAS_SEMANA[idioma] || DIAS_SEMANA.es)[f.getDay()]} ${f.getDate()}`;
}
export const hhmm = (f) => `${String(f.getHours()).padStart(2, '0')}:${String(f.getMinutes()).padStart(2, '0')}`;
// La parada de la que se enseñan las horas: la elegida, si no la más cercana a ti, si no la primera con horas
export const paradaElegida = (conHoras, elegidaId, cercaId) => conHoras.find((p) => p.id === elegidaId) || conHoras.find((p) => p.id === cercaId) || conHoras[0];
// Índice de la próxima salida de hoy (-1 si el día no es hoy o ya no quedan): las horas son «HH:MM» y se comparan como texto
export const indiceProxima = (horas, ahora, esHoy) => (esHoy ? horas.findIndex((x) => x >= ahora) : -1);

export function crearHorarios({ vl }) {
  const $ = (s) => document.querySelector(s);

  async function cargarHorario(d, fecha) {
    const clave = claveHorario(d, fecha);
    if (vl.horarios[clave]) return;
    vl.horarios[clave] = { cargando: true };
    const q = new URLSearchParams({ operador: d.operador, linea: d.linea });
    if (fecha) q.set('fecha', fecha);
    try {
      const r = await fetch(`/api/plan/horario?${q}`);
      vl.horarios[clave] = r.ok ? await r.json() : { error: r.status === 503 ? t('Preparando el horario de ese día…') : t('No se pudo cargar el horario.') };
      if (r.status === 503) setTimeout(() => { delete vl.horarios[clave]; }, 30000);
    } catch { vl.horarios[clave] = { error: t('No se pudo cargar el horario.') }; }
    if (vl.detalle === d) pintarHorario();
  }
  function pintarHorario() {
    const caja = $('#vl-horario-cuerpo'), d = vl.detalle;
    if (!caja || !d) return;
    caja.innerHTML = htmlHorario(d, d.sentidos[vl.sentido], hhmm(new Date()));
    activarHorario();
    const elegido = caja.querySelector('.vl-dia[aria-selected="true"]');   // el día elegido, siempre a la vista en la fila
    if (elegido) elegido.parentElement.scrollLeft = elegido.offsetLeft - (elegido.parentElement.clientWidth - elegido.offsetWidth) / 2;
  }
  function htmlHorario(d, s, hhmmAhora) {
    const h = vl.horarios[claveHorario(d, vl.dia)];
    if (!h || h.cargando) {
      if (vl.abierto === 'horarios') cargarHorario(d, vl.dia);
      return `<p class="vl-nota">${t('Cargando…')}</p>`;
    }
    const dias = h.dias || vl.dias || [];
    if (h.dias) vl.dias = h.dias;
    const chips = dias.length ? `<div class="vl-dias" role="tablist" aria-label="${t('Día')}">${dias.map((x, i) =>
      `<button role="tab" class="vl-dia ${x.estado}" data-fecha="${x.fecha}" aria-selected="${x.fecha === (vl.dia || dias[0].fecha)}">${textoDia(x.fecha, i)}${
        x.estado === 'normal' ? '' : `<small>${x.estado === 'reducido' ? t('reducido') : t('sin servicio')}</small>`}</button>`).join('')}</div>` : '';
    if (h.error) return `${chips}<p class="vl-nota">${esc(h.error)}</p>`;
    if (h.estado === 'sin_servicio' || !h.sentidos.length) return `${chips}<p class="vl-aviso-dia">${t('Sin servicio este día.')}</p>`;
    const sh = h.sentidos.find((x) => x.destino === s.destino) || h.sentidos[0];
    const conHoras = sh.paradas.filter((p) => p.horas.length);
    const cerca = vl.cerca?.sentidos?.find((x) => x.destino === s.destino)?.parada?.id;
    const elegida = paradaElegida(conHoras, vl.paradaHorario, cerca);
    if (!elegida) return `${chips}<p class="vl-aviso-dia">${t('Sin servicio este día.')}</p>`;
    const normal = Math.max(...dias.map((x) => x.salidas));
    const aviso = h.estado === 'reducido' ? `<p class="vl-aviso-dia">${t('Servicio reducido: {n} salidas (un día normal, {m}).', { n: h.salidas ?? dias.find((x) => x.fecha === h.fecha)?.salidas, m: normal })}</p>` : '';
    const esHoy = !vl.dia || vl.dia === dias[0]?.fecha;
    const proxima = indiceProxima(elegida.horas, hhmmAhora, esHoy);
    return `${chips}${aviso}
      <label class="vl-desde">${t('Desde')} <select id="vl-hor-parada">${conHoras.map((p) =>
        `<option value="${esc(p.id)}"${p === elegida ? ' selected' : ''}>${esc(p.nombre)}</option>`).join('')}</select></label>
      <div class="vl-horas">${elegida.horas.map((x, i) => `<span class="${esHoy && proxima >= 0 && i < proxima ? 'pasada' : i === proxima ? 'siguiente' : ''}">${x}</span>`).join('')}</div>`;
  }
  function activarHorario() {
    document.querySelectorAll('.vl-dia').forEach((b) => b.addEventListener('click', () => {
      vl.dia = b.dataset.fecha === vl.dias?.[0]?.fecha ? null : b.dataset.fecha;
      pintarHorario();
    }));
    $('#vl-hor-parada')?.addEventListener('change', (e) => { vl.paradaHorario = e.target.value; pintarHorario(); });
  }

  return { pintarHorario, htmlHorario, activarHorario };
}
