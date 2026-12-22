/* Pestaña Cerca: pide la ubicación, elige las paradas más cercanas de los operadores activos (siempre por distancia),
   las lista con lo que falta en cada una y pone sus marcas numeradas en el mapa (el mismo número en la lista y en el
   mapa). La selección y el reparto son funciones puras. Lista, marcas y salidas se pintan por separado para que la
   hoja pueda recogerse al tocar fuera (#119) sin tocar esta lógica. */
import { esc, color, metros, distHaversine, varsPlaca, oido } from './util.js';
import { GRUPOS, GLIFO, agruparEstaciones } from './paradas.js';
import { htmlEsqueleto, resumirRonda, crearNotaFallo, falloDe, pasosVigentes, VIEJO_MS, esAprox, htmlAprox, oidoAprox } from './carga.js';
import { lugarValido, origenDe, claveOrigen, pedirDonde, crearUbicacion } from './origen.js';
import { pasosDeAqui } from './pasosubicacion.js';
import { EVENTO_AVISO_UBICACION } from './centrar.js';

// Paradas cercanas de TODOS los operadores que tienes activos (antes solo Dbus: en Irun proponía paradas a 9,8 km)
export const CERCA_RADIO_M = 1000, CERCA_MAX = 8, CERCA_MIN = 3;
// Selección pura: `todas` ya va por distancia (distancia_m). Siempre sale en orden de distancia; la más cercana de cada
// operador dentro del radio entra aunque haya más de `max` paradas más cerca (la estación a 340 m no queda fuera).
export function seleccionarCercanas(todas, radio, max, min) {
  const enRadio = todas.filter((p) => p.distancia_m <= radio);
  const primeras = Object.values(enRadio.reduce((a, p) => { a[p.grupo] ||= p; return a; }, {})).slice(0, max);
  const resto = enRadio.filter((p) => !primeras.includes(p)).slice(0, max - primeras.length);
  const elegidas = new Set([...primeras, ...resto]);
  const dentro = enRadio.filter((p) => elegidas.has(p));   // ya por distancia; en empate, el orden de entrada
  return dentro.length >= min ? { lista: dentro, dentro: true } : { lista: todas.slice(0, min), dentro: false };
}
// Las paradas de los operadores activos con su distancia a `yo` ({lat, lon}), de la más cercana a la más lejana
export function conDistancia(paradas, yo, activo, distancia = distHaversine) {
  return paradas.filter((p) => activo(p.grupo))
    .map((p) => ({ ...p, distancia_m: Math.round(distancia([yo.lat, yo.lon], [p.lat, p.lon])) }))
    .sort((x, y) => x.distancia_m - y.distancia_m);
}
export const minutosAPie = (m) => Math.max(1, Math.round(m / 80));

/* A9-1 (#176): Cerca desde un lugar elegido. El lugar NUNCA es la ubicación de la persona: va en `estado.puntoCerca`
   ({lat, lon, nombre, origen}) y no en `estado.yo`, para que ninguna pieza lo trate como «tú» (distancias, «a pie», ★…).
   De dónde sale Cerca lo decide `origenActual` (origen.js, #295): gps preciso, lugar (elegido o zona aproximada) o ninguno. */
