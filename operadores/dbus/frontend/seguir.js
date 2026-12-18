/* «Seguir este bus» (#150): tocar una fila de salida (Cerca, Tus paradas) recoge la hoja y el mapa enseña solo ese viaje
   (lineasmapa.js lo dibuja con seguimiento.js); una píldora sobre la hoja recogida dice línea, destino, minutos y si es en
   directo o según horario, y la ✕ lo cierra. Se cierra también con Atrás, al subir la hoja, al tocar otra fila o al cambiar
   de pestaña, y todo vuelve como estaba. Sin posición en directo: recorrido discontinuo y «según horario», nunca un bus
   inventado. Desde Favoritos (que cubre el mapa) lleva al mapa y, al cerrar, vuelve a Favoritos con el foco en la fila. Lo de decidir (qué fila, si sigue o ya pasó, qué textos) son funciones puras. */
import { horaLocal } from './util.js';
import { textoMinutos, tintaSobre, fondoLegible } from './salidas.js';
import { vehiculoQueViene } from './seguimiento.js';
import { crearCapaAtras } from './capa.js';

export const PASADO_CIERRA_MS = 20000;     // «ya ha pasado» se cierra solo si nadie lo toca

// El seguimiento que sale de los `data-*` de una fila (cerca.js: htmlSalidasCerca); null si la fila no trae viaje que seguir
export function seguimientoDeFila(ds) {
  if (!ds || !ds.viaje || !ds.parada) return null;
  return { viaje: ds.viaje, parada: ds.parada, grupo: ds.grupo, linea: ds.linea, operador: ds.operador || '', destino: ds.destino, color: ds.color || '#555',
    hora: ds.hora || '', minutos: Number(ds.minutos) || 0, pasando: ds.pasando === '1', posicion: ds.posicion === '1', origen: ds.origen || '' };
}
// La vista a la que volver al cerrar (`origen`, p. ej. «favoritos»): Cerca ya vuelve con su hoja y sin origen no hay vuelta
export const vistaDeVuelta = (origen) => (typeof origen === 'string' && origen && origen !== 'cerca' ? origen : null);

// Con lo último que llegó de la parada: ¿sigue su viaje (con sus minutos y si da posición) o ya pasó (y cuál es el siguiente)?
// `parada`: la de la que se pidió `d` (cada línea trae el andén del que sale, si hay varios); null si `d` no es de la parada que sigues
export function reubicar(d, seg, parada = '') {
  const suya = (x) => (x.parada || parada) === seg.parada;
  if (!d?.lineas || (parada !== seg.parada && !d.lineas.some(suya))) return null;
  const l = d.lineas.find((x) => suya(x) && x.grupo === seg.grupo && x.linea === seg.linea && x.destino === seg.destino);
  const pasos = l?.pasos || [];
  const p = pasos.find((x) => x.viaje === seg.viaje);
  if (p) return { sigue: true, minutos: p.minutos, hora: p.hora, pasando: !!p.pasando, posicion: !!p.posicion };
  const s = pasos.find((x) => x.viaje);
  return { sigue: false, siguiente: s ? { viaje: s.viaje, minutos: s.minutos, hora: s.hora, pasando: !!s.pasando, posicion: !!s.posicion } : null };
}

// Lo que dice la píldora. `enVivo`: hay un vehículo dibujado en el mapa. `repeticion`: modo repetición, donde el reloj de
// los viajes no es el del servidor (se da la hora, no una cuenta atrás que no cuadraría con el mapa).
// En repetición, la hora es la del reloj simulado más los minutos de la fila (la hora del servidor no cuadraría con él)
export const horaSimulada = (relojMs, minutos) => horaLocal(new Date(relojMs + minutos * 60000).toISOString());
export function textosPildora(seg, { enVivo, repeticion = false, relojMs = null }, parada = '') {
  const hora = repeticion && relojMs != null ? horaSimulada(relojMs, seg.minutos) : seg.hora;
  const cuando = repeticion && hora ? hora : textoMinutos({ minutos: seg.minutos, hora: seg.hora, pasando: seg.pasando });
  const base = { linea: seg.linea, destino: seg.destino, cuando: seg.pasado ? '' : [cuando, parada].filter(Boolean).join(' · '),
    etiqueta: seg.pasado ? '' : enVivo ? 'en directo' : 'horario' };
  if (seg.pasado) {
    const s = seg.pasado.siguiente;
    return { ...base, aviso: s ? { clave: 'Ya ha pasado · seguir el siguiente ({n} min)', n: s.minutos, accion: true } : { clave: 'Ya ha pasado' } };
  }
  // En repetición la hora ya va en la primera línea: no se repite
  if (!enVivo) return { ...base, aviso: repeticion ? { clave: 'Sin posición en directo · según horario' } : { clave: 'Sin posición en directo · según horario {hora}', hora: seg.hora } };
  return { ...base, aviso: null };
}

