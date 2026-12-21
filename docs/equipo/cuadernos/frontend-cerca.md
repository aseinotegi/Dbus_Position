# Cuaderno de frontend-cerca

Zona: Cerca, «¿A dónde vas?» (caja, hora), las opciones con su detalle y los estados del plan. Ficheros: `planifica.js`, `origendestino.js`,
`viaje.js`, `encuadreviaje.js`, `buscalugar.js`, `cerca.js`, `origen.js`, `hoja.js`, `capa.js`, `estilo.css`. Leer `comun.md` y `frontend-mapa.md`.

## Cambios recientes y por qué
- **Caja de origen y destino** (#349 C, #386 PR2, `origendestino.js`): una caja, dos líneas de 44 px «Desde dónde» / «A dónde», sin botones
  entre ellas; debajo el historial (recientes + paradas guardadas, filas enteras) y luego las paradas; «Acerca de los datos» es una línea al final.
  «Elegir en el mapa» (#410, estilo Uber): píldora arriba sin posición precisa ni lugar; fila última de las sugerencias de «Desde dónde» y de
  «A dónde» (`#adv-fijas-hasta`, `para: 'destino'`: sin `inicial` y ⌖ no la cierra). Sin resultados, «No lo encontramos» y la fila debajo. Origen y destino, por forma y no solo color (#410 3): ● verde / ■ rojo en la chincheta y en el viaje (`EXTREMO`, `svgExtremo` en util.js). Panel = capa `od` de `capa.js` (Atrás = «Cerrar»).
  ⌖ avisa a `od` con `garaiz:pide-ubicacion`; suelta lo escrito solo con el GPS mandando (#361). Humo `comprobar_caja_386`, `comprobar_de_donde_a_donde`.
- **Origen único** (#295): `origenDe(estado)` da `gps` (precisa, ≤ 250 m), `lugar` (elegido, o la zona aproximada con «Afinar») o `ninguno`. Lo
  elegido manda sobre el GPS hasta ⌖ **con una posición precisa en Gipuzkoa** (#322); solo `crearUbicacion` escribe `estado.yo`/`aprox`.
  **Zona aproximada sin distancias** (#368): lista sin metros (`deLugar === 'aprox'`); viaje con `v.aprox`, primer tramo a pie sin minutos (`pieIncierto`).
  **Lo que se esconde no se deduce de lo que queda** (revisor de #434; Q43): con `aprox`, «llegas» y la hora del bus. **Y no se usa por debajo**: `salidaPasada` tachaba con la salida inventada (revisor de #447): buscar cada uso del dato.
- **Resultados** (#387, D): caja plegada (`#panel-cerca.viajando:not(.editando)`), destino con `nombreCorto` encima (#446) y origen aproximado «≈ Tu zona» (#447); tocar un campo → capa `od-editar`. Hora = `<details>` nativo. Hoja hasta la 3.ª opción (`altoViaje`, `ResizeObserver` sobre `#adv` entero); la «baja» de un viaje largo, nunca sobre el final de la FILA de la 1.ª (`--alto-baja`, #439: con el `li` el detalle abierto la subía y el viaje quedaba bajo el asa). Filas ≤ 75 px. **Mensajes** (#391 B): solo errores, vacíos y acciones; lo demás `.sr`.
- **Viaje al cambiar de pestaña** (#413): fuera de Cerca se aparta (`aparcar`) y al volver sigue igual (`retomar`, sin pedir el plan). `limpiarPlan(tab)`. **Opciones por `rol`** (#486, dirección): con `rol` manda el orden del planificador tal cual («a_pie» puede ir primera) y la etiqueta sale del rol (`ROLES`; uno desconocido, nada; «a_pie» = «Sin esperas», «cercana» = «Desde cerca»; con una sola opción también; el humo usa respuestas de `itinerario_json` de #488 en `humo/planes-486.json`); L3 con minutos y metros de calle (`andado`: `a_pie_total_s` menos el acceso, o suma de tramos) y el acceso aparte «+6 min estación»; «sale_ya» = «Sale antes» salvo «Salir ahora» y salida ≤ 2 min (`saleYa`); `alcance` → L4 `.adv-alcance` (clase `adv-con-alcance` añade la fila a la rejilla). Tramo `modo: "acceso"` (Euskotren, 3 min): `esAcceso` lo saca de `tramosVehiculo` y del dibujo, paso propio en el detalle y suma a lo andado. Sin `rol` ni acceso, todo como antes (`test_frontal_opciones_486`, humo `comprobar_opciones_486`).
- **Sin permiso** (#468): la píldora dice «Sin permiso de ubicación» si `denegado()` (lo que tocarla no puede hacer, no se promete). **Una posición de la hoja que mide lo mismo que otra no es un paso**: si todo cabe en el reposo, el asa baja a la barra (`cabe()`, hoja.js; el probador vio «el asa no recoge»). Pestaña «Ir» (Joan, Go; director 19/12). Lo que sale a `/api/plan/planificar`, a 4 decimales en `consultaPlan` (Privacidad dice ~10 m, Q17). **Un solo aviso** (#446 PR B): el de la hoja de Cerca, con `pasosDeAqui()` (pasosubicacion.js). ⌖ lanza `garaiz:aviso-ubicacion` antes de la
  nota; cerca.js lo atiende (`detail.atendido`, foco al aviso) solo en Cerca, sin origen y con el aviso a la vista; si no, la nota. **Llevar el foco no es respuesta visible: con el dedo no hay anillo** (probador de #467): el aviso se resalta ~1 s (`.resalte`, sin animación con «reducir movimiento») y `scrollIntoView`. Humo `comprobar_aviso_unico_446`.
- **Bienvenida** (#446, `bienvenida.js`): `<dialog>` + `showModal()`; Escape y Atrás = «ahora no» (nada guardado, foco a `#btn-operadores`). Chromium cierra un modal
  con Escape a la primera aunque se anule `cancel` (probador de #452). Sin elegir, «Elige uno o más» (`aria-disabled`). Humo `comprobar_bienvenida_446`.
- **Opciones de ruta y llegada** (#503, dirección; `opcionesruta.js`): `<details>` «Opciones» con `<fieldset>` de radios nativos (flechas cambian sin cerrar: su «click» trae `detail` 0) y ✓; filtro ≠ «mejor» → «✓ X ✕» en su línea (`::after` de 100 %), lo quita y el foco va a «Opciones». `plataforma.criterioRuta` (raro → «mejor»). «Llegar a las…» = `data-cuando="llegada"`, `momento.llegada` → `llegada` sin `hora`. **Lo que la respuesta no dice haber hecho no se afirma** (`cumple`: sin `modo: "llegada"`, nada; sin `criterio`, se avisa). «3 opciones» sola, solo para el lector (`adv-nota-cuenta`): la fila es la hora, «Opciones» y ↻; a 360 con Texto grande cabe por 2 px (`comprobar_resultados_387`). «Equilibrada» solo si nadie es mejor o igual en llegada y andar, y nunca con filtro. Humo `comprobar_opciones_503`.

## Trampas
- **Reintentos con tope** (#209, Q33): 404 o > 1 km, una vez con `lat,lon`; 503 hasta 8. Filas por llegada (con `rol`, orden del planificador); cada 30 s, las pasadas (#247). **Respuestas viejas**: turno `v.pedida` (#217, #256). **Madrugada** (#204, #247): 24:21 = 00:21 «(+1 día)». **Textos largos** (#209): 360–412 px, letra grande, eu real; ≥ 44 px. **`planifica.js`, tope de 400 líneas**: el encuadre del viaje está en `encuadreviaje.js` (#413); lo que crezca, a otro módulo.
- **`min-height` en un hijo de flex le quita su mínimo automático** (#349): lo que no debe encoger, `flex: none`. **El asa de Cerca sube 20 px sobre el borde** (margen negativo, #387): un marcador o botón justo encima de la hoja no se puede tocar en esa franja (la píldora del bus, z 700, sí).
- `planifica.js` no lo importa `app.js`: usa `window` (mapa, estado, cerca, ponerHoja, Chincheta). `buscalugar.js` lee `window.estado` y
  recuerda lo elegido por id de campo (#250). Sin `import()` dinámico de un módulo que quizá no existe: el 404 es un fallo del humo.
- **`i18n.js` en el tope de 400 líneas**: al retirar una pieza, quita sus textos. **Sin `accuracy` = imprecisa** (#295). Lector: `oido()` (util.js), «·» `aria-hidden`.

## Errores que no se repiten
- **Lo que aparece con el tiempo ocupa un sitio reservado; nunca se inserta ni flota sobre una lista** (#247, tres vueltas: «Actualizar» la bajaba
  50 px, sticky tapaba la opción buena). El humo mide `top`, alto y `elementFromPoint` de TODAS las filas a 360 px y letra grande. **Un aviso nuevo
  sobre las opciones se mide con las 3 opciones a 360×640 y 393×659** (probador de #447: aviso + «Afinar» en dos filas, 90 px). Ahora una fila, y
  el tope de la hoja (`altoViaje`) sube lo que mide con su hueco: el sitio sale del mapa. Un hijo vacío de un flex con `gap` suma el hueco (6 px).
- **Los dobles del DOM de test_frontal son parciales** (#140): propiedades (`ariaBusy`, `className`), nodos buscados al usarlos, nombres de
  nivel superior únicos en el arnés de app.js. Su `stub` da `stub` para todo: subir por `parentElement` no acaba (#446; el doble, `parentElement: null`).
- **REGLA: el atributo `inert` tiene un solo dueño** (revisor 2 de #452): `ponerDetras` (hoja.js) lo reescribe a ciegas al cruzar 900 px y soltaba el
  de la bienvenida. Un modal nuevo, `<dialog>.showModal()`; probar abierto con 899→1000 y la tableta girando. **Región viva siempre en el documento**. Cifra y unidad con `\u00a0` (#286). Nada visible espera a una cadena de peticiones (#282, < 2,5 s).
- **Una capa cerrada con un botón deja su entrada «libre»; al reabrirla se reutiliza** (#387, la prueba de editar apilaba una por edición): `capa.js` solo apila si otra capa abierta se abrió después. **Playwright, al tocar algo medio oculto, lo centra** (usa `dispatch_event`), **y no toca un `aria-disabled` sin `force`** (#446).
- **Lo viejo no afirma** (#286, C1): «● en directo» y «Hendaia 4 min» de un tren pasado. Sin etiqueta, hora de reloj, sin pasos pasados
  (`pasosVigentes`, `TestCercaFallos140`). Un dato relativo («4 min») caduca: al conservarlo, pásalo a absoluto.
- **Cambiar el modo antes de tener el dato** (#322, revisor): ⌖ pasaba a `gps` sin saber si había posición; denegado, Cerca vacía. Un estado
  guardado solo cambia cuando llega lo que lo justifica. `TestOrigenUnico295` y humo `comprobar_lugar_persistente` (2b).
- **REGLA (tres vueltas: #322 B2, revisor de #322 y de #329): un dato que escriben la app y la persona no sirve como elección; la
  elección va en un objeto que solo crea la persona.** El centro del mapa lo mueven el encuadre, ⌖, `flyTo` y la persona: ninguna
  detección (marca «a mano», ventana de 1 s) los separó: se retiró «elegir el centro». Prueba: arrastrar, `setView` y pestañas → nada elige.
- **Una intención pendiente lleva siempre plazo y una sola función que la cancela; cualquier elección explícita la llama** (#322, dos
  vueltas: `quiereGps` no moría al elegir otro lugar ni con un error). `cancelarPendiente()` y `TestReglaBotonFrenteAlLugar322` (13 casos).
- **Un nombre que ya trae su frase no se envuelve en otra** (#361): `nombreLugar` da «Junto a {parada}»; para «Cerca de …», `textoCercaDe`.
  **Acortar un nombre no le quita lo que lo distingue de otro igual** (revisor de #453: «Anoeta · Donostia» quedaba como el pueblo y «Tolosa
  Geltokia» en «Geltokia»). `nombreCorto` solo quita el municipio repetido al principio, y si queda algo genérico, el nombre entero. Probar con repetidos.
- **Un control que aún no vale dice qué hacer; un aviso nunca pide algo sin hacerlo posible** (#361, probador). Probar ⌖ y «Afinar» en Mapa (#322).
- **REGLA: la invariante va donde se gasta, no en cada camino** (#361, vueltas 4 y 5: con «Amara» escrito el viaje salía de Gros, primero
  sin más y luego tras ⌖ sin permiso). Una sola guarda, `od.origenParaPedir()`, justo antes de `/api/plan/planificar`: el origen solo sale
  si Origen dice su nombre; si no, se anula. Lo de cada camino (`escrito`) solo pinta. Prueba: estado forzado distinto del campo → nada.
- **Un mismo gesto, un mismo camino** (#368, 2+6): «Usar mi ubicación» daba el «no» en un aviso viejo; ahora `window.pedirUbicacion(quien)`
  (WebKit no da foco al tocar). Sin API de permisos, **un «no» deducido caduca**: se olvida al volver a la app (revisor de #379).
  **Los pasos de un ajuste se escriben con lo que ve cada navegador y versión** (#425: Safari sin candado; revisor de #442: aA dentro de ⋯ en iOS 26, como #417).
- **Lo que en un navegador es «ya concedido» en Safari de iOS es «preguntar» en cada visita** (#422, el director en su iPhone): #361 pedía la
  posición al abrir solo con `granted` y el botón volvía siempre. Quien la activó se recuerda (`CLAVE_UBICACION`) y se pide sola salvo
  `denied` o error 1 (se guarda «no»). Quien la activó antes cuenta (modo «gps»): **un cambio de criterio siembra a quien ya cumplía el antiguo**
  (maestro, #423). Probar el arranque con `prompt` y sin API de permisos, no solo con Chromium (`comprobar_ubicacion_recordada`).
- **Lo que flota en el mapa se mide contra los controles de cada estado, a 360 y 390, en es/eu/en y con Texto grande** (#368: el aviso de zoom
  tapaba «Activar ubicación»; revisor de #393: «Seleccionar en el mapa», con `left` y ancho libre, la pisaba a 360 en es). Cajas que se cortan en `comprobar_caja_386`.
- **El teclado de iOS no encoge la página, solo `visualViewport`** (#386, el director en su iPhone): la hoja pegada al fondo quedaba debajo y se
  escribía a ciegas. `huecoTeclado` (hoja.js) la sube; Chromium sí encoge: `comprobar_teclado` usa un `visualViewport` falso y **cubre Texto grande
  a 360 y 390** (probador de #389: Destino salía por arriba; `ResizeObserver`). Una relajación del humo, acotada al caso justo (revisor de #389).
- **Lo nuevo del humo va antes de `if __name__ == '__main__'`** (revisor de #389: `NameError`); probarlo como guion. **Quitar una comprobación por obsoleta obliga a cubrir su riesgo de otra forma** (revisor de #397: la de #234, aviso largo sobre la primera opción).
- **Un estado «ocupado» se suelta en TODAS las respuestas, y `aria-busy` no se anuncia** (revisor de #406): solo lo soltaba `watchPosition`; con
  la escucha activa contesta `getCurrentPosition` y ⌖ latía 20 s. Lo que se quita de la vista sigue para el lector en una región viva.
- **Un texto de la app que una guarda compara se repinta al cambiar de idioma** (#400): «Ubicación actual» seguía en castellano y la guarda de
  #361 anulaba tu origen (↻ decía «Elige desde dónde sales.»). Cada pieza escucha `garaiz:idioma`; la nota se guarda como función (`v.nota`).
- **Arneses**: que fallen con el código roto (`?.` si falta el doble, #386, #410). **Un fallo suelto del humo se compara con main** (#391). **Al cambiar o quitar una clave de texto, o lo que muestra un control, buscarla con `grep` en `humo.py` y en `tests/`** (revisor 2 de #467: `comprobar_mensajes_391` esperaba la clave vieja y `comprobar_chincheta`, la nota de ⌖ en Cerca). **Lo que depende del campo activo sobrevive a escribir y a plegar** (#410). **Al juntar ramas a mano, `ast.parse` no basta** (una unión dejó una función sin `return fallos`): correr el humo.
  **Al cambiar marcas o capas del mapa, `comprobar_accesibilidad` en local a 390 y 1280 antes de subir** (revisor de #421: los extremos del viaje en
  `divIcon` quitaron el SVG que tapaba los vehículos atenuados y axe midió sus números al 25 %, 1,2:1). Atenuado = sin texto, nombre en el `title`.
- **Lo que la persona construye no se tira al cambiar de pestaña** (#413, probador de #411: cambiar el idioma en Info borraba el viaje). Al salir
  se aparta lo que afecta a otras vistas (dibujo, encuadre, límites) y una respuesta tardía no mueve el mapa de otra pestaña (`apartado()`).
  **El humo compara con el estado de antes, no con un valor fijo** (revisor de #414: «la hoja arriba» fallaba a 375×667, ya bajada 14 px; a 390 no se ve).
- **Una cifra de minutos tiene que cuadrar con sus metros** (revisor de #487: «12 min a pie · 380 m» porque los minutos traían 6 min de escaleras del Topo). Lo que no es andar va en pieza aparte; prueba `test_minutos_y_metros_a_pie_cuadran` (40–100 m/min). **Una etiqueta no afirma más que su dato** (revisor de #487, vuelta 3: «Menos a pie» sobre una opción que anda más que la «cercana» de debajo, 9 de 13 búsquedas; vuelta 4: «Llega antes» con una «Más rápida» debajo). **Una etiqueta comparativa se compara con TODA la lista**, con los minutos que se ven: `etiquetaMenosAPie` = «Menos a pie» / «Llega antes» / «Equilibrada»; «Más rápida» y «Sale ya/antes», solo si lo son frente a todas (probador de #488); probarlo con respuestas reales de #488 de tres opciones) («sale_ya» es «sale antes que las demás», no «ahora») y **el humo solo usa combinaciones que el planificador puede dar**. **Navegador con turno** (choques 17 y 18/12): con carga, uno solo: `pgrep -fc '[c]hrome-headless-shell --disable-field'` en 0, en la misma orden. «Falla antes»: TODAS las nuevas y adaptadas fallan, por aserción (`split()[1]` sin `assertIn` da IndexError, #387). Tres idiomas (#209). **Al medir solapes de filas con «Texto grande», todas las cajas a la vez y sin desplazar** (#486: `rect + scrollTop` mezcla unidades con zoom y daba solapes falsos).
