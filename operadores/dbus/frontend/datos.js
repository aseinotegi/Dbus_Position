/* Datos de /api/datos: carga y refresco, reloj (en repetición corre a su ritmo), edad de las posiciones, aviso de
   modo («SIMULACIÓN», «Reproducción…») y los bloques informativos de la hoja (marcador de la repetición, fuentes y
   diagnóstico). Las funciones puras se prueban desde Node; `crearDatos` recibe lo que toca de la página. */
import { esc, horaLocal, mmss } from './util.js';

// Hora del servidor ahora: la del último /api/datos más lo transcurrido en el móvil, multiplicado por el ritmo de la repetición
export const relojDe = (d, recibido, perfAhora, dateAhora) =>
  (d ? Date.parse(d.reloj_utc) + (perfAhora - recibido) * (d.ritmo || 1) : dateAhora);
// #531: con el directo guardado unos segundos en Cloudflare, la respuesta ya llega con `Age` segundos de vida; sin contarlos, la hora de
// la app, la edad de las posiciones y el movimiento irían atrasados. Solo segundos enteros (RFC 9111); lo demás, como si no viniera
export const edadCacheS = (age) => (/^\s*\d+\s*$/.test(age ?? '') ? Number(age) : 0);
export const esAntiguoPor = (s, d) => s > (d?.umbral_antiguo_s ?? 300);
export const haceTexto = (s, tr) => (s < 60 ? tr('hace <1 min') : s < 3600 ? tr('hace {n} min', { n: Math.floor(s / 60) }) : tr('hace {n} h', { n: Math.floor(s / 3600) }));

// #317: la repetición es una grabación y lo dice siempre, en su idioma, empezando por lo que separa: los buses del mapa son la grabación,
// con el día y la hora de la grabación que se está viendo (el reloj, que corre a su ritmo; no se llama «ahora») y el ritmo, y las horas
// y los viajes, del planificador, son de ahora (avisosModo). Corto, para que cada mitad quepa en una línea a 360 px (probador de #465):
// sin la franja grabada y con el día abreviado. El día, con i18n: el ICU de Chromium no trae los nombres en euskera (salía «Mon»). Día y
// hora, en la hora de Madrid (la de la grabación), aunque el navegador esté en otra zona
const DIAS_GRABACION = ['dom.', 'lun.', 'mar.', 'mié.', 'jue.', 'vie.', 'sáb.'];
const DIAS_EN = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];
const enMadrid = (ms, o) => new Date(ms).toLocaleString(o.weekday ? 'en-US' : 'en-GB', { timeZone: 'Europe/Madrid', ...o });   // en-GB: «01/12» (es-ES da «1/12»)
export function textoGrabacion(d, relojMs, tr) {
  const dia = `${tr(DIAS_GRABACION[DIAS_EN.indexOf(enMadrid(relojMs, { weekday: 'short' }))])} ${enMadrid(relojMs, { day: '2-digit', month: '2-digit' })}`;
  return tr('Buses del mapa grabados el {dia} a las {hora} (×{ritmo})', { dia, hora: enMadrid(relojMs, { hour: '2-digit', minute: '2-digit' }), ritmo: d.ritmo });
}

// La franja, un bloque por aviso: en el móvil cada uno empieza su línea (el corte cae siempre entre ellos, no donde caiga el ancho) y el
// «·» se oculta; en pantalla ancha van seguidos con el «·». El «·» no se lee; el lector oye en su lugar un punto (`.sr`), en cualquier
// ancho: sin él decía «(×10)Horas y viajes» todo seguido (revisor de #465)
export const htmlModo = (avisos) => avisos.map((a) => `<span class="modo-parte">${esc(a)}</span>`)
  .join('<span class="modo-sep" aria-hidden="true"> · </span><span class="sr">. </span>');

// Avisos de la franja de arriba según el modo y las fuentes; `grave` la pone en rojo
export function avisosModo(d, errorServidor, relojMs, tr) {
  const avisos = [];
  let grave = false;
  if (errorServidor) { avisos.push(errorServidor); grave = true; }
  if (d) {
    if (d.modo === 'muestra') avisos.push('MUESTRA DE PRUEBA · datos inventados');
    else if (d.modo === 'simulacion') avisos.push(textoGrabacion(d, relojMs, tr), tr('Horas y viajes de ahora'));   // vienen del planificador, de ahora
    else if (d.modo === 'reproduccion') avisos.push(`Reproducción de captura · ${new Date(d.reloj_utc).toLocaleString('es-ES', { hour: '2-digit', minute: '2-digit', day: '2-digit', month: '2-digit', timeZone: 'Europe/Madrid' })}`);
    const fs = Object.entries(d.fuentes).filter(([n]) => n !== 'Previsiones').map(([, f]) => f);
    if (fs.length && fs.every((f) => f.estado === 'error')) { avisos.push(tr('Sin datos nuevos, el servicio de posiciones no responde')); grave = true; }
    if (!d.gtfs.disponible) avisos.push(tr('Sin recorridos, solo posiciones'));
  }
  return { avisos, grave };
}

