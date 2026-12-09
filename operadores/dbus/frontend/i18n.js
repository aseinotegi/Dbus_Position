/* Idiomas: castellano, euskera (7/12/2026) e inglés (8/12/2026, para quien visita Gipuzkoa).
   - La clave es el texto en castellano: lo que no tenga traducción sale en castellano (nunca un hueco). Euskera e
     inglés tienen las mismas claves (lo comprueba tests/operadores/dbus/test_frontal.py).
   - El idioma: el elegido arriba (se guarda en el móvil); si no, el del móvil: euskera → euskera; castellano, catalán
     o gallego → castellano; cualquier otro → inglés.
   - Los nombres de paradas, líneas y estaciones van como los publica cada operador.
   Traducción hecha por nosotros: conviene que la revise una persona euskaldun antes del lanzamiento. */
'use strict';

const IDIOMAS = { eu: 'Euskara', es: 'Castellano', en: 'English' };
function idiomaDelMovil(lista) {
  for (const l of lista) {
    if (/^eu\b/i.test(l)) return 'eu';
    if (/^(es|ca|gl)\b/i.test(l)) return 'es';
  }
  return lista.length ? 'en' : 'es';
}
const idioma = (() => {
  const g = localStorage.getItem('plataforma.idioma');
  if (g && IDIOMAS[g]) return g;
  return idiomaDelMovil(navigator.languages?.length ? navigator.languages : [navigator.language || '']);
})();
document.documentElement.lang = idioma;
if (localStorage.getItem('plataforma.textoGrande') === 'si') document.documentElement.classList.add('grande');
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
  'ahora': 'orain', 'Pasando': 'Pasatzen', 'en directo': 'zuzenean', 'horario': 'ordutegia', 'con retraso': 'atzeratuta', 'adelantado': 'aurreratuta',
  'Va {n} min tarde respecto a su horario; el tiempo que falta ya lo tiene en cuenta': 'Ordutegiarekiko {n} min berandu doa; falta den denborak kontuan hartzen du jada',
  'Va {n} min adelantado respecto a su horario; el tiempo que falta ya lo tiene en cuenta': 'Ordutegiarekiko {n} min aurreratuta doa; falta den denborak kontuan hartzen du jada',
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
  // Horarios de otro día
  'Horarios': 'Ordutegiak', 'Hoy': 'Gaur', 'Mañana': 'Bihar', 'Día': 'Eguna', 'Desde': 'Hemendik',
  'reducido': 'murriztua', 'sin servicio': 'zerbitzurik gabe', 'Sin servicio este día.': 'Egun honetan ez dago zerbitzurik.',
  'Servicio reducido: {n} salidas (un día normal, {m}).': 'Zerbitzu murriztua: {n} irteera (egun arrunt batean, {m}).',
  'Preparando el horario de ese día…': 'Egun horretako ordutegia prestatzen…', 'No se pudo cargar el horario.': 'Ezin izan da ordutegia kargatu.',
  'No se pudieron cargar los recorridos. Reintentando…': 'Ezin izan dira ibilbideak kargatu. Berriro saiatzen…',
};

