/* Pestaña Líneas: las líneas de los transportes que tengas activos por secciones (y las estaciones de dBizi), el buscador,
   «Viendo en el mapa» arriba y la ficha de cada línea: tus paradas más cercanas con lo que falta, avisos, paradas y horarios.
   Los avisos de los operadores se piden cada 10 min y se pintan donde haya una línea a la vista. */
import { esc } from './util.js';
import { GRUPOS } from './paradas.js';
import { claveFav, colorLinea, estiloPlaca, textoMinutos, etiquetaSalida, textoDistancia, htmlAvisosFicha, avisosDeLinea, apodoLinea, buscaApodo, destinoDelSentido, destinoCorto, conUbicacion, htmlFestivoEstimado } from './salidas.js';
import { hhmm } from './horarios.js';
import { DIAS_VENTANA, esBuho, fechaMadrid, repartirBuhos, textoProximo, textoSinServicioHoy } from './buhos.js';
import { pedirJson, falloDe, htmlEsqueleto, crearNotaFallo } from './carga.js';
import { crearCapaAtras } from './capa.js';

export const REFRESCO_AVISOS_MS = 600000;
// Los que tienen líneas (pestaña Líneas): la bici no
const GRUPOS_LINEAS = Object.keys(GRUPOS).filter((g) => g !== 'bici');
const ESTRELLA_LLENA = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 2.8l2.8 5.9 6.4.8-4.7 4.4 1.2 6.4L12 17.2l-5.7 3.1 1.2-6.4-4.7-4.4 6.4-.8z"/></svg>';
// Oculto desde el 7/12/2026 (decisión del usuario): junto al buscador de líneas confundía, y para ir a una calle ya
// está Google Maps. El código se conserva: para volver a enseñarlo, true (ver docs/oportunidades.md, 1t)
const MOSTRAR_ADONDE = false;

