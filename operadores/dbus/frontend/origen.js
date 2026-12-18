/* Origen único (#295): de dónde salen Cerca, las fichas, Tus líneas, «Desde» y el arranque del mapa. `origenActual` da
   - `gps`: tu posición, solo si es precisa (error ≤ PRECISION_MAX_M) o la de ?yo= (que hace de ubicación en la maqueta);
   - `lugar`: el elegido a mano o, con una posición imprecisa, la zona aproximada (`aproximada: true`);
   - `ninguno`: nada útil (`fuera: true` si la posición está fuera de Gipuzkoa).
   Un lugar nunca es «tú» (A9-1, #176): «cerca de Gros», sin «min a pie». Lo elegido a mano manda sobre el GPS (aunque sea
   preciso) hasta que la persona toque ⌖ o «Usar mi ubicación» (`modo`). El lugar y el modo se guardan solo en el móvil.
   Lo puro va arriba; `crearUbicacion` es lo único que escribe `estado.yo`, `estado.aprox`, el lugar y el modo. */
import { leerLS, distHaversine } from './util.js';
import { centrarEnVisible, pulsar } from './centrar.js';

export const PRECISION_MAX_M = 250;           // con más error la posición no es «tú»: el radio de Cerca es 1 km (decisión del director, 15/12/2026)
export const ESPERA_GPS_MS = 30000;          // ⌖ con un lugar que manda: plazo para que llegue una posición precisa (regla del estratega, #322)
export const PRECISA_VIGENTE_MS = 120000;     // una posición precisa reciente no la sustituye una imprecisa (el GPS va y viene en interior)
export const GIPUZKOA_LIMITES = [[42.9, -2.65], [43.45, -1.7]];      // = FONDO_ZONA de fondo.sh: lo que cubre el fondo
export const CLAVE_PUNTO = 'plataforma.cerca.punto', CLAVE_MODO = 'plataforma.origen.modo';
// #422: «activada una vez, activada siempre». «si» al llegar una posición de verdad; «no» con un «no» del sistema (error 1 o `denied`)
export const CLAVE_UBICACION = 'plataforma.ubicacion.activada';
export const NOMBRE_MAX = 80, ORIGENES_LUGAR = ['centro', 'busqueda', 'mapa', 'parada'];     // 'mapa' y 'parada': la chincheta (#349)
export const EVENTO_DONDE = 'garaiz:donde';  // «¿Dónde estás?»: abre el selector de lugar (lo escucha quien lo pinta)

export const enGipuzkoa = (lat, lon) => typeof lat === 'number' && typeof lon === 'number' && Number.isFinite(lat) && Number.isFinite(lon)
  && lat >= GIPUZKOA_LIMITES[0][0] && lat <= GIPUZKOA_LIMITES[1][0] && lon >= GIPUZKOA_LIMITES[0][1] && lon <= GIPUZKOA_LIMITES[1][1];
// Lo guardado en el móvil no se fía: solo vale con lat/lon finitos dentro de Gipuzkoa, nombre de 1 a 80 caracteres y un origen conocido
export function lugarValido(o) {
  if (!o || typeof o !== 'object' || !enGipuzkoa(o.lat, o.lon)) return null;
  if (typeof o.nombre !== 'string' || !o.nombre.trim() || o.nombre.length > NOMBRE_MAX || !ORIGENES_LUGAR.includes(o.origen)) return null;
  return { lat: o.lat, lon: o.lon, nombre: o.nombre, origen: o.origen };
}
// «Ubicación útil»: la precisa dentro de Gipuzkoa, o la de ?yo= (simulada). En `estado.yo` nunca entra una imprecisa
export const ubicacionUtil = (yo) => !!yo && (!!yo.simulada || enGipuzkoa(yo.lat, yo.lon));
export const esPrecisa = (precision) => typeof precision === 'number' && Number.isFinite(precision) && precision >= 0 && precision <= PRECISION_MAX_M;

