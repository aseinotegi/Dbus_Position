/* Transportes en el mapa (menú del botón de capas y chips), selector de líneas de Dbus con buscador y favoritas ★.
   Las funciones puras van arriba; los textos salen por t() de i18n.js (global). */
import { esc, color, leerLS, varsPlaca } from './util.js';
import { GRUPOS } from './paradas.js';

const CLAVE_FAV = 'mapa-buses.favoritas', CLAVE_OPERADORES = 'mapa.operadores';
const ESTRELLA = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 2.8l2.8 5.9 6.4.8-4.7 4.4 1.2 6.4L12 17.2l-5.7 3.1 1.2-6.4-4.7-4.4 6.4-.8z"/></svg>';
const ANTES = ['dbus', 'lurraldebus', 'euskotren', 'renfe', 'urbano'];

// Lo guardado en el móvil → los operadores que se ven; null = aún no ha elegido (o está roto)
export function leerVisibles(texto) {
  try {
    const v = JSON.parse(texto);
    if (!Array.isArray(v) || !v.length) return null;                 // vacío (de antes): todos
    if (!v.includes('bici') && ANTES.every((g) => v.includes(g))) v.push('bici');   // lo veía todo: también la bici
    return new Set(v);
  } catch { return null; }
}
// Resumen de la cabecera: «Todos», el nombre si hay uno, «3/5» o «Ninguno»
export const resumenOperadores = (activos, total) => (activos.length === total ? t('Todos') : activos.length === 1 ? t(GRUPOS[activos[0]].nombre)
  : activos.length ? `${activos.length}/${total}` : t('Ninguno'));
// Con GPS primero, luego las favoritas; filtra por número o nombre
export function filtrarRutas(rutas, q, favoritas) {
  q = q.trim().toLowerCase();
  return rutas.filter((r) => !q || r.linea.toLowerCase().startsWith(q) || r.nombre.toLowerCase().includes(q))
    .sort((a, b) => (b.gps - a.gps) || (favoritas.includes(b.linea) - favoritas.includes(a.linea)));
}
export function htmlRejilla(filas, favoritas, seleccion) {
  return filas.map((r) => {
    const fav = favoritas.includes(r.linea);
    return `<li class="${r.gps ? '' : 'sin-gps'}" aria-selected="${seleccion.has(r.linea)}" data-linea="${esc(r.linea)}">
      <button class="num" style="${varsPlaca(color(r.linea))}" ${r.gps ? '' : 'disabled'} aria-label="Ver línea ${esc(r.linea)}">${esc(r.linea)}</button>
      <span class="nombre">${esc(r.nombre || 'Línea ' + r.linea)}<small>${r.gps ? 'Posición GPS disponible' : 'Sin GPS en este piloto'}</small></span>
      <button class="estrella" aria-pressed="${fav}" aria-label="${fav ? 'Quitar de' : 'Añadir a'} mis líneas" ${r.gps ? '' : 'disabled'}>${ESTRELLA}</button>
    </li>`;
  }).join('') || '<li>No hay líneas que coincidan.</li>';
}

