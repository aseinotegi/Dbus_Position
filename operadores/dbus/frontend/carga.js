/* Estados de carga y de error de Cerca y Líneas (#140): un esqueleto mientras carga, «Reintentar» que distingue sin conexión
   de fallo del servidor (con la espera que pide un 429 o un 503 en Retry-After) y lo último que se supo, a la vista y con su
   edad, en vez de una lista vacía. Lo puro va arriba y se prueba con Node; los textos salen por t() (global).
   Nada pide la API de más: los reintentos solos van con espera creciente y tope (ESPERA_AUTO_MS); el resto, al pulsar. */

import { horaReloj } from './util.js';

export const ESPERA_AUTO_MS = [10000, 30000, 90000];
export const RETRY_MAX_S = 600;
// Espera del reintento solo número `intento` (0, 1, 2…); null = ya no se reintenta solo
export const esperaAuto = (intento) => (intento >= 0 && intento < ESPERA_AUTO_MS.length ? ESPERA_AUTO_MS[intento] : null);

// Retry-After en segundos o como fecha HTTP → segundos, entre 1 y 10 min; null si no viene o no se entiende
export function segundosRetry(valor, ahoraMs = Date.now()) {
  if (valor == null || String(valor).trim() === '') return null;
  const v = String(valor).trim();
  const s = /^\d+$/.test(v) ? Number(v) : Math.ceil((Date.parse(v) - ahoraMs) / 1000);
  return Number.isFinite(s) ? Math.min(RETRY_MAX_S, Math.max(1, s)) : null;
}

// Qué ha fallado. `red`: sin conexión o la petición no llegó; `saturado`: 429; `servidor`: cualquier otra respuesta que no es 2xx.
// `espera`: los segundos que pide el servidor (429 o 503 con Retry-After), o null
export function clasificarFallo({ status = null, retryAfter = null, online = true, ahoraMs = Date.now() } = {}) {
  if (!online || status == null) return { tipo: 'red', espera: null };
  return { tipo: status === 429 ? 'saturado' : 'servidor', espera: status === 429 || status === 503 ? segundosRetry(retryAfter, ahoraMs) : null };
}

export class FalloCarga extends Error {
  constructor(fallo) { super(fallo.tipo); this.fallo = fallo; }
}
export const falloDe = (e) => (e instanceof FalloCarga ? e.fallo : clasificarFallo({ status: 0 }));
const enLinea = () => globalThis.navigator?.onLine !== false;

// fetch + JSON que, si falla, lanza FalloCarga con su clase (sin conexión, servidor o saturado)
export async function pedirJson(url, opciones) {
  let r;
  try { r = await fetch(url, opciones); } catch { throw new FalloCarga(clasificarFallo({ online: false })); }
  if (!r.ok) throw new FalloCarga(clasificarFallo({ status: r.status, retryAfter: r.headers?.get?.('Retry-After'), online: enLinea() }));
  return r.json();
}

// Lo que dice la nota: qué pasa y, si lo que se ve es de antes, de cuándo es (`haceS`, segundos, o null)
export function textosFallo(fallo, haceS, tr) {
  const que = fallo.tipo === 'red' ? tr('Sin conexión')
    : fallo.tipo === 'saturado' && fallo.espera ? tr('Servidor ocupado, prueba en {n}\u00a0s', { n: fallo.espera })
      : fallo.tipo === 'saturado' ? tr('Servidor ocupado') : tr('El servidor no responde');
  const de = haceS == null ? '' : haceS < 60 ? tr('Datos de hace menos de 1\u00a0min')
    : haceS < 3600 ? tr('Datos de hace {n}\u00a0min', { n: Math.floor(haceS / 60) }) : tr('Datos de hace {n}\u00a0h', { n: Math.floor(haceS / 3600) });
  return { que, de };
}

