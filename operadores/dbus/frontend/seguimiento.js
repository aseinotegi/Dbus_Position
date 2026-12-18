/* «Seguimiento»: el vehículo que llega a una parada, con halo, destino y recorrido con flechas hasta ella. Un solo
   patrón para Tus paradas, Cerca y la ficha de parada: se le da {viaje, parada, grupo, linea, destino} (más el color
   con que se dibuja) y pinta en la capa que se le pasa. Nunca dibuja un vehículo que no existe ni un recorrido en línea recta. */
import { esc, varsPlaca } from './util.js';
import { tintaSobre, destinoCorto, anteriorDelCoche } from './salidas.js';

// El vehículo de ese viaje: Dbus por su viaje_id; trenes por el viaje que da el planificador
export function vehiculoDelViaje(grupo, viaje, datos, trenes) {
  if (!viaje) return null;
  if (grupo === 'dbus') return datos?.vehiculos?.find((v) => v.viaje_id === viaje) || null;
  return (trenes || []).find((t) => t.viaje === viaje) || null;
}

// El vehículo que vendrá: el del propio viaje o, si aún no ha empezado, el coche que hace el anterior
export function vehiculoQueViene(grupo, viaje, datos, trenes) {
  const v = vehiculoDelViaje(grupo, viaje, datos, trenes);
  if (v) return { veh: v, desde: null };
  if (grupo !== 'dbus') return null;
  const w = datos?.vehiculos?.find((x) => anteriorDelCoche(x.viaje_id, viaje));
  return w ? { veh: w, desde: w.viaje_id } : null;
}

// Donde se dibuja el vehículo: el bus de Dbus, en su posición estimada (no en el GPS de hace ~2 min); el tren, sobre la
// vía que se ve (#219, `estado.trenesEnVia` de trenes.js). El halo, el destino y el recorrido salen de ahí
export function posicionDibujada(estado, grupo, veh) {
  if (grupo !== 'dbus') return estado.trenesEnVia?.get(veh.viaje)?.punto || [veh.lat, veh.lon];
  const ll = estado.marcadores?.get(veh.id)?.marker.getLatLng();
  return ll ? [ll.lat, ll.lng] : [veh.lat, veh.lon];
}

export function crearSeguimiento({ estado, L, capa, alCambiar }) {

  // Con `pos`, el recorrido desde el vehículo; sin ella (viaje sin posición), el recorrido según horario (se pide una vez).
  // Devuelve lo guardado hasta ahora: `r` (el recorrido, o null si el servidor dijo que no hay) y `t` (cuándo contestó)
  function tramoDe(viaje, parada, pos, desde) {
    const clave = `${viaje}|${parada}|${desde || ''}${pos ? '' : '|horario'}`;
    const c = estado.tramos[clave];
    // Se vuelve a pedir si el vehículo se ha movido (>40 m) o cada 20 s; una petición en curso no se repite
    const movido = pos ? c?.lat == null || L.latLng(c.lat, c.lon).distanceTo(pos) > 40 : !c;
    const espera = c?.r === null || !pos ? 60000 : 20000;    // sin recorrido (ya pasó, no ha salido): no insistir
    if ((movido || !c.t || Date.now() - c.t > espera) && !c?.pidiendo) {
      estado.tramos[clave] = { ...c, pidiendo: true };
      const q = new URLSearchParams({ viaje, parada });
      if (pos) { q.set('lat', pos[0].toFixed(6)); q.set('lon', pos[1].toFixed(6)); }
      if (desde) q.set('desde', desde);
      fetch(`/api/plan/tramo?${q}`).then((r) => (r.ok ? r.json() : null)).then((r) => {
        estado.tramos[clave] = { r, lat: pos?.[0], lon: pos?.[1], t: Date.now() };
        alCambiar();
      }).catch(() => { estado.tramos[clave] = { ...c, pidiendo: false, t: Date.now() }; });
    }
    return c || null;
  }

  // Flechas sobre el recorrido, apuntando hacia la parada: dicen que el autobús viene y por dónde
  function flechasEn(puntos, c) {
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

  // Dibuja el seguimiento en la capa y amplía `encuadre` con su recorrido. Devuelve 'vivo' (el vehículo, su halo y el
  // recorrido desde él), 'horario' (solo con `{ horario: true }`: el recorrido según horario, discontinuo y sin vehículo,
  // para un viaje sin posición) o false (nada). `seg.color`: el del sentido. Con `seg.posicion === false` nunca se usa un
  // vehículo aunque parezca el mismo; sin recorrido fiable no se pinta nada (jamás una recta ni un bus inventado).
  function pintarSeguimiento(seg, encuadre, { horario = false } = {}) {
    const viene = seg.posicion === false ? null : vehiculoQueViene(seg.grupo, seg.viaje, estado.datos, estado.trenes);
    if (!viene && !horario) return false;               // aún no ha salido, no da posición o queda lejos
    const c = seg.color;
    const veh = viene?.veh;
    const pos = veh ? posicionDibujada(estado, seg.grupo, veh) : null;
    // Si aún hace su viaje anterior, el recorrido sigue hasta la cabecera y vuelve hasta la parada
    const guardado = tramoDe(seg.viaje, seg.parada, pos, viene?.desde), t = guardado?.r || null;
    // #391: lo que se sabe, para la línea de estado de la ficha: 'ok', 'ninguno' (el servidor dice que no hay recorrido: ya pasó o no
    // ha salido) o 'cargando' (aún sin respuesta, o falló la red)
    seg.tramoInfo = { estado: t ? 'ok' : guardado?.t && guardado.r === null ? 'ninguno' : 'cargando', r: t, pos, desde: viene?.desde || null };
    if (!t) return false;                               // sin recorrido fiable no se dibuja (nunca en línea recta)
    t.puntos.forEach((q) => encuadre?.extend(q));
    L.polyline(t.puntos, { pane: 'tramos', color: '#fff', weight: 9, opacity: 0.95, interactive: false }).addTo(capa);
    L.polyline(t.puntos, { pane: 'tramos', color: c, weight: 5, opacity: 1, dashArray: t.aproximado || !pos ? '6 8' : null, interactive: false }).addTo(capa);
    flechasEn(t.puntos, c);
    if (!veh) return 'horario';
    const clave = veh.id ?? veh.viaje;                  // los trenes no traen `id`: no compartir la clave `undefined`
    if (estado.siguen.has(clave)) return 'vivo';       // el mismo autobús sirve los dos sentidos: un halo y un destino
    const halo = L.circleMarker(pos, { pane: 'tramos', radius: 22, color: c, weight: 3, fillColor: c, fillOpacity: 0.15, interactive: false }).addTo(capa);
    const destino = L.marker(pos, { pane: 'lineaSel', interactive: false, keyboard: false,
      icon: L.divIcon({ className: 'destino-bus', iconSize: null, iconAnchor: [0, 0],
        html: `<span style="${esc(varsPlaca(c))};color:var(--tc)">→ ${esc(destinoCorto(seg.destino))}</span>` }) }).addTo(capa);
    estado.siguen.set(clave, [halo, destino]);
    return 'vivo';
  }

  return { pintarSeguimiento };
}
