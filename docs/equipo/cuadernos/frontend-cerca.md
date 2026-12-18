# Cuaderno de frontend-cerca

Zona: Cerca (lista, marcas numeradas, lugar elegido), «¿A dónde vas?» (Origen y Destino, «Cuándo»), la lista de
opciones con su detalle, el viaje en el mapa y los estados de carga y error del plan. Ficheros principales:
`planifica.js`, `origendestino.js`, `viaje.js` (lo puro), `buscalugar.js`, `cerca.js`, `hoja.js` y `estilo.css`.
Desde #295 también `origen.js` (ubicación, lugar y modo). Máximo 80 líneas; leer también `comun.md`. Encuadre, zoom mínimo y
rejillas de markercluster, en `frontend-mapa.md`.

## Cambios recientes y por qué
- **De dónde a dónde** (#349 C, `origendestino.js`): tocar «¿A dónde vas?» abre Origen y Destino (`#panel-cerca.od-abierto`: lista, nota y
  marcas fuera e `inert`; hoja entera); foco a Destino, o a Origen si falta o se pidió con `garaiz:donde` (Afinar, «Cerca de…», «Dinos
  dónde estás»). Escape/«Cerrar» devuelven el foco al campo y la lista (mismo scroll si el origen no cambió). ✕ solo borra el destino.
  Recientes: 5 destinos en `plataforma.destinos`, nunca en una petición. Sin conexión, Origen ofrece recientes y paradas guardadas.
  Al arrancar solo se escucha el GPS con el permiso ya concedido (`arrancar`, estado `sin-pedir`). «Toca el mapa» = chincheta de
  frontend-mapa (#355, `window.Chincheta`, sin `inicial`). Cerca avisa de cada cambio de origen con `garaiz:origen`.
  Humo `comprobar_de_donde_a_donde` (denegado, ±5 km, denegado siempre). Tras seguir un bus, la hoja vuelve a su posición (`seguir.js`).
- **Cerca en reposo** (#349 B): hoja de tres posiciones en el móvil (`data-pos` barra/reposo/entera; `alternarHoja(true)` sube a reposo,
  `false` a la barra, sin nada el paso siguiente; con un viaje, barra↔entera). Reposo = `altoReposo` (40 % de `visualViewport`, ≥ 256 px,
  hasta el 50 % si la primera salida no cabe), en `--alto-reposo`. El asa sin `aria-label`: su nombre es el resumen visible más `#hoja-accion`
  (.sr, lo que hará). En Cerca (móvil) el título no se ve: es el `aria-label` de `#cerca-lista`; la nota de tu ubicación es .sr («Cerca de
  ti»); el operador va en .sr y el icono lleva `data-letra`. Humo `comprobar_cerca_reposo` (360×640, letra grande, es/eu/en).
- **Origen único** (#295, orden #294): `origenDe(estado)` (origen.js) da `gps` (solo precisa, ≤ `PRECISION_MAX_M` = 250, una
  constante), `lugar` (elegido, o la zona aproximada: `aproximada: true`, círculo `.zona-aprox`, aviso y «Afinar») o `ninguno`
  (`fuera`). Lo elegido manda sobre el GPS hasta ⌖/«Usar mi ubicación» **con una posición precisa en Gipuzkoa** (`plataforma.origen.modo`;
  tras ⌖ sin ella, `estado.gpsPendienteHasta`, 30 s, ver la tabla del estratega en #322); el lugar ya no se borra («último lugar»). `crearUbicacion` es lo único que escribe `estado.yo`/`aprox`; Cerca se rehace solo si cambia `claveOrigen`.
  `pedirDonde` devuelve si alguien marcó `detail.atendido`; sin panel, «Afinar» explica cómo afinar. El centro del mapa ya no se elige (#322).
- **Filas del viaje** (#234, #236, #247; «Cuándo» con la hora de `Europe/Madrid`, #209): orden por llegada (`ordenarOpciones`, índices en `v.datos.itinerarios`); cada 30 s
  (`crearRevision`) se marcan las que ya no dan tiempo sin cambiar altos; ↻ junto a `#hoja-asa`. La lista nunca se pide sola.
- **Lo que sale del móvil**: el plan con `fecha`, `hora` y 5 decimales (#209); el buscador, `cerca` a 3 decimales del origen de `origenDe` (#250).
- **Estados de carga** (#140, `carga.js`): esqueleto `aria-busy`; lo viejo en gris y SIN etiqueta (C1); paradas reintentadas 10/30/90 s.

## Trampas
- **Reintentos con tope** (#209, Q33): 404 del id o respuesta a > 1 km de lo elegido, **una vez** con `lat,lon`; 503 «preparando»
  (`Retry-After`), como mucho `MAX_REINTENTOS` (8). `comprobar_reintentos_plan` cuenta las peticiones exactas.
- **Respuestas viejas** (#209): turno `v.pedida`; «en directo» solo si todos lo son; cada capa en su pane (#217); el humo nunca da `None` (#256).
- **Madrugada y hora pasada** (#204, #247): 24:21 es 00:21 «(+1 día)»; hora pasada → mañana; «Actualizar» con el momento pasado → «Ahora».
- **Viajes y textos largos** (#209): 360–412 px, letra grande, CPU frenada, nombres reales en eu; ≥ 48/44 px sin solapes. Un nombre largo
  baja la distancia a la segunda línea: aceptado por el probador (#361), mejor que cortar con «…».
- **Sin `accuracy` = imprecisa** (#295). El humo mide `.adv-hora/.adv-que/.adv-llega/.chev`; la etiqueta, en `.adv-etiqueta` (#234).
- **Texto para el lector** (#234, #349): `oido()` (util.js) deja lo de alrededor en `.sr`; «·» con `aria-hidden`; el humo busca con `\s+`.
- **`min-height` en un hijo de flex le quita su mínimo automático** (#349): el asa encogía a 44 px; lo que no debe encoger, `flex: none`.
- `planifica.js` no lo importa `app.js`: usa `window` (mapa, estado, cerca, ponerHoja, Chincheta). `buscalugar.js` lee `window.estado` y
  recuerda lo elegido por id de campo (#250). Sin `import()` dinámico de un módulo que quizá no existe: el 404 es un fallo del humo.
- **`i18n.js` en el tope de 400 líneas**: al retirar una pieza, quita sus textos (C quitó los del selector viejo: 10 claves sin uso).

## Errores que no se repiten
- **Lo que aparece con el tiempo ocupa un sitio reservado desde el primer pintado; nunca se inserta ni flota sobre una
  lista** (#247, tres vueltas): «Actualizar» encima de la lista la bajaba 50 px; flotando (sticky) tapaba la opción
  buena; el aviso añadido a la L3 hacía crecer la fila 21–24 px con letra grande. El humo mide `top` y alto de TODAS las
  filas, `elementFromPoint` en cada una y que nada sea `fixed`/`sticky` dentro de `#adv-viaje`, a 360 px y letra grande.
- **Nada visible espera a una cadena de peticiones** (#282, `comprobar_bienvenida_pronto` < 2,5 s): sin datos, al arrancar; con, esqueleto.
- **Los dobles del DOM de test_frontal son parciales** (#140): en código nuevo, propiedades (`ariaBusy`, `className`), nodos buscados al
  usarlos y, en el arnés de app.js, nombres de nivel superior únicos (un módulo nuevo va en su lista; quita `export {…} from`).
- **Región viva siempre en el documento** (si aparece con su texto, no se anuncia). Cifra y unidad con `\u00a0` (`\u2011` en «min-ko», #286).
- **Lo viejo no afirma** (#286, C1): «● en directo» y «Hendaia 4 min» de un tren pasado. Sin etiqueta, hora de reloj, sin pasos pasados
  (`pasosVigentes`, `TestCercaFallos140`). Un dato relativo («4 min») caduca: al conservarlo, pásalo a absoluto.
- **Cambiar el modo antes de tener el dato** (#322, revisor): ⌖ pasaba a `gps` antes de saber si había posición; con el permiso
  denegado Cerca quedaba vacía (también al recargar) y con ±5 km la zona aproximada sustituía a «Gros». Un estado guardado solo cambia
  cuando llega lo que lo justifica. `TestOrigenUnico295` (⌖ denegado / impreciso con lugar) y humo `comprobar_lugar_persistente`, (2b).
- **REGLA (tres vueltas: #322 B2, revisor de #322 y de #329): un dato que escriben la app y la persona no sirve como elección; la
  elección va en un objeto que solo crea la persona.** El centro del mapa lo mueven el encuadre, ⌖, `flyTo` y la persona: ninguna
  detección (marca «a mano», ventana de 1 s) los separó. Se retiró «elegir el centro»; si vuelve a hacer falta, un objeto propio (p. ej. una
  chincheta que solo pone la persona), nunca el centro. Prueba: arrastrar, `setView` y pestañas en cualquier orden → nada elige.
- **Una intención pendiente lleva siempre plazo y una sola función que la cancela; cualquier elección explícita la llama** (#322, dos
  vueltas: `quiereGps` no moría al elegir otro lugar ni con un error). `cancelarPendiente()` y `TestReglaBotonFrenteAlLugar322` (13 casos).
- **Un nombre que ya trae su frase no se envuelve en otra** (#361, revisor): «Cerca de Junto a Par Uno» / «Near Next to…». `nombreLugar` da
  «Junto a {parada}»; para «Cerca de …», `textoCercaDe` (parada sin «Junto a», punto con frase propia). Probar es/eu/en con cada `origen`.
- **Un control que aún no vale dice qué hacer; con dos campos, una sola lista y lo escrito no se borra** (#361, probador): la chincheta con
  `inicial` salía clavada y «Estoy aquí» muerto. Un aviso nunca pide algo sin hacerlo posible; probar ⌖ y «Afinar» también en Mapa (#322).
- **REGLA: la invariante va donde se gasta, no en cada camino** (#361, vueltas 4 y 5: con «Amara» escrito el viaje salía de Gros, primero
  sin más y luego tras ⌖ sin permiso). Una sola guarda, `od.origenParaPedir()`, justo antes de `/api/plan/planificar`: el origen solo sale
  si Origen dice su nombre; si no, se anula. Lo de cada camino (`escrito`) solo pinta. Prueba: estado forzado distinto del campo → nada.
- **Un mismo gesto, un mismo camino** (#368, 2+6): «Usar mi ubicación» daba el «no» en un aviso viejo; ahora `window.pedirUbicacion(quien)`
  (WebKit no da foco al tocar). Sin API de permisos, **un «no» deducido caduca**: se olvida al volver a la app (revisor de #379).
- **Lo que flota en el mapa se mide contra los controles de cada estado** (#368, probador): la píldora «Activar ubicación» quedaba tapada por
  el aviso de zoom; en el móvil va debajo (68 px). `comprobar_aviso_no_tapa_activar` mide contra `'.controles .control, .leaflet-control-attribution'`.
- **El teclado de iOS no encoge la página, solo `visualViewport`** (#386, el director en su iPhone): la hoja pegada al fondo quedaba debajo y se
  escribía a ciegas. `huecoTeclado` (hoja.js) la sube al borde del teclado; Chromium sí encoge: el humo `comprobar_teclado` usa un `visualViewport` falso.
- **Navegador de uno en uno** (choques el 17/12): `pgrep -f "[c]hrome-headless"` antes de cada tanda y esperar; `nice`, nada abierto.
- «Falla antes»: fallan TODAS las nuevas (también las adaptadas: quitar una expectativa no falla; #361). Tres idiomas (#209).
