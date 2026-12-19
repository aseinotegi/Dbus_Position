/* Centrar un punto en la parte del mapa que se ve (#205). El mapa ocupa toda la pantalla y por encima van la cabecera,
   la barra de pestañas y las hojas: centrar en todo el mapa dejaba tu punto bajo la hoja. Aquí se descuenta lo que tapa.
   Las funciones de cálculo son puras (cajas como las de getBoundingClientRect) para poder probarlas desde Node. */
import { pasosAjustes, pasosDeAqui } from './pasosubicacion.js';

// Zoom de calle al tocar ⌖: siempre el mismo, para que el punto se encuentre a la primera (luego cada uno aleja)
export const ZOOM_UBICACION = 17;
// Lo que puede tapar el mapa. Lo oculto (display: none o [hidden]) mide 0 y no cuenta. El marcador de la repetición (#464): plegado, en el
// móvil ocupa el 75 % del ancho y tapaba a medias el bus seguido, la chincheta y el viaje (en el ordenador es estrecho y margenesTapados no
// lo cuenta). Desplegado no: a 360 px llega a 533 de 640 y no dejaría sitio a ningún encuadre; quien lo abre lo está leyendo
export const TAPAN_MAPA = ['.cabecera', '#modo', '.barra-pestanas', '#hoja-buses', '#hoja-parada', '#pildora-bus', '#marcador:not([open])'];

// Cuánto tapa cada lado de `caja` (el mapa), en px, dentro de `vista` (la ventana). Una banda ancha (al menos el 60 % del
// mapa: cabecera, barra, hoja de abajo) cuenta arriba o abajo según el borde al que esté más cerca; un panel alto (al menos
// la mitad del mapa: la hoja lateral del ordenador), a la izquierda o a la derecha. Lo pequeño (botones, píldoras) no cuenta.
export function margenesTapados(caja, obstaculos, vista = caja) {
  const m = {
    arriba: Math.max(0, vista.top - caja.top), abajo: Math.max(0, caja.bottom - vista.bottom),
    izq: Math.max(0, vista.left - caja.left), der: Math.max(0, caja.right - vista.right),
  };
  for (const o of obstaculos) {
    if (!o) continue;
    const ancho = Math.min(o.right, caja.right) - Math.max(o.left, caja.left);
    const alto = Math.min(o.bottom, caja.bottom) - Math.max(o.top, caja.top);
    if (ancho <= 0 || alto <= 0) continue;
    if (ancho >= caja.width * 0.6) {
      if (o.top - caja.top <= caja.bottom - o.bottom) m.arriba = Math.max(m.arriba, o.bottom - caja.top);
      else m.abajo = Math.max(m.abajo, caja.bottom - o.top);
    } else if (alto >= caja.height * 0.5) {
      if (o.left - caja.left <= caja.right - o.right) m.izq = Math.max(m.izq, o.right - caja.left);
      else m.der = Math.max(m.der, caja.right - o.left);
    }
  }
  return m;
}

// Centro de la parte visible, relativo a la esquina del mapa. Si lo tapado deja menos de 80 px, se usa el centro del mapa.
export function centroVisible(caja, m) {
  const libreX = caja.width - m.izq - m.der, libreY = caja.height - m.arriba - m.abajo;
  return {
    x: libreX >= 80 ? m.izq + libreX / 2 : caja.width / 2,
    y: libreY >= 80 ? m.arriba + libreY / 2 : caja.height / 2,
  };
}

// El rectángulo del mapa que se ve de verdad (#391): la caja del mapa y lo que tapa cada lado (cabecera, barra, hojas, píldora). El
// único sitio que lo mide, para centrar y para encuadrar. `obstaculos` y `vista` se inyectan en las pruebas; en la app salen del documento.
export function rectVisible(mapa, { obstaculos, vista } = {}) {
  // Leaflet centra con el tamaño que cree que tiene el mapa: si la caja cambió (en el ordenador, el panel lateral) y nadie se lo
  // dijo, el punto quedaba media anchura de panel desplazado. Primero, que coincidan.
  mapa.invalidateSize?.({ pan: false });
  const caja = mapa.getContainer().getBoundingClientRect();
  const doc = globalThis.document;
  obstaculos ??= doc ? TAPAN_MAPA.map((s) => doc.querySelector(s)?.getBoundingClientRect()).filter(Boolean) : [];
  vista ??= globalThis.innerWidth ? { top: 0, left: 0, right: globalThis.innerWidth, bottom: globalThis.innerHeight } : caja;
  return { caja, m: margenesTapados(caja, obstaculos, vista) };
}