export function crearOperadores({ estado, mapa, vl, avisoBreve, fuera }) {
  const $ = (s) => document.querySelector(s);
  estado.favoritas ||= leerLS(CLAVE_FAV, [], localStorage);   // sin esto el selector fallaba al pintar (estado.favoritas era null)
  estado.visibles = leerVisibles(localStorage.getItem(CLAVE_OPERADORES));
  const verGrupo = (g) => !estado.visibles || estado.visibles.has(g);

  function cambiarOperadores(nuevos) {
    estado.visibles = new Set(nuevos);
    localStorage.setItem(CLAVE_OPERADORES, JSON.stringify([...estado.visibles]));
    fuera.actualizarParadasPorZoom();
    for (const [l, capa] of Object.entries(estado.capasLinea)) (fuera.rutaVisible(l) ? capa.addTo(mapa) : capa.remove());
    pintarChips();
    fuera.pintar();
    fuera.pintarTrenes();
    fuera.pintarBici();
    if (document.body.dataset.vista === 'lineas' && !vl.detalle) fuera.cargarLineas();      // Líneas obedece al selector
    if (document.body.dataset.vista === 'cerca' && (estado.yo || estado.puntoCerca)) fuera.cargarCercanas(false);   // la lista respeta los operadores
  }

  // Operadores: en un menú que abre el botón de capas; en la cabecera, un punto de color por transporte activo
  function pintarChips() {
    const cont = $('#chips');
    cont.innerHTML = Object.entries(GRUPOS).map(([g, info]) => `<button class="chip operador" data-grupo="${g}"
      aria-pressed="${verGrupo(g)}" style="--c:${info.color}"><span class="muestra icono-parada g-${g}"><span class="ip"></span></span>
      <span class="op-texto"><b>${esc(t(info.nombre))}</b><small>${esc(t(info.detalle))}</small></span><span class="op-marca" aria-hidden="true">${verGrupo(g) ? '✓' : ''}</span></button>`).join('');
    const activos = Object.keys(GRUPOS).filter(verGrupo), total = Object.keys(GRUPOS).length;
    $('#operadores-puntos').innerHTML = activos.map((g) => `<i style="background:${GRUPOS[g].color}"></i>`).join('');
    $('#operadores-texto').textContent = resumenOperadores(activos, total);
    $('#btn-operadores').setAttribute('aria-label', t('Transportes en el mapa: {lista}', { lista: activos.map((g) => t(GRUPOS[g].nombre)).join(', ') || t('ninguno') }));
    cont.querySelectorAll('.chip').forEach((b) => b.addEventListener('click', () => {
      if (b.dataset.accion === 'mas') return abrirSelector();
      const actuales = new Set(estado.visibles || Object.keys(GRUPOS));
      if (actuales.has(b.dataset.grupo) && actuales.size === 1) return avisoBreve(t('Deja al menos un transporte en el mapa.'));
      actuales.has(b.dataset.grupo) ? actuales.delete(b.dataset.grupo) : actuales.add(b.dataset.grupo);
      cambiarOperadores(actuales);
    }));
  }

  $('#btn-operadores').addEventListener('click', (e) => {
    e.stopPropagation();
    const m = $('#menu-operadores'), abrir = m.hidden;
    m.hidden = !abrir;
    $('#btn-operadores').setAttribute('aria-expanded', String(abrir));
  });
  const cerrarMenuOperadores = () => { $('#menu-operadores').hidden = true; $('#btn-operadores').setAttribute('aria-expanded', 'false'); };
  document.addEventListener('keydown', (e) => { if (e.key === 'Escape' && !$('#menu-operadores').hidden) { cerrarMenuOperadores(); $('#btn-operadores').focus(); } });
  // Tocar fuera del recuadro lo cierra. Ese toque solo cierra: no abre por accidente la parada o la línea que hubiera
  // debajo. Arrastrar el mapa sigue funcionando.
  document.addEventListener('click', (e) => {
    if ($('#menu-operadores').hidden || e.target.closest('#menu-operadores, #btn-operadores')) return;
    cerrarMenuOperadores();
    e.preventDefault();
    e.stopPropagation();
  }, true);

  /* selector completo */
  function abrirSelector() {
    $('#velo').hidden = false;
    $('#selector').hidden = false;
    $('#buscador').value = '';
    pintarRejilla();
    setTimeout(() => $('#buscador').focus(), 50);
  }
  function cerrarSelector() { $('#velo').hidden = true; $('#selector').hidden = true; }
  function alternarFavorita(l) {
    const i = estado.favoritas.indexOf(l);
    i >= 0 ? estado.favoritas.splice(i, 1) : estado.favoritas.push(l);
    localStorage.setItem(CLAVE_FAV, JSON.stringify(estado.favoritas));
    pintarChips();
    pintarRejilla();
  }
  function pintarRejilla() {
    $('#rejilla').innerHTML = htmlRejilla(filtrarRutas(estado.rutas, $('#buscador').value, estado.favoritas), estado.favoritas, estado.seleccion);
    $('#rejilla').querySelectorAll('li[data-linea]').forEach((li) => {
      if (li.classList.contains('sin-gps')) return;
      const l = li.dataset.linea;
      const ver = () => { fuera.cambiarSeleccion([l]); cerrarSelector(); };
      li.querySelector('.num').onclick = ver;
      li.querySelector('.nombre').onclick = ver;
      li.querySelector('.estrella').onclick = () => alternarFavorita(l);
    });
  }
  $('#abrir-favoritas').onclick = abrirSelector;
  $('#cerrar-selector').onclick = cerrarSelector;
  $('#velo').onclick = cerrarSelector;
  document.addEventListener('keydown', (e) => { if (e.key === 'Escape') cerrarSelector(); });
  $('#buscador').addEventListener('input', pintarRejilla);
  $('#ver-todas').onclick = () => { fuera.cambiarSeleccion([]); cerrarSelector(); };
  return { verGrupo, cambiarOperadores, pintarChips, cerrarMenuOperadores };
}
