/* Idiomas: castellano y euskera (7/12/2026).
   - La clave es el texto en castellano: lo que no tenga traducción sale en castellano (nunca un hueco).
   - El idioma: el elegido en «Información» (se guarda en el móvil); si no, el del móvil (euskera → euskera).
   - Los nombres de paradas, líneas y estaciones van como los publica cada operador.
   Traducción hecha por nosotros: conviene que la revise una persona euskaldun antes del lanzamiento. */
'use strict';

const IDIOMAS = { eu: 'Euskara', es: 'Castellano' };
const idioma = (() => {
  const g = localStorage.getItem('plataforma.idioma');
  if (g && IDIOMAS[g]) return g;
  return /^eu\b/i.test(navigator.language || '') ? 'eu' : 'es';
})();
document.documentElement.lang = idioma;
document.documentElement.dataset.idioma = idioma;

const EU = {
  // Navegación, cabecera y menú de transportes
  'Mapa': 'Mapa', 'Líneas': 'Lineak', 'Cerca': 'Gertu', 'Secciones': 'Atalak', 'Información': 'Informazioa',
  'Transportes': 'Garraioak', 'Todos': 'Denak', 'Ninguno': 'Bat ere ez', 'Qué ver en el mapa': 'Zer ikusi mapan',
  'Transportes en el mapa: {lista}': 'Mapako garraioak: {lista}', 'ninguno': 'bat ere ez',
  'Operadores en el mapa': 'Mapako garraioak', 'Mapa con los autobuses': 'Garraioen mapa',
  'Mi ubicación': 'Nire kokapena', 'Cerrar': 'Itxi', 'Parada': 'Geltokia', 'Créditos del mapa': 'Maparen kredituak',
  'Acerca el mapa para ver las paradas': 'Hurbildu mapa geltokiak ikusteko',
  'Deja al menos un transporte en el mapa.': 'Utzi gutxienez garraio bat mapan.',
  // Transportes
  'Autobús de Donostia': 'Donostiako autobusa', 'Autobús por Gipuzkoa': 'Autobusa Gipuzkoa osoan',
  'Topo y tren': 'Topoa eta trena', 'Cercanías': 'Aldiriak', 'Urbanos': 'Hiri-autobusak', 'Bici': 'Bizikleta',
  'dBizi y bidegorris': 'dBizi eta bidegorriak', 'buses': 'bus',
  // Bienvenida
  '¿Qué sueles coger?': 'Zer hartzen duzu normalean?', 'Ver el mapa': 'Mapa ikusi', 'Ver todo': 'Dena ikusi',
  // Ubicación y avisos
  'Buscando tu ubicación…': 'Zure kokapena bilatzen…',
  'Ubicación desactivada: actívala en el navegador para centrar el mapa en ti.': 'Kokapena desaktibatuta dago: aktibatu nabigatzailean mapa zure inguruan zentratzeko.',
  'Ubicación desactivada: actívala en el navegador para ver las paradas cercanas.': 'Kokapena desaktibatuta dago: aktibatu nabigatzailean inguruko geltokiak ikusteko.',
  'No se pudo obtener la ubicación. Vuelve a intentarlo en unos segundos.': 'Ezin izan da kokapena lortu. Saiatu berriro segundo batzuk barru.',
  'Este navegador no permite obtener la ubicación.': 'Nabigatzaile honek ez du kokapena lortzen uzten.',
  'El navegador solo da la ubicación en páginas seguras (https).': 'Nabigatzaileak orri seguruetan bakarrik ematen du kokapena (https).',
  'Activa la ubicación en el navegador para ver las paradas cercanas.': 'Aktibatu kokapena nabigatzailean inguruko geltokiak ikusteko.',
  'Sin datos nuevos: el servicio de posiciones no responde': 'Datu berririk ez: kokapen-zerbitzuak ez du erantzuten',
  'Sin recorridos: solo posiciones': 'Ibilbiderik gabe: kokapenak bakarrik',
  'Sin conexión con el servidor': 'Ez dago konexiorik zerbitzariarekin',
  // Tiempos
  // Avisos de los operadores
  'Avisos': 'Oharrak', '1 aviso': 'Ohar 1', '{n} avisos': '{n} ohar', 'Más información': 'Informazio gehiago',
  'Hay avisos del operador': 'Garraiolariaren oharrak daude', 'con avisos': 'oharrekin',
  'ahora': 'orain', 'Pasando': 'Pasatzen', 'en directo': 'zuzenean', 'horario': 'ordutegia', '+{n} min': '+{n} min',
  '−{n} min': '−{n} min', 'Con {n} min de retraso': '{n} min-ko atzerapenarekin', 'Adelantado {n} min': '{n} min aurreratuta',
  'Hora prevista con datos en directo': 'Zuzeneko datuekin aurreikusitako ordua',
  'Hora del horario, sin datos en directo': 'Ordutegiko ordua, zuzeneko daturik gabe', '{n} min': '{n} min', 'en {n} min': '{n} min barru', 'hace <1 min': 'duela <1 min',
  'hace {n} min': 'duela {n} min', 'hace {n} h': 'duela {n} h', '{n} min a pie': '{n} min oinez',
  // Tarjetas de parada, bus y tren
  'Cargando…': 'Kargatzen…', 'No se pudo cargar la parada.': 'Ezin izan da geltokia kargatu.',
  'Estación {n}': '{n} geltokia', 'No hay salidas en las próximas 2 horas.': 'Ez dago irteerarik hurrengo 2 orduetan.',
  'No hay buses de estas líneas en las próximas 2 horas.': 'Ez dago linea hauetako autobusik hurrengo 2 orduetan.',
  'Nada en las próximas 2 horas': 'Ezer ez hurrengo 2 orduetan', 'Sin datos ahora': 'Daturik ez orain',
  'Sin dato de puntualidad': 'Puntualtasun daturik ez', 'En hora': 'Garaiz', '{n} min de retraso': '{n} min berandu',
  '{n} min adelantado': '{n} min aurreratuta', 'Posición GPS de hace {n} min': 'Duela {n} min-ko GPS kokapena',
  'Posición estimada con su horario y su retraso real': 'Ordutegitik eta benetako atzerapenetik kalkulatutako kokapena',
  'Próxima estación:': 'Hurrengo geltokia:', 'Cerca de': 'Non', 'Según Dbus': 'Dbus-en arabera', 'Posición': 'Kokapena',
  ' (antigua)': ' (zaharra)', 'a su hora': 'garaiz', '+{n} min de retraso': '+{n} min berandu', '{x} tarde': '{x} berandu',
  '{x} adelantado': '{x} aurreratuta', 'Línea {l}': '{l} linea', 'Línea {l} hacia {d}': '{l} linea, {d} aldera',
  // Cerca
  'Cargando las paradas…': 'Geltokiak kargatzen…', 'No hay paradas de los operadores activos.': 'Ez dago aktibatutako garraioen geltokirik.',
  'Cerca de ti: paradas a menos de 1 km de los operadores activos.': 'Zure inguruan: 1 km baino gutxiagora dauden geltokiak.',
  'Desde el punto elegido: paradas a menos de 1 km de los operadores activos.': 'Aukeratutako puntutik: 1 km baino gutxiagora dauden geltokiak.',
  'No hay muchas paradas a menos de 1 km: estas son las más cercanas.': 'Ez dago geltoki askorik 1 km baino gutxiagora: hauek dira hurbilenak.',
  'Paradas cerca de ti': 'Inguruko geltokiak', '{n} paradas cerca de ti': '{n} geltoki zure inguruan',
  '1 parada cerca de ti': 'Geltoki 1 zure inguruan', 'Toca para ver lo que falta en cada una': 'Ukitu bakoitzean zenbat falta den ikusteko',
  'Activa la ubicación para verlas': 'Aktibatu kokapena ikusteko',
  // Líneas
  'Busca una línea o un destino': 'Bilatu linea edo helmuga bat', 'Buscar línea': 'Bilatu linea',
  'Cargando líneas…': 'Lineak kargatzen…', 'No se pudieron cargar.': 'Ezin izan dira kargatu.',
  '{g} · {n} líneas': '{g} · {n} linea', '{g} · 1 línea': '{g} · linea 1', 'Resultados · {n}': 'Emaitzak · {n}',
  'Tus líneas': 'Zure lineak', 'Tus líneas ›': 'Zure lineak ›', 'Nada coincide.': 'Ez dago bat datorren ezer.',
  'Elige arriba qué transportes ver.': 'Aukeratu goian zein garraio ikusi.', '‹ Líneas': '‹ Lineak',
  'Cargando la línea…': 'Linea kargatzen…', 'No se pudo cargar la línea.': 'Ezin izan da linea kargatu.',
  'Buscando tus paradas…': 'Zure geltokiak bilatzen…', 'Hoy no tiene servicio.': 'Gaur ez du zerbitzurik.',
  'Hoy sin servicio': 'Gaur zerbitzurik gabe', 'sin más hoy': 'gaur gehiagorik ez', 'Final': 'Amaiera',
  'Activa la ubicación para ver tus paradas más cercanas y lo que falta.': 'Aktibatu kokapena zure geltoki hurbilenak eta zenbat falta den ikusteko.',
  'Cerca de ti': 'Zure inguruan', 'Todas las paradas y recorrido': 'Geltoki guztiak eta ibilbidea', 'Horario': 'Ordutegia',
  'Añadir a favoritas': 'Gogokoetara gehitu', 'Quitar de favoritas': 'Gogokoetatik kendu',
  'En el mapa': 'Mapan', 'Oculta': 'Ezkutatuta', 'Ver recorrido completo': 'Ibilbide osoa ikusi',
  // ¿A dónde vas? y ¿De dónde a dónde?
  '¿A dónde vas? Calle, lugar…': 'Nora zoaz? Kalea, lekua…', 'Cómo llegar ↗': 'Nola iritsi ↗',
  'Ver cómo llegar en Google Maps': 'Ikusi nola iritsi Google Mapsen', 'A dónde vas': 'Nora zoaz',
  '¿De dónde a dónde?': 'Nondik nora?', 'De dónde a dónde': 'Nondik nora', 'De': 'Nondik', 'A': 'Nora',
  'Estación o pueblo de origen': 'Jatorriko geltokia edo herria', '¿A dónde vas?': 'Nora zoaz?',
  'Intercambiar origen y destino': 'Jatorria eta helmuga trukatu', 'Intercambiar': 'Trukatu',
  'Buscando…': 'Bilatzen…', 'No se pudo consultar.': 'Ezin izan da kontsultatu.',
  '«{x}» es de {g}.': '«{x}» {g}(e)n dago.', 'Ver {g}': '{g} ikusi', 'No encuentro «{x}».': 'Ez dut «{x}» aurkitu.',
  'Quizá:': 'Agian:', 'hacia {d}': '{d} aldera', '{n} paradas': '{n} geltoki', '1 parada': 'geltoki 1',
  '{a} → {b}: no hay más directos hoy.': '{a} → {b}: gaur ez dago zuzeneko bidaia gehiagorik.', 'en vivo': 'zuzenean',
  // Bici
  'bici': 'bizikleta', 'bicis': 'bizikleta', '{e} eléctricas · {m} mecánicas': '{e} elektriko · {m} mekaniko',
  'anclaje libre': 'leku libre', 'anclajes libres': 'leku libre', 'Llena: no se puede dejar': 'Beteta: ezin da utzi',
  'Ahora no se pueden dejar bicis en esta estación.': 'Orain ezin da bizikletarik utzi geltoki honetan.',
  'Ahora no se puede alquilar en esta estación.': 'Orain ezin da alokatu geltoki honetan.',
  'Alquilar en la app de dBizi ›': 'Alokatu dBizi aplikazioan ›', 'Alquilar · App Store': 'Alokatu · App Store',
  'Alquilar · Google Play': 'Alokatu · Google Play', 'dBizi · {n} estaciones': 'dBizi · {n} geltoki',
  '{nombre}: {b} bicis, {h} anclajes libres': '{nombre}: {b} bizikleta, {h} leku libre',
  '{n} eléctricas': '{n} elektriko', '{n} mecánicas': '{n} mekaniko', 'dBizi · 1 estación': 'dBizi · geltoki 1',
  // Más de la ficha y de las tarjetas
  'Parada': 'Geltokia', 'Va': 'Doa', 'Autobús': 'Autobusa', 'Compartir': 'Partekatu', 'Ficha de la línea {l}': '{l} linearen fitxa',
  'Recorrido completo, todas las paradas y autobuses': 'Ibilbide osoa, geltoki eta autobus guztiak', 'Quitar la {l}': '{l} kendu',
  'Quitar de favoritas la {l}': '{l} gogokoetatik kendu', 'Sentido': 'Noranzkoa', 'Hacia {d}': '{d} aldera',
  'Ver en el mapa': 'Mapan ikusi', 'Ver recorrido completo en el mapa': 'Ibilbide osoa mapan ikusi', 'Horarios de hoy': 'Gaurko ordutegiak',
  'Viendo en el mapa {lista}. Abrir tus líneas': 'Mapan: {lista}. Zure lineak ireki',
};

