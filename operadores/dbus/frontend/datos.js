/* Datos de /api/datos: carga y refresco, reloj (en repetición corre a su ritmo), edad de las posiciones, aviso de
   modo («SIMULACIÓN», «Reproducción…») y los bloques informativos de la hoja (marcador de la repetición, fuentes y
   diagnóstico). Las funciones puras se prueban desde Node; `crearDatos` recibe lo que toca de la página. */
import { esc, horaLocal, mmss } from './util.js';

// Hora del servidor ahora: la del último /api/datos más lo transcurrido en el móvil, multiplicado por el ritmo de la repetición
export const relojDe = (d, recibido, perfAhora, dateAhora) =>
  (d ? Date.parse(d.reloj_utc) + (perfAhora - recibido) * (d.ritmo || 1) : dateAhora);
export const esAntiguoPor = (s, d) => s > (d?.umbral_antiguo_s ?? 300);
export const haceTexto = (s, tr) => (s < 60 ? tr('hace <1 min') : s < 3600 ? tr('hace {n} min', { n: Math.floor(s / 60) }) : tr('hace {n} h', { n: Math.floor(s / 3600) }));

// #317: la repetición es una grabación y lo dice siempre, en su idioma: que no es en directo, el día y la franja grabados (del servidor,
// `simulacion.inicio_utc`/`fin_utc`), el ritmo y la hora de entonces. Sin la franja, el día de la etiqueta del servidor
// El día de la semana, con i18n: el ICU de Chromium no trae los nombres en euskera (salía «Mon»). Día y horas, en la hora de Madrid
// (la de la grabación), aunque el navegador esté en otra zona
const DIAS_GRABACION = ['domingo', 'lunes', 'martes', 'miércoles', 'jueves', 'viernes', 'sábado'];
const DIAS_EN = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];
const enMadrid = (iso, o) => new Date(iso).toLocaleString(o.weekday ? 'en-US' : 'es-ES', { timeZone: 'Europe/Madrid', ...o });
const horaMadrid = (iso) => enMadrid(iso, { hour: '2-digit', minute: '2-digit' });
export function textoGrabacion(d, relojMs, tr) {
  const s = d.simulacion || {};
  const dia = (iso) => `${tr(DIAS_GRABACION[DIAS_EN.indexOf(enMadrid(iso, { weekday: 'short' }))])} ${enMadrid(iso, { day: '2-digit', month: '2-digit' })}`;
  const cuando = s.inicio_utc && s.fin_utc ? `${dia(s.inicio_utc)}, ${horaMadrid(s.inicio_utc)}–${horaMadrid(s.fin_utc)}` : (d.etiqueta || '').replace('Simulación con ', '');
  return [tr('Grabación, no es en directo'), cuando, `×${d.ritmo}`, `${tr('ahora')} ${horaMadrid(relojMs)}`].filter(Boolean).join(' · ');
}

// Avisos de la franja de arriba según el modo y las fuentes; `grave` la pone en rojo
export function avisosModo(d, errorServidor, relojMs, tr) {
  const avisos = [];
  let grave = false;
  if (errorServidor) { avisos.push(errorServidor); grave = true; }
  if (d) {
    if (d.modo === 'muestra') avisos.push('MUESTRA DE PRUEBA · datos inventados');
    else if (d.modo === 'simulacion') avisos.push(textoGrabacion(d, relojMs, tr));
    else if (d.modo === 'reproduccion') avisos.push(`Reproducción de captura · ${new Date(d.reloj_utc).toLocaleString('es-ES', { hour: '2-digit', minute: '2-digit', day: '2-digit', month: '2-digit' })}`);
    const fs = Object.entries(d.fuentes).filter(([n]) => n !== 'Previsiones').map(([, f]) => f);
    if (fs.length && fs.every((f) => f.estado === 'error')) { avisos.push(tr('Sin datos nuevos: el servicio de posiciones no responde')); grave = true; }
    if (!d.gtfs.disponible) avisos.push(tr('Sin recorridos: solo posiciones'));
  }
  return { avisos, grave };
}

