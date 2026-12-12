/* Buscador de lugares (/api/plan/lugares): el campo, las sugerencias debajo (en la página, no flotantes, botones de 48 px)
   y el recuento para el lector de pantalla. Lo usan «¿A dónde vas?» y «Desde» (#203); es el mismo campo que pide
   «Buscar un lugar» en Cerca (A9-2, #177). Paradas y estaciones llevan su glifo en neutro; el resto, ningún icono. */
import { esc } from './util.js';
import { GLIFO } from './paradas.js';

export const ESPERA_BUSQUEDA_MS = 250, MIN_LETRAS = 2, MAX_LUGARES = 6;
const TIPOS = { parada: 'parada', 'estación': 'estación', calle: 'calle', barrio: 'barrio', municipio: 'municipio', lugar: 'lugar' };
// El tipo solo se dice si está en la tabla (una «biblioteca» no lleva tipo)
export const tipoLugar = (l) => (TIPOS[l.tipo] ? t(TIPOS[l.tipo]) : '');
// «{nombre} · {municipio}»; un municipio, un lugar sin municipio o que se llama como él (la estación de Tolosa), solo con su nombre
const mismo = (a, b) => String(a).trim().toLowerCase() === String(b).trim().toLowerCase();
export const nombreDeLugar = (l) => (l.tipo === 'municipio' || !l.municipio || mismo(l.nombre, l.municipio) ? l.nombre : `${l.nombre} · ${l.municipio}`);
export const valorDeLugar = (l) => l.valor || l.id || `${l.lat},${l.lon}`;
export function htmlSugerencia(l, i) {
  const glifo = l.tipo === 'parada' ? GLIFO.bus : l.tipo === 'estación' ? GLIFO.tren : '';
  const pie = [tipoLugar(l), l.tipo === 'municipio' ? '' : l.municipio].filter(Boolean).join(' · ');
  return `<li><button type="button" class="lugar-sug" data-i="${i}" aria-label="${esc(nombreDeLugar(l))}${pie ? `, ${esc(pie)}` : ''}">
    <span class="lugar-glifo" aria-hidden="true">${glifo}</span><span class="lugar-texto"><b>${esc(l.nombre)}</b>${pie ? `<small>${esc(pie)}</small>` : ''}</span></button></li>`;
}
export const textoRecuento = (n) => (n ? (n === 1 ? t('1 resultado') : t('{n} resultados', { n })) : t('Sin resultados. Prueba con otro nombre.'));

// `alElegir(lugar)` con { valor, nombre, lat, lon }; `alEscribir()` cuando lo escrito ya no es el lugar elegido
export function crearBuscaLugar({ input, lista, recuento, alElegir, alEscribir }) {
  let temporizador = null, pedida = 0, lugares = [], enter = false;
  const cerrar = () => { lista.hidden = true; lista.innerHTML = ''; lugares = []; };
  function elegir(i) {
    const l = lugares[i];
    if (!l) return;
    input.value = nombreDeLugar(l);
    cerrar();
    recuento.textContent = '';
    alElegir({ valor: valorDeLugar(l), nombre: nombreDeLugar(l), lat: l.lat, lon: l.lon });
  }
  async function buscar(q) {
    const n = ++pedida;
    try {
      const r = await fetch(`/api/plan/lugares?${new URLSearchParams({ q, n: MAX_LUGARES })}`);
      if (!r.ok) throw new Error(`HTTP ${r.status}`);
      const d = await r.json();
      if (n !== pedida) return;                       // una respuesta vieja no pisa la de lo último escrito
      lugares = (d.lugares || []).slice(0, MAX_LUGARES);
      lista.innerHTML = lugares.map(htmlSugerencia).join('') || `<li class="lugar-vacio">${t('Sin resultados. Prueba con otro nombre.')}</li>`;
      lista.hidden = false;
      recuento.textContent = textoRecuento(lugares.length);
      lista.querySelectorAll('.lugar-sug').forEach((b) => b.addEventListener('click', () => elegir(Number(b.dataset.i))));
      if (enter) { enter = false; elegir(0); }
    } catch {
      if (n !== pedida) return;
      lugares = [];
      lista.innerHTML = `<li class="lugar-vacio">${t('No se pudo buscar. Inténtalo de nuevo.')}</li>`;
      lista.hidden = false;
      recuento.textContent = t('No se pudo buscar. Inténtalo de nuevo.');
    }
  }
  input.addEventListener('input', () => {
    alEscribir?.();
    clearTimeout(temporizador);
    enter = false;
    const q = input.value.trim();
    if (q.length < MIN_LETRAS) { pedida++; cerrar(); recuento.textContent = ''; return; }
    temporizador = setTimeout(() => buscar(q), ESPERA_BUSQUEDA_MS);
  });
  // Intro elige la primera sugerencia (si aún no han llegado, la primera que llegue); Escape las cierra
  input.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') { cerrar(); return; }
    if (e.key !== 'Enter') return;
    e.preventDefault();
    if (lugares.length && !lista.hidden) return elegir(0);
    const q = input.value.trim();
    if (q.length < MIN_LETRAS) return;
    enter = true;
    clearTimeout(temporizador);
    buscar(q);
  });
  // Al salir del campo no se cierran: están en la página (no flotan) y en el móvil cerrar el teclado no debe borrarlas
  return { cerrar, poner: (texto) => { input.value = texto || ''; cerrar(); recuento.textContent = ''; } };
}