// ¿Se ve `latlng`, a `margen` px o más de los bordes de lo visible?
// `extra`: lo que tapa además cada lado ({izq, der, arriba, abajo}, en px), como la ventana de la parada en el ordenador
// La píldora «Activar ubicación» (arriba, de 44 px) es pequeña para contar como banda, pero tapaba el bus o la parada al encuadrar (#391)
function bajoPildora(caja, m) {
  const r = globalThis.document?.querySelector?.('#btn-ubicacion.pildora')?.getBoundingClientRect?.();
  return r && r.height && r.top < caja.top + caja.height / 2 ? Math.max(0, r.bottom - caja.top - m.arriba) : 0;
}
const conExtra = ({ caja, m }, extra = {}) => ({ caja, m: { izq: m.izq + (extra.izq || 0), der: m.der + (extra.der || 0),
  arriba: m.arriba + Math.max(extra.arriba || 0, bajoPildora(caja, m)), abajo: m.abajo + (extra.abajo || 0) } });
export function dentroDeVisible(mapa, latlng, { margen = 8, extra, ...o } = {}) {
  const { caja, m } = conExtra(rectVisible(mapa, o), extra), p = mapa.latLngToContainerPoint(latlng);
  return p.x >= m.izq + margen && p.x <= caja.width - m.der - margen && p.y >= m.arriba + margen && p.y <= caja.height - m.abajo - margen;
}

// Encuadra `puntos` ([lat, lon]) dentro de lo visible, con `margen` px de aire en cada lado (sin animar, como el resto de encuadres)
// `zoomMin` (#398, en el móvil): si no cabe todo a ese zoom, mandan `ancla` (la parada) y el final de `ruta` (el tramo más cercano a
// ella), lo que quepa. Devuelve true si se ha recortado
export function encuadrarEnVisible(mapa, puntos, { margen = 32, maxZoom = 17, extra, zoomMin, ancla, ruta = [], ...o } = {}) {
  if (!puntos.length) return false;
  const { caja, m } = conExtra(rectVisible(mapa, o), extra);
  const ancho = caja.width - m.izq - m.der - 2 * margen, alto = caja.height - m.arriba - m.abajo - 2 * margen;
  const cabe = (pts) => { const p = pts.map((q) => mapa.project(q, zoomMin)), x = p.map((a) => a.x), y = p.map((a) => a.y);
    return Math.max(...x) - Math.min(...x) <= ancho && Math.max(...y) - Math.min(...y) <= alto; };
  const recorta = !!(zoomMin && ancla && mapa.project && !cabe(puntos));
  if (recorta) {          // desde la parada hacia atrás, vértice a vértice; del primero que no cabe, el trozo de su tramo que sí
    puntos = [ancla];
    for (let i = ruta.length - 1; i >= 0; i--) {
      if (cabe([...puntos, ruta[i]])) { puntos.push(ruta[i]); continue; }
      const a = puntos.at(-1), b = ruta[i], en = (f) => [a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f];
      let si = 0, no = 1;
      for (let k = 0; k < 12; k++) { const f = (si + no) / 2; if (cabe([...puntos, en(f)])) si = f; else no = f; }
      if (si > 0) puntos.push(en(si));
      break;
    }
  }
  const lat = puntos.map((q) => q[0]), lon = puntos.map((q) => q[1]);
  mapa.fitBounds([[Math.min(...lat), Math.min(...lon)], [Math.max(...lat), Math.max(...lon)]],
    { paddingTopLeft: [m.izq + margen, m.arriba + margen], paddingBottomRight: [m.der + margen, m.abajo + margen], maxZoom, animate: false });
  return recorta;
}

// Mueve el mapa para que `latlng` quede en el centro de lo visible, con `zoom`. Sin animación si la persona pide menos movimiento.
export function centrarEnVisible(mapa, latlng, { zoom = ZOOM_UBICACION, obstaculos, vista, animar = true } = {}) {
  const { caja, m } = rectVisible(mapa, { obstaculos, vista });
  const c = centroVisible(caja, m);
  const p = mapa.project(latlng, zoom);
  const centro = mapa.unproject({ x: p.x - (c.x - caja.width / 2), y: p.y - (c.y - caja.height / 2) }, zoom);
  mapa.setView(centro, zoom, { animate: animar && !menosMovimiento() });
}

export const menosMovimiento = () => !!globalThis.matchMedia?.('(prefers-reduced-motion: reduce)').matches;

