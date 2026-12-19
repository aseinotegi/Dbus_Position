/* Pestaña Favoritos (#159): lo que guardas con la ★, en un solo sitio y sin ubicación: «Tus paradas» (lo que falta en cada
   una, en el orden en que las guardaste) y «Tus líneas» (sus dos sentidos y si se ven en el mapa). Aquí vive lo que decide
   qué se enseña (pestaña vacía, una de las dos listas vacía) y el aviso de una sola vez para quien ya tenía guardados. Las
   listas las pintan tusparadas.js y favoritas.js. */
import { esc } from './util.js';

export const CLAVE_VISTO = 'plataforma.favoritos.visto';

// Qué falta: todo (nada guardado), las paradas, las líneas o nada (hay de las dos)
export const casoVacio = (paradas, lineas) => (!paradas && !lineas ? 'todo' : !paradas ? 'paradas' : !lineas ? 'lineas' : null);
// El hueco de una lista vacía cuando la otra no lo está: su título y qué tocar para llenarla
export const htmlNotaVacia = (titulo, texto) => `<h2 class="vl-titulo" tabindex="-1">${esc(titulo)}</h2><p class="vl-nota">${esc(texto)}</p>`;
// Nada guardado: qué pasará aquí y dos salidas para llenarlo (Cerca para las paradas, Líneas para las líneas)
export const htmlVacioTodo = () => `<svg class="fav-vacio-estrella" viewBox="0 0 24 24" aria-hidden="true"><path d="M12 2.8l2.8 5.9 6.4.8-4.7 4.4 1.2 6.4L12 17.2l-5.7 3.1 1.2-6.4-4.7-4.4 6.4-.8z"/></svg>
  <h2 tabindex="-1">${esc(t('Aquí estarán tus paradas y tus líneas'))}</h2>
  <p>${esc(t('Pulsa la ★ de una parada o de una línea para tenerlas siempre a mano. Se guardan solo en este dispositivo.'))}</p>
  <div class="fav-vacio-botones"><button class="boton-verde" data-ir="cerca">${esc(t('Ver paradas cerca'))}</button>
    <button class="boton-borde" data-ir="lineas">${esc(t('Ver líneas'))}</button></div>`;
// Tras quitar con la ★: el foco a la fila que ocupa su lugar (o la anterior); si la lista se vació, al título que ocupa su sitio
// (el de su nota, o el del vacío total): una sección no acepta el foco y se iría al body
export function enfocarTrasQuitar(estrellas, indice, caja) {
  const sitio = estrellas[indice] || estrellas[indice - 1]
    || document.querySelector(`#${caja} h2[tabindex]`) || document.querySelector('#fav-vacio h2[tabindex]');
  sitio?.focus?.();
  return sitio;
}
// El aviso de una vez («tus paradas y líneas ahora están en Favoritos»): solo a quien ya tenía algo guardado y no lo ha visto
export const debeAvisar = (visto, paradas, lineas) => !visto && paradas + lineas > 0;

export function crearFavoritos({ vl, tus, favoritas, almacen = localStorage, abrirVista }) {
  const $ = (s) => document.querySelector(s);
  // Si el móvil no deja guardar que lo has visto (o leerlo), no se avisa: saldría en cada arranque
  const yaVisto = () => { try { return almacen.getItem(CLAVE_VISTO) === 'si'; } catch { return true; } };
  function marcarVisto() { try { almacen.setItem(CLAVE_VISTO, 'si'); return true; } catch { return false; } }

  // `solo` ('paradas' | 'lineas'): lo que ha cambiado, para no repintar la otra lista; `pedir: false`: sin volver a pedir salidas (quitar y deshacer)
  function pintar({ solo = null, pedir = true } = {}) {
    if (document.body.dataset.vista !== 'favoritos') return;
    const vacio = casoVacio(tus.lista().length, vl.favoritas.length) === 'todo';
    $('#fav-vacio').hidden = !vacio;
    $('#fav-paradas').hidden = vacio;
    $('#fav-lineas').hidden = vacio;
    if (vacio) {
      $('#fav-vacio').innerHTML = htmlVacioTodo();
      $('#fav-vacio').querySelectorAll('[data-ir]').forEach((b) => b.addEventListener('click', () => abrirVista(b.dataset.ir)));
    }
    if (solo !== 'lineas') tus.pintar(pedir);
    if (solo !== 'paradas') favoritas.pintarTusLineas();
  }
  // Al abrir la pestaña: se pinta y deja de hacer falta el aviso
  function alAbrir() { marcarVisto(); pintar(); }

  // Quien empieza sin nada guardado nunca lo verá (se anota igual: más tarde guardaría algo y se le avisaría de lo que nunca tuvo en otro sitio)
  // `aplazar`: hay otro aviso en camino (importar un enlace): ni se enseña ni se marca, saldrá en el próximo arranque
  function avisoUnico(aplazar = false) {
    if (aplazar) return false;
    const visto = yaVisto(), paradas = tus.lista().length, lineas = vl.favoritas.length;
    if (visto || !marcarVisto() || !debeAvisar(visto, paradas, lineas)) return false;
    favoritas.mostrarToast(t('Tus paradas y líneas guardadas están ahora en Favoritos'), { texto: t('Ver'), alPulsar: () => abrirVista('favoritos') });
    return true;
  }
  return { pintar, alAbrir, avisoUnico };
}
