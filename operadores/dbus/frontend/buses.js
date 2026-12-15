/* Autobuses de Dbus en el mapa: icono, popup, pintado de los marcadores (con su movimiento por el recorrido, que da
   movimiento.js), último GPS («fantasma»), edades y lista de la hoja. Recibe del resto de la app lo que toca
   (capas, visibilidad, datos) para no depender de app.js. */
import { esc, color, horaLocal, metros, puntoEn, tramoEntre, mmss, varsPlaca } from './util.js';
import { objetivoNuevo, pideRecorrido, RECORRIDO_MARGEN } from './movimiento.js';

// Vehículos vistos desde arriba, con el frente hacia el norte (se rotan con el rumbo). Usuario (9/12/2026): imágenes
// propias de autobús de Dbus, Renfe y Euskotren en vez de recuadros; la línea va en una placa de su color encima.
export const IMG_VEHICULO = { dbus: 'vehiculos/bus.webp', renfe: 'vehiculos/renfe.webp', euskotren: 'vehiculos/euskotren.webp' };
export const imgVehiculo = (grupo) => `<img class="vehiculo" src="${IMG_VEHICULO[grupo]}" alt="" draggable="false">`;

export function htmlBus(v, ant, rumbo = v.rumbo) {
  if (rumbo == null) {
    return `<div class="bus2 sin-rumbo${ant ? ' antiguo' : ''}" style="${varsPlaca(color(v.linea))}"><div class="cuerpo"><div class="cuadro"></div></div><div class="num">${esc(v.linea)}</div></div>`;
  }
  return `<div class="bus2${ant ? ' antiguo' : ''}" style="${varsPlaca(color(v.linea))}">
    <div class="cuerpo" style="transform:rotate(${rumbo}deg)">${imgVehiculo('dbus')}</div><div class="num">${esc(v.linea)}</div></div>`;
}
// El bus se dibuja en su posición estimada (hasta 2 paradas por delante del GPS): su rumbo es el de la calle en ese
// punto (anim.rot), no el del GPS. Si no, tras una curva queda cruzado 90°.
export const rumboDibujado = (m, v) => (m?.anim?.rot != null ? m.anim.rot : v.estimado?.rumbo ?? v.rumbo);
export function flechaMini(rumbo, c) {
  if (rumbo == null) return '';
  return `<svg class="rumbo-mini" viewBox="0 0 12 12" style="transform:rotate(${rumbo}deg)"><path d="M6 0 L11 11 L6 8 L1 11 Z" fill="${c}"/></svg>`;
}

