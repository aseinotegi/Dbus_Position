/* Pilas de paradas (PA2, #166): varias paradas tan juntas que en el mapa se tapan. Al tocar la marca de pila se abre la
   misma hoja (o ventana) que una parada, con una tarjeta por parada: su estrella y sus 2 próximas salidas; tocar la
   cabecera de una tarjeta abre la ficha individual. Cerca, Tus paradas, ?parada= y seguir nunca abren una pila. */
import { esc } from './util.js';
import { GRUPOS, GLIFO, ordenarPila } from './paradas.js';

export const htmlTarjetaPila = (p, i) => `<div class="parada-card cerca-tarjeta" data-i="${i}" data-id="${esc(p.id)}">
  <h3><button class="cerca-cab" data-i="${i}"><span class="muestra icono-parada g-${esc(p.grupo)} t-${esc(p.tipo || 'bus')}"><span class="ip">${GLIFO[p.tipo] || GLIFO.bus}</span></span>
    <span>${esc(p.tipo === 'tren' ? t('Estación {n}', { n: p.nombre }) : p.nombre)}<small class="nombre">${esc(t(GRUPOS[p.grupo]?.nombre || ''))}</small></span></button></h3>
  <ul class="llegadas" id="pila-salidas-${i}"><li class="sin-pasos">${t('Cargando…')}</li></ul></div>`;

// `lista` ya va ordenada (ordenarPila)
export const htmlPila = (lista) => `<div class="pila-lista"><h3 class="pila-titulo" tabindex="-1">${t('{n} paradas aquí', { n: lista.length })}</h3>
  <p class="pila-sub">${t('Toca una parada para ver todas sus salidas')}</p>${lista.map(htmlTarjetaPila).join('')}</div>`;

// Aquí una fila no sigue ningún bus (eso es de Cerca): lleva a la ficha de su parada, y así lo dice
export const sinViaje = (d) => ({ ...d, lineas: d.lineas.map((l) => ({ ...l, pasos: l.pasos.map((x) => ({ ...x, viaje: '' })) })) });

export function crearPilas({ paradas, tus, etiquetaSalida, htmlSalidas }) {
  // Las paradas de la pila, de delante hacia atrás, en una hoja con su título (el foco va a él)
  function abrir(lista, latlng, icono) {
    const orden = ordenarPila(lista);
    return paradas.abrirTarjeta(latlng, async () => htmlPila(orden), null, { zoomMin: 0, foco: icono, alMostrar: (raiz) => mostrar(raiz, orden, latlng) });
  }
  function mostrar(raiz, orden, latlng) {
    const abrirDe = (el) => paradas.abrirParadaDe(orden[el.closest('.cerca-tarjeta').dataset.i]);
    raiz.querySelectorAll('.cerca-cab').forEach((b) => b.addEventListener('click', () => abrirDe(b)));
    raiz.querySelectorAll('.cerca-tarjeta').forEach((el) => tus.ponerEstrella(el, orden[el.dataset.i]));
    raiz.querySelector('.pila-titulo')?.focus({ preventScroll: true });
    orden.forEach(async (p, i) => {
      const ul = raiz.querySelector(`#pila-salidas-${i}`);
      try {
        const d = sinViaje(await paradas.salidasDe(p));
        if (!ul?.isConnected) return;          // la hoja ya enseña otra cosa
        ul.innerHTML = htmlSalidas(d, etiquetaSalida, p.id);
        ul.querySelectorAll('.salida-fila').forEach((b) => b.addEventListener('click', () => abrirDe(b)));
      } catch { if (ul?.isConnected) ul.innerHTML = `<li class="sin-pasos">${t('Sin datos ahora')}</li>`; }
      if (ul?.isConnected) paradas.dejarVisible?.(latlng);      // las salidas hacen crecer la hoja: la marca no debe quedar debajo
    });
  }
  return { abrir };
}