const METODOS = [
  { id: 'gps', nombre: 'Nuestra previsión', c: '#3f8a17', ayuda: 'horario + retraso medido con el GPS del bus' },
  { id: 'dbus', nombre: 'Dbus hoy', c: '#7a8591', ayuda: 'horario + el retraso que publica Dbus' },
  { id: 'horario', nombre: 'Solo horario', c: '#c4cad1', ayuda: 'la hora programada' },
];
// #317: el marcador, en la lengua elegida (los números con su separador: en euskera, como en castellano; Chromium no trae «eu»).
// La lengua, de <html lang>, que i18n.js pone al arrancar y al cambiarla: su `let idioma` no está en globalThis
const numero = (n) => n.toLocaleString(globalThis.document?.documentElement?.lang === 'en' ? 'en-GB' : 'es-ES');
const sinTraducir = (texto, datos = {}) => texto.replace(/\{(\w+)\}/g, (m, k) => (k in datos ? datos[k] : m));
// HTML del marcador de la repetición (mientras no haya llegadas puntuadas, el texto de espera)
export function htmlMarcador(d, tr = globalThis.t || sinTraducir) {
  const m = d.simulacion.marcador;
  const n = m.total.gps.n;
  if (!n) return `<p class="nota">${tr('Cada vez que llega un GPS se prevé la llegada a las paradas siguientes. Cuando el bus pasa de verdad, se puntúa. {n} previsiones esperando…', { n: numero(m.pendientes) })}</p>`;
  const filas = METODOS.map((x) => {
    const t = m.total[x.id];
    const pct = Math.round(100 * (t.dentro_2min || 0));
    return `<tr title="${esc(tr(x.ayuda))}"><td><span class="met" style="--c:${x.c}"></span>${tr(x.nombre)}</td>
      <td class="num">${t.error_medio_s != null ? mmss(t.error_medio_s) : '—'}</td>
      <td><div class="barra"><i style="--c:${x.c};width:${pct}%"></i></div></td><td class="num">${pct} %</td></tr>`;
  }).join('');
  const ante = Object.entries(m.antelacion).filter(([, t]) => t.gps.n).map(([e, t]) =>
    `${e}, ${tr('{a} frente a {b}', { a: `<b>${mmss(t.gps.error_medio_s)}</b>`, b: mmss(t.dbus.error_medio_s) })}`).join(' · ');
  const ult = m.ultimos.slice(0, 4).map((u) => {
    const e = (k) => { const v = u.errores[k]; const cls = Math.abs(v) <= 60 ? 'bien' : Math.abs(v) > 180 ? 'mal' : '';
      return `<b class="${cls}">${v === 0 ? '0:00' : (v > 0 ? '+' : '−') + mmss(v)}</b>`; };
    return `<li>${tr('L{l} · {p} · pasó {h} (previsto {n} min antes)', { l: esc(u.linea), p: esc(u.parada), h: horaLocal(u.real), n: u.antelacion_min })}<br>
      ${tr('nosotros {a} · Dbus {b} · horario {c}', { a: e('gps'), b: e('dbus'), c: e('horario') })}</li>`;
  }).join('');
  return `<table><tr><th>${tr('Método')}</th><th>${tr('Error medio')}</th><th colspan="2">${tr('Acierta a ≤ 2 min')}</th></tr>${filas}</table>
    <p class="nota">${tr('{n} llegadas comparadas con el paso real', { n: numero(n) })}${d.simulacion.vuelta > 1 ? ` · ${tr('vuelta {n}', { n: d.simulacion.vuelta })}` : ''}.</p>
    ${ante ? `<p class="nota">${tr('Por antelación, nosotros frente a Dbus.')} ${ante}</p>` : ''}
    ${ult ? `<p class="nota">${tr('Últimas llegadas y su error (+ llegó antes, − llegó más tarde)')}</p><ul>${ult}</ul>` : ''}`;
}

export function htmlFuentes(d) {
  return Object.entries(d.fuentes).map(([nombre, f]) => {
    const clase = f.estado === 'ok' ? 'ok' : f.estado === 'error' ? 'error' : '';
    const det = f.estado === 'error' ? `error ×${f.errores_consecutivos}` : f.ultima_ok_utc ? `leída ${new Date(f.ultima_ok_utc).toLocaleTimeString('es-ES', { timeZone: 'Europe/Madrid' })}` : 'sin datos';
    return `<span class="${clase}" title="${esc(f.ultimo_error || '')}">${esc(nombre)} · ${det}</span>`;
  }).join('') + `<span>${d.gtfs.disponible ? 'GTFS ' + esc(d.gtfs.version || '') : 'sin GTFS'}</span>`;
}

