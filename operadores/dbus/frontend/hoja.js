/* Hoja de abajo (lista de buses y Cerca, con «¿A dónde vas?») y pestañas de la app (Mapa · Líneas · Cerca · Favoritos · Información).
   Se enlaza con funciones porque necesita a Cerca, Líneas y las tarjetas, que se crean después. */
// Qué panel de la hoja se oculta según la pestaña elegida
export const panelesDe = (tab) => ({ cerca: tab !== 'cerca', lista: tab !== 'buses' });
// Arrastrar la cabecera: true al subir y false al bajar, solo si se movió de verdad (más de 30 px); si no, null
export const gestoHoja = (dy, arrastrado) => (arrastrado && Math.abs(dy) > 30 ? dy < 0 : null);
// Un toque en el mapa recoge la hoja si está desplegada (también con un viaje abierto: así se ve su trazado). Leaflet no
// da «click» al arrastrar ni al hacer zoom, y las marcas no lo propagan: abren su parada sin recoger la hoja.
export const recogeAlTocarMapa = (abierta) => abierta === true;

// #349: tres posiciones en el móvil: la barra (solo el asa), el reposo (la primera parada entera, sin tapar el mapa) y entera. Con un
// viaje la hoja tiene sus propias alturas (planifica.js): de la barra pasa a entera y vuelve
// #468: si todo cabe en el reposo (Cerca sin permiso: la caja y el aviso), «entera» mide lo mismo y el asa parecía no hacer nada: del
// reposo baja a la barra (`cabe`)
export const POSICIONES = ['barra', 'reposo', 'entera'];
const pasos = (viaje, cabe = false) => (viaje ? ['barra', 'entera'] : cabe ? ['barra', 'reposo'] : POSICIONES);
export const siguientePos = (pos, viaje = false, cabe = false) => { const p = pasos(viaje, cabe); return p[(p.indexOf(pos) + 1) % p.length]; };
export const pasoArrastre = (pos, sube, viaje = false) => {
  const p = pasos(viaje), i = Math.max(0, p.indexOf(pos));
  return p[Math.min(p.length - 1, Math.max(0, i + (sube ? 1 : -1)))];
};
// Lo que hará el asa al tocarla, según adónde va
export const ACCION_ASA = { reposo: 'Mostrar la lista', entera: 'Ampliar la lista', barra: 'Recoger la lista' };
// Alto del reposo: el 40 % de lo visible y al menos 256 px; si la primera parada no cabe (letra grande), crece hasta la mitad
export const altoReposo = (alto, necesario = 0) => {
  const base = Math.max(Math.round(alto * 0.4), 256);
  return Math.round(Math.min(Math.max(base, necesario), Math.max(base, alto * 0.5)));
};
// Alto con un viaje (#387): hasta el final de la tercera opción (o de la última), entre el 35 % y el 55 % de lo visible. Un aviso fijo sobre
// las opciones (la salida aproximada, #447) sube el tope en lo que mide: el sitio se lo quita al mapa, no a las opciones
export const altoViaje = (alto, necesario, aviso = 0) => Math.round(Math.min(alto * 0.55 + aviso, Math.max(necesario, alto * 0.35)));

// Un doble toque (zoom) no debe recoger la hoja: Leaflet da «click» en el primer toque y «dblclick» después. Se espera
// un instante (250 ms, no se nota) y, si llega el doble, se anula. `plazo` y `anular` se inyectan para probarlo.
export const ESPERA_DOBLE_TOQUE = 250;
export function toqueSimple(accion, { plazo = setTimeout, anular = clearTimeout, ms = ESPERA_DOBLE_TOQUE } = {}) {
  let pendiente = null;
  const cancelar = () => { if (pendiente != null) { anular(pendiente); pendiente = null; } };
  return {
    toque: () => { cancelar(); pendiente = plazo(() => { pendiente = null; accion(); }, ms); },
    doble: cancelar,
  };
}

// #386: en iOS (y Chrome de Android) el teclado no encoge la página, solo lo visible (`visualViewport`): la hoja, pegada al fondo,
// quedaba debajo y se escribía a ciegas. Con un campo de la hoja activo, se sube hasta el borde del teclado y no pasa de lo visible.
// `zona`: el rectángulo de .zona-mapa; `vv`: el visualViewport. null si el teclado no tapa nada
export const huecoTeclado = (zona, vv) => {
  if (!zona || !vv) return null;
  const fondo = vv.offsetTop + vv.height, abajo = Math.round(zona.bottom - fondo);
  return abajo < 1 ? null : { abajo, alto: Math.max(0, Math.round(fondo - Math.max(zona.top, vv.offsetTop) - 8)) };
};

