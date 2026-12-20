/* Favoritas y «Tus líneas»: las líneas que guardas (con estrella, en este dispositivo), el chip del mapa que lleva a Favoritos,
   «Tus líneas» en la pestaña Favoritos (sus dos sentidos, lo que falta y si se ven en el mapa), «Viendo en el mapa» en
   Líneas (la línea que miras sin guardarla) y compartirlas con un enlace sin cuentas. Lo que sale de la lista en el enlace y lo que entra al abrirlo son funciones puras. */
import { esc } from './util.js';
import { esBuho } from './buhos.js';
import { htmlNotaVacia, enfocarTrasQuitar } from './favoritos.js';
import { claveFav, colorLinea, estiloPlaca, textoMinutos, etiquetaSalida, textoDistancia, conUbicacion, paradaDe, tonoSentido, avisosDeLinea, destinoDelSentido } from './salidas.js';
import { sentidosEnMapa } from './lineasmapa.js';
import { MARCA, baseCompartir } from './marca.js';

export const MAX_FAVORITAS = 12;
const PATRON_FAV = /^[\w.\-]+:[\w.\- ]+$/;
export const REFRESCO_FAV_MS = 30000;

// Lo que hay en el móvil puede venir de otra versión o estar roto: solo se aceptan líneas completas, sin repetir y en su orden.
// Sin tope al leer (el de 12 se aplica al añadir): lo guardado nunca se recorta ni se reescribe hasta que lo edites
export function lineasValidas(crudo) {
  if (!Array.isArray(crudo)) return [];
  const vistas = new Set();
  return crudo.filter((l) => l && typeof l.clave === 'string' && typeof l.operador === 'string' && typeof l.linea === 'string' && !vistas.has(l.clave) && vistas.add(l.clave));
}

// Las líneas pedidas en un enlace (`operador:linea,...`) que aún no tienes y son válidas: sin repetir, hasta 12
export function pedidasDelEnlace(valor, favoritas) {
  return [...new Set((valor || '').split(','))].filter((x) => x.length <= 100 && PATRON_FAV.test(x)).slice(0, MAX_FAVORITAS)
    .filter((x) => !favoritas.some((f) => f.clave === x.replace(':', '|')));
}
// Las favoritas nuevas con lo que respondió el servidor (`datos[i]`, que puede faltar: se añaden sin destinos); máximo 12 en total
export function favoritasConImportadas(favoritas, pedidas, datos) {
  const nuevas = pedidas.map((x, i) => {
    const [operador, linea] = x.split(':');
    const d = datos[i] || {};
    return { clave: `${operador}|${linea}`, operador, linea, grupo: d.grupo, color: d.color, destinos: (d.sentidos || []).map((s) => s.destino) };
  });
  return [...favoritas, ...nuevas.slice(0, huecoDeFavoritas(favoritas))];    // importar es añadir: nunca quita lo que ya tienes
}
// Cuántas más caben (0 si ya hay 12 o más guardadas)
export const huecoDeFavoritas = (favoritas) => Math.max(0, MAX_FAVORITAS - favoritas.length);
// La API admite hasta MAX_FAVORITAS líneas por petición: se piden en tandas
export function tandas(lista, n = MAX_FAVORITAS) {
  const r = [];
  for (let i = 0; i < lista.length; i += n) r.push(lista.slice(i, i + n));
  return r;
}
// Ordenar y deshacer (pestaña Favoritos, #160): funciones puras sobre cualquier lista (líneas o paradas); nunca tocan la original
export const TOASTS_MS = 8000;
// Mueve el elemento `i` un puesto (`delta` = -1 arriba, +1 abajo); en los extremos o con un índice fuera, la misma lista
export function moverElemento(lista, i, delta) {
  const j = i + delta;
  if (!Number.isInteger(i) || i < 0 || i >= lista.length || j < 0 || j >= lista.length) return lista;
  const nueva = [...lista];
  [nueva[i], nueva[j]] = [nueva[j], nueva[i]];
  return nueva;
}
// Quita el elemento `i` y recuerda cuál era y dónde estaba, para poder restaurarlo; fuera de rango, nada que deshacer
export function quitarElemento(lista, i) {
  if (!Number.isInteger(i) || i < 0 || i >= lista.length) return { lista, quitado: null };
  return { lista: lista.filter((_, k) => k !== i), quitado: { elemento: lista[i], indice: i } };
}
// Lo quitado vuelve a su posición (o al final si la lista es ahora más corta); si ya está (`mismo`), no se duplica
export function restaurarElemento(lista, quitado, mismo = (a, b) => a === b) {
  if (!quitado || lista.some((x) => mismo(x, quitado.elemento))) return lista;
  const nueva = [...lista];
  nueva.splice(Math.min(quitado.indice, nueva.length), 0, quitado.elemento);
  return nueva;
}
// Añadir una línea guardada: con el tope lleno no añade (la misma lista). Al leer lo guardado nunca se recorta: solo al añadir.
export const conLineaNueva = (lista, linea, max = MAX_FAVORITAS) => (lista.length >= max ? lista : [...lista, linea]);