// Tras una ronda de peticiones (una por parada): null si ninguna falló; si no, el fallo que se dice (el primero; si alguna pidió
// esperar, la espera mayor) y la edad de lo más viejo que sigue a la vista (`recibido`, ms, de las que fallaron y tenían algo)
export function resumirRonda(resultados, ahoraMs) {
  const malas = resultados.filter((r) => r.fallo);
  if (!malas.length) return null;
  const espera = Math.max(0, ...malas.map((r) => r.fallo.espera || 0)) || null;
  const viejas = malas.filter((r) => r.recibido != null).map((r) => r.recibido);
  return { fallo: { ...malas[0].fallo, espera }, haceS: viejas.length ? Math.max(0, Math.round((ahoraMs - Math.min(...viejas)) / 1000)) : null };
}

// Una lista vieja (#286, decisión del equipo por C1): «4 min» de hace una hora se lee como «faltan 4 min». Cada paso pasa a su hora de
// reloj («10:04», la que dio el servidor o, si no la dio, recibido + minutos, en hora de Gipuzkoa), que sigue siendo cierta, y se quita el que
// ya ha pasado; la línea sin pasos se quita. `reloj` es lo que se pinta en vez de los minutos; `minutos`, lo que falta ahora (para seguir el viaje)
export const horaGipuzkoa = (ms) => new Intl.DateTimeFormat('es-ES', { hour: '2-digit', minute: '2-digit', hour12: false, timeZone: 'Europe/Madrid' }).format(ms);
// Lo recibido hace más de esto ya no se enseña como bueno (Cerca y la ficha abierta, #535): las horas pasan a ser de reloj
export const VIEJO_MS = 45000;
// #537 D: un dato del operador (Renfe, Euskotren: `edad_s` de la API) de 60 s o más ya no se llama «en directo» ni «con retraso»: dice de
// cuándo es, en gris. Renfe se lee cada 30 s (lo normal, 0–30 s): con 60 s ha faltado al menos una lectura. A los 2 min el servidor pasa
// Renfe a horario (#538); Euskotren no caduca allí y aquí sigue diciendo su edad, que crece (lo último que dio vale más que el horario)
export const EDAD_VIEJA_S = 60;
// #537 (director, 22/12): la hora en directo de Renfe a 10 min o más lleva «aprox.»: desde 10–15 min, el error pasa de 2 min en 1 de cada 5
// trenes (B, PR #540). Por debajo, el minuto exacto; el horario, sin cambio; ni Dbus ni Euskotren. Umbral y operadores, solo aquí (si se
// aprueba #527 el 24/12, se mueven aquí). El lector oye la palabra entera; a la vista, la corta (en euskera, «inguru», que ya lo es)
export const APROX = { grupos: ['renfe'], desdeMin: 10 };
export const esAprox = (grupo, tiempoReal, minutos) => APROX.grupos.includes(grupo) && !!tiempoReal && minutos >= APROX.desdeMin;
export const htmlAprox = (antes = '\u00a0') => `<span class="aprox"><span aria-hidden="true">${antes}${t('aprox.')}</span><span class="sr"> ${t('aproximadamente')}</span></span>`;
export const oidoAprox = (texto, si) => (si ? `${texto} ${t('aproximadamente')}` : texto);
export const textoEdad = (s) => t('hace {n} min', { n: Math.max(1, Math.floor(s / 60)) });
export const htmlEdad = (s) => `<small class="etq etq-edad" title="${t('Datos de hace {n}\u00a0min', { n: Math.max(1, Math.floor(s / 60)) })}">${textoEdad(s)}</small>`;
export function pasosVigentes(d, recibido, ahoraMs) {
  const lineas = (d?.lineas || []).map((l) => ({ ...l, pasos: (l.pasos || []).map((x) => ({ x, en: recibido + (x.pasando ? 0 : Math.max(0, x.minutos || 0)) * 60000 }))
    .filter(({ en }) => en > ahoraMs).map(({ x, en }) => ({ ...x, pasando: false, reloj: /^\d{1,2}:\d{2}$/.test(x.hora || '') ? horaReloj(x.hora) : horaGipuzkoa(en),
      minutos: Math.max(0, Math.floor((en - ahoraMs) / 60000)) })) })).filter((l) => l.pasos.length);
  return { ...d, lineas: lineas.sort((a, b) => a.pasos[0].minutos - b.pasos[0].minutos) };
}

