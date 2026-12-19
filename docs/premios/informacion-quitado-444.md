# Detalle quitado de Información (orden #444, 19/12/2026)

La orden de la dirección #444 deja Información solo con lo útil para quien usa la app. Este documento guarda el texto
exacto que salió, el método de accesibilidad y las cifras de precisión, para que la memoria de los premios pueda
remitir a él. La app conserva una frase de precisión («En 8 de cada 10 casos acertamos la llegada de los autobuses de
Dbus con menos de 2 minutos de diferencia», del 82 % de `docs/modelos/experimentos/precision-publica.json`, #404) y
una línea de contacto de accesibilidad.

La memoria (`memoria-es.md` y `memoria-eu.md`) cita el análisis con axe y la precisión publicada (#316). Estos datos
siguen siendo ciertos y comprobables en el repositorio, pero ya no se muestran en la app.


## Accesibilidad (es), sección entera

```html
<h2>Accesibilidad</h2>
        <p>Buscamos el nivel AA de las pautas WCAG 2.1. No es una certificación: aquí va lo que comprobamos y lo que sabemos que falta.</p>
        <p><b>Qué se comprueba</b>: en cada cambio, una prueba automática recorre las pantallas principales en euskera, castellano e inglés, en móvil y ordenador, con la herramienta axe (reglas WCAG 2.1 A y AA), y falla si encuentra un error grave. También comprueba que los botones midan al menos 44 × 44 px y el contraste de bordes, iconos y pestañas, y, en el móvil, que al moverse con el teclado dentro de cada pantalla la barra de pestañas o el panel que sube desde abajo no tapen el elemento enfocado. Además, cada cambio visible lo prueba el probador del equipo, un agente de IA, en móvil y ordenador.</p>
        <p><b>Lo que falta o no está probado</b>:</p>
        <ul class="info-limites">
          <li>No se ha probado con lectores de pantalla reales (VoiceOver, TalkBack). Las pruebas automáticas usan Chromium (el motor de Chrome). En un iPhone con Safari solo la ha probado el autor, a mano y sin lector de pantalla.</li>
          <li>Con el modo de alto contraste del sistema, algunos fondos (placas de línea, marcas del mapa y los recuadros grises que salen mientras carga) pueden desaparecer.</li>
          <li>No se ha comprobado si los avisos para el lector de pantalla de Cerca y «¿A dónde vas?» se pisan entre sí.</li>
          <li>Con el teclado, el foco puede acabar en algo que no se ve: lo que queda detrás de la pantalla abierta (en el ordenador, Cerca detrás del panel) y las marcas del mapa bajo la cabecera o la barra de pestañas (pendiente).</li>
          <li>Con la letra del sistema muy grande, las etiquetas de la barra de pestañas no crecen del todo.</li>
          <li>La marca que señala dónde se recibió el último GPS de cada bus es clara a propósito, y su número no llega al contraste mínimo.</li>
          <li>El campo «¿A dónde vas?» se distingue por su fondo gris, sin un borde con contraste suficiente.</li>
        </ul>
        <p>Si encuentras un problema de accesibilidad, avísanos por el contacto de abajo.</p>
```

## Accesibilidad (eu), sección entera

```html
<h2>Irisgarritasuna</h2>
        <p>WCAG 2.1 jarraibideen AA maila bilatzen dugu. Ez da ziurtagiri bat: hemen dago zer egiaztatzen dugun eta zer falta den badakigun.</p>
        <p><b>Zer egiaztatzen den</b>: aldaketa bakoitzean, proba automatiko batek pantaila nagusiak aztertzen ditu euskaraz, gaztelaniaz eta ingelesez, mugikorrean eta ordenagailuan, axe tresna erabiliz (WCAG 2.1 A eta AA arauak), eta huts egiten du akats larri bat aurkitzen badu. Botoiek gutxienez 44 × 44 px neurtzen dutela eta ertzen, ikonoen eta fitxen kontrastea ere egiaztatzen ditu, baita, mugikorrean, teklatuarekin pantaila bakoitzaren barruan mugitzean fitxen barrak edo behetik igotzen den panelak elementu fokuratua ez estaltzea ere. Gainera, ikusten den aldaketa bakoitza taldeko probatzaileak probatzen du, IA agente batek, mugikorrean eta ordenagailuan.</p>
        <p><b>Falta dena edo probatu gabe dagoena</b>:</p>
        <ul class="info-limites">
          <li>Ez da probatu benetako pantaila-irakurgailuekin (VoiceOver, TalkBack). Proba automatikoek Chromium erabiltzen dute (Chromeren motorra). Safari duen iPhone batean egileak bakarrik probatu du, eskuz eta pantaila-irakurgailurik gabe.</li>
          <li>Sistemaren kontraste handiko moduan, atzealde batzuk (linea-plakak, mapako markak eta kargatzen ari denean agertzen diren lauki grisak) desager daitezke.</li>
          <li>Ez da egiaztatu Gertu eta «Nora zoaz?» ataletako pantaila-irakurgailurako oharrak elkarren gainean jartzen diren.</li>
          <li>Teklatuarekin, fokua ikusten ez den zerbaitean gera daiteke: irekitako pantailaren atzean dagoenean (ordenagailuan, Gertu panelaren atzean) eta goiburuaren edo fitxen barraren azpian dauden mapako marketan (egiteke).</li>
          <li>Sistemaren letra oso handia denean, fitxen barrako etiketak ez dira guztiz handitzen.</li>
          <li>Autobus bakoitzaren azken GPSa non jaso zen adierazten duen marka nahita da argia, eta bere zenbakiak ez du gutxieneko kontrasterik.</li>
          <li>«Nora zoaz?» eremua atzealde grisagatik bereizten da, kontraste nahikoko ertzik gabe.</li>
        </ul>
        <p>Irisgarritasun-arazoren bat aurkitzen baduzu, jakinarazi beheko harremanaren bidez.</p>
```

## Accesibilidad (en), sección entera

```html
<h2>Accessibility</h2>
        <p>We aim for level AA of the WCAG 2.1 guidelines. This is not a certification: here is what we check and what we know is missing.</p>
        <p><b>What is checked</b>: with every change, an automatic test goes through the main screens in Basque, Spanish and English, on mobile and desktop, with the axe tool (WCAG 2.1 A and AA rules), and fails if it finds a serious error. It also checks that buttons are at least 44 × 44 px and the contrast of borders, icons and tabs, and, on mobile, that when moving with the keyboard within each screen the tab bar or the panel that slides up from the bottom never hide the focused element. On top of that, every visible change is tested by the team's tester, an AI agent, on mobile and desktop.</p>
        <p><b>What is missing or not tested</b>:</p>
        <ul class="info-limites">
          <li>It has not been tested with real screen readers (VoiceOver, TalkBack). The automatic tests use Chromium (the engine behind Chrome). On an iPhone with Safari, only the author has tried it, by hand and without a screen reader.</li>
          <li>In the system's high-contrast mode, some backgrounds (line badges, map markers and the grey boxes shown while loading) may disappear.</li>
          <li>We have not checked whether the screen-reader announcements in Nearby and “Where are you going?” talk over each other.</li>
          <li>With the keyboard, focus can land on something you cannot see: what is behind the open screen (on desktop, Nearby behind the panel) and map markers under the header or the tab bar (pending).</li>
          <li>With very large system text, the labels of the tab bar do not grow all the way.</li>
          <li>The marker showing where each bus's last GPS fix was received is light on purpose, and its number does not reach the minimum contrast.</li>
          <li>The “Where are you going?” field stands out by its grey background, without a border of enough contrast.</li>
        </ul>
        <p>If you find an accessibility problem, let us know through the contact details below.</p>
```

## «Para qué sirve»: lo quitado de la frase de accesibilidad
- es: «cada cambio pasa una revisión automática de accesibilidad sin errores graves (reglas WCAG 2.1 A y AA; «Accesibilidad», abajo)» (y «(44 px o más)» / «(44 px edo gehiago)» / «(44 px or more)»)
- eu: «eta aldaketa bakoitzak irisgarritasun-azterketa automatiko bat gainditzen du akats larririk gabe (WCAG 2.1 A eta AA arauak; «Irisgarritasuna», behean)» (y «(44 px o más)» / «(44 px edo gehiago)» / «(44 px or more)»)
- en: «and every change passes an automatic accessibility check with no serious errors (WCAG 2.1 A and AA rules; “Accessibility”, below)» (y «(44 px o más)» / «(44 px edo gehiago)» / «(44 px or more)»)

## «Cómo de bien acertamos»: el bloque HTML (lo rellenaba informacion.js con el JSON de abajo)

```html
      <!-- #316: «Cómo de bien acertamos» (Premios Open Data Euskadi). Lo rellena informacion.js con la cifra vigente del evaluador
           (precision-publica.json, copia de docs/modelos/experimentos/); sin datos válidos queda oculta: nunca una cifra que no esté
           medida. Enlace propio: ?info=precision -->
      <div class="info-precision" id="info-precision" hidden>
        <h2 id="info-precision-titulo" tabindex="-1"><span lang="es">Cómo de bien acertamos</span><span lang="eu">Zenbat asmatzen dugun</span><span lang="en">How accurate we are</span></h2>
        <ul class="precision-cifras" id="precision-cifras"></ul>
        <details class="precision-significado"><summary><span lang="es">Qué significa cada cifra</span><span lang="eu">Zer esan nahi du zifra bakoitzak</span><span lang="en">What each figure means</span></summary><ul id="precision-significado"></ul></details>
        <p data-precision="definicion"></p>
        <p><b lang="es">Método:</b><b lang="eu">Metodoa:</b><b lang="en">Method:</b> <span data-precision="metodo"></span></p>
        <p data-precision="contexto"></p>
        <div class="precision-tabla-caja">
        <table class="precision-tabla" id="precision-tabla" hidden>
          <caption><span lang="es">Según cuánto falta</span><span lang="eu">Falta denaren arabera</span><span lang="en">By time left</span></caption>
          <thead><tr><th scope="col"><span lang="es">Si faltan</span><span lang="eu">Falta dena</span><span lang="en">Time left</span></th></tr></thead>
          <tbody></tbody>
        </table>
        </div>
        <p class="precision-pie"><span lang="es"><span data-precision="periodo"></span>. Medido el <span data-precision="fecha"></span>, con unas <span data-precision="previsiones"></span> previsiones y <span data-precision="llegadas"></span> llegadas.</span><span lang="eu"><span data-precision="periodo"></span>. Neurketa: <span data-precision="fecha"></span>; <span data-precision="previsiones"></span> aurreikuspen eta <span data-precision="llegadas"></span> iritsiera inguru.</span><span lang="en"><span data-precision="periodo"></span>. Measured on <span data-precision="fecha"></span>, with about <span data-precision="previsiones"></span> predictions and <span data-precision="llegadas"></span> arrivals.</span></p>
        <p><a id="precision-fuente" href="#" target="_blank" rel="noopener"><span lang="es">El método y las cifras, en el repositorio</span><span lang="eu">Metodoa eta zifrak, biltegian</span><span lang="en">Method and figures, in the repository</span></a></p>
        <p class="precision-eu" id="precision-eu" lang="eu" hidden>Euskarazko testua berrikusi gabe dago.</p>
      </div>
```

## `precision-publica.json` (copia del frontal; el original del evaluador sigue en `docs/modelos/experimentos/precision-publica.json`)

```json
{
  "version": 1,
  "fecha_medicion": "2026-12-18",
  "periodo": {
    "es": "Mediciones de diciembre de 2026",
    "eu": "2026ko abenduko neurketak",
    "en": "Measurements from December 2026"
  },
  "previsiones_aprox": 2000000,
  "llegadas_aprox": 300000,
  "cifras": [
    {
      "id": "error_mediano_s",
      "valor": 49.5,
      "unidad": "s",
      "etiqueta": {
        "es": "Error típico",
        "eu": "Ohiko errorea",
        "en": "Typical error"
      },
      "definicion": {
        "es": "La mitad de las veces, el autobús pasa por la parada con menos de esta diferencia respecto a la hora que dijo la app.",
        "eu": "Kasuen erdietan, autobusa aplikazioak esandako orduarekiko alde hori baino txikiagoarekin pasatzen da geltokitik.",
        "en": "Half of the time, the bus passes the stop within this much of the time the app said."
      }
    },
    {
      "id": "error_p90_s",
      "valor": 165.0,
      "unidad": "s",
      "etiqueta": {
        "es": "Error en el 10 % peor",
        "eu": "Errorea % 10 txarrenean",
        "en": "Error in the worst 10%"
      },
      "definicion": {
        "es": "9 de cada 10 veces la diferencia es menor que esta; en el 10 % restante, mayor.",
        "eu": "10etik 9 alditan aldea hau baino txikiagoa da; gainerako % 10ean, handiagoa.",
        "en": "9 times out of 10 the difference is smaller than this; in the remaining 10%, larger."
      }
    },
    {
      "id": "dentro_1min_pc",
      "valor": 57.3,
      "unidad": "%",
      "etiqueta": {
        "es": "Aciertos con ±1 min",
        "eu": "Asmatzeak ±1 minutuan",
        "en": "Right within ±1 min"
      },
      "definicion": {
        "es": "Porcentaje de veces en que el autobús pasa como mucho 1 minuto antes o después de la hora que dijo la app.",
        "eu": "Autobusa aplikazioak esandako ordua baino gehienez minutu 1 lehenago edo beranduago pasatzen den aldien ehunekoa.",
        "en": "Share of times the bus passes at most 1 minute before or after the time the app said."
      }
    },
    {
      "id": "dentro_2min_pc",
      "valor": 82.0,
      "unidad": "%",
      "etiqueta": {
        "es": "Aciertos con ±2 min",
        "eu": "Asmatzeak ±2 minutuan",
        "en": "Right within ±2 min"
      },
      "definicion": {
        "es": "Porcentaje de veces en que el autobús pasa como mucho 2 minutos antes o después de la hora que dijo la app.",
        "eu": "Autobusa aplikazioak esandako ordua baino gehienez 2 minutu lehenago edo beranduago pasatzen den aldien ehunekoa.",
        "en": "Share of times the bus passes at most 2 minutes before or after the time the app said."
      }
    },
    {
      "id": "llega_antes_pc",
      "valor": 13.5,
      "unidad": "%",
      "etiqueta": {
        "es": "Llega más de 1 min antes",
        "eu": "Minutu 1 baino gehiago lehenago iristen da",
        "en": "Arrives more than 1 min early"
      },
      "definicion": {
        "es": "Cuando la app dice que faltan entre 2 y 10 minutos, porcentaje de veces en que el autobús pasa más de 1 minuto antes de lo dicho. Por eso conviene estar en la parada un poco antes.",
        "eu": "Aplikazioak 2 eta 10 minutu artean falta direla dioenean, autobusa esandakoa baino minutu 1 baino gehiago lehenago pasatzen den aldien ehunekoa. Horregatik, komeni da geltokian pixka bat lehenago egotea.",
        "en": "When the app says 2 to 10 minutes are left, share of times the bus passes more than 1 minute earlier than said. That is why it is worth being at the stop a little early."
      }
    }
  ],
  "por_antelacion": [
    {"desde_min": 0, "hasta_min": 3, "error_mediano_s": 27.5, "error_p90_s": 74.5, "dentro_1min_pc": 83.4, "dentro_2min_pc": 97.3},
    {"desde_min": 3, "hasta_min": 6, "error_mediano_s": 38.2, "error_p90_s": 105.0, "dentro_1min_pc": 69.6, "dentro_2min_pc": 92.9},
    {"desde_min": 6, "hasta_min": 10, "error_mediano_s": 50.0, "error_p90_s": 137.7, "dentro_1min_pc": 57.6, "dentro_2min_pc": 86.1},
    {"desde_min": 10, "hasta_min": 20, "error_mediano_s": 69.0, "error_p90_s": 183.2, "dentro_1min_pc": 44.5, "dentro_2min_pc": 74.4},
    {"desde_min": 20, "hasta_min": 40, "error_mediano_s": 99.3, "error_p90_s": 266.0, "dentro_1min_pc": 31.8, "dentro_2min_pc": 58.3},
    {"desde_min": 40, "hasta_min": 60, "error_mediano_s": 178.4, "error_p90_s": 446.7, "dentro_1min_pc": 17.7, "dentro_2min_pc": 35.3}
  ],
  "textos": {
    "definicion": {
      "es": "Comparamos la hora de llegada que calcula la app para cada autobús y cada parada con la hora a la que el autobús pasó de verdad por esa parada.",
      "eu": "Aplikazioak autobus eta geltoki bakoitzerako kalkulatzen duen iritsiera-ordua autobusa geltoki horretatik benetan pasatu zen orduarekin alderatzen dugu.",
      "en": "We compare the arrival time the app calculates for each bus and stop with the time the bus actually passed that stop."
    },
    "metodo": {
      "es": "Recalculamos las previsiones de la app con los GPS guardados de Dbus, una en cada posición recibida y para cada parada por delante a la que el bus llegó en la hora siguiente, y las comparamos con el paso real.",
      "eu": "Aplikazioaren aurreikuspenak berriro kalkulatzen ditugu Dbus-en gordetako GPS datuekin, jasotako posizio bakoitzean eta autobusa hurrengo orduan iritsi zen aurreko geltoki bakoitzerako, eta benetako pasaerarekin alderatzen ditugu.",
      "en": "We recompute the app's predictions from Dbus's stored GPS data, one at each position received and for each stop ahead that the bus reached within the next hour, and compare them with the actual passing time."
    },
    "contexto": {
      "es": "Cuanto más lejos está el autobús, más difícil es acertar: a menos de 3 minutos acertamos con ±1 min 8 de cada 10 veces; a 20–40 minutos, 3 de cada 10. No incluye los viajes que aún no han salido ni aquellos cuyo horario no encaja con su recorrido (en torno a 1 de cada 8), en los que la app usa otro cálculo.",
      "eu": "Zenbat eta urrunago egon autobusa, orduan eta zailagoa da asmatzea: 3 minutu baino gutxiagora ±1 minutuan asmatzen dugu 10etik 8 alditan; 20–40 minutura, 10etik 3tan. Ez ditu barne hartzen oraindik irten ez diren bidaiak, ezta ordutegia ibilbidearekin bat ez datorren bidaiak ere (8tik 1 inguru); horietan aplikazioak beste kalkulu bat erabiltzen du.",
      "en": "The farther away the bus is, the harder it is to get right: under 3 minutes away we are right within ±1 min 8 times out of 10; at 20–40 minutes, 3 times out of 10. It does not include trips that have not departed yet, nor those whose timetable does not match their route (about 1 in 8), where the app uses a different calculation."
    }
  },
  "eu_revision_humana_pendiente": true,
  "fuente": {
    "documento": "docs/modelos/experimentos/precision-publica.md",
    "url": "https://github.com/aseinotegi/Dbus_Position/blob/main/docs/modelos/experimentos/precision-publica.md"
  }
}
```