export const enlaceDeFavoritas = (base, favoritas) => {
  const url = new URL(base);
  url.searchParams.set('favoritas', favoritas.map((f) => `${f.operador}:${f.linea}`).join(','));
  return url;
};

export function crearFavoritas({ estado, L, mapa, vl, lm, fuera }) {
  const $ = (s) => document.querySelector(s);
  const { lineasEnMapa, lineasMostradas, lineaFoco, favEnMapa, modoDe, esVista, esFavorita, cambiaronLineasMapa, quitarVista, pintarMias, ponerEnMapa, quitarDelMapa, quitarTodoDelMapa } = lm;
  const { pintar, pintarTrenes, abrirVista, abrirLinea, abrirParadaDe, repintarFavoritos } = fuera;
  const conUb = (f) => conUbicacion(f, estado.yo);
  const avisosLinea = (op, linea) => avisosDeLinea(estado.avisos, op, linea);

  // Escribe la lista de líneas; si el móvil no deja (Safari privado o sin espacio), no cambia nada y las estrellas dicen lo que hay
  function guardarLineas(nuevas) {
    try { localStorage.setItem('plataforma.favoritas', JSON.stringify(nuevas)); } catch {
      mostrarToast(t('No se pudo guardar la línea en este dispositivo'));
      return false;
    }
    return true;
  }
  // Guardar con la ★ no pone la línea en el mapa; quitarla, la saca. `alMapa`: el deshacer la devuelve solo si estaba
  function aplicarLineas(nuevas, l, alMapa = false) {
    vl.favoritas = nuevas;
    if (!nuevas.some((f) => f.clave === claveFav(l))) estado.enMapa.delete(claveFav(l));
    else if (alMapa) { estado.vistas = []; estado.enMapa.add(claveFav(l)); }
    cambiaronLineasMapa();
    pintarChip();                      // el chip del mapa, ya
    repintarFavoritos?.({ solo: 'lineas', pedir: false });
    if (document.body.dataset.vista === 'lineas' && $('#vl-viendo')) pintarViendo();
  }
  // Guarda o quita una línea. Devuelve si cambió: con 12 guardadas no añade (avisa) y si el móvil no deja escribir, queda lo que había
  function alternarFavoritaLinea(l) {
    const quitar = esFavorita(l);
    const nuevas = quitar ? vl.favoritas.filter((f) => f.clave !== claveFav(l))
      : conLineaNueva(vl.favoritas, { clave: claveFav(l), operador: l.operador, linea: l.linea, grupo: l.grupo, color: l.color,
        destinos: l.destinos || l.sentidos?.map((s) => s.destino) || [] });
    if (nuevas === vl.favoritas) { mostrarToast(t('Máximo {n} líneas guardadas', { n: MAX_FAVORITAS })); return false; }
    if (!guardarLineas(nuevas)) return false;
    aplicarLineas(nuevas, l);
    return true;
  }
  // La ★ de Favoritos quita la línea y deja deshacer (solo la última): vuelve a su posición, y al mapa solo si estaba en él
  function quitarFavoritaConDeshacer(l) {
    const { lista, quitado } = quitarElemento(vl.favoritas, vl.favoritas.findIndex((f) => f.clave === claveFav(l)));
    if (!quitado || !guardarLineas(lista)) return false;
    const estabaEnMapa = estado.enMapa.has(claveFav(l));
    aplicarLineas(lista, l);
    enfocarTrasQuitar([...document.querySelectorAll('#fav-lineas .tl-quitar')], quitado.indice, 'fav-lineas');
    mostrarToast(t('Línea quitada'), { texto: t('Deshacer'), alPulsar: () => {
      const nueva = restaurarElemento(vl.favoritas, quitado, (a, b) => a.clave === b.clave);
      if (nueva !== vl.favoritas && guardarLineas(nueva)) aplicarLineas(nueva, l, estabaEnMapa);
    } });
    return true;
  }

  async function cargarFavoritas() {
    const ls = lineasEnMapa();           // todas: Líneas enseña los tiempos también de las que no están en el mapa
    if (!ls.length) { estado.fav = []; pintarFavoritas(); fuera.alCargar?.(); return; }
    const yoPedido = estado.yo;
    // Cada tanda por su lado: si una falla, sus líneas se quedan con lo último que llegó y las demás se actualizan
    const grupos = tandas(ls);
    const partes = await Promise.allSettled(grupos.map(async (tanda) => {
      const q = new URLSearchParams(tanda.map((f) => ['l', `${f.operador}:${f.linea}`]));
      if (yoPedido) { q.set('lat', yoPedido.lat.toFixed(4)); q.set('lon', yoPedido.lon.toFixed(4)); }
      const r = await fetch(`/api/plan/favoritas?${q}`);
      if (!r.ok) throw new Error(r.status);
      return (await r.json()).favoritas;
    }));
    // Si mientras tanto llegó la ubicación o te moviste (>50 m), es de otro sitio: ya hay otra petición en camino.
    // Con el temblor normal del GPS (pocos metros) se acepta, o no se actualizaría nunca.
    const otroSitio = estado.yo && (!yoPedido || L.latLng(yoPedido.lat, yoPedido.lon).distanceTo([estado.yo.lat, estado.yo.lon]) > 50);
    if (otroSitio) return;
    if (partes.some((p) => p.status === 'fulfilled')) {
      estado.fav = partes.flatMap((p, i) => (p.status === 'fulfilled' ? p.value : estado.fav.filter((f) => grupos[i].some((l) => claveFav(l) === claveFav(f)))));
    }
    pintarFavoritas();
    fuera.alCargar?.();                // #208: la ficha de Líneas, con la misma respuesta que las burbujas
  }

  // «Tus líneas ›» del mapa: abre Favoritos con el título de las líneas arriba y el foco en él (con paradas guardadas quedaría fuera de vista)
  function irATusLineas() {
    abrirVista('favoritos');
    const titulo = $('#fav-lineas h2');
    titulo?.scrollIntoView?.({ block: 'start' });
    titulo?.focus?.({ preventScroll: true });
  }

  // En el mapa ya no hay panel (comía mucho mapa): solo un chip con las líneas que se ven, que lleva a Líneas. Los
  // tiempos van en las marcas de tus paradas, y todo lo demás (sentidos, ver u ocultar, recorrido) en «Tus líneas».
  // Los viajes que llegan a tus paradas (sus vehículos son los únicos de la línea en modo «cerca»). Con una parada abierta,
  // solo los de los sentidos de esa parada (#199). Se vuelve a llamar al abrir o cerrar una parada, sin pedir nada al servidor
  function recalcularCerca() {
    const antes = [...estado.viajesCerca].join();
    estado.viajesCerca = new Set(favEnMapa().filter(conUb).flatMap((f) => sentidosEnMapa(f, estado.paradaAbierta).map(({ s }) => s.proximas[0]?.viaje).filter(Boolean)));
    if ([...estado.viajesCerca].join() !== antes) { pintar(); pintarTrenes(); }
  }
  function pintarFavoritas() {
    recalcularCerca();
    pintarChip();
    $('#favoritas-mapa').hidden = true;
    if (document.body.dataset.vista === 'favoritos') pintarTusLineas();
    else if (document.body.dataset.vista === 'lineas' && $('#vl-viendo')) pintarViendo();
    pintarMias();
  }

  // El chip del mapa con las líneas que se ven. Aparte, para repintarlo en el acto cuando cambia lo que se ve (sin esperar al servidor)
  function pintarChip() {
    const vistas = lineasMostradas();
    const chip = $('#chip-lineas');
    if (!chip) return;
    chip.hidden = !vistas.length;
    const foco = lineaFoco();
    const placas = vistas.slice(0, 4).map((l) => `<span class="placa-linea" style="${esc(estiloPlaca(colorLinea(l)))}">${esc(l.linea)}</span>`).join('')
      + (vistas.length > 4 ? `<span class="chip-mas">+${vistas.length - 4}</span>` : '');
    // Con una línea elegida: su placa (abre la ficha) y ✕ para quitarla. Con favoritas a la vista: sus placas (abren Favoritos) y ✕ para quitarlas todas
    const lista = vistas.map((l) => esc(l.linea)).join(', ');
    chip.innerHTML = foco
      ? `<button class="chip-cuerpo" aria-label="${t('Ficha de la línea {l}', { l: esc(foco.linea) })}">${placas}</button>
         <button class="chip-quitar" aria-label="${t('Quitar la {l}', { l: esc(foco.linea) })}">✕</button>`
      : `<button class="chip-cuerpo" aria-label="${t('Viendo en el mapa {lista}. Abrir tus líneas', { lista })}">${placas}</button>
         <button class="chip-quitar" aria-label="${t('Quitar del mapa, {lista}', { lista })}">✕</button>`;
    if (vistas.length) {
      chip.querySelector('.chip-cuerpo').onclick = () => { if (foco) { abrirVista('lineas'); abrirLinea(foco.operador, foco.linea); } else irATusLineas(); };
      chip.querySelector('.chip-quitar').addEventListener('click', () => {
        if (foco) { quitarVista(foco); return; }
        quitarTodoDelMapa();
        pintarFavoritas();                                    // el chip se va ya, sin esperar a la respuesta del servidor
        mapa.getContainer().focus?.();                        // el chip desaparece: el foco va al mapa
        mostrarToast(t('El mapa vuelve a enseñarlo todo'));
      });
    }
  }

  // Cada línea con sus dos sentidos, lo que falta y si se ve en el mapa (Favoritos, y «Viendo en el mapa» en Líneas)
  const textoSinMas = t('sin más hoy');
  // «En el mapa» y «Recorrido completo», con texto y una casilla que se marca (#415): el ⤢ solo no se entendía
  const CASILLA = '<span class="tl-casilla" aria-hidden="true"></span>';
  function htmlTarjetaLinea(l) {
    const f = estado.fav.find((x) => claveFav(x) === claveFav(l));
    const enMapa = lineasMostradas().some((m) => claveFav(m) === claveFav(l));
    const completo = modoDe(l) === 'completo';
    const filas = !f ? `<p class="tl-nota">${t('Cargando…')}</p>` : f.sin_servicio ? `<p class="tl-nota">${esBuho(l) ? t('Solo madrugadas de fin de semana y festivos') : t('Hoy sin servicio')}</p>`
      : f.sentidos.map((s, k) => {
        const x = s.proximas[0];
        return `<button class="tl-sentido" data-clave="${esc(claveFav(l))}" data-k="${k}">
          <span class="tl-hacia"><i class="fav-tono" style="--t:${tonoSentido(colorLinea(l), k)}"></i>→ ${esc(destinoDelSentido(s))}</span>
          <b class="${x?.tiempo_real ? 'real' : 'prog'}">${x ? textoMinutos(x) : textoSinMas}${etiquetaSalida(x)}</b>
          <small>${esc(s.parada.nombre)}${s.parada.distancia_m != null ? ` · ${textoDistancia(s.parada.distancia_m)}` : ''}</small></button>`;
      }).join('');
    return `<article class="tl">
      <div class="tl-cab"><button class="tl-ficha" data-operador="${esc(l.operador)}" data-linea="${esc(l.linea)}" aria-label="${t('Ficha de la línea {l}', { l: esc(l.linea) })}${avisosLinea(l.operador, l.linea).length ? `, ${t('con avisos')}` : ''}">
          <span class="placa-linea" style="${esc(estiloPlaca(colorLinea(l)))}">${esc(l.linea)}</span>${avisosLinea(l.operador, l.linea).length
            ? `<span class="tl-aviso" title="${t('Hay avisos del operador')}" aria-hidden="true">!</span>` : ''}</button>
        <button class="tl-quitar${esVista(l) ? ' tl-vista' : ''}" data-clave="${esc(claveFav(l))}" aria-label="${t(esVista(l) ? 'Quitar la {l}' : 'Quitar de favoritas la {l}', { l: esc(l.linea) })}">${esVista(l) ? '×' : '★'}</button></div>
      <div class="tl-opciones"><button class="tl-mapa" data-clave="${esc(claveFav(l))}" aria-pressed="${enMapa}" aria-label="${t('Línea {l} en el mapa', { l: esc(l.linea) })}">${CASILLA}${t('En el mapa')}</button>
        <button class="tl-completo" data-clave="${esc(claveFav(l))}" aria-pressed="${completo}" aria-label="${t('Recorrido completo de la línea {l}', { l: esc(l.linea) })}">${CASILLA}${t('Recorrido completo')}</button></div>
      <div class="tl-sentidos">${filas}</div></article>`;
  }
  const htmlTusLineas = (lista) => (!lista.length ? '' : `<div class="vl-titulo-fila"><h2 class="vl-titulo" tabindex="-1">${t('Tus líneas')}</h2><button class="boton-texto vl-compartir" id="vl-compartir">${t('Compartir')}</button></div>
    <p class="vl-nota">${t('Marca «En el mapa» para ver solo esas líneas; sin ninguna, el mapa lo enseña todo. «Recorrido completo» añade todas sus paradas y autobuses.')}</p>
    <div class="tus-lineas">${lista.map(htmlTarjetaLinea).join('')}</div>`);
  const htmlViendo = (lista) => (!lista.length ? '' : `<h2 class="vl-titulo">${t('Viendo en el mapa')}</h2><div class="tus-lineas">${lista.map(htmlTarjetaLinea).join('')}</div>`);
  const viendo = () => estado.vistas.filter((l) => !esFavorita(l));      // la línea que miras sin guardarla

  // Repintar (cada refresco, cada cambio) no deja al teclado sin foco: vuelve al mismo botón de la misma línea
  function conFoco(caja, repintar) {
    const a = document.activeElement;
    const sel = a && caja.contains?.(a) ? (a.dataset.clave ? `.${a.classList[0]}[data-clave="${a.dataset.clave}"]${a.dataset.k ? `[data-k="${a.dataset.k}"]` : ''}` : a.dataset.linea ? `.${a.classList[0]}[data-linea="${a.dataset.linea}"]` : null) : null;
    repintar();
    if (sel) caja.querySelector(sel)?.focus?.();
  }

  // Favoritos: «Tus líneas» (solo las guardadas; sin ellas, la nota de «aún no tienes líneas» si sí tienes paradas)
  function pintarTusLineas() {
    const caja = $('#fav-lineas');
    if (!caja) return;
    conFoco(caja, () => {
      caja.innerHTML = vl.favoritas.length ? htmlTusLineas(vl.favoritas) : fuera.hayParadas?.() ? htmlNotaVacia(t('Tus líneas'), t('Pulsa la ★ en la ficha de una línea para tenerla aquí.')) : '';
      enlazar(caja);
      $('#vl-compartir')?.addEventListener('click', compartirFavoritas);
    });
  }
  // Líneas: «Viendo en el mapa», la línea abierta con «Ver en el mapa» si no es favorita (quitarla es dejar de verla)
  function pintarViendo() {
    const caja = $('#vl-viendo');
    if (!caja) return;
    conFoco(caja, () => { caja.innerHTML = htmlViendo(viendo()); enlazar(caja); });
  }

  function enlazar(caja) {
    const linea = (clave) => lineasEnMapa().find((l) => claveFav(l) === clave);
    caja.querySelectorAll('.tl-ficha').forEach((b) => b.addEventListener('click', () => { abrirVista('lineas'); abrirLinea(b.dataset.operador, b.dataset.linea); }));
    const seVe = (l) => lineasMostradas().some((m) => claveFav(m) === claveFav(l));
    caja.querySelectorAll('.tl-mapa').forEach((b) => b.addEventListener('click', () => {
      const l = linea(b.dataset.clave);
      if (l) (seVe(l) ? quitarDelMapa(l) : ponerEnMapa(l));
      pintarFavoritas();                       // el botón y el chip cambian ya, sin esperar a la respuesta del servidor
    }));
    // «Recorrido completo»: al activarlo, la línea se pone en el mapa; al desactivarlo, sigue en él
    caja.querySelectorAll('.tl-completo').forEach((b) => b.addEventListener('click', () => {
      const c = b.dataset.clave, l = linea(c);
      if (estado.modos[c] === 'completo') { delete estado.modos[c]; cambiaronLineasMapa(); }
      else { estado.modos[c] = 'completo'; if (!(l && ponerEnMapa(l))) cambiaronLineasMapa(); }
      pintarFavoritas();
    }));
    caja.querySelectorAll('.tl-quitar').forEach((b) => b.addEventListener('click', () => {
      const l = linea(b.dataset.clave);
      if (!l) return;
      if (esVista(l)) { quitarVista(l); pintarViendo(); } else quitarFavoritaConDeshacer(l);
    }));
    // Tocar un sentido: al mapa, en tu parada, con la línea a la vista
    caja.querySelectorAll('.tl-sentido').forEach((b) => b.addEventListener('click', () => {
      const f = estado.fav.find((x) => claveFav(x) === b.dataset.clave), s = f?.sentidos[b.dataset.k];
      if (!s) return;
      const l = linea(b.dataset.clave);
      if (l) { ponerEnMapa(l, { solo: true }); pintarChip(); }   // el chip cambia ya, sin esperar al servidor
      abrirVista('mapa');
      mapa.flyTo([s.parada.lat, s.parada.lon], Math.max(mapa.getZoom(), 16), { duration: 0.6 });
      abrirParadaDe(paradaDe(f, s));
    }));
  }

  /* ------------------------------------------------------------------ compartir favoritas con un enlace (sin cuentas) */
  // Sin `accion`, el aviso de siempre (arriba, 6 s). Con `accion` ({ texto, alPulsar }, p. ej. «Deshacer»), abajo sobre la
  // barra de pestañas y 8 s, con un botón; un aviso nuevo sustituye al anterior. Con el puntero encima o el foco dentro no se
  // cierra (WCAG 2.2.1): el plazo vuelve a contar al soltarlo.
  let duracion = 6000, encima = false;
  const conPausa = new WeakSet();
  function armarToast(caja) {
    clearTimeout(estado.toastTimer);
    if (!encima) estado.toastTimer = setTimeout(() => { caja.hidden = true; }, duracion);
  }
  function mostrarToast(texto, accion = null) {
    const caja = $('#toast');
    if (!conPausa.has(caja)) {
      conPausa.add(caja);
      ['pointerenter', 'focusin'].forEach((e) => caja.addEventListener(e, () => { encima = true; clearTimeout(estado.toastTimer); }));
      ['pointerleave', 'focusout'].forEach((e) => caja.addEventListener(e, () => { encima = false; if (!caja.hidden) armarToast(caja); }));
    }
    encima = false;
    caja.classList.toggle('toast-accion', !!accion);
    caja.textContent = '';
    const frase = document.createElement('span');
    frase.textContent = texto;
    caja.append(frase);
    if (accion) {
      const b = document.createElement('button');
      b.type = 'button';
      b.className = 'toast-boton';
      b.textContent = accion.texto;
      b.addEventListener('click', () => { caja.hidden = true; clearTimeout(estado.toastTimer); accion.alPulsar(); });
      caja.append(b);
    }
    caja.hidden = false;
    duracion = accion ? TOASTS_MS : 6000;
    armarToast(caja);
  }

  async function compartirFavoritas() {
    const url = enlaceDeFavoritas(baseCompartir(location), vl.favoritas);
    const texto = `${t('Mis líneas')} · ${vl.favoritas.map((f) => f.linea).join(', ')}`;
    try {
      if (navigator.share) await navigator.share({ title: MARCA.nombre, text: texto, url: url.href });
      else { await navigator.clipboard.writeText(url.href); mostrarToast(t('Enlace copiado. Ábrelo en el otro dispositivo para añadir tus favoritas.')); }
    } catch { prompt(t('Copia este enlace y ábrelo en el otro dispositivo.'), url.href); }
  }

  async function importarFavoritas() {
    const url = new URL(location);
    const valor = url.searchParams.get('favoritas');
    if (!valor) return;
    url.searchParams.delete('favoritas');
    history.replaceState(history.state, '', url);
    const nuevas = pedidasDelEnlace(valor, vl.favoritas);
    if (!nuevas.length) { mostrarToast(t('Esas favoritas ya las tenías.')); return; }
    const pedidas = nuevas.slice(0, huecoDeFavoritas(vl.favoritas));      // solo las que caben; de las demás se avisa
    if (!pedidas.length) { mostrarToast(t('Máximo {n} líneas guardadas', { n: MAX_FAVORITAS })); return; }
    let datos = [];
    try {
      const r = await fetch(`/api/plan/favoritas?${new URLSearchParams(pedidas.map((x) => ['l', x]))}`);
      if (r.ok) datos = (await r.json()).favoritas;
    } catch { /* se añaden sin destinos */ }
    const nuevasFav = favoritasConImportadas(vl.favoritas, pedidas, datos);
    try { localStorage.setItem('plataforma.favoritas', JSON.stringify(nuevasFav)); } catch {
      mostrarToast(t('No se pudo guardar la línea en este dispositivo'));
      return;
    }
    const anadidas = nuevasFav.length - vl.favoritas.length;
    vl.favoritas = nuevasFav;
    const sobran = nuevas.length - pedidas.length;
    mostrarToast(tn(anadidas, 'Añadida 1 favorita.', 'Añadidas {n} favoritas.') + (sobran > 0 ? ` ${tn(sobran, 'No cabe 1 más. Máximo {max} líneas.', 'No caben {n} más. Máximo {max} líneas.', { max: MAX_FAVORITAS })}` : ''));
    cargarFavoritas();
  }

  return { alternarFavoritaLinea, quitarFavoritaConDeshacer, cargarFavoritas, pintarFavoritas, recalcularCerca, pintarTusLineas, pintarViendo, importarFavoritas, mostrarToast };
}