const EN = {
  // Navegación, cabecera y menú de transportes
  'Mapa': 'Map', 'Líneas': 'Lines', 'Cerca': 'Nearby', 'Secciones': 'Sections', 'Información': 'Info',
  'Transportes': 'Transport', 'Todos': 'All', 'Ninguno': 'None', 'Qué ver en el mapa': 'What to show on the map',
  'Transportes en el mapa: {lista}': 'Transport on the map: {lista}', 'ninguno': 'none',
  'Operadores en el mapa': 'Transport on the map', 'Mapa con los autobuses': 'Transport map',
  'Mi ubicación': 'My location', 'Cerrar': 'Close', 'Parada': 'Stop', 'Créditos del mapa': 'Map credits',
  'Acerca el mapa para ver las paradas': 'Zoom in to see the stops',
  'Deja al menos un transporte en el mapa.': 'Keep at least one type of transport on the map.',
  // Transportes
  'Autobús de Donostia': 'San Sebastián city bus', 'Autobús por Gipuzkoa': 'Buses across Gipuzkoa',
  'Topo y tren': 'Topo and train', 'Cercanías': 'Commuter rail', 'Urbanos': 'Town buses', 'Bici': 'Bike',
  'dBizi y bidegorris': 'dBizi and bike lanes', 'buses': 'buses',
  // Bienvenida
  '¿Qué sueles coger?': 'What do you usually take?', 'Ver el mapa': 'Show the map', 'Ver todo': 'Show everything',
  // Ubicación y avisos
  'Buscando tu ubicación…': 'Finding your location…',
  'Ubicación desactivada: actívala en el navegador para centrar el mapa en ti.': 'Location is off: turn it on in your browser to centre the map on you.',
  'Ubicación desactivada: actívala en el navegador para ver las paradas cercanas.': 'Location is off: turn it on in your browser to see nearby stops.',
  'No se pudo obtener la ubicación. Vuelve a intentarlo en unos segundos.': 'Could not get your location. Try again in a few seconds.',
  'Este navegador no permite obtener la ubicación.': 'This browser cannot share your location.',
  'El navegador solo da la ubicación en páginas seguras (https).': 'The browser only shares your location on secure pages (https).',
  'Activa la ubicación en el navegador para ver las paradas cercanas.': 'Turn on location in your browser to see nearby stops.',
  'Sin datos nuevos: el servicio de posiciones no responde': 'No new data: the vehicle position service is not responding',
  'Sin recorridos: solo posiciones': 'No routes: positions only',
  'Sin conexión con el servidor': 'No connection to the server',
  // Avisos de los operadores
  'Avisos': 'Service alerts', '1 aviso': '1 alert', '{n} avisos': '{n} alerts', 'Más información': 'More information',
  'Hay avisos del operador': 'The operator has posted alerts', 'con avisos': 'with alerts',
  // Tiempos
  'ahora': 'now', 'Pasando': 'Arriving', 'en directo': 'live', 'horario': 'scheduled', 'con retraso': 'delayed', 'adelantado': 'early',
  'Va {n} min tarde respecto a su horario; el tiempo que falta ya lo tiene en cuenta': '{n} min behind schedule; the time shown already includes it',
  'Va {n} min adelantado respecto a su horario; el tiempo que falta ya lo tiene en cuenta': '{n} min ahead of schedule; the time shown already includes it',
  'Hora prevista con datos en directo': 'Expected time based on live data',
  'Hora del horario, sin datos en directo': 'Timetable time, no live data', '{n} min': '{n} min', 'en {n} min': 'in {n} min', 'hace <1 min': '<1 min ago',
  'hace {n} min': '{n} min ago', 'hace {n} h': '{n} h ago', '{n} min a pie': '{n} min walk',
  // Tarjetas de parada, bus y tren
  'Cargando…': 'Loading…', 'No se pudo cargar la parada.': 'Could not load the stop.',
  'Estación {n}': '{n} station', 'No hay salidas en las próximas 2 horas.': 'No departures in the next 2 hours.',
  'No hay buses de estas líneas en las próximas 2 horas.': 'No buses on these lines in the next 2 hours.',
  'Nada en las próximas 2 horas': 'Nothing in the next 2 hours', 'Sin datos ahora': 'No data right now',
  'Sin dato de puntualidad': 'No punctuality data', 'En hora': 'On time', '{n} min de retraso': '{n} min late',
  '{n} min adelantado': '{n} min early', 'Posición GPS de hace {n} min': 'GPS position from {n} min ago',
  'Posición estimada con su horario y su retraso real': 'Position estimated from its timetable and actual delay',
  'Próxima estación:': 'Next station:', 'Cerca de': 'Near', 'Según Dbus': 'According to Dbus', 'Posición': 'Position',
  ' (antigua)': ' (old)', 'a su hora': 'on time', '+{n} min de retraso': '+{n} min late', '{x} tarde': '{x} late',
  '{x} adelantado': '{x} early', 'Línea {l}': 'Line {l}', 'Línea {l} hacia {d}': 'Line {l} to {d}',
  // Cerca
  'Cargando las paradas…': 'Loading stops…', 'No hay paradas de los operadores activos.': 'No stops for the selected transport.',
  'Cerca de ti: paradas a menos de 1 km de los operadores activos.': 'Near you: stops within 1 km for the selected transport.',
  'Desde el punto elegido: paradas a menos de 1 km de los operadores activos.': 'From the chosen point: stops within 1 km for the selected transport.',
  'No hay muchas paradas a menos de 1 km: estas son las más cercanas.': 'There are few stops within 1 km: these are the closest.',
  'Paradas cerca de ti': 'Stops near you', '{n} paradas cerca de ti': '{n} stops near you',
  '1 parada cerca de ti': '1 stop near you', 'Toca para ver lo que falta en cada una': 'Tap to see what is coming at each one',
  'Activa la ubicación para verlas': 'Turn on location to see them',
  // Líneas
  'Busca una línea o un destino': 'Search line or destination', 'Buscar línea': 'Search line',
  'Cargando líneas…': 'Loading lines…', 'No se pudieron cargar.': 'Could not load them.',
  '{g} · {n} líneas': '{g} · {n} lines', '{g} · 1 línea': '{g} · 1 line', 'Resultados · {n}': 'Results · {n}',
  'Tus líneas': 'Your lines', 'Tus líneas ›': 'Your lines ›', 'Nada coincide.': 'No matches.',
  'Elige arriba qué transportes ver.': 'Choose above which transport to show.', '‹ Líneas': '‹ Lines',
  'Cargando la línea…': 'Loading the line…', 'No se pudo cargar la línea.': 'Could not load the line.',
  'Buscando tus paradas…': 'Finding your stops…', 'Hoy no tiene servicio.': 'No service today.',
  'Hoy sin servicio': 'No service today', 'sin más hoy': 'no more today', 'Final': 'Last stop',
  'Activa la ubicación para ver tus paradas más cercanas y lo que falta.': 'Turn on location to see your nearest stops and what is coming.',
  'Cerca de ti': 'Near you', 'Todas las paradas y recorrido': 'All stops and route', 'Horario': 'Timetable',
  'Añadir a favoritas': 'Add to favourites', 'Quitar de favoritas': 'Remove from favourites',
  'En el mapa': 'On the map', 'Oculta': 'Hidden', 'Ver recorrido completo': 'Show full route',
  // ¿A dónde vas? y ¿De dónde a dónde?
  '¿A dónde vas? Calle, lugar…': 'Where to? Street, place…', 'Cómo llegar ↗': 'Directions ↗',
  'Ver cómo llegar en Google Maps': 'Get directions in Google Maps', 'A dónde vas': 'Where to',
  '¿De dónde a dónde?': 'From where to where?', 'De dónde a dónde': 'From where to where', 'De': 'From', 'A': 'To',
  'Estación o pueblo de origen': 'Departure station or town', '¿A dónde vas?': 'Where are you going?',
  'Intercambiar origen y destino': 'Swap origin and destination', 'Intercambiar': 'Swap',
  'Buscando…': 'Searching…', 'No se pudo consultar.': 'Could not search.',
  '«{x}» es de {g}.': '“{x}” is served by {g}.', 'Ver {g}': 'Show {g}', 'No encuentro «{x}».': 'Cannot find “{x}”.',
  'Quizá:': 'Maybe:', 'hacia {d}': 'to {d}', '{n} paradas': '{n} stops', '1 parada': '1 stop',
  '{a} → {b}: no hay más directos hoy.': '{a} → {b}: no more direct services today.', 'en vivo': 'live',
  // Bici
  'bici': 'bike', 'bicis': 'bikes', '{e} eléctricas · {m} mecánicas': '{e} electric · {m} pedal',
  'anclaje libre': 'free dock', 'anclajes libres': 'free docks', 'Llena: no se puede dejar': 'Full: cannot return here',
  'Ahora no se pueden dejar bicis en esta estación.': 'Bikes cannot be returned at this station right now.',
  'Ahora no se puede alquilar en esta estación.': 'Bikes cannot be rented at this station right now.',
  'Alquilar en la app de dBizi ›': 'Rent in the dBizi app ›', 'Alquilar · App Store': 'Rent · App Store',
  'Alquilar · Google Play': 'Rent · Google Play', 'dBizi · {n} estaciones': 'dBizi · {n} stations',
  '{nombre}: {b} bicis, {h} anclajes libres': '{nombre}: {b} bikes, {h} free docks',
  '{n} eléctricas': '{n} electric', '{n} mecánicas': '{n} pedal', 'dBizi · 1 estación': 'dBizi · 1 station',
  // Más de la ficha y de las tarjetas
  'Va': 'Status', 'Autobús': 'Bus', 'Compartir': 'Share', 'Ficha de la línea {l}': 'Line {l} details',
  'Recorrido completo, todas las paradas y autobuses': 'Full route, all stops and buses', 'Quitar la {l}': 'Remove {l}',
  'Quitar de favoritas la {l}': 'Remove {l} from favourites', 'Sentido': 'Direction', 'Hacia {d}': 'To {d}',
  'Ver en el mapa': 'Show on the map', 'Ver recorrido completo en el mapa': 'Show full route on the map', 'Horarios de hoy': 'Today’s timetable',
  'Viendo en el mapa {lista}. Abrir tus líneas': 'Showing {lista} on the map. Open your lines',
  // Horarios de otro día
  'Horarios': 'Timetables', 'Hoy': 'Today', 'Mañana': 'Tomorrow', 'Día': 'Day', 'Desde': 'From',
  'reducido': 'reduced', 'sin servicio': 'no service', 'Sin servicio este día.': 'No service on this day.',
  'Servicio reducido: {n} salidas (un día normal, {m}).': 'Reduced service: {n} departures (a normal day has {m}).',
  'Preparando el horario de ese día…': 'Preparing the timetable for that day…', 'No se pudo cargar el horario.': 'Could not load the timetable.',
  'No se pudieron cargar los recorridos. Reintentando…': 'Could not load the routes. Retrying…',
};

const DICCIONARIOS = { eu: EU, en: EN };
const DICCIONARIO = DICCIONARIOS[idioma] || {};

/* Texto en el idioma elegido; {clave} se sustituye por datos[clave] */
function t(texto, datos) {
  let s = DICCIONARIO[texto] || texto;
  if (datos) s = s.replace(/\{(\w+)\}/g, (_, k) => (datos[k] ?? ''));
  return s;
}
// Número + palabra: «1 línea» / «3 líneas» (en euskera, sin plural tras el número; en inglés, como en castellano)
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
    if (limpio && DICCIONARIO[limpio]) n.nodeValue = n.nodeValue.replace(limpio, DICCIONARIO[limpio]);
  }
  for (const attr of ['placeholder', 'aria-label', 'title']) {
    raiz.querySelectorAll(`[${attr}]`).forEach((el) => { const v = el.getAttribute(attr); if (DICCIONARIO[v]) el.setAttribute(attr, DICCIONARIO[v]); });
  }
}

function cambiarIdioma(nuevo) {
  if (!IDIOMAS[nuevo] || nuevo === idioma) return;
  localStorage.setItem('plataforma.idioma', nuevo);
  location.reload();                                  // lo demás (transportes, favoritas…) está guardado en el móvil
}
