/* Movimiento de los autobuses a lo largo del recorrido. El navegador conoce el trazado de cada viaje (puntos y metros
   acumulados) y desplaza el bus por él: en las curvas sigue la calle y gira con ella. Dos modos (docs/modelos/09):
   - Con plan (`via.plan`, servidor con --plan-dibujo, #334): los metros de los próximos 30 s, uno por `paso_s`. El
     segundo `plan.edad_s` (0 si no viene) es el instante en que llega la respuesta (en la repetición, segundos de reloj
     simulado: se dividen por el ritmo). El bus va por tiempo al punto del plan, a 50 km/h como mucho: avanza seguido a la velocidad del plan y
     se para solo donde el plan se para. Cada respuesta sustituye al plan anterior desde la posición dibujada, sin
     saltos; sin respuesta nueva, se queda en el último punto del plan.
   - Sin plan, como antes: persigue el objetivo (un 30 % por segundo, mínimo 3 m/s, como mucho VEL_MAX_MS), así que
     una corrección grande se reparte en varios segundos (usuario, 9/12/2026: 300 m en ~14 s en vez de ~3 s).
   En los dos, el suavizado no inventa avance ni vuelve atrás: el bus nunca pasa de lo que da el servidor (el objetivo o
   el punto del plan de ese instante) y, si eso queda detrás, espera. Más de 150 m atrás o 3 km adelante, se recoloca. */
import { puntoEn, rumboEn } from './util.js';

export const PERSECUCION_S = 3;
export const VEL_MIN_MS = 3;
export const VEL_MAX_MS = 22;          // ~80 km/h: más rápido que un autobús urbano no se dibuja
export const PAUSA_LARGA_MS = 2000;
export const VEL_PLAN_MS = 13.9;       // 50 km/h: tope al seguir el plan (ficha E-2026-12-17-P2)
export const JUNTAR_RECORRIDOS_MS = 100; // los recorridos que llegan en este rato se dibujan con un solo repintado (#528)

// Metros que avanza el bus en `dt` s hacia el objetivo (0 si falta menos de 0,3 m; nunca más de lo que falta)
export function pasoM(falta, dt) {
  if (falta < 0.3) return 0;
  const k = 1 - Math.exp(-dt / PERSECUCION_S);
  return Math.min(falta, Math.max(falta * k, VEL_MIN_MS * dt), VEL_MAX_MS * dt);
}
// Giro sin vueltas de 360°: el ángulo equivalente a `rumbo` más cercano a `rot`
export const giroSinVueltas = (rot, rumbo) => (rot == null ? rumbo : rot + ((((rumbo - rot) % 360) + 540) % 360 - 180));
// Objetivo nuevo de un bus que ya se anima (`a`: {shape, m, t}): 'reiniciar' (otro viaje o salto de más de 150 m
// atrás o 3 km adelante: sin animar) o 'seguir' (el bus nunca va hacia atrás: si el objetivo queda detrás, espera)
export const objetivoNuevo = (a, shape, objetivo) =>
  (!a || a.shape !== shape || objetivo < a.m - 150 || objetivo - a.m > 3000 ? 'reiniciar' : 'seguir');

// Plan del servidor: {paso_s, metros[]} en segundos de reloj simulado. `resp`: performance.now() de la respuesta, que
// corresponde al segundo `edad` del plan (plan.edad_s de la raíz: lo que lleva guardada en el servidor; si no, 0)
export const planValido = (p) => !!p && p.paso_s > 0 && Array.isArray(p.metros) && p.metros.length >= 2 && p.metros.every(Number.isFinite);
export function crearPlan(p, resp, ritmo, edad) {
  const r = ritmo > 0 ? ritmo : 1, e = Number.isFinite(edad) && edad > 0 ? edad : 0;
  return { resp, t0: resp - (e * 1000) / r, ritmo: r, pasoMs: (p.paso_s * 1000) / r, metros: p.metros };
}
// Metros del plan en el instante `ahora` (interpolación lineal; antes del principio, el primero; después, el último)
export function metrosDelPlan(p, ahora) {
  const x = (ahora - p.t0) / p.pasoMs, n = p.metros.length - 1;
  if (!(x > 0)) return p.metros[0];
  if (x >= n) return p.metros[n];
  const i = Math.floor(x);
  return p.metros[i] + (p.metros[i + 1] - p.metros[i]) * (x - i);
}
// Hasta dónde puede llegar el bus ahora: el punto del plan de este instante (o el objetivo sin plan), nunca detrás
export const objetivoAhora = (a, ahora) => (a.plan ? Math.max(a.m, metrosDelPlan(a.plan, ahora)) : a.t);
// Datos nuevos para un bus (`a`: su animación o null). Devuelve la animación y si hay que colocarlo ya (recolocado).
// Un repintado con la misma respuesta (mismo `t0`) no toca el plan en curso.
export function actualizarAnim(a, { shape, r, objetivo, plan, t0, ritmo, edad, ahora }) {
  const p = planValido(plan) ? crearPlan(plan, t0, ritmo, edad) : null;
  if (p && a?.plan && a.shape === shape && a.plan.resp === t0) return { anim: a, colocar: false };
  const obj = p ? metrosDelPlan(p, ahora) : objetivo;
  if (objetivoNuevo(a, shape, obj) === 'reiniciar') return { anim: { shape, r, m: obj, t: obj, rot: a ? a.rot : null, plan: p, enBurbuja: p?.t0 }, colocar: true };
  a.plan = p;
  a.t = Math.max(a.m, obj);           // nunca hacia atrás: si el objetivo queda detrás, el bus espera
  return { anim: a, colocar: false };
}
// Avanza la animación `dt` s en el instante `ahora`. Devuelve si se ha movido (hay que llamar a `colocar`).
// En la burbuja (`sueltos` falso) va de una vez y como mucho una por respuesta: cada setLatLng de un marcador del grupo
// rehace las burbujas y lo recrea con el rumbo viejo (app.js). Con plan, al punto del plan del primer fotograma tras la
// respuesta. Al soltarse (zoom), va de una vez al punto del plan de ese instante, hacia delante, y lo sigue desde ahí.
export function avanzar(a, ahora, dt, sueltos) {
  if (!sueltos && a.plan && a.enBurbuja === a.plan.t0) return false;
  a.t = objetivoAhora(a, ahora);
  const soltado = sueltos && a.enBurbuja != null;
  if (sueltos) a.enBurbuja = null;
  const falta = a.t - a.m;
  if (falta <= 0 || (!a.plan && falta < 0.3)) return false;
  if (!sueltos || soltado) { a.m = a.t; a.enBurbuja = sueltos ? null : a.plan?.t0; return true; }
  a.m += a.plan ? Math.min(falta, VEL_PLAN_MS * a.plan.ritmo * dt) : pasoM(falta, dt);
  return true;
}

