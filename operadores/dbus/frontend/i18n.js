/* Idiomas: castellano, euskera (7/12/2026) e inglés (8/12/2026, para quien visita Gipuzkoa). La clave es el texto en castellano: lo que
   no tenga traducción sale en castellano (nunca un hueco); euskera e inglés tienen las mismas claves (test_frontal.py). El idioma: el
   elegido arriba (se guarda en el móvil); si no, el del móvil (euskera → euskera; castellano, catalán o gallego → castellano; otro →
   inglés). Los nombres de paradas, líneas y estaciones van como los publica cada operador. Traducción nuestra: la revisa una persona
   euskaldun antes del lanzamiento. #400: cambiar de idioma no recarga la página (perdía la ubicación en uso y lo abierto). */
'use strict';

const IDIOMAS = { eu: 'Euskara', es: 'Castellano', en: 'English' };
function idiomaDelMovil(lista) {
  for (const l of lista) { if (/^eu\b/i.test(l)) return 'eu'; if (/^(es|ca|gl)\b/i.test(l)) return 'es'; }
  return lista.length ? 'en' : 'es';
}
const idiomaGuardado = localStorage.getItem('plataforma.idioma');
let idioma = IDIOMAS[idiomaGuardado] ? idiomaGuardado : idiomaDelMovil(navigator.languages?.length ? navigator.languages : [navigator.language || '']);
document.documentElement.lang = document.documentElement.dataset.idioma = idioma;
if (localStorage.getItem('plataforma.textoGrande') === 'si') document.documentElement.classList.add('grande');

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
  'Topo y tren': 'Topoa eta trena', 'Topo': 'Topoa', 'Cercanías': 'Aldiriak', 'Urbanos': 'Hiri-autobusak', 'Bici': 'Bizikleta',
  'dBizi y bidegorris': 'dBizi eta bidegorriak', 'buses': 'bus',
  // Bienvenida
  '¿Qué sueles coger?': 'Zer hartzen duzu normalean?', 'Ver el mapa': 'Mapa ikusi', 'Ver todo': 'Dena ikusi',
  // Ubicación y avisos
  'Buscando tu ubicación…': 'Zure kokapena bilatzen…',
  'Ubicación desactivada: actívala en el navegador para ver las paradas cercanas.': 'Kokapena desaktibatuta dago: aktibatu nabigatzailean inguruko geltokiak ikusteko.',
  'No se pudo obtener la ubicación. Vuelve a intentarlo en unos segundos.': 'Ezin izan da kokapena lortu. Saiatu berriro segundo batzuk barru.',
  'Este navegador no permite obtener la ubicación.': 'Nabigatzaile honek ez du kokapena lortzen uzten.',
  'El navegador solo da la ubicación en páginas seguras (https).': 'Nabigatzaileak orri seguruetan bakarrik ematen du kokapena (https).',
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
  'Toca una parada para ver todas sus salidas': 'Ukitu geltoki bat bere irteera guztiak ikusteko',
  '{n} paradas aquí': '{n} geltoki hemen', '{n} paradas aquí: {lista}': '{n} geltoki hemen: {lista}',
  'Sin dato de puntualidad': 'Puntualtasun daturik ez', 'En hora': 'Garaiz', '{n} min de retraso': '{n} min berandu',
  '{n} min adelantado': '{n} min aurreratuta', 'Posición GPS de hace {n} min': 'Duela {n} min-ko GPS kokapena',
  'Posición estimada con su horario y su retraso real': 'Ordutegitik eta benetako atzerapenetik kalkulatutako kokapena',
  'Próxima estación:': 'Hurrengo geltokia:', 'Cerca de': 'Non', 'Según Dbus': 'Dbus-en arabera', 'Posición': 'Kokapena',
  ' (antigua)': ' (zaharra)', 'a su hora': 'garaiz', '+{n} min de retraso': '+{n} min berandu', '{x} tarde': '{x} berandu',
  '{x} adelantado': '{x} aurreratuta', 'Línea {l}': '{l} linea', 'Línea {l} hacia {d}': '{l} linea, {d} aldera',
  // Cerca
  'Cargando las paradas…': 'Geltokiak kargatzen…', 'No hay paradas de los operadores activos.': 'Ez dago aktibatutako garraioen geltokirik.',
  'No hay muchas paradas a menos de 1 km: estas son las más cercanas.': 'Ez dago geltoki askorik 1 km baino gutxiagora: hauek dira hurbilenak.',
  'Paradas cerca de ti': 'Inguruko geltokiak', '{n} paradas cerca de ti': '{n} geltoki zure inguruan',
  '1 parada cerca de ti': 'Geltoki 1 zure inguruan',
  'Activa la ubicación para verlas': 'Aktibatu kokapena ikusteko',
  // Líneas
  'Busca una línea o un destino': 'Bilatu linea edo helmuga bat', 'Buscar línea': 'Bilatu linea',
  'Cargando líneas…': 'Lineak kargatzen…', 'No se pudieron cargar.': 'Ezin izan dira kargatu.',
  '{g} · {n} líneas': '{g} · {n} linea', '{g} · 1 línea': '{g} · linea 1', 'Resultados · {n}': 'Emaitzak · {n}',
  'Tus paradas': 'Zure geltokiak', 'Quitar de tus paradas': 'Kendu zure geltokietatik', 'Añadir a tus paradas': 'Gehitu zure geltokietara',
  'Sin salidas próximas': 'Ez dago hurbileko irteerarik', 'No se pudo guardar la parada en este móvil': 'Ezin izan da geltokia mugikor honetan gorde', 'a menos de {r}': '{r} baino gutxiago', 'Desde el punto elegido': 'Aukeratutako puntutik',
  'Máximo {n} paradas guardadas': 'Gehienez {n} geltoki gorde daitezke',
  'Máximo {n} líneas guardadas': 'Gehienez {n} linea gorde daitezke', 'No se pudo guardar la línea en este móvil': 'Ezin izan da linea mugikor honetan gorde',
  'Ver en el mapa: {fila}': 'Ikusi mapan: {fila}', 'Abrir la parada: {fila}': 'Ireki geltokia: {fila}',
  'Ya ha pasado · seguir el siguiente ({n} min)': 'Jada pasatu da · jarraitu hurrengoari ({n} min)', 'Ya ha pasado': 'Jada pasatu da',
  'Sin posición en directo · según horario {hora}': 'Zuzeneko kokapenik ez · ordutegiaren arabera {hora}', 'Sin posición en directo · según horario': 'Zuzeneko kokapenik ez · ordutegiaren arabera',
  'Tus líneas': 'Zure lineak', 'Nada coincide.': 'Ez dago bat datorren ezer.',
  'Elige arriba qué transportes ver.': 'Aukeratu goian zein garraio ikusi.', '‹ Líneas': '‹ Lineak',
  'Cargando la línea…': 'Linea kargatzen…', 'No se pudo cargar la línea.': 'Ezin izan da linea kargatu.',
  'Buscando tus paradas…': 'Zure geltokiak bilatzen…', 'Hoy no tiene servicio.': 'Gaur ez du zerbitzurik.',
  'Hoy sin servicio': 'Gaur zerbitzurik gabe', 'sin más hoy': 'gaur gehiagorik ez', 'Final': 'Amaiera',
  'Activa la ubicación para ver tus paradas más cercanas y lo que falta.': 'Aktibatu kokapena zure geltoki hurbilenak eta zenbat falta den ikusteko.',
  'Cerca de ti': 'Zure inguruan', 'Todas las paradas y recorrido': 'Geltoki guztiak eta ibilbidea', 'Horario': 'Ordutegia',
  'Añadir a favoritas': 'Gogokoetara gehitu', 'Quitar de favoritas': 'Gogokoetatik kendu',
  'En el mapa': 'Mapan', 'Ver recorrido completo': 'Ibilbide osoa ikusi',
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
  // P1 (10/12/2026): textos que salían en castellano. Euskera pendiente de revisión humana (B6).
  'Acerca de los datos': 'Datuei buruz', 'Diagnóstico de datos': 'Datuen diagnostikoa', 'Acercar': 'Hurbildu', 'Alejar': 'Urrundu',
  // #349 frontend-cerca: asa de la hoja y distancia de cada parada
  'Ubicación actual': 'Uneko kokapena', /* #386, euskera B6 */ 'Desde dónde': 'Nondik', 'A dónde': 'Nora', 'Seleccionar en el mapa': 'Aukeratu mapan', 'Confirmar': 'Berretsi', 'Mueve el mapa para elegir el punto': 'Mugitu mapa puntua aukeratzeko', 'Zona aproximada (±{d})': 'Gutxi gorabeherako eremua (±{d})', 'Destinos recientes': 'Azken helmugak', 'Borrar recientes': 'Ezabatu azkenak', 'Cerca de {sitio}': '{sitio} inguruan', 'Cerca del punto del mapa': 'Mapako puntuaren inguruan', 'Dinos dónde estás para ver paradas': 'Esan non zauden geltokiak ikusteko', 'Sin conexión: no se puede buscar. Elige uno de estos.': 'Konexiorik gabe: ezin da bilatu. Aukeratu hauetako bat.', 'Sin conexión: no se puede buscar.': 'Konexiorik gabe: ezin da bilatu.', 'Mostrar la lista': 'Erakutsi zerrenda', 'Ampliar la lista': 'Handitu zerrenda', 'Recoger la lista': 'Bildu zerrenda', 'a {h}': '{h} urrun', '{h} a pie': '{h} oinez', 'Buses': 'Autobusak',
  'Mover el bus según su posición estimada': 'Mugitu autobusa aurreikusitako kokapenaren arabera',
  '(el GPS de Dbus llega con ~2 min de retraso: el autobús se dibuja donde estará ahora según los tiempos de cada tramo; el punto pequeño es el último GPS. Nunca retrocede ni se adelanta más de 5 paradas. Desactivado: el bus se queda en el último GPS.)': '(Dbusen GPSa ~2 minutu berandu iristen da: autobusa orain egongo den lekuan marrazten da, tarte bakoitzaren denboren arabera; puntu txikia azken GPSa da. Ez da inoiz atzera egiten, ezta 5 geltoki baino gehiago aurreratzen ere. Desaktibatuta: autobusa azken GPSan geratzen da.)',
  'Datos:': 'Datuak:', 'Mapa ©': 'Mapa ©',
  'No es una app oficial de los operadores. Los autobuses de Dbus se dibujan donde estarán según su último GPS.': 'Ez da operadoreen aplikazio ofiziala. Dbuseko autobusak azken GPSaren arabera egongo diren lekuan marrazten dira.',
  'Datos: Open Data Euskadi · Moveuskadi': 'Datuak: Open Data Euskadi · Moveuskadi', 'Bici: dBizi': 'Bizikleta: dBizi',
  'Ningún vehículo ahora': 'Ibilgailurik ez orain', 'tus líneas': 'zure lineak', 'todas las líneas': 'linea guztiak', 'y': 'eta',
  '1 autobús': 'autobus 1', '{n} autobuses': '{n} autobus', '1 tren': 'tren 1', '{n} trenes': '{n} tren',
  '{n} con posición antigua': '{n} kokapen zaharrarekin', 'Toca para ver la lista': 'Ukitu zerrenda ikusteko',
  '{x}: solo horario, sin posición en vivo': '{x}: ordutegia bakarrik, zuzeneko kokapenik gabe',
  'Consultando…': 'Kontsultatzen…', 'No hay autobuses publicados ahora para esta selección (fuera de horario o fallo de la fuente).': 'Ez dago autobusik argitaratuta une honetan hautapen honetarako (ordutegitik kanpo edo iturriaren akatsa).',
  'Cerca de {p}': '{p} ondoan', 'Bus {id}': 'Autobusa {id}', 'Mis líneas': 'Nire lineak',
  'Bus, tren y bici de Gipuzkoa, en tiempo real': 'Gipuzkoako autobusa, trena eta bizikleta, denbora errealean',
  'Enlace copiado: ábrelo en el otro móvil para añadir tus favoritas.': 'Esteka kopiatu da: ireki beste mugikorrean zure gogokoak gehitzeko.',
  'Copia este enlace y ábrelo en el otro móvil:': 'Kopiatu esteka hau eta ireki beste mugikorrean:', 'Esas favoritas ya las tenías.': 'Gogoko horiek bazenituen jada.',
  'Añadida 1 favorita.': 'Gogoko 1 gehitu da.', 'Añadidas {n} favoritas.': '{n} gogoko gehitu dira.',
  // Planificador (aparcado)
  'Este navegador no da la ubicación aquí: escribe una parada o un municipio.': 'Nabigatzaile honek ez du hemen kokapena ematen: idatzi geltoki bat edo udalerri bat.',
  'No se pudo obtener la ubicación: escribe una parada o un municipio.': 'Ezin izan da kokapena lortu: idatzi geltoki bat edo udalerri bat.',
  'Escribe de dónde sales y a dónde vas.': 'Idatzi nondik irteten zaren eta nora zoazen.', 'No se pudo calcular el viaje.': 'Ezin izan da bidaia kalkulatu.',
  'El planificador no responde. Inténtalo de nuevo en unos segundos.': 'Planifikatzaileak ez du erantzuten. Saiatu berriro segundo batzuk barru.',
  'andando': 'oinez', 'en tiempo real': 'denbora errealean', 'tiempo real parcial': 'denbora erreal partziala', 'horario programado': 'ordutegi programatua',
  'programado: este viaje no publica tiempo real': 'programatua: bidaia honek ez du denbora errealik argitaratzen', 'en hora': 'orduan',
  '{d} min tarde (programado {h})': '{d} min berandu (programatua {h})', '{d} min antes (programado {h})': '{d} min lehenago (programatua {h})',
  'Horas previstas con el tiempo real de {x}. Lurraldebus y los urbanos aún no lo publican: su hora es la programada.': '{x} operadorearen denbora errealarekin aurreikusitako orduak. Lurraldebusek eta hiri-autobusek oraindik ez dute argitaratzen: haien ordua programatua da.',
  'Sin tiempo real en este momento: horas programadas.': 'Une honetan denbora errealik ez: ordu programatuak.', 'No hay viajes en las próximas horas.': 'Ez dago bidaiarik hurrengo orduetan.',
  // B2 (10/12/2026): búhos. Euskera pendiente de revisión humana (B6).
  'Búhos': 'Hontzak', 'Sin servicio hoy · horario del {d}': 'Gaur zerbitzurik ez · {d}ko ordutegia', 'Esta línea no tiene servicio en los próximos días.': 'Linea honek ez du zerbitzurik hurrengo egunetan.', 'Estamos preparando la línea: vuelve a intentarlo en un momento.': 'Linea prestatzen ari gara: saiatu berriro une batean.', 'Próximo servicio: {d}': 'Hurrengo zerbitzua: {d}', 'Solo madrugadas de fin de semana y festivos': 'Asteburuetako eta jaiegunetako goizaldeetan bakarrik',
  // F2 (11/12/2026): pestaña Favoritos. Euskera pendiente de revisión humana (B6).
  'Favoritos': 'Gogokoak', 
  'Toca la ★ en una parada para tenerla aquí.': 'Ukitu ★ geltoki batean hemen izateko.', 'Toca la ★ en la ficha de una línea para tenerla aquí.': 'Ukitu ★ linea baten fitxan hemen izateko.',
  'Viendo en el mapa': 'Mapan ikusten', 'Ver tus favoritos': 'Ikusi zure gogokoak', 'Tus paradas y líneas guardadas están ahora en Favoritos': 'Gorde dituzun geltokiak eta lineak orain Gogokoak atalean daude',
  'Ver': 'Ikusi', 'Deshacer': 'Desegin', 'Parada quitada': 'Geltokia kendu da', 'Línea quitada': 'Linea kendu da', 'No caben {n} más: máximo {max} líneas.': 'Ez dira {n} gehiago sartzen: gehienez {max} linea.', 'No cabe 1 más: máximo {max} líneas.': 'Ez da 1 gehiago sartzen: gehienez {max} linea.',
  'Aquí estarán tus paradas y tus líneas': 'Hemen egongo dira zure geltokiak eta lineak', 'Toca la ★ de una parada o de una línea para tenerlas siempre a mano. Se guardan solo en este móvil.': 'Ukitu geltoki edo linea baten ★ beti eskura izateko. Mugikor honetan bakarrik gordetzen dira.', 'Ver paradas cerca': 'Ikusi inguruko geltokiak', 'Ver líneas': 'Ikusi lineak',
  // A9-1 (#176): Cerca desde un lugar elegido. Euskera pendiente de revisión humana (B6).
  'Sin tu ubicación: elige un lugar': 'Kokapenik gabe: aukeratu leku bat', 'Fuera de Gipuzkoa: elige un lugar': 'Gipuzkoatik kanpo: aukeratu leku bat', 'No tenemos permiso para usar tu ubicación. Puedes darlo en los ajustes; mientras tanto, elige un lugar.': 'Ez dugu zure kokapena erabiltzeko baimenik. Ezarpenetan eman dezakezu; bitartean, aukeratu leku bat.', 'No hemos podido obtener tu ubicación. Vuelve a intentarlo o elige un lugar.': 'Ezin izan dugu zure kokapena lortu. Saiatu berriro edo aukeratu leku bat.', 'Aquí no se puede obtener la ubicación: elige un lugar.': 'Hemen ezin da kokapena lortu: aukeratu leku bat.', 'Estás fuera de Gipuzkoa: elige un lugar para ver sus paradas.': 'Gipuzkoatik kanpo zaude: aukeratu leku bat bertako geltokiak ikusteko.', 'Centro del mapa': 'Maparen erdigunea', '1 parada cerca del lugar elegido': 'Geltoki 1 aukeratutako lekuaren inguruan', '{n} paradas cerca del lugar elegido': '{n} geltoki aukeratutako lekuaren inguruan', 'Lugar elegido': 'Aukeratutako lekua', 'Estás aquí': 'Hemen zaude', 'Ubicación elegida': 'Aukeratutako kokapena',
  // F5 (#180): el mapa lo enseña todo salvo lo que elijas. Euskera pendiente de revisión humana (B6).
  'Línea {l} en el mapa': '{l} linea mapan', 'Elige cuáles ves en el mapa. Sin ninguna, el mapa lo enseña todo.': 'Aukeratu zein ikusi mapan. Bat ere ez badago, mapak dena erakusten du.', 'Quitar del mapa: {lista}': 'Kendu mapatik: {lista}', 'El mapa vuelve a enseñarlo todo': 'Mapak dena erakusten du berriro',
  // «¿A dónde vas?» (#203). Euskera pendiente de revisión humana (B6).
  /* #294 (#295–#299), origen único; euskera B6 */ 'Junto a {parada}': '{parada} ondoan', 'Punto del mapa': 'Mapako puntua', 'Tu ubicación es aproximada (±{d}). Dinos dónde estás.': 'Zure kokapena gutxi gorabeherakoa da (±{d}). Esan non zauden.', 'Afinar': 'Zehaztu', 'Tu ubicación es aproximada (±{d}).': 'Zure kokapena gutxi gorabeherakoa da (±{d}).', 'Para afinar, activa la ubicación precisa del móvil.': 'Zehazteko, aktibatu mugikorraren kokapen zehatza.',
  'Zona aproximada': 'Gutxi gorabeherako eremua', '1 parada cerca de tu zona aproximada': 'Geltoki 1 zure gutxi gorabeherako eremuaren inguruan', '{n} paradas cerca de tu zona aproximada': '{n} geltoki zure gutxi gorabeherako eremuaren inguruan', 'La ubicación está desactivada. Puedes activarla en los ajustes o elegir un lugar.': 'Kokapena desaktibatuta dago. Ezarpenetan aktiba dezakezu, edo aukeratu leku bat.', 'Ahora usamos tu ubicación': 'Orain zure kokapena erabiltzen dugu', 'Garaiz solo cubre Gipuzkoa. Elige un punto dentro.': 'Garaizek Gipuzkoa bakarrik hartzen du. Aukeratu barruko puntu bat.',
  '¿A dónde vas?': 'Nora zoaz?', 'Borrar el destino': 'Helmuga ezabatu',
  'Cuándo': 'Noiz', 'Salir ahora': 'Orain irten', 'Listo': 'Eginda', /* #387, euskera B6 */ 'Dentro de 30 minutos': '30 minutu barru', 'Dentro de 1 hora': 'Ordubete barru', 'Salir a las…': 'Irteteko ordua…', 'Hora de salida': 'Irteteko ordua',
  'Ver el primero del día siguiente': 'Hurrengo eguneko lehena ikusi', 'Elige desde dónde sales.': 'Aukeratu nondik irtengo zaren.',
  'Esa hora ya ha pasado hoy: te enseñamos mañana.': 'Ordu hori gaur pasatu da: biharkoa erakusten dizugu.', 'Preparando ese día…': 'Egun hori prestatzen…',
  '1 opción': '1 aukera', '{n} opciones': '{n} aukera', 'No hay viajes ese día a partir de esa hora.': 'Ez dago bidaiarik egun horretan ordu horretatik aurrera.',
  '(+1 día)': '(+1 egun)', 'desde {p}': 'hemendik: {p}', 'llegas {h}': 'iritsiera {h}',
  // La fila de cada opción (#234). Euskera pendiente de revisión humana (B6).
  'Llega antes': 'Lehenago iristen da', 'Sin transbordo': 'Aldaketarik gabe', 'Menos transbordos': 'Aldaketa gutxiago', 'A pie': 'Oinez',
  'Sal a las {h}': 'Irteera {h}', 'Hora de salir pasada': 'Irteera-ordua igarota', 'Hora de salir pasada.': 'Irteera-ordua igarota.', 'Actualizar: hay opciones con la hora de salir pasada': 'Eguneratu: irteera-ordua igarota duten aukerak daude', 'Actualizar': 'Eguneratu', 'Algunas opciones ya no dan tiempo.': 'Aukera batzuek ez dute denborarik ematen jada.', '{h} h {m} min': '{h} h {m} min', '{h} h': '{h} h',
  'Las horas «{x}» llevan tiempo real; el resto, según horario.': '«{x}» orduek denbora erreala dute; gainerakoak, ordutegiaren araberakoak dira.',
  'Horas según horario. El tiempo real aparece cuando el bus está en marcha.': 'Orduak ordutegiaren araberakoak dira. Denbora erreala autobusa martxan dagoenean agertzen da.',
  'parada': 'geltokia', 'estación': 'geltokia (trena)', 'calle': 'kalea', 'barrio': 'auzoa', 'municipio': 'udalerria', 'lugar': 'lekua',
  '1 resultado': 'Emaitza 1', '{n} resultados': '{n} emaitza', 'Sin resultados. Prueba con otro nombre.': 'Ez dago emaitzarik. Saiatu beste izen batekin.',
  'No se pudo buscar. Inténtalo de nuevo.': 'Ezin izan da bilatu. Saiatu berriro.',
  // Estados de carga y de error (#140). Euskera pendiente de revisión humana (B6): «{n} min-ko» va con espacio duro (\u00a0) y guion que no parte (\u2011) para no cortarse; revisar la forma.
  'Sin conexión': 'Konexiorik gabe', 'El servidor no responde': 'Zerbitzariak ez du erantzuten', 'Servidor ocupado': 'Zerbitzaria lanpetuta',
  'Servidor ocupado: prueba en {n}\u00a0s': 'Zerbitzaria lanpetuta: saiatu {n}\u00a0s barru', 'Reintentar': 'Berriro saiatu',
  'Datos de hace menos de 1\u00a0min': 'Duela minutu bat baino gutxiagoko datuak', 'Datos de hace {n}\u00a0min': 'Duela {n}\u00a0min\u2011ko datuak', 'Datos de hace {n}\u00a0h': 'Duela {n}\u00a0h\u2011ko datuak',
  /* #349, chincheta y ⌖ sin permiso */ 'Fuera de Gipuzkoa': 'Gipuzkoatik kanpo', 'Cancelar': 'Utzi', 'Activar ubicación': 'Aktibatu kokapena', 'Ubicación desactivada': 'Kokapena desaktibatuta', 'Ajustes › Aplicaciones › Garaiz › Permisos › Ubicación': 'Ezarpenak › Aplikazioak › Garaiz › Baimenak › Kokapena', 'Ajustes › Privacidad y seguridad › Localización › Garaiz': 'Ezarpenak › Pribatutasuna eta segurtasuna › Kokapen-zerbitzuak › Garaiz', 'Candado de la barra de direcciones › Ubicación › Permitir': 'Helbide-barrako giltzarrapoa › Kokapena › Baimendu',
  /* #391 (C2), el bus de una línea en la ficha de parada; euskera B6 */ 'A {n} paradas · en directo': '{n} geltokira · zuzenean', 'A 1 parada · en directo': 'Geltoki batera · zuzenean', 'Llegando': 'Iristen', 'Antes termina su viaje anterior': 'Lehenik aurreko bidaia amaitzen du', 'Ahora no hay ningún bus de la {l} en camino hacia esta parada.': 'Orain ez dago {l} lineako autobusik geltoki honetara bidean.', 'Ahora no hay ningún tren de la {l} en camino hacia esta estación.': 'Orain ez dago {l} lineako trenik geltoki honetara bidean.', 'Sin posición en directo': 'Zuzeneko kokapenik ez', /* #391 E */ 'Ver {p} en el mapa': '{p} mapan ikusi',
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
  'Topo y tren': 'Topo and train', 'Topo': 'Topo', 'Cercanías': 'Commuter rail', 'Urbanos': 'Town buses', 'Bici': 'Bike',
  'dBizi y bidegorris': 'dBizi and bike lanes', 'buses': 'buses',
  // Bienvenida
  '¿Qué sueles coger?': 'What do you usually take?', 'Ver el mapa': 'Show the map', 'Ver todo': 'Show everything',
  // Ubicación y avisos
  'Buscando tu ubicación…': 'Finding your location…',
  'Ubicación desactivada: actívala en el navegador para ver las paradas cercanas.': 'Location is off: turn it on in your browser to see nearby stops.',
  'No se pudo obtener la ubicación. Vuelve a intentarlo en unos segundos.': 'Could not get your location. Try again in a few seconds.',
  'Este navegador no permite obtener la ubicación.': 'This browser cannot share your location.',
  'El navegador solo da la ubicación en páginas seguras (https).': 'The browser only shares your location on secure pages (https).',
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
  'Toca una parada para ver todas sus salidas': 'Tap a stop to see all its departures',
  '{n} paradas aquí': '{n} stops here', '{n} paradas aquí: {lista}': '{n} stops here: {lista}',
  'Sin dato de puntualidad': 'No punctuality data', 'En hora': 'On time', '{n} min de retraso': '{n} min late',
  '{n} min adelantado': '{n} min early', 'Posición GPS de hace {n} min': 'GPS position from {n} min ago',
  'Posición estimada con su horario y su retraso real': 'Position estimated from its timetable and actual delay',
  'Próxima estación:': 'Next station:', 'Cerca de': 'Near', 'Según Dbus': 'According to Dbus', 'Posición': 'Position',
  ' (antigua)': ' (old)', 'a su hora': 'on time', '+{n} min de retraso': '+{n} min late', '{x} tarde': '{x} late',
  '{x} adelantado': '{x} early', 'Línea {l}': 'Line {l}', 'Línea {l} hacia {d}': 'Line {l} to {d}',
  // Cerca
  'Cargando las paradas…': 'Loading stops…', 'No hay paradas de los operadores activos.': 'No stops for the selected transport.',
  'No hay muchas paradas a menos de 1 km: estas son las más cercanas.': 'There are few stops within 1 km: these are the closest.',
  'Paradas cerca de ti': 'Stops near you', '{n} paradas cerca de ti': '{n} stops near you',
  '1 parada cerca de ti': '1 stop near you',
  'Activa la ubicación para verlas': 'Turn on location to see them',
  // Líneas
  'Busca una línea o un destino': 'Search line or destination', 'Buscar línea': 'Search line',
  'Cargando líneas…': 'Loading lines…', 'No se pudieron cargar.': 'Could not load them.',
  '{g} · {n} líneas': '{g} · {n} lines', '{g} · 1 línea': '{g} · 1 line', 'Resultados · {n}': 'Results · {n}',
  'Tus paradas': 'Your stops', 'Quitar de tus paradas': 'Remove from your stops', 'Añadir a tus paradas': 'Add to your stops',
  'Sin salidas próximas': 'No upcoming departures', 'No se pudo guardar la parada en este móvil': 'Could not save the stop on this phone', 'a menos de {r}': 'within {r}', 'Desde el punto elegido': 'From the chosen point',
  'Máximo {n} paradas guardadas': 'Up to {n} stops can be saved',
  'Máximo {n} líneas guardadas': 'Up to {n} lines can be saved', 'No se pudo guardar la línea en este móvil': 'Could not save the line on this phone',
  'Ver en el mapa: {fila}': 'Show on map: {fila}', 'Abrir la parada: {fila}': 'Open the stop: {fila}',
  'Ya ha pasado · seguir el siguiente ({n} min)': 'Already gone · follow the next one ({n} min)', 'Ya ha pasado': 'Already gone',
  'Sin posición en directo · según horario {hora}': 'No live position · scheduled {hora}', 'Sin posición en directo · según horario': 'No live position · scheduled',
  'Tus líneas': 'Your lines', 'Nada coincide.': 'No matches.',
  'Elige arriba qué transportes ver.': 'Choose above which transport to show.', '‹ Líneas': '‹ Lines',
  'Cargando la línea…': 'Loading the line…', 'No se pudo cargar la línea.': 'Could not load the line.',
  'Buscando tus paradas…': 'Finding your stops…', 'Hoy no tiene servicio.': 'No service today.',
  'Hoy sin servicio': 'No service today', 'sin más hoy': 'no more today', 'Final': 'Last stop',
  'Activa la ubicación para ver tus paradas más cercanas y lo que falta.': 'Turn on location to see your nearest stops and what is coming.',
  'Cerca de ti': 'Near you', 'Todas las paradas y recorrido': 'All stops and route', 'Horario': 'Timetable',
  'Añadir a favoritas': 'Add to favourites', 'Quitar de favoritas': 'Remove from favourites',
  'En el mapa': 'On the map', 'Ver recorrido completo': 'Show full route',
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
  // P1 (10/12/2026): textos que salían en castellano
  'Acerca de los datos': 'About the data', 'Diagnóstico de datos': 'Data diagnostics', 'Acercar': 'Zoom in', 'Alejar': 'Zoom out',
  // #349 frontend-cerca: asa de la hoja y distancia de cada parada
  'Ubicación actual': 'Current location', 'Desde dónde': 'From', 'A dónde': 'To', 'Seleccionar en el mapa': 'Choose on map', 'Confirmar': 'Confirm', 'Mueve el mapa para elegir el punto': 'Move the map to choose the point', 'Zona aproximada (±{d})': 'Approximate area (±{d})', 'Destinos recientes': 'Recent destinations', 'Borrar recientes': 'Clear recent', 'Cerca de {sitio}': 'Near {sitio}', 'Cerca del punto del mapa': 'Near the point on the map', 'Dinos dónde estás para ver paradas': 'Tell us where you are to see stops', 'Sin conexión: no se puede buscar. Elige uno de estos.': 'No connection: search is unavailable. Choose one of these.', 'Sin conexión: no se puede buscar.': 'No connection: search is unavailable.', 'Mostrar la lista': 'Show the list', 'Ampliar la lista': 'Expand the list', 'Recoger la lista': 'Collapse the list', 'a {h}': '{h} away', '{h} a pie': '{h} walk', 'Buses': 'Buses',
  'Mover el bus según su posición estimada': 'Move the bus to its estimated position',
  '(el GPS de Dbus llega con ~2 min de retraso: el autobús se dibuja donde estará ahora según los tiempos de cada tramo; el punto pequeño es el último GPS. Nunca retrocede ni se adelanta más de 5 paradas. Desactivado: el bus se queda en el último GPS.)': '(Dbus GPS arrives about 2 min late: the bus is drawn where it should be now, based on the time of each section; the small dot is the last GPS. It never moves backwards or ahead by more than 5 stops. Off: the bus stays at its last GPS.)',
  'Datos:': 'Data:', 'Mapa ©': 'Map ©',
  'No es una app oficial de los operadores. Los autobuses de Dbus se dibujan donde estarán según su último GPS.': 'Not an official operator app. Dbus buses are drawn where they should be based on their last GPS.',
  'Datos: Open Data Euskadi · Moveuskadi': 'Data: Open Data Euskadi · Moveuskadi', 'Bici: dBizi': 'Bike: dBizi',
  'Ningún vehículo ahora': 'No vehicles now', 'tus líneas': 'your lines', 'todas las líneas': 'all lines', 'y': 'and',
  '1 autobús': '1 bus', '{n} autobuses': '{n} buses', '1 tren': '1 train', '{n} trenes': '{n} trains',
  '{n} con posición antigua': '{n} with an old position', 'Toca para ver la lista': 'Tap to see the list',
  '{x}: solo horario, sin posición en vivo': '{x}: timetable only, no live position',
  'Consultando…': 'Checking…', 'No hay autobuses publicados ahora para esta selección (fuera de horario o fallo de la fuente).': 'No buses are published right now for this selection (outside service hours or a source failure).',
  'Cerca de {p}': 'Near {p}', 'Bus {id}': 'Bus {id}', 'Mis líneas': 'My lines',
  'Bus, tren y bici de Gipuzkoa, en tiempo real': 'Bus, train and bike in Gipuzkoa, in real time',
  'Enlace copiado: ábrelo en el otro móvil para añadir tus favoritas.': 'Link copied: open it on the other phone to add your favourites.',
  'Copia este enlace y ábrelo en el otro móvil:': 'Copy this link and open it on the other phone:', 'Esas favoritas ya las tenías.': 'You already had those favourites.',
  'Añadida 1 favorita.': 'Added 1 favourite.', 'Añadidas {n} favoritas.': 'Added {n} favourites.',
  // Planificador (aparcado)
  'Este navegador no da la ubicación aquí: escribe una parada o un municipio.': 'This browser cannot give your location here: type a stop or a town.',
  'No se pudo obtener la ubicación: escribe una parada o un municipio.': 'Could not get your location: type a stop or a town.',
  'Escribe de dónde sales y a dónde vas.': 'Type where you are leaving from and where you are going.', 'No se pudo calcular el viaje.': 'Could not work out the trip.',
  'El planificador no responde. Inténtalo de nuevo en unos segundos.': 'The planner is not responding. Try again in a few seconds.',
  'andando': 'walking', 'en tiempo real': 'real time', 'tiempo real parcial': 'partly real time', 'horario programado': 'scheduled timetable',
  'programado: este viaje no publica tiempo real': 'scheduled: this trip does not publish real time', 'en hora': 'on time',
  '{d} min tarde (programado {h})': '{d} min late (scheduled {h})', '{d} min antes (programado {h})': '{d} min early (scheduled {h})',
  'Horas previstas con el tiempo real de {x}. Lurraldebus y los urbanos aún no lo publican: su hora es la programada.': 'Times predicted with real-time data from {x}. Lurraldebus and the town buses do not publish it yet: their time is the scheduled one.',
  'Sin tiempo real en este momento: horas programadas.': 'No real time right now: scheduled times.', 'No hay viajes en las próximas horas.': 'No trips in the next few hours.',
  // B2 (10/12/2026): búhos. Euskera pendiente de revisión humana (B6).
  'Búhos': 'Night buses', 'Sin servicio hoy · horario del {d}': 'No service today · timetable for {d}', 'Esta línea no tiene servicio en los próximos días.': 'This line has no service in the coming days.', 'Estamos preparando la línea: vuelve a intentarlo en un momento.': 'We are preparing the line: try again in a moment.', 'Próximo servicio: {d}': 'Next service: {d}', 'Solo madrugadas de fin de semana y festivos': 'Early mornings on weekends and public holidays only',
  // F2 (11/12/2026): pestaña Favoritos
  'Favoritos': 'Favourites', 
  'Toca la ★ en una parada para tenerla aquí.': 'Tap ★ on a stop to keep it here.', 'Toca la ★ en la ficha de una línea para tenerla aquí.': 'Tap ★ on a line page to keep it here.',
  'Viendo en el mapa': 'Showing on the map', 'Ver tus favoritos': 'See your favourites', 'Tus paradas y líneas guardadas están ahora en Favoritos': 'Your saved stops and lines are now in Favourites',
  'Ver': 'View', 'Deshacer': 'Undo', 'Parada quitada': 'Stop removed', 'Línea quitada': 'Line removed', 'No caben {n} más: máximo {max} líneas.': '{n} more do not fit: the limit is {max} lines.', 'No cabe 1 más: máximo {max} líneas.': '1 more does not fit: the limit is {max} lines.',
  'Aquí estarán tus paradas y tus líneas': 'Your stops and lines will be here', 'Toca la ★ de una parada o de una línea para tenerlas siempre a mano. Se guardan solo en este móvil.': 'Tap the ★ on a stop or a line to keep it at hand. They are saved only on this phone.', 'Ver paradas cerca': 'See nearby stops', 'Ver líneas': 'See lines',
  // A9-1 (#176): Cerca desde un lugar elegido. Euskera pendiente de revisión humana (B6).
  'Sin tu ubicación: elige un lugar': 'No location: choose a place', 'Fuera de Gipuzkoa: elige un lugar': 'Outside Gipuzkoa: choose a place', 'No tenemos permiso para usar tu ubicación. Puedes darlo en los ajustes; mientras tanto, elige un lugar.': 'We don\'t have permission to use your location. You can allow it in settings; meanwhile, choose a place.', 'No hemos podido obtener tu ubicación. Vuelve a intentarlo o elige un lugar.': 'We could not get your location. Try again or choose a place.', 'Aquí no se puede obtener la ubicación: elige un lugar.': 'Location is not available here: choose a place.', 'Estás fuera de Gipuzkoa: elige un lugar para ver sus paradas.': 'You are outside Gipuzkoa: choose a place to see its stops.', 'Centro del mapa': 'Centre of the map', '1 parada cerca del lugar elegido': '1 stop near the chosen place', '{n} paradas cerca del lugar elegido': '{n} stops near the chosen place', 'Lugar elegido': 'Chosen place', 'Estás aquí': 'You are here', 'Ubicación elegida': 'Chosen location',
  // F5 (#180): el mapa lo enseña todo salvo lo que elijas. Euskera pendiente de revisión humana (B6).
  'Línea {l} en el mapa': 'Line {l} on the map', 'Elige cuáles ves en el mapa. Sin ninguna, el mapa lo enseña todo.': 'Choose which ones to show on the map. With none, the map shows everything.', 'Quitar del mapa: {lista}': 'Remove from the map: {lista}', 'El mapa vuelve a enseñarlo todo': 'The map shows everything again',
  // «¿A dónde vas?» (#203)
  /* #294 (#295–#299), origen único; euskera B6 */ 'Junto a {parada}': 'Next to {parada}', 'Punto del mapa': 'Point on the map', 'Tu ubicación es aproximada (±{d}). Dinos dónde estás.': 'Your location is approximate (±{d}). Tell us where you are.', 'Afinar': 'Refine', 'Tu ubicación es aproximada (±{d}).': 'Your location is approximate (±{d}).', 'Para afinar, activa la ubicación precisa del móvil.': 'To refine, turn on precise location on your phone.',
  'Zona aproximada': 'Approximate area', '1 parada cerca de tu zona aproximada': '1 stop near your approximate area', '{n} paradas cerca de tu zona aproximada': '{n} stops near your approximate area', 'La ubicación está desactivada. Puedes activarla en los ajustes o elegir un lugar.': 'Location is off. Turn it on in settings, or choose a place.', 'Ahora usamos tu ubicación': 'Now using your location', 'Garaiz solo cubre Gipuzkoa. Elige un punto dentro.': 'Garaiz only covers Gipuzkoa. Choose a point inside.',
  '¿A dónde vas?': 'Where are you going?', 'Borrar el destino': 'Clear the destination',
  'Cuándo': 'When', 'Salir ahora': 'Leave now', 'Listo': 'Done', 'Dentro de 30 minutos': 'In 30 minutes', 'Dentro de 1 hora': 'In 1 hour', 'Salir a las…': 'Leave at…', 'Hora de salida': 'Departure time',
  'Ver el primero del día siguiente': 'See the first one the next day', 'Elige desde dónde sales.': 'Choose where you are leaving from.',
  'Esa hora ya ha pasado hoy: te enseñamos mañana.': 'That time has already passed today: showing tomorrow.', 'Preparando ese día…': 'Preparing that day…',
  '1 opción': '1 option', '{n} opciones': '{n} options', 'No hay viajes ese día a partir de esa hora.': 'No trips that day from that time.',
  '(+1 día)': '(+1 day)', 'desde {p}': 'from {p}', 'llegas {h}': 'arrive {h}',
  // La fila de cada opción (#234)
  'Llega antes': 'Arrives first', 'Sin transbordo': 'No changes', 'Menos transbordos': 'Fewer changes', 'A pie': 'On foot',
  'Sal a las {h}': 'Leave at {h}', 'Hora de salir pasada': 'Leave time passed', 'Hora de salir pasada.': 'Leave time passed.', 'Actualizar: hay opciones con la hora de salir pasada': 'Update: some options are past their leave time', 'Actualizar': 'Update', 'Algunas opciones ya no dan tiempo.': 'Some options no longer leave enough time.', '{h} h {m} min': '{h} h {m} min', '{h} h': '{h} h',
  'Las horas «{x}» llevan tiempo real; el resto, según horario.': '“{x}” times use real-time data; the rest follow the timetable.',
  'Horas según horario. El tiempo real aparece cuando el bus está en marcha.': 'Times from the timetable. Real-time data appears once the bus is running.',
  'parada': 'stop', 'estación': 'station', 'calle': 'street', 'barrio': 'neighbourhood', 'municipio': 'town', 'lugar': 'place',
  '1 resultado': '1 result', '{n} resultados': '{n} results', 'Sin resultados. Prueba con otro nombre.': 'No results. Try another name.',
  'No se pudo buscar. Inténtalo de nuevo.': 'The search failed. Try again.',
  // Estados de carga y de error (#140): espacio duro entre la cifra y la unidad («30 s» no se parte)
  'Sin conexión': 'No connection', 'El servidor no responde': 'The server is not responding', 'Servidor ocupado': 'Server busy',
  'Servidor ocupado: prueba en {n}\u00a0s': 'Server busy: try again in {n}\u00a0s', 'Reintentar': 'Try again',
  'Datos de hace menos de 1\u00a0min': 'Data from less than 1\u00a0min ago', 'Datos de hace {n}\u00a0min': 'Data from {n}\u00a0min ago', 'Datos de hace {n}\u00a0h': 'Data from {n}\u00a0h ago',
  /* #349, chincheta y ⌖ sin permiso */ 'Fuera de Gipuzkoa': 'Outside Gipuzkoa', 'Cancelar': 'Cancel', 'Activar ubicación': 'Turn on location', 'Ubicación desactivada': 'Location off', 'Ajustes › Aplicaciones › Garaiz › Permisos › Ubicación': 'Settings › Apps › Garaiz › Permissions › Location', 'Ajustes › Privacidad y seguridad › Localización › Garaiz': 'Settings › Privacy & Security › Location Services › Garaiz', 'Candado de la barra de direcciones › Ubicación › Permitir': 'Padlock in the address bar › Location › Allow',
  /* #391 (C2), el bus de una línea en la ficha de parada */ 'A {n} paradas · en directo': '{n} stops away · live', 'A 1 parada · en directo': '1 stop away · live', 'Llegando': 'Arriving', 'Antes termina su viaje anterior': 'Finishing its previous trip first', 'Ahora no hay ningún bus de la {l} en camino hacia esta parada.': 'No {l} bus is on its way to this stop right now.', 'Ahora no hay ningún tren de la {l} en camino hacia esta estación.': 'No {l} train is on its way to this station right now.', 'Sin posición en directo': 'No live position', /* #391 E */ 'Ver {p} en el mapa': 'Show {p} on the map',
};