// Qué se hace con una lectura del GPS ({lat, lon, precision} en metros): la precisa pasa a `yo` y borra la zona aproximada; la imprecisa
// queda como zona aproximada (`aprox`) y no toca un `yo` preciso de hace menos de PRECISA_VIGENTE_MS (ni el de ?yo=)
export function leerPosicion({ yo }, { lat, lon, precision }, ahora) {
  if (esPrecisa(precision)) return { yo: { lat, lon, simulada: false, precision, t: ahora }, aprox: null };
  // La precisa reciente se queda si la nueva no la contradice (cae dentro de su círculo de error); la edad se mide con la hora de cada lectura
  if (yo && (yo.simulada || (ahora - (yo.t ?? 0) < PRECISA_VIGENTE_MS && !(distHaversine([yo.lat, yo.lon], [lat, lon]) > precision)))) return { yo, aprox: null };
  return { yo: null, aprox: { lat, lon, precision: Number.isFinite(precision) ? Math.round(precision) : null } };
}

// El modo guardado: 'lugar' (lo elegido manda) o 'gps' (tocó ⌖ o «Usar mi ubicación»). Un lugar guardado antes de que existiera el modo se eligió a mano
export function leerModo(almacen, punto) {
  let m = null;
  try { m = almacen?.getItem(CLAVE_MODO); } catch { /* sin almacén */ }
  return m === 'lugar' || m === 'gps' ? m : (punto ? 'lugar' : null);
}
export const lugarManda = ({ punto, modo }) => !!punto && modo !== 'gps';
// La primera posición centra el mapa, salvo que ya esté encuadrado un tramo o mande un lugar elegido: moverlo dejaría la marca del lugar bajo la hoja
// #349: al arrancar se escucha el GPS si el permiso ya está concedido; si no, nadie pregunta hasta que la persona lo pida (⌖ o «Usar mi
// ubicación»). #422: quien ya la activó (`activada`) la tiene al abrir aunque el navegador diga `prompt` (Safari de iOS, en cada visita) o no
// tenga API de permisos (`null`); solo `denied` lo para
export const pedirAlArrancar = (permiso, activada = false) => permiso === 'granted' || (!!activada && permiso !== 'denied');
// ¿La activó? La marca de #422 o, de antes de ella, el modo «gps» guardado (solo lo pone tocar ⌖ o «Usar mi ubicación»), para que tras el
// despliegue no haya que volver a activarla. Con `?yo=` (punto de prueba) no cuenta lo de antes; un lugar elegido en el mapa es modo «lugar»
export function activadaAntes(almacen, { yo } = {}) {
  let marca = null, modo = null;
  try { marca = almacen?.getItem(CLAVE_UBICACION); modo = almacen?.getItem(CLAVE_MODO); } catch { /* sin almacén */ }
  return marca != null ? marca === JSON.stringify('si') : modo === 'gps' && !yo?.simulada;
}
export const centrarAlPrimerFix = ({ dentro, tramoEncuadrado, punto }) => !!dentro && !tramoEncuadrado && !punto;

export function origenActual({ yo, aprox, punto, modo }) {
  if (lugarManda({ punto, modo })) return { tipo: 'lugar', lat: punto.lat, lon: punto.lon, nombre: punto.nombre, origen: punto.origen };
  if (ubicacionUtil(yo)) return { tipo: 'gps', lat: yo.lat, lon: yo.lon, simulada: !!yo.simulada };
  if (aprox && enGipuzkoa(aprox.lat, aprox.lon)) {
    return { tipo: 'lugar', aproximada: true, lat: aprox.lat, lon: aprox.lon, precision: aprox.precision, nombre: 'Zona aproximada', origen: 'aprox' };
  }
  return { tipo: 'ninguno', fuera: !!(yo || aprox) };
}
// El de ahora, con lo que hay en `estado` (lo que usan Cerca, las fichas, Tus líneas y «Desde»)
export const origenDe = (estado) => origenActual({ yo: estado.yo, aprox: estado.aprox, punto: estado.puntoCerca, modo: estado.modoOrigen });
// Dos orígenes son «el mismo» para no repintar Cerca en cada lectura del GPS: cambia el tipo, la zona aproximada o el lugar
export const claveOrigen = (o) => (o.tipo === 'lugar' ? (o.aproximada ? 'aprox' : `lugar:${o.lat},${o.lon}`) : o.tipo === 'ninguno' && o.fuera ? 'fuera' : o.tipo);

