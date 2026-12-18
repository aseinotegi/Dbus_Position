/* «Tus líneas» en el mapa: las favoritas y la que abres desde Líneas. Cada una, en modo «cerca» (por defecto): tu parada
   más cercana en los dos sentidos, el vehículo que llega a cada una y su recorrido hasta ella; nada más de esa línea.
   En modo «completo» (⤢): todo su recorrido en los dos sentidos, todos sus vehículos y todas sus paradas. Aquí vive qué
   líneas se ven (lineaFoco, lineasMostradas, vehiculoEnMapa) y se dibujan tus paradas, los tramos y los recorridos. */
import { esc, leerLS } from './util.js';
import { claveFav, colorLinea, textoMinutos, conUbicacion, paradaDe, tonoSentido, destinoCorto, placaTono, anteriorDelCoche, apodoLinea, destinoDelSentido } from './salidas.js';
import { crearSeguimiento } from './seguimiento.js';
import { centrarEnVisible, ZOOM_UBICACION } from './centrar.js';

const TRAMO_MAX_MIN = 20;          // más lejos, basta con el tiempo: el recorrido cruzaría media ciudad
// F5 (#180): el mapa lo enseña todo salvo lo que elijas. Lo elegido se recuerda 3 h desde el último cambio (`plataforma.enMapa`: { t, claves })
export const EN_MAPA_CLAVE = 'plataforma.enMapa';
export const EN_MAPA_CADUCA_MS = 3 * 3600 * 1000;
const enMapaVigente = (crudo, ahora) => !!crudo && typeof crudo === 'object' && typeof crudo.t === 'number' && Number.isFinite(crudo.t)
  && ahora - crudo.t >= 0 && ahora - crudo.t < EN_MAPA_CADUCA_MS && Array.isArray(crudo.claves) && crudo.claves.every((c) => typeof c === 'string');
// Lo guardado puede estar roto o caducado: entonces, nada elegido (el mapa lo enseña todo)
export const enMapaValido = (crudo, ahora) => (enMapaVigente(crudo, ahora) ? [...crudo.claves] : []);
const DETALLE_VIGENCIA_MS = 3600 * 1000;
const JUNTAS_M = 80;                // tus dos paradas a menos de esto: una sola marca con las dos filas

export { destinoDelSentido };                // vive en salidas.js: también lo usan Favoritos y Líneas
// #199 (decisión 1): con una parada o estación abierta, la hoja es la única que da minutos. De cada línea en modo «cerca»
// solo quedan los sentidos cuya parada es la abierta (su halo, su recorrido y su vehículo); sin parada abierta, todos.
// Cada uno con su índice `k` en `f.sentidos` (el tono del sentido depende de él)
export function sentidosEnMapa(f, paradaAbierta) {
  const todos = (f?.sentidos || []).map((s, k) => ({ s, k }));
  if (!paradaAbierta) return todos;
  const ids = paradaAbierta.ids || [];
  return todos.filter(({ s }) => ids.includes(s.parada?.id));
}

// Tus líneas: favoritas y la abierta desde Líneas, sin repetir. Sin tope al leer: con más de 12 guardadas se ven todas
export function unirLineas(favoritas, vistas) {
  const m = new Map();
  [...favoritas, ...vistas].forEach((l) => { if (!m.has(claveFav(l))) m.set(claveFav(l), l); });
  return [...m.values()];
}