const METODOS = [
  { id: 'gps', nombre: 'Nuestra previsión', c: '#3f8a17', ayuda: 'horario + retraso medido con el GPS del bus' },
  { id: 'dbus', nombre: 'Dbus hoy', c: '#7a8591', ayuda: 'horario + el retraso que publica Dbus' },
  { id: 'horario', nombre: 'Solo horario', c: '#c4cad1', ayuda: 'la hora programada' },
];
// HTML del marcador de la repetición (mientras no haya llegadas puntuadas, el texto de espera)
export function htmlMarcador(d) {
  const m = d.simulacion.marcador;
  const n = m.total.gps.n;
  if (!n) return `<p class="nota">Cada vez que llega un GPS se prevé la llegada a las paradas siguientes. Cuando el bus pasa de verdad, se puntúa. ${m.pendientes} previsiones esperando…</p>`;
  const filas = METODOS.map((x) => {
    const t = m.total[x.id];
    const pct = Math.round(100 * (t.dentro_2min || 0));
    return `<tr title="${esc(x.ayuda)}"><td><span class="met" style="--c:${x.c}"></span>${x.nombre}</td>
      <td class="num">${t.error_medio_s != null ? mmss(t.error_medio_s) : '—'}</td>
      <td><div class="barra"><i style="--c:${x.c};width:${pct}%"></i></div></td><td class="num">${pct} %</td></tr>`;
  }).join('');
  const ante = Object.entries(m.antelacion).filter(([, t]) => t.gps.n).map(([e, t]) =>
    `${e}: <b>${mmss(t.gps.error_medio_s)}</b> frente a ${mmss(t.dbus.error_medio_s)}`).join(' · ');
  const ult = m.ultimos.slice(0, 4).map((u) => {
    const e = (k) => { const v = u.errores[k]; const cls = Math.abs(v) <= 60 ? 'bien' : Math.abs(v) > 180 ? 'mal' : '';
      return `<b class="${cls}">${v === 0 ? '0:00' : (v > 0 ? '+' : '−') + mmss(v)}</b>`; };
    return `<li>L${esc(u.linea)} · ${esc(u.parada)} · pasó ${horaLocal(u.real)} (previsto ${u.antelacion_min} min antes)<br>
      nosotros ${e('gps')} · Dbus ${e('dbus')} · horario ${e('horario')}</li>`;
  }).join('');
  return `<table><tr><th>Método</th><th>Error medio</th><th colspan="2">Acierta a ≤ 2 min</th></tr>${filas}</table>
    <p class="nota">${n.toLocaleString('es-ES')} llegadas comparadas con el paso real${d.simulacion.vuelta > 1 ? ` · vuelta ${d.simulacion.vuelta}` : ''}.</p>
    ${ante ? `<p class="nota">Por antelación (nosotros frente a Dbus): ${ante}</p>` : ''}
    ${ult ? `<p class="nota">Últimas llegadas (error: + llegó antes, − llegó más tarde):</p><ul>${ult}</ul>` : ''}`;
}

export function htmlFuentes(d) {
  return Object.entries(d.fuentes).map(([nombre, f]) => {
    const clase = f.estado === 'ok' ? 'ok' : f.estado === 'error' ? 'error' : '';
    const det = f.estado === 'error' ? `error ×${f.errores_consecutivos}` : f.ultima_ok_utc ? `leída ${new Date(f.ultima_ok_utc).toLocaleTimeString('es-ES')}` : 'sin datos';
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
  const disc = d.discrepancias.map((x) => `<li>Bus ${esc(x.vehiculo_id)} ${horaLocal(x.gps)}: ${x.distancia_m} m</li>`).join('');
  return `<p>${esc(d.etiqueta)} · ronda ${d.ronda}${d.rondas_total ? '/' + d.rondas_total : ''}</p>`
    + `<p>Sentido de los iconos: ${Object.entries(rumbos).map(([k, n]) => `${esc(k)} ${n}`).join(', ')} (no se publica rumbo; se calcula sobre el recorrido)</p>`
    + `<table>${filas || '<tr><td>Sin lecturas aún</td></tr>'}</table>` + (disc ? `<ul>${disc}</ul>` : '')
    + (d.prediccion ? `<p>Predicción: ${esc(d.prediccion.modelo.estado)} · madurez del modelo ${d.prediccion.modelo.madurez_pct ?? 0} %${d.prediccion.evaluadas
      ? ` · ${d.prediccion.evaluadas} posiciones evaluadas: error mediano ${d.prediccion.error_mediano_estimacion_m} m con estimación frente a ${d.prediccion.error_mediano_sin_estimar_m} m dejando el bus quieto`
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
      estado.recibido = performance.now();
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
    modo.textContent = avisos.join(' · ');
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