export { GIPUZKOA_LIMITES, enGipuzkoa, ubicacionUtil } from './origen.js';
// Qué dice el panel según el estado de la ubicación (`pendiente | ok | denegada | fallo | no-disponible`); el reintento solo tras un error temporal.
// `fuera`: hay posición, pero fuera de Gipuzkoa
export function textoPanel({ ubicacion, fuera }) {
  if (fuera) return { clave: 'Estás fuera de Gipuzkoa. Elige un lugar para ver sus paradas.', reintento: false };
  if (ubicacion === 'sin-pedir') return { clave: '', reintento: false };      // #349: nadie ha preguntado aún; lo dice «Dinos dónde estás»
  const textos = {
    denegada: 'No tenemos permiso para usar tu ubicación. Para darlo, {pasos}. Mientras tanto, elige un lugar.',      // #446: con los pasos, el único aviso
    fallo: 'No hemos podido obtener tu ubicación. Vuelve a intentarlo o elige un lugar.',
    'no-disponible': 'Aquí no se puede obtener la ubicación. Elige un lugar.',
  }[ubicacion];
  return { clave: textos || 'Buscando tu ubicación…', reintento: ubicacion === 'fallo', sr: !textos };      // #391: buscando, solo para el lector
}
// Título de la hoja según el origen (#349: en el móvil no se ve; es el nombre de la lista para el lector) (`origenActual`): un lugar o la zona aproximada nunca dicen «de ti»
// Con ubicación real fuera de Gipuzkoa sí hay ubicación: el título no dice «Sin tu ubicación»
export function tituloCerca(o, n, ubicacion) {
  if (o.tipo === 'ninguno') {
    if (o.fuera) return { resumen: t('Fuera de Gipuzkoa, elige un lugar'), sub: '' };
    return { resumen: t(ubicacion === 'pendiente' ? 'Paradas cerca de ti' : 'Sin tu ubicación, elige un lugar'), sub: '' };
  }
  const [uno, varios] = o.aproximada ? ['1 parada cerca de tu zona aproximada', '{n} paradas cerca de tu zona aproximada']
    : o.tipo === 'lugar' ? ['1 parada cerca del lugar elegido', '{n} paradas cerca del lugar elegido'] : ['1 parada cerca de ti', '{n} paradas cerca de ti'];
  return { resumen: t(n === 1 ? uno : varios, { n }), sub: '' };
}
// Lo que se enseña del lugar: el centro del mapa y la zona aproximada salen en el idioma de ahora, aunque se guardaran en otro
export const nombreLugar = (l) => (l.origen === 'centro' ? t('Centro del mapa') : l.origen === 'aprox' ? t('Zona aproximada')
  : l.origen === 'mapa' ? t('Punto del mapa') : l.origen === 'parada' ? t('Junto a {parada}', { parada: l.nombre }) : l.nombre);
// «Cerca de …» de un lugar elegido (#349 C): la parada de la chincheta va sin «Junto a» («Cerca de Par Uno», nunca «Cerca de Junto a Par
// Uno»); el punto del mapa, con su frase propia (revisor de #361)
export const textoCercaDe = (l) => (l.origen === 'parada' ? t('Cerca de {sitio}', { sitio: l.nombre })
  : l.origen === 'mapa' ? t('Cerca del punto del mapa') : t('Cerca de {sitio}', { sitio: nombreLugar(l) }));
// #349: a cuánto está, compacto en la línea del nombre («240 m · 🚶 3 min» con un icono, no un emoji) y entero para el lector («a 240 m, 3 min
// a pie»). Desde un lugar no hay «a pie» (no vas a salir de ahí) y a menos de 30 m no se dice nada. Desde la zona aproximada
// (`deLugar === 'aprox'`, #368) ni metros: con ±5 km, «a 100 m» es falso
const PIE = '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="13.5" cy="4" r="2.2"/><path d="M12.5 8 10 15l3.5 3v4M10.5 15l-2.5 7M12.5 8l4 4M12.5 8 8.5 10.5V14"/></svg>';
export const htmlDistanciaCerca = (p, deLugar) => {
  if (deLugar === 'aprox' || (deLugar && p.distancia_m < 30)) return '';
  const lejos = oido('a {h}', esc(metros(p.distancia_m)));
  return `<span class="cerca-dist"><span class="sr">, </span>${lejos}${deLugar ? ''
    : `<span aria-hidden="true"> · </span>${PIE}${oido('{h} a pie', esc(t('{n} min', { n: minutosAPie(p.distancia_m) })))}`}</span>`;
};
// Lo que oye el lector en la cabecera de una parada (probador de #361: oía «D Boulevard 19 , Dbus , a 100 m1 min a pie»): una sola frase,
// sin la letra del icono, con una coma entre cada parte
export const etiquetaCabCerca = (p, deLugar) => {
  const nombre = p.tipo === 'tren' ? t('Estación {n}', { n: p.nombre }) : p.nombre;
  const lejos = p.distancia_m == null || deLugar === 'aprox' || (deLugar && p.distancia_m < 30) ? '' : t('a {h}', { h: metros(p.distancia_m) });
  const pie = !lejos || deLugar ? '' : t('{h} a pie', { h: t('{n} min', { n: minutosAPie(p.distancia_m) }) });
  return [nombre, t(GRUPOS[p.grupo]?.nombre || ''), lejos, pie].filter(Boolean).join(', ');
};
// Una letra por operador sobre el icono: dos trenes (Euskotren y Renfe) no se distinguen solo por el color
export const LETRA = { dbus: 'D', lurraldebus: 'L', euskotren: 'E', renfe: 'R', urbano: 'U' };