// Pulso breve en tu punto para que se vea al llegar (el CSS lo quita con prefers-reduced-motion). Se reinicia si ya estaba.
export function pulsar(elemento, ms = 1800) {
  if (!elemento) return;
  elemento.classList.remove('yo-pulso');
  void elemento.offsetWidth;                 // vuelve a arrancar la animación aunque se toque ⌖ dos veces seguidas
  elemento.classList.add('yo-pulso');
  clearTimeout(elemento._pulso);
  elemento._pulso = setTimeout(() => elemento.classList.remove('yo-pulso'), ms);
}

/* ⌖ sin ubicación (#349): el mismo botón. Sin ubicación es una píldora «Activar ubicación» (44 px); si el permiso está por preguntar, tocarla lo
   pide; si está denegado (o el navegador dice PERMISSION_DENIED), abre una nota con los pasos de los ajustes. Vista la nota una vez, la píldora
   se encoge a un ⌖ tachado (con una raya, no solo con el color). Con ubicación, o con la zona aproximada, ⌖ de siempre */
export const CLAVE_NOTA_UBICACION = 'plataforma.ubicacion.nota';
export const ESPERA_RESPUESTA_MS = 15000;     // tras tocar, plazo para que un «no» del navegador abra la nota
// 'normal' | 'pildora' | 'tachada'. Sin la API de permisos (`permiso` null) se decide por lo que pasó: «denegada» o «fallo»
// #422: con la ubicación recordada (`ubicacionRecordada`) y `prompt`, la app ya la está pidiendo al abrir: ⌖, no «Activar ubicación»
export function formaBoton({ yo, aprox, ubicacion, permiso, notaVista, ubicacionRecordada }) {
  if (yo || aprox || ubicacion === 'no-disponible') return 'normal';      // sin geolocalización (http) la píldora no ayudaría: ⌖ explica
  if (permiso === 'denied' || ubicacion === 'denegada') return notaVista ? 'tachada' : 'pildora';
  return (permiso === 'prompt' && !ubicacionRecordada) || ubicacion === 'fallo' ? 'pildora' : 'normal';
}
// El texto de la píldora (#468): «Activar ubicación» solo si tocarla puede pedirla; con el permiso denegado, el estado
export const textoPildora = (denegado) => (denegado ? 'Sin permiso de ubicación' : 'Activar ubicación');
// Los pasos según dónde corre (la app de Android o de iOS, o cada navegador: #425), en pasosubicacion.js
export { pasosAjustes };
// #446: con Cerca a la vista sin permiso, su hoja ya lo dice con los mismos pasos. Antes de abrir la nota se pregunta con este aviso; si
// alguien lo atiende (`detail.atendido`: la hoja enseña el suyo y le lleva el foco), la nota no sale encima: un solo aviso
export const EVENTO_AVISO_UBICACION = 'garaiz:aviso-ubicacion';
function avisoAtendido() {
  const E = globalThis.CustomEvent;
  if (typeof E !== 'function' || typeof globalThis.dispatchEvent !== 'function') return false;
  const e = new E(EVENTO_AVISO_UBICACION, { detail: { atendido: false } });
  globalThis.dispatchEvent(e);
  return e.detail.atendido === true;
}

