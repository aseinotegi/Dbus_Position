/* Trenes en el mapa (Renfe con su GPS, Euskotren con su posición estimada), su red de vías y el tramo hasta la próxima
   estación. Las vías (vias.js) son funciones puras; aquí se dibuja. Recibe del resto de la app lo que toca. */
import { esc, rumboTren } from './util.js';
import { IMG_VEHICULO, imgVehiculo } from './buses.js';
import { redDeVias, grafoVias, fundirVias, trenEnVia } from './vias.js';

export const GRUPOS_TREN = ['euskotren', 'renfe'];
export const REFRESCO_TRENES_MS = 30000;
const ZOOM_DETALLE_TRENES = 14;

export function crearTrenes({ estado, L, mapa, GRUPOS, nuevoCluster, verGrupo, lineaFoco, vehiculoVisible, vehiculoEnMapa, colorLinea, abrirTarjeta, alCargar }) {
  // Renfe con su GPS; Euskotren con su posición estimada (horario + retraso real), cada 30 s
  const clustersTrenes = {};          // de lejos, también agrupados por operador
  const clusterTrenes = (g) => (clustersTrenes[g] ||= nuevoCluster(g, ZOOM_DETALLE_TRENES).addTo(mapa));
  async function cargarTrenes() {
    try {
      const r = await fetch('/api/plan/vehiculos');
      if (!r.ok) return;
      estado.trenes = (await r.json()).vehiculos || [];
      if (!estado.vias && !estado.viasCargando) cargarVias();
      if (estado.vias === false && (!estado.lineasTren || Date.now() - (estado.lineasTrenT || 0) > 3600 * 1000)) { estado.lineasTrenT = Date.now(); cargarLineasTren(); }
      pintarTrenes();
      alCargar();                     // la lista de la hoja y los tramos de los buses cuentan también los trenes
    } catch { /* sin planificador: no hay trenes */ }
  }
  // En los trenes sí se pinta el recorrido (en los autobuses sería un caos): la línea entera, sutil, y de cada tren a su
  // próxima estación, claro. El tramo lo calcula el planificador por el trazado del viaje.
  const capaSiguiente = L.layerGroup().addTo(mapa);
  const capaLineasTren = L.layerGroup().addTo(mapa);
  estado.lineasTren = null;                       // [{grupo, linea, color, trazados}] (una vez por hora)

  async function cargarLineasTren() {
    const salida = [];
    for (const g of GRUPOS_TREN) {
      try {
        const rl = await fetch(`/api/plan/lineas?grupo=${g}`);
        if (!rl.ok) throw new Error(`HTTP ${rl.status}`);
        const lineas = (await rl.json()).lineas;
        for (const l of lineas) {
          const rd = await fetch(`/api/plan/linea?operador=${encodeURIComponent(l.operador)}&linea=${encodeURIComponent(l.linea)}`);
          if (!rd.ok) continue;                 // una línea que falla no quita las demás
          const d = await rd.json();
          const vistos = new Set();
          // Sin trazado en los datos, el planificador une las estaciones en línea recta: eso no es la vía y no se pinta
          const esDeParadas = (s) => s.trazado.length === s.paradas.length
            && s.trazado.every((q, i) => Math.abs(q[0] - s.paradas[i].lat) < 1e-5 && Math.abs(q[1] - s.paradas[i].lon) < 1e-5);
          const trazados = d.sentidos.filter((s) => !esDeParadas(s)).map((s) => s.trazado).filter((t) => {
            const firma = `${t.length}|${t[0]}|${t[t.length - 1]}`, inversa = `${t.length}|${t[t.length - 1]}|${t[0]}`;
            if (vistos.has(firma) || vistos.has(inversa)) return false;     // ida y vuelta por la misma vía: una vez
            vistos.add(firma);
            return true;
          });
          salida.push({ grupo: g, linea: l.linea, color: colorLinea({ ...l, grupo: g }), trazados });
        }
      } catch { /* sin planificador: sin recorridos de tren */ }
    }
    estado.lineasTren = salida;
    estado.redVias = {};
    pintarLineasTren();
  }

  // Vías reales de OpenStreetMap (v0.51.0): una línea por vía física y operador. Los trazados GTFS (uno por línea y
  // destino, algo desplazados entre sí) daban vías paralelas que se cortaban y rectas donde solo hay estaciones.
  const rendererVias = L.canvas({ padding: 0.3 });
  async function cargarVias() {
    estado.viasCargando = true;
    try {
      const r = await fetch('/api/plan/vias');
      if (!r.ok) throw new Error(String(r.status));
      estado.vias = fundirVias(await r.json(), GRUPOS_TREN);
      estado.grafosVias = Object.fromEntries(GRUPOS_TREN.map((g) => [g, grafoVias([...estado.vias[g].superficie, ...estado.vias[g].tuneles])]));
    } catch {
      estado.vias = false;                                   // sin capa: los trazados de cada línea, como antes
      setTimeout(() => { if (estado.vias === false) estado.vias = null; }, 10 * 60 * 1000);   // se reintenta
    }
    estado.viasCargando = false;
    pintarTrenes();
    alCargar();                       // lo que se dibuja alrededor de un tren (seguimiento) pasa también a la vía
  }

  function pintarLineasTren() {
    capaLineasTren.clearLayers();
    if (lineaFoco()) return;                                // con una línea elegida, sin la red de vías
    if (estado.vias) {
      for (const g of GRUPOS_TREN) {
        if (!verGrupo(g) || !estado.vias[g]) continue;
        L.polyline(estado.vias[g].superficie, { color: GRUPOS[g].color, weight: 3, opacity: 0.45, interactive: false,
          renderer: rendererVias, lineCap: 'round', lineJoin: 'round' }).addTo(capaLineasTren);
        L.polyline(estado.vias[g].tuneles, { color: GRUPOS[g].color, weight: 2.5, opacity: 0.3, dashArray: '5 6',
          interactive: false, renderer: rendererVias, lineCap: 'butt' }).addTo(capaLineasTren);
      }
      return;
    }
    for (const g of GRUPOS_TREN) {
      if (!verGrupo(g)) continue;
      const lineas = (estado.lineasTren || []).filter((l) => l.grupo === g && vehiculoVisible(g, l.linea));
      if (!lineas.length) continue;
      const clave = `${g}|${lineas.map((l) => l.linea).join(',')}`;
      estado.redVias ||= {};
      estado.redVias[clave] ||= redDeVias(lineas.flatMap((l) => l.trazados));
      L.polyline(estado.redVias[clave], { color: GRUPOS[g].color, weight: 3, opacity: 0.38, interactive: false, lineCap: 'round', lineJoin: 'round' })
        .addTo(capaLineasTren);
    }
  }

  // #331 (pieza 6): el tren con posición GPS y el de posición estimada se distinguen sin depender del color (≈ y borde discontinuo) y, con
  // trenes a la vista, una leyenda dice qué es cada uno. Solo sale «Posición GPS» si alguno de los que se ven la trae de verdad
  let dibujados = [];                 // [{ punto, gps }]: lo que se ha pintado, para la leyenda
  function pintarLeyenda() {
    const el = document.querySelector('#leyenda-trenes');
    if (!el) return;
    const caja = mapa.getZoom() >= ZOOM_DETALLE_TRENES ? mapa.getBounds() : null;
    const vistos = caja ? dibujados.filter((d) => caja.contains(d.punto)) : [];
    const html = htmlLeyendaTrenes(vistos.some((d) => d.gps), vistos.some((d) => !d.gps));
    if (el.innerHTML !== html) el.innerHTML = html;
    el.hidden = !html;
  }
  mapa.on('moveend', pintarLeyenda);

  function pintarTrenes() {
    dibujados = [];
    Object.values(clustersTrenes).forEach((c) => c.clearLayers());
    capaSiguiente.clearLayers();
    pintarLineasTren();
    const siguientes = {};
    estado.trenesEnVia = trenesEnVia(estado);
    for (const t of estado.trenes || []) {
      if (!verGrupo(t.grupo) || !vehiculoEnMapa(t.grupo, t.linea, t.viaje)) continue;
      const { punto, tramo } = estado.trenesEnVia.get(t.viaje) || enVia(estado, t);
      if (tramo) (siguientes[t.grupo] ||= []).push(tramo);
      const rumbo = IMG_VEHICULO[t.grupo] ? rumboTren(tramo ? { hacia_siguiente: tramo } : t) : null;
      const gps = t.fuente === 'gps', placa = `<span>${gps ? '' : '<i class="aprox" aria-hidden="true">≈</i>'}${esc(t.linea || 'Tren')}</span>`;
      const clase = `tren-mapa g-${t.grupo}${gps ? ' gps' : ' estimada'}`;
      const icono = rumbo == null
        ? L.divIcon({ className: clase, iconSize: [44, 24], iconAnchor: [22, 12], html: placa })
        : L.divIcon({ className: `${clase} con-imagen`, iconSize: [60, 60], iconAnchor: [30, 30],
          html: `<div class="cuerpo" style="transform:rotate(${rumbo.toFixed(1)}deg)">${imgVehiculo(t.grupo)}</div>${placa}` });
      dibujados.push({ punto, gps });
      L.marker(punto, { icon: icono, zIndexOffset: 5000, keyboard: false,
        title: `${t.linea || 'Tren'} → ${t.destino || ''} · ${window.t(gps ? 'Posición GPS' : 'Posición estimada')}` })
        .on('click', () => abrirTarjeta(L.latLng(punto[0], punto[1]), async () => htmlTren(t)))
        .addTo(clusterTrenes(t.grupo));
    }
    // Varios trenes por la misma vía (en sentidos contrarios, con trazados a pocos metros) daban líneas paralelas:
    // sus tramos hasta la siguiente estación se unen igual que las vías, uno por operador
    for (const [g, tramos] of Object.entries(siguientes)) {
      L.polyline(redDeVias(tramos), { pane: 'tramos', color: GRUPOS[g].color, weight: 3.5, opacity: 0.95, interactive: false, lineCap: 'round', lineJoin: 'round' })
        .addTo(capaSiguiente);
    }
    pintarLeyenda();
  }
  return { cargarTrenes, pintarTrenes, pintarLineasTren };
}

