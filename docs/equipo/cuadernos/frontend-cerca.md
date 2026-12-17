# Cuaderno de frontend-cerca

Zona: Cerca (lista, marcas numeradas, lugar elegido), «¿A dónde vas?» (destino, «Desde», «Cuándo»), la lista de
opciones con su detalle, el viaje en el mapa y los estados de carga y error del plan. Ficheros principales:
`planifica.js`, `viaje.js` (lo puro), `buscalugar.js`, `cerca.js` y, en lo que toca al viaje, `hoja.js` y `estilo.css`.
Desde #295 también `origen.js` (ubicación, lugar y modo). Máximo 80 líneas; leer también `comun.md`. Encuadre, zoom mínimo y
rejillas de markercluster, en `frontend-mapa.md`.

## Cambios recientes y por qué
- **Cerca en reposo** (#349 B): hoja de tres posiciones en el móvil (`data-pos` barra/reposo/entera; `alternarHoja(true)` sube a reposo,
  `false` a la barra, sin nada el paso siguiente; con un viaje, barra↔entera). Reposo = `altoReposo` (40 % de `visualViewport`, ≥ 256 px,
  hasta el 50 % si la primera salida no cabe), en `--alto-reposo`. El asa sin `aria-label`: su nombre es el resumen visible más `#hoja-accion`
  (.sr, lo que hará). En Cerca (móvil) el título no se ve: es el `aria-label` de `#cerca-lista`; la nota de tu ubicación es .sr («Cerca de
  ti»); el operador va en .sr y el icono lleva `data-letra`. Humo `comprobar_cerca_reposo` (360×640, letra grande, es/eu/en).
