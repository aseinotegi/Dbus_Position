/* Información e idioma: cuarta pestaña de la barra (también desde los créditos); EU | ES | EN, arriba a la derecha,
   cambia el idioma. `traducirPagina`, `cambiarIdioma` e `idioma` los publica i18n.js (script clásico, cargado antes). */
export function iniciarInformacion({ abrirVista }) {
  const $ = (s) => document.querySelector(s);
  traducirPagina();
  $('#info-volver').onclick = () => abrirVista('mapa');
  // Texto grande: se guarda en el móvil y se aplica antes de pintar (la clase va en <html> y la pone i18n.js al cargar)
  $('#texto-grande').setAttribute('aria-pressed', String(document.documentElement.classList.contains('grande')));
  $('#texto-grande').addEventListener('click', () => {
    const grande = document.documentElement.classList.toggle('grande');
    localStorage.setItem('plataforma.textoGrande', grande ? 'si' : 'no');
    $('#texto-grande').setAttribute('aria-pressed', String(grande));
  });
  document.querySelectorAll('.idioma-mini button').forEach((b) => {
    b.setAttribute('aria-pressed', String(b.dataset.idioma === idioma));
    b.addEventListener('click', () => cambiarIdioma(b.dataset.idioma));
  });
}
