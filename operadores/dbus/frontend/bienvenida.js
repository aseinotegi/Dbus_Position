/* Bienvenida: una pregunta («¿qué transportes quieres ver?») la primera vez. Los textos salen por t() (global).
   Se abre al arrancar, sin esperar a ningún dato (#282: salía a los 7–8 s, encima de un mapa que ya se estaba usando); si se
   cierra antes de que lleguen las paradas, el encuadre de lo elegido espera a ellas (`alCargarParadas`). */
import { esc } from './util.js';
import { GRUPOS, GLIFO } from './paradas.js';
import { centrarEnVisible } from './centrar.js';
import { crearCapaAtras } from './capa.js';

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
  // #446 (1): sin nada elegido, «Ver el mapa» no sale gris sin más: dice qué falta («Elige uno o más») y sigue en el orden del tabulador
  // (aria-disabled, no disabled). Al abrir, el foco va al diálogo y no a la primera opción: su anillo hacía creer que Dbus ya estaba elegido
  let elegidos = new Set();
  function pintarVer() {
    const b = $('#bienvenida-ver');
    b.ariaDisabled = elegidos.size ? 'false' : 'true';
    b.textContent = t(elegidos.size ? 'Ver el mapa' : 'Elige uno o más');
  }
  // #446 (2): abierta, nada de fuera responde (la barra de pestañas cambiaba de pestaña debajo). Es un <dialog> abierto con showModal(): el
  // navegador vuelve inerte todo lo demás sin tocar atributos, así que no choca con el `inert` de hoja.js (#430), que lo reescribe al cruzar
  // los 900 px (revisor 2 de #452), ni con el de origendestino.js; y va en la capa superior, por encima de todo.
  // Escape y el gesto de atrás la cierran siempre, a la primera, como «ahora no» (decisión del equipo tras el probador de #452: Chromium ya
  // dejaba cerrarla así sin haber tocado nada, como manda la norma HTML): se ve todo, no se guarda nada (vuelve en la próxima carga), queda
  // `hidden` de verdad y el foco va al selector de transportes, donde se elige luego. Atrás también por la capa (#366): en la app (WebView) el
  // botón Atrás del sistema no siempre llega al <dialog> como en Chrome
  const capa = crearCapaAtras('bienvenida', () => $('#bienvenida').close?.());
  function abrirBienvenida() {
    elegidos = new Set();
    const caja = $('#bienvenida-opciones'), dialogo = $('#bienvenida');
    caja.innerHTML = htmlOpcionesBienvenida();
    caja.querySelectorAll('.opcion').forEach((b) => b.addEventListener('click', () => {
      const g = b.dataset.grupo;
      elegidos.has(g) ? elegidos.delete(g) : elegidos.add(g);
      b.setAttribute('aria-pressed', String(elegidos.has(g)));
      pintarVer();
    }));
    const terminar = (lista) => {
      dialogo.hidden = true;
      dialogo.close?.();
      capa.cerrar();
      cambiarOperadores(lista);
      if (estado.yo && zona.contains([estado.yo.lat, estado.yo.lon])) centrarEnVisible(mapa, [estado.yo.lat, estado.yo.lon], { zoom: 15, animar: false });   // en lo visible, como el arranque (#205)
      else if (!verGrupo('dbus') && !estado.todas.length) encuadrePendiente = true;     // sin paradas aún no hay qué encuadrar
      else encuadrarElegidos();
    };
    $('#bienvenida-ver').onclick = () => { if (elegidos.size) terminar([...elegidos]); };
    $('#bienvenida-todo').onclick = () => terminar(Object.keys(GRUPOS));
    pintarVer();
    dialogo.onclose = () => { if (dialogo.hidden) return; dialogo.hidden = true; capa.cerrar(); $('#btn-operadores')?.focus?.(); };   // «ahora no»: sin terminar()
    dialogo.hidden = false;
    if (!dialogo.open) dialogo.showModal?.();
    capa.abrir();
    dialogo.focus?.();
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
    pintarVer();
  });
  return { abrirBienvenida, alCargarParadas };
}
