/* El viaje en Cerca (#203, #387): destino, origen (origendestino.js), «Cuándo» y una fila por opción, que se despliega y se dibuja. Con un
   viaje, la lista y las marcas de Cerca se apartan. Usa lo que app.js publica en `window`; lo puro, en viaje.js y buscalugar.js. */
import { crearBuscaLugar } from './buscalugar.js';
import { nombreLugar } from './cerca.js';
import { crearOrigenDestino, recordarDestino, sitiosSinConexion, leerDestinos } from './origendestino.js';
import { paradasValidas, CLAVE_PARADAS } from './tusparadas.js';
import { leerLS, svgExtremo } from './util.js';
import { margenesTapados, TAPAN_MAPA } from './centrar.js';
import { textoDia } from './horarios.js';
import { ahoraEn, momentoPedido, diasElegibles, primeroDelDiaSiguiente, textoMomento, consultaPlan, esperaReintento, MAX_REINTENTOS,
  htmlFila, htmlDetalle, notaHonesta, colorTramo, ordenarOpciones,
  crearRevision, salidaPasada, hayQueRevisar, cuandoAlActualizar, trazoPie } from './viaje.js';
(function () {
  const $p = (s) => document.querySelector(s);
  mapa.createPane('plan').style.zIndex = 460;            // por encima de las líneas y las paradas
  mapa.createPane('planPuntos').style.zIndex = 640;      // salida, destino y dónde subes: por encima también de los vehículos
  const capaPlan = L.layerGroup().addTo(mapa);
  const contenedor = document.getElementById('mapa');
  const v = { hasta: null, cuando: 'ahora', eleccion: null, momento: null, datos: null, abierta: -1, pedida: 0, reintento: null, limites: null };

  // Un aviso largo va en su línea, bajo la hora y ↻, a todo lo ancho (#387). La nota se da como función: se reescribe al cambiar de idioma (#400)
  const nota = (decir) => { const n = $p('#adv-nota'), x = (v.nota = decir)(); n.textContent = x; n.closest?.('.adv-fila-viaje')?.classList.toggle('nota-larga', /\n/.test(x) || x.length > 22); };
  const enCerca = () => document.body.dataset.vista === 'cerca';
  // Coordenadas hacia el planificador: 5 decimales (~1 m) bastan para andar; no se manda más precisión de la necesaria
  const coordenadas = (lat, lon) => `${lat.toFixed(5)},${lon.toFixed(5)}`;
  // El origen de Cerca (#349) solo sale si Origen dice su nombre: la guarda de origendestino.js (#361, vuelta 5), antes de cada petición
  const origen = () => { const o = od.origenParaPedir(); return o ? { valor: coordenadas(o.lat, o.lon), lat: o.lat, lon: o.lon } : null; };

  const guardadas = () => paradasValidas(leerLS(CLAVE_PARADAS, [], localStorage));
  const hasta = crearBuscaLugar({ input: $p('#adv-hasta'), lista: $p('#adv-sug-hasta'), recuento: $p('#adv-n-hasta'), sinConexion: () => sitiosSinConexion(leerDestinos(), guardadas()),
    alElegir: (l) => { recordarDestino(l); v.hasta = l; entrar(); }, alEscribir: () => { if (v.hasta) salir({ conservarTexto: true }); } });
  const od = crearOrigenDestino({ estado, mapa, cerca: window.cerca, nombreLugar, ponerHoja: window.ponerHoja, hayViaje: () => !!v.hasta,
    irADestino: (d) => { recordarDestino(d); v.hasta = d; entrar(); }, replanificar: () => buscar(), cerrarViaje: () => salir(),
    paradasGuardadas: guardadas, cerrarSugDestino: () => hasta.cerrar() });
  $p('#adv').addEventListener('submit', (e) => e.preventDefault());

  // Con un viaje no hay título (#387): origen y destino los dice la caja en una línea, y cuándo, el desplegable de la hora
  function titulo() {
    estado.viaje = { titulo: { resumen: v.hasta.nombre, sub: '' } };
    $p('#resumen').textContent = v.hasta.nombre; $p('#subresumen').textContent = '';
    $p('#adv-hora-texto').textContent = v.cuando === 'elegir' && v.momento ? textoMomento(v.momento, ahoraEn().fecha)
      : { ahora: t('Salir ahora'), 30: '+30 min', 60: '+1 h' }[v.cuando];
  }
  function entrar() {
    v.vistaAntes ??= { centro: mapa.getCenter(), zoom: mapa.getZoom() };     // al cerrar el viaje, el mapa vuelve a donde estabas
    $p('#panel-cerca').classList.add('viajando');
    $p('#hoja-buses').classList.add('viajando');
    $p('#adv-viaje').hidden = false;
    $p('#adv-borrar').hidden = false;
    estado.capaCerca?.remove();                          // las marcas numeradas de Cerca no son de este viaje
    contenedor.classList.add('planificando');            // el resto de líneas se atenúa
    od.dejarDeEditar();                                  // la caja, en una línea; el foco, a la nota (se cierra el teclado)
    titulo();
    pintarCuando();
    $p('#adv-nota').focus({ preventScroll: true });
    buscar();                                            // sin origen que valga, buscar() lo dice y lleva el foco a Origen
  }
  function salir({ conservarTexto = false } = {}) {
    clearTimeout(v.reintento);
    pararRevision(); $p('#adv-actualizar').hidden = true;
    v.pedida++;
    Object.assign(v, { hasta: null, datos: null, abierta: -1, limites: null });
    if (!conservarTexto) { hasta.poner(''); Object.assign(v, { cuando: 'ahora', eleccion: null, momento: null }); }   // al borrar el destino, todo de cero
    estado.viaje = null;
    od.dejarDeEditar({ foco: false }); menu.open = false;
    $p('#panel-cerca').classList.remove('viajando');
    $p('#hoja-buses').classList.remove('viajando');
    $p('#adv-viaje').hidden = true;
    $p('#hoja-buses').classList.remove('mitad', 'baja');
    soltarMapa(v.vistaAntes);                            // la vista de antes (también al escribir otro destino)
    v.vistaAntes = null;
    // Cerca vuelve arriba (si se cierra al cambiar de pestaña, la hoja está oculta: al volver a Cerca)
    if (!conservarTexto) { $p('#hoja-cuerpo').scrollTop = 0; v.desplazar = false; v.arriba = !enCerca(); }
    $p('#adv-borrar').hidden = true;
    $p('#adv-lista').innerHTML = '';
    $p('#adv-honesta').textContent = '';
    $p('#adv-siguiente').hidden = true;
    nota(() => '');
    capaPlan.clearLayers();
    contenedor.classList.remove('planificando');
    if (enCerca()) estado.capaCerca?.addTo(mapa);
    $p('#resumen').textContent = estado.cercaTitulo?.resumen || t('Paradas cerca de ti');
    $p('#subresumen').textContent = estado.cercaTitulo?.sub || '';
  }
  $p('#adv-borrar').addEventListener('click', () => { salir(); $p('#adv-hasta').focus(); });
  // Fuera de Cerca el viaje se cierra (hoja.js llama a limpiarPlan al cambiar de pestaña; Líneas y Favoritos no la cambian)
  window.limpiarPlan = () => { if (estado.viaje) salir(); };
  new MutationObserver(() => {
    if (!enCerca() && estado.viaje) salir();
    if (enCerca() && v.arriba) { v.arriba = false; requestAnimationFrame(() => { $p('#hoja-cuerpo').scrollTop = 0; }); }
  }).observe(document.body, { attributes: true, attributeFilter: ['data-vista'] });

  function pintarCuando() {
    document.querySelectorAll('#adv [data-cuando]').forEach((b) => b.setAttribute('aria-pressed', String(b.dataset.cuando === v.cuando)));
    const elegir = v.cuando === 'elegir';
    $p('#adv-elegir').hidden = !elegir;
    $p('#adv [data-cuando="elegir"]').setAttribute('aria-expanded', String(elegir));
    if (!elegir) return;
    const hoy = ahoraEn().fecha;
    $p('#adv-dias').innerHTML = diasElegibles(hoy).map((f, i) =>
      `<button type="button" class="adv-dia-b" data-fecha="${f}" aria-pressed="${f === (v.momento?.fecha ?? v.eleccion.fecha)}">${textoDia(f, i)}</button>`).join('');
    $p('#adv-dias').querySelectorAll('button').forEach((b) => b.addEventListener('click', () => { v.eleccion.fecha = b.dataset.fecha; pintarCuando(); buscar(); }));
    // El día elegido, a la vista moviendo la fila lo justo; si hay que moverla, asoma el siguiente (se puede deslizar)
    const dia = $p('#adv-dias [aria-pressed="true"]');
    if (dia) {
      const fila = dia.parentElement, f = fila.getBoundingClientRect(), d = dia.getBoundingClientRect();
      if (d.right > f.right) fila.scrollLeft += d.right - f.right + 48;
      else if (d.left < f.left) fila.scrollLeft -= f.left - d.left + 48;
    }
    if ($p('#adv-hora').value !== v.eleccion.hora) $p('#adv-hora').value = v.eleccion.hora;
  }
  // El desplegable (un <details>: teclado y lector sin menú a mano) se cierra al elegir, con «Listo», con Escape o tocando fuera
  const menu = $p('#adv-hora-menu');
  const cerrarMenu = (foco = true) => {                    // al cerrar, vuelve arriba: la hora, la nota y las opciones desde la primera
    if (!menu.open) return;
    menu.open = false; $p('#hoja-cuerpo').scrollTop = 0;
    if (foco) menu.querySelector('summary').focus({ preventScroll: true });
  };
  document.querySelectorAll('#adv [data-cuando]').forEach((b) => b.addEventListener('click', () => {
    v.cuando = b.dataset.cuando;
    if (v.cuando === 'elegir' && !v.eleccion) v.eleccion = ahoraEn();
    pintarCuando();
    if (v.cuando !== 'elegir') cerrarMenu();
    buscar();
  }));
  $p('#adv-hora-listo').addEventListener('click', () => cerrarMenu());
  menu.addEventListener('keydown', (e) => { if (e.key === 'Escape' && menu.open) { e.stopPropagation(); e.preventDefault(); cerrarMenu(); } });
  document.addEventListener('pointerdown', (e) => { if (menu.open && !menu.contains(e.target)) cerrarMenu(false); });
  let tempHora = null;
  const cambiarHora = (inmediato) => {
    const h = $p('#adv-hora').value;
    if (!/^\d\d:\d\d/.test(h) || !v.eleccion) return;
    v.eleccion.hora = h.slice(0, 5);
    clearTimeout(tempHora);
    tempHora = setTimeout(() => buscar(), inmediato ? 0 : 600);    // al teclear la hora, una sola petición
  };
  $p('#adv-hora').addEventListener('input', () => cambiarHora(false));
  $p('#adv-hora').addEventListener('change', () => cambiarHora(true));
  $p('#adv-siguiente').addEventListener('click', () => {
    const sig = v.momento && primeroDelDiaSiguiente(v.momento, ahoraEn().fecha);
    if (!sig) return;
    Object.assign(v, { cuando: 'elegir', eleccion: sig });
    pintarCuando();
    buscar();
    $p('#adv-nota').focus?.();
  });

  // `coords`: con un 404 o una respuesta a más de 1 km de lo pedido (el id puede ser otro en la red de otro día, #210), una vez con coordenadas
  const lejos = (a, b) => [a?.lat, a?.lon, b?.lat, b?.lon].every(Number.isFinite)
    && Math.hypot(a.lat - b.lat, (a.lon - b.lon) * Math.cos(b.lat * Math.PI / 180)) * 111_320 > 1000;
  const valor = (l, coords) => (coords && Number.isFinite(l.lat) && Number.isFinite(l.lon) ? coordenadas(l.lat, l.lon) : l.valor);
  // `refresco` («Actualizar»): la lista de antes sigue a la vista hasta que llega la nueva; si falla, se queda y la nota lo dice
  async function buscar({ intento = 0, coords = false, refresco = false } = {}) {
    clearTimeout(v.reintento);
    if (!v.hasta) return;
    const o = origen(), n = ++v.pedida;
    const m = momentoPedido(v.cuando, ahoraEn(), v.eleccion);
    v.momento = m;                                        // lo elegido no cambia: si la hora ya pasó hoy, se marca Mañana mientras siga pasada
    if (v.cuando === 'elegir') pintarCuando();
    titulo();
    if (!refresco) limpiarResultados();
    if (!o) { nota(() => t('Elige desde dónde sales.')); od.abrir({ motivo: 'origen' }); return; }
    const aviso = () => (m.salto ? `${t('Esa hora ya ha pasado hoy: te enseñamos mañana.')} ` : '');     // seguido del recuento: una línea menos (#387)
    const otra = (cambio) => buscar({ intento, coords, refresco, ...cambio });      // la misma búsqueda, otra vez
    if (!refresco) nota(() => aviso() + (intento ? t('Preparando ese día…') : t('Buscando…')));
    let d;
    try {                                                 // solo la petición: un fallo al pintar no es que el planificador no responda
      const r = await fetch(`/api/plan/planificar?${consultaPlan(valor(o, coords), valor(v.hasta, coords), m)}`);
      if (n !== v.pedida) return;
      if (r.status === 404 && !coords) { otra({ coords: true }); return; }
      if (!r.ok) {
        const d = r.status === 503 ? await r.json().catch(() => ({})) : {};
        if (n !== v.pedida) return;
        // 503 «preparando ese día»: se dice y se vuelve a pedir; otro 503 es que el planificador no responde
        if (r.status === 503 && (r.headers.get('Retry-After') || /prepar/i.test(d.detail || '')) && intento < MAX_REINTENTOS) {
          nota(() => aviso() + t('Preparando ese día…'));
          v.reintento = setTimeout(() => otra({ intento: intento + 1 }), esperaReintento(r.headers.get('Retry-After')) * 1000);
          return;
        }
        nota(() => (r.status === 503 ? t('El planificador no responde. Inténtalo de nuevo en unos segundos.') : t('No se pudo calcular el viaje.')));
        return;
      }
      d = await r.json();
    } catch { if (n === v.pedida) nota(() => t('El planificador no responde. Inténtalo de nuevo en unos segundos.')); return; }
    if (n !== v.pedida) return;
    // Un viaje a otro sitio con el nombre bueno sería falso: se repite una vez con las coordenadas de lo elegido
    if (!coords && (lejos(d.hasta, v.hasta) || lejos(d.desde, o))) { otra({ coords: true }); return; }
    pintar(d, aviso);
    if (refresco) $p('#adv-nota').focus({ preventScroll: true });
  }
  // Con un viaje, la hoja enseña desde arriba la caja, la fila de la hora y las opciones (#387); si la desplazas tú, ya no se mueve sola
  const aLaPrimera = () => { $p('#hoja-cuerpo').scrollTop = 0; };
  ['touchstart', 'wheel'].forEach((e) => $p('#hoja-cuerpo').addEventListener(e, () => { v.desplazar = false; }, { passive: true }));
  function limpiarResultados() {
    pararRevision();
    v.datos = null; v.abierta = -1; v.limites = null;
    $p('#adv-lista').innerHTML = '';
    $p('#adv-honesta').textContent = '';
    $p('#adv-siguiente').hidden = true;
    capaPlan.clearLayers();
  }
  // Las filas de las opciones y la nota honesta (al llegar el plan y al cambiar de idioma)
  function pintarFilas() {
    const its = v.datos.itinerarios;
    $p('#adv-lista').innerHTML = its.map((it, i) => `<li>${htmlFila(it, i, its)}</li>`).join('');
    $p('#adv-lista').querySelectorAll('.adv-fila').forEach((b) => b.addEventListener('click', () => alternar(Number(b.dataset.i))));
    $p('#adv-honesta').textContent = notaHonesta(its);
  }
  function pintar(d, aviso) {
    const its = ordenarOpciones(d.itinerarios);          // por llegada; la fila, el detalle y el mapa usan los mismos índices
    pararRevision(); actualizar.hidden = false;
    v.datos = { ...d, itinerarios: its }; v.abierta = -1;
    pintarFilas();
    $p('#adv-siguiente').hidden = its.length > 0 || !primeroDelDiaSiguiente(v.momento, ahoraEn().fecha);
    nota(() => (its.length ? `${aviso()}${its.length === 1 ? t('1 opción') : t('{n} opciones', { n: its.length })}`
      : `${aviso()}${t('No hay viajes ese día a partir de esa hora.')}`));
    mediaAltura();                                        // también sin viajes: la salida y el destino se ven igual
    v.desplazar = true;                                   // arriba, también cuando la hoja baja a media altura
    aLaPrimera();
    extremos();
    marcarPasadas();
    arrancarRevision();
  }

  // La lista envejece (#236): cada 30 s se marcan las que ya no dan tiempo sin cambiar el alto de ninguna fila (la L3 se oculta); ↻ cambia de color
  const actualizar = $p('#adv-actualizar'), revision = crearRevision(() => marcarPasadas());
  actualizar.addEventListener('click', async () => {
    if (actualizar.ariaBusy) return;
    v.cuando = cuandoAlActualizar(v.cuando, ahoraEn(), v.eleccion); pintarCuando(); actualizar.ariaBusy = 'true';
    try { await buscar({ refresco: true }); } finally { actualizar.ariaBusy = null; }
  });
  const caducada = (si) => { actualizar.classList.toggle('caducada', si); actualizar.title = actualizar.ariaLabel = t(si ? 'Actualizar: hay opciones con la hora de salir pasada' : 'Actualizar'); };
  function pararRevision() { revision.parar(); caducada(false); $p('#adv-caduca').textContent = ''; }
  const arrancarRevision = () => revision.arrancar(v.datos?.itinerarios.length && !document.hidden && hayQueRevisar(v.momento, ahoraEn()));
  const pieza = (sr) => Object.assign(document.createElement('span'), { className: `adv-caducada${sr ? ' sr' : ''}`, ariaHidden: sr ? null : 'true',
    textContent: t(sr ? 'Hora de salir pasada.' : 'Hora de salir pasada') });
  function marcarPasadas() {
    if (!v.datos) return;
    const ahora = ahoraEn(), antes = actualizar.classList.contains('caducada');
    let alguna = false;
    document.querySelectorAll('#adv-lista .adv-fila').forEach((b) => {
      const pasada = salidaPasada(v.datos.itinerarios[Number(b.dataset.i)], v.momento, ahora);
      alguna ||= pasada;
      if (b.classList.contains('adv-pasada') === pasada) return;
      b.classList.toggle('adv-pasada', pasada);
      b.querySelectorAll('.adv-caducada').forEach((x) => x.remove());
      if (pasada) { b.querySelector('.adv-hora')?.prepend(pieza(true)); b.querySelector('.adv-llega')?.append(pieza(false)); }
    });
    caducada(alguna);
    if (alguna && !antes) $p('#adv-caduca').textContent = t('Algunas opciones ya no dan tiempo.');
  }
  document.addEventListener('visibilitychange', () => { if (document.hidden) revision.parar(); else if (v.datos) { marcarPasadas(); arrancarRevision(); } });

  // ---------------------------------------------------------------- una opción: su itinerario y el mapa. Solo la abierta lleva su detalle
  function pintarDetalle(i) {
    document.querySelectorAll('#adv-lista .adv-fila').forEach((b) => {
      const esta = Number(b.dataset.i) === i, det = $p(`#adv-det-${b.dataset.i}`);
      b.setAttribute('aria-expanded', String(esta));
      det.hidden = !esta;
      det.innerHTML = esta ? htmlDetalle(v.datos.itinerarios[i], v.hasta.nombre) : '';
    });
    v.abierta = i;
    if (i >= 0) $p(`#adv-det-${i} .adv-ver`).addEventListener('click', () => { alternarHoja(false); encuadrarTrasHoja(); });
  }
  function alternar(i) {
    const abrir = v.abierta !== i;
    pintarDetalle(abrir ? i : -1);
    if (!abrir) { extremos(); return; }
    mediaAltura({ conservarBaja: true });                // si el viaje ya necesitaba la hoja más baja, sigue así
    dibujar(v.datos.itinerarios[i]);
  }
  const punto = (ll, para) => L.marker(ll, { pane: 'planPuntos', interactive: false, keyboard: false,      // ● salida, ■ destino (#410)
    icon: L.divIcon({ className: `plan-extremo plan-${para}`, html: svgExtremo(para), iconSize: [22, 22], iconAnchor: [11, 11] }) }).addTo(capaPlan);
  function extremos() {                                  // sin opción abierta, el mapa enseña de dónde sales y a dónde vas
    capaPlan.clearLayers();
    const o = v.datos?.desde, h = v.datos?.hasta;
    if (!o || !h) { v.limites = null; return; }
    punto([o.lat, o.lon], 'origen');
    punto([h.lat, h.lon], 'destino');
    v.limites = L.latLngBounds([[o.lat, o.lon], [h.lat, h.lon]]);
    encuadrarTrasHoja();
  }
  function dibujar(it) {
    capaPlan.clearLayers();
    const puntos = [];
    for (const [x, trazo] of it.tramos.map((x) => [x, x.tipo === 'pie' ? trazoPie(x) : x.trazo])) {   // a pie, por la calle si hay trazado (#255)
      if (!trazo?.length) continue;
      puntos.push(...trazo);
      if (x.tipo === 'pie') {
        L.polyline(trazo, { pane: 'plan', color: '#5f656b', weight: 4, dashArray: '2 8', lineCap: 'round', interactive: false }).addTo(capaPlan);
      } else {
        const c = colorTramo(x);
        L.polyline(x.trazo, { pane: 'plan', color: '#ffffff', weight: 9, opacity: 0.9, interactive: false }).addTo(capaPlan);
        L.polyline(x.trazo, { pane: 'plan', color: c, weight: 6, interactive: false }).addTo(capaPlan);
        L.circleMarker(x.trazo[0], { pane: 'planPuntos', radius: 6, color: c, weight: 3, fillColor: '#fff', fillOpacity: 1, interactive: false }).addTo(capaPlan);
      }
    }
    if (!puntos.length) { extremos(); return; }
    punto(puntos[0], 'origen');
    punto(puntos[puntos.length - 1], 'destino');
    v.limites = L.latLngBounds(puntos);
    encuadrarTrasHoja();
  }
  // En el móvil, con opciones a la vista, la hoja baja a media altura para que se vea el viaje (hoja.js la quita al mover la hoja)
  const mediaAltura = ({ conservarBaja = false } = {}) => {
    if (innerWidth >= 900) return;
    if (!conservarBaja) $p('#hoja-buses').classList.remove('baja');      // otro viaje: se vuelve a ver si hace falta
    $p('#hoja-buses').classList.add('mitad');
  };
  document.querySelectorAll('#adv-hasta, #adv-desde').forEach((c) => c.addEventListener('focus', () => $p('#hoja-buses').classList.remove('mitad', 'baja')));
  // Lo que el viaje cambia del mapa (más alejamiento y margen fuera de Gipuzkoa) se deshace al cerrarlo
  let limitesFondo = null;
  // En este orden: el zoom mínimo de siempre (rejillas de markercluster rehechas), la vista de antes y los límites (antes, se cruzarían)
  function soltarMapa(vista) {
    estado.viajeEnMapa = false;
    if (estado.minZoomViaje != null) {
      estado.minZoomViaje = null;
      // Por debajo del mínimo de siempre, setMinZoom acercaría con animación y, al acabar, desharía la vista que se ponga después
      if (estado.minZoomFondo != null && mapa.getZoom() < estado.minZoomFondo) mapa.setZoom(estado.minZoomFondo, { animate: false });
      window.limitarAlFondo?.();
    }
    if (vista) mapa.setView(vista.centro, vista.zoom, { animate: false });
    if (limitesFondo) { mapa.setMaxBounds(limitesFondo); limitesFondo = null; }
  }
  // El viaje se encuadra en la parte del mapa que se ve: sin la cabecera, la barra ni la hoja (lo mismo que ⌖, centrar.js)
  // El zoom con el que `limites` cabe en el mapa menos `margen` (getBoundsZoom de Leaflet no baja del zoom mínimo, que es justo lo que se quiere saber)
  const BOTONES_SOBRE_MAPA = '.controles .control, .leaflet-control-attribution';
  function zoomQueCabe(limites, margen) {
    const z = mapa.getZoom(), a = mapa.project(limites.getNorthWest(), z), b = mapa.project(limites.getSouthEast(), z);
    const libre = mapa.getSize().subtract(margen);
    const escala = Math.min(libre.x / Math.max(1, b.x - a.x), libre.y / Math.max(1, b.y - a.y));
    return escala > 0 ? Math.min(17, Math.floor(mapa.getScaleZoom(escala, z))) : 8;
  }
  // Lo que mueve `encuadrar` no cuenta como gesto (abajo: cualquier otro movimiento del mapa cancela los reencuadres pendientes)
  let encuadrando = false;
  function encuadrar() {
    encuadrando = true;
    try { encuadrarYa(); } finally { encuadrando = false; }
  }
  function encuadrarYa() {
    if (!v.limites) return;
    estado.viajeEnMapa = true;                     // desde aquí, limitarAlFondo (app.js) nunca anima el zoom
    mapa.invalidateSize({ pan: false });
    const caja = contenedor.getBoundingClientRect();
    const m = margenesTapados(caja, TAPAN_MAPA.map((s) => $p(s)?.getBoundingClientRect()).filter(Boolean),
      { top: 0, left: 0, right: innerWidth, bottom: innerHeight });
    const arriba = m.arriba + 30;
    let abajo = m.abajo + 30;
    if (caja.height - arriba - abajo < 160) abajo = Math.min(caja.height * 0.3, 160);
    // Los botones que flotan sobre el mapa (⌖, la «i» de los créditos, + y −) también tapan: la salida no puede quedar debajo
    let izq = m.izq + 30, der = m.der + 30;
    for (const b of document.querySelectorAll(BOTONES_SOBRE_MAPA)) {
      const r = b.getBoundingClientRect();
      if (!r.width || r.bottom < caja.top + arriba || r.top > caja.bottom - abajo) continue;    // oculto, o fuera de la franja del viaje
      if (r.left > caja.left + caja.width / 2) der = Math.max(der, caja.right - r.left + 12);
      else izq = Math.max(izq, r.right - caja.left + 12);
    }
    // La salida y el destino, siempre a la vista: si no caben, un zoom menos; si tampoco, en el móvil la hoja baja más; si no, hasta 8
    const necesita = zoomQueCabe(v.limites, L.point(izq + der, arriba + abajo));
    const fondo = estado.minZoomFondo ?? mapa.getMinZoom(), hoja = $p('#hoja-buses');
    if (necesita < fondo - 1 && innerWidth < 900 && hoja.classList.contains('mitad') && !hoja.classList.contains('baja')) {
      hoja.classList.add('baja');
      reencuadrarHasta = performance.now() + 2000;
    }
    estado.minZoomViaje = necesita < fondo ? (hoja.classList.contains('baja') || innerWidth >= 900 ? necesita : Math.max(necesita, fondo - 1)) : null;
    window.limitarAlFondo?.();
    // Gipuzkoa limita el mapa: con la hoja encima, un viaje junto al borde no se vería. Mientras dure el viaje no hay límite (soltarMapa)
    if (!limitesFondo && mapa.options.maxBounds) { limitesFondo = mapa.options.maxBounds; mapa.setMaxBounds(null); }
    mapa.fitBounds(v.limites, { paddingTopLeft: [izq, arriba], paddingBottomRight: [der, abajo], maxZoom: 17, animate: false });
  }
  // La transición de la hoja (0,2 s) puede empezar tarde: se encuadra ya y cada vez que cambia de tamaño (ResizeObserver, por fotograma)
  // durante 2 s. Pasado ese plazo no se toca el mapa: si mueves la hoja o el mapa a mano, se respeta lo que estás mirando.
  let reencuadrarHasta = 0, fotograma = 0;
  new ResizeObserver(() => {
    if (performance.now() > reencuadrarHasta || fotograma) return;
    fotograma = requestAnimationFrame(() => { fotograma = 0; encuadrar(); if (v.desplazar) aLaPrimera(); });
  }).observe($p('#hoja-buses'));
  // Y otra al terminar la transición (con el móvil cargado, pasado el plazo); ninguno si antes mueves el mapa o tocas la hoja
  let alAcabarHoja = 0;
  $p('#hoja-buses').addEventListener('transitionend', (e) => {
    if (e.target !== e.currentTarget || e.propertyName !== 'max-height' || performance.now() > alAcabarHoja) return;
    alAcabarHoja = 0;
    encuadrar(); if (v.desplazar) aLaPrimera();
  });
  const soltarHoja = () => { alAcabarHoja = 0; reencuadrarHasta = 0; };
  mapa.on('movestart zoomstart', () => { if (!encuadrando) soltarHoja(); });
  $p('#hoja-buses').addEventListener('pointerdown', soltarHoja);
  function encuadrarTrasHoja() { encuadrar(); reencuadrarHasta = performance.now() + 2000; alAcabarHoja = performance.now() + 10000; }
  window.vistaPlan = () => { if (v.limites && capaPlan.getLayers().length) { encuadrar(); return true; } return false; };

  // #400: otro idioma sin recargar: hora, días, nota, filas y la opción abierta, con lo que ya se tenía (sin pedir el plan ni mover nada)
  globalThis.addEventListener?.('garaiz:idioma', () => {
    if (!v.hasta) return;
    titulo(); pintarCuando(); if (v.nota) nota(v.nota); caducada(actualizar.classList.contains('caducada'));
    if (!v.datos) return;
    pintarFilas(); pintarDetalle(v.abierta);
    marcarPasadas();
    if ($p('#adv-caduca').textContent) $p('#adv-caduca').textContent = t('Algunas opciones ya no dan tiempo.');
  });
})();
