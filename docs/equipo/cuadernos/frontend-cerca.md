# Cuaderno de frontend-cerca

Zona: Cerca (lista, marcas numeradas, lugar elegido), «¿A dónde vas?» (destino, «Desde», «Cuándo»), la lista de
opciones con su detalle, el viaje en el mapa y los estados de carga y error del plan. Ficheros principales:
`planifica.js`, `viaje.js` (lo puro), `buscalugar.js`, `cerca.js` y, en lo que toca al viaje, `hoja.js` y `estilo.css`.
Máximo 80 líneas: lo viejo se borra y lo repetido se junta. Leer también `comun.md`. El encuadre, el zoom mínimo y
las rejillas de markercluster están en `frontend-mapa.md`: aquí no se repiten.

## Cambios recientes y por qué
- **«¿A dónde vas?» con «Cuándo»** (#209): arriba en Cerca; «Desde» solo sin ubicación útil; atajos con la hora de
  `Europe/Madrid`. Con un viaje, la lista y las marcas de Cerca se apartan y al cerrarlo vuelven como estaban.
- **La fila de cada opción** (#234): tres líneas como Maps. Orden por llegada (`ordenarOpciones`); `pintar` guarda esa lista
  en `v.datos.itinerarios` para que fila, detalle y mapa usen los mismos índices. «Llega antes» no sale si otra empata.
- **La lista envejece** (#236, #247): cada 30 s (`crearRevision`) se marcan las que ya no dan tiempo sin cambiar el alto
  de nada; ↻ (44 px) en la cabecera, hermano de `#hoja-asa`, solo cambia de color. La lista nunca se pide sola.
- **Lo que sale del móvil**: el plan, `fecha` y `hora` siempre y coordenadas a 5 decimales (~1 m) (#209); el buscador,
  `cerca` a 3 decimales (#250): el destino, cerca de tu ubicación útil, si no de lo elegido en «Desde», si no de
  `estado.puntoCerca`; el origen, solo de la ubicación (`puntoCerca`, pura; `cerca()` en las opciones manda sobre ella).
- **A pie por la calle** (#255): `trazoPie` (pura, `viaje.js`) usa el `trazado` del tramo o vuelve a la recta si no vale (forma,
  rango, `MAX_TRAZADO_PIE`, extremos a > 300 m: [lon, lat] está en rango y solo lo pilla esto). Humo `comprobar_pie_trazado`.
- **Estados de carga** (#140, `carga.js`): esqueleto con `aria-busy` en Cerca (paradas y salidas) y Líneas; nota `#cerca-fallo` /
  `#vl-fallo` que dice sin conexión, servidor o «ocupado: prueba en N s» (429/503 con Retry-After) y «Datos de hace N min»; lo
  último de cada parada (`ultimas`) se queda, en gris (`.viejo`) y SIN etiqueta (`sinEtiqueta`: C1). Las paradas de todos (`crearParadasPlan`) se reintentan solas
  10/30/90 s y paran; lo demás, solo al pulsar o una vez al volver la conexión (`online`). Humo `comprobar_estados_carga`.
- **Bienvenida al arrancar** (#282): salía tras /api/rutas → datos → lineas → plan/paradas (7–8 s, con el mapa ya en uso). Ahora sin
  esperar a nada (~0,6 s en la Raspberry); si se cierra sin paradas, el encuadre espera (`alCargarParadas`). Humo
  `comprobar_bienvenida_pronto` retiene toda la API y exige < 2,5 s.

## Trampas
- **Reintentos con tope** (#209, #211, Q33): un 404 del id de lugar o una respuesta a más de 1 km de lo elegido se
  repiten **una vez** con `lat,lon`; el 503 «preparando ese día» (con `Retry-After`, que el proxy deja pasar), como
  mucho `MAX_REINTENTOS` (8). `comprobar_reintentos_plan` cuenta las peticiones exactas.
- **Respuestas viejas**: cada petición lleva un turno (`v.pedida`). Al cambiar de destino o de hora, la anterior se
  descarta y su reintento se cancela (`clearTimeout(v.reintento)`). Un fallo al pintar no es de red: el `try`, solo en la petición (#209).
- **«En directo» solo si todos los vehículos lo son** (#209): una opción con un bus en tiempo real y otro de horario
  dice «horario». La nota honesta sale de las opciones que se enseñan, no del estado general.
- **Madrugada y hora pasada** (#204, #209, #247): 24:21 se enseña 00:21 «(+1 día)»; una hora pasada pide mañana y lo dice;
  «Actualizar» pide «Ahora» si el momento elegido (día y hora) ya pasó (`cuandoAlActualizar`).
- **La ruta bajo la hoja** (#209): la hoja baja a media altura y el viaje se encuadra en lo visible (`frontend-mapa.md`).
- **Viajes largos** (#209: Tolosa, Oñati): no cabían con el zoom mínimo (detalle en `frontend-mapa.md`). Probar a 360,
  375, 390 y 412 px, letra grande y CPU frenada (`comprobar_viaje_largo`, `comprobar_alejar_cargando`), no solo a 1280.
- **Panes que la atenuación no cubría** (#217, #218): los tramos de los trenes van en `tramos`. Una capa en un pane propio
  decide qué hace con un viaje (`TestViajeSinLineasDeCerca217`); repasar `PANES` de `mapa.js` y los de `planifica.js`.
- **Textos largos** (#209): nombres reales («Donostia-San Sebastián Amara Geltokia / Estación de Amara») en eu y a
  360 px. Las filas y botones del humo miden ≥ 48/44 px sin solaparse (`JS_ADV_FILAS`).
- **Clases que lee el humo** (#234): `JS_ADV_FILAS` mide `.adv-hora`, `.adv-que`, `.adv-llega` y `.chev`, y
  exige que toda `.etq` de la fila sea «horario» con «+1 h». La etiqueta de la API va en `.adv-etiqueta`, nunca en
  `.etq`. La fila «A pie» no tiene `.adv-llega` (`JS_ADV_FILAS` filtra los null); «+1 h» del humo la incluye.
- **Texto para el lector** (#234): `oido(clave, visible)` parte la traducción por el hueco y deja lo de alrededor en
  `.sr` («Sal a las» 11:03). Así vale en las tres lenguas sin duplicar la hora; guiones y «·» llevan `aria-hidden`.
- `planifica.js` no lo importa `app.js`: usa `window` (mapa, estado, limitarAlFondo). `buscalugar.js` también lee
  `window.estado` y recuerda lo elegido por id de campo (#250); lo olvida al escribir o con `poner` (el lugar de Cerca que
  `pintarDesde` pone en «Desde» cuenta como `estado.puntoCerca`). Lo elegido vale aunque `#adv-viaje` esté oculto.

## Errores que no se repiten
- Dar por hecho qué capa es por el color que «parece»: la «línea del Topo» de #217 eran los tramos de Renfe.
  Reproducir con un fixture y contar las polilíneas por pane en cada estado (`comprobar_viaje_sin_lineas`, #218).
- Pruebas de frontend en `test_frontal.py`, en una clase propia junto a las de su tema (no al final, #234).
- Un ayudante del humo que devuelve `None` cuando no sale algo: el que lo desempaqueta cae y se pierde el resto del
  recorrido. Devolver un vacío del mismo tipo (`({}, [])`) y apuntar el fallo (#256, revisor).
- Comprobar «la fila tocada abre su opción» con la fila del medio: con los índices de la respuesta seguía abriendo la
  misma. Tocar una fila que cambia de sitio al ordenar (#236, observación del revisor de #239).
- Probar algo con horas solo en el mismo día (#247): «Actualizar» tras la medianoche pedía la noche siguiente y, a las
  23:50, «+30 min» (de mañana) no arrancaba la revisión. Cada prueba de horas cruza la medianoche en los dos sentidos.
- **Lo que aparece con el tiempo ocupa un sitio reservado desde el primer pintado; nunca se inserta ni flota sobre una
  lista** (#247, tres vueltas): «Actualizar» encima de la lista la bajaba 50 px; flotando (sticky) tapaba la opción
  buena; el aviso añadido a la L3 hacía crecer la fila 21–24 px con letra grande. El humo mide `top` y alto de TODAS las
  filas, `elementFromPoint` en cada una y que nada sea `fixed`/`sticky` dentro de `#adv-viaje`, a 360 px y letra grande.
- Un texto nuevo sin sus tres idiomas o un recuento en euskera mal ordenado («Aukera 1» → «1 aukera», #209).
- **Nada que la persona deba ver espera a una cadena de peticiones** (#282): la bienvenida colgaba del final de cuatro. Lo que no
  necesita datos sale al arrancar; lo que sí, con su esqueleto.
- **Los dobles del DOM de test_frontal son parciales** (#140): `setAttribute`, `classList.remove` o un `closest` nulo rompían 60 pruebas.
  En código nuevo: propiedades (`ariaBusy`, `ariaDisabled`, `className`), buscar los nodos al usarlos (`crearNotaFallo`) y el arnés de
  app.js junta los módulos en un ámbito (nombres de nivel superior únicos; un módulo nuevo va en su lista).
- **Una región viva que aparece a la vez que su texto no se anuncia**: el `<p role="status">` de la nota está siempre en el documento.
  Cifra y unidad con espacio duro (`\u00a0`; `\u2011` en «min-ko»): «30 / s» y «3 min- / ko» se partían (#286).
- **Conservar un dato viejo sin quitarle lo que afirma** (#286, revisor y probador, C1): seguía «● en directo» y, una hora
  después, «Hendaia 4 min» de un tren ya pasado. Lo viejo va sin etiqueta y con hora de reloj, sin los pasos ya pasados
  (`pasosVigentes`); `TestCercaFallos140` lo exige. Un dato relativo («4 min») caduca: al conservarlo, pásalo a absoluto.
- «Falla antes» exige que fallen TODAS las pruebas nuevas: una que ya pasa en main (el caso `?parada=`) va dentro de otra que falla (#140).