export function crearBuses({ estado, L, datos, movimiento, capas, visible, vehiculoEnMapa, verGrupo, lineasMostradas, GRUPOS, enfocarBus }) {
  const $ = (s) => document.querySelector(s);
  const { capaBuses, clusterBuses, capaBusesSueltos, grupoBuses } = capas;
  const { edadS, esAntiguo, hace } = datos;
  const { recorridoDe, colocar } = movimiento;
  const icono = (v, ant, rumbo) => L.divIcon({ className: 'bus-animado', iconSize: [46, 46], iconAnchor: [23, 23], popupAnchor: [0, -20], tooltipAnchor: [0, 16], html: htmlBus(v, ant, rumbo) });
  function aplicarRumbo(m) {
    const cuerpo = m.marker.getElement()?.querySelector('.cuerpo');
    const r = rumboDibujado(m, m.v || {});
    if (cuerpo && r != null) cuerpo.style.transform = `rotate(${Number(r).toFixed(1)}deg)`;
  }

  function popupHtml(v) {
    const s = edadS(v.gps_utc);
    const ant = esAntiguo(s);
    const filas = [];
    if (v.parada?.nombre) filas.push([t('Cerca de'), esc(v.parada.nombre)]);
    if (v.retraso_gps_s != null) filas.push([t('Va'), Math.abs(v.retraso_gps_s) < 60 ? t('a su hora')
      : v.retraso_gps_s > 0 ? t('{x} tarde', { x: mmss(v.retraso_gps_s) }) : t('{x} adelantado', { x: mmss(-v.retraso_gps_s) })]);
    if (v.retraso_s != null) filas.push([t('Según Dbus'), v.retraso_s > 0 ? t('+{n} min de retraso', { n: Math.round(v.retraso_s / 60) }) : t('a su hora')]);
    filas.push([t('Posición'), `<span class="${ant ? 'antiguo-txt' : ''}">${hace(s)}${ant ? t(' (antigua)') : ''}</span> · GPS ${horaLocal(v.gps_utc)}`]);
    filas.push([t('Autobús'), esc(v.id)]);
    return `<div class="popup"><b>${t('Línea {l}', { l: esc(v.linea) })}</b>${v.destino ? ` → ${esc(v.destino)}` : ''}
      <dl>${filas.map(([a, b]) => `<dt>${a}</dt><dd>${b}</dd>`).join('')}</dl></div>`;
  }

  // Sin trazado (aún no pedido o pidiéndose), el bus va en su posición estimada, que es el punto de `via.m` (#303);
  // con la estimación apagada o sin ella, en su último GPS
  const sinTrazado = (v) => (estado.verEstimacion && v.estimado ? { lat: v.estimado.lat, lon: v.estimado.lon, rumbo: v.estimado.rumbo } : v);
  // Zona de carga de trazados (#303): la pantalla con margen. Al mover el mapa se piden los de los buses que entran
  let mapaOido = null;
  function zonaCarga() {
    const mapa = capaBusesSueltos._map;
    if (mapa && mapaOido !== mapa) { mapaOido = mapa; mapa.on('moveend', precargar); }
    return mapa ? mapa.getBounds().pad(RECORRIDO_MARGEN) : null;
  }
  const visiblesDe = (d) => d.vehiculos.filter((v) => visible(v.linea) && vehiculoEnMapa('dbus', v.linea, v.viaje_id));
  const quiereTrazado = (v, zona) => { const p = sinTrazado(v); return pideRecorrido(estado.busesSueltos, zona, p.lat, p.lon); };
  function precargar() {
    if (!estado.datos) return;
    const zona = zonaCarga();
    for (const v of visiblesDe(estado.datos)) if (v.via && quiereTrazado(v, zona)) recorridoDe(v.via.shape);
  }

  function pintar() {
    const d = estado.datos;
    datos.pintarModo();
    if (!d) return;

    const visibles = visiblesDe(d);
    const zona = zonaCarga();
    const ids = new Set(visibles.map((v) => v.id));
    for (const [id, m] of estado.marcadores) {
      if (!ids.has(id)) { clusterBuses.removeLayer(m.marker); capaBusesSueltos.removeLayer(m.marker); capaBuses.removeLayer(m.rastro); estado.marcadores.delete(id); }
    }
    for (const v of visibles) {
      const ant = esAntiguo(edadS(v.gps_utc));
      // El bus se mueve a lo largo de su recorrido: hacia la posición estimada (o el último GPS si se desactiva)
      const r = v.via ? recorridoDe(v.via.shape, quiereTrazado(v, zona)) : null;
      const objetivo = v.via ? (estado.verEstimacion ? v.via.m : v.via.m_gps) : null;
      let m = estado.marcadores.get(v.id);
      if (!m) {
        const marker = L.marker([v.lat, v.lon], { zIndexOffset: 5000, icon: icono(v, ant, v.estimado?.rumbo ?? v.rumbo), title: v.destino ? t('Línea {l} hacia {d}', { l: v.linea, d: v.destino }) : t('Línea {l}', { l: v.linea }) });
        marker.bindTooltip('', { permanent: true, direction: 'bottom', className: 'hace' });
        marker.bindPopup('', { autoPanPaddingTopLeft: [20, 84], autoPanPaddingBottomRight: [20, 24] });   // libre de la cabecera
        const rastro = L.polyline([], { color: color(v.linea), weight: 2, opacity: 0.7, dashArray: '2 6' });
        m = { marker, rastro, gps: v.gps_utc, ant, rumbo: v.rumbo, anim: null, v };
        // Las burbujas rehacen el icono al agrupar/desagrupar: se le vuelve a poner el rumbo de la calle
        marker.on('add', () => aplicarRumbo(m));
        grupoBuses().addLayer(marker);      // sin estela punteada: con la posición GPS real solo añade ruido
        estado.marcadores.set(v.id, m);
      }
      m.gps = v.gps_utc;
      if (m.ant !== ant) { m.marker.setIcon(icono(v, ant, rumboDibujado(m, v))); m.ant = ant; m.rumbo = v.rumbo; if (m.anim) colocar(m); }
      if (r && objetivo != null) {
        const a = m.anim;
        if (objetivoNuevo(a, v.via.shape, objetivo) === 'reiniciar') {
          m.anim = { shape: v.via.shape, r, m: objetivo, t: objetivo, rot: a ? a.rot : null };   // otro viaje: sin animar
          colocar(m);
        } else {
          a.t = Math.max(a.m, objetivo);      // nunca hacia atrás: si el objetivo queda detrás, el bus espera
          if (estado.alVolver) { a.m = a.t; colocar(m); }
        }
      } else {
        m.anim = null;                        // sin recorrido (sin pedir, cargando o fuera de él): estimada o último GPS
        const p = sinTrazado(v);
        m.marker.setLatLng([p.lat, p.lon]);
        if (m.rumbo !== p.rumbo) {
          const cuerpo = m.marker.getElement()?.querySelector('.cuerpo');
          if (cuerpo && p.rumbo != null && m.rumbo != null) cuerpo.style.transform = `rotate(${p.rumbo}deg)`;
          else m.marker.setIcon(icono(v, ant, p.rumbo));
          m.rumbo = p.rumbo;
        }
      }
      m.rastro.setLatLngs(v.rastro);
      m.v = v;
      m.marker.getPopup().setContent(popupHtml(v));
    }
    if (estado.alVolver && estado.datos) estado.alVolver = false;
    pintarFantasmas(visibles);
    pintarLista(visibles);
    datos.pintarFuentes(d);
    datos.pintarDiagnostico(d);
    actualizarEdades();
  }

  /* Último GPS recibido: punto pequeño unido al icono (que está en la posición estimada) por el tramo recorrido. */
  function pintarFantasmas(visibles) {
    const quedan = new Set();
    if (estado.verEstimacion) {
      for (const v of visibles) {
        const e = v.estimado;
        if (!e) continue;
        quedan.add(v.id);
        let f = estado.fantasmas.get(v.id);
        if (!f) {
          const marker = L.circleMarker([v.lat, v.lon], { radius: 4, color: color(v.linea), weight: 2, fillColor: '#fff', fillOpacity: 1, opacity: 0.9 });
          const linea = L.polyline(e.tramo, { color: color(v.linea), weight: 3, opacity: 0.5, dashArray: '1 7', lineCap: 'round', interactive: false });
          f = { marker, linea };
          capaBuses.addLayer(linea);
          capaBuses.addLayer(marker);
          estado.fantasmas.set(v.id, f);
        }
        const r = v.via ? recorridoDe(v.via.shape, false) : null;    // el que ya haya: este punto no pide trazados
        f.marker.setLatLng(r ? puntoEn(r, v.via.m_gps) : [v.lat, v.lon]);
        const notas = [
          e.espera_cabecera ? 'ha esperado en cabecera hasta su hora de salida' : '',
          e.factor > 1.15 ? `va un ${Math.round((e.factor - 1) * 100)} % más lento de lo normal` : e.factor < 0.87 ? 'va más rápido de lo normal' : '',
          e.esperando ? 'el GPS nuevo iba algo por detrás: el bus espera aquí en vez de retroceder' : '',
          e.retenida ? 'detenida: esperando una posición GPS nueva' : e.tope_paradas ? 'no se adelanta más de 5 paradas' : '',
        ].filter(Boolean);
        f.marker.bindTooltip(`Último GPS (${horaLocal(v.gps_utc)}). El bus se dibuja ${metros(e.avance_m)} más adelante: lo que habrá avanzado desde entonces según ${esc(e.fuente || 'el modelo')}${notas.length ? ' · ' + notas.join(' · ') : ''}.`);
        f.linea.setLatLngs(r ? tramoEntre(r, v.via.m_gps, v.via.m) : e.tramo);
      }
    }
    for (const [id, f] of estado.fantasmas) {
      if (!quedan.has(id)) { capaBuses.removeLayer(f.marker); capaBuses.removeLayer(f.linea); estado.fantasmas.delete(id); }
    }
  }
  $('#ver-estimacion').checked = estado.verEstimacion;
  $('#ver-estimacion').addEventListener('change', (e) => {
    estado.verEstimacion = e.target.checked;
    localStorage.setItem('mapa-buses.estimacion', e.target.checked ? 'si' : 'no');
    pintar();
  });

  function actualizarEdades() {
    for (const m of estado.marcadores.values()) {
      if (!m.v) continue;
      const s = edadS(m.v.gps_utc);
      const ant = esAntiguo(s);
      const tt = m.marker.getTooltip();
      tt.setContent(hace(s));
      tt.getElement()?.classList.toggle('antiguo', ant);
      if (m.ant !== ant) { m.marker.setIcon(icono(m.v, ant, rumboDibujado(m, m.v))); m.ant = ant; }
    }
    document.querySelectorAll('[data-gps]').forEach((el) => {
      const s = edadS(el.dataset.gps);
      el.textContent = hace(s);
      el.closest('li')?.classList.toggle('antiguo', esAntiguo(s));
    });
  }

  function pintarLista(visibles) {
    const n = visibles.length;
    const nAnt = visibles.filter((v) => esAntiguo(edadS(v.gps_utc))).length;
    const sel = estado.seleccion.size ? [...estado.seleccion].map((l) => 'L' + l).join(', ')
      : lineasMostradas().length ? t('tus líneas') : t('todas las líneas');
    if (estado.tab === 'cerca') {
      // cerca.js decide el título (del lugar elegido, de ti o del panel sin ubicación): «cerca de ti» solo si es tu ubicación.
      // Con un viaje de «¿A dónde vas?» abierto (planifica.js), el del viaje: la hoja dice lo que enseña el mapa
      const titulo = estado.viaje?.titulo || estado.cercaTitulo;
      $('#resumen').textContent = titulo?.resumen || t('Paradas cerca de ti');
      $('#subresumen').textContent = titulo?.sub || '';
    } else {
      const trenes = (estado.trenes || []).filter((t) => verGrupo(t.grupo) && vehiculoEnMapa(t.grupo, t.linea, t.viaje)).length;
      const partes = [n && tn(n, '1 autobús', '{n} autobuses'), trenes && tn(trenes, '1 tren', '{n} trenes')].filter(Boolean);
      const y = ` ${t('y')} `;
      $('#resumen').textContent = partes.length ? `${partes.join(y)} · ${sel}` : `${t('Ningún vehículo ahora')} · ${sel}`;
      const soloHorario = ['lurraldebus', 'urbano'].filter(verGrupo).map((g) => GRUPOS[g].nombre);
      $('#subresumen').textContent = (n ? (nAnt ? `${t('{n} con posición antigua', { n: nAnt })} · ` : '') + t('Toca para ver la lista') : '')
        + (soloHorario.length ? `${n ? ' · ' : ''}${t('{x}: solo horario, sin posición en vivo', { x: soloHorario.map((g) => t(g)).join(y) })}` : '');
    }
    const ul = $('#lista');
    if (!n) {
      ul.innerHTML = `<li class="vacio">${estado.datos.ronda === 0 ? t('Consultando…')
        : t('No hay autobuses publicados ahora para esta selección (fuera de horario o fallo de la fuente).')}</li>`;
      return;
    }
    ul.innerHTML = visibles.map((v) => `
      <li data-id="${esc(v.id)}" style="${varsPlaca(color(v.linea))}">
        <span class="num">${esc(v.linea)}</span>
        <span class="info"><b>${flechaMini(v.rumbo, color(v.linea))}${v.destino ? esc(v.destino) : t('Línea {l}', { l: esc(v.linea) })}</b>
          <span>${v.parada?.nombre ? t('Cerca de {p}', { p: esc(v.parada.nombre) }) : t('Bus {id}', { id: esc(v.id) })}</span></span>
        <span class="edad" data-gps="${esc(v.gps_utc)}"></span>
      </li>`).join('');
    ul.querySelectorAll('li[data-id]').forEach((li) => li.addEventListener('click', () => enfocarBus(li.dataset.id)));
  }
  return { pintar, pintarLista, actualizarEdades };
}
