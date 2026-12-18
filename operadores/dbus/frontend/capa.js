/* Capa con Atrás (#366): lo que se abre encima de la app y se cierra con el botón Atrás del móvil o del navegador (seguir un bus, la
   chincheta). Regla del director tras #355: nunca se vuelve atrás desde el código. En Chromium un back() se aplica tarde, después del
   pushState siguiente, y cerraba la capa nueva o sacaba de la app.
   - Abrir: una marca con id en `history.state[clave]`. Si la entrada de ahora ya lleva esa clave (de antes, «libre») y no es la de otra
     capa abierta, se reutiliza con replaceState; si no, pushState. Así abrir y cerrar la misma capa nunca deja más de una entrada de más.
     Encima de otra capa abierta (la chincheta mientras sigues un bus) siempre se apila: si compartieran entrada, el Atrás que cancela la
     chincheta cerraría también el seguimiento. Salvo si esa entrada ya es de esta capa (lleva su marca, «libre») y ninguna capa abierta
     se abrió después de ella (#387: editar la caja con el viaje abierto, cerrar con Escape y volver a editar no apila entradas).
   - Cerrar sin Atrás (un botón, cambiar de pestaña…): replaceState con la clave en «libre». El primer Atrás después gasta esa entrada sin
     hacer nada visible (aceptado por el director).
   - Atrás: un solo oyente de popstate, en captura, para todas las capas. Cierra cada capa abierta cuya marca ya no está en la entrada a la
     que se llega, y entonces el evento no sigue. Las demás capas siguen: si sigues un bus y cierras la chincheta con un botón, el Atrás
     que vuelve a la entrada del seguimiento (que lleva su id) no lo cierra. */
export const crearCapaAtras = (() => {
  const abiertas = new Set();
  let contador = 0, escuchando = false;
  function alVolver(e) {
    const st = globalThis.history?.state || {};
    const cerradas = [...abiertas].filter((c) => st[c.clave] !== c.id);
    if (!cerradas.length) return;
    e.stopImmediatePropagation?.();
    cerradas.forEach((c) => { abiertas.delete(c); c.alAtras(); });      // fuera antes de avisar: su cerrar() ya no toca el historial
  }
  // `clave`: nombre de la marca en history.state; `alAtras()`: qué hacer cuando la persona vuelve atrás con la capa abierta
  return (clave, alAtras) => {
    const capa = { clave, alAtras, id: null, n: -1 };
    return {
      abrir() {
        const h = globalThis.history;
        if (abiertas.has(capa) || !h?.pushState || !h.replaceState) return;
        if (!escuchando) { globalThis.addEventListener?.('popstate', alVolver, true); escuchando = true; }
        const st = h.state || {}, antes = capa.n;
        const deOtra = [...abiertas].some((c) => st[c.clave] === c.id), encima = [...abiertas].some((c) => st[c.clave] === c.id && c.n > antes);
        capa.n = ++contador; capa.id = `${clave}-${capa.n}`;
        const marca = { ...st, [clave]: capa.id };
        if (st[clave] && (!deOtra || (st[clave] === 'libre' && antes >= 0 && !encima))) h.replaceState(marca, ''); else h.pushState(marca, '');
        abiertas.add(capa);
      },
      cerrar() {
        if (!abiertas.delete(capa)) return;
        const h = globalThis.history;
        if (h?.state?.[clave] === capa.id) h.replaceState({ ...h.state, [clave]: 'libre' }, '');
      },
      abierta: () => abiertas.has(capa),
    };
  };
})();