export function htmlDiagnostico(d) {
  const nombres = {
    nuevo_vehiculo: 'Vehículos nuevos', posicion_nueva: 'Posiciones nuevas', cambio_viaje: 'Cambios de viaje',
    repetida: 'Lecturas repetidas', coincide_otra_fuente: 'Coincidencias entre fuentes',
    discrepancia: 'Discrepancias (misma hora, otro punto)', antigua_ignorada: 'Lecturas antiguas ignoradas',
    sin_hora_gps: 'Sin hora GPS', coordenada_invalida: 'Coordenada inválida', sin_vehiculo: 'Sin id de vehículo',
  };
  const filas = Object.entries(d.fusion).map(([k, n]) => `<tr><td>${esc(nombres[k] || k)}</td><td>${n}</td></tr>`).join('');
  const rumbos = d.vehiculos.reduce((a, v) => { a[v.rumbo_origen || 'sin rumbo'] = (a[v.rumbo_origen || 'sin rumbo'] || 0) + 1; return a; }, {});
  const disc = d.discrepancias.map((x) => `<li>Bus ${esc(x.vehiculo_id)} ${horaLocal(x.gps)}, ${x.distancia_m} m</li>`).join('');
  return `<p>${esc(d.etiqueta)} · ronda ${d.ronda}${d.rondas_total ? '/' + d.rondas_total : ''}</p>`
    + `<p>Sentido de los iconos, ${Object.entries(rumbos).map(([k, n]) => `${esc(k)} ${n}`).join(', ')} (no se publica rumbo; se calcula sobre el recorrido)</p>`
    + `<table>${filas || '<tr><td>Sin lecturas aún</td></tr>'}</table>` + (disc ? `<ul>${disc}</ul>` : '')
    + (d.prediccion ? `<p>Predicción · ${esc(d.prediccion.modelo.estado)} · madurez del modelo ${d.prediccion.modelo.madurez_pct ?? 0} %${d.prediccion.evaluadas
      ? ` · ${d.prediccion.evaluadas} posiciones evaluadas, error mediano ${d.prediccion.error_mediano_estimacion_m} m con estimación frente a ${d.prediccion.error_mediano_sin_estimar_m} m dejando el bus quieto`
      : ' · evaluando con cada GPS nuevo…'}</p>` : '');
}

// `alRefrescar` se llama tras cada carga (con o sin error): el pintado vive en otros módulos
export function crearDatos({ estado, alRefrescar }) {
  const $ = (s) => document.querySelector(s);
  const relojAhora = () => relojDe(estado.datos, estado.recibido, performance.now(), Date.now());
  const edadS = (gps) => Math.max(0, (relojAhora() - Date.parse(gps)) / 1000);
  const esAntiguo = (s) => esAntiguoPor(s, estado.datos);
  const hace = (s) => haceTexto(s, t);
  async function refrescar() {
    try {
      const r = await fetch('/api/datos', { cache: 'no-store' });
      if (!r.ok) throw new Error(`HTTP ${r.status}`);
      estado.datos = await r.json();
      estado.recibido = performance.now() - edadCacheS(r.headers?.get?.('Age')) * 1000;   // el instante en que el servidor la hizo
      estado.errorServidor = null;
    } catch (e) {
      estado.errorServidor = t('Sin conexión con el servidor');
    }
    alRefrescar();
  }
  function pintarModo() {
    const d = estado.datos;
    const modo = $('#modo');
    const { avisos, grave } = avisosModo(d, estado.errorServidor, relojAhora(), t);
    modo.hidden = !avisos.length;
    modo.className = 'estado-modo' + (grave ? ' error' : d?.modo === 'simulacion' ? ' simulacion' : '');
    pintarMarcador(d);
    modo.innerHTML = htmlModo(avisos);
    medirModo();
  }
  // La banda del modo va bajo la cabecera, fuera del mapa (#317); el mapa sigue por debajo de ella con --alto-modo (estilo.css). Su
  // alto cambia con el idioma, el ancho y el tamaño de letra: se vuelve a medir si cambia
  let vigiaModo = null;
  function medirModo() {
    const modo = $('#modo');
    document.documentElement?.style?.setProperty?.('--alto-modo', `${modo.hidden ? 0 : modo.offsetHeight}px`);
    if (!vigiaModo && globalThis.ResizeObserver) (vigiaModo = new ResizeObserver(medirModo)).observe(modo);
  }
  function pintarMarcador(d) {
    const caja = $('#marcador');
    const m = d?.simulacion?.marcador;
    caja.hidden = !m;
    if (!m) return;
    if (!caja.dataset.iniciado) { caja.open = matchMedia('(min-width: 900px)').matches; caja.dataset.iniciado = '1'; }
    $('#marcador-cuerpo').innerHTML = htmlMarcador(d);
  }
  const pintarFuentes = (d) => { $('#fuentes').innerHTML = htmlFuentes(d); };
  const pintarDiagnostico = (d) => { $('#diag').innerHTML = htmlDiagnostico(d); };
  return { relojAhora, edadS, esAntiguo, hace, refrescar, pintarModo, pintarFuentes, pintarDiagnostico };
}
