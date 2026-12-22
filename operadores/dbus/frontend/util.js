/* Funciones puras y sin estado de la interfaz (escapado, formatos, colores, geometría sobre listas de puntos).
   No tocan el DOM, Leaflet ni `t()`: se pueden importar desde Node en las pruebas. */
export const HEX = { '8': '#d9480f', '9': '#1864ab', '29': '#2b8a3e' };
export const PALETA = ['#c2185b', '#6a1b9a', '#00838f', '#ef6c00', '#5d4037', '#283593', '#558b2f', '#ad1457'];
export const esc = (t) => String(t ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
// Un texto con un hueco para lo que se ve: lo de alrededor solo lo oye el lector de pantalla («Sal a las» 11:03, «a» 240 m). `t` es global (i18n.js)
export const oido = (clave, visible, campo = 'h') => {
  const [antes, despues = ''] = t(clave, { [campo]: '\u0001' }).split('\u0001');
  const sr = (x) => (x.trim() ? `<span class="sr">${esc(x)}</span>` : '');
  return `${sr(antes)}${visible}${sr(despues)}`;
};
export const color = (l) => HEX[l] || PALETA[[...String(l)].reduce((a, c) => a + c.charCodeAt(0), 0) % PALETA.length];
// Horas y fechas siempre en Europe/Madrid, aunque el móvil esté en otra zona (#480)
// Un solo formateador: crear uno en cada llamada costaba ~1 ms y cada repintado hace cientos (#528)
const FORMATO_HORA = new Intl.DateTimeFormat('es-ES', { hour: '2-digit', minute: '2-digit', timeZone: 'Europe/Madrid' });
export const horaLocal = (utc) => FORMATO_HORA.format(new Date(utc));
// «24:21» (madrugada del día de servicio, como la da el horario) se lee «00:21»; lo que no es una hora, tal cual
export const horaReloj = (h) => { const m = /^(\d{1,2}):(\d{2})$/.exec(h ?? ''); return m ? `${String(Number(m[1]) % 24).padStart(2, '0')}:${m[2]}` : h; };
export const metros = (m) => (m == null ? '' : m < 1000 ? `${Math.round(m / 10) * 10} m` : `${(m / 1000).toFixed(1).replace('.', ',')} km`);
// Largo dibujado de los vehículos (px) según el zoom. A escala real un autobús de 12 m mide ~7 px a zoom 16 (1,7 m
// por píxel): se agranda lo justo para reconocerlo, sin que parezca tan largo como un tren. Usuario (9/12/2026): con
// 54 px fijos el autobús medía unos 94 m en el barrio.
export const LARGO_VEHICULO = { bus: [[0, 18], [15, 22], [16, 26], [17, 32], [18, 40]], tren: [[0, 30], [15, 36], [16, 44], [17, 54], [18, 66]] };
export const largoVehiculo = (tipo, z) => LARGO_VEHICULO[tipo].filter(([desde]) => z >= desde).pop()[1];
export const distM = (p, q) => Math.hypot((p[1] - q[1]) * Math.cos(p[0] * Math.PI / 180), p[0] - q[0]) * 111320;
export const sinTildes = (t) => (t || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').trim().toLowerCase();
export function puntoEn(r, metros) {
  const a = r.acum;
  const m = Math.max(0, Math.min(a[a.length - 1], metros));
  let lo = 0, hi = a.length - 1;
  while (hi - lo > 1) { const mid = (lo + hi) >> 1; if (a[mid] <= m) lo = mid; else hi = mid; }
  const f = a[hi] > a[lo] ? (m - a[lo]) / (a[hi] - a[lo]) : 0;
  const [la1, lo1] = r.puntos[lo], [la2, lo2] = r.puntos[hi];
  return [la1 + (la2 - la1) * f, lo1 + (lo2 - lo1) * f];
}
export function rumboEn(r, metros) {         // dirección de la calle (±15 m): suaviza los giros en trazados con muchos vértices
  const [a1, b1] = puntoEn(r, metros - 15), [a2, b2] = puntoEn(r, metros + 15);
  return (Math.atan2((b2 - b1) * Math.cos(a1 * Math.PI / 180), a2 - a1) * 180 / Math.PI + 360) % 360;
}
export function tramoEntre(r, desde, hasta) {
  const pts = [puntoEn(r, desde)];
  for (let i = 0; i < r.acum.length; i++) if (r.acum[i] > desde && r.acum[i] < hasta) pts.push(r.puntos[i]);
  pts.push(puntoEn(r, hasta));
  return pts;
}
// Hacia dónde va el tren: del primer al último punto de su camino hasta la siguiente estación (sin él, la placa de
// siempre, sin imagen: no se sabe hacia dónde mirar)
export function rumboTren(t) {
  const c = t.hacia_siguiente;
  if (!c || c.length < 2) return null;
  const [a1, b1] = c[0];
  // el primer punto a más de ~20 m: la dirección de la vía junto al tren, sin el ruido de puntos casi iguales
  const sig = c.find(([la, lo]) => Math.hypot(la - a1, (lo - b1) * Math.cos(a1 * Math.PI / 180)) > 0.00018);
  if (!sig) return null;
  const [a2, b2] = sig;
  return (Math.atan2((b2 - b1) * Math.cos(a1 * Math.PI / 180), a2 - a1) * 180 / Math.PI + 360) % 360;
}
export const mmss = (s) => { s = Math.round(Math.abs(s)); return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`; };
// Distancia en metros sobre la esfera (haversine, radio 6371000 m): la misma que da Leaflet con distanceTo
export const distHaversine = (p, q) => {
  const rad = Math.PI / 180, R = 6371000;
  const s1 = Math.sin((q[0] - p[0]) * rad / 2), s2 = Math.sin((q[1] - p[1]) * rad / 2);
  const a = s1 * s1 + Math.cos(p[0] * rad) * Math.cos(q[0] * rad) * s2 * s2;
  return 2 * R * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a));
};

// Lee un valor JSON guardado en el móvil; si no hay o está roto, el valor por defecto
export const leerLS = (k, def, almacen) => { try { return JSON.parse(almacen.getItem(k)) ?? def; } catch { return def; } };
// Contraste WCAG entre dos luminancias relativas
const luminancia = (n) => { const f = (v) => { v /= 255; return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; };
  return 0.2126 * f(n >> 16) + 0.7152 * f((n >> 8) & 255) + 0.0722 * f(n & 255); };
const razon = (a, b) => (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05);
const L_OSCURA = luminancia(0x111418);
// Texto legible sobre ese fondo: blanco si llega a 4,5:1; si no, el que más contraste dé (#139: antes, por brillo, un verde medio
// llevaba blanco a 4,4:1)
export function tintaSobre(c) {
  const m = /^#?([0-9a-f]{6})$/i.exec(c || '');
  if (!m) return '#fff';
  const l = luminancia(parseInt(m[1], 16));
  return razon(l, 1) >= 4.5 || razon(l, 1) >= razon(l, L_OSCURA) ? '#fff' : '#111418';
}
// #139: el fondo de una placa con su texto a 4,5:1. Si oscurecer el color de la línea un 10 % o menos basta para el blanco, se
// oscurece y se deja blanco (la 29, el verde oliva, Lurraldebus); si no, el color tal cual con tinta oscura (el naranja, Bici,
// Urbanos). Decisión del equipo con el probador (PR #270): un verde con tinta oscura se veía apagado junto a otros con blanco
export function fondoLegible(c) {
  const m = /^#?([0-9a-f]{6})$/i.exec(c || '');
  if (!m) return c;
  const n0 = parseInt(m[1], 16);
  const escala = (f) => [n0 >> 16, (n0 >> 8) & 255, n0 & 255].reduce((a, v) => a * 256 + Math.floor(v * f), 0);
  const hex = (n) => '#' + n.toString(16).padStart(6, '0');
  for (let p = 0; p <= 10; p++) {
    const n = escala(1 - p / 100);
    if (razon(luminancia(n), 1) >= 4.5) return p ? hex(n) : c;
  }
  if (razon(luminancia(n0), L_OSCURA) >= 4.5) return c;
  for (let p = 11; p < 100; p++) {
    const n = escala(1 - p / 100);
    if (razon(luminancia(n), 1) >= 4.5) return hex(n);
  }
  return '#000000';
}
// El estilo de una placa de línea: fondo legible y su tinta
export const estiloPlaca = (c) => { const f = fondoLegible(c); return `--c:${f};color:${tintaSobre(f)}`; };
// Lo mismo en variables, para las filas cuyo número (`.num`) pinta el CSS: --c (fondo) y --tc (tinta)
// Salida y destino se distinguen por forma, no solo por color (#410): ● verde como el de «Desde dónde», ■ rojo como el de «A dónde».
// Los usan la chincheta (la marca blanca dentro) y los extremos del viaje dibujado (un trazo, `path`, para medirlos igual que antes)
export const EXTREMO = { origen: { color: '#2e7d32', forma: 'circulo' }, destino: { color: '#c62828', forma: 'cuadrado' } };
export const svgExtremo = (para) => { const { color: c, forma } = EXTREMO[para] || EXTREMO.origen;
  return `<svg viewBox="0 0 22 22" width="22" height="22" aria-hidden="true" focusable="false" style="display:block;overflow:visible"><path d="${
    forma === 'cuadrado' ? 'M4 4h14v14H4z' : 'M11 3a8 8 0 1 1 0 16a8 8 0 1 1 0-16z'}" fill="${c}" stroke="#1b1d1f" stroke-width="3"/></svg>`; };
export const varsPlaca = (c) => { const f = fondoLegible(c); return `--c:${f};--tc:${tintaSobre(f)}`; };
