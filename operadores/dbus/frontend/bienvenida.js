/* Bienvenida: una pregunta («¿qué transportes quieres ver?») la primera vez. Los textos salen por t() (global).
   Se abre al arrancar, sin esperar a ningún dato (#282: salía a los 7–8 s, encima de un mapa que ya se estaba usando); si se
   cierra antes de que lleguen las paradas, el encuadre de lo elegido espera a ellas (`alCargarParadas`). */
import { esc } from './util.js';
import { GRUPOS, GLIFO } from './paradas.js';
import { centrarEnVisible } from './centrar.js';

const esTren = (g) => g === 'renfe' || g === 'euskotren';
export const htmlOpcionesBienvenida = () => Object.entries(GRUPOS).map(([g, info]) => `<button class="opcion" data-grupo="${g}" aria-pressed="false">
      <span class="muestra icono-parada g-${g} t-${esTren(g) ? 'tren' : 'bus'}"><span class="ip">${g === 'bici' ? GLIFO.bici : esTren(g) ? GLIFO.tren : GLIFO.bus}</span></span>
      <span class="texto"><b>${esc(t(info.nombre))}</b><small>${esc(t(info.detalle))}</small></span></button>`).join('');

export function crearBienvenida({ estado, L, mapa, zona, verGrupo, ajustarVista, cambiarOperadores }) {
  const $ = (s) => document.querySelector(s);
  let encuadrePendiente = false;
  // Con Dbus, Donostia; sin Dbus, la zona de las paradas de lo elegido
  function encuadrarElegidos() {
    if (verGrupo('dbus')) return ajustarVista();
    const lim = L.latLngBounds(estado.todas.filter((p) => verGrupo(p.grupo)).map((p) => [p.lat, p.lon]));
    if (lim.isValid()) mapa.fitBounds(lim, { padding: [20, 20] });
  }
  function abrirBienvenida() {
    const elegidos = new Set();
    const caja = $('#bienvenida-opciones');
    caja.innerHTML = htmlOpcionesBienvenida();
    caja.querySelectorAll('.opcion').forEach((b) => b.addEventListener('click', () => {
      const g = b.dataset.grupo;
      elegidos.has(g) ? elegidos.delete(g) : elegidos.add(g);
      b.setAttribute('aria-pressed', String(elegidos.has(g)));
      $('#bienvenida-ver').disabled = !elegidos.size;
    }));
    const terminar = (lista) => {
      $('#bienvenida').hidden = true;
      cambiarOperadores(lista);
      if (estado.yo && zona.contains([estado.yo.lat, estado.yo.lon])) centrarEnVisible(mapa, [estado.yo.lat, estado.yo.lon], { zoom: 15, animar: false });   // en lo visible, como el arranque (#205)
      else if (!verGrupo('dbus') && !estado.todas.length) encuadrePendiente = true;     // sin paradas aún no hay qué encuadrar
      else encuadrarElegidos();
    };
    $('#bienvenida-ver').onclick = () => terminar([...elegidos]);
    $('#bienvenida-todo').onclick = () => terminar(Object.keys(GRUPOS));
    $('#bienvenida').hidden = false;
    caja.querySelector('.opcion')?.focus();
  }
  // Llegan las paradas: el encuadre pendiente, salvo que la persona ya haya movido el mapa o esté en Gipuzkoa (el mapa ya la centró)
  function alCargarParadas() {
    if (!encuadrePendiente) return;
    encuadrePendiente = false;
    if (!estado.mapaTocado && !(estado.yo && zona.contains([estado.yo.lat, estado.yo.lon]))) encuadrarElegidos();
  }
  // #400: abierta, al cambiar de idioma cambian los textos de cada opción; lo ya elegido se queda
  globalThis.addEventListener?.('garaiz:idioma', () => {
    if ($('#bienvenida').hidden) return;
    const nuevas = new DOMParser().parseFromString(htmlOpcionesBienvenida(), 'text/html');
    $('#bienvenida-opciones').querySelectorAll('.opcion').forEach((b) => { const n = nuevas.querySelector(`[data-grupo="${b.dataset.grupo}"] .texto`); if (n) b.querySelector('.texto').innerHTML = n.innerHTML; });
  });
  return { abrirBienvenida, alCargarParadas };
}