export const htmlTarjetaCerca = (p, i, deLugar = false) => `<div class="parada-card cerca-tarjeta" data-i="${i}" data-id="${esc(p.id)}">
      <h3><button class="cerca-cab" data-i="${i}" aria-label="${esc(etiquetaCabCerca(p, deLugar))}"><span class="cerca-num" aria-hidden="true">${i + 1}</span><span class="muestra icono-parada g-${esc(p.grupo)} t-${esc(p.tipo || 'bus')}"${LETRA[p.grupo] ? ` data-letra="${LETRA[p.grupo]}"` : ''} aria-hidden="true"><span class="ip">${GLIFO[p.tipo] || GLIFO.bus}</span></span>
        <span class="cerca-nombre"><span>${esc(p.tipo === 'tren' ? t('Estación {n}', { n: p.nombre }) : p.nombre)}</span><span class="sr">, ${esc(t(GRUPOS[p.grupo]?.nombre || ''))}</span>${htmlDistanciaCerca(p, deLugar)}</span></button></h3>
      <ul class="llegadas" id="cerca-salidas-${i}">${htmlEsqueleto(2)}</ul></div>`;

// Las 4 primeras salidas de una parada (lo que falta para cada línea, como en su tarjeta). Cada fila es un botón (mínimo
// 48 px, con «›»): al tocarla, seguir.js enseña ese viaje en el mapa. Lleva los datos del viaje (`data-*`), igual en Cerca y en Tus paradas.
// Cuándo pasa: los minutos que faltan o, en una fila vieja (`reloj`, de pasosVigentes), la hora de reloj
const cuandoFila = (x) => x.reloj || (x.pasando ? t('Pasando') : x.minutos < 1 ? t('ahora') : t('{n} min', { n: x.minutos }));
export const textoFila = (l, x) => `${l.linea} → ${l.destino}, ${cuandoFila(x)}`;
// `origen`: la vista a la que vuelve «seguir este bus» al cerrarse (vacío en Cerca, que ya vuelve con su hoja)
export const htmlSalidasCerca = (d, etiquetaSalida, parada = '', max = 4, vacio = t('Nada en las próximas 2 horas'), origen = '') => d.lineas.slice(0, max).map((l) => {
  const x = l.pasos[0];
  const c = l.color || (l.grupo === 'dbus' ? color(l.linea) : GRUPOS[l.grupo]?.color) || '#555';
  const ap = !x.reloj && !x.pasando && esAprox(l.grupo, x.tiempo_real, x.minutos);      // #537: Renfe lejos, «aprox.» (carga.js)
  const etiqueta = t(x.viaje ? 'Ver en el mapa, {fila}' : 'Abrir la parada, {fila}', { fila: oidoAprox(textoFila(l, x), ap) });
  return `<li class="salida" data-parada="${esc(l.parada || parada)}" data-grupo="${esc(l.grupo)}" data-linea="${esc(l.linea)}" data-operador="${esc(l.operador_id || '')}" data-destino="${esc(l.destino)}" data-viaje="${esc(x.viaje || '')}" data-origen="${esc(origen)}"
          data-hora="${esc(x.hora || '')}" data-minutos="${esc(x.minutos)}" data-pasando="${x.pasando ? 1 : 0}" data-posicion="${x.posicion ? 1 : 0}" data-color="${esc(c)}" style="${esc(varsPlaca(c))}">
          <button type="button" class="salida-fila" aria-label="${esc(etiqueta)}"><span class="num">${esc(l.linea)}</span>
          <span class="dest">${esc(l.destino)}</span><span class="min${x.tiempo_real ? '' : ' prog'}">${cuandoFila(x)}${ap ? htmlAprox() : ''}${etiquetaSalida(x)}</span><span class="chev" aria-hidden="true">›</span></button></li>`;
}).join('') || `<li class="sin-pasos">${vacio}</li>`;