export function crearMovimiento({ estado, alCargarRecorrido, alVolver }) {
  const recorridos = new Map();          // shape -> {puntos, acum} | 'cargando'
  // #528: al abrir llegan casi cien recorridos seguidos y cada uno repintaba todos los buses (con la burbuja rehaciéndose):
  // 4–5 s de hilo ocupado en la Raspberry, el mapa a tirones y los buses tarde. Los que llegan juntos, un solo repintado.
  let repintoPendiente = null;
  function avisarRecorrido() {
    if (repintoPendiente) return;
    repintoPendiente = setTimeout(() => { repintoPendiente = null; if (estado.datos) alCargarRecorrido(); }, JUNTAR_RECORRIDOS_MS);
  }
  function recorridoDe(shape) {
    const r = recorridos.get(shape);
    if (r && r !== 'cargando') return r;
    if (!r) {
      recorridos.set(shape, 'cargando');
      fetch(`/api/recorrido?shape=${encodeURIComponent(shape)}`).then((x) => (x.ok ? x.json() : null)).then((j) => {
        if (j && j.puntos?.length === j.acum?.length) { recorridos.set(shape, j); avisarRecorrido(); } else recorridos.delete(shape);
      }).catch(() => recorridos.delete(shape));
    }
    return null;
  }
  function colocar(m) {
    const a = m.anim;
    m.marker.setLatLng(puntoEn(a.r, a.m));
    a.rot = giroSinVueltas(a.rot, rumboEn(a.r, a.m));
    const cuerpo = m.marker.getElement()?.querySelector('.cuerpo');
    if (cuerpo) cuerpo.style.transform = `rotate(${a.rot.toFixed(1)}deg)`;
    estado.siguen?.get(m.v?.id)?.forEach((capa) => capa.setLatLng(m.marker.getLatLng()));
  }
  // Con la pestaña en segundo plano el navegador para la animación: al volver, cada bus arrastraba minutos de recorrido
  // pendiente (corría por la calle y giraba durante segundos, con el rumbo de antes). Ahora, tras una pausa larga o al
  // volver a la pestaña, los buses se colocan directamente en su sitio y con su rumbo, sin animar el atraso.
  function colocarYa(ahora = performance.now()) {
    document.body.classList.add('sin-transicion');           // el giro tampoco se anima
    for (const m of estado.marcadores.values()) if (m.anim) { m.anim.m = m.anim.t = objetivoAhora(m.anim, ahora); colocar(m); }
    requestAnimationFrame(() => requestAnimationFrame(() => document.body.classList.remove('sin-transicion')));
  }
  document.addEventListener('visibilitychange', () => {
    if (document.hidden) return;
    colocarYa();
    estado.alVolver = true;                                   // los datos nuevos también se colocan sin animar
    alVolver();
  });
  let ultimoFotograma = performance.now();
  function animar(ahora) {
    if (ahora - ultimoFotograma > PAUSA_LARGA_MS) colocarYa();
    const dt = Math.min(0.5, (ahora - ultimoFotograma) / 1000);
    ultimoFotograma = ahora;
    for (const m of estado.marcadores.values()) if (m.anim && avanzar(m.anim, ahora, dt, estado.busesSueltos)) colocar(m);
    requestAnimationFrame(animar);
  }
  requestAnimationFrame(animar);
  return { recorridoDe, colocar };
}
