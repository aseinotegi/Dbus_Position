/* Vías de tren: red única por operador, grafo y camino más corto. Funciones puras, sin Leaflet ni DOM (se prueban con
   Node). Los puntos son [lat, lon]; las distancias, las que daba Leaflet (haversine). */
import { distM, distHaversine } from './util.js';

// Cada línea y cada destino traen su trazado (la E1 tiene 8) y varias líneas comparten vía: pintados todos parecían
// muchas vías paralelas. Se unen en UNA red de vías por operador: se recorre cada trazado cada 25 m (el más largo
// primero) y solo se añade lo que no esté ya pintado a menos de ~60 m; los ramales se enganchan a la red sin huecos.
const VIA_PASO_M = 25, VIA_CELDA = 0.00025;          // ~28 m de latitud por celda; se miran también las vecinas
export function remuestrear(t, paso) {
  const salida = [t[0]];
  let resto = 0;
  for (let i = 1; i < t.length; i++) {
    const a = t[i - 1], b = t[i], d = distHaversine(a, b);
    let s = paso - resto;
    while (s <= d) { const f = s / d; salida.push([a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f]); s += paso; }
    resto = d - (s - paso);
  }
  salida.push(t[t.length - 1]);
  return salida;
}
export function redDeVias(trazados) {
  const ocupadas = new Set();
  const celda = (p) => [Math.floor(p[0] / VIA_CELDA), Math.floor(p[1] / VIA_CELDA)];
  const ocupada = (p) => { const [i, j] = celda(p); for (let a = -1; a <= 1; a++) for (let b = -1; b <= 1; b++) if (ocupadas.has(`${i + a},${j + b}`)) return true; return false; };
  const largo = (t) => t.reduce((s, p, i) => (i ? s + distHaversine(t[i - 1], p) : 0), 0);
  const lineas = [];
  for (const t of [...trazados].filter((x) => x?.length > 1).sort((x, y) => largo(y) - largo(x))) {
    const pts = remuestrear(t, VIA_PASO_M);
    let tramo = [], anterior = null;
    for (const p of pts) {
      if (ocupada(p)) {
        if (tramo.length) { tramo.push(p); if (tramo.length > 1) lineas.push(tramo); tramo = []; }   // hasta la red
      } else {
        if (!tramo.length && anterior) tramo.push(anterior);                                         // desde la red
        tramo.push(p);
      }
      anterior = p;
    }
    if (tramo.length > 1) lineas.push(tramo);
    pts.forEach((p) => { const [i, j] = celda(p); ocupadas.add(`${i},${j}`); });
  }
  return lineas;
}

