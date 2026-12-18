/* «Seguir este bus» (#150): tocar una fila de salida (Cerca, Tus paradas) recoge la hoja y el mapa enseña solo ese viaje
   (lineasmapa.js lo dibuja con seguimiento.js); una píldora sobre la hoja recogida dice línea, destino, minutos y si es en
   directo o según horario, y la ✕ lo cierra. Se cierra también con Atrás, al subir la hoja, al tocar otra fila o al cambiar
   de pestaña, y todo vuelve como estaba. Sin posición en directo: recorrido discontinuo y «según horario», nunca un bus
   inventado. Desde Favoritos (que cubre el mapa) lleva al mapa y, al cerrar, vuelve a Favoritos con el foco en la fila. Lo de decidir (qué fila, si sigue o ya pasó, qué textos) son funciones puras. */
import { horaLocal } from './util.js';
import { textoMinutos, tintaSobre, fondoLegible } from './salidas.js';
import { vehiculoQueViene } from './seguimiento.js';
import { crearCapaAtras } from './capa.js';
import { dentroDeVisible, encuadrarEnVisible, rectVisible } from './centrar.js';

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

/* #391 (C2): la ficha de parada del mapa. Cada línea es una fila con «›», como en Cerca (`data-origen="parada"`). Al tocarla, la ficha
   sigue abierta, la fila queda pulsada y el mapa deja solo ese bus con su recorrido hasta la parada (el mismo `estado.seguido`, sin píldora);
   debajo de la lista, una línea de estado. Otra fila sustituye a la anterior; la misma, la suelta. Atrás: el primero suelta la fila, el
   segundo cierra la ficha y devuelve el mapa a como estaba. `f`: lo de la fila (en Dbus, `viaje` es el `viaje_id` de /api/parada) */
// La línea de estado de la fila elegida: {clave, …} para t(), o null mientras no se sabe. `info`: lo que guardó seguimiento.js del recorrido;
// `tipo`: el de la parada ('tren' en las estaciones: «tren» y «estación», nunca «bus» — probador, #398)
export function estadoFicha(sel, info, tipo = 'bus') {
  const ninguno = tipo === 'tren' ? { clave: 'Ahora no hay ningún tren de la {l} en camino hacia esta estación.', l: sel.linea }
    : { clave: 'Ahora no hay ningún bus de la {l} en camino hacia esta parada.', l: sel.linea };
  // Minutos en directo sin posición ni recorrido: algo viene (lo dice el operador), pero no sabemos dónde está. «Ninguno» lo contradiría
  if (sel.viaje && sel.sinPosicion && !sel.pasando && info?.estado === 'ninguno') return { clave: 'Sin posición en directo' };
  if (!sel.viaje || sel.pasado || info?.estado === 'ninguno') return ninguno;
  if (info?.estado !== 'ok') return null;
  if (!info.pos) return { clave: 'Sin posición en directo · según horario {hora}', hora: sel.hora };
  if (info.r.encadenado || info.desde) return { clave: 'Antes termina su viaje anterior' };
  const n = sel.pasando ? 0 : info.r.paradas;
  return n > 1 ? { clave: 'A {n} paradas · en directo', n } : n === 1 ? { clave: 'A 1 parada · en directo' } : { clave: 'Llegando' };
}

// #391 (C1): cuántas paradas le faltan al bus que sigues (el K del recorrido de /api/plan/tramo), o null si no se sabe de verdad:
// sin posición en directo, antes de su viaje anterior, pasando ya o sin recorrido
export function paradasQueFaltan(sg, info) {
  if (sg.pasado || sg.pasando || info?.estado !== 'ok' || !info.pos || info.r.encadenado || info.desde) return null;
  return info.r.paradas >= 1 ? info.r.paradas : null;
}
// «a 3 paradas» (o «a 1 parada»), para la píldora: «4 min · a 3 paradas»
export const textoFaltan = (k) => t('a {h}', { h: k === 1 ? t('1 parada') : t('{n} paradas', { n: k }) });