// Filas grises mientras carga: no son contenido (aria-hidden); el contenedor lleva aria-busy
export const htmlEsqueleto = (n, etiqueta = 'li') => Array.from({ length: n }, () =>
  `<${etiqueta} class="esqueleto" aria-hidden="true"><span class="esq-placa"></span><span class="esq-texto"></span></${etiqueta}>`).join('');

/* La nota de fallo (`#<id>`): `#<id>-texto` (role=status) está siempre en el documento, vacío si no hay fallo, para que el lector la oiga
   al cambiar sin que se mueva el foco (una región viva que aparece a la vez que su texto no se anuncia). `#<id>-boton` es «Reintentar»:
   aria-disabled (sigue con el foco) mientras corre la espera que pidió el servidor. Si la nota se va con el foco en el botón (el reintento
   salió bien), el foco pasa a `refugio` y no se pierde en el body. */
export function crearNotaFallo(id, alReintentar, refugio) {
  let partes = null, espera = null;
  // Se busca en la página la primera vez que hace falta (se crea antes de que haya nada que decir)
  function nota() {
    if (partes) return partes;
    const caja = document.querySelector(`#${id}`), texto = document.querySelector(`#${id}-texto`), boton = document.querySelector(`#${id}-boton`);
    if (!caja || !texto || !boton) return null;
    boton.addEventListener('click', () => { if (boton.ariaDisabled !== 'true') alReintentar(); });
    return (partes = { caja, texto, boton });
  }
  const visible = () => !!partes && !partes.boton.hidden;
  function mostrar(fallo, haceS = null) {
    const n = nota();
    if (!n) return;
    const { que, de } = textosFallo(fallo, haceS, t), nuevo = de ? `${que}. ${de}.` : `${que}.`;
    if (visible() && n.texto.textContent === nuevo) return;          // lo mismo otra vez: ni se repite al lector ni se reinicia la espera
    n.texto.textContent = nuevo;
    n.boton.textContent = t('Reintentar');
    clearTimeout(espera);
    n.boton.ariaDisabled = String(!!fallo.espera);
    if (fallo.espera) espera = setTimeout(() => { n.boton.ariaDisabled = 'false'; }, fallo.espera * 1000);
    n.boton.hidden = false;
    n.caja.className = 'carga-fallo activa';
  }
  function ocultar() {
    if (!visible()) return;
    const { caja, texto, boton } = partes, conFoco = document.activeElement === boton;
    clearTimeout(espera);
    boton.hidden = true;
    caja.className = 'carga-fallo';
    texto.textContent = '';
    if (conFoco) document.querySelector(refugio)?.focus?.();
  }
  return { mostrar, ocultar, visible };
}

// Las paradas de todos los operadores (/api/plan/paradas): el mapa y Cerca dependen de ellas. Si fallan, se reintenta solo con
// espera creciente (o la que pida el servidor) y como mucho ESPERA_AUTO_MS.length veces; «Reintentar» pide en el acto.
export function crearParadasPlan({ estado, alCargar, alFallar }) {
  let intento = 0, temporizador = null, pidiendo = null;
  // El try, solo en la petición: un fallo al pintar no es de red y no debe reintentar (cuaderno común, #209)
  async function pedir() {
    let d;
    try {
      d = await pedirJson('/api/plan/paradas');
    } catch (e) {
      console.warn('Sin las paradas de los demás operadores', e);
      estado.falloParadas = falloDe(e);
      const ms = esperaAuto(intento);
      if (ms != null) { intento += 1; temporizador = setTimeout(cargar, Math.max(ms, (estado.falloParadas.espera || 0) * 1000)); }
      return alFallar(estado.falloParadas);
    }
    estado.todas = d.paradas.map(([id, nombre, municipio, lat, lon, grupo, tipo]) => ({ id, nombre, municipio, lat, lon, grupo, tipo }));
    estado.estaciones = null;
    estado.falloParadas = null;
    intento = 0;
    alCargar();
  }
  function cargar() {
    clearTimeout(temporizador);
    pidiendo ||= pedir().finally(() => { pidiendo = null; });
    return pidiendo;
  }
  return { cargar };
}