// `fuera`: lo que esta pieza pide a las demás (se enlaza con funciones porque ellas también la usan a ella)
export function crearLineasMapa({ estado, L, mapa, vl, zoomDetalleParadas, fuera }) {
  const conUb = (f) => conUbicacion(f, estado.yo);
  const esFavorita = (l) => vl.favoritas.some((f) => f.clave === claveFav(l));
  const { actualizarParadasPorZoom, pintarBici, pintar, pintarTrenes, cargarFavoritas, abrirParadaDe, abrirVista } = fuera;
  estado.seguido = null;               // el viaje que sigues desde una fila de salida (seguir.js): solo él se ve en el mapa
  estado.fav = [];
  estado.vistas = leerLS('plataforma.vistas', [], localStorage).slice(-1);       // la línea abierta desde Líneas: una sola (se recuerda)
  estado.modos = leerLS('plataforma.modos', {}, localStorage);                    // clave -> 'completo'
  // Lo elegido para el mapa: favoritas desde Favoritos (`enMapa`, varias) o una línea abierta desde Líneas (`vistas`); nunca las dos a la vez.
  // Falta o caducó: nada elegido, y la línea de Líneas tampoco (solo en memoria: no se escribe nada hasta el próximo cambio)
  const crudoEnMapa = leerLS(EN_MAPA_CLAVE, null, localStorage);
  estado.enMapa = new Set(enMapaValido(crudoEnMapa, Date.now()));
  if (!enMapaVigente(crudoEnMapa, Date.now())) estado.vistas = [];
  estado.viajesCerca = new Set();
  estado.paradaAbierta ??= null;                                    // { ids }: la parada o estación cuya ficha está abierta (paradas.js)
  estado.misAbierto = localStorage.getItem('plataforma.misAbierto') === 'si';
  estado.tramos = {};                                               // viaje|parada -> {r, lat, lon, t, pidiendo}
  estado.detallesFav = {};                                          // clave -> {d, cargado}
  navigator.storage?.persist?.().catch(() => {});                   // que el navegador no borre tus preferencias

  const capaMias = L.layerGroup().addTo(mapa);
  const capaTramos = L.layerGroup().addTo(mapa);
  const capaCompletas = L.layerGroup().addTo(mapa);

  // Si el móvil no deja escribir, vale lo que hay en memoria hasta cerrar la app (sin avisar)
  function guardarLineasMapa() {
    try {
      localStorage.setItem('plataforma.vistas', JSON.stringify(estado.vistas));
      localStorage.setItem('plataforma.modos', JSON.stringify(estado.modos));
      localStorage.setItem(EN_MAPA_CLAVE, JSON.stringify({ t: Date.now(), claves: [...estado.enMapa] }));
      localStorage.setItem('plataforma.misAbierto', estado.misAbierto ? 'si' : 'no');
    } catch { /* ver arriba */ }
  }

  function lineasEnMapa() {                       // las tuyas (favoritas y abiertas desde Líneas), también las ocultas
    return unirLineas(vl.favoritas, estado.vistas);
  }
  // Las que filtran el mapa. Sin ninguna a la vista, el mapa lo enseña todo: paradas de todos los operadores y todos los vehículos.
  // Una línea elegida con «Ver en el mapa» manda: solo ella (sin paradas, estaciones, bici ni otros vehículos) hasta
  // quitarla con ✕. Sin línea elegida, solo las favoritas que elegiste en Favoritos (guardar con la ★ no las pone en el mapa)
  function lineaFoco() { return estado.vistas?.[0] || null; }   // función: se usa antes de esta línea al arrancar
  const lineasMostradas = () => (lineaFoco() ? [lineaFoco()] : vl.favoritas.filter((l) => estado.enMapa.has(claveFav(l))));
  const modoDe = (l) => estado.modos[claveFav(l)] || 'cerca';
  const delSeguido = (grupo, linea) => grupo === estado.seguido.grupo && linea === estado.seguido.linea;
  const vehiculoVisible = (grupo, linea) => (estado.seguido ? delSeguido(grupo, linea)
    : !lineasMostradas().length || lineasMostradas().some((l) => l.grupo === grupo && l.linea === linea));
  const esVista = (l) => !esFavorita(l) && estado.vistas.some((v) => claveFav(v) === claveFav(l));

  // En modo «cerca», de cada línea solo los vehículos que llegan a tus paradas (uno por sentido)
  function vehiculoEnMapa(grupo, linea, viaje) {
    if (estado.seguido) {                                           // solo el de ese viaje (o el coche que aún hace el anterior), y solo si da posición
      const sg = estado.seguido;
      return sg.posicion !== false && delSeguido(grupo, linea) && (viaje === sg.viaje || (grupo === 'dbus' && anteriorDelCoche(viaje, sg.viaje)));
    }
    if (!lineasMostradas().length) return true;
    const l = lineasMostradas().find((x) => x.grupo === grupo && x.linea === linea);
    if (!l) return false;
    if (modoDe(l) === 'completo') return true;
    const f = estado.fav.find((x) => claveFav(x) === claveFav(l));
    if (!f) return !estado.yo;                                     // con ubicación, se espera a saber cuáles vienen a ti
    if (!conUb(f)) return true;                             // sin tu ubicación no hay «tus paradas»
    return estado.viajesCerca.has(viaje) || (grupo === 'dbus' && [...estado.viajesCerca].some((t) => anteriorDelCoche(viaje, t)));
  }

  // Con tus líneas, las burbujas de paradas de todos los operadores estorban (parecen autobuses): solo de cerca
  function ajustarParadasVisibles() {
    document.body.classList.toggle('paradas-ocultas', lineasMostradas().length > 0 && mapa.getZoom() < zoomDetalleParadas);
  }
  mapa.on('zoomend', ajustarParadasVisibles);

  function cambiaronLineasMapa() {
    guardarLineasMapa();
    ajustarParadasVisibles();
    actualizarParadasPorZoom();
    pintarBici();
    pintar();
    pintarTrenes();                    // también el recorrido sutil de las líneas de tren que se ven
    pintarCompletas();
    cargarFavoritas();
  }

  const favEnMapa = () => estado.fav.filter((f) => lineasMostradas().some((l) => claveFav(l) === claveFav(f)));

  // Tus paradas (una por sentido), por encima del resto con lo que falta. Con una parada abierta, ninguna: la hoja da los minutos
  function pintarMias() {
    capaMias.clearLayers();
    for (const f of (estado.paradaAbierta ? [] : favEnMapa())) {
      if (!conUb(f)) continue;
      const fila = (s, k) => { const x = s.proximas[0];
        return `<span class="pm-fila" data-k="${k}" data-operador="${esc(f.operador)}" data-linea="${esc(f.linea)}">${placaTono(f, k)}<b class="${x?.tiempo_real ? 'real' : 'prog'}">${x ? textoMinutos(x) : t('sin más hoy')}</b><small>→ ${esc(destinoCorto(destinoDelSentido(s)))}</small></span>`; };
      const [s0, s1] = f.sentidos;
      const juntas = s1 && L.latLng(s0.parada.lat, s0.parada.lon).distanceTo([s1.parada.lat, s1.parada.lon]) < JUNTAS_M;
      // Paradas casi juntas (las dos aceras): una marca con las dos filas, que si no una tapa a la otra
      const grupos = juntas ? [[[s0, 0], [s1, 1]]] : f.sentidos.map((s, k) => [[s, k]]);
      const apodo = apodoLinea(f);
      for (const g of grupos) {
        const lat = g.reduce((a, [s]) => a + s.parada.lat, 0) / g.length, lon = g.reduce((a, [s]) => a + s.parada.lon, 0) / g.length;
        L.marker([lat, lon], { pane: 'lineaSel', zIndexOffset: 2000, keyboard: false,
          title: g.map(([s]) => `${f.linea}${apodo ? ` (${apodo})` : ''} → ${destinoDelSentido(s)}${s.proximas[0] ? `: ${textoMinutos(s.proximas[0])}` : ''} (${s.parada.nombre})`).join(' · '),
          icon: L.divIcon({ className: 'parada-mia-icono', iconSize: null, iconAnchor: [14, 34 + (g.length - 1) * 30],
            html: `<span class="parada-mia${g.length > 1 ? ' doble' : ''}">${g.map(([s, k]) => fila(s, k)).join('')}</span>` }) })
          .on('click', (e) => {
            const k = Number(e.originalEvent?.target?.closest?.('[data-k]')?.dataset.k ?? g[0][1]);
            const s = f.sentidos[k] || g[0][0];
            abrirParadaDe(paradaDe(f, s));
          }).addTo(capaMias);
      }
    }
    pintarTramos();
  }

  /* --- al estilo Uber: del vehículo que llega a tu parada hasta ella (seguimiento.js lo dibuja) --- */
  const { pintarSeguimiento } = crearSeguimiento({ estado, L, capa: capaTramos, alCambiar: () => pintarTramos() });

  estado.siguen = new Map();          // vehículo -> capas que se mueven con él (halo y destino)

  // «Seguir este bus»: solo ese vehículo con halo y su recorrido hasta la parada (o, sin posición, el recorrido según
  // horario), la parada y tu punto. Se encuadra una vez (y otra al llegar el recorrido) salvo que toques el mapa.
  function pintarSeguido() {
    const sg = estado.seguido;
    const par = estado.todas.find((p) => p.id === sg.parada);
    const enc = L.latLngBounds([]);
    if (estado.yo) enc.extend([estado.yo.lat, estado.yo.lon]);
    if (par) {
      enc.extend([par.lat, par.lon]);
      L.marker([par.lat, par.lon], { pane: 'lineaSel', zIndexOffset: 2500, interactive: false, keyboard: false,
        icon: L.divIcon({ className: 'parada-seguida', iconSize: null, iconAnchor: [0, 0],
          html: `<span class="ps-punto"></span><span class="ps-nombre">${esc(par.nombre)}</span>` }) }).addTo(capaTramos);
    }
    const r = sg.pasado ? false : pintarSeguimiento(sg, enc, { horario: true });     // si ya pasó, ni vehículo ni recorrido
    sg.enVivo = r === 'vivo';
    if (!sg.tocado && enc.isValid() && (!sg.encuadrado || (r && !sg.encuadradoRuta))) {
      sg.encuadrado = true;
      if (r) sg.encuadradoRuta = true;
      mapa.fitBounds(enc, { paddingTopLeft: [40, 90], paddingBottomRight: [40, 200], maxZoom: 16 });   // libre de la píldora y la hoja recogida
    }
    fuera.alPintarSeguido?.();
  }

  function pintarTramos() {
    capaTramos.clearLayers();
    estado.siguen = new Map();
    if (estado.seguido) { pintarSeguido(); return; }
    if (!estado.yo) return;
    const encuadre = L.latLngBounds([[estado.yo.lat, estado.yo.lon]]);
    let hay = false;
    for (const f of favEnMapa()) {
      if (!conUb(f)) continue;
      sentidosEnMapa(f, estado.paradaAbierta).forEach(({ s, k }) => {      // con una parada abierta, solo lo que llega a ella
        const c = tonoSentido(colorLinea(f), k);
        encuadre.extend([s.parada.lat, s.parada.lon]);
        const x = s.proximas[0];
        if (!x || x.minutos > TRAMO_MAX_MIN) return;         // queda lejos: basta con el tiempo
        if (pintarSeguimiento({ viaje: x.viaje, parada: s.parada.id, grupo: f.grupo, linea: f.linea, destino: x.destino || s.destino, color: c }, encuadre)) hay = true;
      });
    }
    if (hay && !estado.tramoEncuadrado && !estado.mapaTocado && document.body.dataset.vista !== 'lineas') {
      estado.tramoEncuadrado = true;
      mapa.fitBounds(encuadre, { paddingTopLeft: [40, 130], paddingBottomRight: [80, 250], maxZoom: 16 });   // libre de píldoras y hoja
    }
  }

  /* --- modo «completo»: todo el recorrido en los dos sentidos y todas las paradas --- */
  function detalleFav(f) {
    const c = estado.detallesFav[claveFav(f)];
    if (c && Date.now() - c.cargado < DETALLE_VIGENCIA_MS) return c.d;
    if (!c?.pidiendo) {
      estado.detallesFav[claveFav(f)] = { ...c, pidiendo: true };
      fetch(`/api/plan/linea?operador=${encodeURIComponent(f.operador)}&linea=${encodeURIComponent(f.linea)}`)
        .then((r) => (r.ok ? r.json() : null))
        .then((d) => { estado.detallesFav[claveFav(f)] = { d, cargado: Date.now() }; pintarCompletas(); })
        .catch(() => { estado.detallesFav[claveFav(f)] = { d: null, cargado: Date.now() }; });
    }
    return c?.d || null;
  }

  function pintarCompletas() {
    capaCompletas.clearLayers();
    for (const l of lineasMostradas().filter((x) => modoDe(x) === 'completo')) {
      const d = detalleFav(l);
      if (!d) continue;
      const c = colorLinea(d);
      const vistos = new Set();
      for (const s of d.sentidos) {
        const firma = `${s.trazado[0]}|${s.trazado[s.trazado.length - 1]}|${s.trazado.length}`;
        if (!vistos.has(firma)) {
          vistos.add(firma);
          L.polyline(s.trazado, { pane: 'tramos', color: '#fff', weight: 7, opacity: 0.8, interactive: false }).addTo(capaCompletas);
          L.polyline(s.trazado, { pane: 'tramos', color: c, weight: 4, opacity: 0.75, interactive: false }).addTo(capaCompletas);
        }
        s.paradas.forEach((p) => L.circleMarker([p.lat, p.lon], { pane: 'tramos', radius: 5, color: c, weight: 3, fillColor: '#fff', fillOpacity: 1 })
          .bindTooltip(`${esc(p.nombre)} → ${esc(s.destino)}`).on('click', () => abrirParadaDe({ ...p, grupo: d.grupo, tipo: d.modo === 'bus' ? 'bus' : 'tren' }))
          .addTo(capaCompletas));
      }
    }
  }

  // Desde Líneas: «Ver en el mapa» (modo cerca) o «Ver recorrido completo». La línea se suma a las tuyas.
  // Con `parada` (#391 E, una parada de «Todas las paradas»): el recorrido completo, sin encuadrar la línea entera; la parada en el
  // centro de lo que se ve a zoom 17 y su ficha abierta. Con una línea en foco no se pintan las paradas generales: el recorrido sí
  let turnoParada = 0;
  function verLineaEnMapa(d, modo = 'cerca', { parada } = {}) {
    // Sustituye a la que hubiera: antes se iban sumando una encima de otra
    estado.vistas = [{ clave: claveFav(d), operador: d.operador, linea: d.linea, grupo: d.grupo, color: d.color }];
    estado.enMapa.clear();                    // las dos formas de poner líneas en el mapa no conviven
    if (modo === 'completo') estado.modos[claveFav(d)] = 'completo'; else delete estado.modos[claveFav(d)];
    estado.detallesFav[claveFav(d)] = { d, cargado: Date.now() };
    cambiaronLineasMapa();
    abrirVista('mapa');
    const mio = ++turnoParada;
    if (parada) return verParadaDeLinea(d, parada, mio);
    const lim = L.latLngBounds([]);
    if (modo === 'completo') d.sentidos.forEach((s) => s.trazado.forEach((q) => lim.extend(q)));
    else (vl.cerca?.sentidos || []).forEach((s) => lim.extend([s.parada.lat, s.parada.lon]));
    if (estado.yo) lim.extend([estado.yo.lat, estado.yo.lon]);
    if (lim.isValid()) mapa.fitBounds(lim, { paddingTopLeft: [30, 120], paddingBottomRight: [70, 250], maxZoom: 16 });
  }

  // La ficha crece al cargar las salidas: se centra otra vez cuando ha cargado (si la persona sigue en el mapa y no ha tocado otra)
  async function verParadaDeLinea(d, p, mio) {
    const latlng = L.latLng(p.lat, p.lon);
    centrarEnVisible(mapa, latlng, { zoom: ZOOM_UBICACION, animar: false });
    await abrirParadaDe({ ...p, grupo: d.grupo, tipo: d.modo === 'bus' ? 'bus' : 'tren' });
    const otra = estado.paradaAbierta && !estado.paradaAbierta.ids.includes(p.id);
    if (mio === turnoParada && !otra && document.body.dataset.vista === 'mapa') centrarEnVisible(mapa, latlng, { zoom: ZOOM_UBICACION, animar: false });
  }

  // Desde Favoritos: poner una favorita en el mapa (varias a la vez). Vacía la línea de Líneas. Con `solo`, si la línea no estaba,
  // sustituye a las demás; si ya estaba, las deja como están
  // Devuelve si cambió algo; si no, no repinta (cada toque de un sentido ya en el mapa llamaba a todo, y pedía de nuevo al servidor)
  function ponerEnMapa(l, { solo = false } = {}) {
    if (!estado.vistas.length && estado.enMapa.has(claveFav(l))) return false;
    estado.vistas = [];
    if (solo && !estado.enMapa.has(claveFav(l))) estado.enMapa.clear();
    estado.enMapa.add(claveFav(l));
    cambiaronLineasMapa();
    return true;
  }
  function quitarDelMapa(l) {
    estado.enMapa.delete(claveFav(l));
    estado.vistas = estado.vistas.filter((v) => claveFav(v) !== claveFav(l));
    cambiaronLineasMapa();
  }
  function quitarTodoDelMapa() {
    estado.enMapa.clear();
    estado.vistas = [];
    cambiaronLineasMapa();
  }

  function quitarVista(l) {
    estado.vistas = estado.vistas.filter((v) => claveFav(v) !== claveFav(l));
    delete estado.modos[claveFav(l)];
    cambiaronLineasMapa();
  }

  return { capaMias, lineasEnMapa, lineaFoco, lineasMostradas, modoDe, vehiculoVisible, esVista, esFavorita, vehiculoEnMapa, favEnMapa,
    ajustarParadasVisibles, cambiaronLineasMapa, pintarMias, pintarTramos, pintarCompletas, verLineaEnMapa, quitarVista, ponerEnMapa, quitarDelMapa, quitarTodoDelMapa };
}
