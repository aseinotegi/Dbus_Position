/* Búhos (B2): las líneas B de Dbus solo circulan de madrugada los sábados, domingos y festivos. Todo lo que decide
   qué se ofrece y qué se dice es puro (se prueba con Node). El servidor da `dias` (fechas con servicio, de hoy a 6 días
   vista) y `servicio_hoy` con /api/plan/lineas?dias=7; una línea sin ningún día con viajes (B5, B7, B11–B14) no se ofrece. */
import { textoDia } from './horarios.js';

export const DIAS_VENTANA = 7;
export const esBuho = (l) => /^B\d+$/i.test(l.linea) && (l.operador === 'dbus' || l.grupo === 'dbus');
// Sin `dias` (servidor antiguo o ficha abierta desde otro sitio) no se sabe: no se oculta nada
const sinServicioEnVentana = (l) => Array.isArray(l.dias) && !l.servicio_hoy && !l.dias.length;
// «Hoy» es el de Europe/Madrid (el del servidor), no el del móvil: un visitante con la hora de otro país vería otro día
export const fechaMadrid = (f = new Date()) => f.toLocaleDateString('en-CA', { timeZone: 'Europe/Madrid' });

// Las líneas de una lista en las normales y los búhos que se ofrecen (los de fuera de la ventana, ni una cosa ni otra)
export function repartirBuhos(lista) {
  const normales = [], buhos = [];
  for (const l of lista) {
    if (!esBuho(l)) normales.push(l);
    else if (!sinServicioEnVentana(l)) buhos.push(l);
  }
  return { normales, buhos };
}

// La próxima fecha con servicio si hoy no circula (null si circula hoy o no se sabe)
export function proximoServicio(l, hoy) {
  if (l.servicio_hoy !== false) return null;
  return [...(l.dias || [])].sort().find((d) => d > hoy) || null;
}

export function textoProximo(l, hoy) {
  const f = proximoServicio(l, hoy);
  return f ? t('Próximo servicio: {d}', { d: textoDia(f, 2) }) : '';
}

// Ficha de un búho que hoy no circula: el servidor da la del próximo día con servicio y `servicio_hoy: false` con su `fecha`
export function textoSinServicioHoy(d) {
  return d.servicio_hoy === false && d.fecha ? t('Sin servicio hoy · horario del {d}', { d: textoDia(d.fecha, 2) }) : '';
}