// El tren y su tramo hasta la próxima estación, sobre la vía que se ve (#219). Si no se encuentra camino, no hay
// tramo: los trazados de Renfe son tan toscos que pintarlos daba rectas por el campo
export function enVia(estado, t) {
  const grafo = estado.grafosVias?.[t.grupo];
  if (grafo) return trenEnVia(grafo, t);
  const sinCapa = !estado.vias && t.hacia_siguiente?.length > 2;       // sin capa de vías, el trazado (2 puntos = recta: no)
  return { punto: [t.lat, t.lon], tramo: sinCapa ? t.hacia_siguiente : null };
}
// Dónde se dibuja cada tren, por viaje: el icono y todo lo que va alrededor (halo, destino, recorrido seguido) salen de
// aquí, no de la posición de los datos
export function trenesEnVia(estado) {
  const m = new Map();
  for (const t of estado.trenes || []) if (t.viaje != null) m.set(t.viaje, enVia(estado, t));
  return m;
}

// La leyenda de los trenes: una línea por cada clase que se ve en el mapa (ninguna: vacía y escondida)
export function htmlLeyendaTrenes(gps, estimada) {
  const fila = (clase, muestra, texto) => `<span class="ley-fila"><span class="ley-muestra ${clase}" aria-hidden="true">${muestra}</span>${esc(window.t(texto))}</span>`;
  return (gps ? fila('gps', '', 'Posición GPS') : '') + (estimada ? fila('estimada', '≈', 'Posición estimada') : '');
}

export function htmlTren(t) {
  const tr = (texto, datos) => window.t(texto, datos);
  const r = t.retraso_s;
  const puntualidad = r == null || !t.tiempo_real ? tr('Sin dato de puntualidad')
    : Math.abs(r) < 60 ? tr('En hora') : r > 0 ? tr('{n} min de retraso', { n: Math.round(r / 60) }) : tr('{n} min adelantado', { n: Math.round(-r / 60) });
  const fuente = t.fuente === 'gps' ? tr('Posición GPS de hace {n} min', { n: Math.max(1, Math.round((t.edad_s || 0) / 60)) })
    : tr('Posición estimada con su horario y su retraso real');
  return `<div class="parada-card"><h3><span>${esc(t.linea || 'Tren')} → ${esc(t.destino || '')}<small class="nombre">${esc(t.operador)}</small></span></h3>
    <ul class="llegadas tren-datos"><li><span class="dest">${esc(puntualidad)}</span></li>
    ${t.proxima ? `<li><span class="dest">${tr('Próxima estación:')} <b>${esc(t.proxima)}</b></span></li>` : ''}</ul>
    <p class="sin-pasos">${esc(fuente)}</p></div>`;
}

