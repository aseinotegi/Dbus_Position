/* Hoja de abajo (lista de buses y Cerca, con «¿A dónde vas?») y pestañas de la app (Mapa · Líneas · Cerca · Favoritos · Información).
   Se enlaza con funciones porque necesita a Cerca, Líneas y las tarjetas, que se crean después. */
// Qué panel de la hoja se oculta según la pestaña elegida
export const panelesDe = (tab) => ({ cerca: tab !== 'cerca', lista: tab !== 'buses' });
// Arrastrar la cabecera: abre al subir y cierra al bajar, solo si se movió de verdad (más de 30 px); si no, null
export const gestoHoja = (dy, arrastrado) => (arrastrado && Math.abs(dy) > 30 ? dy < 0 : null);
// Un toque en el mapa recoge la hoja si está desplegada (también con un viaje abierto: así se ve su trazado). Leaflet no
// da «click» al arrastrar ni al hacer zoom, y las marcas no lo propagan: abren su parada sin recoger la hoja.
export const recogeAlTocarMapa = (abierta) => abierta === true;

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

export function crearHoja({ estado, mapa, vl, visible, pintarLista, cerrarTarjeta, fuera }) {
  const $ = (s) => document.querySelector(s);
  function alternarHoja(abrir) {
    const h = $('#hoja-buses');
    const nueva = abrir ?? h.dataset.abierta !== 'true';
    h.classList.remove('mitad', 'baja');   // la media altura de un viaje (planifica.js) se deja al mover la hoja a mano
    h.dataset.abierta = String(nueva);
    if (nueva) fuera.alSubirHoja?.();      // subir la hoja (asa, arrastre o «Ver lista») cierra el seguimiento de un bus
    $('#hoja-boton').textContent = t(nueva ? 'Ocultar lista ▾' : 'Ver lista ▴');
    ponerAsa();
  }
  // #139: en el móvil el nombre del asa es lo que se ve («Ver lista» / «Ocultar lista», WCAG 2.5.3) y dice si está abierta. En el
  // ordenador la lista no se oculta: la cabecera no anuncia estado ni otro nombre que su texto, y no está en el orden del tabulador
  const ancho = matchMedia('(min-width: 900px)');
  function ponerAsa() {
    const asa = $('#hoja-asa'), abierta = $('#hoja-buses').dataset.abierta === 'true';
    if (ancho.matches) {
      ['aria-label', 'aria-expanded', 'aria-controls'].forEach((a) => asa.removeAttribute(a));
      asa.tabIndex = -1;
      return;
    }
    asa.removeAttribute('tabindex');
    asa.setAttribute('aria-controls', 'hoja-cuerpo');
    asa.setAttribute('aria-expanded', String(abierta));
    asa.setAttribute('aria-label', t(abierta ? 'Ocultar lista' : 'Ver lista'));
  }
  ponerAsa();
  ancho.addEventListener('change', ponerAsa);
  // Tocar la cabecera abre o cierra; arrastrarla, también. El arrastre no llega al navegador (con «touch-action: none»),
  // que antes lo tomaba por «tirar para recargar» y recargaba la página.
  const asa = $('#hoja-asa');
  let y0 = null, arrastrado = false;
  asa.addEventListener('pointerdown', (e) => { y0 = e.clientY; arrastrado = false; });
  asa.addEventListener('pointermove', (e) => { if (y0 != null && Math.abs(e.clientY - y0) > 12) arrastrado = true; });
  asa.addEventListener('pointerup', (e) => {
    if (y0 == null) return;
    const abrir = gestoHoja(e.clientY - y0, arrastrado);
    y0 = null;
    if (abrir != null) alternarHoja(abrir);
  });
  asa.addEventListener('click', () => { if (!arrastrado) alternarHoja(); arrastrado = false; });

  const recoger = toqueSimple(() => { if (recogeAlTocarMapa($('#hoja-buses').dataset.abierta === 'true')) alternarHoja(false); });
  mapa.on('click', recoger.toque);
  mapa.on('dblclick zoomstart', recoger.doble);

  function cambiarTab(tab) {
    estado.tab = tab;
    const p = panelesDe(tab);
    document.querySelectorAll('.pestanas-hoja button').forEach((b) => b.setAttribute('aria-selected', String(b.dataset.tab === tab)));
    $('#panel-cerca').hidden = p.cerca;
    $('#lista').hidden = p.lista;
    window.limpiarPlan?.();      // cambiar de pestaña (o volver a tocar Cerca) cierra el viaje: Cerca vuelve con sus marcas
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
  return { alternarHoja, cambiarTab, abrirVista };
}
