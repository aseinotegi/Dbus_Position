/* Barra de pestañas de escritorio (Q30, #184): ocupa el hueco que dejan de verdad la marca y los controles de la derecha y, si
   sus cinco etiquetas no caben ahí, pasa a «solo iconos» (queda escrita la de la pestaña activa; las demás llevan `title`).
   Se mide en el navegador, así que sirve con cualquier idioma y con la letra del sistema más grande. Por debajo de 900 px
   la barra es la de abajo del móvil y no se toca. */
const SEPARACION = 16;

export function ajustarBarra(doc = document, win = window) {
  const barra = doc.querySelector('.barra-pestanas');
  if (!barra) return;
  const pestanas = [...barra.querySelectorAll('.pestana-app')];
  barra.classList.remove('compacta');
  if (!win.matchMedia('(min-width: 900px)').matches) {
    barra.style.removeProperty('--hueco-izq');
    barra.style.removeProperty('--hueco-der');
    pestanas.forEach((b) => b.removeAttribute('title'));
    return;
  }
  const marca = doc.querySelector('.marca'), idioma = doc.querySelector('#btn-idioma');
  if (!marca || !idioma) return;
  const izq = Math.ceil(marca.getBoundingClientRect().right + SEPARACION);
  const der = Math.ceil(win.innerWidth - idioma.getBoundingClientRect().left + SEPARACION);
  barra.style.setProperty('--hueco-izq', `${izq}px`);
  barra.style.setProperty('--hueco-der', `${der}px`);
  const compacta = barra.scrollWidth > win.innerWidth - izq - der;
  barra.classList.toggle('compacta', compacta);
  pestanas.forEach((b) => {
    const texto = b.querySelector('span')?.textContent.trim();
    if (compacta && texto && b.getAttribute('aria-current') !== 'page') b.setAttribute('title', texto); else b.removeAttribute('title');
  });
}

export function iniciarBarra(doc = document, win = window) {
  const barra = doc.querySelector('.barra-pestanas');
  if (!barra) return;
  const ajustar = () => ajustarBarra(doc, win);
  ajustar();
  win.addEventListener('resize', ajustar);
  if (win.ResizeObserver) {
    const o = new win.ResizeObserver(ajustar);
    ['.cabecera', '.marca', '#btn-idioma', '#btn-operadores'].forEach((s) => { const e = doc.querySelector(s); if (e) o.observe(e); });
  }
  // cambio de idioma (las etiquetas cambian de texto) y de pestaña activa
  if (win.MutationObserver) new win.MutationObserver(ajustar).observe(barra, { subtree: true, childList: true, characterData: true, attributes: true, attributeFilter: ['aria-current'] });
  doc.fonts?.ready?.then(ajustar);
}
