/* #545: la entrada de la G (index.html, #arranque) tapa la carga y no se suma a ella. Se va cuando están el fondo del mapa (mapa.js) y la
   primera lectura de los vehículos (app.js), nunca antes de MINIMO_MS desde que se abrió la página (no parpadea) y, como mucho, a los
   MAXIMO_MS aunque falte algo. El CSS la quita solo a los 6 s por si el JavaScript no llega. Sin `t()` ni Leaflet: se prueba en Node */
export const MINIMO_MS = 700;
export const MAXIMO_MS = 4500;
export const PARTES = ['fondo', 'datos'];
const SALIDA_MS = 700;           // lo que dura abrirse (estilo.css); después se quita del DOM

export function crearArranque({ doc = globalThis.document, ahora = () => globalThis.performance?.now?.() ?? 0, esperar = setTimeout, partes = PARTES } = {}) {
  const faltan = new Set(partes);
  let fuera = false;
  function quitar(motivo) {
    const el = doc?.getElementById?.('arranque');
    if (fuera || !el) return;
    fuera = true;
    el.classList?.add('fuera');
    if (el.dataset) el.dataset.motivo = motivo;
    globalThis.performance?.mark?.('garaiz:mapa-visible');
    esperar(() => el.remove?.(), SALIDA_MS);
  }
  const dentro = () => Math.max(0, MINIMO_MS - ahora());
  esperar(() => quitar('maximo'), Math.max(0, MAXIMO_MS - ahora()));
  return {
    listo(parte) {
      faltan.delete(parte);
      if (!faltan.size && !fuera) esperar(() => quitar('listo'), dentro());
    },
    get fuera() { return fuera; },
  };
}

let unico = null;
// Lo que llaman mapa.js y app.js: una sola entrada por página
export function avisarListo(parte) {
  unico ??= crearArranque();
  unico.listo(parte);
}
