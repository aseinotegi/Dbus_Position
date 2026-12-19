/* Información e idioma: cuarta pestaña de la barra (también desde los créditos); «ES ▾» en la cabecera, y la fila de idiomas
   en la bienvenida e Información, cambian el idioma. `traducirPagina`, `cambiarIdioma` e `idioma` los publica i18n.js (script clásico, cargado antes). */
import { aplicarMarca } from './marca.js';

export function iniciarInformacion({ abrirVista }) {
  const $ = (s) => document.querySelector(s);
  traducirPagina();
  aplicarMarca(document, t);
  $('#info-volver').onclick = () => abrirVista('mapa');
  // Texto grande: se guarda en el móvil y se aplica antes de pintar (la clase va en <html> y la pone i18n.js al cargar)
  $('#texto-grande').setAttribute('aria-pressed', String(document.documentElement.classList.contains('grande')));
  $('#texto-grande').addEventListener('click', () => {
    const grande = document.documentElement.classList.toggle('grande');
    localStorage.setItem('plataforma.textoGrande', grande ? 'si' : 'no');
    $('#texto-grande').setAttribute('aria-pressed', String(grande));
  });
  // Idioma: «ES ▾» en la cabecera (menú) y una fila visible en la bienvenida e Información. Elegir guarda y recarga.
  const boton = $('#btn-idioma'), menu = $('#menu-idioma');
  // El idioma vigente: al arrancar y al cambiarlo, que ya no recarga (#400)
  const marcarIdioma = () => {
    $('#idioma-codigo').textContent = idioma.toUpperCase();
    boton.setAttribute('aria-label', `Hizkuntza / Idioma / Language: ${IDIOMAS[idioma]}`);
    document.querySelectorAll('button[data-idioma]').forEach((b) => (b.dataset.idioma === idioma ? b.setAttribute('aria-current', 'true') : b.removeAttribute?.('aria-current')));
  };
  marcarIdioma();
  document.querySelectorAll('button[data-idioma]').forEach((b) => b.addEventListener('click', () => { cambiarIdioma(b.dataset.idioma); if (!menu.hidden) cerrar(true); }));
  globalThis.addEventListener?.('garaiz:idioma', () => { marcarIdioma(); aplicarMarca(document, t); });
  const cerrar = (devolverFoco) => {
    const dentro = menu.contains(document.activeElement);
    menu.hidden = true; boton.setAttribute('aria-expanded', 'false');
    if (devolverFoco || dentro) boton.focus();
  };
  boton.addEventListener('click', (e) => {
    e.stopPropagation();
    if (!menu.hidden) return cerrar(true);
    menu.hidden = false; boton.setAttribute('aria-expanded', 'true');
    menu.querySelector('[aria-current="true"]')?.focus();
  });
  document.addEventListener('keydown', (e) => { if (e.key === 'Escape' && !menu.hidden) cerrar(true); });
  // Tocar fuera solo cierra (como el menú de transportes): no abre lo que haya debajo, y así nunca hay dos menús abiertos
  document.addEventListener('click', (e) => {
    if (menu.hidden || e.target.closest('#menu-idioma, #btn-idioma')) return;
    cerrar(false); e.preventDefault(); e.stopPropagation();
  }, true);
}
