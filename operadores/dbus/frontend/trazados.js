/* Recorridos de Dbus en el mapa (/api/lineas) y encuadre. Los recorridos son una parte de la carga, no la puerta de las
   demás: si /api/lineas falla (red, 429, 503) se avisa, se reintenta con espera creciente y el resto sigue su curso. */
import { esc, color } from './util.js';

export const ESPERA_TRAZADOS_MS = [5000, 15000, 45000, 120000];
export const esperaTrazados = (intento) => ESPERA_TRAZADOS_MS[Math.min(intento, ESPERA_TRAZADOS_MS.length - 1)];
// Las paradas (puntos) de las features de una línea
export const paradasDeFeatures = (feats) => feats.filter((f) => f.properties.tipo === 'parada').map((f) => ({
  id: f.properties.stop_id, nombre: f.properties.nombre, lat: f.geometry.coordinates[1], lon: f.geometry.coordinates[0] }));

export function crearTrazados({ estado, L, mapa, params, visible, rutaVisible, avisoBreve, fuera }) {
  function ajustarVista() {
    if (window.vistaPlan && window.vistaPlan()) return;     // hay un viaje dibujado: se queda centrado en él
    const limites = L.latLngBounds([]);
    Object.entries(estado.capasLinea).filter(([l]) => visible(l))
      .forEach(([, c]) => c.eachLayer((x) => (x.getBounds ? limites.extend(x.getBounds()) : null)));
    if (!limites.isValid()) estado.marcadores.forEach((m) => visible(m.v?.linea) && limites.extend(m.marker.getLatLng()));
    mapa.invalidateSize();
    const banda = globalThis.document?.getElementById?.('modo')?.offsetHeight || 0;   // #317: la banda del modo tapa el mapa como la cabecera
    if (limites.isValid()) mapa.fitBounds(limites, { paddingTopLeft: [10, 60 + banda], paddingBottomRight: [70, 90] });
  }

  // Si la persona toca el mapa, ya no se mueve solo (ni el encuadre de arriba ni el del bus que sigue: seguir.js)
  const tocado = () => { estado.mapaTocado = true; if (estado.seguido) estado.seguido.tocado = true; };
  mapa.on('dragstart', tocado);
  for (const ev of ['wheel', 'touchstart', 'dblclick']) mapa.getContainer().addEventListener(ev, tocado, { passive: true });
  async function cargarTrazados(intento = 0) {
    const ok = await pintarTrazados(intento === 0);
    if (!ok) {
      avisoBreve(t('No se pudieron cargar los recorridos. Reintentando…'));
      setTimeout(() => cargarTrazados(intento + 1), esperaTrazados(intento));
    }
    if (intento === 0) await fuera.cargarTodasLasParadas();
  }

  // Las capas se construyen aparte y solo pasan al mapa y a `estado` cuando todo ha ido bien: un fallo a mitad (datos
  // raros) no deja líneas a medias, y el reintento no las duplica.
  async function pintarTrazados(primera) {
    try {
      const r = await fetch('/api/lineas');
      if (!r.ok) throw new Error(`HTTP ${r.status}`);
      const gj = await r.json();
      const porLinea = {}, capas = {}, paradas = {};
      for (const f of gj.features) (porLinea[f.properties.linea] ||= []).push(f);
      for (const [linea, feats] of Object.entries(porLinea)) {
        const c = color(linea);
        paradas[linea] = paradasDeFeatures(feats);
        capas[linea] = L.geoJSON({ type: 'FeatureCollection', features: feats }, {
          filter: (f) => f.properties.tipo !== 'parada',
          style: (f) => ({ color: c, weight: f.properties.principal ? 5 : 2, opacity: f.properties.principal ? 0.45 : 0.3,
            dashArray: f.properties.principal ? null : '4 6' }),
          onEachFeature: (f, layer) => {
            const p = f.properties;
            layer.bindTooltip(`L${esc(p.linea)} → ${esc(p.destino)}${p.principal ? '' : ' (variante)'}`, { sticky: true });
          },
        });
      }
      Object.values(estado.capasLinea).forEach((c) => c.remove());
      Object.assign(estado.paradasLinea, paradas);
      for (const [linea, c] of Object.entries(capas)) {
        estado.capasLinea[linea] = c;
        if (rutaVisible(linea)) c.addTo(mapa);
      }
      fuera.pintarParadas();
      // Con ubicación o con un enlace a una parada (?parada=), se respeta ese encuadre; un reintento tardío tampoco
      // mueve un mapa que la persona ya ha movido
      if (!estado.yo && !params.get('parada') && !estado.vistaRestaurada && (primera || !estado.mapaTocado)) ajustarVista();
      return true;
    } catch (e) { console.warn('Sin recorridos', e); return false; }
  }
  return { ajustarVista, cargarTrazados };
}
