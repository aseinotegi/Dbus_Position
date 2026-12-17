# Cuaderno de frontend-cerca

Zona: Cerca (lista, marcas numeradas, lugar elegido), «¿A dónde vas?» (destino, «Desde», «Cuándo»), la lista de
opciones con su detalle, el viaje en el mapa y los estados de carga y error del plan. Ficheros principales:
`planifica.js`, `viaje.js` (lo puro), `buscalugar.js`, `cerca.js` y, en lo que toca al viaje, `hoja.js` y `estilo.css`.
Desde #295 también `origen.js` (ubicación, lugar y modo). Máximo 80 líneas; leer también `comun.md`. Encuadre, zoom mínimo y
rejillas de markercluster, en `frontend-mapa.md`.

## Cambios recientes y por qué
- **Origen único** (#295, orden #294): `origenDe(estado)` (origen.js) da `gps` (solo precisa, ≤ `PRECISION_MAX_M` = 250, una
  constante), `lugar` (elegido, o la zona aproximada: `aproximada: true`, círculo `.zona-aprox`, aviso y «Afinar») o `ninguno`
  (`fuera`). Lo elegido manda sobre el GPS hasta ⌖/«Usar mi ubicación» **con una posición precisa en Gipuzkoa** (`plataforma.origen.modo`;
  tras ⌖ sin ella, `estado.gpsPendienteHasta`, 30 s, ver la tabla del estratega en #322); el lugar ya no se borra («último lugar»). `crearUbicacion` es lo único que escribe `estado.yo`/`aprox`; Cerca se rehace solo si cambia `claveOrigen`.
  «Afinar», «Cambiar de lugar», la píldora y ⌖ sin permiso ni lugar lanzan `garaiz:donde` (`pedirDonde`).
- **«¿Dónde estás?»** (#296, `dondeestas.js`): contenido de Cerca sin origen; se abre solo una vez al cerrar la bienvenida
  (`plataforma.donde.visto`; el humo lo siembra salvo en `comprobar_selector`). Dos vías del mismo peso (`.donde-op`), buscar, mapa
  (cruz en el centro visible; `JUNTO_A_M` = 300 → «Junto a {parada}») y «Último lugar». Píldora `#pildora-donde` en Mapa y Cerca.
  Pendiente de otras tareas: `planifica.js`, fichas y Tus líneas siguen mirando `estado.yo` (#298, #299).
- **«¿A dónde vas?»** (#209): «Desde» solo sin ubicación útil; hora de `Europe/Madrid`; con un viaje, Cerca se aparta y vuelve.
- **Filas del viaje** (#234, #247): orden por llegada (`ordenarOpciones`); `crearRevision` marca las que ya no dan tiempo.
- **Lo que sale del móvil**: el plan, `fecha`, `hora` y coordenadas a 5 decimales (#209); el buscador, `cerca` a 3 decimales (#250):
  de tu ubicación útil, si no de «Desde», si no de `estado.puntoCerca`.
- **A pie por la calle** (#255): `trazoPie` usa el `trazado` o la recta si no vale (extremos a > 300 m pillan [lon, lat] cruzado).
- **Estados de carga** (#140, `carga.js`): esqueleto `aria-busy`; nota `#cerca-fallo`/`#vl-fallo` (sin conexión, servidor, «ocupado:
  prueba en N s», «Datos de hace N min»); lo último de cada parada se queda en gris y SIN etiqueta (C1). Las paradas de todos se
  reintentan 10/30/90 s y paran; lo demás, al pulsar o al volver la conexión. Humo `comprobar_estados_carga`.

## Trampas
- **Reintentos con tope** (#209, #211, Q33): un 404 del id de lugar o una respuesta a más de 1 km de lo elegido se
  repiten **una vez** con `lat,lon`; el 503 «preparando ese día» (con `Retry-After`, que el proxy deja pasar), como
  mucho `MAX_REINTENTOS` (8). `comprobar_reintentos_plan` cuenta las peticiones exactas.
- **Respuestas viejas** (#209): turno `v.pedida`, la anterior se descarta. «En directo» solo si todos los vehículos lo son.
- **Madrugada y hora pasada** (#204, #247): 24:21 es 00:21 «(+1 día)»; una hora pasada pide mañana; ver `cuandoAlActualizar`.
- **Viajes largos y la ruta bajo la hoja** (#209): ver `frontend-mapa.md`. Probar a 360, 375, 390 y 412 px, letra grande y CPU
  frenada (`comprobar_viaje_largo`, `comprobar_alejar_cargando`), no solo a 1280.
- **GPS de prueba sin `accuracy` = imprecisa** (Playwright da 0); **Leaflet ignora `setView` durante un zoom animado**: `irAMi` espera a `zoomend` (#295).
- **Panes que la atenuación no cubría** (#217, #218): cada capa en un pane propio decide qué hace con un viaje (`PANES`, mapa.js).
- **Textos largos** (#209): nombres reales en eu y a 360 px; filas y botones ≥ 48/44 px sin solaparse.
- **Clases que lee el humo** (#234): `JS_ADV_FILAS` mide `.adv-hora`, `.adv-que`, `.adv-llega` y `.chev`; la etiqueta de la API
  va en `.adv-etiqueta`, nunca en `.etq`.
- **Texto para el lector** (#234): `oido(clave, visible)` parte la traducción por el hueco y deja lo de alrededor en
  `.sr` («Sal a las» 11:03). Así vale en las tres lenguas sin duplicar la hora; guiones y «·» llevan `aria-hidden`.
- `planifica.js` no lo importa `app.js`: usa `window` (mapa, estado, limitarAlFondo). `buscalugar.js` también lee
  `window.estado` y recuerda lo elegido por id de campo (#250); lo olvida al escribir o con `poner` (el lugar de Cerca que
  `pintarDesde` pone en «Desde» cuenta como `estado.puntoCerca`). Lo elegido vale aunque `#adv-viaje` esté oculto.

## Errores que no se repiten
- Dar por hecho qué capa es por su color (#217 eran los tramos de Renfe): contar polilíneas por pane con un fixture (#218).
- Un ayudante del humo que devuelve `None`: quien lo desempaqueta cae. Devolver un vacío del mismo tipo y apuntar el fallo (#256).
- «La fila tocada abre su opción»: tocar una fila que cambia de sitio al ordenar, no la del medio (#236).
- **Lo que aparece con el tiempo ocupa un sitio reservado desde el primer pintado; nunca se inserta ni flota sobre una lista**
  (#247, tres vueltas: «Actualizar» bajaba la lista, sticky tapaba la opción buena). El humo mide `top`, alto y `elementFromPoint` de
  TODAS las filas y que nada sea `fixed`/`sticky` dentro de `#adv-viaje`, a 360 px y letra grande.
- Un texto nuevo sin sus tres idiomas o un recuento en euskera mal ordenado («Aukera 1» → «1 aukera», #209).
- **Nada que la persona deba ver espera a una cadena de peticiones** (#282): lo que no necesita datos sale al arrancar.
- **Los dobles del DOM de test_frontal son parciales** (#140): en código nuevo, propiedades (`ariaBusy`, `className`), nodos buscados al
  usarlos y, en el arnés de app.js, nombres de nivel superior únicos (un módulo nuevo va en su lista; quita `export {…} from`).
- Buscar «de ti» en inglés con `near you` a secas: «near your approximate area» lo contiene. Con `\b` (`HABLA_DE_TI`, #295).
- **Una región viva que aparece a la vez que su texto no se anuncia**: el `<p role="status">` de la nota está siempre en el documento.
  Cifra y unidad con espacio duro (`\u00a0`; `\u2011` en «min-ko»): «30 / s» y «3 min- / ko» se partían (#286).
- **Conservar un dato viejo sin quitarle lo que afirma** (#286, revisor y probador, C1): seguía «● en directo» y, una hora
  después, «Hendaia 4 min» de un tren ya pasado. Lo viejo va sin etiqueta y con hora de reloj, sin los pasos ya pasados
  (`pasosVigentes`); `TestCercaFallos140` lo exige. Un dato relativo («4 min») caduca: al conservarlo, pásalo a absoluto.
- **Cambiar el modo antes de tener el dato** (#322, revisor): ⌖ pasaba a `gps` antes de saber si había posición; con el permiso
  denegado Cerca quedaba vacía (también al recargar) y con ±5 km la zona aproximada sustituía a «Gros». Un estado guardado solo cambia
  cuando llega lo que lo justifica. `TestOrigenUnico295` (⌖ denegado / impreciso con lugar) y humo `comprobar_lugar_persistente`, (2b).
- **Probar ⌖ y «Afinar» también en Mapa, y un aviso nunca pide algo sin dar la forma de hacerlo** (#322, probador): ⌖ con ±5 km
  llevaba el mapa a una zona vacía sin círculo (solo se dibujaba en la capa de Cerca) y el aviso decía «Dinos dónde estás» sin botón;
  «Afinar» ofrecía «Usar el centro del mapa» con el mapa en la propia zona y convertía la posición mala en un lugar que mandaba.
  La zona la dibuja `origen.js` en todas las pestañas. **No bloquear por «dentro del círculo»**: ±5 km es casi todo Donostia y dejaba
  sin botón a quien arrastra el mapa a su calle. Se bloquea solo lo no elegido: el mapa sin desplazar a mano (la distancia no sirve: Cerca encuadra).
  «A mano» es solo lo que desplaza el centro (arrastrar, flechas), no acercar ni Tab; y si se oculta lo que tenía el foco, pásalo al botón (revisor).
- **Una intención pendiente lleva siempre plazo y una sola función que la cancela; cualquier elección explícita la llama** (#322, dos
  vueltas: `quiereGps` no moría al elegir otro lugar ni con un error). `cancelarPendiente()` y `TestReglaBotonFrenteAlLugar322` (13 casos).
- **Dos tandas de Chromium a la vez** (#322): esperar SIEMPRE a que `pgrep -f "[c]hrome-headless"` no devuelva nada.
- **Lo nuevo arriba del mapa pisa a lo que ya estaba** (#296): bajar los avisos con `body:has(#pildora-donde:not([hidden]))`; el humo mide solapes.
- **«Elegir en el mapa» con la zona aproximada** (#296): el mismo criterio; `movidoAMano` lo lleva `cerca.js` y se lo pasa a `dondeestas.js`.
- **El mapa no sale de Gipuzkoa** (`maxBounds`, #296): «Estoy aquí» desactivado fuera solo se prueba quitando los límites en el humo.
- «Falla antes» exige que fallen TODAS las pruebas nuevas y por aserción: una que ya pasa en main va dentro de otra que falla (#140);
  `re.search(...).group()` sobre main da error, no fallo: `assertIsNotNone` antes (#296).
