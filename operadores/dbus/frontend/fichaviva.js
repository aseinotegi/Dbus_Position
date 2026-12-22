/* La ficha abierta se mantiene al día sola (#535). Con la ficha de una parada o estación abierta y la pestaña a la vista se vuelve a pedir
   cada REFRESCO_FICHA_MS y, entre medias, los minutos de las filas en directo se recalculan contra el reloj cada TIC_FICHA_MS (las de solo
   horario no se mueven solas: no fingen directo). Al volver a la pestaña o a la red se pide al momento. Lo nuevo se funde con lo que hay
   fila a fila: sin parpadeo y sin perder el desplazamiento, el foco ni la fila elegida. Si lo último tiene más de VIEJO_MS (sin red, servidor
   caído, móvil bloqueado), cada fila pasa a su hora de reloj, se quita la que ya pasó y una línea dice de cuándo es, como Cerca (#286).
   Con la ficha cerrada o la pestaña oculta no queda nada en marcha: un temporizador como mucho, y solo mientras hay ficha. */
import { esc, horaReloj } from './util.js';
import { VIEJO_MS, EDAD_VIEJA_S, APROX, horaGipuzkoa, falloDe, textosFallo, htmlEdad, textoEdad, oidoAprox } from './carga.js';

export const REFRESCO_FICHA_MS = 30000, TIC_FICHA_MS = 5000;
// Lo que falta ahora para una salida prevista en `en` (ms): lo que dio el servidor al recibirla menos lo que ha pasado desde entonces
export const minutosHasta = (en, ahora) => Math.round((en - ahora) / 60000);
export const textoFalta = (n) => (n < 1 ? t('ahora') : t('{n} min', { n }));
const claveFila = (li) => `${li.dataset.parada}|${li.dataset.linea}|${li.dataset.destino}`;
const filasDe = (raiz) => [...(raiz?.querySelectorAll?.('ul.llegadas li.salida') || [])];
const etiquetaFila = (li, cuando) => t('Ver en el mapa, {fila}', { fila: `${li.dataset.linea} → ${li.dataset.destino}, ${cuando}` });
function ponerAtributo(el, nombre, valor) { if (el && valor != null && el.getAttribute(nombre) !== valor) el.setAttribute(nombre, valor); }

// Lo nuevo sobre lo que se ve. Mismas filas (línea y destino, en el mismo orden): se cambian sus datos y su texto, sin tocar los botones
// (foco, «aria-pressed» de la fila elegida). Si cambian las filas: todo lo que va bajo la cabecera, que se queda (con su ★), y la línea de
// estado de seguir.js; el foco vuelve a su fila y la elegida sigue marcada. Devuelve qué hizo
export function fundirFicha(raiz, html, doc = document) {
  const nueva = doc.createElement('div');
  nueva.innerHTML = html;
  const viejas = filasDe(raiz), nuevas = filasDe(nueva);
  if (viejas.length && viejas.length === nuevas.length && viejas.every((li, i) => claveFila(li) === claveFila(nuevas[i]))) {
    viejas.forEach((li, i) => copiarFila(li, nuevas[i]));
    return 'filas';
  }
  const tarjeta = raiz.querySelector('.parada-card'), nuevaT = nueva.querySelector('.parada-card');
  if (!tarjeta || !nuevaT) { raiz.innerHTML = html; return 'todo'; }
  const a = doc.activeElement, conFoco = a && tarjeta.contains(a) ? a.closest?.('li.salida') : null, kFoco = conFoco && claveFila(conFoco);
  const pulsadas = new Set(viejas.filter((li) => li.querySelector('.salida-fila')?.getAttribute('aria-pressed') === 'true').map(claveFila));
  const estado = tarjeta.querySelector('.ficha-estado');
  [...tarjeta.children].forEach((c) => { if (c.tagName !== 'H3' && c !== estado) c.remove(); });
  [...nuevaT.children].forEach((c) => { if (c.tagName !== 'H3' && !c.classList.contains('ficha-estado')) tarjeta.insertBefore(c, estado); });
  for (const li of filasDe(raiz)) {
    if (pulsadas.has(claveFila(li))) li.querySelector('.salida-fila')?.setAttribute('aria-pressed', 'true');
    if (kFoco && claveFila(li) === kFoco) li.querySelector('.salida-fila')?.focus?.({ preventScroll: true });
  }
  return 'lista';
}
function copiarFila(li, n) {
  for (const [k, v] of Object.entries(n.dataset)) if (li.dataset[k] !== v) li.dataset[k] = v;
  li.hidden = false;
  ponerAtributo(li, 'style', n.getAttribute('style'));
  ponerAtributo(li.querySelector('.salida-fila'), 'aria-label', n.querySelector('.salida-fila')?.getAttribute('aria-label'));
  const m = li.querySelector('.min'), mn = n.querySelector('.min');
  if (m && mn && m.className !== mn.className) m.className = mn.className;
  if (m && mn && m.innerHTML !== mn.innerHTML) m.innerHTML = mn.innerHTML;
}