export function crearSeguir({ estado, mapa, capas, fuera }) {
  const $ = (s) => document.querySelector(s);
  let antes = null, foco = null, avisoTimer = null;
  // Atrás cierra el seguimiento (capa.js, #366): una marca con id en el historial, nunca un back() desde el código
  const capaAtras = crearCapaAtras('seguir', () => cerrar());
  // La ficha con una fila elegida: su propia capa con Atrás; `vistaFicha`, el mapa de antes; `fichaSin`, una fila elegida sin viaje
  const capaFicha = crearCapaAtras('ficha', () => atrasFicha());
  let vistaFicha = null, fichaSin = null;
  const enFicha = () => estado.seguido?.origen === 'parada';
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
    if (enFicha()) { pintarFicha(); return; }
    const sg = estado.seguido, pb = $('#pildora-bus');
    if (!sg || !pb) { if (pb) pb.hidden = true; return; }
    const vivo = enVivo();
    const par = estado.todas.find((p) => p.id === sg.parada), info = sg.tramoInfo, k = paradasQueFaltan(sg, info);
    const x = textosPildora(sg, { enVivo: vivo, repeticion: modoRepeticion(), relojMs: fuera.reloj?.() ?? null }, k ? textoFaltan(k) : par?.nombre || '');
    if (info?.estado === 'ninguno' && !sg.pasado) Object.assign(x, { etiqueta: 'horario', aviso: estadoFicha(sg, info, par?.tipo) });      // sin recorrido: lo mismo que en la ficha (tren en una estación)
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
    encuadrarSeguido(sg, info);              // después de ubicar: la píldora ya está en su sitio y cuenta como lo que tapa
  }

  /* #391: el bus (donde se dibuja), su recorrido y la parada, dentro de lo visible (rectVisible: bajo la cabecera, sobre la hoja, la
     píldora o la ficha). Al llegar el recorrido y, después, con cada dato nuevo, solo si el bus o la parada se salen y la persona no ha
     tocado el mapa. Desde Cerca, mientras llega el recorrido (o si no hay), una vez la parada, tu punto y el bus. Lo que se ve,
     nunca más: si ya pasó, no se mueve el mapa */
  function encuadrarSeguido(sg, info) {
    if (!info || sg.pasado) return;      // `info`: seguimiento.js ya ha dibujado (y sabe dónde está el bus)
    const libre = !sg.tocado;            // la persona no ha movido el mapa (en la ficha, el recorrido se encuadra al llegar igualmente)
    const par = estado.todas.find((p) => p.id === sg.parada), claves = [par && [par.lat, par.lon], info?.pos].filter(Boolean);
    if (info.estado === 'ok') {
      const v = enFicha() ? ventanaFicha() : null, lado = v && par ? ladoDeVentana(v, par, info.r.puntos) : null, extra = lado?.extra;
      // La ficha en el móvil (sin ventana), zoom 15 como poco: si no caben bus y parada, la parada y el final de su recorrido (probador, #398)
      const movil = enFicha() && !v && par ? { zoomMin: 15, ancla: [par.lat, par.lon], ruta: info.r.puntos } : {};
      const vigilar = sg.recortado ? claves.slice(0, 1) : claves;          // recortado, el bus queda fuera a propósito: solo la parada
      if ((!sg.enRuta && (libre || enFicha())) || (libre && vigilar.some((q) => !dentroDeVisible(mapa, q, { extra })))) {
        sg.enRuta = sg.enVista = true;
        sg.recortado = encuadrarEnVisible(mapa, [...info.r.puntos, ...claves], { extra, ...movil });
      }
      if (lado) apartarVentana(v, par, lado);
    } else if (libre && !sg.enVista && !enFicha()) {
      const pts = [...claves, estado.yo && [estado.yo.lat, estado.yo.lon]].filter(Boolean);
      if (!pts.length) return;
      sg.enVista = true;
      encuadrarEnVisible(mapa, pts, { maxZoom: 16 });
    }
  }

  function empezar(seg) {
    if (enFicha() && seg.origen !== 'parada') cerrar({ vista: false });
    const nuevo = !estado.seguido;
    clearTimeout(avisoTimer);
    if (seg.origen === 'parada') {           // la ficha sigue abierta, sin píldora; el encuadre lo hace pintarFicha (no lineasmapa)
      if (nuevo) capas.forEach((c) => mapa.removeLayer(c));
      estado.seguido = { ...seg, tocado: false, encuadrado: true, encuadradoRuta: true, enRuta: false, pasado: null };
      fuera.repintar();
      pintar();
      return;
    }
    if (nuevo) {
      if (vistaDeVuelta(seg.origen)) fuera.abrirVista('mapa', { conservarSeguimiento: true });      // la vista que cubría el mapa, fuera, sin cerrar lo que empieza
      antes = { centro: mapa.getCenter(), zoom: mapa.getZoom(), pos: document.querySelector('#hoja-buses')?.dataset.pos };      // #349: la hoja vuelve a su altura
      foco = { parada: seg.parada, viaje: seg.viaje };       // la fila a la que volver (teclado y lectores de pantalla)
      capas.forEach((c) => mapa.removeLayer(c));
      capaAtras.abrir();
    }
    // `encuadrado*` (los de lineasmapa, con márgenes fijos) a true: encuadra encuadrarSeguido (`enVista`, `enRuta`)
    estado.seguido = { ...seg, tocado: false, encuadrado: true, encuadradoRuta: true, enVista: false, enRuta: false, pasado: null };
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
    if (enFicha()) {                         // suelta la fila: vuelven las capas; el mapa y la ficha se quedan
      estado.seguido = null;
      devolverVentana();
      capas.forEach((c) => c.addTo(mapa));
      fuera.repintar();
      marcarFicha();
      return;
    }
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
      (fila?.querySelector('.salida-fila') || $('#hoja-asa'))?.focus?.();      // a la fila de la que venías; si ya no está, al asa de la hoja
    }
    else if (hoja && vista && vuelta) {
      fuera.abrirVista(vuelta);                  // la vista desde la que seguías (Favoritos…), con el foco en la fila de la que venías
      // Solo se busca en esa vista; si la fila ya no está (la parada se quitó), al botón de la vista en la barra
      const fila = [...($(`#vista-${vuelta}`)?.querySelectorAll('[data-parada][data-viaje]') || [])].find((x) => x.dataset.parada === foco?.parada && x.dataset.viaje === foco?.viaje);
      (fila?.querySelector('.salida-fila') || $(`.pestana-app[data-vista="${vuelta}"]`))?.focus?.();
    }
    antes = null; foco = null;
  }

  let colocada = null;       // { li, top }: la fila que se puso entera y el desplazamiento que dejó
  const filasFicha = () => [...document.querySelectorAll('#hoja-parada li.salida[data-ficha], .leaflet-popup li.salida[data-ficha]')];
  const esLaFila = (sel, d) => !!sel && d.parada === sel.parada && d.linea === sel.linea && d.destino === sel.destino;
  // La fila pulsada, la ficha con su tope de alto y la línea de estado (solo se escribe si cambia: el lector la anuncia)
  function marcarFicha() {
    const sel = enFicha() ? estado.seguido : fichaSin;
    filasFicha().forEach((li) => li.querySelector('.salida-fila')?.setAttribute('aria-pressed', esLaFila(sel, li.dataset) ? 'true' : 'false'));
    document.body.classList.toggle('ficha-con-bus', !!sel);
    const x = sel ? estadoFicha(sel, sel.tramoInfo, estado.todas.find((p) => p.id === sel.parada)?.tipo) : null, texto = x ? t(x.clave, x) : '';
    let cambia = false;
    document.querySelectorAll('.ficha-estado').forEach((p) => { cambia ||= p.textContent !== texto; ponerTexto(p, texto); });
    const v = cambia ? ventanaFicha() : null;
    if (v && !v.__antes) v.update();       // en su sitio, la ventana ha crecido con el texto: que su autoPan la vuelva a encajar
    if (!sel) colocada = null;
    filasFicha().forEach((li) => { if (esLaFila(sel, li.dataset)) colocar(li, cambia); });
  }
  // La fila elegida se pone entera al elegirla y, si la persona no ha movido la lista desde entonces, cuando cambia la línea de estado.
  // Nunca con cada dato nuevo: la lista se escapaba a la fila elegida mientras la persona bajaba por ella (revisor, #398)
  function colocar(li, cambia) {
    const caja = li.closest?.('#hoja-parada, .leaflet-popup-content');
    if (!caja) return;
    if (colocada?.li === li && (!cambia || Math.abs(caja.scrollTop - colocada.top) > 1)) return;
    filaEntera(li, caja);
    colocada = { li, top: caja.scrollTop };
  }
  // La fila elegida, entera entre el borde de arriba de la lista y la línea de estado fija del pie (probador, #398): se desplaza lo justo
  function filaEntera(li, caja) {
    const pie = caja.querySelector('.ficha-estado');
    if (!pie?.textContent) return;
    const f = li.getBoundingClientRect(), c = caja.getBoundingClientRect(), p = pie.getBoundingClientRect();
    if (f.bottom > p.top - 4) caja.scrollTop += Math.ceil(f.bottom - p.top + 4);
    else if (f.top < c.top) caja.scrollTop -= Math.ceil(c.top - f.top);
  }
  // Con el recorrido: el bus (donde se dibuja), su recorrido y la parada dentro de lo visible. Una vez al llegar el recorrido y, si el
  // bus o la parada se salen de lo visible y la persona no ha movido el mapa, otra vez con cada dato nuevo
  function pintarFicha() {
    const sg = estado.seguido, info = sg.tramoInfo;
    $('#pildora-bus').hidden = true;
    if (info?.estado === 'ninguno' && !sg.pasado) {      // sin bus en camino: nada dibujado (ni el vehículo)
      Object.assign(sg, { pasado: { siguiente: null }, posicion: false });
      fuera.repintar();
    }
    // Primero el texto de la línea de estado (y el tope del 45 %): hace crecer la ficha, y lo que se mide después ya es su altura final
    // (revisor, #398: medida antes, la hoja tapaba la parada y la ventana se metía bajo la cabecera)
    marcarFicha();
    encuadrarSeguido(sg, info);
    if (sg.pasado) devolverVentana();               // sin bus en camino no hay recorrido que despejar: la ventana, a su sitio
  }
  /* En el ordenador la ficha es una ventana de Leaflet encima de la parada: tapaba el bus que llega desde arriba y el final de su
     recorrido (revisor, #398). Con una fila elegida se aparta al lado de la parada contrario al recorrido, centrada en ella en vertical
     sin salirse de lo visible, y ese lado cuenta como tapado al encuadrar. Al soltar la fila vuelve encima de la parada */
  const HUECO_VENTANA = 64;            // px entre la parada y la ventana: deja leer el nombre de la parada
  function ventanaFicha() {
    let v = null;
    mapa.eachLayer?.((l) => { if (l.options?.className === 'popup-parada' && l.getElement?.()) v = l; });
    return v;
  }
  function ladoDeVentana(v, par, puntos) {
    const el = v.getElement();
    v.__antes ??= { offset: v.options.offset, autoPan: v.options.autoPan };
    v.options.autoPan = false;
    el.classList.add('al-lado');                     // sin el pico: ya no apunta a la parada desde arriba
    v.update();                                      // Leaflet rehace su ancho (y el texto se reparte en líneas): se mide lo definitivo
    const { width: w, height: h } = el.getBoundingClientRect();
    const mb = parseFloat(globalThis.getComputedStyle?.(el).marginBottom) || 0;     // leaflet.css: 20 px bajo la ventana (donde iba el pico)
    const este = puntos.filter((q) => q[1] > par.lon).length * 2 > puntos.length;
    return { dx: este ? -1 : 1, w, h, mb, extra: este ? { izq: w + HUECO_VENTANA } : { der: w + HUECO_VENTANA } };
  }
  // Leaflet pone el borde de abajo de la ventana en la parada + offset.y − su margen de abajo: centrada en la parada, sin pasar de lo visible
  function apartarVentana(v, par, { dx, w, h, mb }) {
    const { caja, m } = rectVisible(mapa), sy = mapa.latLngToContainerPoint([par.lat, par.lon]).y;
    const abajo = Math.min(Math.max(h / 2, m.arriba + 8 + h - sy), caja.height - m.abajo - 8 - sy) + mb;
    Object.assign(v.options, { offset: [dx * (w / 2 + HUECO_VENTANA), Math.round(abajo)], autoPan: false });
    v.update();
  }
  function devolverVentana() {
    const v = ventanaFicha();
    if (!v?.__antes) return;
    Object.assign(v.options, v.__antes);
    delete v.__antes;
    v.getElement().classList.remove('al-lado');
    v.update();
  }
  function soltarFicha() {
    fichaSin = null;
    if (enFicha()) cerrar({ vista: false }); else marcarFicha();
  }
  function alTocarFicha(li) {
    const d = li.dataset;
    if (esLaFila(enFicha() ? estado.seguido : fichaSin, d)) { soltarFicha(); return; }
    if (!capaFicha.abierta()) { vistaFicha = { centro: mapa.getCenter(), zoom: mapa.getZoom() }; capaFicha.abrir(); }
    const seg = seguimientoDeFila(d);
    if (seg) { fichaSin = null; empezar({ ...seg, sinPosicion: d.directo === '1' && !seg.posicion }); return; }      // minutos en directo, sin dónde
    if (enFicha()) cerrar({ vista: false });             // sin viaje: se dice en la línea de estado y no se dibuja nada
    fichaSin = { parada: d.parada, linea: d.linea, destino: d.destino, viaje: '' };
    marcarFicha();
  }
  // Atrás con la ficha: con una fila elegida, la suelta (la capa vuelve); sin ella, cierra la ficha y el mapa vuelve a donde estaba
  function atrasFicha() {
    if (enFicha() || fichaSin) { soltarFicha(); capaFicha.abrir(); return; }
    const v = vistaFicha;
    vistaFicha = null;
    if (!$('#hoja-parada').hidden) $('#hoja-parada-cerrar').click(); else mapa.closePopup?.();
    if (v) mapa.setView(v.centro, v.zoom, { animate: false });
  }
  // La ficha se cierra o cambia de parada (paradas.js avisa): la fila se suelta y su capa queda libre
  function alCambiarFicha(ids) {
    const sel = enFicha() ? estado.seguido : fichaSin;
    if (sel && ids.includes(sel.parada)) return;
    soltarFicha();
    capaFicha.cerrar();
    vistaFicha = null;
  }

  // Propuesta del probador (#399): la parada de la ficha abierta (tocada en el mapa o elegida desde Líneas) lleva un halo discreto, como
  // la parada seguida en Cerca, para distinguirla de las demás del recorrido. Debajo de las marcas (pane «tramos»): no tapa ni se toca
  let halo = null;
  function marcarElegida(ids) {
    halo?.remove();
    halo = null;
    const p = ids.length ? estado.todas.find((x) => ids.includes(x.id)) : null, L = globalThis.L;
    if (!p || !L) return;
    halo = L.marker([p.lat, p.lon], { pane: 'tramos', interactive: false, keyboard: false,
      icon: L.divIcon({ className: 'parada-elegida', iconSize: [52, 52], iconAnchor: [26, 26], html: '' }) }).addTo(mapa);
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
    // La ficha de parada (hoja en el móvil, ventana de Leaflet en el ordenador, que no deja subir los clics): en captura
    document.addEventListener?.('click', (e) => { const li = e.target.closest?.('li.salida[data-ficha]'); if (li && e.target.closest('.salida-fila')) alTocarFicha(li); }, true);
    document.addEventListener?.('garaiz:ficha', (e) => { marcarElegida(e.detail?.ids || []); alCambiarFicha(e.detail?.ids || []); });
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
