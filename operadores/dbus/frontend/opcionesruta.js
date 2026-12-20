/* «Opciones de ruta» en «Ir» (#503, dirección): una sola elegida a la vez (Mejor ruta, la de siempre; Menos transbordos; Menos distancia a
   pie; Llegada más temprano). Un grupo de radio nativo dentro de un <details>, como la hora: teclado (flechas) y lector de pantalla («marcado»)
   sin menú a mano. Con un filtro distinto de «Mejor ruta», un botón «✓ Menos transbordos» en la fila de la hora lo quita con un toque. La
   elección se recuerda solo en el móvil (`plataforma.criterioRuta`); un valor raro vuelve a «Mejor ruta». Lo puro se prueba en Node. */
export const CRITERIOS = ['mejor', 'transbordos', 'a_pie', 'llegada'];
export const NOMBRE_CRITERIO = { mejor: 'Mejor ruta', transbordos: 'Menos transbordos', a_pie: 'Menos distancia a pie', llegada: 'Llegada más temprano' };
export const CLAVE_CRITERIO = 'plataforma.criterioRuta';
export const criterioValido = (c) => (CRITERIOS.includes(c) ? c : 'mejor');
export function leerCriterio(almacen = globalThis.localStorage) {
  try { return criterioValido(almacen?.getItem(CLAVE_CRITERIO)); } catch { return 'mejor'; }
}
export function guardarCriterio(c, almacen = globalThis.localStorage) {
  try { if (criterioValido(c) === 'mejor') almacen?.removeItem(CLAVE_CRITERIO); else almacen?.setItem(CLAVE_CRITERIO, c); } catch { /* sin almacén: vale hasta cerrar */ }
}
// «10:30» de la respuesta (`llegada_max`); si no viene bien, la hora pedida
const HHMM = /^\d{1,2}:\d\d$/;
export const horaTope = (d, m) => (HHMM.test(d?.llegada_max ?? '') ? d.llegada_max : m?.hora);
/* Lo que la respuesta dice que ha hecho, frente a lo pedido. Nunca se afirma más: si se pidió llegar a una hora y la respuesta no viene en
   `modo: "llegada"` (un planificador anterior la ignora y da salidas desde ahora), esas opciones no valen; si se pidió un filtro y la
   respuesta no lo nombra en `criterio`, la lista es la de siempre y se dice */
export function cumple(d, m, criterio) {
  return { llegada: !m?.llegada || d?.modo === 'llegada', criterio: criterioValido(criterio) === 'mejor' || d?.criterio === criterio };
}

/* La API no busca por llegada antes de LLEGADA_DESDE (422; el día de servicio empieza ahí): no se pide y se dice qué hacer. Si aun así
   llega un 422 con una llegada, el mismo texto */
export const LLEGADA_DESDE = '04:00';
export const llegadaMuyTemprana = (m) => !!m?.llegada && /^\d{1,2}:\d\d$/.test(m.hora ?? '') && m.hora.padStart(5, '0') < LLEGADA_DESDE;
export const textoLlegadaTemprana = () => t('Para llegar antes de las {h}, busca por hora de salida.', { h: LLEGADA_DESDE });

// La pieza en la página: `alCambiar()` vuelve a pedir el plan con el criterio nuevo
export function crearOpcionesRuta({ almacen = globalThis.localStorage, alCambiar = () => {} } = {}) {
  const $ = (s) => document.querySelector(s);
  const menu = $('#adv-ruta-menu'), filtro = $('#adv-filtro');
  let criterio = leerCriterio(almacen);
  const radios = () => [...document.querySelectorAll('#adv-ruta input[name="adv-criterio"]')];
  function pintar() {
    radios().forEach((r) => { r.checked = r.value === criterio; });
    const puesto = criterio !== 'mejor', nombre = t(NOMBRE_CRITERIO[criterio]);
    filtro.hidden = !puesto;
    $('#adv-filtro-texto').textContent = puesto ? nombre : '';
    filtro.setAttribute('aria-label', puesto ? t('Quitar el filtro {x}', { x: nombre }) : '');
    filtro.title = puesto ? t('Quitar el filtro {x}', { x: nombre }) : '';
    menu.classList.toggle('con-filtro', puesto);
  }
  const cerrar = (foco = true) => { if (!menu.open) return; menu.open = false; if (foco) menu.querySelector('summary').focus({ preventScroll: true }); };
  function poner(c, { foco } = {}) {
    const nuevo = criterioValido(c);
    if (nuevo === criterio) { pintar(); return; }
    criterio = nuevo; guardarCriterio(criterio, almacen); pintar();
    if (foco) foco.focus({ preventScroll: true });
    alCambiar();
  }
  // Con las flechas el grupo de radio cambia la elegida sin cerrar (se puede seguir mirando); con un toque o Espacio, se elige y se cierra
  radios().forEach((r) => r.addEventListener('change', () => { if (r.checked) poner(r.value); }));
  radios().forEach((r) => r.addEventListener('click', (e) => { if (e.detail > 0) cerrar(); }));      // las flechas también dan «click», con detail 0
  radios().forEach((r) => r.addEventListener('keydown', (e) => { if (e.key === 'Enter') { e.preventDefault(); cerrar(); } }));
  filtro.addEventListener('click', () => poner('mejor', { foco: menu.querySelector('summary') }));
  menu.addEventListener('keydown', (e) => { if (e.key === 'Escape' && menu.open) { e.stopPropagation(); e.preventDefault(); cerrar(); } });
  document.addEventListener('pointerdown', (e) => { if (menu.open && !menu.contains(e.target)) cerrar(false); });
  // Un desplegable a la vez: abrir uno cierra el de la hora (y al revés, en planifica.js)
  menu.addEventListener('toggle', () => { if (menu.open) { const h = $('#adv-hora-menu'); if (h?.open) h.open = false; } });
  globalThis.addEventListener?.('garaiz:idioma', pintar);
  pintar();
  return { get criterio() { return criterio; }, cerrar, pintar };
}
