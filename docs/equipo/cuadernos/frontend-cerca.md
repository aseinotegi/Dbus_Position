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
- **Móvil sin tocar nada** (#209): con opciones, la hoja baja a media altura y el viaje se encuadra en el mapa visible
  (`margenesTapados`). Al tocar el asa o un campo, la hoja vuelve a crecer.
- **La fila de cada opción** (#234): tres líneas como Maps o Citymapper: «salida de casa – llegada · duración»,
  placas · hora de subir · parada, y etiqueta · minutos a pie · en directo/horario. La lista se ordena por llegada
  (`ordenarOpciones`, pura; empates: andando, sale más tarde, menos a pie, orden de la API) y `pintar` guarda esa
  lista en `v.datos.itinerarios`, para que fila, detalle y mapa usen los mismos índices. «Llega antes» no se pinta si
  otra llega en el mismo minuto. Duración como Google Maps («1 h», «1 h 5 min»).
- **La lista envejece** (#236): cada 30 s (`REVISION_MS`), mientras hay opciones de hoy y la app está a la vista, se
  marcan las que ya no dan tiempo («Hora de salir pasada», `salidaPasada` con la fecha pedida: 24:05 cuenta) y sale
  «Actualizar». La lista nunca se pide sola; «A pie» no caduca. El intervalo se para en `salir`, `limpiarResultados`
  y con la app oculta; el humo `comprobar_salida_pasada` espía los intervalos de 30 s y exige 0 tras ✕. «Actualizar»
  con «Salir a las…» ya pasada pide «Ahora» (pedirla igual saltaría a mañana). Desempate por llegada: menos transbordos.
- **Desplazar hasta la primera opción** (#234, 2.ª vuelta): `desplazarALista` alinea con «N opciones» solo si la fila
  sigue a ≤ 28 px del borde; si no (aviso de varias líneas, eu con letra grande), la nota sale entera por arriba. El
  humo exige las dos cosas: fila a ≤ 30 px y nota nunca partida (`notaPartida` en `JS_ADV_FILAS`).
- **Lo que pide el plan** (#209): `fecha` y `hora` siempre; coordenadas a 5 decimales (~1 m), no más precisión de
  la necesaria.

## Trampas
- **Ids de lugar según el día** (#209 → #211, Q33): el id de un lugar dependía de la red del día. Pedir mañana con el
  id de hoy daba 404. #211 los hizo estables, y el frontend, ante un 404, repite **una vez** con `lat,lon`. Nunca
  más de una: `comprobar_reintentos_plan` exige exactamente 2 peticiones.
- **«Preparando ese día»** (#204, #211): la red de otro día se construye la primera vez y el servidor da 503 con
  `Retry-After`. El proxy del mapa tiene que dejar pasar esa cabecera (#211). Se dice «Preparando ese día…» y se
  reintenta como mucho `MAX_REINTENTOS` (8) veces; después, «El planificador no responde…».
- **Respuesta de otro sitio** (#210, #209): si el origen o destino de la respuesta está a más de 1 km de lo elegido,
  se repite una vez con coordenadas.
- **Respuestas viejas**: cada petición lleva un turno (`v.pedida`). Al cambiar de destino o de hora, la anterior se
  descarta y su reintento pendiente se cancela (`clearTimeout(v.reintento)`).
- **«En directo» solo si todos los vehículos lo son** (#209): una opción con un bus en tiempo real y otro de horario
  dice «horario». La nota honesta sale de las opciones que se enseñan, no del estado general.
- **Madrugada** (#204, #209): el planificador da 24:21. Se enseña la hora de reloj 00:21 con «(+1 día)» una sola vez.
- **Hora pasada** (#209): «Salir a las 08:00» a las 18:00 pide mañana, marca «Mañana» y lo dice. Si después eliges
  una hora que aún no ha pasado, vuelve a ser hoy.
- **La ruta bajo la hoja** (#209, cuatro vueltas): ver el temporizador fijo en `comun.md` y el encuadre en
  `frontend-mapa.md`.
- **Viajes largos** (#209: Tolosa, Oñati): no cabían con el zoom mínimo ni con los límites de Gipuzkoa (detalle
  en `frontend-mapa.md`). Probar siempre a 360, 375, 390 y 412 px y con letra grande.
- **Panes que la atenuación no cubría** (#217, #218): `#mapa.planificando` atenuaba `overlay`, `paradas` y
  `bidegorris`, pero los tramos de los trenes van en `tramos` (opacos, por encima del viaje). Una capa nueva en un
  pane propio debe decidir qué hace con un viaje: `TestViajeSinLineasDeCerca217` falla si un pane con líneas queda
  a la vista. Al ocultar o atenuar algo con un viaje, repasar todos los panes (`PANES` en `mapa.js` y los de
  `planifica.js`).
- **Un fallo al pintar no es un fallo de red** (#209): el `try` envuelve solo la petición. Si no, un error de pintado
  salía como «El planificador no responde».
- **Textos largos** (#209): nombres reales («Donostia-San Sebastián Amara Geltokia / Estación de Amara») en eu y a
  360 px. Las filas y botones del humo miden ≥ 48/44 px sin solaparse (`JS_ADV_FILAS`).
- **Clases que lee el humo** (#234): `JS_ADV_FILAS` mide `.adv-hora`, `.adv-que`, `.adv-llega` y `.chev`, y
  exige que toda `.etq` de la fila sea «horario» con «+1 h». La etiqueta de la API va en `.adv-etiqueta`, nunca en
  `.etq`. La fila «A pie» no tiene `.adv-llega` (`JS_ADV_FILAS` filtra los null); «+1 h» del humo la incluye.
- **Texto para el lector** (#234): `oido(clave, visible)` parte la traducción por el hueco y deja lo de alrededor en
  `.sr` («Sal a las» 11:03). Así vale en las tres lenguas sin duplicar la hora; guiones y «·» llevan `aria-hidden`.
- `planifica.js` no lo importa `app.js`: usa lo que `app.js` publica en `window` (mapa, estado, limitarAlFondo).

## Errores que no se repiten
- Probar el viaje solo a 1280 px o con un trayecto corto: los fallos de #209 salieron a 360–412 px con Tolosa y
  Oñati y con la CPU frenada (`comprobar_viaje_largo`, `comprobar_alejar_cargando`).
- Reintentos sin tope probado: el humo cuenta las peticiones exactas con 404, 503 sin fin y «lejos» (#209).
- Dar por hecho qué capa es por el color que «parece»: la «línea del Topo» de #217 eran los tramos de Renfe.
  Reproducir con un fixture y contar las polilíneas por pane en cada estado (`comprobar_viaje_sin_lineas`, #218).
- Un fichero de pruebas nuevo en `tests/operadores/` es de modelos-investigador (zonas.json): las de frontend van
  en `test_frontal.py`, en una clase propia junto a las de su tema (no al final: ahí añaden las demás ramas) (#234).
- Comprobar «la fila tocada abre su opción» con la fila del medio: con los índices de la respuesta seguía abriendo la
  misma. Tocar una fila que cambia de sitio al ordenar (#236, observación del revisor de #239).
- Dar «0 fallos» con un guion propio del scratchpad: #239 se bloqueó con la CI en rojo (eu, 360×740, letra grande,
  Tolosa y Oñati). Lo que vale es `humo.py` (sus funciones, o la CI); lo nuevo se comprueba ahí, no en un guion aparte.
- Un texto nuevo sin sus tres idiomas o un recuento en euskera mal ordenado («Aukera 1» → «1 aukera», #209).