export function crearSeguir({ estado, mapa, capas, fuera }) {
  const $ = (s) => document.querySelector(s);
  let antes = null, foco = null, avisoTimer = null;
  // Atrás cierra el seguimiento (capa.js, #366): una marca con id en el historial, nunca un back() desde el código
  const capaAtras = crearCapaAtras('seguir', () => cerrar());
  const modoRepeticion = () => estado.datos?.modo === 'simulacion';

  const enVivo = () => !!estado.seguido && estado.seguido.posicion !== false && !!vehiculoQueViene(estado.seguido.grupo, estado.seguido.viaje, estado.datos, estado.trenes);

  // La píldora va justo encima del borde real de la hoja recogida (su altura cambia con el contenido)
  function ubicar() {
    const pb = $('#pildora-bus'), hoja = $('#hoja-buses');
    if (!pb || pb.hidden) return;
    const zona = hoja.parentElement.getBoundingClientRect(), h = hoja.getBoundingClientRect();
    pb.style.bottom = window.innerWidth < 900 && h.height ? `${Math.round(zona.bottom - h.top + 10)}px` : '';
  }

  function ponerTexto(el, texto) { if (el.textContent !== texto) el.textContent = texto; }   // el lector de pantalla solo anuncia lo que cambia

  function pintar() {
    const sg = estado.seguido, pb = $('#pildora-bus');
    if (!sg || !pb) { if (pb) pb.hidden = true; return; }
    const vivo = enVivo();
    const par = estado.todas.find((p) => p.id === sg.parada);
    const x = textosPildora(sg, { enVivo: vivo, repeticion: modoRepeticion(), relojMs: fuera.reloj?.() ?? null }, par?.nombre || '');
    pb.hidden = false;
    pb.style.setProperty('--c', fondoLegible(sg.color));
    pb.style.setProperty('--tc', tintaSobre(fondoLegible(sg.color)));
    ponerTexto($('#pb-linea'), x.linea);
    ponerTexto($('#pb-destino'), `→ ${x.destino}`);
    ponerTexto($('#pb-cuando'), x.cuando);
    ponerTexto($('#pb-etiqueta'), x.etiqueta ? t(x.etiqueta) : '');
    pb.dataset.estado = sg.pasado ? 'pasado' : vivo ? 'directo' : 'horario';
    const texto = x.aviso ? t(x.aviso.clave, x.aviso) : '';
    const accion = !!x.aviso?.accion;
    $('#pb-aviso').hidden = !x.aviso || accion;           // una frase que se anuncia sola, o un botón si hay un siguiente que seguir
    $('#pb-siguiente').hidden = !accion;
    ponerTexto($(accion ? '#pb-siguiente' : '#pb-aviso'), texto);
    $('#pb-abrir').disabled = !sg.operador;      // sin operador_id no hay ficha que abrir: no parece pulsable
    ubicar();
  }

  function empezar(seg) {
    const nuevo = !estado.seguido;
    clearTimeout(avisoTimer);
    if (nuevo) {
      if (vistaDeVuelta(seg.origen)) fuera.abrirVista('mapa', { conservarSeguimiento: true });      // la vista que cubría el mapa, fuera, sin cerrar lo que empieza
      antes = { centro: mapa.getCenter(), zoom: mapa.getZoom(), pos: document.querySelector('#hoja-buses')?.dataset.pos };      // #349: la hoja vuelve a su altura
      foco = { parada: seg.parada, viaje: seg.viaje };       // la fila a la que volver (teclado y lectores de pantalla)
      capas.forEach((c) => mapa.removeLayer(c));
      capaAtras.abrir();
    }
    estado.seguido = { ...seg, tocado: false, encuadrado: false, encuadradoRuta: false, pasado: null };
    fuera.alternarHoja(false);
    fuera.repintar();                       // vehículos y recorrido: solo los de este viaje
    pintar();
    $('#pb-cerrar').focus?.();              // la hoja se recoge: el foco no se queda en una fila que ya no se ve
  }

  // Cerrar: todo vuelve como estaba (hoja abierta con su lista y su scroll, encuadre y capas), salvo lo que hizo la
  // persona: al subir la hoja ya está abierta; al cambiar de pestaña, la otra pestaña decide su vista
  function cerrar({ hoja = true, vista = true } = {}) {
    if (!estado.seguido) return;
    clearTimeout(avisoTimer);
    const vuelta = vistaDeVuelta(estado.seguido.origen);
    estado.seguido = null;
    capaAtras.cerrar();                     // sin Atrás: la entrada queda libre; con Atrás, capa.js ya la dio por cerrada
    capas.forEach((c) => c.addTo(mapa));
    fuera.repintar();
    $('#pildora-bus').hidden = true;
    if (vista && antes) mapa.setView(antes.centro, antes.zoom);
    if (hoja && document.body.dataset.vista === 'cerca') {
      if (['reposo', 'entera'].includes(antes?.pos) && globalThis.ponerHoja) globalThis.ponerHoja(antes.pos); else fuera.alternarHoja(true);
      const fila = [...($('#panel-cerca')?.querySelectorAll('li.salida') || [])].find((li) => li.dataset.parada === foco?.parada && li.dataset.viaje === foco?.viaje);      // solo en Cerca: Favoritos, oculta, repite filas
      // a la fila de la que venías (si ya no está, al asa de la hoja), sin que el foco mueva la lista: vuelve con su scroll (humo de #386)
      (fila?.querySelector('.salida-fila') || $('#hoja-asa'))?.focus?.({ preventScroll: true });
    }
    else if (hoja && vista && vuelta) {
      fuera.abrirVista(vuelta);                  // la vista desde la que seguías (Favoritos…), con el foco en la fila de la que venías
      // Solo se busca en esa vista; si la fila ya no está (la parada se quitó), al botón de la vista en la barra
      const fila = [...($(`#vista-${vuelta}`)?.querySelectorAll('[data-parada][data-viaje]') || [])].find((x) => x.dataset.parada === foco?.parada && x.dataset.viaje === foco?.viaje);
      (fila?.querySelector('.salida-fila') || $(`.pestana-app[data-vista="${vuelta}"]`))?.focus?.();
    }
    antes = null; foco = null;
  }

  // Lo último que llegó de la parada que sigues: minutos al día, o «ya ha pasado» con el siguiente a un toque
  function alSalidas(parada, d) {
    const sg = estado.seguido;
    if (!sg || modoRepeticion()) return;
    const r = reubicar(d, sg, parada);
    if (!r) return;
    if (r.sigue) {
      const cambia = sg.posicion !== r.posicion;
      Object.assign(sg, { minutos: r.minutos, hora: r.hora, pasando: r.pasando, posicion: r.posicion, pasado: null });
      clearTimeout(avisoTimer);
      if (cambia) fuera.repintar();
    } else if (!sg.pasado) {
      sg.pasado = { siguiente: r.siguiente };
      clearTimeout(avisoTimer);
      avisoTimer = setTimeout(() => cerrar(), PASADO_CIERRA_MS);
      fuera.repintar();                       // ya no hay vehículo ni recorrido que enseñar
    } else sg.pasado = { siguiente: r.siguiente };
    pintar();
  }

  function seguirSiguiente() {
    const sg = estado.seguido, s = sg?.pasado?.siguiente;
    if (!s) return;
    empezar({ ...sg, viaje: s.viaje, minutos: s.minutos, hora: s.hora, pasando: s.pasando, posicion: s.posicion });
  }

  function alTocarFila(li) {
    const seg = seguimientoDeFila(li.dataset);
    if (seg) { empezar(seg); return; }
    const p = estado.todas.find((x) => x.id === li.dataset.parada);       // sin viaje que seguir: al menos, su parada
    if (!p) return;
    if (vistaDeVuelta(li.dataset.origen)) fuera.abrirVista('mapa');       // desde Favoritos, el mapa está tapado
    fuera.abrirParadaDe(p);
  }

  function iniciar() {
    // Las filas de salida de Cerca y de Favoritos (con `data-origen="favoritos"`)
    const alTocar = (e) => { const li = e.target.closest('li.salida'); if (li && e.target.closest('.salida-fila')) alTocarFila(li); };
    $('#panel-cerca').addEventListener('click', alTocar);
    $('#vista-favoritos')?.addEventListener('click', alTocar);
    $('#pb-cerrar').addEventListener('click', () => cerrar());
    $('#pb-siguiente').addEventListener('click', seguirSiguiente);
    $('#pb-abrir').addEventListener('click', () => {            // la ficha de la línea: se abre ya y ella trata sus errores (404, 503…)
      const sg = estado.seguido;
      if (!sg?.operador) return;
      cerrar({ hoja: false, vista: false });
      fuera.abrirVista('lineas');
      fuera.abrirLinea(sg.operador, sg.linea);
    });
    window.addEventListener('resize', ubicar);
    if (window.ResizeObserver) new ResizeObserver(ubicar).observe($('#hoja-buses'));
  }

  return { iniciar, cerrar, alSalidas, pintar, empezar };
}