- **Origen único** (#295, orden #294): `origenDe(estado)` (origen.js) da `gps` (solo precisa, ≤ `PRECISION_MAX_M` = 250, una
  constante), `lugar` (elegido, o la zona aproximada: `aproximada: true`, círculo `.zona-aprox`, aviso y «Afinar») o `ninguno`
  (`fuera`). Lo elegido manda sobre el GPS hasta ⌖/«Usar mi ubicación» **con una posición precisa en Gipuzkoa** (`plataforma.origen.modo`;
  tras ⌖ sin ella, `estado.gpsPendienteHasta`, 30 s, ver la tabla del estratega en #322); el lugar ya no se borra («último lugar»). `crearUbicacion` es lo único que escribe `estado.yo`/`aprox`; Cerca se rehace solo si cambia `claveOrigen`.
  «Afinar» y «Cambiar de lugar» lanzan `garaiz:donde` (`pedirDonde`, devuelve si alguien marcó `detail.atendido`); sin selector, «Afinar»
  dice «Para afinar, activa la ubicación precisa del móvil.». El centro del mapa ya no se elige (retirado en #322).
  Pendiente de otras tareas: `planifica.js`, fichas y Tus líneas siguen mirando `estado.yo` (#298, #299).
- **«¿A dónde vas?» con «Cuándo»** (#209): arriba en Cerca; «Desde» solo sin ubicación útil; atajos con la hora de
  `Europe/Madrid`. Con un viaje, la lista y las marcas de Cerca se apartan y al cerrarlo vuelven como estaban.
- **Filas del viaje** (#234, #236, #247): orden por llegada (`ordenarOpciones`, índices en `v.datos.itinerarios`); cada 30 s
  (`crearRevision`) se marcan las que ya no dan tiempo sin cambiar altos; ↻ junto a `#hoja-asa`. La lista nunca se pide sola.
- **Lo que sale del móvil**: el plan, `fecha` y `hora` siempre y coordenadas a 5 decimales (~1 m) (#209); el buscador,
  `cerca` a 3 decimales (#250): el destino, cerca de tu ubicación útil, si no de lo elegido en «Desde», si no de
  `estado.puntoCerca`; el origen, solo de la ubicación (`puntoCerca`, pura; `cerca()` en las opciones manda sobre ella).
- **A pie por la calle** (#255): `trazoPie` (viaje.js) usa el `trazado` o la recta si no vale (forma, rango, extremos a > 300 m).
- **Estados de carga** (#140, `carga.js`): esqueleto `aria-busy`; nota `#cerca-fallo`/`#vl-fallo` (sin conexión, servidor, «ocupado:
  prueba en N s», «Datos de hace N min»); lo último de cada parada se queda en gris y SIN etiqueta (C1). Las paradas de todos se
  reintentan 10/30/90 s y paran; lo demás, al pulsar o al volver la conexión. Humo `comprobar_estados_carga`.

## Trampas
- **Reintentos con tope** (#209, #211, Q33): un 404 del id de lugar o una respuesta a más de 1 km de lo elegido se
  repiten **una vez** con `lat,lon`; el 503 «preparando ese día» (con `Retry-After`, que el proxy deja pasar), como
  mucho `MAX_REINTENTOS` (8). `comprobar_reintentos_plan` cuenta las peticiones exactas.
- **Respuestas viejas** (#209): turno `v.pedida`. «En directo» solo si todos lo son. Cada capa en su pane (`PANES`, #217).
- **Madrugada y hora pasada** (#204, #209, #247): 24:21 se enseña 00:21 «(+1 día)»; una hora pasada pide mañana y lo dice;
  «Actualizar» pide «Ahora» si el momento elegido (día y hora) ya pasó (`cuandoAlActualizar`).
- **Viajes y textos largos** (#209, `frontend-mapa.md`): 360–412 px, letra grande, CPU frenada, nombres reales en eu; ≥ 48/44 px sin solapes.
- **Posición sin `accuracy` = imprecisa** (#295): los dobles de GPS de las pruebas llevan `accuracy`; Playwright da 0 por omisión.
- **Clases que lee el humo** (#234): `JS_ADV_FILAS` mide `.adv-hora`, `.adv-que`, `.adv-llega` y `.chev`; la etiqueta de la API
  va en `.adv-etiqueta`, nunca en `.etq`.
- **Texto para el lector** (#234, #349): `oido(clave, visible)` (util.js) deja lo de alrededor en `.sr` («Sal a las» 11:03, «a» 240 m);
  guiones y «·» con `aria-hidden`. `innerText` parte los `.sr` en líneas: el humo busca con `\s+` («min\s+a pie»).
- **`min-height` en un hijo de flex le quita su mínimo automático** (#349): la hoja (columna con `max-height`) encogía el asa a 44 px y el
  título del viaje pisaba la primera opción (humo `comprobar_salida_pasada`, letra grande). Lo que no debe encoger, `flex: none`.
- `planifica.js` no lo importa `app.js`: usa `window` (mapa, estado, limitarAlFondo). `buscalugar.js` también lee
  `window.estado` y recuerda lo elegido por id de campo (#250); lo olvida al escribir o con `poner` (el lugar de Cerca que
  `pintarDesde` pone en «Desde» cuenta como `estado.puntoCerca`). Lo elegido vale aunque `#adv-viaje` esté oculto.

## Errores que no se repiten
- Dar por hecho qué capa es por su color (#217/#218: contar polilíneas por pane). Un ayudante del humo nunca devuelve `None` (#256).
- Comprobar «la fila tocada abre su opción» con la fila del medio: con los índices de la respuesta seguía abriendo la
  misma. Tocar una fila que cambia de sitio al ordenar (#236, observación del revisor de #239).
- **Lo que aparece con el tiempo ocupa un sitio reservado desde el primer pintado; nunca se inserta ni flota sobre una
  lista** (#247, tres vueltas): «Actualizar» encima de la lista la bajaba 50 px; flotando (sticky) tapaba la opción
  buena; el aviso añadido a la L3 hacía crecer la fila 21–24 px con letra grande. El humo mide `top` y alto de TODAS las
  filas, `elementFromPoint` en cada una y que nada sea `fixed`/`sticky` dentro de `#adv-viaje`, a 360 px y letra grande.
- **Nada que la persona deba ver espera a una cadena de peticiones** (#282): la bienvenida colgaba del final de cuatro (humo
  `comprobar_bienvenida_pronto`, < 2,5 s). Lo que no necesita datos sale al arrancar; lo que sí, con su esqueleto.
- **Los dobles del DOM de test_frontal son parciales** (#140): en código nuevo, propiedades (`ariaBusy`, `className`), nodos buscados al
  usarlos y, en el arnés de app.js, nombres de nivel superior únicos (un módulo nuevo va en su lista; quita `export {…} from`).
- **Una región viva que aparece a la vez que su texto no se anuncia**: el `<p role="status">` de la nota está siempre en el documento.
  Cifra y unidad con espacio duro (`\u00a0`; `\u2011` en «min-ko»): «30 / s» y «3 min- / ko» se partían (#286).
- **Conservar un dato viejo sin quitarle lo que afirma** (#286, revisor y probador, C1): seguía «● en directo» y, una hora
  después, «Hendaia 4 min» de un tren ya pasado. Lo viejo va sin etiqueta y con hora de reloj, sin los pasos ya pasados
  (`pasosVigentes`); `TestCercaFallos140` lo exige. Un dato relativo («4 min») caduca: al conservarlo, pásalo a absoluto.
- **Cambiar el modo antes de tener el dato** (#322, revisor): ⌖ pasaba a `gps` antes de saber si había posición; con el permiso
  denegado Cerca quedaba vacía (también al recargar) y con ±5 km la zona aproximada sustituía a «Gros». Un estado guardado solo cambia
  cuando llega lo que lo justifica. `TestOrigenUnico295` (⌖ denegado / impreciso con lugar) y humo `comprobar_lugar_persistente`, (2b).
- **Probar ⌖ y «Afinar» también en Mapa; un aviso nunca pide algo sin hacerlo posible** (#322, probador). `near you` con `\b` (#295).
- **REGLA (tres vueltas: #322 B2, revisor de #322 y de #329): un dato que escriben la app y la persona no sirve como elección; la
  elección va en un objeto que solo crea la persona.** El centro del mapa lo mueven el encuadre, ⌖, `flyTo` y la persona: ninguna
  detección (marca «a mano», ventana de 1 s) los separó. Se retiró «elegir el centro»; si vuelve a hacer falta, un objeto propio (p. ej. una
  chincheta que solo pone la persona), nunca el centro. Prueba: arrastrar, `setView` y pestañas en cualquier orden → nada elige.
- **Una intención pendiente lleva siempre plazo y una sola función que la cancela; cualquier elección explícita la llama** (#322, dos
  vueltas: `quiereGps` no moría al elegir otro lugar ni con un error). `cancelarPendiente()` y `TestReglaBotonFrenteAlLugar322` (13 casos).
- «Falla antes»: fallan TODAS las nuevas; una que ya pasa en main va dentro de otra que falla (#140). Textos en tres idiomas (#209).