// #306 (WCAG 2.4.11): con Líneas, Favoritos o Información abiertas, lo que queda detrás no recibe el foco ni lo lee el lector (`inert`).
// En el móvil la vista tapa todo el mapa; en el ordenador es un panel a la izquierda, encima de la hoja y de la ficha de parada, y el
// mapa de la derecha se sigue usando
export const VISTAS_PANEL = ['lineas', 'favoritos', 'info'];
const DETRAS_SIEMPRE = ['#hoja-buses', '#hoja-parada'];
const DETRAS_MOVIL = ['#chincheta-barra', '#mapa', '#marcador', '.controles', '#od-mapa', '#chip-lineas', '#pildora-bus'];
export const detrasDe = (vista, esAncho) => (VISTAS_PANEL.includes(vista) ? [...DETRAS_SIEMPRE, ...(esAncho ? [] : DETRAS_MOVIL)] : []);
const TODO_DETRAS = [...DETRAS_SIEMPRE, ...DETRAS_MOVIL];

export function crearHoja({ estado, mapa, vl, visible, pintarLista, cerrarTarjeta, fuera }) {
  const $ = (s) => document.querySelector(s);
  const posDe = () => $('#hoja-buses').dataset.pos || 'barra';
  // ¿Lo de la hoja se ve entero en el reposo? (sin desplazar: «entera» no enseñaría nada más)
  const cabe = () => { const c = $('#hoja-cuerpo'); return posDe() === 'reposo' && c.clientHeight > 0 && c.scrollHeight <= c.clientHeight + 1; };
  // `abrir`: true sube a reposo (si estaba en la barra), false baja a la barra y sin nada da el paso siguiente (el asa)
  function alternarHoja(abrir) {
    const h = $('#hoja-buses'), antes = posDe(), dos = h.classList.contains('viajando');
    ponerPos(abrir === true ? (antes === 'barra' ? (dos ? 'entera' : 'reposo') : antes) : abrir === false ? 'barra' : siguientePos(antes, dos, cabe()));
  }
  function ponerPos(pos) {
    const h = $('#hoja-buses'), nueva = pos !== 'barra';
    h.classList.remove('mitad', 'baja');   // la media altura de un viaje (planifica.js) se deja al mover la hoja a mano
    h.dataset.pos = pos;
    h.dataset.abierta = String(nueva);
    if (nueva) { fuera.alSubirHoja?.(); ajustarReposo(); }      // subir la hoja (asa o arrastre) cierra el seguimiento de un bus
    ponerAsa();
  }
  // #349: en el móvil el asa no lleva texto propio (antes una pastilla): su nombre es lo que se ve (el resumen, si se ve)
  // más lo que hará al tocarla, para el lector (WCAG 2.5.3 y 2.5.7: arrastrar no es la única forma). En el ordenador la lista no se
  // oculta: la cabecera no anuncia estado ni acción, y no está en el orden del tabulador
  const ancho = matchMedia('(min-width: 900px)');
  function ponerAsa() {
    const asa = $('#hoja-asa'), pos = posDe();
    if (ancho.matches) {
      ['aria-expanded', 'aria-controls'].forEach((a) => asa.removeAttribute(a));
      $('#hoja-accion').textContent = '';
      asa.tabIndex = -1;
      return;
    }
    asa.removeAttribute('tabindex');
    asa.setAttribute('aria-controls', 'hoja-cuerpo');
    asa.setAttribute('aria-expanded', String(pos !== 'barra'));
    $('#hoja-accion').textContent = ` ${t(ACCION_ASA[siguientePos(pos, $('#hoja-buses').classList.contains('viajando'), cabe())])}`;
  }
  // El reposo deja ver enteras la caja «Desde dónde / A dónde» y dos filas del historial (#386) o, sin historial, la primera parada de Cerca
  // con su primera salida (también con la letra grande), sin pasar de media pantalla
  function ajustarReposo() {
    const cuerpo = $('#hoja-cuerpo'), enCerca = !$('#panel-cerca').hidden;
    const fila = enCerca && ($('#adv-recientes:not([hidden]) > li:nth-child(2)') || $('#adv-recientes:not([hidden]) > li')
      || $('#cerca-lista .cerca-tarjeta .llegadas > li'));
    if (ancho.matches || !cuerpo.offsetHeight) return;
    // Lo que ocupa el asa dentro de la hoja: en Cerca sube 20 px por encima del borde (margen negativo) para tener 44 px de toque
    const asa = $('#hoja-asa'), enAsa = asa.offsetHeight + (globalThis.getComputedStyle ? parseFloat(getComputedStyle(asa).marginTop) || 0 : 0);
    const necesario = fila ? fila.getBoundingClientRect().bottom - cuerpo.getBoundingClientRect().top + cuerpo.scrollTop + enAsa + 16 : 0;
    const alto = globalThis.visualViewport?.height || innerHeight, op = $('#adv-lista > li:nth-child(3)') || $('#adv-lista > li:last-child');
    $('#hoja-buses').style.setProperty('--alto-reposo', `${altoReposo(alto, necesario)}px`);
    const filaAviso = $('.adv-aprox-fila'), altoAviso = Number(filaAviso?.getBoundingClientRect().height) || 0;      // con su hueco en #adv-viaje
    const aviso = altoAviso && altoAviso + (parseFloat(globalThis.getComputedStyle?.(filaAviso.parentElement).rowGap) || 0);
    if (op) $('#hoja-buses').style.setProperty('--alto-viaje', `${altoViaje(alto, op.getBoundingClientRect().bottom - cuerpo.getBoundingClientRect().top
      + cuerpo.scrollTop + enAsa + 12, aviso)}px`);
    // #439: un viaje que no cabe baja la hoja («baja», encuadreviaje.js), pero nunca por encima del final de la primera opción: se aleja más
    const op1 = $('#adv-lista > li:first-child .adv-fila');      // la fila, sin el detalle abierto
    if (op1) $('#hoja-buses').style.setProperty('--alto-baja', `${Math.round(op1.getBoundingClientRect().bottom - cuerpo.getBoundingClientRect().top
      + cuerpo.scrollTop + enAsa + 12)}px`);
  }
  // Con el teclado abierto, la hoja sobre él y el campo activo a la vista (huecoTeclado)
  let tecladoPendiente = false;
  function ajustarTeclado() {
    tecladoPendiente = false;
    const h = $('#hoja-buses'), activo = document.activeElement;
    const campo = !ancho.matches && activo?.matches?.('input, textarea') && h.contains(activo);
    const hueco = campo ? huecoTeclado($('.zona-mapa').getBoundingClientRect(), globalThis.visualViewport) : null;
    h.style.bottom = hueco ? `${hueco.abajo}px` : '';
    h.style.maxHeight = hueco ? `${hueco.alto}px` : '';
    h.classList.toggle('teclado', !!hueco);
    if (!hueco) return;
    const cuerpo = $('#hoja-cuerpo'), c = cuerpo.getBoundingClientRect(), r = activo.getBoundingClientRect();
    if (r.top < c.top) cuerpo.scrollTop -= c.top - r.top + 8;
    else if (r.bottom > c.bottom) cuerpo.scrollTop += r.bottom - c.bottom + 8;
  }
  const pedirTeclado = () => { if (!tecladoPendiente) { tecladoPendiente = true; requestAnimationFrame(ajustarTeclado); } };
  ['resize', 'scroll'].forEach((e) => globalThis.visualViewport?.addEventListener(e, pedirTeclado));
  document.addEventListener?.('focusin', pedirTeclado);
  document.addEventListener?.('focusout', pedirTeclado);
  // Lo de encima del campo puede cambiar de alto después de desplazar la hoja (con «Texto grande», al elegir el origen; probador de #389)
  if (typeof globalThis.ResizeObserver === 'function') {
    const vigia = new globalThis.ResizeObserver(() => { if ($('#hoja-buses').classList.contains('teclado')) pedirTeclado(); });
    [...($('#hoja-cuerpo')?.children || [])].forEach((e) => vigia.observe(e));
  }
  ponerAsa();
  ancho.addEventListener('change', ponerAsa);
  globalThis.addEventListener?.('garaiz:idioma', ponerAsa);       // #400: el idioma cambia sin recargar
  globalThis.visualViewport?.addEventListener('resize', ajustarReposo);
  if (globalThis.ResizeObserver) { const ro = new ResizeObserver(() => { ajustarReposo(); ponerAsa(); }); ro.observe($('#cerca-lista')); ro.observe($('#adv-recientes')); ro.observe($('#adv')); }
  // Tocar la cabecera da el paso siguiente; arrastrarla sube o baja un paso. El arrastre no llega al navegador (con «touch-action: none»),
  // que antes lo tomaba por «tirar para recargar» y recargaba la página.
  const asa = $('#hoja-asa');
  let y0 = null, arrastrado = false;
  asa.addEventListener('pointerdown', (e) => { y0 = e.clientY; arrastrado = false; });
  asa.addEventListener('pointermove', (e) => { if (y0 != null && Math.abs(e.clientY - y0) > 12) arrastrado = true; });
  asa.addEventListener('pointerup', (e) => {
    if (y0 == null) return;
    const sube = gestoHoja(e.clientY - y0, arrastrado);
    y0 = null;
    if (sube != null) ponerPos(pasoArrastre(posDe(), sube, $('#hoja-buses').classList.contains('viajando')));
  });
  asa.addEventListener('click', () => { if (!arrastrado) alternarHoja(); arrastrado = false; });

  const recoger = toqueSimple(() => { if (recogeAlTocarMapa($('#hoja-buses').dataset.abierta === 'true')) alternarHoja(false); });
  mapa.on('click', recoger.toque);
  mapa.on('dblclick zoomstart', recoger.doble);

  // Lo de detrás de la vista abierta, `inert`; lo demás, no. Al pasar de móvil a ordenador (o al revés) cambia lo que queda detrás
  function ponerDetras() {
    const detras = new Set(detrasDe(document.body.dataset.vista, ancho.matches));
    TODO_DETRAS.forEach((s) => document.querySelectorAll(s).forEach((el) => { el.inert = detras.has(s); }));
  }
  ancho.addEventListener('change', ponerDetras);

  function cambiarTab(tab) {
    estado.tab = tab;
    const p = panelesDe(tab);
    document.querySelectorAll('.pestanas-hoja button').forEach((b) => b.setAttribute('aria-selected', String(b.dataset.tab === tab)));
    $('#panel-cerca').hidden = p.cerca;
    $('#lista').hidden = p.lista;
    window.limpiarPlan?.(tab);   // fuera de Cerca el viaje se aparta y al volver sigue igual (planifica.js, #413)
    if (estado.datos) pintarLista(estado.datos.vehiculos.filter((v) => visible(v.linea)));
  }
  document.querySelectorAll('.pestanas-hoja button').forEach((b) => b.addEventListener('click', () => cambiarTab(b.dataset.tab)));

  // `conservarSeguimiento`: seguir un viaje desde Favoritos lleva al mapa sin cerrarlo
  function abrirVista(v, { conservarSeguimiento = false } = {}) {
    if (!conservarSeguimiento) fuera.cerrarSeguir?.();            // el viaje que seguías se cierra al cambiar de pestaña
    document.body.dataset.vista = v;
    // En el ordenador el mapa cambia de ancho con la vista (el panel lateral): que Leaflet lo sepa, sin mover lo que se ve
    mapa.invalidateSize({ pan: false });
    $('#vista-info').hidden = v !== 'info';
    $('#vista-favoritos').hidden = v !== 'favoritos';
    if (v === 'cerca') estado.capaCerca.addTo(mapa); else estado.capaCerca.remove();
    document.querySelectorAll('.pestana-app').forEach((b) => (b.dataset.vista === v ? b.setAttribute('aria-current', 'page') : b.removeAttribute('aria-current')));
    $('#vista-lineas').hidden = v !== 'lineas';
    ponerDetras();
    cerrarTarjeta();
    if (v === 'cerca') {
      cambiarTab('cerca'); alternarHoja(true);
      // Con lugar o ubicación útil, la lista; si no, el panel para elegir un lugar (y «Ver tus favoritos», que no necesita ubicación)
      fuera.cargarCercanas(true);
    }   // abierta y con la lista, sin pulsar nada
    else if (v === 'mapa') { cambiarTab('buses'); alternarHoja(false); }
    else if (v === 'lineas') {
      alternarHoja(false);
      if (!vl.detalle) fuera.cargarLineas(); else fuera.refrescarCerca();      // #208: la ficha que dejaste, con lo que falta al día
    }
    else if (v === 'favoritos') { alternarHoja(false); fuera.alAbrirFavoritos(); }
  }
  document.querySelectorAll('.pestana-app').forEach((b) => b.addEventListener('click', () => abrirVista(b.dataset.vista)));
  return { alternarHoja, ponerPos, cambiarTab, abrirVista };
}
