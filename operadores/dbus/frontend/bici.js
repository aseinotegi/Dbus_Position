/* Bici: bidegorris y estaciones de dBizi. Un transporte más: al elegir «Bici» salen los bidegorris de toda Gipuzkoa
   (OpenStreetMap, a cualquier zoom: el fondo solo los trae desde el 13) y, de cerca, las estaciones de dBizi con sus bicis
   y anclajes libres (GBFS, cada 30 s). Alquilar no se puede desde aquí: la tarjeta lleva a la app de dBizi (PBSC).
   Las funciones puras van arriba (sin DOM ni Leaflet); los textos salen por t()/tn() de i18n.js (globales). */
import { esc } from './util.js';
import { GRUPOS, GLIFO } from './paradas.js';
import { textoDistancia } from './salidas.js';

export const ZOOM_BICI = 14, ZOOM_BICI_DETALLE = 16, REFRESCO_BICI_MS = 30000;   // de 14 a 15, compactas (no tapan las paradas)
// La app es la de PBSC (la que enlaza dbizi.eus). En el móvil, su tienda; en el ordenador, las dos. El iPad se presenta
// como Mac: se reconoce por la pantalla táctil.
export const TIENDAS_DBIZI = { ios: 'https://apps.apple.com/es/app/pbsc/id557237724', android: 'https://play.google.com/store/apps/details?id=pbsc.bikes' };
export const sistemaDe = (ua, plataforma, toques) => (/iPhone|iPad|iPod/i.test(ua) || (plataforma === 'MacIntel' && toques > 1) ? 'ios' : /Android/i.test(ua) ? 'android' : null);
export const RAYO = '<svg viewBox="0 0 24 24" aria-hidden="true" class="rayo"><path d="M13 2 4 14h6l-1 8 9-12h-6z"/></svg>';

// Eléctricas, mecánicas y huecos de una estación; pe y pm = porcentajes acumulados de la barra (eléctricas, y con mecánicas)
export function cuentasBici(s) {
  const elec = s.electricas ?? 0, mec = s.mecanicas ?? Math.max(0, s.bicis - elec), huecos = s.huecos;
  const total = Math.max(1, elec + mec + huecos);
  return { elec, mec, huecos, pe: Math.round(100 * elec / total), pm: Math.round(100 * (elec + mec) / total) };
}
// Las estaciones que casan con la búsqueda, las más cercanas primero (sin ubicación, por nombre)
export function ordenarEstaciones(estaciones, q, distanciaA) {
  return estaciones.filter((s) => !q || s.nombre.toLowerCase().includes(q) || (s.direccion || '').toLowerCase().includes(q))
    .map((s) => ({ s, d: distanciaA ? distanciaA(s) : null }))
    .sort((a, b) => (a.d ?? 0) - (b.d ?? 0) || a.s.nombre.localeCompare(b.s.nombre));
}
export function htmlEstacionesDe(lista) {
  if (!lista.length) return '';
  return `<h2 class="vl-titulo">${tn(lista.length, 'dBizi · 1 estación', 'dBizi · {n} estaciones')}</h2><ul class="vl-lista">${lista.map(({ s, d }) => `<li>
      <button class="vl-linea vl-bici" data-bici="${esc(s.id)}">
        <span class="bici-mini"><span class="seg e">${RAYO}<b>${s.electricas ?? 0}</b></span><span class="seg m">${GLIFO.bici}<b>${s.mecanicas ?? s.bicis}</b></span><span class="seg h"><i>P</i><b>${s.huecos}</b></span></span>
        <span class="vl-texto"><b>${esc(s.nombre)}</b>${d != null ? `<small>${textoDistancia(Math.round(d))}</small>` : ''}</span>
        <span class="vl-flecha" aria-hidden="true">›</span></button></li>`).join('')}</ul>`;
}
export function htmlEstacionBici(s, sistema) {
  const plural = (n, uno, varios) => `<b>${n}</b> ${t(n === 1 ? uno : varios)}`;
  const tipos = s.electricas != null && s.bicis ? `<small><i class="punto-elec"></i>${t('{n} eléctricas', { n: s.electricas })} · <i class="punto-mec"></i>${t('{n} mecánicas', { n: s.mecanicas })}</small>` : '';
  return `<div class="parada-card bici-card"><h3><span>${esc(s.nombre)}<small class="nombre">dBizi${s.direccion ? ' · ' + esc(s.direccion) : ''}</small></span></h3>
    <ul class="bici-datos"><li>${plural(s.bicis, 'bici', 'bicis')}${tipos}</li><li>${plural(s.huecos, 'anclaje libre', 'anclajes libres')}${s.huecos ? '' : `<small>${t('Llena: no se puede dejar')}</small>`}</li></ul>
    ${s.devuelve ? '' : `<p class="sin-pasos">${t('Ahora no se pueden dejar bicis en esta estación.')}</p>`}
    ${s.alquila ? '' : `<p class="sin-pasos">${t('Ahora no se puede alquilar en esta estación.')}</p>`}
    ${sistema ? `<a class="bici-app" href="${TIENDAS_DBIZI[sistema]}" target="_blank" rel="noopener">${t('Alquilar en la app de dBizi ›')}</a>`
    : `<div class="bici-botones">
        <a class="bici-app" href="${TIENDAS_DBIZI.ios}" target="_blank" rel="noopener">${t('Alquilar · App Store')}</a>
        <a class="bici-app" href="${TIENDAS_DBIZI.android}" target="_blank" rel="noopener">${t('Alquilar · Google Play')}</a></div>`}
</div>`;
}