// «±300 m», «±5 km» (espacio duro: la cifra no se separa de su unidad)
export const textoPrecision = (m) => (!Number.isFinite(m) ? '?' : m < 1000 ? `${Math.max(50, Math.round(m / 50) * 50)} m` : `${Math.round(m / 1000)} km`);

// Pide el selector «¿Dónde estás?» (`motivo`: 'afinar', 'cambiar', 'ficha'…). Quien lo pinta escucha EVENTO_DONDE en `window` y marca
// `detail.atendido = true`; devuelve si alguien lo atendió (sin selector, quien pide da otra salida: «Afinar» explica cómo afinar)
export function pedirDonde(motivo = '') {
  const E = globalThis.CustomEvent;
  if (typeof E !== 'function') return false;
  const detail = { motivo, atendido: false };
  globalThis.dispatchEvent?.(new E(EVENTO_DONDE, { detail }));
  return detail.atendido === true;
}

// El permiso de ubicación puede cambiar fuera de la app (ajustes del móvil o del navegador): se escucha `change` y, al volver a la
// app, se pregunta otra vez (`visibilitychange`; algunos navegadores no avisan con `change`). `alCambiar(estado, anterior)` solo
// cuando cambia ('granted' | 'denied' | 'prompt'). Sin API de permisos (Safari antiguo) no hace nada.
export function vigilarPermiso(alCambiar, { nav = globalThis.navigator, doc = globalThis.document } = {}) {
  let ultimo = null;
  const avisar = (s) => { if (s && s !== ultimo) { const antes = ultimo; ultimo = s; alCambiar(s, antes); } };
  const consultar = () => {
    try { return Promise.resolve(nav?.permissions?.query?.({ name: 'geolocation' })).then((st) => { if (st) avisar(st.state); return st; }, () => null); } catch { return Promise.resolve(null); }
  };
  consultar().then((st) => st?.addEventListener?.('change', () => avisar(st.state)));
  doc?.addEventListener?.('visibilitychange', () => { if (doc.visibilityState === 'visible') consultar(); });
  return { estado: () => ultimo, consultar };
}

/* La ubicación de la persona: la escucha del GPS desde el arranque, ⌖, el permiso y el lugar elegido. Avisa con `alCambiar()` cuando el origen
   puede haber cambiado (Cerca se rehace si hace falta), con `alPedir()` cuando empieza a buscarse y con `recargar()` cada `refrescoMs` tras ⌖ */