// `fuera`: bici (sus estaciones se cuentan y se abren desde el mapa), vistas y la pieza de favoritas
export function crearLineas({ estado, L, vl, lm, favoritas, horarios, verGrupo, fuera }) {
  const $ = (s) => document.querySelector(s);
  const { esFavorita, verLineaEnMapa } = lm;
  const { alternarFavoritaLinea, pintarViendo } = favoritas;
  const { htmlHorario, pintarHorario, activarHorario } = horarios;
  const { abrirVista, htmlEstacionesBici, hayEstacionesBici, cargarEstacionesBici, abrirEstacionBici } = fuera;
  const avisosLinea = (op, linea) => avisosDeLinea(estado.avisos, op, linea);

    estado.avisos = [];
    async function cargarAvisos() {
      try {
        const r = await fetch('/api/plan/avisos');
        if (!r.ok) return;
        estado.avisos = (await r.json()).avisos || [];
      } catch { return; }
      if (document.body.dataset.vista === 'lineas') { if (vl.detalle) pintarDetalle(); else if ($('#vl-viendo')) pintarViendo(); }
    }

  const gruposEnLineas = () => GRUPOS_LINEAS.filter(verGrupo);
  // #140: mientras carga, un esqueleto; si una sección falla, la nota dice si es la conexión o el servidor y ofrece «Reintentar»
  // (solo pide lo que falta: lo ya cargado se queda). Sin reintentos solos, salvo uno al volver la conexión
  let falloLineas = null;
  const notaFallo = crearNotaFallo('vl-fallo', () => cargarLineas(), '#vl-buscador');
  globalThis.addEventListener?.('online', () => { if (notaFallo.visible()) cargarLineas(); });
  async function cargarLineas() {
    vl.detalle = null;
    pintarCabezaLineas();
    const faltan = gruposEnLineas().filter((g) => !vl.listas[g]), cuerpo = $('#vl-cuerpo');
    if (faltan.length && !falloLineas) cuerpo.innerHTML = `<p class="sr">${t('Cargando líneas…')}</p><ul class="vl-lista">${htmlEsqueleto(6)}</ul>`;
    cuerpo.ariaBusy = String(faltan.length > 0);
    const fallos = [];
    await Promise.all(faltan.map(async (g) => {
      try { vl.listas[g] = (await pedirJson(`/api/plan/lineas?grupo=${encodeURIComponent(g)}&dias=${DIAS_VENTANA}`)).lineas; } catch (e) { fallos.push(falloDe(e)); }
    }));
    if (verGrupo('bici') && !hayEstacionesBici()) await cargarEstacionesBici();
    cuerpo.ariaBusy = 'false';
    falloLineas = fallos.length ? { ...fallos[0], espera: Math.max(0, ...fallos.map((f) => f.espera || 0)) || null } : null;
    if (document.body.dataset.vista === 'lineas' && !vl.detalle) pintarListaLineas();
  }

  function pintarCabezaLineas() {
    $('#vl-cabeza').innerHTML = `<label class="vl-buscar"><span class="sr">${t('Buscar línea')}</span>
        <input id="vl-buscador" type="search" placeholder="${t('Busca una línea o un destino')}" autocomplete="off" value="${esc(vl.filtro)}"></label>`;
    // Se puede buscar otra línea con una abierta: la búsqueda cierra la ficha
    $('#vl-buscador').addEventListener('input', (e) => { vl.filtro = e.target.value; vl.detalle = null; pintarListaLineas(); });
  }

  function filaLinea(l) {
    const destinos = (l.destinos || []).slice(0, 2).join(' ↔ ');
    const plano = (t) => (t || '').toLowerCase().replace(/[^a-z0-9ñ]/g, '');
    const nombre = l.nombre && !plano(destinos).includes(plano(l.nombre)) ? l.nombre : '';
    const apodo = apodoLinea(l);                    // texto pequeño: búho > apodo («Topo») > nombre; al buscar, «Euskotren · Topo»
    return `<li><button class="vl-linea" data-operador="${esc(l.operador)}" data-linea="${esc(l.linea)}">
        <span class="placa-linea" style="${esc(estiloPlaca(colorLinea(l)))}">${esc(l.linea)}</span>
        <span class="vl-texto"><b>${esc(destinos || l.nombre || t('Línea {l}', { l: l.linea }))}</b>${esBuho(l) && textoProximo(l, fechaMadrid()) ? `<small>${esc(textoProximo(l, fechaMadrid()))}</small>` : vl.filtro.trim() && GRUPOS[l.grupo] ? `<small>${esc([t(GRUPOS[l.grupo].nombre), apodo].filter(Boolean).join(' · '))}</small>` : apodo ? `<small>${esc(apodo)}</small>` : nombre && destinos ? `<small>${esc(nombre)}</small>` : ''}</span>
        <span class="vl-flecha" aria-hidden="true">›</span></button></li>`;
  }

  function pintarListaLineas() {
    if (falloLineas) notaFallo.mostrar(falloLineas); else notaFallo.ocultar();
    const q = vl.filtro.trim().toLowerCase();
    const coincide = (l) => !q || l.linea.toLowerCase().startsWith(q) || (l.nombre || '').toLowerCase().includes(q)
      || (l.destinos || []).some((d) => d.toLowerCase().includes(q)) || buscaApodo(l, q);
    const peso = (l) => (l.linea.toLowerCase() === q ? 0 : l.linea.toLowerCase().startsWith(q) ? 1 : 2);
    const grupos = gruposEnLineas();
    // Una sección por transporte activo, en el orden de GRUPOS (la bici, tras Dbus); al buscar, las líneas juntas
    const resultados = q ? grupos.flatMap((g) => { const r = repartirBuhos(vl.listas[g] || []); return [...r.normales, ...r.buhos]; }).filter(coincide).sort((a, b) => peso(a) - peso(b)) : [];
    const secciones = q
      ? (resultados.length ? `<h2 class="vl-titulo">${t('Resultados · {n}', { n: resultados.length })}</h2><ul class="vl-lista">${resultados.map(filaLinea).join('')}</ul>` : '')
        + (verGrupo('bici') ? htmlEstacionesBici(q) : '')
      : Object.keys(GRUPOS).filter(verGrupo).map((g) => {
        if (g === 'bici') return htmlEstacionesBici('');
        const { normales, buhos } = repartirBuhos(vl.listas[g] || []);
        // Sin respuesta no se sabe cuántas hay: el título, sin número (#140)
        const seccion = (l, nombre, vacio) => `<h2 class="vl-titulo">${esc(vl.listas[g] ? tn(l.length, '{g} · 1 línea', '{g} · {n} líneas', { g: nombre }) : nombre)}</h2>`
          + (l.length ? `<ul class="vl-lista">${l.map(filaLinea).join('')}</ul>` : vacio);
        return seccion(normales, t(GRUPOS[g].nombre), `<p class="vl-nota">${t('No se pudieron cargar.')}</p>`)
          + (buhos.length ? seccion(buhos, t('Búhos'), '') : ''); }).join('');
    const favs = vl.favoritas.filter(coincide);
    // «¿De dónde a dónde?» retirado (7/12/2026): duplicaba «¿A dónde vas?» (Google Maps), que se queda
    $('#vl-cuerpo').innerHTML = (!q ? `<section id="vl-viendo" aria-label="${t('Viendo en el mapa')}"></section>` : '') + (!q && MOSTRAR_ADONDE ? htmlADonde() : '')
      + (q && favs.length ? `<h2 class="vl-titulo">${t('Tus líneas')}</h2><ul class="vl-lista">${favs.map(filaLinea).join('')}</ul>` : '')
      + secciones
      + (q && !secciones ? `<p class="vl-nota">${t('Nada coincide.')}</p>` : '')
      + (!grupos.length && !verGrupo('bici') ? `<p class="vl-nota">${t('Elige arriba qué transportes ver.')}</p>` : '');
    $('#vl-cuerpo').querySelectorAll('.vl-linea[data-linea]').forEach((b) => b.addEventListener('click', () => abrirLinea(b.dataset.operador, b.dataset.linea)));
    $('#vl-cuerpo').querySelectorAll('.vl-bici').forEach((b) => b.addEventListener('click', () => { abrirVista('mapa'); abrirEstacionBici(b.dataset.bici); }));
    if (!q) pintarViendo();
    if (!q && MOSTRAR_ADONDE) iniciarADonde();
  }

  // No competimos con Google en itinerarios puerta a puerta: se abre Google Maps (la app en el móvil) con el viaje en
  // transporte público ya puesto. Sin clave ni coste; solo se envía lo que la persona escribe y su ubicación, al pulsar.
  function htmlADonde() {
    return `<form class="adonde" id="adonde" role="search" aria-label="${t('A dónde vas')}">
        <label class="sr" for="adonde-destino">${t('¿A dónde vas?')}</label>
        <input id="adonde-destino" type="search" autocomplete="off" placeholder="${t('¿A dónde vas? Calle, lugar…')}" value="${esc(localStorage.getItem('plataforma.adonde') || '')}">
        <button type="submit" class="adonde-ir" aria-label="${t('Ver cómo llegar en Google Maps')}">${t('Cómo llegar ↗')}</button>
      </form>
  `;
  }

  function iniciarADonde() {
    $('#adonde')?.addEventListener('submit', (e) => {
      e.preventDefault();
      const destino = $('#adonde-destino').value.trim();
      if (!destino) { $('#adonde-destino').focus(); return; }
      localStorage.setItem('plataforma.adonde', destino);
      // Sin ciudad, «calle Matía» podría ser de otro sitio: se añade Gipuzkoa si no se ha escrito
      const lugar = /gipuzkoa|guip[uú]zcoa|donostia|san sebasti/i.test(destino) ? destino : `${destino}, Gipuzkoa`;
      const q = new URLSearchParams({ api: '1', destination: lugar, travelmode: 'transit' });
      if (estado.yo) q.set('origin', `${estado.yo.lat.toFixed(4)},${estado.yo.lon.toFixed(4)}`);
      window.open(`https://www.google.com/maps/dir/?${q}`, '_blank', 'noopener');
    });
  }

  async function abrirLinea(operador, linea) {
    notaFallo.ocultar();
    // #391: mientras carga, el esqueleto; el texto, solo para el lector de pantalla
    $('#vl-cuerpo').innerHTML = `<p class="sr">${t('Cargando la línea…')}</p><ul class="vl-lista">${htmlEsqueleto(4)}</ul>`;
    try {
      const r = await fetch(`/api/plan/linea?operador=${encodeURIComponent(operador)}&linea=${encodeURIComponent(linea)}`);
      if (r.status === 404 && esBuho({ operador, linea })) {
        $('#vl-cuerpo').innerHTML = `<button class="vl-volver" id="vl-volver">${t('‹ Líneas')}</button><p class="vl-nota">${t('Esta línea no tiene servicio en los próximos días.')}</p>`;
        $('#vl-volver').onclick = () => { vl.detalle = null; pintarListaLineas(); };
        return;
      }
      if (r.status === 503) {
        $('#vl-cuerpo').innerHTML = `<button class="vl-volver" id="vl-volver">${t('‹ Líneas')}</button><p class="vl-nota">${t('Estamos preparando la línea. Vuelve a intentarlo en un momento.')}</p>`;
        $('#vl-volver').onclick = () => { vl.detalle = null; pintarListaLineas(); };
        return;
      }
      if (!r.ok) throw new Error(r.status);
      vl.detalle = await r.json();
      vl.sentido = 0;
      vl.dia = null; vl.dias = null; vl.paradaHorario = null;
      vl.cerca = null;
      vl.abierto = null;
    } catch { $('#vl-cuerpo').innerHTML = `<p class="vl-nota">${t('No se pudo cargar la línea.')}</p>`; return; }
    pintarDetalle();
    // Lo primero de la ficha: tu parada más cercana de esta línea y lo que falta
    if (await refrescarCerca(true)) $('#vl-cuerpo').scrollTop = 0;
  }

  // #208: «Cerca de ti» sigue viva. Se llama al abrir la ficha y tras cada vuelta de las favoritas (30 s, las burbujas del mapa).
  // Si la línea está entre ellas (y con tu ubicación, si la hay), se usa esa misma respuesta: la ficha y la burbuja dicen lo mismo;
  // si no, se pide la suya. Solo se cambia el bloque y solo si cambia: el resto de la ficha (foco, desplegables, scroll) no se toca.
  // Con la pestaña en otra vista no se pide nada (al volver a Líneas se refresca en el acto). Puede haber varias peticiones a la vez
  // (abrir, cada vuelta, llegar el GPS): cada llamada lleva su turno y una respuesta más vieja que la ya pintada se descarta, igual
  // que una pedida sin ubicación o desde otro sitio (>50 m) si ya la hay, como en las favoritas. Devuelve si repintó la ficha entera
  let turnoCerca = 0, pintadoCerca = 0, cercaPintado = '';
  const encaja = (f) => !!f && (f.sin_servicio || !estado.yo || conUbicacion(f, estado.yo));
  const lejos = (a, b) => Math.hypot((a.lat - b.lat) * 111320, (a.lon - b.lon) * 111320 * Math.cos(a.lat * Math.PI / 180)) > 50;
  async function refrescarCerca(alAbrir = false) {
    const d = vl.detalle;
    if (!d || (!alAbrir && (document.hidden || document.body.dataset.vista !== 'lineas'))) return false;
    const turno = ++turnoCerca;
    let f = (estado.fav || []).find((x) => claveFav(x) === claveFav(d));
    if (!encaja(f)) {
      const yoPedido = estado.yo;
      const q = new URLSearchParams([['l', `${d.operador}:${d.linea}`]]);
      if (yoPedido) { q.set('lat', yoPedido.lat.toFixed(4)); q.set('lon', yoPedido.lon.toFixed(4)); }
      try {
        const r = await fetch(`/api/plan/favoritas?${q}`);
        if (!r.ok) return false;                 // se queda lo último que llegó
        f = (await r.json()).favoritas[0];
      } catch { return false; }
      if (estado.yo && (!yoPedido || lejos(yoPedido, estado.yo))) return false;      // de otro sitio: ya hay otra en camino
    }
    if (vl.detalle !== d || !f || turno < pintadoCerca) return false;
    pintadoCerca = turno;
    vl.cerca = f;
    if (alAbrir) { pintarDetalle(); return true; }      // la primera vez, la ficha entera (como siempre)
    // Se compara con lo último pintado, no con un «antes» recalculado: con la ubicación recién llegada los dos salían iguales y el
    // bloque oculto (#391; antes, «Activa la ubicación…») no se enseñaba hasta reabrir la ficha
    const bloque = $('#vl-cuerpo .vl-cerca'), nuevo = htmlCercaDeTi(d);
    if (bloque && nuevo !== cercaPintado) { bloque.outerHTML = nuevo; cercaPintado = nuevo; }
    return false;
  }

  function htmlCercaDeTi(d) {
    const f = vl.cerca;
    // #391 (director): sin dato aún o sin ubicación, el bloque no se enseña (ni «Buscando…» ni «Activa la ubicación…»), pero queda en
    // la ficha, oculto, para que el refresco de 30 s lo encuentre y lo pinte en cuanto haya ubicación
    if (f?.sin_servicio) return `<div class="vl-cerca"><p class="vl-nota">${t('Hoy no tiene servicio.')}</p></div>`;
    if (!f || !estado.yo) return '<div class="vl-cerca" hidden></div>';
    // #199: el título es el destino del primer viaje (el de sus minutos); una salida que va a otro sitio lo dice a su lado
    // (la T1 en Lasarte: «→ Irun  14 min / 29 min → Hendaia»). Se compara el nombre corto, que es el que se pinta: «Amara - Ospitaleak
    // - Miramon» no es «otro sitio» que «Amara - Ospitaleak». Con otro destino, cada salida va en su línea y el destino puede partirse:
    // así no le quita el sitio al título (a 360 px, «Rotonda En Jaizubia (irun)» dejaba el título en 0 px)
    return `<div class="vl-cerca"><h2 class="vl-titulo">${t('Cerca de ti')}</h2><ul>${f.sentidos.map((s) => {
      const hacia = destinoDelSentido(s);
      const otro = (x) => (x.destino && destinoCorto(x.destino) !== destinoCorto(hacia) ? destinoCorto(x.destino) : '');
      const apiladas = s.proximas.some((x, k) => k && otro(x));
      return `<li>
        <span class="vl-texto"><b>→ ${esc(hacia)}</b><small>${esc(s.parada.nombre)} · ${textoDistancia(s.parada.distancia_m)}</small></span>
        <span class="vl-proximas${apiladas ? ' apiladas' : ''}">${s.proximas.length ? s.proximas.map((x, k) => `<span class="${x.tiempo_real ? 'real' : 'prog'}${k ? ' segunda' : ''}">${k && !apiladas ? '· ' : ''}${textoMinutos(x)}${k ? (otro(x) ? ` <small class="vl-otro">→ ${esc(otro(x))}</small>` : '') : etiquetaSalida(x)}</span>`).join('') : `<small>${t('sin más hoy')}</small>`}</span>
      </li>`; }).join('')}</ul></div>`;
  }

  // Búhos: cuándo circulan y, si hoy no, el próximo día (viene de la lista, que se pidió con `dias`)
  function htmlNotaBuho(d) {
    if (!esBuho(d)) return '';
    const l = (vl.listas[d.grupo] || []).find((x) => x.operador === d.operador && x.linea === d.linea);
    // Con la API nueva, la propia ficha dice de qué día es; con la antigua, el próximo día sale de la lista
    const proximo = textoSinServicioHoy(d) || (l ? textoProximo(l, fechaMadrid()) : '');
    return `<p class="vl-aviso-dia">${t('Solo madrugadas de fin de semana y festivos')}${proximo ? `<br>${esc(proximo)}` : ''}</p>`;
  }

  // Ficha de una línea: lo primero, tus paradas en los dos sentidos; paradas y horarios, plegados
  function pintarDetalle() {
    const d = vl.detalle, s = d.sentidos[vl.sentido];
    const fav = esFavorita(d);
    const hhmmAhora = hhmm(new Date());
    const sentidos = d.sentidos.length > 1 ? `<div class="vl-sentidos${d.sentidos.length > 2 ? ' muchos' : ''}" role="tablist" aria-label="${t('Sentido')}">${d.sentidos.map((x, i) =>
      `<button role="tab" class="vl-sentido" data-i="${i}" aria-selected="${i === vl.sentido}">${t('Hacia {d}', { d: esc(x.destino) })}</button>`).join('')}</div>` : '';
    $('#vl-cuerpo').innerHTML = `
      <button class="vl-volver" id="vl-volver">${t('‹ Líneas')}</button>
      <div class="vl-ficha">
        <span class="placa-linea grande" style="${esc(estiloPlaca(colorLinea(d)))}">${esc(d.linea)}</span>
        <div class="vl-texto"><b>${esc(d.nombre || s.destino)}</b><small>${esc([d.operador_nombre, apodoLinea(d)].filter(Boolean).join(' · '))}</small></div>
        <button class="vl-estrella" id="vl-fav" aria-pressed="${fav}" aria-label="${fav ? t('Quitar de favoritas') : t('Añadir a favoritas')}">${ESTRELLA_LLENA}</button>
      </div>
      ${htmlNotaBuho(d)}${d.servicio_hoy === false ? '' : htmlFestivoEstimado(d)}
      ${htmlAvisosFicha(avisosLinea(d.operador, d.linea))}
      <button class="boton-principal vl-mapa" id="vl-ver-mapa">${t('Ver en el mapa')}</button>
      <details class="vl-plegable" id="vl-paradas"${vl.abierto === 'paradas' ? ' open' : ''}><summary>${t('Todas las paradas y recorrido')}</summary>
        <button class="boton-borde vl-completo" id="vl-ver-completo">${t('Ver recorrido completo en el mapa')}</button>
        ${sentidos}
        <ol class="vl-paradas" style="--c:${colorLinea(d)}">${s.paradas.map((p, i) => `<li>
          <button class="vl-parada-ir" data-i="${i}" aria-label="${esc(t('Ver {p} en el mapa', { p: p.nombre }))}"><span class="vl-punto" aria-hidden="true"></span><span class="vl-parada">${esc(p.nombre)}</span></button>
          <span class="vl-proximas">${i === s.paradas.length - 1 ? `<small>${t('Final')}</small>` : p.proximas.length ? p.proximas.map((x, k) =>
            `<span class="${x.tiempo_real ? 'real' : 'prog'}${k ? ' segunda' : ''}">${k ? '· ' : ''}${textoMinutos(x)}</span>`).join('') : '<small>—</small>'}</span>
          <span class="vl-parada-flecha" aria-hidden="true">›</span>
        </li>`).join('')}</ol>
      </details>
      <details class="vl-plegable" id="vl-horarios"${vl.abierto === 'horarios' ? ' open' : ''}><summary>${t('Horarios')}</summary>
        ${sentidos}
        <div id="vl-horario-cuerpo">${htmlHorario(d, s, hhmmAhora)}</div>
      </details>
      ${(cercaPintado = htmlCercaDeTi(d))}
  `;
    $('#vl-volver').onclick = () => { vl.detalle = null; pintarListaLineas(); };
    $('#vl-fav').onclick = () => { alternarFavoritaLinea(d); pintarDetalle(); };
    $('#vl-ver-mapa').onclick = () => verLineaEnMapa(d, 'cerca');
    $('#vl-ver-completo').onclick = () => verLineaEnMapa(d, 'completo');
    ['paradas', 'horarios'].forEach((k) => $(`#vl-${k}`).addEventListener('toggle', (e) => {
      if (e.target.open) vl.abierto = k; else if (vl.abierto === k) vl.abierto = null;
      if (k === 'horarios' && e.target.open) pintarHorario();          // el horario se pide al abrirlo, no antes
    }));
    document.querySelectorAll('.vl-parada-ir').forEach((b) => b.addEventListener('click', () => verParadaEnMapa(d, Number(b.dataset.i))));
    document.querySelectorAll('.vl-sentido').forEach((b) => b.addEventListener('click', () => { vl.sentido = Number(b.dataset.i); vl.paradaHorario = null; pintarDetalle(); }));
    activarHorario();
  }

  // #391 E: una parada de «Todas las paradas» lleva al mapa con su ficha. Atrás (capa 'parada-linea', nunca history.back()) vuelve a
  // la ficha como estaba: desplegable, sentido, scroll y foco en ese botón. Cambiar de pestaña a mano descarta la vuelta
  let vuelta = null;
  const capaParada = crearCapaAtras('parada-linea', () => volverDeParada());
  document.querySelectorAll('.pestana-app').forEach((b) => b.addEventListener('click', () => { vuelta = null; capaParada.cerrar(); }));
  function verParadaEnMapa(d, i) {
    const p = d.sentidos[vl.sentido]?.paradas[i];
    if (!p) return;
    vuelta = { d, sentido: vl.sentido, i, scroll: $('#vl-cuerpo').scrollTop };
    capaParada.abrir();
    verLineaEnMapa(d, 'completo', { parada: p });
  }
  function volverDeParada() {
    const v = vuelta;
    vuelta = null;
    if (!v) return;
    abrirVista('lineas');
    const cuerpo = $('#vl-cuerpo');
    let b = cuerpo.querySelector(`.vl-parada-ir[data-i="${v.i}"]`);
    // La ficha se rehízo mientras tanto (otra línea, otro sentido, la lista): la de antes, con el desplegable abierto
    if (vl.detalle !== v.d || vl.sentido !== v.sentido || !b) {
      vl.detalle = v.d; vl.sentido = v.sentido; vl.abierto = 'paradas';
      pintarDetalle();
      b = cuerpo.querySelector(`.vl-parada-ir[data-i="${v.i}"]`);
    }
    cuerpo.scrollTop = v.scroll;
    b?.focus({ preventScroll: true });
  }

  // #400: al cambiar de idioma, la ficha o la lista en el idioma nuevo, con el mismo scroll (sin pedir nada). Mientras carga, nada:
  // la carga pinta con el idioma nuevo
  function repintar() {
    const cuerpo = $('#vl-cuerpo'), scroll = cuerpo.scrollTop;
    if ($('#vl-cabeza').innerHTML.trim()) pintarCabezaLineas();
    if (vl.detalle) pintarDetalle();
    else if (cuerpo.innerHTML.trim() && cuerpo.ariaBusy !== 'true') pintarListaLineas();
    cuerpo.scrollTop = scroll;
  }

  return { cargarLineas, abrirLinea, pintarListaLineas, cargarAvisos, refrescarCerca, repintar };
}