// `estado` (yo, aprox, ubicacion) lo escribe origen.js; aquí solo se lee, cada medio segundo (sin enganches en el origen). `permiso` es vigilarPermiso
export function crearBotonUbicacion({ estado, tocar, permiso, doc = globalThis.document, almacen = globalThis.localStorage, reloj = () => Date.now() }) {
  const boton = doc.getElementById('btn-ubicacion'), nota = doc.getElementById('nota-ubicacion');
  const leerVista = () => { try { return almacen?.getItem(CLAVE_NOTA_UBICACION) === 'si'; } catch { return false; } };
  let forma = null, textoAntes = '', esperaHasta = 0, ubicacionAntes = null, abridor = null, olvidado = false;
  // ¿Denegado? Lo dice la API de permisos; sin ella (WebView, Safari viejo: `null`), lo dice el último «no» del navegador (error 1) (#368, 6).
  // Ese «no» se olvida al volver a la app (quien siguió los pasos y dio el permiso en los ajustes): el siguiente toque vuelve a preguntar
  const sinApi = () => (permiso?.estado?.() ?? null) === null;
  const denegado = () => permiso?.estado?.() === 'denied' || (sinApi() && estado.ubicacion === 'denegada' && !olvidado);
  doc.addEventListener?.('visibilitychange', () => { if (doc.visibilityState === 'visible' && sinApi()) olvidado = true; });
  const actual = () => formaBoton({ ...estado, permiso: permiso?.estado?.() ?? null, notaVista: leerVista() });
  function pintar() {
    // Un «no» después de tocar (la petición acaba de pasar por «pendiente»): la nota, en vez del aviso breve
    if (esperaHasta && estado.ubicacion === 'denegada' && ubicacionAntes !== 'denegada' && reloj() <= esperaHasta) { esperaHasta = 0; abrirNota(); }
    ubicacionAntes = estado.ubicacion;
    if (estado.ubicacion !== 'denegada') olvidado = false;          // otra respuesta: un «no» nuevo vuelve a contar
    // #468: con el permiso ya denegado, tocar no puede activarla (abre los pasos): la píldora dice lo que pasa, no lo que no hará
    const f = actual(), texto = f === 'pildora' ? textoPildora(denegado()) : '';
    if (f === forma && texto === textoAntes) return;
    forma = f; textoAntes = texto;
    boton.classList.toggle('pildora', f === 'pildora');
    boton.classList.toggle('tachada', f === 'tachada');
    boton.querySelector('.control-texto').textContent = texto ? t(texto) : '';
    boton.ariaLabel = texto ? t(texto) : f === 'tachada' ? t('Ubicación desactivada') : t('Mi ubicación');
  }
  function abrirNota() {
    const aviso = doc.getElementById('aviso-breve');
    if (aviso) aviso.hidden = true;
    const enLaHoja = avisoAtendido();
    if (!enLaHoja) {
      doc.getElementById('nota-ubicacion-pasos').textContent = pasosDeAqui();
      nota.hidden = false;
      nota.focus?.();
    }
    try { almacen?.setItem(CLAVE_NOTA_UBICACION, 'si'); } catch { /* sin almacén: se verá otra vez */ }
    pintar();
  }
  // Al cerrar, el foco vuelve a quien la pidió (⌖ o «Usar mi ubicación»), si sigue en la página
  // (`devolverFoco` false: se cierra porque el foco o el dedo ya se fueron a otra parte, y no se les quita)
  function cerrarNota(devolverFoco = true) {
    if (nota.hidden) return;
    nota.hidden = true;
    if (devolverFoco) (abridor && abridor.isConnected !== false ? abridor : boton).focus?.();
    abridor = null;
  }
  // Pedir la ubicación de la persona: lo mismo desde ⌖ que desde «Usar mi ubicación» (#368, 2). Denegado: los pasos; si no, se pregunta y,
  // si el navegador dice que no, la nota (pintar). `quien` la pidió (en WebKit tocar un botón no le da el foco): ahí vuelve el foco al cerrarla
  function pedir(quien) {
    abridor = quien || (doc.activeElement && doc.activeElement !== doc.body ? doc.activeElement : boton);
    if (denegado()) return abrirNota();                            // el navegador ya no deja preguntar: los pasos
    esperaHasta = reloj() + ESPERA_RESPUESTA_MS;
    ubicacionAntes = estado.ubicacion;
    tocar();
    pintar();
  }
  boton.onclick = () => (nota.hidden ? pedir(boton) : cerrarNota());
  doc.getElementById('nota-ubicacion-cerrar').onclick = cerrarNota;
  nota.addEventListener('keydown', (e) => { if (e.key === 'Escape') cerrarNota(); });
  // #429: la nota no se queda encima tapando lo de debajo (la primera sugerencia de «¿A dónde vas?», la primera línea de Líneas). Es un
  // aviso, no un diálogo modal: tocar fuera de ella (otra pestaña, el mapa, un campo) o llevar el foco a otra parte la cierra, como un
  // menú. ⌖ queda fuera: tocarlo ya la cierra (onclick)
  const fuera = (e) => !nota.hidden && !nota.contains?.(e.target) && !boton.contains?.(e.target);
  doc.addEventListener?.('pointerdown', (e) => { if (fuera(e)) cerrarNota(false); }, true);
  doc.addEventListener?.('focusin', (e) => { if (fuera(e)) cerrarNota(false); });
  pintar();
  setInterval(pintar, 500);
  // #400: al cambiar de idioma, sus textos de nuevo aunque la forma no cambie
  const repintar = () => { forma = null; pintar(); };
  return { pintar, repintar, abrirNota, cerrarNota, pedir, forma: () => forma };
}
