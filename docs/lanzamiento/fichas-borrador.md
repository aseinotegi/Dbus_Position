# Fichas de App Store y Google Play: borrador (Garaiz)

Estado: **borrador del equipo (#359, 19/12/2026)**. No se ha enviado nada a ninguna tienda, no hay cuentas creadas y
nada de esto es texto publicado: la aprobación final de textos y capturas es del director (exposición pública).
Completa la [lista de comprobación](guia-fichas-tiendas.md) (límites y normas, contrastados el 18/12/2026) y no la
repite. Los formularios de edad y privacidad están en [formularios-tiendas.md](formularios-tiendas.md).

Todo lo que dicen los textos sobre la app se comprobó en el código (`operadores/dbus/frontend/`) y en la sección
«Información» de la propia app, que ya dice lo mismo. Lo que **no** se afirma: avisos «llega tu bus» (B3, aún sin
hacer), uso sin conexión (C8, después del lanzamiento), precisión por línea ni «exacto». La única cifra es la medida:
«8 de cada 10 llegadas con 2 minutos o menos de error» (82 % en la evaluación del 30/11/2026, 592.005 llegadas;
`docs/premios/memoria-es.md`). **Antes de enviar, el evaluador debe confirmar que sigue vigente** y la fecha.

Ya decidido por el director y que aquí no se toca: nombre «Garaiz – Gipuzkoa», subtítulo «Bus, tren y bici, en
directo», identificador `eus.garaiz.app`, sin logotipos de operadores, app no oficial.

## 1. Idiomas de cada ficha

| Tienda | es | eu | en |
| --- | --- | --- | --- |
| Google Play | Sí (`es-ES`) | Sí: la lista de idiomas de traducción de Play Console incluye «Basque – eu-ES» ([ayuda de Google](https://support.google.com/googleplay/android-developer/answer/9844778), 19/12/2026). **Pendiente de revisión humana (B6)** | Sí (`en-GB` o `en-US`) |
| App Store | Sí (Spanish (Spain)) | **No hay euskera entre las localizaciones de App Store Connect** ([lista oficial](https://developer.apple.com/help/app-store-connect/reference/app-store-localizations), 19/12/2026: sí catalán, no euskera). El texto en euskera de abajo sirve para Google Play; para Apple hay que decidir (ver «Decide el director») y comprobar la lista en App Store Connect | Sí (English (U.K.) o (U.S.)) |

## 2. Google Play

**Título** (máx. 30): `Garaiz – Gipuzkoa` (17 caracteres), igual en los tres idiomas.

**Descripción corta** (máx. 80):

| Idioma | Texto | Longitud |
| --- | --- | --- |
| es | Bus, tren y bici de Gipuzkoa en un mapa: llegadas, horarios y previsión propia. | 79 caracteres |
| eu *(pendiente de revisión humana)* | Gipuzkoako bus, tren eta bici mapa batean: iritsierak eta ordutegiak. | 69 caracteres |
| en | Gipuzkoa bus, train and bike on one map: arrivals, timetables, own forecasts. | 77 caracteres |

### Descripción completa, es (2175 caracteres; máx. 4.000)

```text
Garaiz reúne en un solo mapa el transporte público de Gipuzkoa y la bici pública: qué pasa cerca de ti y cuándo llega, lo lleve quien lo lleve.

QUÉ PUEDES HACER
• Mapa: paradas, autobuses y trenes en movimiento, estaciones de bici con bicis eléctricas, mecánicas y huecos libres, y bidegorris.
• Cerca: las paradas, estaciones y bicis más próximas, con sus próximas salidas. También funciona sin compartir tu ubicación: escribes un lugar o lo eliges en el mapa.
• ¿A dónde vas?: viajes que combinan autobús, tren y tramos a pie, con la hora de salir y la de llegar.
• Líneas y horarios: recorrido, paradas y horarios de cada línea, también de otros días, y los avisos de obras y desvíos que publican los operadores.
• Seguir un autobús en el mapa y guardar tus líneas y paradas favoritas, solo en tu dispositivo.
• En euskera, castellano e inglés, con texto grande.

CÓMO LEER LAS HORAS
Cada hora dice de dónde sale: en directo, con retraso, adelantado u horario (en gris, cuando no hay datos en directo). Hay datos en directo de Dbus, Euskotren y Renfe; Lurraldebus y los autobuses urbanos solo publican su horario. La posición de los autobuses de Dbus se estima a partir de su último GPS, que llega con unos dos minutos de retraso; la de los trenes que no publican GPS se calcula con su horario y se marca con «≈».

PREDICCIÓN PROPIA
Calculamos nuestra previsión de llegada de los autobuses de Dbus a partir de su histórico y medimos cada día cuánto acertamos: en 8 de cada 10 casos, la llegada cae a 2 minutos o menos de lo previsto. Es una estimación, no una garantía: para algo importante, consulta al operador.

PRIVACIDAD
Sin cuentas, sin anuncios y sin seguimiento. Si compartes tu ubicación, se usa para buscar paradas cercanas y no se guarda en nuestro servidor. Tus preferencias se quedan en tu dispositivo.

NO ES UNA APP OFICIAL
Garaiz es un proyecto independiente. No pertenece a Dbus, Lurraldebus, Euskotren, Renfe, dBizi ni a ninguna administración, ni está avalado por ellos. Usa datos abiertos de Open Data Euskadi (Moveuskadi) y de Renfe Data, mapas de OpenStreetMap y el estado público de las estaciones de dBizi. Las horas y posiciones son orientativas.
```

### Descripción completa, eu (pendiente de revisión humana, B6; 2336 caracteres)

```text
Garaizek Gipuzkoako garraio publikoa eta bizikleta publikoa biltzen ditu mapa bakarrean: zure inguruan zer dabilen eta noiz iristen den, nork kudeatzen duen axola gabe.

ZER EGIN DEZAKEZU
• Mapa: geltokiak, mugitzen ari diren autobusak eta trenak, bizikleta-geltokiak (bizikleta elektrikoak, mekanikoak eta toki libreak) eta bidegorriak.
• Gertu: inguruko geltokiak eta bizikletak, hurrengo irteerekin. Zure kokapena partekatu gabe ere badabil: leku bat idatzi edo mapan aukeratu.
• Nora zoaz?: autobusa, trena eta oinezko tarteak konbinatzen dituzten bidaiak, irteera- eta iritsiera-orduekin.
• Lineak eta ordutegiak: lerro bakoitzaren ibilbidea, geltokiak eta ordutegiak (beste egunetakoak ere), eta garraiolariek argitaratzen dituzten obra eta desbideratzeen oharrak.
• Autobus bat mapan jarraitu eta gogoko lineak eta geltokiak gorde, zure gailuan bakarrik.
• Euskaraz, gaztelaniaz eta ingelesez, testu handiarekin.

NOLA IRAKURRI ORDUAK
Ordu bakoitzak esaten du nondik datorren: zuzenean, atzeratuta, aurreratuta edo ordutegia (grisez, zuzeneko daturik ez dagoenean). Dbusek, Euskotrenek eta Renfek zuzeneko datuak dituzte; Lurraldebusek eta hiri-autobusek ordutegia baino ez dute argitaratzen. Dbusen autobusen kokapena azken GPSetik kalkulatzen da, eta GPS hori bi minutu inguruko atzerapenarekin iristen da; GPSrik argitaratzen ez duten trenena ordutegiarekin kalkulatzen da, eta «≈» ikurrarekin markatzen da.

AURREIKUSPEN PROPIOA
Dbusen autobusen iritsiera-aurreikuspena geuk kalkulatzen dugu, haien historikoarekin, eta egunero neurtzen dugu zenbat asmatzen dugun: 10 kasutatik 8tan, iritsiera aurreikusitakoaren 2 minutuko aldearen barruan dago. Estimazio bat da, ez bermea: zerbait garrantzitsua bada, galdetu garraiolariari.

PRIBATUTASUNA
Konturik gabe, iragarkirik gabe eta jarraipenik gabe. Zure kokapena partekatzen baduzu, inguruko geltokiak bilatzeko erabiltzen da eta ez da gordetzen gure zerbitzarian. Zure hobespenak zure gailuan geratzen dira.

EZ DA APLIKAZIO OFIZIALA
Garaiz proiektu independentea da. Ez da Dbus, Lurraldebus, Euskotren, Renfe, dBizi edo inongo administrazioren jabetzakoa, eta haiek ez dute babesten. Open Data Euskadiren (Moveuskadi) eta Renfe Dataren datu irekiak, OpenStreetMapen mapak eta dBiziren geltokien egoera publikoa erabiltzen ditu. Orduak eta kokapenak gutxi gorabeherakoak dira.
```

### Descripción completa, en (2052 caracteres)

```text
Garaiz brings Gipuzkoa's public transport and public bikes together on one map: what is coming near you and when, whoever runs it.

WHAT YOU CAN DO
• Map: stops, moving buses and trains, bike stations with electric bikes, mechanical bikes and free docks, and cycle lanes.
• Nearby: the closest stops, stations and bikes, with their next departures. It also works without sharing your location: type a place or pick it on the map.
• Where are you going?: trips that combine bus, train and walking, with departure and arrival times.
• Lines and timetables: route, stops and timetable of each line, for other days too, and the roadworks and diversions alerts the operators publish.
• Follow a bus on the map and save your favourite lines and stops, kept only on your device.
• In Basque, Spanish and English, with large text.

HOW TO READ THE TIMES
Each time says where it comes from: live, delayed, early or scheduled (in grey, when there is no live data). There is live data for Dbus, Euskotren and Renfe; Lurraldebus and the town buses only publish their timetables. Dbus bus positions are estimated from their latest GPS fix, which arrives about two minutes late; trains that publish no GPS are placed from their timetable and marked with “≈”.

OUR OWN FORECASTS
We work out our own arrival forecast for Dbus buses from their history and measure every day how often we get it right: in 8 out of 10 cases, the arrival falls within 2 minutes of the forecast. It is an estimate, not a guarantee: for anything important, check with the operator.

PRIVACY
No accounts, no ads and no tracking. If you share your location, it is used to find nearby stops and is not stored on our server. Your preferences stay on your device.

NOT AN OFFICIAL APP
Garaiz is an independent project. It does not belong to, and is not endorsed by, Dbus, Lurraldebus, Euskotren, Renfe, dBizi or any public authority. It uses open data from Open Data Euskadi (Moveuskadi) and Renfe Data, OpenStreetMap maps and the public status of dBizi stations. Times and positions are a guide.
```

Comprobado contra la [política de metadatos de Google Play](https://support.google.com/googleplay/android-developer/answer/9898842):
sin emojis, sin MAYÚSCULAS fuera de los rótulos de sección (**decisión del director**: si Google las considera
excesivas, pasar los rótulos a minúsculas; no son marca), sin «el mejor», sin ofertas, sin testimonios, sin
repetición de palabras clave y sin mencionar otras tiendas ni sistemas.

## 3. App Store

**Nombre** (máx. 30): `Garaiz – Gipuzkoa` (17 caracteres, 19 bytes). **Subtítulo** (máx. 30): `Bus, tren y bici, en directo`
(28) en es; en en: `Bus, train and bike, live` (25). La traducción al inglés del subtítulo es propuesta mía: el director fijó el
de castellano.

**Texto promocional** (máx. 170, se cambia sin nueva versión):

| Idioma | Texto | Longitud |
| --- | --- | --- |
| es | Qué viene cerca de ti y cuándo llega, sea quien sea el operador. Gratis, sin cuentas y sin anuncios. | 100 caracteres |
| en | What is coming near you and when, whoever runs it. Free, no accounts and no ads. | 80 caracteres |

**Palabras clave** (máx. 100 **bytes**, sin espacios tras las comas; no repiten lo que ya indexan el nombre y el subtítulo; sin marcas ajenas):

| Idioma | Texto | Longitud |
| --- | --- | --- |
| es | `autobús,horarios,paradas,llegadas,Donostia,San Sebastián,Irun,transporte,bidegorri,líneas,mapa` | 94 caracteres, 97 bytes |
| en | `bus,timetable,stops,arrivals,Donostia,San Sebastian,Irun,transport,bike lanes,lines,map,public` | 94 caracteres, 94 bytes |

**Descripción** (máx. 4.000): la de Google Play (es y en) sirve tal cual; no menciona Android ni Google Play (Apple 2.3.10). **Novedades de la 1.0.0**: «Primera versión en la
tienda: mapa de autobuses, trenes y bici de Gipuzkoa, Cerca, viajes combinados, líneas y horarios, en euskera, castellano
e inglés.» (en: «First release in the store: map of buses, trains and bikes in Gipuzkoa, Nearby, combined trips, lines and
timetables, in Basque, Spanish and English.»)

**Categoría**: propuesta, Navegación (Apple) y «Mapas y navegación» (Google); alternativa, Viajes. Decide el director.
**Precio**: gratis. **Copyright**: `2026 Ander Sein Otegui`. **Correo de soporte y de contacto** (es, eu, en): `kaixo@garaiz.eus`. **URL de soporte y de privacidad**: ver «Decide el director».

**Notas para el revisor de Apple** (en inglés; Apple 2.3.1 pide describir las funciones con precisión):

```text
Garaiz is a free, independent (unofficial) public transport app for Gipuzkoa, Spain. It has no accounts or login, no ads
and no in-app purchases: every feature is available on first launch. Location is optional: the first screen offers
"Use my location" and "Choose a place" with equal prominence, and Nearby also works by typing a place or picking a point
on the map. Please test with or without location permission. Data comes from open-data portals (Open Data Euskadi,
Renfe Data, OpenStreetMap) and the public status of the dBizi bike stations. Times are labelled live, delayed, early or
scheduled; live data exists for some operators only, and this is explained in the Info tab. Directions open the
Google Maps app or website from a button; the dBizi button opens that operator's own app store page.
```

Pendiente de comprobar al empaquetar (B2): que las cuatro frases de las notas sigan siendo ciertas en la versión nativa.

## 4. Capturas necesarias

Reglas comunes (Apple 2.3.3 y 2.3.9, Google, [guía](guia-fichas-tiendas.md)): la app en uso real, sin pantalla de título ni
de inicio; sin logotipos de operadores; sin ubicación ni datos de una persona real (usar un lugar público elegido en el
mapa, p. ej. el centro de Donostia, no «mi ubicación»); mapa con la atribución visible; barra de estado limpia; sin
canal alfa; mismas pantallas en cada idioma que se publique.

| N.º | Pantalla | Qué debe verse |
| --- | --- | --- |
| 1 | Mapa | Donostia en hora punta: autobuses y trenes en movimiento, selector de transportes, atribución del mapa |
| 2 | Cerca | Lista de paradas cercanas con las próximas salidas y su etiqueta (en directo, con retraso, horario) |
| 3 | Ficha de parada | Llegadas por línea con «en directo» y horario en gris |
| 4 | ¿A dónde vas? | Resultados de un viaje con tres opciones (bus, tren, a pie) |
| 5 | Seguir un autobús | Autobús seguido en el mapa con su destino |
| 6 | Líneas | Recorrido y horarios de una línea, con un aviso si lo hay |
| 7 | Bici | Estaciones de dBizi con eléctricas, mecánicas y huecos libres |
| 8 | Información | «Cuánto acertamos», «No es una app oficial» y el selector de idioma |

**Tamaños.**
- **Apple**: de 1 a 10 por tamaño, `.png` o `.jpeg` **sin canal alfa**. Subir el juego grande de iPhone (1320 × 2868; también valen
  1290 × 2796 y 1260 × 2736) y comprobar en App Store Connect cuál pide hoy como obligatorio. Las de iPad (2064 × 2752) solo
  si la app se declara para iPad (**decisión**: recomiendo solo iPhone al principio, para no multiplicar capturas).
  Vista previa en vídeo: opcional; si se hace, 15–30 s, solo grabación de pantalla de la propia app.
- **Google**: teléfono 2–8 (usar las 8), 1080 × 1920 (9:16), PNG o JPEG hasta 8 MB; icono 512 × 512 PNG 32 bits (existe
  `marca/icono-512.png`: comprobar tamaño y peso); gráfico de funciones 1024 × 500, JPEG o PNG de 24 bits sin alfa (**no existe**:
  lo encarga el director o se genera con la marca existente). Tabletas y plegables, solo si se declara la app para ellos.
- **Idiomas**: capturas en es y en para ambas tiendas, y en eu para Google Play (cuando el euskera esté revisado). Las saca
  `frontend` con el humo existente; este borrador no las genera.

## 5. Autoevaluación de la ficha (antes de enviar)

Contra la tabla de motivos de rechazo de la [lista de comprobación](guia-fichas-tiendas.md), sección 3. «Sí» = cumple el
borrador de arriba; «Falta» = depende de algo que no es texto.

| Norma | Resultado |
| --- | --- |
| Apple 2.3.1 (funciones descritas con precisión) | Sí: solo lo que hace la app hoy |
| Apple 2.3.3 / 2.3.4 (capturas y vistas previas reales) | Falta: sin capturas todavía |
| Apple 2.3.7 (marcas ajenas, afirmaciones sin verificar) | Sí en nombre, subtítulo y palabras clave. Los operadores se nombran en la descripción como fuente de datos y con aviso de «no oficial»: **decide el director**. «en directo» del subtítulo es cierto para Dbus, Euskotren, Renfe y dBizi, no para Lurraldebus ni los urbanos: la descripción lo dice |
| Apple 2.3.10 (sin otras plataformas) | Sí |
| Apple 4.1(c) / 5.2.1 (marcas y material de terceros) | Sí: sin logotipos (A3, v0.67.3); falta la licencia de dBizi (A8) |
| Apple 4.2 (no ser «una web empaquetada») | Falta: depende del empaquetado (B1, B2); es el mayor riesgo |
| Apple 5.1.1 / Google Datos (privacidad) | Falta: política pública publicada (A7) y las incoherencias de [formularios-tiendas.md](formularios-tiendas.md) |
| Google, metadatos | Sí (rótulos en mayúsculas: ver sección 2) |

No se hizo la **comparación con dos o tres apps de transporte** que pide #359: exige mirar sus fichas públicas con un
navegador, que hoy no se usa. Queda pendiente.

## Decide el director

Todo lo que sigue exige una cuenta, dinero, un texto legal o una elección suya. El equipo no hace nada de esto.

1. **Cuentas y pagos (A1, A2).** Cuenta de Apple Developer (99 €/año) y de Google Play (25 $ una vez), con verificación de
   identidad. En una cuenta personal nueva de Google, **prueba cerrada con 12 testers durante 14 días seguidos** antes de pedir
   producción ([ayuda de Google](https://support.google.com/googleplay/android-developer/answer/14151465), 19/12/2026).
2. **Política de privacidad pública (A7).** Texto legal: la publica el director. Hoy solo existe la sección «Privacidad» de
   Información (no hay página con URL propia, requisito de las dos tiendas). Antes de publicarla, arreglar la
   incoherencia del «redondeada a unos 10 m» (ver [formularios-tiendas.md](formularios-tiendas.md), apartado 4).
3. **URL de soporte y correo de contacto en la ficha.** Decidido por la dirección (#506): el correo de soporte y de contacto
   de las fichas de App Store y Google Play (es, eu y en) es `kaixo@garaiz.eus`, con reenvío al buzón del director; el correo
   personal deja de ser público. Falta la dirección de la página de soporte (URL) y que el director confirme que la cuenta de
   desarrollador, si usa el correo personal, no se cambia (es una cuenta, no un contacto).
4. **Subtítulo «en directo»**: cierto para tres de cinco operadores y la bici; ¿se mantiene o se cambia a «en tiempo real»
   (igual de limitado)? Recomiendo mantenerlo y que la descripción explique el matiz, como hace.
5. **Nombrar a los operadores en la descripción** (como fuente de datos, con «no oficial») y la fórmula de atribución que exige
   cada titular; **licencia de dBizi** sin resolver (A8): Apple pide declarar los derechos del contenido de terceros.
6. **Categoría** (Navegación o Viajes en Apple; Mapas y navegación o Viajes y local en Google).
7. **Euskera**: revisión humana (B6) y, para Apple, qué hacer sin localización en euskera (opciones: solo es y en; o una
   frase en euskera al final de la descripción en castellano; o sin euskera en la ficha de Apple).
8. **Cifra «8 de cada 10»**: confirmar con el evaluador que sigue vigente y si se cita en la ficha.
9. **Respuestas de privacidad y de edad** ([formularios-tiendas.md](formularios-tiendas.md)): son declaraciones legales de las que
   responde él; decidir, en particular, qué se declara sobre Cloudflare y los servicios de mapa.
10. **iPad** (sí o no), **países** (solo España o todos) y **publicación a la vez** (gestionada en Google, manual en Apple, ya
    decidido el 9/12).
11. **Aprobar textos y capturas**, y **el envío a revisión** de cada tienda.