const hora = (pos) => (Number.isFinite(pos?.timestamp) ? pos.timestamp : Date.now());
export function crearUbicacion({ estado, L, mapa, avisoBreve, cargarFavoritas, refrescoMs, alCambiar: avisarCambio, alPedir, recargar }) {
  // La zona aproximada se dibuja en el mapa en todas las pestañas (como tu punto), no solo en Cerca: si ⌖ lleva el mapa a la zona, se ve el
  // círculo del error (#322, probador). Se repinta cada vez que el origen puede haber cambiado
  function pintarZona() {
    const o = origenDe(estado);
    estado.zonaAprox?.remove();
    estado.zonaAprox = o.aproximada ? L.circle([o.lat, o.lon], { radius: o.precision || 0, pane: 'lineaSel', interactive: false, className: 'zona-aprox',
      color: '#1b1d1f', weight: 2, dashArray: '6 6', fillOpacity: 0.06 }).addTo(mapa) : null;
  }
  const alCambiar = () => { pintarZona(); avisarCambio(); };
  const manda = () => lugarManda({ punto: estado.puntoCerca, modo: estado.modoOrigen });
  const geo = () => (navigator.geolocation && window.isSecureContext ? navigator.geolocation : null);
  if (!geo()) estado.ubicacion = 'no-disponible';
  // El lugar elegido sigue ahí al volver (también como «último lugar» tras tocar ⌖) y, con él, si manda sobre el GPS
  estado.puntoCerca = lugarValido(leerLS(CLAVE_PUNTO, null, localStorage));
  estado.modoOrigen = leerModo(localStorage, estado.puntoCerca);
  estado.aprox ??= null;
  const guardar = (k, v) => { try { if (v == null) localStorage.removeItem(k); else localStorage.setItem(k, v); } catch { /* sin almacén: vale mientras no se cierre la app */ } };
  const ponerModo = (m) => { estado.modoOrigen = m; guardar(CLAVE_MODO, m); };
  const recordarActivada = () => guardar(CLAVE_UBICACION, JSON.stringify('si'));
  const olvidarActivada = () => { estado.ubicacionRecordada = false; guardar(CLAVE_UBICACION, JSON.stringify('no')); };   // «no», y no borrar: el modo de antes no vuelve a contar
  /* ⌖ con un lugar que manda y sin posición precisa en Gipuzkoa es una pregunta con plazo: `estado.gpsPendienteHasta` (instante, medido con
     el reloj de recepción, no con `pos.timestamp`: `maximumAge` da lecturas de hasta 30 s). Se cumple con una posición precisa dentro de
     Gipuzkoa antes del plazo; muere con lo primero que pase de esto: elegir un lugar, abrir «¿Dónde estás?», «Usar mi ubicación», un «no»
     del navegador, un error de la propia petición de ⌖, el plazo o una recarga (no se guarda). Una sola función la apaga */
  estado.gpsPendienteHasta = null;
  function cancelarPendiente() { estado.gpsPendienteHasta = null; estado.avisarGps = false; }
  globalThis.addEventListener?.(EVENTO_DONDE, cancelarPendiente);
  function guardarLugar(l) {
    cancelarPendiente();
    estado.puntoCerca = l;
    guardar(CLAVE_PUNTO, JSON.stringify(l));
    ponerModo('lugar');
  }
  // ⌖ o «Usar mi ubicación»: vuelve el GPS y el lugar queda guardado como «último lugar». Devuelve si mandaba un lugar
  function usarGps() {
    cancelarPendiente();
    const mandaba = manda();
    ponerModo('gps');
    estado.eligiendo = false;
    if (mandaba) alCambiar();
    return mandaba;
  }

  // La única que escribe `estado.yo`: una posición precisa (de recibirPosicion) o la de ?yo= (simulada)
  function marcarYo(lat, lon, simulada, precision = null, cuando = Date.now()) {
    estado.yo = { lat, lon, simulada, precision, t: cuando };
    if (!simulada) estado.ubicacion = 'ok';
    // En el pane de las marcas con +1000: encima de las paradas sueltas y las pilas (0 y 600), debajo de los buses y trenes (+5000)
    // (#139: keyboard false, no es un botón que haga algo: sin nombre era un «botón» mudo para el lector)
    estado.yoMarker ||= L.marker([lat, lon], { zIndexOffset: 1000, keyboard: false,
      icon: L.divIcon({ className: 'yo-marca', html: '<div class="yo"></div>', iconSize: [22, 22] }) }).addTo(mapa);
    estado.yoMarker.setLatLng([lat, lon]).bindTooltip(t(simulada ? 'Ubicación elegida' : 'Estás aquí'));
    alCambiar();          // con un lugar que manda, Cerca no cambia: ofrece «Usar mi ubicación»
  }
  function quitarYo() {
    estado.yo = null;
    estado.yoMarker?.remove(); estado.yoMarker = null;
    clearInterval(estado.cercaTimer); estado.cercaTimer = null;
  }
  // Una lectura del GPS con su precisión en metros. Solo la precisa es «tú» (`estado.yo`); la imprecisa es la zona aproximada (`estado.aprox`)
  // y se sigue escuchando hasta que llegue una buena. Devuelve qué cambió, para que el mapa decida si se mueve
  function recibirPosicion(lat, lon, precision, cuando = Date.now()) {
    const antes = { yo: estado.yo, aprox: estado.aprox, gps: origenDe(estado).tipo === 'gps' };
    const r = leerPosicion(estado, { lat, lon, precision }, cuando);
    estado.aprox = r.aprox;
    if (r.aprox) estado.ubicacion = 'ok';
    // ⌖ pendiente: una precisa nueva lo cumple si llega a tiempo y dentro de Gipuzkoa; si no (vencido o fuera), el lugar sigue y muere.
    // Una imprecisa no lo toca: sigue hasta su plazo
    if (r.yo && r.yo !== estado.yo && estado.gpsPendienteHasta != null) {
      const cumple = Date.now() <= estado.gpsPendienteHasta && ubicacionUtil(r.yo);
      cancelarPendiente();
      if (cumple) { estado.avisarGps = true; ponerModo('gps'); }
    }
    if (r.yo && r.yo !== estado.yo) marcarYo(lat, lon, false, precision, cuando);
    else { if (!r.yo && estado.yo) quitarYo(); alCambiar(); }
    if (origenDe(estado).tipo === 'gps' && !antes.gps && estado.avisarGps) { estado.avisarGps = false; avisoBreve(t('Ahora usamos tu ubicación')); }
    return { precisa: !!r.yo && r.yo !== antes.yo, primeraPrecisa: !!r.yo && !antes.yo, primeraAprox: !!r.aprox && !antes.aprox && !antes.yo };
  }
  // Lo que dice el navegador al fallar: 1 = sin permiso (se van la ubicación y la zona aproximada); 2 y 3 = fallo temporal, solo si no hay posición
  // ⌖ mientras se busca tu posición (#391): ocupado y con un pulso, sin aviso visible; «Buscando tu ubicación…», solo para el lector (región
  // viva: aria-busy en un botón no se anuncia). Se suelta con cualquier respuesta del navegador (posición, error o sin geolocalización), o a los 20 s
  let soltarOcupado = null;
  const ocupado = (si) => {
    const doc = globalThis.document, b = doc?.querySelector?.('#btn-ubicacion'), oido = doc?.querySelector?.('#ubicacion-oido');
    clearTimeout(soltarOcupado);
    if (b) b.ariaBusy = si ? 'true' : null;
    if (oido) oido.textContent = si ? t('Buscando tu ubicación…') : '';
    if (si) soltarOcupado = setTimeout(() => ocupado(false), 20000);
  };
  function errorUbicacion(err) {
    ocupado(false);
    if (err.code === 1) {
      estado.ubicacion = 'denegada';
      olvidarActivada();
      cancelarPendiente();
      estado.aprox = null;
      if (estado.yo && !estado.yo.simulada) { quitarYo(); cargarFavoritas(); }
    } else if (!estado.yo && !estado.aprox) estado.ubicacion = 'fallo';
    else return;
    alCambiar();
  }

  function pedirUbicacion(centrar) {
    const sinUbicacion = (texto) => { ocupado(false); estado.ubicacion = 'no-disponible'; alPedir(); if (centrar) avisoBreve(texto); };
    if (!navigator.geolocation) return sinUbicacion(t('Este navegador no permite obtener la ubicación.'));
    if (!window.isSecureContext) return sinUbicacion(t('El navegador solo da la ubicación en páginas seguras (https).'));
    if (!estado.yo && !estado.aprox) { estado.ubicacion = 'pendiente'; alPedir(); }
    navigator.geolocation.getCurrentPosition((pos) => {
      ocupado(false);
      recordarActivada();
      if (centrar) document.querySelector('#aviso-breve').hidden = true;
      recibirPosicion(pos.coords.latitude, pos.coords.longitude, pos.coords.accuracy, hora(pos));
      if (estado.yo && !estado.yo.simulada) {
        clearInterval(estado.cercaTimer);
        estado.cercaTimer = setInterval(recargar, refrescoMs);
        if (centrar) irAMi();
      } else if (centrar && estado.aprox) {
        // Imprecisa: sin un lugar que mande, el mapa va a la zona (zoom de barrio, con su círculo); con un lugar, el mapa no se mueve de él.
        // El aviso solo informa: pedir «dinos dónde estás» sin dar la forma de hacerlo no vale (eso lo hace Cerca, con «Afinar»)
        if (!manda()) {
          // Que el círculo entero quepa (con ±5 km, zoom 13 solo enseñaba su borde); como mucho zoom 13, de barrio
          const zona = L.latLng(estado.aprox.lat, estado.aprox.lon).toBounds?.(2 * (estado.aprox.precision || 0));
          const z = zona && mapa.getBoundsZoom ? Math.min(13, mapa.getBoundsZoom(zona)) : 13;
          centrarEnVisible(mapa, [estado.aprox.lat, estado.aprox.lon], { zoom: z });
        }
        avisoBreve(t('Tu ubicación es aproximada (±{d}).', { d: textoPrecision(estado.aprox.precision) }));
      }
    }, (err) => {
      if (centrar) cancelarPendiente();          // el error de la petición de ⌖ cierra la pregunta (los de la escucha de fondo, no)
      errorUbicacion(err);
      // Un «no» (error 1) lo explica la nota con los pasos de ⌖ (centrar.js), venga de ⌖ o de «Usar mi ubicación» (#368, 2): no un aviso aparte
      if (centrar && err.code !== 1) avisoBreve(t('No se pudo obtener la ubicación. Vuelve a intentarlo en unos segundos.'));
    }, { enableHighAccuracy: true, timeout: 10000, maximumAge: 30000 });
  }
  // Tu punto en el centro de lo que se ve (sin la hoja ni la cabecera), a zoom de calle y con un pulso para encontrarlo
  // Si el mapa aún está en una animación de zoom (el encuadre de Cerca al llegar la posición), Leaflet ignoraría el centrado: se hace al acabar
  function irAMi() {
    if (!estado.yo) return;
    const ir = () => { centrarEnVisible(mapa, [estado.yo.lat, estado.yo.lon]); pulsar(estado.yoMarker?.getElement?.()?.querySelector('.yo')); };
    if (mapa._animatingZoom) mapa.once('zoomend', ir); else ir();
  }
  // ⌖ vuelve al GPS y te centra. Con una posición precisa en Gipuzkoa, el lugar deja de mandar al momento (queda como «último lugar»); sin
  // ella, la pide SIEMPRE (aunque antes se denegara: si ya se ha dado en los ajustes, funciona sin recargar) y, si manda un lugar, este sigue
  // mandando mientras la pregunta está pendiente (ESPERA_GPS_MS): un «no», un error o una de ±5 km no dejan Cerca vacía ni cambian el lugar
  function tocarUbicacion() {
    if (estado.yo?.simulada || (ubicacionUtil(estado.yo))) {
      const mandaba = usarGps();
      irAMi(); if (mandaba && !estado.yo.simulada) avisoBreve(t('Ahora usamos tu ubicación'));
      return;
    }
    estado.eligiendo = false;
    cancelarPendiente();
    if (manda()) estado.gpsPendienteHasta = Date.now() + ESPERA_GPS_MS;     // otro ⌖ reinicia el plazo
    else ponerModo('gps');                                                  // sin lugar que proteger, sin pregunta
    ocupado(true);
    if (['denegada', 'fallo', 'sin-pedir'].includes(estado.ubicacion) || vigilancia == null) reiniciarUbicacion();
    pedirUbicacion(true);
  }

  // Desde el arranque (el navegador solo la da en https o localhost). Se sigue escuchando aunque llegue imprecisa: en cuanto llega una precisa,
  // pasa a «tú» sin tocar nada. Con un lugar que manda, el mapa no se mueve; imprecisa, va a la zona a zoom de barrio
  let vigilancia = null, permiso = null;
  function seguirUbicacion() {
    if (!geo()) return;
    vigilancia = geo().watchPosition((pos) => {
      if (estado.yo?.simulada) return;                       // el punto de ?yo= manda
      ocupado(false);
      recordarActivada();
      const antes = estado.yo, r = recibirPosicion(pos.coords.latitude, pos.coords.longitude, pos.coords.accuracy, hora(pos));
      const p = r.precisa ? estado.yo : r.primeraAprox ? estado.aprox : null;
      const centrar = !!p && centrarAlPrimerFix({ dentro: enGipuzkoa(p.lat, p.lon), tramoEncuadrado: estado.tramoEncuadrado, punto: manda() });
      if (r.primeraAprox && centrar && !estado.mapaTocado) centrarEnVisible(mapa, [p.lat, p.lon], { zoom: 13, animar: false });
      if (!r.precisa) return;
      if (r.primeraPrecisa) { if (centrar) centrarEnVisible(mapa, [p.lat, p.lon], { zoom: 15, animar: false }); cargarFavoritas(); }
      else if (L.latLng(p.lat, p.lon).distanceTo([antes.lat, antes.lon]) > 50) cargarFavoritas();
    }, errorUbicacion, { enableHighAccuracy: true, maximumAge: 30000, timeout: 20000 });
    // El permiso cambia fuera de la app (ajustes): al darlo, se vuelve a escuchar sin recargar y, al llegar, «Ahora usamos tu ubicación»;
    // al quitarlo, como un «no» del navegador
    vigilar();
  }
  function vigilar() {
    permiso ||= vigilarPermiso((s, antes) => {
      if (s === 'granted' && ['denegada', 'fallo', 'sin-pedir'].includes(estado.ubicacion)) {
        estado.ubicacion = 'pendiente';
        estado.avisarGps = !manda();
        reiniciarUbicacion();
        alPedir();
      } else if (s === 'denied' && antes && estado.ubicacion !== 'denegada') errorUbicacion({ code: 1 });
    });
  }
  // Al arrancar: con el permiso concedido, la escucha de siempre; si no, «sin pedir» (o «denegada», si ya lo está) y se vigila el permiso
  async function arrancar() {
    if (!geo()) return;
    let p = null;
    try { p = (await navigator.permissions?.query?.({ name: 'geolocation' }))?.state ?? null; } catch { /* sin API de permisos */ }
    if (p === 'denied') olvidarActivada();
    if (pedirAlArrancar(p, activadaAntes(localStorage, estado))) { estado.ubicacionRecordada = p !== 'granted'; seguirUbicacion(); return; }
    if (estado.yo || estado.aprox) return;                 // ?yo= ya puso el punto
    estado.ubicacion = p === 'denied' ? 'denegada' : 'sin-pedir';
    vigilar();
    alCambiar();
    alPedir();
  }
  // Tras un «no» del navegador la escucha ya no sirve: se vuelve a empezar (al tocar ⌖ o al conceder el permiso)
  function reiniciarUbicacion() {
    if (vigilancia != null) geo()?.clearWatch?.(vigilancia);
    vigilancia = null;
    seguirUbicacion();
  }
  return { pedirUbicacion, irAMi, marcarYo, recibirPosicion, errorUbicacion, usarGps, guardarLugar, tocarUbicacion, seguirUbicacion, arrancar };
}