// Los minutos contra el reloj y, si lo último es viejo, las horas de reloj y de cuándo es. `fallo`: el de la última petición, si falló
export function pintarReloj(raiz, recibido, ahora, fallo = null) {
  const viejo = ahora - recibido > VIEJO_MS, tarjeta = raiz?.querySelector?.('.parada-card');
  tarjeta?.classList.toggle('viejo', viejo);
  for (const li of filasDe(raiz)) {
    const en = Number(li.dataset.en), min = li.querySelector('.min');
    if (!li.dataset.en || !Number.isFinite(en) || !min || min.querySelector('.etq-grabado')) continue;     // la grabación va con su reloj (#317)
    if (viejo) {
      li.hidden = en <= ahora;
      const h = /^\d{1,2}:\d{2}/.exec(li.dataset.hora || '')?.[0], reloj = h ? horaReloj(h) : horaGipuzkoa(en);
      if (min.textContent !== reloj) min.innerHTML = esc(reloj);       // sin «en directo» ni «con retraso»: es lo que se sabía
      ponerAtributo(li.querySelector('.salida-fila'), 'aria-label', etiquetaFila(li, reloj));
    } else if (li.dataset.directo === '1' && li.dataset.pasando !== '1') {
      const n = minutosHasta(en, ahora), falta = textoFalta(n), texto = min.firstChild;
      li.dataset.minutos = String(n);
      if (texto?.nodeType === 3 && texto.data !== falta) texto.data = falta;
      ponerEdad(li, min, ahora);
      const ap = min.querySelector('.aprox');           // #537: al bajar de 10 min, el minuto ya es exacto
      if (ap) ap.hidden = n < APROX.desdeMin;
      ponerAtributo(li.querySelector('.salida-fila'), 'aria-label', etiquetaFila(li, oidoAprox(falta, ap && !ap.hidden)));
    }
  }
  let nota = tarjeta?.querySelector('.ficha-viejo');
  if (!viejo || !tarjeta) { nota?.remove(); return viejo; }
  if (!nota) {
    nota = (raiz.ownerDocument || document).createElement('p');
    nota.className = 'sin-pasos ficha-viejo';
    nota.setAttribute('role', 'status');
    tarjeta.insertBefore(nota, tarjeta.querySelector('.ficha-estado'));
  }
  const { que, de } = textosFallo(fallo || { tipo: 'nada' }, Math.max(0, Math.round((ahora - recibido) / 1000)), t);
  const texto = fallo ? `${que}. ${de}.` : `${de}.`;
  if (nota.textContent !== texto) nota.textContent = texto;
  return viejo;
}

// #537 D: la edad del dato del operador (`data-dato`, el instante en que lo dio) sigue contando entre dos lecturas: con 60 s o más, la
// etiqueta «en directo» (o «con retraso») pasa a «hace N min»; la lectura siguiente trae la suya
function ponerEdad(li, min, ahora) {
  const edad = (ahora - Number(li.dataset.dato)) / 1000, etq = min.querySelector('small.etq');
  if (!li.dataset.dato || !(edad >= EDAD_VIEJA_S) || !etq || etq.classList.contains('etq-horario')) return;
  if (etq.classList.contains('etq-edad') && etq.textContent === textoEdad(edad)) return;
  const caja = (li.ownerDocument || document).createElement('span');
  caja.innerHTML = htmlEdad(edad);
  min.insertBefore(caja.firstChild, etq);
  etq.remove();
}

// Una ficha viva a la vez. `abrir(raiz, cargar, vigente, cada)`: `cargar` da el HTML de la ficha (el mismo que la abrió); `vigente()` dice
// si sigue abierta (si no, todo se para solo); `cada`, cada cuánto se vuelve a cargar
export function crearFichaViva({ reloj = () => Date.now(), temporizador = globalThis, doc = globalThis.document } = {}) {
  let f = null, id = 0;
  const parar = () => { if (id) temporizador.clearInterval(id); id = 0; };
  const oculta = () => doc?.visibilityState === 'hidden' || doc?.hidden === true;
  const viva = () => { if (f && f.vigente() && f.raiz.isConnected !== false) return true; f = null; parar(); return false; };
  function arrancar() {
    parar();
    if (!f || oculta()) return;
    id = temporizador.setInterval(tic, Math.min(TIC_FICHA_MS, f.cada));
    id?.unref?.();                   // en Node (las pruebas) no retiene el proceso; en el navegador es un número
  }
  function tic() {
    if (!viva()) return;
    if (oculta()) { parar(); return; }
    pintarReloj(f.raiz, f.recibido, reloj(), f.fallo);
    if (reloj() - f.intento >= f.cada) refrescar();
  }
  async function refrescar() {
    if (!viva() || f.pidiendo || reloj() < f.esperaHasta) return;
    const mia = f;
    Object.assign(mia, { pidiendo: true, intento: reloj() });
    try {
      const html = await mia.cargar();
      if (mia !== f || !viva()) return;
      Object.assign(mia, { recibido: reloj(), fallo: null });
      if (html !== mia.html || mia.raiz.querySelector?.('.viejo')) { mia.html = html; fundirFicha(mia.raiz, html, doc); }
    } catch (e) {
      if (mia !== f) return;
      mia.fallo = falloDe(e);
      if (mia.fallo.espera) mia.esperaHasta = reloj() + mia.fallo.espera * 1000;     // un 429 o un 503 con Retry-After: se espera lo pedido
    } finally { mia.pidiendo = false; }
    if (mia === f) pintarReloj(mia.raiz, mia.recibido, reloj(), mia.fallo);
  }
  function abrir(raiz, cargar, vigente, cada = REFRESCO_FICHA_MS) {
    const ahora = reloj();
    f = { raiz, cargar, vigente, cada, html: null, recibido: ahora, intento: ahora, fallo: null, esperaHasta: 0, pidiendo: false };
    arrancar();
  }
  // Al volver a la pestaña: primero se ve de cuándo es lo que hay (sin fingir que es bueno) y se pide al momento; oculta, nada en marcha
  doc?.addEventListener?.('visibilitychange', () => {
    if (oculta()) { parar(); return; }
    if (!viva()) return;
    pintarReloj(f.raiz, f.recibido, reloj(), f.fallo);
    arrancar();
    refrescar();
  });
  globalThis.addEventListener?.('online', () => { if (viva()) refrescar(); });
  return { abrir, refrescar, parar, get activa() { return id !== 0; } };
}
