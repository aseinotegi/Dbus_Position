/* Movimiento de los autobuses a lo largo del recorrido. El navegador conoce el trazado de cada viaje (puntos y metros
   acumulados) y desplaza el bus por él: en las curvas sigue la calle y gira con ella. No salta al objetivo: lo
   persigue (se acerca un 30 % por segundo, mínimo 3 m/s y como mucho VEL_MAX_MS), así que una corrección grande se
   reparte en varios segundos y el movimiento parece continuo. Usuario (9/12/2026): las correcciones de cientos de
   metros se veían como avances bruscos; con el tope de velocidad, 300 m se recorren en ~14 s en vez de ~3 s.
   El suavizado no inventa avance: el bus nunca pasa del objetivo (`t`) que da el modelo. */
import { puntoEn, rumboEn } from './util.js';

export const PERSECUCION_S = 3;
export const VEL_MIN_MS = 3;
export const VEL_MAX_MS = 22;          // ~80 km/h: más rápido que un autobús urbano no se dibuja
export const PAUSA_LARGA_MS = 2000;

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

export function crearMovimiento({ estado, alCargarRecorrido, alVolver }) {
  const recorridos = new Map();          // shape -> {puntos, acum} | 'cargando'
  function recorridoDe(shape) {
    const r = recorridos.get(shape);
    if (r && r !== 'cargando') return r;
    if (!r) {
      recorridos.set(shape, 'cargando');
      fetch(`/api/recorrido?shape=${encodeURIComponent(shape)}`).then((x) => (x.ok ? x.json() : null)).then((j) => {
        if (j && j.puntos?.length === j.acum?.length) { recorridos.set(shape, j); if (estado.datos) alCargarRecorrido(); } else recorridos.delete(shape);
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
  function colocarYa() {
    document.body.classList.add('sin-transicion');           // el giro tampoco se anima
    for (const m of estado.marcadores.values()) if (m.anim) { m.anim.m = m.anim.t; colocar(m); }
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
    for (const m of estado.marcadores.values()) {
      const a = m.anim;
      if (!a) continue;
      const falta = a.t - a.m;
      if (falta < 0.3) continue;
      if (!estado.busesSueltos) { a.m = a.t; colocar(m); continue; }   // en la burbuja: de una vez, sin animar
      a.m += pasoM(falta, dt);
      colocar(m);
    }
    requestAnimationFrame(animar);
  }
  requestAnimationFrame(animar);
  return { recorridoDe, colocar };
}
