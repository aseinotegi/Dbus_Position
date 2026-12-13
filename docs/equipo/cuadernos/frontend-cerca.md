# Cuaderno de frontend-cerca

Zona: Cerca (lista, marcas numeradas, lugar elegido), «¿A dónde vas?» (destino, «Desde», «Cuándo»), la lista de
opciones con su detalle, el viaje en el mapa y los estados de carga y error del plan. Ficheros principales:
`planifica.js`, `viaje.js` (lo puro), `buscalugar.js`, `cerca.js` y, en lo que toca al viaje, `hoja.js` y `estilo.css`.
Máximo 80 líneas: lo viejo se borra y lo repetido se junta. Leer también `comun.md`. El encuadre, el zoom mínimo y
las rejillas de markercluster están en `frontend-mapa.md`: aquí no se repiten.

## Cambios recientes y por qué
- **«¿A dónde vas?» con «Cuándo»** (#209, v0.77.0): campo arriba en Cerca, sin pestaña nueva. «Desde» solo sin
  ubicación útil. Atajos «Ahora · +30 min · +1 h · Salir a las…» con la hora de Gipuzkoa (`Europe/Madrid`). Una fila
  por opción que se despliega. Con un viaje, la lista y las marcas de Cerca se apartan. Al cerrar (✕, otra pestaña u
  otro destino), Cerca y el mapa vuelven como estaban.
- **La fila de cada opción** (#234): tres líneas como Maps o Citymapper: «salida de casa – llegada · duración»,
  placas · hora de subir · parada, y etiqueta · minutos a pie · en directo/horario. La lista se ordena por llegada
  (`ordenarOpciones`, pura; empates: andando, sale más tarde, menos a pie, orden de la API) y `pintar` guarda esa
  lista en `v.datos.itinerarios`, para que fila, detalle y mapa usen los mismos índices. «Llega antes» no se pinta si
  otra llega en el mismo minuto. Duración como Google Maps («1 h», «1 h 5 min»).
- **La lista envejece** (#236): cada 30 s (`crearRevision`, nunca dos intervalos), con opciones de hoy, ayer o mañana
  y la app a la vista, se marcan las que ya no dan tiempo («Hora de salir pasada»; `salidaPasada` con la fecha pedida)
  sin cambiar el alto de nada: hora de salir tachada y «Hora de salir pasada» superpuesto a la L3 (oculta, sigue dando
  el alto). ↻ (44×44 px) va en la cabecera, hermano de `#hoja-asa` (el asa es un botón), con el hueco reservado; al
  caducar solo cambia de color (decisión del director, #247). Al pulsarlo, la lista vieja sigue hasta la nueva. El
  lector oye una vez `#adv-caduca`. La lista nunca se pide sola; «A pie» no caduca. Desempate: menos transbordos.
- **Desplazar hasta la primera opción** (#234): `desplazarALista`; el humo exige fila a ≤ 30 px y nota nunca partida.
- **Lo que sale del móvil**: el plan, `fecha` y `hora` siempre y coordenadas a 5 decimales (~1 m) (#209); el buscador,
  `cerca` a 3 decimales (#250): el destino, cerca de tu ubicación útil, si no de lo elegido en «Desde», si no de
  `estado.puntoCerca`; el origen, solo de la ubicación (`puntoCerca`, pura; `cerca()` en las opciones manda sobre ella).
- **A pie por la calle** (#255): el planificador puede mandar `trazado` ([lat, lon]) en cada tramo a pie; `trazoPie` (pura, en
  `viaje.js`) lo usa entero o vuelve a la recta (`trazo`) si falta, no es lista, < 2 puntos, uno no numérico o fuera de rango,
  más de `MAX_TRAZADO_PIE` o extremos a > 300 m de los del tramo ([lon, lat] está en rango:
  solo lo pilla esto); sobre `PUNTOS_PIE` se aclara con los extremos. Encuadre con esos puntos; humo `comprobar_pie_trazado`.

## Trampas
- **Reintentos con tope** (#209, #211, Q33): un 404 del id de lugar o una respuesta a más de 1 km de lo elegido se
  repiten **una vez** con `lat,lon`; el 503 «preparando ese día» (con `Retry-After`, que el proxy deja pasar), como
  mucho `MAX_REINTENTOS` (8). `comprobar_reintentos_plan` cuenta las peticiones exactas.
- **Respuestas viejas**: cada petición lleva un turno (`v.pedida`). Al cambiar de destino o de hora, la anterior se
  descarta y su reintento se cancela (`clearTimeout(v.reintento)`). Un fallo al pintar no es de red: el `try`, solo en la petición (#209).
- **«En directo» solo si todos los vehículos lo son** (#209): una opción con un bus en tiempo real y otro de horario
  dice «horario». La nota honesta sale de las opciones que se enseñan, no del estado general.
- **Madrugada** (#204, #209): el planificador da 24:21. Se enseña la hora de reloj 00:21 con «(+1 día)» una sola vez.
- **Hora pasada** (#209): «Salir a las 08:00» a las 18:00 pide mañana y lo dice. `momentoPedido` lleva un día ya
  pasado a hoy: «Actualizar» con lo elegido ayer a las 23:30 pedía esta noche (#247). Por eso pide «Ahora» si el
  momento elegido (día y hora) ya pasó (`cuandoAlActualizar`).
- **La ruta bajo la hoja** (#209, cuatro vueltas): con opciones, la hoja baja a media altura y el viaje se encuadra en lo
  visible. Temporizador fijo en `comun.md`; encuadre en `frontend-mapa.md`.
- **Viajes largos** (#209: Tolosa, Oñati): no cabían con el zoom mínimo (detalle en `frontend-mapa.md`). Probar a 360,
  375, 390 y 412 px, letra grande y CPU frenada (`comprobar_viaje_largo`, `comprobar_alejar_cargando`), no solo a 1280.
- **Panes que la atenuación no cubría** (#217, #218): `#mapa.planificando` atenuaba `overlay`, `paradas` y
  `bidegorris`, pero los tramos de los trenes van en `tramos` (opacos, por encima del viaje). Una capa nueva en un
  pane propio debe decidir qué hace con un viaje: `TestViajeSinLineasDeCerca217` falla si un pane con líneas queda
  a la vista. Al ocultar o atenuar algo con un viaje, repasar todos los panes (`PANES` en `mapa.js` y los de
  `planifica.js`).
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