export function crearBici({ estado, L, mapa, verGrupo, lineaFoco, abrirTarjeta }) {
  const bici = { vias: null, cargandoVias: false, capaEstaciones: L.layerGroup(), estaciones: [], timer: null };
  const sistema = sistemaDe(navigator.userAgent, navigator.platform, navigator.maxTouchPoints);

  async function cargarBidegorris() {
    if (bici.vias || bici.cargandoVias) return;
    bici.cargandoVias = true;
    try {
      const r = await fetch('/api/plan/bidegorris');
      if (!r.ok) throw new Error(String(r.status));
      const capa = await r.json();
      bici.vias = L.geoJSON(capa, { pane: 'bidegorris', interactive: false, renderer: L.canvas({ pane: 'bidegorris' }),
        style: (f) => ({ color: GRUPOS.bici.color, weight: 3, opacity: f.properties.segregado ? 0.9 : 0.65,
          dashArray: f.properties.segregado ? null : '4 6', lineCap: 'round', lineJoin: 'round' }) });
      bici.cargandoVias = false;
      pintarBici();
    } catch {                                  // aún generándose (503) o sin red: se reintenta en un minuto
      setTimeout(() => { bici.cargandoVias = false; if (verGrupo('bici')) cargarBidegorris(); }, 60000);
    }
  }

  // De un vistazo: eléctricas (verde, rayo), mecánicas (azul, bici) y anclajes libres (P); debajo, la barra en proporción
  function iconoBici(s, compacto) {
    const { elec, mec, huecos, pe, pm } = cuentasBici(s);
    if (compacto) {
      return L.divIcon({ className: `bici-estacion compacta${s.alquila ? '' : ' cerrada'}`, iconSize: [26, 26], iconAnchor: [13, 13],
        html: `<span class="bici-punto">${GLIFO.bici}<span class="barra" style="--pe:${pe}%;--pm:${pm}%"></span></span>` });
    }
    const html = `<span class="bici-chip">
      <span class="seg e${elec ? '' : ' cero'}">${RAYO}<b>${elec}</b></span><span class="seg m${mec ? '' : ' cero'}">${GLIFO.bici}<b>${mec}</b></span><span class="seg h${huecos ? '' : ' cero'}"><i>P</i><b>${huecos}</b></span>
      <span class="barra" style="--pe:${pe}%;--pm:${pm}%"></span></span>`;
    return L.divIcon({ className: `bici-estacion${s.alquila ? '' : ' cerrada'}${s.devuelve ? '' : ' sin-devolver'}`,
      iconSize: [104, 30], iconAnchor: [52, 15], html });
  }

  async function cargarEstacionesBici() {
    try {
      const r = await fetch('/api/plan/bici');
      if (!r.ok) return;
      bici.estaciones = (await r.json()).estaciones || [];
    } catch { return; }
    pintarEstacionesBici();
  }
  function pintarEstacionesBici() {
    bici.compacto = mapa.getZoom() < ZOOM_BICI_DETALLE;
    bici.capaEstaciones.clearLayers();
    for (const s of bici.estaciones) {
      L.marker([s.lat, s.lon], { icon: iconoBici(s, bici.compacto), pane: 'paradas',
        title: t('{nombre}: {b} bicis, {h} anclajes libres', { nombre: s.nombre, b: s.bicis, h: s.huecos }) })
        .on('click', (e) => { L.DomEvent.stop(e); abrirEstacionBici(s.id); }).addTo(bici.capaEstaciones);
    }
  }
  function abrirEstacionBici(id) {
    const s = bici.estaciones.find((x) => x.id === id);
    if (s) abrirTarjeta(L.latLng(s.lat, s.lon), async () => htmlEstacionBici(bici.estaciones.find((x) => x.id === id) || s, sistema));
  }
  // Bici en Líneas: sus estaciones con lo básico, las más cercanas primero
  function htmlEstacionesBici(q) {
    const yo = estado.yo ? L.latLng(estado.yo.lat, estado.yo.lon) : null;
    return htmlEstacionesDe(ordenarEstaciones(bici.estaciones, q, yo && ((s) => yo.distanceTo([s.lat, s.lon]))));
  }

  function pintarBici() {
    const ver = verGrupo('bici') && !lineaFoco();             // con una línea elegida, sin bici
    if (ver) cargarBidegorris();
    if (bici.vias) (ver ? bici.vias.addTo(mapa) : bici.vias.remove());
    (ver && mapa.getZoom() >= ZOOM_BICI) ? bici.capaEstaciones.addTo(mapa) : bici.capaEstaciones.remove();
    if (bici.estaciones.length && bici.compacto !== (mapa.getZoom() < ZOOM_BICI_DETALLE)) pintarEstacionesBici();
    if (ver && !bici.timer) {
      cargarEstacionesBici();
      bici.timer = setInterval(() => { if (!document.hidden) cargarEstacionesBici(); }, REFRESCO_BICI_MS);
    } else if (!ver && bici.timer) { clearInterval(bici.timer); bici.timer = null; }
  }
  function iniciar() {
    mapa.on('zoomend', pintarBici);
    let credito = t('Bici: dBizi');                              // los bidegorris son de OpenStreetMap, ya acreditado
    mapa.attributionControl.addAttribution(credito);
    globalThis.addEventListener?.('garaiz:idioma', () => mapa.attributionControl.removeAttribution(credito).addAttribution(credito = t('Bici: dBizi')));
    pintarBici();
  }
  return { pintarBici, cargarEstacionesBici, abrirEstacionBici, htmlEstacionesBici, hayEstaciones: () => bici.estaciones.length, iniciar };
}
