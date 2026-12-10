/* Favoritas y «Tus líneas»: las líneas que guardas (con estrella, en este móvil), el chip del mapa que lleva a ellas,
   «Tus líneas» en la pestaña Líneas (sus dos sentidos, lo que falta y si se ven en el mapa) y compartirlas con un enlace
   sin cuentas. Lo que sale de la lista en el enlace y lo que entra al abrirlo son funciones puras. */
import { esc } from './util.js';
import { esBuho } from './buhos.js';
import { claveFav, colorLinea, textoMinutos, etiquetaSalida, textoDistancia, conUbicacion, paradaDe, tonoSentido, avisosDeLinea } from './salidas.js';

export const MAX_FAVORITAS = 12;
const PATRON_FAV = /^[\w.\-]+:[\w.\- ]+$/;
export const REFRESCO_FAV_MS = 30000;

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
  return [...favoritas, ...nuevas].slice(0, MAX_FAVORITAS);
}
export const enlaceDeFavoritas = (base, favoritas) => {
  const url = new URL(base);
  url.searchParams.set('favoritas', favoritas.map((f) => `${f.operador}:${f.linea}`).join(','));
  return url;
};

export function crearFavoritas({ estado, L, mapa, vl, lm, fuera }) {
  const $ = (s) => document.querySelector(s);
  const { lineasEnMapa, lineasMostradas, lineaFoco, favEnMapa, modoDe, esVista, esFavorita, cambiaronLineasMapa, quitarVista, pintarMias } = lm;
  const { pintar, pintarTrenes, abrirVista, abrirLinea, abrirParadaDe, pintarListaLineas } = fuera;
  const conUb = (f) => conUbicacion(f, estado.yo);
  const avisosLinea = (op, linea) => avisosDeLinea(estado.avisos, op, linea);

  function alternarFavoritaLinea(l) {
    vl.favoritas = esFavorita(l) ? vl.favoritas.filter((f) => f.clave !== claveFav(l))
      : [...vl.favoritas, { clave: claveFav(l), operador: l.operador, linea: l.linea, grupo: l.grupo, color: l.color,
        destinos: l.destinos || l.sentidos?.map((s) => s.destino) || [] }];
    localStorage.setItem('plataforma.favoritas', JSON.stringify(vl.favoritas));
    estado.ocultas.delete(claveFav(l));
    cambiaronLineasMapa();
    if (document.body.dataset.vista === 'lineas' && $('#vl-tus')) pintarTusLineas();
  }

  async function cargarFavoritas() {
    const ls = lineasEnMapa();           // todas: Líneas enseña los tiempos también de las que no están en el mapa
    if (!ls.length) { estado.fav = []; pintarFavoritas(); return; }
    const q = new URLSearchParams(ls.map((f) => ['l', `${f.operador}:${f.linea}`]));
    if (estado.yo) { q.set('lat', estado.yo.lat.toFixed(4)); q.set('lon', estado.yo.lon.toFixed(4)); }
    const yoPedido = estado.yo;
    try {
      const r = await fetch(`/api/plan/favoritas?${q}`);
      if (!r.ok) throw new Error(r.status);
      const fav = (await r.json()).favoritas;
      // Si mientras tanto llegó la ubicación o te moviste (>50 m), es de otro sitio: ya hay otra petición en camino.
      // Con el temblor normal del GPS (pocos metros) se acepta, o no se actualizaría nunca.
      const otroSitio = estado.yo && (!yoPedido || L.latLng(yoPedido.lat, yoPedido.lon).distanceTo([estado.yo.lat, estado.yo.lon]) > 50);
      if (otroSitio) return;
      estado.fav = fav;
    } catch { /* se queda lo último que llegó */ }
    pintarFavoritas();
  }

  // En el mapa ya no hay panel (comía mucho mapa): solo un chip con las líneas que se ven, que lleva a Líneas. Los
  // tiempos van en las marcas de tus paradas, y todo lo demás (sentidos, ver u ocultar, recorrido) en «Tus líneas».
  function pintarFavoritas() {
    const antes = [...estado.viajesCerca].join();
    estado.viajesCerca = new Set(favEnMapa().filter(conUb).flatMap((f) => f.sentidos.map((s) => s.proximas[0]?.viaje).filter(Boolean)));
    if ([...estado.viajesCerca].join() !== antes) { pintar(); pintarTrenes(); }
    const vistas = lineasMostradas();
    const chip = $('#chip-lineas');
    chip.hidden = !vistas.length;
    const foco = lineaFoco();
    const placas = vistas.slice(0, 4).map((l) => `<span class="placa-linea" style="--c:${colorLinea(l)}">${esc(l.linea)}</span>`).join('')
      + (vistas.length > 4 ? `<span class="chip-mas">+${vistas.length - 4}</span>` : '');
    // Con una línea elegida: su placa (abre la ficha) y ✕ para quitarla y volver a ver todo lo elegido arriba
    chip.innerHTML = foco
      ? `<button class="chip-cuerpo" aria-label="${t('Ficha de la línea {l}', { l: esc(foco.linea) })}">${placas}</button>
         <button class="chip-quitar" aria-label="${t('Quitar la {l}', { l: esc(foco.linea) })}">✕</button>`
      : `<button class="chip-cuerpo" aria-label="${t('Viendo en el mapa {lista}. Abrir tus líneas', { lista: vistas.map((l) => esc(l.linea)).join(', ') })}">${placas}<span class="chip-ir">${t('Tus líneas ›')}</span></button>`;
    if (vistas.length) {
      chip.querySelector('.chip-cuerpo').onclick = () => { abrirVista('lineas'); if (foco) abrirLinea(foco.operador, foco.linea); };
      chip.querySelector('.chip-quitar')?.addEventListener('click', () => quitarVista(foco));
    }
    $('#favoritas-mapa').hidden = true;
    if (document.body.dataset.vista === 'lineas' && $('#vl-tus')) pintarTusLineas();
    pintarMias();
  }

  // «Tus líneas» (pestaña Líneas): cada una con sus dos sentidos, lo que falta y si se ve en el mapa
  const textoSinMas = t('sin más hoy');
  function htmlTusLineas() {
    const todas = lineasEnMapa();
    if (!todas.length) return '';
    return `<div class="vl-titulo-fila"><h2 class="vl-titulo">${t('Tus líneas')}</h2><button class="boton-texto vl-compartir" id="vl-compartir">${t('Compartir')}</button></div>
      <div class="tus-lineas">${todas.map((l) => {
        const f = estado.fav.find((x) => claveFav(x) === claveFav(l));
        const enMapa = !estado.ocultas.has(claveFav(l));
        const completo = modoDe(l) === 'completo';
        const filas = !f ? `<p class="tl-nota">${t('Cargando…')}</p>` : f.sin_servicio ? `<p class="tl-nota">${esBuho(l) ? t('Solo madrugadas de fin de semana y festivos') : t('Hoy sin servicio')}</p>`
          : f.sentidos.map((s, k) => {
            const x = s.proximas[0];
            return `<button class="tl-sentido" data-clave="${esc(claveFav(l))}" data-k="${k}">
              <span class="tl-hacia"><i class="fav-tono" style="--t:${tonoSentido(colorLinea(l), k)}"></i>→ ${esc(s.destino)}</span>
              <b class="${x?.tiempo_real ? 'real' : 'prog'}">${x ? textoMinutos(x) : textoSinMas}${etiquetaSalida(x)}</b>
              <small>${esc(s.parada.nombre)}${s.parada.distancia_m != null ? ` · ${textoDistancia(s.parada.distancia_m)}` : ''}</small></button>`;
          }).join('');
        return `<article class="tl${enMapa ? '' : ' fuera'}">
          <div class="tl-cab"><button class="tl-ficha" data-operador="${esc(l.operador)}" data-linea="${esc(l.linea)}" aria-label="${t('Ficha de la línea {l}', { l: esc(l.linea) })}${avisosLinea(l.operador, l.linea).length ? `, ${t('con avisos')}` : ''}">
              <span class="placa-linea" style="--c:${colorLinea(l)}">${esc(l.linea)}</span>${avisosLinea(l.operador, l.linea).length
                ? `<span class="tl-aviso" title="${t('Hay avisos del operador')}" aria-hidden="true">!</span>` : ''}</button>
            <button class="tl-mapa" data-clave="${esc(claveFav(l))}" aria-pressed="${enMapa}">${enMapa ? t('En el mapa') : t('Oculta')}</button>
            <button class="tl-completo" data-clave="${esc(claveFav(l))}" aria-pressed="${completo}" title="${t('Recorrido completo, todas las paradas y autobuses')}">⤢</button>
            <button class="tl-quitar" data-clave="${esc(claveFav(l))}" aria-label="${t(esVista(l) ? 'Quitar la {l}' : 'Quitar de favoritas la {l}', { l: esc(l.linea) })}">${esVista(l) ? '×' : '★'}</button></div>
          <div class="tl-sentidos">${filas}</div></article>`;
      }).join('')}</div>`;
  }

  function pintarTusLineas() {
    const caja = $('#vl-tus');
    if (!caja) return;
    caja.innerHTML = htmlTusLineas();
    const linea = (clave) => lineasEnMapa().find((l) => claveFav(l) === clave);
    caja.querySelectorAll('.tl-ficha').forEach((b) => b.addEventListener('click', () => abrirLinea(b.dataset.operador, b.dataset.linea)));
    caja.querySelectorAll('.tl-mapa').forEach((b) => b.addEventListener('click', () => {
      estado.ocultas.has(b.dataset.clave) ? estado.ocultas.delete(b.dataset.clave) : estado.ocultas.add(b.dataset.clave);
      cambiaronLineasMapa();
    }));
    caja.querySelectorAll('.tl-completo').forEach((b) => b.addEventListener('click', () => {
      const c = b.dataset.clave;
      if (estado.modos[c] === 'completo') delete estado.modos[c]; else { estado.modos[c] = 'completo'; estado.ocultas.delete(c); }
      cambiaronLineasMapa();
    }));
    caja.querySelectorAll('.tl-quitar').forEach((b) => b.addEventListener('click', () => {
      const l = linea(b.dataset.clave);
      if (!l) return;
      if (esVista(l)) quitarVista(l); else alternarFavoritaLinea(l);
      if (!vl.detalle) pintarListaLineas();
    }));
    // Tocar un sentido: al mapa, en tu parada, con la línea a la vista
    caja.querySelectorAll('.tl-sentido').forEach((b) => b.addEventListener('click', () => {
      const f = estado.fav.find((x) => claveFav(x) === b.dataset.clave), s = f?.sentidos[b.dataset.k];
      if (!s) return;
      if (estado.ocultas.delete(b.dataset.clave)) cambiaronLineasMapa();
      abrirVista('mapa');
      mapa.flyTo([s.parada.lat, s.parada.lon], Math.max(mapa.getZoom(), 16), { duration: 0.6 });
      abrirParadaDe(paradaDe(f, s));
    }));
    $('#vl-compartir')?.addEventListener('click', compartirFavoritas);
  }

  /* ------------------------------------------------------------------ compartir favoritas con un enlace (sin cuentas) */
  function mostrarToast(texto) {
    const t = $('#toast');
    t.textContent = texto;
    t.hidden = false;
    clearTimeout(estado.toastTimer);
    estado.toastTimer = setTimeout(() => { t.hidden = true; }, 6000);
  }

  async function compartirFavoritas() {
    const url = enlaceDeFavoritas(location.origin + location.pathname, vl.favoritas);
    const texto = `${t('Mis líneas')}: ${vl.favoritas.map((f) => f.linea).join(', ')}`;
    try {
      if (navigator.share) await navigator.share({ title: t('Gipuzkoa en tiempo real'), text: texto, url: url.href });
      else { await navigator.clipboard.writeText(url.href); mostrarToast(t('Enlace copiado: ábrelo en el otro móvil para añadir tus favoritas.')); }
    } catch { prompt(t('Copia este enlace y ábrelo en el otro móvil:'), url.href); }
  }

  async function importarFavoritas() {
    const url = new URL(location);
    const valor = url.searchParams.get('favoritas');
    if (!valor) return;
    url.searchParams.delete('favoritas');
    history.replaceState(history.state, '', url);
    const pedidas = pedidasDelEnlace(valor, vl.favoritas);
    if (!pedidas.length) { mostrarToast(t('Esas favoritas ya las tenías.')); return; }
    let datos = [];
    try {
      const r = await fetch(`/api/plan/favoritas?${new URLSearchParams(pedidas.map((x) => ['l', x]))}`);
      if (r.ok) datos = (await r.json()).favoritas;
    } catch { /* se añaden sin destinos */ }
    vl.favoritas = favoritasConImportadas(vl.favoritas, pedidas, datos);
    localStorage.setItem('plataforma.favoritas', JSON.stringify(vl.favoritas));
    mostrarToast(tn(pedidas.length, 'Añadida 1 favorita.', 'Añadidas {n} favoritas.'));
    cargarFavoritas();
  }

  return { alternarFavoritaLinea, cargarFavoritas, pintarFavoritas, pintarTusLineas, importarFavoritas, mostrarToast };
}