/* Texto en el idioma elegido; {clave} se sustituye por datos[clave] */
function t(texto, datos) {
  let s = (idioma === 'eu' && EU[texto]) || texto;
  if (datos) s = s.replace(/\{(\w+)\}/g, (_, k) => (datos[k] ?? ''));
  return s;
}
// Número + palabra: «1 línea» / «3 líneas» (en euskera, sin plural tras el número)
const tn = (n, uno, varios, datos = {}) => t(n === 1 ? uno : varios, { n, ...datos });

/* Textos fijos de la página: se traducen al cargar (texto, placeholder, aria-label y title) */
function traducirPagina(raiz = document.body) {
  if (idioma === 'es') return;
  const recorrer = document.createTreeWalker(raiz, NodeFilter.SHOW_TEXT, {
    acceptNode: (n) => (n.parentElement.closest('script, style, [data-sin-traducir]') ? NodeFilter.FILTER_REJECT : NodeFilter.FILTER_ACCEPT) });
  const nodos = [];
  while (recorrer.nextNode()) nodos.push(recorrer.currentNode);
  for (const n of nodos) {
    const limpio = n.nodeValue.trim();
    if (limpio && EU[limpio]) n.nodeValue = n.nodeValue.replace(limpio, EU[limpio]);
  }
  for (const attr of ['placeholder', 'aria-label', 'title']) {
    raiz.querySelectorAll(`[${attr}]`).forEach((el) => { const v = el.getAttribute(attr); if (EU[v]) el.setAttribute(attr, EU[v]); });
  }
}

function cambiarIdioma(nuevo) {
  if (!IDIOMAS[nuevo] || nuevo === idioma) return;
  localStorage.setItem('plataforma.idioma', nuevo);
  location.reload();                                  // lo demás (transportes, favoritas…) está guardado en el móvil
}
