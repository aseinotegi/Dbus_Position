/* «Tus líneas» en el mapa: las favoritas y la que abres desde Líneas. Cada una, en modo «cerca» (por defecto): tu parada
   más cercana en los dos sentidos, el vehículo que llega a cada una y su recorrido hasta ella; nada más de esa línea.
   En modo «completo» (⤢): todo su recorrido en los dos sentidos, todos sus vehículos y todas sus paradas. Aquí vive qué
   líneas se ven (lineaFoco, lineasMostradas, vehiculoEnMapa) y se dibujan tus paradas, los tramos y los recorridos. */
import { esc, leerLS } from './util.js';
import { claveFav, colorLinea, textoMinutos, conUbicacion, paradaDe, tonoSentido, tintaSobre, destinoCorto, placaTono, anteriorDelCoche } from './salidas.js';

const TRAMO_MAX_MIN = 20;          // más lejos, basta con el tiempo: el recorrido cruzaría media ciudad
const OCULTAS_CADUCAN_MS = 12 * 3600 * 1000;
const DETALLE_VIGENCIA_MS = 3600 * 1000;
const JUNTAS_M = 80;                // tus dos paradas a menos de esto: una sola marca con las dos filas

// `fuera`: lo que esta pieza pide a las demás (se enlaza con funciones porque ellas también la usan a ella)
export function crearLineasMapa({ estado, L, mapa, vl, zoomDetalleParadas, fuera }) {
  const conUb = (f) => conUbicacion(f, estado.yo);
  const esFavorita = (l) => vl.favoritas.some((f) => f.clave === claveFav(l));
  const { actualizarParadasPorZoom, pintarBici, pintar, pintarTrenes, cargarFavoritas, abrirParadaDe, abrirVista } = fuera;
  estado.fav = [];
  estado.vistas = leerLS('plataforma.vistas', [], localStorage).slice(-1);       // la línea abierta desde Líneas: una sola (se recuerda)
  estado.modos = leerLS('plataforma.modos', {}, localStorage);                    // clave -> 'completo'
  estado.ocultas = (() => { const o = leerLS('plataforma.ocultas', null, localStorage); return new Set(o && Date.now() - o.t < OCULTAS_CADUCAN_MS ? o.claves : []); })();
  estado.viajesCerca = new Set();
  estado.verMis = true;                // cada línea se enseña u oculta en el mapa desde Líneas (no hay «Ver todo»)
  estado.misAbierto = localStorage.getItem('plataforma.misAbierto') === 'si';
  estado.tramos = {};                                               // viaje|parada -> {r, lat, lon, t, pidiendo}
  estado.detallesFav = {};                                          // clave -> {d, cargado}
  navigator.storage?.persist?.().catch(() => {});                   // que el navegador no borre tus preferencias

  const capaMias = L.layerGroup().addTo(mapa);
  const capaTramos = L.layerGroup().addTo(mapa);
  const capaCompletas = L.layerGroup().addTo(mapa);

  function guardarLineasMapa() {
    localStorage.setItem('plataforma.vistas', JSON.stringify(estado.vistas));
    localStorage.setItem('plataforma.modos', JSON.stringify(estado.modos));
    localStorage.setItem('plataforma.ocultas', JSON.stringify({ t: Date.now(), claves: [...estado.ocultas] }));
    localStorage.setItem('plataforma.verMis', estado.verMis ? 'si' : 'no');
    localStorage.setItem('plataforma.misAbierto', estado.misAbierto ? 'si' : 'no');
  }

  function lineasEnMapa() {                       // las tuyas (favoritas y abiertas desde Líneas), también las ocultas
    const m = new Map();
    [...vl.favoritas, ...estado.vistas].forEach((l) => { if (!m.has(claveFav(l))) m.set(claveFav(l), l); });
    return [...m.values()].slice(0, 12);
  }
  // Las que filtran el mapa. Sin ninguna a la vista (no tienes, las ocultaste o elegiste «Ver todo el mapa»), el mapa
  // vuelve a enseñarlo todo: paradas de todos los operadores y todos los vehículos.
  // Una línea elegida con «Ver en el mapa» manda: solo ella (sin paradas, estaciones, bici ni otros vehículos) hasta
  // quitarla con ✕. Sin línea elegida, tus favoritas visibles; sin ninguna, todo lo elegido arriba (7/12/2026)
  function lineaFoco() { return estado.vistas?.[0] || null; }   // función: se usa antes de esta línea al arrancar
  const lineasMostradas = () => (lineaFoco() ? [lineaFoco()]
    : estado.verMis ? vl.favoritas.filter((l) => !estado.ocultas.has(claveFav(l))) : []);
  const modoDe = (l) => estado.modos[claveFav(l)] || 'cerca';
  const vehiculoVisible = (grupo, linea) => !lineasMostradas().length || lineasMostradas().some((l) => l.grupo === grupo && l.linea === linea);
  const esVista = (l) => !esFavorita(l) && estado.vistas.some((v) => claveFav(v) === claveFav(l));

  // En modo «cerca», de cada línea solo los vehículos que llegan a tus paradas (uno por sentido)
  function vehiculoEnMapa(grupo, linea, viaje) {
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

  const favEnMapa = () => estado.fav.filter((f) => !estado.ocultas.has(claveFav(f)));

  // Tus paradas (una por sentido), por encima del resto con lo que falta
  function pintarMias() {
    capaMias.clearLayers();
    for (const f of favEnMapa()) {
      if (!conUb(f)) continue;
      const fila = (s, k) => { const x = s.proximas[0];
        return `<span class="pm-fila" data-k="${k}">${placaTono(f, k)}<b class="${x?.tiempo_real ? 'real' : 'prog'}">${x ? textoMinutos(x) : t('sin más hoy')}</b><small>→ ${esc(destinoCorto(s.destino))}</small></span>`; };
      const [s0, s1] = f.sentidos;
      const juntas = s1 && L.latLng(s0.parada.lat, s0.parada.lon).distanceTo([s1.parada.lat, s1.parada.lon]) < JUNTAS_M;
      // Paradas casi juntas (las dos aceras): una marca con las dos filas, que si no una tapa a la otra
      const grupos = juntas ? [[[s0, 0], [s1, 1]]] : f.sentidos.map((s, k) => [[s, k]]);
      for (const g of grupos) {
        const lat = g.reduce((a, [s]) => a + s.parada.lat, 0) / g.length, lon = g.reduce((a, [s]) => a + s.parada.lon, 0) / g.length;
        L.marker([lat, lon], { pane: 'lineaSel', zIndexOffset: 2000, keyboard: false,
          title: g.map(([s]) => `${f.linea} → ${s.destino}${s.proximas[0] ? `: ${textoMinutos(s.proximas[0])}` : ''} (${s.parada.nombre})`).join(' · '),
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

  /* --- al estilo Uber: del vehículo que llega a tu parada hasta ella, por el trazado de su viaje (lo calcula el servidor) --- */
  // El vehículo de ese viaje: Dbus por su viaje_id; trenes por el viaje que da el planificador
  function vehiculoDelViaje(grupo, viaje) {
    if (!viaje) return null;
    if (grupo === 'dbus') return estado.datos?.vehiculos.find((v) => v.viaje_id === viaje) || null;
    return (estado.trenes || []).find((t) => t.viaje === viaje) || null;
  }

  // El vehículo que vendrá: el del propio viaje o, si aún no ha empezado, el coche que hace el anterior
  function vehiculoQueViene(grupo, viaje) {
    const v = vehiculoDelViaje(grupo, viaje);
    if (v) return { veh: v, desde: null };
    if (grupo !== 'dbus') return null;
    const w = estado.datos?.vehiculos.find((x) => anteriorDelCoche(x.viaje_id, viaje));
    return w ? { veh: w, desde: w.viaje_id } : null;
  }
  // Donde se dibuja (el bus de Dbus va en su posición estimada, no en el GPS de hace ~2 min)
  function posicionDibujada(grupo, veh) {
    const ll = grupo === 'dbus' ? estado.marcadores.get(veh.id)?.marker.getLatLng() : null;
    return ll ? [ll.lat, ll.lng] : [veh.lat, veh.lon];
  }

  function tramoDe(viaje, parada, pos, desde) {
    const clave = `${viaje}|${parada}|${desde || ''}`;
    const c = estado.tramos[clave];
    // Se vuelve a pedir si el vehículo se ha movido (>40 m) o cada 20 s; una petición en curso no se repite
    const movido = c?.lat == null || L.latLng(c.lat, c.lon).distanceTo(pos) > 40;
    const espera = c?.r === null ? 60000 : 20000;            // sin recorrido (ya pasó, no ha salido): no insistir
    if ((movido || !c.t || Date.now() - c.t > espera) && !c?.pidiendo) {
      estado.tramos[clave] = { ...c, pidiendo: true };
      const q = new URLSearchParams({ viaje, parada, lat: pos[0].toFixed(6), lon: pos[1].toFixed(6) });
      if (desde) q.set('desde', desde);
      fetch(`/api/plan/tramo?${q}`).then((r) => (r.ok ? r.json() : null)).then((r) => {
        estado.tramos[clave] = { r, lat: pos[0], lon: pos[1], t: Date.now() };
        pintarTramos();
      }).catch(() => { estado.tramos[clave] = { ...c, pidiendo: false, t: Date.now() }; });
    }
    return c?.r || null;
  }

  // Flechas sobre el recorrido, apuntando hacia tu parada: dicen que el autobús viene y por dónde
  function flechasEn(puntos, c, capa) {
    const lls = puntos.map((p) => L.latLng(p));
    let total = 0;
    for (let i = 1; i < lls.length; i++) total += lls[i - 1].distanceTo(lls[i]);
    const paso = Math.max(140, total / 12);
    let acum = 0, siguiente = paso / 2;
    for (let i = 1; i < lls.length; i++) {
      const a = lls[i - 1], b = lls[i], d = a.distanceTo(b);
      while (d > 0 && acum + d >= siguiente) {
        const f = (siguiente - acum) / d;
        const rumbo = (Math.atan2((b.lng - a.lng) * Math.cos(a.lat * Math.PI / 180), b.lat - a.lat) * 180 / Math.PI + 360) % 360;
        L.marker([a.lat + (b.lat - a.lat) * f, a.lng + (b.lng - a.lng) * f], { pane: 'tramos', interactive: false, keyboard: false,
          icon: L.divIcon({ className: 'flecha-tramo', iconSize: [16, 16], iconAnchor: [8, 8],
            html: `<svg viewBox="0 0 16 16" style="transform:rotate(${rumbo.toFixed(0)}deg)"><circle cx="8" cy="8" r="7.5" fill="${c}"/><path d="M4.5 10 L8 5.5 L11.5 10" fill="none" stroke="${tintaSobre(c)}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg>` }) }).addTo(capa);
        siguiente += paso;
      }
      acum += d;
    }
  }

  estado.siguen = new Map();          // vehículo -> capas que se mueven con él (halo y destino)

  function pintarTramos() {
    capaTramos.clearLayers();
    estado.siguen = new Map();
    if (!estado.yo) return;
    const encuadre = L.latLngBounds([[estado.yo.lat, estado.yo.lon]]);
    let hay = false;
    for (const f of favEnMapa()) {
      if (!conUb(f)) continue;
      f.sentidos.forEach((s, k) => {
        const c = tonoSentido(colorLinea(f), k);
        encuadre.extend([s.parada.lat, s.parada.lon]);
        const x = s.proximas[0];
        const viene = x && x.minutos <= TRAMO_MAX_MIN ? vehiculoQueViene(f.grupo, x.viaje) : null;
        if (!viene) return;                                 // aún no ha salido, no da posición o queda lejos
        const veh = viene.veh;
        const pos = posicionDibujada(f.grupo, veh);
        // Si aún hace su viaje anterior, el recorrido sigue hasta la cabecera y vuelve hasta tu parada
        const t = tramoDe(x.viaje, s.parada.id, pos, viene.desde);
        if (!t) return;                                     // sin recorrido fiable no se dibuja (nunca en línea recta)
        hay = true;
        t.puntos.forEach((q) => encuadre.extend(q));
        L.polyline(t.puntos, { pane: 'tramos', color: '#fff', weight: 9, opacity: 0.95, interactive: false }).addTo(capaTramos);
        L.polyline(t.puntos, { pane: 'tramos', color: c, weight: 5, opacity: 1, dashArray: t.aproximado ? '6 8' : null, interactive: false }).addTo(capaTramos);
        flechasEn(t.puntos, c, capaTramos);
        if (estado.siguen.has(veh.id)) return;              // el mismo autobús sirve los dos sentidos: un halo y un destino
        const halo = L.circleMarker(pos, { pane: 'tramos', radius: 22, color: c, weight: 3, fillColor: c, fillOpacity: 0.15, interactive: false }).addTo(capaTramos);
        const destino = L.marker(pos, { pane: 'lineaSel', interactive: false, keyboard: false,
          icon: L.divIcon({ className: 'destino-bus', iconSize: null, iconAnchor: [0, 0],
            html: `<span style="--c:${c};color:${tintaSobre(c)}">→ ${esc(destinoCorto(s.destino))}</span>` }) }).addTo(capaTramos);
        estado.siguen.set(veh.id, [halo, destino]);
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
  function verLineaEnMapa(d, modo = 'cerca') {
    // Sustituye a la que hubiera: antes se iban sumando una encima de otra
    estado.vistas = [{ clave: claveFav(d), operador: d.operador, linea: d.linea, grupo: d.grupo, color: d.color }];
    estado.ocultas.delete(claveFav(d));
    if (modo === 'completo') estado.modos[claveFav(d)] = 'completo'; else delete estado.modos[claveFav(d)];
    estado.detallesFav[claveFav(d)] = { d, cargado: Date.now() };
    cambiaronLineasMapa();
    abrirVista('mapa');
    const lim = L.latLngBounds([]);
    if (modo === 'completo') d.sentidos.forEach((s) => s.trazado.forEach((q) => lim.extend(q)));
    else (vl.cerca?.sentidos || []).forEach((s) => lim.extend([s.parada.lat, s.parada.lon]));
    if (estado.yo) lim.extend([estado.yo.lat, estado.yo.lon]);
    if (lim.isValid()) mapa.fitBounds(lim, { paddingTopLeft: [30, 120], paddingBottomRight: [70, 250], maxZoom: 16 });
  }

  function quitarVista(l) {
    estado.vistas = estado.vistas.filter((v) => claveFav(v) !== claveFav(l));
    delete estado.modos[claveFav(l)];
    cambiaronLineasMapa();
  }

  return { capaMias, lineasEnMapa, lineaFoco, lineasMostradas, modoDe, vehiculoVisible, esVista, esFavorita, vehiculoEnMapa, favEnMapa,
    ajustarParadasVisibles, cambiaronLineasMapa, pintarMias, pintarTramos, pintarCompletas, verLineaEnMapa, quitarVista };
}