// OpenStreetMap dibuja cada vía física: la doble vía salía como dos líneas. Por operador se funden las que van a
// pocos metros (como los trazados antes, con redDeVias) y queda una sola línea; aparte, las de túnel (discontinuas).
// {grupo: {superficie: [[lat, lon]…]…, tuneles: …}}
export function fundirVias(capa, grupos) {
  const vias = {};
  for (const g of grupos) {
    const de = (tunel) => capa.features.filter((f) => f.properties.grupo === g && f.properties.tunel === tunel)
      .map((f) => f.geometry.coordinates.map(([lon, lat]) => [lat, lon]));
    vias[g] = { superficie: redDeVias(de(false)), tuneles: redDeVias(de(true)) };
  }
  return vias;
}
// La vía fundida de cada operador como grafo (nodos cada ~25 m; los extremos de cada línea se enganchan a la más
// cercana a menos de ENGANCHE_M: así los ramales y los túneles se unen a la red) para recorrerla de un punto a otro.
const VIAS_CELDA = 0.0005, ENGANCHE_M = 120, CERCA_VIA_M = 150;   // 120 m: con 45 quedaban cortes en estaciones (16 de 23 trenes con camino; con 120, 23)
const celdaVia = (p) => `${Math.floor(p[0] / VIAS_CELDA)},${Math.floor(p[1] / VIAS_CELDA)}`;
export function grafoVias(lineas, enganche = ENGANCHE_M) {
  const nodos = [], linea = [], ady = [], celdas = new Map();
  const cercanos = (p, radio, fuera) => {
    const [ci, cj] = celdaVia(p).split(',').map(Number), salida = [];
    // celdas de 0,0005°: ~55 m de latitud, pero en longitud se encogen con cos(lat) (~40 m en Gipuzkoa)
    const celdaM = VIAS_CELDA * 111320, ra = Math.ceil(radio / celdaM), rb = Math.ceil(radio / (celdaM * Math.cos(p[0] * Math.PI / 180)));
    for (let a = -ra; a <= ra; a++) for (let b = -rb; b <= rb; b++) for (const i of celdas.get(`${ci + a},${cj + b}`) || []) {
      if (linea[i] === fuera) continue;
      const d = distM(p, nodos[i]);
      if (d <= radio) salida.push([d, i]);
    }
    return salida.sort((x, y) => x[0] - y[0]);
  };
  const unir = (a, b) => { const d = distM(nodos[a], nodos[b]); ady[a].push([b, d]); ady[b].push([a, d]); };
  const extremos = [];
  lineas.forEach((l, n) => {
    let previo = -1;
    l.forEach((p, k) => {
      const i = nodos.length;
      nodos.push(p); linea.push(n); ady.push([]);
      const c = celdaVia(p);
      (celdas.get(c) || celdas.set(c, []).get(c)).push(i);
      if (previo >= 0) unir(previo, i);
      if (k === 0 || k === l.length - 1) extremos.push(i);
      previo = i;
    });
  });
  for (const i of extremos) { const [m] = cercanos(nodos[i], enganche, linea[i]); if (m) unir(i, m[1]); }
  return { nodos, ady, linea, cercanos, cercano: (p) => cercanos(p, CERCA_VIA_M, -1)[0]?.[1] };
}
// El punto de la vía dibujada más cercano a `p` (proyección sobre sus tramos de ~25 m; nunca sobre los enganches, que
// no se dibujan), o null si queda a más de `radio`. #219: la posición estimada va sobre el trazado GTFS y la vía que se
// ve es la de OpenStreetMap; se separan hasta ~200 m (Añorga–Errekalde, Intxaurrondo–Herrera, túneles nuevos).
export const PEGAR_VIA_M = 250;
export function pegarAVia(grafo, p, radio = PEGAR_VIA_M) {
  const { nodos, linea } = grafo, k = Math.cos(p[0] * Math.PI / 180) * 111320, kl = 111320;
  let mejor = null;
  const probar = (a, b) => {
    const ax = (nodos[a][1] - p[1]) * k, ay = (nodos[a][0] - p[0]) * kl, dx = (nodos[b][1] - nodos[a][1]) * k, dy = (nodos[b][0] - nodos[a][0]) * kl;
    const l = dx * dx + dy * dy, f = l ? Math.max(0, Math.min(1, -(ax * dx + ay * dy) / l)) : 0;
    const d = Math.hypot(ax + f * dx, ay + f * dy);
    if (d <= radio && (!mejor || d < mejor.d)) mejor = { d, punto: [nodos[a][0] + f * (nodos[b][0] - nodos[a][0]), nodos[a][1] + f * (nodos[b][1] - nodos[a][1])] };
  };
  for (const [, i] of grafo.cercanos(p, radio + 2 * VIA_PASO_M, -1)) {
    if (linea[i + 1] === linea[i]) probar(i, i + 1);
    if (i > 0 && linea[i - 1] === linea[i]) probar(i - 1, i);
  }
  return mejor && mejor.punto;
}
// Dónde se dibuja un tren y su tramo hasta la próxima estación: sobre la vía que se ve. Lejos de toda vía (más de
// PEGAR_VIA_M), en su posición y sin tramo: no se inventa una vía que no está. {punto, tramo|null}
export function trenEnVia(grafo, t) {
  const propio = [t.lat, t.lon], punto = pegarAVia(grafo, propio);
  if (!punto) return { punto: propio, tramo: null };
  const hs = t.hacia_siguiente;
  const c = hs?.length > 1 ? caminoPorVia(grafo, punto, hs[hs.length - 1]) : null;
  if (!c || c.length < 2) return { punto, tramo: null };
  if (distM(punto, c[1]) < distM(c[0], c[1])) c.shift();          // el nodo más cercano quedaba detrás del tren
  return { punto, tramo: [punto, ...c] };
}
// Camino más corto por la vía (Dijkstra con montículo), o null si no hay o se aleja demasiado
export function caminoPorVia(grafo, desde, hasta) {
  const a = grafo.cercano(desde), b = grafo.cercano(hasta);
  if (a == null || b == null) return null;
  const tope = 3 * distM(grafo.nodos[a], grafo.nodos[b]) + 2000;
  const dist = new Map([[a, 0]]), previo = new Map(), monton = [[0, a]];
  const sacar = () => {
    const raiz = monton[0], ultimo = monton.pop();
    if (monton.length) { monton[0] = ultimo; let i = 0; for (;;) { const l = 2 * i + 1, r = l + 1; let m = i;
      if (l < monton.length && monton[l][0] < monton[m][0]) m = l; if (r < monton.length && monton[r][0] < monton[m][0]) m = r;
      if (m === i) break; [monton[i], monton[m]] = [monton[m], monton[i]]; i = m; } }
    return raiz;
  };
  const meter = (x) => { monton.push(x); let i = monton.length - 1;
    while (i) { const p = (i - 1) >> 1; if (monton[p][0] <= monton[i][0]) break; [monton[p], monton[i]] = [monton[i], monton[p]]; i = p; } };
  while (monton.length) {
    const [d, u] = sacar();
    if (u === b) break;
    if (d > (dist.get(u) ?? Infinity) || d > tope) continue;
    for (const [v, w] of grafo.ady[u]) {
      const nd = d + w;
      if (nd < (dist.get(v) ?? Infinity)) { dist.set(v, nd); previo.set(v, u); meter([nd, v]); }
    }
  }
  if (!dist.has(b)) return null;
  const camino = [];
  for (let u = b; u !== undefined; u = previo.get(u)) camino.push(grafo.nodos[u]);
  return camino.reverse();
}