const DICCIONARIOS = { eu: EU, en: EN };
let DICCIONARIO = DICCIONARIOS[idioma] || {};

/* Texto en el idioma elegido; {clave} se sustituye por datos[clave] */
function t(texto, datos) {
  let s = DICCIONARIO[texto] || texto;
  if (datos) s = s.replace(/\{(\w+)\}/g, (_, k) => (datos[k] ?? ''));
  return s;
}
// Número + palabra: «1 línea» / «3 líneas» (en euskera, sin plural tras el número; en inglés, como en castellano)
const tn = (n, uno, varios, datos = {}) => t(n === 1 ? uno : varios, { n, ...datos });

/* Textos fijos de la página (texto, placeholder, aria-label y title): se traducen al cargar y se recuerda su clave (`fijos`), también
   la de los que algún módulo ya puso traducidos una sola vez, para volver a traducirlos al cambiar de idioma sin recargar (#400) */
const fijos = [];
function traducirPagina(raiz = document.body) {
  const claveDe = Object.fromEntries(Object.entries(DICCIONARIO).map(([k, v]) => [v, k]));
  const clave = (v) => (DICCIONARIOS.eu[v] ? v : claveDe[v]);
  const recorrer = document.createTreeWalker(raiz, NodeFilter.SHOW_TEXT, {
    acceptNode: (n) => (n.parentElement.closest('script, style, [data-sin-traducir]') ? NodeFilter.FILTER_REJECT : NodeFilter.FILTER_ACCEPT) });
  const nodos = [];
  while (recorrer.nextNode()) nodos.push(recorrer.currentNode);
  for (const n of nodos) { const k = clave(n.nodeValue.trim()); if (k) { fijos.push({ n, k, v: n.nodeValue.trim() }); ponerFijo(fijos.at(-1)); } }
  for (const attr of ['placeholder', 'aria-label', 'title']) {
    raiz.querySelectorAll(`[${attr}]`).forEach((el) => { const k = clave(el.getAttribute(attr)); if (k) { fijos.push({ el, attr, k }); ponerFijo(fijos.at(-1)); } });
  }
}
function ponerFijo(f) {
  if (f.attr) return f.el.setAttribute(f.attr, t(f.k));
  const nuevo = t(f.k);
  f.n.nodeValue = f.n.nodeValue.replace(f.v, nuevo); f.v = nuevo;
}

// En caliente: diccionario, <html lang>, lo fijo de la página y el aviso `garaiz:idioma` para que cada pieza vuelva a pintar lo suyo
function cambiarIdioma(nuevo) {
  if (!IDIOMAS[nuevo] || nuevo === idioma) return;
  try { localStorage.setItem('plataforma.idioma', nuevo); } catch { /* sin almacén: vale hasta cerrar */ }
  idioma = nuevo; DICCIONARIO = DICCIONARIOS[idioma] || {};
  document.documentElement.lang = document.documentElement.dataset.idioma = idioma;
  fijos.forEach(ponerFijo);
  globalThis.dispatchEvent?.(new CustomEvent('garaiz:idioma', { detail: idioma }));
}
