/* Centrar un punto en la parte del mapa que se ve (#205). El mapa ocupa toda la pantalla y por encima van la cabecera,
   la barra de pestañas y las hojas: centrar en todo el mapa dejaba tu punto bajo la hoja. Aquí se descuenta lo que tapa.
   Las funciones de cálculo son puras (cajas como las de getBoundingClientRect) para poder probarlas desde Node. */

// Zoom de calle al tocar ⌖: siempre el mismo, para que el punto se encuentre a la primera (luego cada uno aleja)
export const ZOOM_UBICACION = 17;
// Lo que puede tapar el mapa. Lo oculto (display: none o [hidden]) mide 0 y no cuenta.
export const TAPAN_MAPA = ['.cabecera', '.barra-pestanas', '#hoja-buses', '#hoja-parada', '#pildora-bus'];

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

// Mueve el mapa para que `latlng` quede en el centro de lo visible, con `zoom`. `obstaculos` y `vista` se inyectan en las
// pruebas; en la app salen del documento. Sin animación si la persona pide menos movimiento.
export function centrarEnVisible(mapa, latlng, { zoom = ZOOM_UBICACION, obstaculos, vista, animar = true } = {}) {
  // Leaflet centra con el tamaño que cree que tiene el mapa: si la caja cambió (en el ordenador, el panel lateral) y nadie se lo
  // dijo, el punto quedaba media anchura de panel desplazado. Primero, que coincidan.
  mapa.invalidateSize?.({ pan: false });
  const caja = mapa.getContainer().getBoundingClientRect();
  const doc = globalThis.document;
  obstaculos ??= doc ? TAPAN_MAPA.map((s) => doc.querySelector(s)?.getBoundingClientRect()).filter(Boolean) : [];
  vista ??= globalThis.innerWidth ? { top: 0, left: 0, right: globalThis.innerWidth, bottom: globalThis.innerHeight } : caja;
  const c = centroVisible(caja, margenesTapados(caja, obstaculos, vista));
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