// Cambia las filas de una parada por las nuevas sin dejar al teclado sin foco: vuelve a la misma fila (refrescar cada 20 s, o volver
// de seguir un bus, no debe mandar el foco al principio de la página)
export function ponerSalidas(ul, nuevo) {
  const a = document.activeElement, li = a && ul.contains?.(a) ? a.closest?.('li.salida') : null;
  const d = li?.dataset;
  ul.innerHTML = nuevo;
  if (d) [...ul.querySelectorAll('li.salida')].find((x) => x.dataset.parada === d.parada && x.dataset.linea === d.linea && x.dataset.destino === d.destino)?.querySelector('.salida-fila')?.focus?.();
}

export function crearCerca({ estado, tus, L, mapa, paradas, verGrupo, avisoBreve, cargarFavoritas, pintarLista, visible, etiquetaSalida, refrescoMs, alSalidas, abrirVista, hayFavoritos, recargarParadas }) {
  const $ = (s) => document.querySelector(s);
  const avisoCerca = (texto) => { $('#cerca-nota').textContent = texto; };
  const enCerca = () => document.body.dataset.vista === 'cerca';
  const enfocarNota = () => $('#cerca-nota').focus?.();        // tras algo que hace la persona: el foco va a lo que cambia (nunca en un cambio automático)
  const origen = () => origenDe(estado);
  // #446 (probador de #467): con el dedo el foco no pinta anillo y el toque parecía no hacer nada: el aviso se resalta ~1 s (sin animación con
  // «reducir movimiento», solo el resalte) y la hoja se desplaza hasta él si no se ve entero
  let resalte = null;
  function resaltarAviso(n) {
    const quieto = globalThis.matchMedia?.('(prefers-reduced-motion: reduce)').matches;
    n.classList.remove('resalte'); void n.offsetWidth; n.classList.add('resalte');
    n.scrollIntoView?.({ block: 'nearest', behavior: quieto ? 'auto' : 'smooth' });
    clearTimeout(resalte); resalte = setTimeout(() => n.classList.remove('resalte'), 1200);
  }
  // #446: sin permiso, el aviso de la hoja (con los pasos) es el único: si se ve, ⌖ no abre la nota encima (centrar.js) y el foco va a él
  // (visible: por encima de la barra de pestañas del móvil, que la taparía; en el ordenador la barra va arriba y cuenta el borde de la ventana)
  globalThis.addEventListener?.(EVENTO_AVISO_UBICACION, (e) => { const n = $('#cerca-nota'), r = n.getBoundingClientRect?.(), b = $('.barra-pestanas')?.getBoundingClientRect?.();
    const suelo = b && b.top > innerHeight / 2 ? b.top : innerHeight;
    if (enCerca() && estado.ubicacion === 'denegada' && origen().tipo === 'ninguno' && n.checkVisibility?.() && r && r.bottom <= suelo) { e.detail.atendido = true; enfocarNota(); resaltarAviso(n); } });
  const repintarHoja = () => pintarLista(estado.datos ? estado.datos.vehiculos.filter((v) => visible(v.linea)) : []);
  // Ubicación, lugar y modo (origen.js): Cerca solo pinta lo que dice el origen
  const ub = crearUbicacion({ estado, L, mapa, avisoBreve, cargarFavoritas, refrescoMs, alCambiar: () => alCambiarOrigen(),
    alPedir: () => repintarPanel(), recargar: () => cargarCercanas(false) });
  // #140: lo último que se supo de cada parada (no se vacía al fallar; con más de VIEJO_MS se pinta como viejo) y hasta cuándo pidió esperar el servidor
  const ultimas = new Map();
  // C1 (salidas.js): un dato viejo no dice «en directo», «con retraso» ni «adelantado»; sin etiqueta (la nota dice de cuándo es)
  const sinEtiqueta = () => '';
  const htmlViejas = (u, p) => htmlSalidasCerca(pasosVigentes(u.d, u.recibido, Date.now()), sinEtiqueta, p.id, 4, t('Sin datos ahora'));
  let esperarHasta = 0;
  const notaFallo = crearNotaFallo('cerca-fallo', () => reintentar(), '#cerca-nota');
  const reintentar = () => (estado.falloParadas && !estado.todas.length ? recargarParadas?.() : estado.cerca?.paradas && pintarSalidasCerca(estado.cerca.paradas, true));
  globalThis.addEventListener?.('online', () => { if (notaFallo.visible()) reintentar(); });     // vuelve la conexión: una sola petición

  // «Afinar» (zona aproximada): pide el selector «¿Dónde estás?». Lo crea este módulo porque el panel de la página aún no lo trae (#296 lo coloca)
  const afinar = $('#cerca-afinar') || (() => {
    const b = document.createElement('button');
    Object.assign(b, { type: 'button', id: 'cerca-afinar', className: 'boton-borde cerca-boton', hidden: true });
    $('#cerca-panel').prepend(b);
    return b;
  })();
  afinar.textContent = t('Afinar');
  // «Afinar» nunca convierte la posición aproximada en un lugar elegido (#322): pide «¿Dónde estás?» (el selector de #296) y, si nadie lo
  // atiende, explica cómo afinar. El centro del mapa no se ofrece como elección: lo escriben la app y la persona, y no se distinguen (tres
  // vueltas de revisión: cuaderno)
  const ayudaAfinar = $('#cerca-afinar-ayuda') || (() => {
    const p = document.createElement('p');
    Object.assign(p, { id: 'cerca-afinar-ayuda', className: 'nota-ayuda', tabIndex: -1, hidden: true });
    $('#cerca-panel').append(p);
    return p;
  })();
  ayudaAfinar.textContent = t('Para afinar, activa la ubicación precisa del móvil.');
  afinar.addEventListener('click', () => {
    if (pedirDonde('afinar')) return;
    ayudaAfinar.hidden = false;
    ayudaAfinar.focus?.();
  });

  // Sin origen, Cerca no tiene lista: un panel (el reintento y, si hay favoritos, «Ver tus favoritos»). Con la zona aproximada, «Afinar»
  function pintarVerFavoritos() {
    const o = origen(), panel = o.tipo === 'ninguno';
    $('#cerca-panel').hidden = !panel && !o.aproximada;
    afinar.hidden = !o.aproximada;
    if (!o.aproximada) ayudaAfinar.hidden = true;
    $('#cerca-ver-fav').hidden = !panel || !hayFavoritos();
  }
  $('#cerca-ver-fav').addEventListener('click', () => abrirVista('favoritos'));
  // «Acerca de los datos», una línea al final de Cerca: lleva a Información (los créditos del mapa tienen su «i» sobre el mapa)
  $('#cerca-acerca')?.addEventListener('click', () => abrirVista('info'));

  function pintarPanel() {
    estado.cerca = null;
    notaFallo.ocultar();
    estado.capaCerca.clearLayers();
    $('#cerca-lista').innerHTML = '';
    $('#cerca-nota').classList.remove('etiqueta', 'sr');
    $('#cerca-lista').ariaLabel = null;
    const o = origen(), x = textoPanel({ ubicacion: estado.ubicacion, fuera: o.fuera });
    $('#cerca-nota').classList.toggle('sr', !!x.sr);
    avisoCerca(t(x.clave, { pasos: pasosDeAqui() }));
    pintarVerFavoritos();
    estado.cercaTitulo = tituloCerca(o, 0, estado.ubicacion);
    repintarHoja();
  }
  // Un cambio de la ubicación mientras se ve el panel (o Cerca sin lista): se repinta sin mover el foco
  const repintarPanel = () => { if (enCerca() && origen().tipo === 'ninguno') pintarPanel(); };

  // El origen puede haber cambiado (llega o se va una posición, se elige un lugar, se toca ⌖): Cerca se rehace solo si es otro; si no, sus botones.
  // Fuera de Cerca, una lista de otro origen se tira (al volver se rehace)
  const avisarOrigen = () => { const E = globalThis.CustomEvent; if (typeof E === 'function') globalThis.dispatchEvent?.(new E('garaiz:origen')); };
  function alCambiarOrigen() {
    avisarOrigen();
    conservarFoco(() => {
      const o = origen(), otro = !estado.cerca || estado.cerca.clave !== claveOrigen(o);
      if (otro && o.tipo === 'gps') estado.eligiendo = false;        // ya eres «tú»: no hace falta elegir
      if (enCerca() && otro) cargarCercanas(true);
      else if (!enCerca() && estado.cerca && otro) { estado.cerca = null; estado.capaCerca.clearLayers(); }
      else pintarVerFavoritos();
    });
  }
  // Un cambio automático puede ocultar el botón que tenía el foco (el panel, «Usar mi ubicación»): el foco no se pierde en el body, va a la nota
  function conservarFoco(cambio) {
    const a = document.activeElement, dentro = !!a && a !== document.body && !!$('#panel-cerca').contains?.(a);
    cambio();
    if (dentro && a.closest?.('[hidden]')) enfocarNota();
  }

  // Con paradas, la nota no se ve (#349, #391): lo dice la lista; la nota lo repite solo al lector («Cerca de ti», «Cerca de Gros») y sigue
  // siendo adonde va el foco. Se ven solo la lista vacía y la zona aproximada (con su error, pide afinar: nunca parece «tú»)
  function notaCerca(lista, dentro, o) {
    const nota = $('#cerca-nota'), callada = !!lista.length;
    nota.classList.toggle('etiqueta', callada);
    nota.classList.toggle('sr', callada);
    const quien = o.tipo === 'lugar' ? textoCercaDe(o) : t(o.simulada ? 'Desde el punto elegido' : 'Cerca de ti');
    if (o.aproximada) { nota.classList.remove('etiqueta', 'sr'); return avisoCerca(t('Ubicación aproximada, paradas de tu zona')); }     // #368: sin metros; «Afinar», debajo
    avisoCerca(callada ? quien : t('No hay paradas de los operadores activos.'));
  }

  function pintarListaCerca(lista, deLugar) {
    $('#cerca-lista').innerHTML = lista.map((p, i) => htmlTarjetaCerca(p, i, deLugar)).join('');
    $('#cerca-lista').ariaLabel = estado.cercaTitulo?.resumen || null;      // #349: el título de la hoja, que en el móvil no se ve
    $('#cerca-lista').ariaBusy = String(lista.some((p) => !ultimas.has(p.id)));
    lista.forEach((p, i) => { const u = ultimas.get(p.id), ul = $(`#cerca-salidas-${i}`);      // lo que ya se sabía, en vez del esqueleto
      if (!u || !ul) return;
      const viejo = Date.now() - u.recibido > VIEJO_MS;
      ul.innerHTML = viejo ? htmlViejas(u, p) : htmlSalidasCerca(u.d, etiquetaSalida, p.id);
      ul.closest('.cerca-tarjeta')?.classList.toggle('viejo', viejo); });
    $('#cerca-lista').querySelectorAll('.cerca-cab').forEach((bt) => bt.addEventListener('click', () => paradas.abrirParadaDe(lista[bt.dataset.i])));
    $('#cerca-lista').querySelectorAll('.cerca-tarjeta').forEach((el) => tus.ponerEstrella(el, lista[el.dataset.i]));      // una guardada sale en su sitio, con la ★ llena
  }
  // Numeradas como en la lista, para saber cuál es cuál en el mapa
  function pintarMarcasCerca(lista, desde, o) {
    estado.capaCerca.clearLayers();
    const lim = L.latLngBounds([[desde.lat, desde.lng]]);
    // La zona aproximada (el círculo del error) la dibuja origen.js en todas las pestañas, no esta capa
    // El lugar elegido lleva su marca (un punto blanco con borde oscuro): nunca la de «tú» (.yo)
    if (o.tipo === 'lugar' && !o.aproximada) L.marker(desde, { pane: 'lineaSel', zIndexOffset: 2000, keyboard: false, icon: L.divIcon({ className: '', iconSize: [18, 18], html: `<div class="punto-elegido" title="${esc(t('Lugar elegido'))}"></div>` }) }).addTo(estado.capaCerca);
    lista.forEach((p, i) => {
      L.marker([p.lat, p.lon], { pane: 'lineaSel', zIndexOffset: 1500, keyboard: false, title: `${i + 1}. ${p.nombre}`,
        icon: L.divIcon({ className: 'cerca-marca', iconSize: [24, 24], iconAnchor: [12, 12], html: `<span>${i + 1}</span>` }) })
        .on('click', () => paradas.abrirParadaDe(p)).addTo(estado.capaCerca);
      lim.extend([p.lat, p.lon]);
    });
    return lim;
  }
  // Las salidas de cada una, en paralelo. Si una falla, se queda lo último que se supo (marcado como viejo) y la nota dice qué pasa y
  // de cuándo es; con un 429 o un 503 con Retry-After, el refresco solo espera lo pedido (`manual`: «Reintentar» no espera)
  async function pintarSalidasCerca(lista, manual = false) {
    const sinDatos = `<li class="sin-pasos">${t('Sin datos ahora')}</li>`;
    if (!manual && Date.now() < esperarHasta) {       // sin pedir: lo que no se sabía, «Sin datos ahora» (no un esqueleto que no acaba)
      lista.forEach((p, i) => { if (!ultimas.has(p.id) && $(`#cerca-salidas-${i}`)) $(`#cerca-salidas-${i}`).innerHTML = sinDatos; });
      $('#cerca-lista').ariaBusy = 'false';
      return;
    }
    const resultados = await Promise.all(lista.map(async (p, i) => {
      const ul = $(`#cerca-salidas-${i}`), antes = ultimas.get(p.id);
      let d;
      try { d = await paradas.salidasDe(p); } catch (e) {        // el try, solo en la petición: un fallo al pintar no es de red
        if (estado.cerca?.paradas !== lista || !ul) return {};
        if (!antes) ul.innerHTML = sinDatos;
        else { ponerSalidas(ul, htmlViejas(antes, p)); ul.closest('.cerca-tarjeta')?.classList.add('viejo'); }
        return { fallo: falloDe(e), recibido: antes?.recibido ?? null };
      }
      if (estado.cerca?.paradas !== lista || !ul) return {};
      ultimas.set(p.id, { d, recibido: Date.now() });
      ponerSalidas(ul, htmlSalidasCerca(d, etiquetaSalida, p.id));
      alSalidas?.(p.id, d);
      // Sin servicio: se queda en su sitio (el orden es siempre por distancia y el número coincide con el del mapa), atenuada
      const tarjeta = ul.closest('.cerca-tarjeta');
      tarjeta?.classList.remove('viejo');
      if (!d.lineas.length) tarjeta?.classList.add('sin-servicio');
      return {};
    }));
    if (estado.cerca?.paradas !== lista) return;
    $('#cerca-lista').ariaBusy = 'false';
    const r = resumirRonda(resultados, Date.now());
    esperarHasta = r?.fallo.espera ? Date.now() + r.fallo.espera * 1000 : 0;
    if (r) notaFallo.mostrar(r.fallo, r.haceS); else notaFallo.ocultar();
  }

  // Con Cerca abierta, lo que falta en cada parada se refresca solo (antes lo hacía «Tus paradas», que ya no está aquí): también
  // lo que sigues desde una fila. Si la ubicación se fijó con el botón ⌖, ya hay otro temporizador que repinta todo
  setInterval(() => { if (document.body.dataset.vista === 'cerca' && estado.cerca?.paradas && !estado.cercaTimer) pintarSalidasCerca(estado.cerca.paradas); }, refrescoMs);

  function cargarCercanas(encuadrar, opciones = {}) {
    const o = origen();
    if (o.tipo === 'ninguno') return pintarPanel();
    if (encuadrar !== false) cargarFavoritas();
    if (!estado.todas.length) {       // #140: esqueleto mientras llegan las paradas; si fallan, la nota con «Reintentar»
      $('#cerca-nota').classList.toggle('sr', !estado.falloParadas);      // #391: el esqueleto ya lo dice; el texto, para el lector
      avisoCerca(estado.falloParadas ? '' : t('Cargando las paradas…'));
      $('#cerca-lista').innerHTML = estado.falloParadas ? '' : htmlEsqueleto(3, 'div');
      $('#cerca-lista').ariaBusy = String(!estado.falloParadas);
      if (estado.falloParadas) notaFallo.mostrar(estado.falloParadas); else notaFallo.ocultar();
      return;
    }
    estado.estaciones ||= agruparEstaciones(estado.todas);
    const desde = L.latLng(o.lat, o.lon), deLugar = o.aproximada ? 'aprox' : o.tipo === 'lugar';
    const todas = conDistancia(estado.estaciones, o, verGrupo);
    const { lista, dentro } = seleccionarCercanas(todas, CERCA_RADIO_M, CERCA_MAX, CERCA_MIN);
    estado.cerca = { paradas: lista, origen: o.tipo, clave: claveOrigen(o) };
    estado.cercaTitulo = tituloCerca(o, lista.length, estado.ubicacion);
    pintarVerFavoritos();
    notaCerca(lista, dentro, o);
    pintarListaCerca(lista, deLugar);
    const lim = pintarMarcasCerca(lista, desde, o);
    // Con un viaje abierto («¿A dónde vas?»), el mapa sigue encuadrando el viaje
    if (encuadrar && lista.length && !estado.viaje) mapa.fitBounds(lim.pad(0.3), { paddingBottomRight: [70, 120], maxZoom: 17, ...opciones });
    repintarHoja();
    pintarSalidasCerca(lista);
  }

  // Las acciones de la persona llevan el foco a la nota, que dice qué ha pasado (los cambios automáticos no lo mueven)
  // `foco: false`: desde el panel de Origen (#349), donde el foco sigue en el panel y la lista se rehace detrás
  function elegirLugar(l, { foco = true } = {}) {
    const v = lugarValido(l);
    if (!v) return;
    ub.guardarLugar(v);
    estado.eligiendo = false;
    cargarCercanas(true, { animate: false });
    subirSobreLaHoja(v);
    avisarOrigen();
    if (foco) enfocarNota();
  }
  // En el móvil la hoja tapa la parte baja del mapa: el centro del mapa es el de la parte VISIBLE (entre la cabecera y la hoja), y tras pintar
  // la lista (que hace crecer la hoja) el mapa se desplaza, sin cambiar el zoom, hasta que la marca quede por encima de ella. Solo por acción de la persona.
  const MARGEN_MARCA = 40;
  const zonaVisible = () => {
    if (window.innerWidth >= 900 || !mapa.getContainer) return null;
    const m = mapa.getContainer().getBoundingClientRect(), cab = document.querySelector('.cabecera')?.getBoundingClientRect(), h = $('#hoja-buses').getBoundingClientRect();
    if (!h.height) return null;
    return { m, arriba: Math.max(0, (cab?.bottom ?? m.top) - m.top), abajo: h.top - m.top };
  };
  function subirSobreLaHoja(l) {
    const z = zonaVisible();
    if (!z) return;
    const p = mapa.latLngToContainerPoint([l.lat, l.lon]), alto = z.abajo - z.arriba;
    const objetivo = alto > 120 ? z.abajo - MARGEN_MARCA : z.arriba + alto / 2;
    if (p.y > objetivo) mapa.panBy([0, p.y - objetivo], { animate: false });
  }
  // Llegan (o fallan) las paradas de todos los operadores: Cerca deja el esqueleto sin esperar a otro cambio (#140)
  const alCambiarParadas = () => { if (enCerca() && origen().tipo !== 'ninguno' && !estado.cerca) cargarCercanas(!estado.mapaTocado); };
  return { ...ub, avisoCerca, cargarCercanas, pintarVerFavoritos, elegirLugar, alCambiarParadas, origen };
}
